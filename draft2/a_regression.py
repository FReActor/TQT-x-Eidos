"""Draft 2, task A: main regression (Table 2).

    CAR_i = a + b * PPR_i + g1 * log(market cap_i) + g2 * product_dependence_i + g3 * partner_i
            + disease-group FE + year FE + e_i                                     [full model]

Sample: small/mid-cap approvals (market_subset = 1) with a CAR from a_market_model_car.py.
Columns: (1) Draft-2 baseline: PPR + log cap + cancer + partner + year FE
         (2) + product dependence (3a)
         (3) + disease-group FE instead of the cancer dummy (3b)  [full model, main]
         (4) full model, CAR winsorized at 5%/95%
         (5) full model as median (LAD) regression, bootstrap SEs
OLS columns use HC1 robust standard errors. All columns use the same events.
Robustness: full-model PPR coefficient with CAR[0,+1], CAR[-1,+5] and SCAR as the outcome, plus a
permutation placebo (PPR shuffled across events 2,000 times; share of shuffled |b| >= real |b|).
Also writes Table 1 (descriptive stats + CAR by PPR tercile) and two figures.

Variables (taken from the sheet; built here only if the sheet has no column for them):
  ppr       --ppr column, default ppr_black (trial Black share / patient Black share)
  log_mcap  log(market_cap_usd); mcap_crsp from the local ../data/mcap_crsp.csv if the sheet is blank (Reblozyl)
  cancer    keywords in indication (column 1 only; columns 2+ use disease-group FE instead)
  partner   1 if confound_note names a partner / licensor / co-owner of US rights (rough, see PARTNER_RE)
  priority, orphan   used only if the sheet has priority_review / orphan columns (0/1)
  product_dependence, disease_group   from event_controls.csv (one row per event, hand-coded, with notes):
      product_dependence = 1 if the listed company had no other FDA-approved product it owned or sold at
      approval (this drug is its first / only product); disease_group = oncology, neuro_psych, heme_rare
      (hematology + rare genetic/metabolic), infectious, other (base group).

Run:  python a_regression.py <track2_shared_sheet.xlsx or drugs.csv> [--ppr ppr_black] [--placeholder]
      --placeholder fills PPR with random numbers, only to test that the code runs.
Out:  out/table1_descriptive.txt, out/table2_regression.txt, out/fig_ppr_coef.png, out/fig_car_vs_ppr.png
      (with --placeholder every file name ends in _DUMMY and is stamped DUMMY PPR)
Figures use paper_style.py. Needs numpy, pandas, matplotlib; uses scipy for exact t p-values if installed (normal approximation otherwise).
"""
import argparse
import math
import re
from pathlib import Path

import numpy as np
import pandas as pd
try:
    from scipy import stats
except ImportError:  # no scipy: normal approximation to the t p-value (fine for N around 100)
    stats = None

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
CAR_FILE = OUT / "car_market_model.csv"
CONTROLS_FILE = HERE / "event_controls.csv"
MCAP_LOCAL = HERE.parent / "data" / "mcap_crsp.csv"
GROUPS = ["oncology", "neuro_psych", "heme_rare", "infectious"]  # "other" is the base group
CANCER_RE = re.compile(r"cancer|carcinoma|lymphoma|leuk|myeloma|tumou?r|sarcoma|melanoma|neuroblastoma|glioma|"
                       r"myelofibrosis|mastocytosis|myelodysplastic|cholangio|mesothelioma|oncolog", re.I)
PARTNER_RE = re.compile(r"partner|held us rights|us rights|licens|co-own|royalt", re.I)


def load_sheet(path):
    p = Path(path)
    df = pd.read_excel(p, sheet_name="drugs") if p.suffix.lower() in (".xlsx", ".xls") else pd.read_csv(p)
    df = df[df["drug_id"].astype(str).str.match(r"^\d{4}_")].copy()  # drop the owner row
    df["market_subset"] = pd.to_numeric(df["market_subset"], errors="coerce")
    return df[df["market_subset"] == 1]


# US population shares used as the patient benchmark when no disease-specific share exists (--census).
# Black 13.6% is the figure the team already uses (Census QuickFacts, Black alone); the others are QuickFacts
# 2022 values. Rows filled this way get {group}_benchmark = "census".
CENSUS = {"female": 0.505, "black": 0.136, "hispanic": 0.191, "65_plus": 0.173}


