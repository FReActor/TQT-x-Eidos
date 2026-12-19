"""Figure 1: market reaction to FDA novel approvals 2019-2024, small/mid-cap vs large-cap (paper style).

Small/mid-cap (market_subset = 1): market-model CAR[-1,+1] from out/car_market_model.csv (Draft 2 main measure).
Large-cap (market_subset = 0): market-adjusted CAR[-1,+1] (stock minus XBI) from the sheet's car_m1_p1.

Run:  python fig1_car_distribution.py <track2_shared_sheet.xlsx>
Out:  out/fig1_car_distribution.png
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from paper_style import COLORS, WIDTH, finish, plt, ref_line, use

HERE = Path(__file__).resolve().parent
CAP = 100  # % ; points beyond are drawn at the edge


def main():
    use()
    d = pd.read_excel(sys.argv[1], sheet_name="drugs")
    d = d[d["drug_id"].astype(str).str.match(r"^\d{4}_")]
    d["ms"] = pd.to_numeric(d["market_subset"], errors="coerce")
    mm = pd.read_csv(HERE / "out" / "car_market_model.csv")[["drug_id", "car_mm"]]
    small = d[d["ms"] == 1].merge(mm, on="drug_id")
    small["car"] = small["car_mm"]
    large = d[d["ms"] == 0].copy()
    large["car"] = pd.to_numeric(large["car_m1_p1"], errors="coerce")
    groups = [(0, large.dropna(subset=["car"]), COLORS["second"], "Large-cap"),
              (1, small.dropna(subset=["car"]), COLORS["main"], "Small/mid-cap\n(market subset)")]

    fig, ax = plt.subplots(figsize=(WIDTH, 3.3))
    rng = np.random.default_rng(1)
    for y, g, color, _ in groups:
        v = g["car"].to_numpy() * 100
        ax.boxplot(v, positions=[y], orientation="horizontal", widths=0.45, showfliers=False,
                   boxprops=dict(color=COLORS["muted"], lw=1), medianprops=dict(color=COLORS["ink"], lw=2),
                   whiskerprops=dict(color=COLORS["muted"], lw=1), capprops=dict(color=COLORS["muted"], lw=1))
        ax.scatter(np.clip(v, -60, CAP), y + rng.uniform(-0.17, 0.17, len(v)), s=14, color=color, alpha=0.75,
                   edgecolor="white", lw=0.4, zorder=3)
        off = g[g["car"] * 100 > CAP]
        if len(off):
            ax.annotate("off scale: " + ", ".join(f"{b} +{x * 100:.0f}%" for b, x in zip(off["brand_name"], off["car"])),
                        xy=(CAP, y + 0.32), ha="right", fontsize=7.5, color=COLORS["muted"])
        ax.text(CAP + 3, y, f"n = {len(v)}\nmedian {np.median(v):+.1f}%\n{(v > 0).mean():.0%} positive",
                va="center", fontsize=8.5, color=COLORS["ink"])
    ref_line(ax, x=0)
    ax.set_yticks([g[0] for g in groups], [g[3] for g in groups])
    ax.set_xlim(-60, CAP)
    ax.set_ylim(-0.55, 1.55)
    ax.set_xlabel("CAR[-1,+1] around FDA approval (%)")
    ax.spines["left"].set_visible(False)
    ax.tick_params(axis="y", length=0)
    finish(fig, HERE / "out" / "fig1_car_distribution.png",
           title="Figure 1. Market reaction to FDA novel approvals, 2019-2024",
           note="Small/mid-cap: market-model abnormal return vs XBI (estimation window days -150 to -31). Large-cap: "
                "stock minus XBI. Days -1 to +1. Boxes: median and interquartile range. Prices: CRSP / Yahoo Finance.")


if __name__ == "__main__":
    main()
