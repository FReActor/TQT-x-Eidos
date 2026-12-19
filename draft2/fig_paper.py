"""Paper figures in the shared style (paper_style.py). Captions live in the LaTeX file, so images have no title.

  out/figure1.png  Figure 1. Clinical trial representation (female and Black PPR) by drug
  out/figure2.png  Figure 2. Market reaction to FDA novel approvals: histograms for small/mid-cap and large-cap,
                   median lines, arrows on the target-disease drugs. Outer bars include values beyond -40% / +60%.

Run:  python fig_paper.py <track2_shared_sheet.xlsx> [--market-model]
      Default CAR = sheet's car_m1_p1 (stock minus XBI, as in the current draft).
      --market-model uses out/car_market_model.csv for the small/mid-cap group instead.
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from paper_style import COLORS, WIDTH, plt, ref_line, use

HERE = Path(__file__).resolve().parent
OUT = HERE / "out"

# PPR = trial share / patient share, as in Table 1 of the paper: (female PPR, Black PPR)
PPR = {"Lupkynis": (0.95, 0.35), "Saphnelo": (1.03, 0.45), "Ponvory": (0.88, 0.02), "Briumvi": (0.86, 0.08),
       "Aduhelm": (0.86, 0.06), "Leqembi": (0.81, 0.16), "Kisunla": (0.94, 0.15)}
TARGET_LABELS = ["Oxbryta", "Lupkynis, Briumvi"]


def figure1():
    fig, ax = plt.subplots(figsize=(WIDTH, 3.2))
    names = list(PPR)
    x = np.arange(len(names))
    w = 0.36
    fem = [PPR[n][0] for n in names]
    blk = [PPR[n][1] for n in names]
    ax.bar(x - w / 2, fem, w, color=COLORS["second"], label="Female PPR", zorder=2)
    ax.bar(x + w / 2, blk, w, color=COLORS["main"], label="Black PPR", zorder=2)
    for xi, v in zip(x, blk):
        ax.text(xi + w / 2, v + 0.02, f"{v:.2f}", ha="center", va="bottom", fontsize=8, color=COLORS["ink"])
    ax.axhline(1, color=COLORS["accent"], lw=1, ls="--", zorder=3)
    ax.text(len(names) - 0.45, 1.02, "parity (PPR = 1)", ha="right", va="bottom", fontsize=8, color=COLORS["accent"])
    ax.set_xticks(x, names)
    ax.set_ylabel("Participation-to-prevalence ratio")
    ax.set_ylim(0, 1.2)
    ax.yaxis.grid(True, color=COLORS["grid"], lw=0.8, zorder=0)
    ax.tick_params(axis="x", length=0)
    ax.legend(loc="upper left", ncol=2, bbox_to_anchor=(0, 1.12))
    fig.tight_layout()
    fig.savefig(OUT / "figure1.png")
    plt.close(fig)


def figure2(sheet, market_model):
    d = pd.read_excel(sheet, sheet_name="drugs")
    d = d[d["drug_id"].astype(str).str.match(r"^\d{4}_")].copy()
    d["ms"] = pd.to_numeric(d["market_subset"], errors="coerce")
    d["car"] = pd.to_numeric(d["car_m1_p1"], errors="coerce")
    if market_model:
        mm = pd.read_csv(OUT / "car_market_model.csv")[["drug_id", "car_mm"]]
        d = d.merge(mm, on="drug_id", how="left")
        d.loc[d["ms"] == 1, "car"] = d.loc[d["ms"] == 1, "car_mm"]
    d = d[d["ms"].isin([0, 1]) & d["car"].notna()]
    d["car"] = d["car"] * 100
    small, large = d[d["ms"] == 1], d[d["ms"] == 0]
    lo, hi = -40, 60  # values beyond are put in the outermost bars
    bins = np.arange(lo, hi + 5, 5)

    fig, axs = plt.subplots(2, 1, figsize=(WIDTH, 3.6), sharex=True, sharey=True)
    for ax, g, color, lab in [(axs[0], small, COLORS["main"], "Small/mid-cap"),
                              (axs[1], large, COLORS["second"], "Large-cap")]:
        med = g["car"].median()
        ax.hist(np.clip(g["car"], lo, hi - 0.01), bins=bins, color=color, edgecolor="white", lw=0.6, zorder=2)
        ax.axvline(med, color=COLORS["ink"], lw=1.2, zorder=3)
        ref_line(ax, x=0)
        ax.set_title(f"{lab}:  n = {len(g)},  median {med:+.1f}%,  {(g['car'] > 0).mean():.0%} positive",
                     fontsize=9.5, fontweight="normal", loc="left", color=COLORS["ink"], pad=2)
        ax.set_yticks([])
        ax.spines["left"].set_visible(False)
    # arrows on the target-disease drugs (Table 1), pointing at the top of their bar
    cnt, _ = np.histogram(np.clip(small["car"], lo, hi - 0.01), bins=bins)
    for lab in TARGET_LABELS:
        x = small.loc[small["brand_name"].isin(lab.split(", ")), "car"].mean()
        y = cnt[min(np.searchsorted(bins, x, side="right") - 1, len(cnt) - 1)]
        left = lab == "Oxbryta"
        axs[0].annotate("", xy=(x, y), xytext=(0, 16), textcoords="offset points", zorder=5,
                        arrowprops=dict(arrowstyle="-|>", color=COLORS["accent"], lw=1, mutation_scale=8,
                                        shrinkA=0, shrinkB=1.5))
        axs[0].annotate(lab, xy=(x, y), xytext=(-4 if left else 0, 18), textcoords="offset points",
                        ha="left" if left else "center", va="bottom", fontsize=8, color=COLORS["accent"])
    axs[1].set_xlim(lo, hi)
    axs[1].set_xlabel("CAR[-1,+1] around FDA approval (%)")
    fig.tight_layout()
    fig.savefig(OUT / "figure2.png")
    plt.close(fig)


if __name__ == "__main__":
    use()
    OUT.mkdir(exist_ok=True)
    figure1()
    figure2(sys.argv[1], "--market-model" in sys.argv)
    print("Saved out/figure1.png, out/figure2.png")