def load_shares(path, cap, fill=None, census=False):
    """Saket's shares workbook (sheet "Drugs"). PPR = trial share / patient share, computed here because the
    workbook's ppr_* cells are formulas. A patient share with the red fill (FFC7CE) is an unverified /
    approximate comparator -> {group}_unverified = 1. PPR above `cap` is top-coded (ratios far above parity
    come from tiny patient shares, e.g. Elfabrio 6.4); the raw ratio stays in ppr_{group}_raw."""
    import openpyxl
    ws = openpyxl.load_workbook(path, data_only=False)["Drugs"]
    hdr = [c.value for c in ws[1]]
    vals, red = [], []
    for row in ws.iter_rows(min_row=2):
        vals.append([c.value for c in row])
        red.append([c.fill is not None and c.fill.fill_type == "solid" and c.fill.fgColor.rgb == "FFFFC7CE"
                    for c in row])
    df, rd = pd.DataFrame(vals, columns=hdr), pd.DataFrame(red, columns=hdr)
    keep = df["drug_id"].astype(str).str.match(r"^\d{4}_")
    df, rd = df[keep], rd[keep]

    def num(col):
        x = df[col].astype(str).str.replace(r"[~%,\s]", "", regex=True).replace({"None": "", "nan": ""})
        return pd.to_numeric(x, errors="coerce")

    groups = ["female", "black", "hispanic", "65_plus"]
    sh = pd.DataFrame({"drug_id": df["drug_id"].values})
    for g in groups:
        sh[f"trial_{g}"] = num(f"trial_share_{g}").values
        sh[f"patient_{g}"] = num(f"patient_share_{g}").values
        sh[f"{g}_unverified"] = rd[f"patient_share_{g}"].astype(float).values
        sh[f"{g}_benchmark"] = np.where(sh[f"patient_{g}"].notna(), "disease", "")
    if fill:  # shares_fill_*.csv: adds 2019-2020 trial shares and sourced patient shares; overrides the workbook
        f = pd.read_csv(fill)
        sh = sh.merge(f[["drug_id"]], on="drug_id", how="outer")
        f = f.set_index("drug_id")
        for g in groups:
            ids = sh["drug_id"]
            if f"trial_share_{g}" in f:
                v = ids.map(f[f"trial_share_{g}"])
                sh[f"trial_{g}"] = v.where(v.notna(), sh[f"trial_{g}"])
            if f"patient_share_{g}" in f:
                v = ids.map(f[f"patient_share_{g}"])
                sh.loc[v.notna(), f"patient_{g}"] = v[v.notna()]
                q = ids.map(f["quality"]) if "quality" in f else pd.Series("", index=ids.index)
                sh.loc[v.notna(), f"{g}_unverified"] = q[v.notna()].astype(str).str.startswith("approx").astype(float)
                sh.loc[v.notna(), f"{g}_benchmark"] = "disease"
        for g in groups:  # drop_patient_{g} = 1: the workbook's disease-level share is unusable, treat as missing
            if f"drop_patient_{g}" in f:
                drop = sh["drug_id"].map(f[f"drop_patient_{g}"]).fillna(0) == 1
                sh.loc[drop, [f"patient_{g}", f"{g}_unverified"]] = np.nan
                sh.loc[drop, f"{g}_benchmark"] = ""
    out = pd.DataFrame({"drug_id": sh["drug_id"]})
    for g in groups:
        p = sh[f"patient_{g}"]
        if census:
            miss = p.isna() & sh[f"trial_{g}"].notna()
            p = p.where(~miss, CENSUS[g])
            sh.loc[miss, f"{g}_benchmark"] = "census"
            sh.loc[miss, f"{g}_unverified"] = 1.0
        raw = sh[f"trial_{g}"] / p.where(p > 0)
        out[f"ppr_{g}_raw"] = raw
        out[f"ppr_{g}"] = raw.clip(upper=cap)
        out[f"{g}_unverified"] = sh[f"{g}_unverified"].where(raw.notna())
        out[f"{g}_census"] = (sh[f"{g}_benchmark"] == "census").astype(float).where(raw.notna())
    return out


def to01(s):
    s = s.astype(str).str.strip().str.lower()
    return s.isin(["1", "1.0", "yes", "y", "true"]).astype(float)


