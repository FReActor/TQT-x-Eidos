"""Draft 2, task A: market-model CARs for the small/mid-cap FDA novel approvals (market_subset = 1).

Draft 1 used a market-adjusted model: AR = R_stock - R_XBI. This script keeps the same events,
price sources and event-day convention (day 0 = first trading day on or after the approval date)
and only changes the expected-return model:

  1. Estimation window = trading days -150 to -31 relative to day 0.
     OLS of the stock's daily return on XBI's daily return -> alpha, beta, residual sd (sigma).
  2. AR_t = R_t - (alpha + beta * R_XBI_t);  CAR_mm = AR_-1 + AR_0 + AR_+1 (main window).
     Robustness windows: car_mm_0_p1 = AR_0 + AR_+1, car_mm_m1_p5 = AR_-1 + ... + AR_+5.
  3. SCAR = CAR_mm / (sigma * sqrt(3)).
  4. Fewer than 60 valid returns in the window -> fall back to the market-adjusted AR, flag = short_history.

Prices: price_source = yahoo -> yfinance (auto-adjusted closes, same as draft 1);
price_source = crsp -> local ../data/crsp_daily_long.csv (written by data_prep/wrds_fetch.py
--days-before 230; gitignored). Until that file has the ticker, the row is flagged awaiting_crsp_long.
If Yahoo has no prices for a ticker (delisted, e.g. XLRN for Reblozyl), the CRSP long file is tried next
(price_source = crsp_fallback). Rows from CRSP also get mcap_crsp = |prc| * shrout on the last trading day
before day 0, so Reblozyl gets a market cap. That value is raw CRSP data, so it is written only to the local,
gitignored ../data/mcap_crsp.csv and never to out/.
Spot-check: for Yahoo rows whose ticker is also in the CRSP long file, the same market model is rerun on CRSP
returns -> car_mm_crsp_check, compared in the summary.
XBI always comes from yfinance, as in draft 1. Only derived numbers are written; never raw CRSP data.

Run:  python a_market_model_car.py <path to track2_shared_sheet xlsx>
Out:  out/car_market_model.csv, out/car_market_model_summary.txt
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"
CRSP_LONG = HERE.parent / "data" / "crsp_daily_long.csv"
MCAP_LOCAL = HERE.parent / "data" / "mcap_crsp.csv"
BENCH = "XBI"
EST_START, EST_END = -150, -31  # estimation window, trading days relative to day 0
MIN_EST = 60
WINDOWS = {"car_mm": (-1, 1), "car_mm_0_p1": (0, 1), "car_mm_m1_p5": (-1, 5)}  # first one is the main CAR
CAL_BEFORE, CAL_AFTER = 230, 20  # calendar days of prices to load around the event

_crsp = None


def load_events(xlsx):
    df = pd.read_excel(xlsx, sheet_name="drugs", dtype={"ticker": str})
    df = df[df["drug_id"].astype(str).str.match(r"^\d{4}_")]  # drop the owner row under the header
    df["market_subset"] = pd.to_numeric(df["market_subset"], errors="coerce")
    df["car_m1_p1"] = pd.to_numeric(df["car_m1_p1"], errors="coerce")
    df = df[(df["market_subset"] == 1) & df["ticker"].notna()].copy()
    df["event_date"] = pd.to_datetime(df["approval_date"]).dt.normalize()
    return df


def yahoo_returns(ticker, start, end):
    px = yf.download(ticker, start=start, end=end, auto_adjust=True, progress=False)["Close"]
    if isinstance(px, pd.DataFrame):
        px = px.iloc[:, 0] if px.shape[1] else pd.Series(dtype=float)
    px = px.dropna()
    px.index = pd.to_datetime(px.index).tz_localize(None)
    return px.pct_change().dropna()


def crsp_rows(ticker, start, end):
    global _crsp
    if _crsp is None:
        _crsp = pd.read_csv(CRSP_LONG, parse_dates=["date"]) if CRSP_LONG.exists() else pd.DataFrame()
    if _crsp.empty:
        return pd.DataFrame()
    sub = _crsp[(_crsp["ticker"] == ticker.upper()) & (_crsp["date"] >= start) & (_crsp["date"] < end)]
    return sub.set_index("date").sort_index()


def crsp_returns(ticker, start, end):
    sub = crsp_rows(ticker, start, end)
    if sub.empty:
        return pd.Series(dtype=float)
    return pd.to_numeric(sub["ret"], errors="coerce").dropna()


def crsp_mcap(ticker, start, end, day0):
    """|prc| * shrout (thousands of shares) on the last CRSP day before day 0, in USD."""
    sub = crsp_rows(ticker, start, end)
    if sub.empty or "shrout" not in sub:
        return np.nan
    sub = sub[sub.index < day0]
    mc = pd.to_numeric(sub["prc"], errors="coerce").abs() * pd.to_numeric(sub["shrout"], errors="coerce") * 1000
    mc = mc.dropna()
    return float(mc.iloc[-1]) if len(mc) else np.nan


def market_model(r, rb, day0, verbose=False):
    """r, rb: daily returns of stock and XBI. Returns dict of derived numbers."""
    both = pd.concat({"r": r, "rb": rb}, axis=1, sort=True).dropna()
    dates = both.index
    i0 = dates.searchsorted(day0)
    if i0 < 1 or i0 + 1 >= len(dates):
        return {"flag": "event_outside_price_window"}
    win = both.iloc[i0 - 1:i0 + 2]
    est = both.iloc[max(i0 + EST_START, 0):max(i0 + EST_END + 1, 0)]
    out = {"trading_day0": dates[i0].date(), "n_est_days": len(est),
           "car_ma": win["r"].sum() - win["rb"].sum()}

    def window_sums(ar_all):
        res = {}
        for name, (a, b) in WINDOWS.items():
            res[name] = ar_all.iloc[i0 + a:i0 + b + 1].sum() if i0 + b < len(dates) else np.nan
        return res

    if len(est) < MIN_EST:
        out.update(flag="short_history", **window_sums(both["r"] - both["rb"]))
        return out
    X = np.column_stack([np.ones(len(est)), est["rb"].to_numpy()])
    (alpha, beta), *_ = np.linalg.lstsq(X, est["r"].to_numpy(), rcond=None)
    resid = est["r"].to_numpy() - X @ np.array([alpha, beta])
    sigma = np.sqrt(resid @ resid / (len(est) - 2))
    ar = win["r"] - (alpha + beta * win["rb"])
    car = ar.sum()
    out.update(flag="ok", alpha=alpha, beta=beta, sigma_est=sigma, **window_sums(both["r"] - (alpha + beta * both["rb"])),
               scar=car / (sigma * np.sqrt(3)))
    if verbose:
        print(f"  estimation returns: {len(est)} ({est.index[0].date()} .. {est.index[-1].date()})")
        print(f"  alpha={alpha:.6f} beta={beta:.4f} sigma={sigma:.5f}")
        for d, a, rr, bb in zip(win.index, ar, win["r"], win["rb"]):
            print(f"  {d.date()}  R={rr:+.4f}  R_XBI={bb:+.4f}  AR={a:+.4f}")
        print(f"  CAR_mm={car:+.4f}  CAR_ma={out['car_ma']:+.4f}")
    return out


def main():
    xlsx = Path(sys.argv[1])
    check = sys.argv[2] if len(sys.argv) > 2 else None  # optional drug_id to print a hand check for
    events = load_events(xlsx)
    print(f"{len(events)} market_subset events")
    lo = (events["event_date"].min() - pd.Timedelta(days=CAL_BEFORE)).strftime("%Y-%m-%d")
    hi = (events["event_date"].max() + pd.Timedelta(days=CAL_AFTER)).strftime("%Y-%m-%d")
    rb_all = yahoo_returns(BENCH, lo, hi)
    rows = []
    for _, ev in events.iterrows():
        day0 = ev["event_date"]
        start, end = day0 - pd.Timedelta(days=CAL_BEFORE), day0 + pd.Timedelta(days=CAL_AFTER)
        src = str(ev.get("price_source") or "yahoo").strip().lower()
        src = "crsp" if "crsp" in src else "yahoo"
        r = crsp_returns(ev["ticker"], start, end) if src == "crsp" else yahoo_returns(
            ev["ticker"], start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d"))
        if r.empty and src == "yahoo":  # delisted on Yahoo -> try CRSP
            r = crsp_returns(ev["ticker"], start, end)
            if not r.empty:
                src = "crsp_fallback"
        rb = rb_all[(rb_all.index >= start) & (rb_all.index < end)]
        extra = {}
        if src.startswith("crsp"):
            extra["mcap_crsp"] = crsp_mcap(ev["ticker"], start, end, day0)
        else:  # spot-check: same model on CRSP returns, if the long file has this ticker
            rc = crsp_returns(ev["ticker"], start, end)
            if not rc.empty:
                extra["car_mm_crsp_check"] = market_model(rc, rb, day0).get("car_mm", np.nan)
        if r.empty:
            res = {"flag": "awaiting_crsp_long" if src == "crsp" else "no_prices"}
        else:
            if check and ev["drug_id"] == check:
                print(f"hand check {check} ({ev['ticker']}, {day0.date()}):")
            res = market_model(r, rb, day0, verbose=bool(check and ev["drug_id"] == check))
        rows.append({"drug_id": ev["drug_id"], "brand_name": ev["brand_name"], "ticker": ev["ticker"],
                     "event_date": day0.date(), "car_draft1": ev["car_m1_p1"], **res, **extra,
                     "price_source": src})
        print(ev["ticker"], day0.date(), res.get("flag"), round(res.get("car_mm", np.nan), 4))
    df = pd.DataFrame(rows)
    df["diff"] = df["car_mm"] - df["car_draft1"]
    cols = ["drug_id", "brand_name", "ticker", "event_date", "car_draft1", "car_mm", "diff", "alpha", "beta",
            "sigma_est", "n_est_days", "scar", "price_source", "flag", "car_ma", "trading_day0",
            "car_mm_0_p1", "car_mm_m1_p5", "car_mm_crsp_check"]
    mc = df.reindex(columns=["drug_id", "mcap_crsp"]).dropna()
    if len(mc):  # raw CRSP value: local only (data/ is gitignored), read back by a_regression.py
        MCAP_LOCAL.parent.mkdir(exist_ok=True)
        mc.to_csv(MCAP_LOCAL, index=False)
    df = df.reindex(columns=cols)
    for c in ["car_draft1", "car_mm", "diff", "sigma_est", "car_ma", "car_mm_0_p1", "car_mm_m1_p5",
              "car_mm_crsp_check"]:
        df[c] = df[c].round(4)
    df["alpha"], df["beta"], df["scar"] = df["alpha"].round(6), df["beta"].round(3), df["scar"].round(3)
    df["n_est_days"] = df["n_est_days"].astype("Int64")
    OUT.mkdir(exist_ok=True)
    df.to_csv(OUT / "car_market_model.csv", index=False)
    summary = summarize(df)
    (OUT / "car_market_model_summary.txt").write_text(summary, encoding="utf-8")
    print(summary)


def summarize(df):
    done = df[df["car_mm"].notna()]
    both = done[done["car_draft1"].notna()]
    lines = [
        "Draft 2 task A: market-model CAR[-1,+1] (+ [0,+1], [-1,+5]) vs draft-1 market-adjusted CAR (XBI benchmark)",
        "Estimation window trading days -150..-31, min 60 returns; small/mid-cap approvals (market_subset = 1)",
        "",
        f"Events in subset: {len(df)}",
        f"CAR_mm computed: {len(done)}  (full market model: {(done['flag'] == 'ok').sum()}, "
        f"short_history fallback: {(done['flag'] == 'short_history').sum()})",
    ]
    for f, n in df.loc[df["car_mm"].isna(), "flag"].value_counts().items():
        lines.append(f"Not computed ({f}): {n}")
    lines += [
        "",
        f"Compared on events with both numbers: n = {len(both)}",
        f"  car_draft1: median {both['car_draft1'].median():+.4f}  mean {both['car_draft1'].mean():+.4f}  "
        f"share positive {(both['car_draft1'] > 0).mean():.0%}",
        f"  car_mm:     median {both['car_mm'].median():+.4f}  mean {both['car_mm'].mean():+.4f}  "
        f"share positive {(both['car_mm'] > 0).mean():.0%}",
        f"  correlation(car_draft1, car_mm): {both['car_draft1'].corr(both['car_mm']):.3f}",
        f"  beta (ok rows): median {done['beta'].median():.2f}, "
        f"range {done['beta'].min():.2f} .. {done['beta'].max():.2f}, "
        f"outside 0..2.5: {((done['beta'] < 0) | (done['beta'] > 2.5)).sum()}",
        "",
        "Robustness windows (market model, same events):",
    ]
    for c, lab in [("car_mm", "[-1,+1]"), ("car_mm_0_p1", "[0,+1] "), ("car_mm_m1_p5", "[-1,+5]")]:
        v = done[c].dropna()
        lines.append(f"  CAR{lab}  n {len(v):>3}  median {v.median():+.4f}  mean {v.mean():+.4f}  "
                     f"share positive {(v > 0).mean():.0%}  corr with [-1,+1] {v.corr(done.loc[v.index, 'car_mm']):.3f}")
    fb = df[df["price_source"] == "crsp_fallback"]
    if len(fb):
        lines += ["", "Filled from CRSP because Yahoo had no prices:"]
        for _, r in fb.iterrows():
            lines.append(f"  {r['drug_id']:<24} {r['ticker']:<6} car_mm {r['car_mm']:+.4f}  "
                         f"flag {r['flag']}")
    sc = df[df["car_mm_crsp_check"].notna() & df["car_mm"].notna()]
    lines += ["", f"Spot-check Yahoo vs CRSP (same market model, Yahoo rows with CRSP prices): n = {len(sc)}"]
    if len(sc):
        gap = (sc["car_mm"] - sc["car_mm_crsp_check"]).abs()
        lines.append(f"  median |gap| {gap.median() * 100:.2f}pp  max {gap.max() * 100:.2f}pp  "
                     f"within 1pp: {(gap <= 0.01).sum()}/{len(sc)}  corr {sc['car_mm'].corr(sc['car_mm_crsp_check']):.3f}")
        for _, r in sc[gap > 0.01].iterrows():
            lines.append(f"  gap > 1pp: {r['drug_id']:<24} {r['ticker']:<6} yahoo {r['car_mm']:+.4f}  "
                         f"crsp {r['car_mm_crsp_check']:+.4f}")
    lines += ["", "Events with |car_mm - car_draft1| > 5pp:"]
    big = both[both["diff"].abs() > 0.05].sort_values("diff", key=abs, ascending=False)
    for _, r in big.iterrows():
        lines.append(f"  {r['drug_id']:<24} {r['ticker']:<6} draft1 {r['car_draft1']:+.3f}  mm {r['car_mm']:+.3f}  "
                     f"diff {r['diff']:+.3f}  beta {r['beta']:.2f}  n_est {r['n_est_days']}  -> {reason(r)}")
    if big.empty:
        lines.append("  none")
    return "\n".join(lines) + "\n"


def reason(r):
    if abs(r["car_ma"] - r["car_draft1"]) > 0.02:
        return "draft-1 number differs from recomputed market-adjusted CAR (data/date mismatch)"
    if r["flag"] == "short_history":
        return "short history"
    if abs(r["beta"] - 1) > 0.7:
        return "beta far from 1 on a large XBI move"
    return "large alpha drift over 3 days" if abs(3 * r["alpha"]) > 0.02 else "beta/alpha adjustment"


if __name__ == "__main__":
    main()