def build(sheet, cars, ppr_col, placeholder, shares=None):
    d = sheet.merge(cars, on="drug_id", how="inner", suffixes=("", "_car"))
    if shares is not None:  # replace the sheet's (mostly empty) PPR columns with the shares workbook
        d = d.drop(columns=[c for c in shares.columns if c != "drug_id" and c in d]).merge(shares, on="drug_id",
                                                                                           how="left")
    ctrl = pd.read_csv(CONTROLS_FILE)[["drug_id", "product_dependence", "disease_group"]]
    d = d.drop(columns=[c for c in ["disease_group"] if c in d]).merge(ctrl, on="drug_id", how="left")
    d["product_dependence"] = pd.to_numeric(d["product_dependence"], errors="coerce")
    for g in GROUPS:
        d[f"dg_{g}"] = (d["disease_group"] == g).astype(float)
    if placeholder:
        rng = np.random.default_rng(0)
        d["ppr"] = np.exp(rng.normal(np.log(0.6), 0.6, len(d)))  # fake ratios around 0.6
    else:
        d["ppr"] = pd.to_numeric(d.get(ppr_col), errors="coerce")
    mcap = pd.to_numeric(d["market_cap_usd"], errors="coerce")
    if MCAP_LOCAL.exists():  # raw CRSP market cap, kept out of the repo (see a_market_model_car.py)
        mc = pd.read_csv(MCAP_LOCAL).set_index("drug_id")["mcap_crsp"]
        mcap = mcap.fillna(pd.to_numeric(d["drug_id"].map(mc), errors="coerce"))
    d["log_mcap"] = np.log(mcap.where(mcap > 0))
    d["cancer"] = d["indication"].astype(str).apply(lambda x: float(bool(CANCER_RE.search(x))))
    d["partner"] = d["confound_note"].fillna("").astype(str).apply(lambda x: float(bool(PARTNER_RE.search(x))))
    controls = ["log_mcap", "cancer", "partner"]
    for c in ["priority_review", "orphan"]:
        if c in d and d[c].notna().any():
            d[c] = to01(d[c])
            controls.append(c)
    d["year"] = pd.to_datetime(d["approval_date"]).dt.year
    return d, controls


def ols_hc1(y, X):
    """OLS with HC1 robust SEs. X is a DataFrame including the constant."""
    Xv, yv = X.to_numpy(float), y.to_numpy(float)
    n, k = Xv.shape
    XtX_inv = np.linalg.pinv(Xv.T @ Xv)
    b = XtX_inv @ Xv.T @ yv
    e = yv - Xv @ b
    meat = (Xv * e[:, None] ** 2).T @ Xv
    V = XtX_inv @ meat @ XtX_inv * n / (n - k)
    se = np.sqrt(np.diag(V))
    t = b / se
    if stats is not None:
        p = 2 * stats.t.sf(np.abs(t), n - k)
    else:
        p = np.array([math.erfc(abs(x) / math.sqrt(2)) for x in t])
    r2 = 1 - (e @ e) / ((yv - yv.mean()) @ (yv - yv.mean()))
    return pd.DataFrame({"coef": b, "se": se, "t": t, "p": p}, index=X.columns), n, r2, 1 - (1 - r2) * (n - 1) / (n - k)


def design(d, y_col, xs):
    sub = d.dropna(subset=[y_col] + xs + ["year"])
    years = pd.get_dummies(sub["year"], prefix="y", drop_first=True, dtype=float)  # first year = base
    X = pd.concat([pd.Series(1.0, index=sub.index, name="const"), sub[xs], years], axis=1)
    X = X.loc[:, (X != 0).any()]  # drop a year dummy with no events
    return sub[y_col], X


def stars(p):
    return "***" if p < 0.01 else "**" if p < 0.05 else "*" if p < 0.1 else ""


def table(models, names):
    rows = []
    for v in names:
        cells, ses = [], []
        for res, *_ in models:
            if v in res.index:
                cells.append(f"{res.at[v, 'coef']:+.4f}{stars(res.at[v, 'p'])}")
                ses.append(f"({res.at[v, 'se']:.4f})")
            else:
                cells.append(""), ses.append("")
        rows.append(f"  {v:<16}" + "".join(f"{c:>18}" for c in cells))
        rows.append(f"  {'':<16}" + "".join(f"{s:>18}" for s in ses))
    rows.append(f"  {'year FE':<16}" + "".join(f"{'yes':>18}" for _ in models))
    rows.append(f"  {'N':<16}" + "".join(f"{m[1]:>18}" for m in models))
    rows.append(f"  {'R2 / adj R2':<16}" + "".join(
        ("-" if np.isnan(m[2]) else f"{m[2]:.3f} / {m[3]:.3f}").rjust(18) for m in models))
    return rows


def winsor(s, lo=0.05, hi=0.95):
    return s.clip(s.quantile(lo), s.quantile(hi))


def lad(y, X, iters=200):
    """Median regression by iteratively reweighted least squares."""
    Xv, yv = X.to_numpy(float), y.to_numpy(float)
    b = np.linalg.lstsq(Xv, yv, rcond=None)[0]
    for _ in range(iters):
        w = 1 / np.maximum(np.abs(yv - Xv @ b), 1e-6)
        b_new = np.linalg.lstsq(Xv * np.sqrt(w)[:, None], yv * np.sqrt(w), rcond=None)[0]
        if np.max(np.abs(b_new - b)) < 1e-9:
            break
        b = b_new
    return b_new


def lad_boot(y, X, reps=500, seed=0):
    rng = np.random.default_rng(seed)
    b = lad(y, X)
    n, k = X.shape
    draws = []
    for _ in range(reps):
        idx = rng.integers(0, n, n)
        Xb = X.iloc[idx]
        keep = (Xb != 0).any()  # a year dummy can vanish in a resample
        bb = pd.Series(np.nan, index=X.columns)
        bb[keep.values] = lad(y.iloc[idx], Xb.loc[:, keep])
        draws.append(bb.to_numpy())
    se = np.nanstd(np.array(draws), axis=0, ddof=1)
    t = b / se
    p = np.array([math.erfc(abs(x) / math.sqrt(2)) for x in t])
    return pd.DataFrame({"coef": b, "se": se, "t": t, "p": p}, index=X.columns), n, np.nan, np.nan


def permutation_p(y, X, col="ppr", reps=2000, seed=1):
    rng = np.random.default_rng(seed)
    Xv, yv = X.to_numpy(float), y.to_numpy(float)
    j = list(X.columns).index(col)
    real = np.linalg.lstsq(Xv, yv, rcond=None)[0][j]
    hits = 0
    for _ in range(reps):
        Xp = Xv.copy()
        Xp[:, j] = rng.permutation(Xp[:, j])
        hits += abs(np.linalg.lstsq(Xp, yv, rcond=None)[0][j]) >= abs(real)
    return real, (hits + 1) / (reps + 1)


def describe(d, cols):
    rows = [f"  {'variable':<22}{'N':>5}{'mean':>10}{'median':>10}{'sd':>10}{'p25':>10}{'p75':>10}"]
    for c, lab in cols:
        v = d[c].dropna()
        rows.append(f"  {lab:<22}{len(v):>5}{v.mean():>10.4f}{v.median():>10.4f}{v.std():>10.4f}"
                    f"{v.quantile(.25):>10.4f}{v.quantile(.75):>10.4f}")
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("sheet")
    ap.add_argument("--ppr", default="ppr_black")
    ap.add_argument("--placeholder", action="store_true")
    ap.add_argument("--fill", help="shares_fill_*.csv: extra trial/patient shares (2019-2020 events, cancer "
                    "benchmarks) that override the workbook")
    ap.add_argument("--census", action="store_true", help="use US population shares as the patient benchmark "
                    "where no disease-specific share exists (robustness only)")
    ap.add_argument("--shares", help="Saket's shares workbook (xlsx with a Drugs sheet); PPR is computed from it")
    ap.add_argument("--ppr-cap", type=float, default=2.0, help="top-code PPR at this value (default 2)")
    a = ap.parse_args()
    cars = pd.read_csv(CAR_FILE)
    shares = load_shares(a.shares, a.ppr_cap, a.fill, a.census) if a.shares else None
    d, controls = build(load_sheet(a.sheet), cars, a.ppr, a.placeholder, shares)
    grp = a.ppr.replace("ppr_", "")
    tag = "_DUMMY" if a.placeholder else ("_CENSUS" if a.census else "")
    warn = ["*** DUMMY PPR: random numbers, NOT results. Only a test that the tables and figures build. ***", ""] \
        if a.placeholder else []
    ppr_lab = "DUMMY PPR" if a.placeholder else f"{a.ppr.replace('ppr_', '').replace('65_plus', '65+').capitalize()} PPR"
    d["mcap_musd"] = np.exp(d["log_mcap"]) / 1e6
    OUT.mkdir(exist_ok=True)

    # ---------- Table 1: descriptive ----------
    t1 = warn + [f"Table 1. Small/mid-cap FDA novel approvals 2019-2024 (market_subset = 1), N = {len(d)}", ""]
    t1 += describe(d, [("car_mm", "CAR[-1,+1]"), ("car_mm_0_p1", "CAR[0,+1]"), ("car_mm_m1_p5", "CAR[-1,+5]"),
                       ("scar", "SCAR[-1,+1]"), ("ppr", ppr_lab), ("mcap_musd", "market cap ($M)"),
                       ("product_dependence", "product dependence"), ("partner", "partner (0/1)")])
    car = d["car_mm"].dropna()
    tstat = car.mean() / (car.std() / np.sqrt(len(car)))
    t1 += ["", f"  Mean CAR[-1,+1] t-stat vs 0: {tstat:.2f};  share positive {(car > 0).mean():.0%}",
           "", "  CAR[-1,+1] by group:"]
    for col, labs in [("product_dependence", {1: "first/only product", 0: "has other products"}),
                      ("disease_group", None)]:
        for g, v in d.groupby(col):
            lab = labs[int(g)] if labs else g
            t1.append(f"    {lab:<20} N {len(v):>3}  mean {v['car_mm'].mean():+.4f}  median {v['car_mm'].median():+.4f}"
                      f"  share positive {(v['car_mm'] > 0).mean():.0%}")
    t1 += ["", f"  CAR[-1,+1] by {ppr_lab} tercile:"]
    sub = d.dropna(subset=["ppr", "car_mm"]).copy()
    if len(sub) >= 9:
        sub["terc"] = pd.qcut(sub["ppr"], 3, labels=["low", "mid", "high"])
        for g, v in sub.groupby("terc", observed=True):
            t1.append(f"    {g:<5} PPR {v['ppr'].min():.2f}-{v['ppr'].max():.2f}  N {len(v):>3}  "
                      f"mean {v['car_mm'].mean():+.4f}  median {v['car_mm'].median():+.4f}")
    (OUT / f"table1_descriptive{tag}.txt").write_text("\n".join(t1) + "\n", encoding="utf-8")
    print("\n".join(t1), "\n")

    # ---------- Table 2: regressions ----------
    extra = [c for c in controls if c not in ("log_mcap", "cancer", "partner")]  # priority/orphan if present
    dg = [f"dg_{g}" for g in GROUPS]
    x1 = ["ppr"]
    x2 = ["ppr", "log_mcap", "product_dependence"] + extra  # compact model: main spec while PPR covers few events
    xf = ["ppr", "log_mcap", "product_dependence", "partner"] + extra + dg
    lines = warn + [f"Table 2. Market-model CAR[-1,+1] on {ppr_lab} and controls",
                    "(1)-(4) OLS with HC1 robust SEs; (5) median regression, bootstrap SEs (500 draws). All include year FE.",
                    f"PPR top-coded at {a.ppr_cap:g}." if a.shares else "",
                    "Disease-group dummies: base group = other. * p<0.1, ** p<0.05, *** p<0.01",
                    f"Events merged: {len(d)};  with CAR: {d['car_mm'].notna().sum()};  with PPR: {d['ppr'].notna().sum()};"
                    f"  with market cap: {d['log_mcap'].notna().sum()}",
                    f"product dependence = 1: {int(d['product_dependence'].sum())};  partner = 1: "
                    f"{int(d['partner'].sum())};  disease groups: "
                    + ", ".join(f"{k} {v}" for k, v in d["disease_group"].value_counts().items()), ""]
    base_sample = d.dropna(subset=["ppr"] + list(dict.fromkeys(x1 + x2 + xf))).copy()  # same events everywhere
    if len(base_sample) < len(x2) + 12:
        lines.append(f"Only {len(base_sample)} events have PPR and controls: too few to run the full model yet.")
        (OUT / f"table2_regression{tag}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
        print("\n".join(lines))
        return
    base_sample["car_w"] = winsor(base_sample["car_mm"])
    m1 = ols_hc1(*design(base_sample, "car_mm", x1))
    m2 = ols_hc1(*design(base_sample, "car_mm", x2))
    m3 = ols_hc1(*design(base_sample, "car_mm", xf))
    m4 = ols_hc1(*design(base_sample, "car_w", x2))
    m5 = lad_boot(*design(base_sample, "car_mm", x2))
    lines.append(f"  {'':<16}" + "".join(f"{h:>18}" for h in
                 ["(1) PPR only", "(2) + cap, dep", "(3) + disease", "(4) (2) winsor", "(5) (2) median"]))
    lines += table([m1, m2, m3, m4, m5], ["ppr", "log_mcap", "product_dependence", "partner"] + extra + dg
                   + ["const"])
    lines.append(f"  {'disease FE':<16}" + "".join(f"{x:>18}" for x in ["no", "no", "yes", "no", "no"]))

    specs = [("(1) PPR only", m1[0].loc["ppr"]), ("(2) + market cap, product dep. [main]", m2[0].loc["ppr"]),
             ("(3) + partner, disease groups", m3[0].loc["ppr"]), ("(4) = (2), winsorized CAR", m4[0].loc["ppr"]),
             ("(5) = (2), median regression", m5[0].loc["ppr"])]
    lines += ["", "Robustness: PPR coefficient in the main model (2), other outcomes / samples"]
    rob = []  # (label, coef row, N) for the LaTeX panel B
    for y_col, lab in [("car_mm_0_p1", "CAR[0,+1]"), ("car_mm_m1_p5", "CAR[-1,+5]"), ("scar", "SCAR[-1,+1]")]:
        if y_col not in base_sample:
            continue
        res, n, _, _ = ols_hc1(*design(base_sample, y_col, x2))
        r = res.loc["ppr"]
        lines.append(f"  {lab:<12} b = {r['coef']:+.4f}  se {r['se']:.4f}  p {r['p']:.3f}  N {n}")
        rob.append((f"Outcome {lab}" + (" (in s.d. units)" if y_col == "scar" else ""), r, n))
        if y_col != "scar":  # SCAR is in sd units, not comparable on the same axis
            specs.append((f"(2) with {lab}", r))
    if a.shares:
        raw = base_sample.assign(ppr=base_sample[f"ppr_{grp}_raw"])
        res, n, _, _ = ols_hc1(*design(raw, "car_mm", x2))
        r = res.loc["ppr"]
        lines.append(f"  {'PPR not top-coded':<20} b = {r['coef']:+.4f}  se {r['se']:.4f}  p {r['p']:.3f}  N {n}")
        rob.append(("PPR not top-coded", r, n))
        if a.census and f"{grp}_census" in base_sample:
            cen = base_sample.assign(census=base_sample[f"{grp}_census"])
            res, n, _, _ = ols_hc1(*design(cen, "car_mm", x2 + ["census"]))
            r = res.loc["ppr"]
            lines.append(f"  {'(2) + census-benchmark dummy':<20} b = {r['coef']:+.4f}  se {r['se']:.4f}  p {r['p']:.3f}  "
                         f"N {n}  ({int(cen['census'].sum())} events use the census benchmark)")
        ver = base_sample[base_sample[f"{grp}_unverified"] == 0]
        if len(ver) >= len(x2) + 8:
            res, n, _, _ = ols_hc1(*design(ver, "car_mm", x2))
            r = res.loc["ppr"]
            lines.append(f"  {'verified PPR only':<20} b = {r['coef']:+.4f}  se {r['se']:.4f}  p {r['p']:.3f}  N {n}")
            rob.append(("Verified patient shares only", r, n))
        else:
            lines.append(f"  verified PPR only: {len(ver)} events, too few to estimate "
                         f"({int((base_sample[f'{grp}_unverified'] == 1).sum())} of {len(base_sample)} use "
                         "unverified patient shares)")
        if a.fill and not a.census:  # Census benchmark where no disease-level patient share exists
            dc, _ = build(load_sheet(a.sheet), cars, a.ppr, False, load_shares(a.shares, a.ppr_cap, a.fill, True))
            res, n, _, _ = ols_hc1(*design(dc, "car_mm", x2))
            r = res.loc["ppr"]
            ncen = int((dc.dropna(subset=x2 + ["car_mm"])[f"{grp}_census"] == 1).sum())
            lines.append(f"  {'Census benchmark where no disease data':<20} b = {r['coef']:+.4f}  se {r['se']:.4f}  "
                         f"p {r['p']:.3f}  N {n}  ({ncen} events use the census benchmark)")
            rob.append((f"Census benchmark where no disease data ({ncen} events)", r, n))
        try:
            from scipy.stats import spearmanr
            rho, sp = spearmanr(base_sample["car_mm"], base_sample["ppr"])
            lines.append(f"  Spearman rank correlation CAR vs PPR: rho = {rho:+.2f}, p = {sp:.3f}")
        except ImportError:
            pass
    real, pp = permutation_p(*design(base_sample, "car_mm", x2))
    pd_res, pd_n, _, _ = ols_hc1(*design(d, "car_mm", [x for x in xf if x != "ppr"]))  # all events, PPR not needed
    pd_r = pd_res.loc["product_dependence"]
    lines += ["", f"Permutation placebo (main model (2)): PPR shuffled across events 2,000 times; real b = {real:+.4f}, "
                  f"share of shuffled |b| >= |real b| = {pp:.3f}",
              "", "Reading: b(ppr) = change in 3-day CAR when the trial moves from no Black participants (PPR 0)",
              "to parity with the patient population (PPR 1), holding the controls fixed.",
              f"product_dependence, all events with CAR and market cap, model (3) without PPR (N {pd_n}): {pd_r['coef']:+.4f} "
              f"(se {pd_r['se']:.4f}, p {pd_r['p']:.3f})",
              "= extra 3-day CAR when the drug is the firm's first/only product."]
    (OUT / f"table2_regression{tag}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    latex_table2(OUT / f"table2_regression{tag}.tex", [m1, m2, m3, m4, m5], rob, pp, grp, a.ppr_cap, bool(warn))
    figures(base_sample, specs, tag, ppr_lab)
    print(f"\nSaved out/table1_descriptive{tag}.txt, out/table2_regression{tag}.txt, "
          f"out/fig_ppr_coef{tag}.png, out/fig_car_vs_ppr{tag}.png")


def latex_table2(path, models, rob, perm_p, grp, cap, dummy):
    """Paper version of Table 2: panel A = the five columns, panel B = PPR coefficient under robustness checks."""
    def cell(res, v, se=False):
        if v not in res.index:
            return ""
        r = res.loc[v]
        return f"({r['se']:.3f})" if se else f"{r['coef']:.3f}{stars(r['p'])}".replace("-", "$-$")
    names = [("ppr", f"PPR ({grp.capitalize()})"), ("log_mcap", "Log market cap"),
             ("product_dependence", "First/only product"), ("partner", "Partner deal")]
    L = [r"\begin{table}[htbp]\centering\small",
         rf"\caption{{Market reaction and trial representation: CAR[$-1$,$+1$] on {grp.capitalize()} PPR}}",
         r"\label{tab:car_ppr}", r"\begin{tabular}{lccccc}", r"\hline\hline",
         r" & (1) & (2) & (3) & (4) & (5) \\", r" & OLS & OLS & OLS & Winsorized & Median \\", r"\hline",
         r"\multicolumn{6}{l}{\textit{Panel A. Specifications}} \\"]
    for v, lab in names:
        L.append(f"{lab} & " + " & ".join(cell(m[0], v) for m in models) + r" \\")
        L.append(" & " + " & ".join(cell(m[0], v, True) for m in models) + r" \\")
    L += [r"Disease-group FE & No & No & Yes & No & No \\", r"Year FE & Yes & Yes & Yes & Yes & Yes \\",
          "Observations & " + " & ".join(str(m[1]) for m in models) + r" \\",
          "$R^2$ & " + " & ".join("--" if np.isnan(m[2]) else f"{m[2]:.2f}" for m in models) + r" \\",
          r"\hline", r"\multicolumn{6}{l}{\textit{Panel B. PPR coefficient in column (2) under alternative choices}} \\",
          r" & \multicolumn{3}{c}{Coefficient (SE)} & $p$ & N \\"]
    for lab, r, n in rob:
        c = f"{r['coef']:.3f} ({r['se']:.3f})".replace("-", "$-$")
        L.append(rf"{lab} & \multicolumn{{3}}{{c}}{{{c}}} & {r['p']:.2f} & {n} \\")
    L.append(rf"Permutation test (2,000 shuffles of PPR) & \multicolumn{{3}}{{c}}{{}} & {perm_p:.2f} & {models[1][1]} \\")
    L += [r"\hline\hline", r"\end{tabular}",
          r"\begin{minipage}{\linewidth}\footnotesize\vspace{4pt}",
          "Notes: Small/mid-cap U.S.-listed FDA novel approvals, 2019--2024. CAR is the market-model abnormal return "
          "versus XBI (estimation window trading days $-150$ to $-31$). PPR = trial share / patient share, top-coded at "
          f"{cap:g}; 1 means the trial matches the patient population. Robust (HC1) standard errors in parentheses; "
          "column (5) uses 500 bootstrap draws. * $p<0.1$, ** $p<0.05$, *** $p<0.01$."
          + (" DUMMY PPR: placeholder numbers, not results." if dummy else ""),
          r"\end{minipage}", r"\end{table}"]
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def figures(d, specs, tag, ppr_lab):
    from paper_style import COLORS, WIDTH, dummy_stamp, finish, plt, ref_line, use
    from matplotlib.ticker import PercentFormatter
    use()
    note_dummy = " PPR values are random placeholders (DUMMY), not results." if tag else ""

    # coefficient plot across specifications
    fig, ax = plt.subplots(figsize=(WIDTH, 3.4))
    labs = [s[0] for s in specs][::-1]
    b = np.array([s[1]["coef"] for s in specs][::-1])
    se = np.array([s[1]["se"] for s in specs][::-1])
    y = np.arange(len(specs))
    main = np.array(["[main]" in l for l in labs])
    ax.errorbar(b[~main], y[~main], xerr=1.96 * se[~main], fmt="o", color=COLORS["main"], capsize=3, ms=5, zorder=3)
    ax.errorbar(b[main], y[main], xerr=1.96 * se[main], fmt="D", color=COLORS["accent"], capsize=3, ms=6, zorder=4)
    ref_line(ax, x=0)
    ax.set_yticks(y, labs)
    ax.set_xlabel(f"Coefficient on {ppr_lab} (95% confidence interval)")
    if tag:
        dummy_stamp(ax)
    finish(fig, OUT / f"fig_ppr_coef{tag}.png", title=None,
           note="OLS with HC1 robust SEs except the median regression (bootstrap SEs). (1) PPR and year only; "
                "(2) adds log market cap and product dependence; (3) adds partner deal and disease groups; "
                "(4) is (2) winsorized; (5) is (2) as a median regression. PPR top-coded at 2." + note_dummy)

    # CAR vs PPR scatter, colored by product dependence, with OLS line
    fig, ax = plt.subplots(figsize=(WIDTH, 3.8))
    x, yv = d["ppr"], d["car_w"]
    dep = d["product_dependence"] == 1
    ax.scatter(x[dep], yv[dep], s=20, color=COLORS["main"], alpha=0.8, label="first/only product", zorder=3)
    ax.scatter(x[~dep], yv[~dep], s=20, facecolor="white", edgecolor=COLORS["second"], lw=1,
               label="firm has other products", zorder=3)
    k, c = np.polyfit(x, yv, 1)
    xx = np.linspace(x.min(), x.max(), 50)
    ax.plot(xx, k * xx + c, color=COLORS["accent"], lw=1.6, zorder=4, label="linear fit (no controls)")
    ref_line(ax, y=0)
    ref_line(ax, x=1)
    ax.set_xlabel(f"{ppr_lab} (1 = trial matches patient population)")
    ax.set_ylabel("CAR[-1,+1], winsorized 5/95")
    ax.yaxis.set_major_formatter(PercentFormatter(1.0))
    ax.legend(loc="lower center", bbox_to_anchor=(0.5, 1.0), ncol=3)
    if tag:
        dummy_stamp(ax)
    finish(fig, OUT / f"fig_car_vs_ppr{tag}.png", title=None,
           note=f"Small/mid-cap FDA novel approvals with a computable PPR (N = {len(d)}). Market-model CAR vs XBI, days -1 to +1. "
                "PPR top-coded at 2." + note_dummy)


if __name__ == "__main__":
    main()
