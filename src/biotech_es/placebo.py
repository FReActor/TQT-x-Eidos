"""Stage 9: matched non-event dates through the identical pipeline (was Day_9_Time_placebo_test).

Each real event gets N draws from the same ticker and calendar month, at least
`exclusion_radius` trading days from any real event of that ticker.

Run: python -m biotech_es.placebo
"""

import numpy as np
import pandas as pd

from . import config
from .align import FLAG_COLS
from .market import Panel, abnormal_returns, fit_market_model, window_cars

EVENTS = config.PROCESSED / "events_aligned.csv"
PRICES = config.PROCESSED / "prices.csv"
REAL = config.PROCESSED / "car.csv"
OUT = config.PROCESSED / "placebo_car.csv"


def main():
    cfg = config.load()
    es, pb = cfg["event_study"], cfg["placebo"]
    rng = np.random.default_rng(pb["seed"])
    panel = Panel.from_csv(PRICES, es["market"])

    cal = pd.DatetimeIndex(panel.days)
    month_key = cal.year * 100 + cal.month

    all_events = pd.read_csv(EVENTS, parse_dates=["t0"])
    # Every real event blocks its neighbourhood, not just the main labels.
    blocked = all_events.groupby("ticker")["t0_idx"].apply(lambda s: np.array(s, dtype=int)).to_dict()
    events = all_events[~all_events[FLAG_COLS].any(axis=1) & all_events["label"].isin(es["main_labels"])]

    def candidates(ticker, real_idx):
        same_month = np.flatnonzero(month_key == month_key[real_idx])
        b = blocked.get(ticker, np.array([], dtype=int))
        price = panel.price[ticker]
        return [j for j in same_month
                if not (b.size and np.abs(b - j).min() <= pb["exclusion_radius"])
                and es["estimation_window"][0] <= j < panel.n_days - es["panel_range"][1]
                and not np.isnan(price[j])]

    rows, no_cand = [], 0
    for ev in events.itertuples():
        if ev.ticker not in panel.ret:
            continue
        cands = candidates(ev.ticker, int(ev.t0_idx))
        if not cands:
            no_cand += 1
            continue
        ret = panel.ret[ev.ticker]
        for _ in range(pb["draws_per_event"]):
            j = int(rng.choice(cands))
            fit = fit_market_model(ret, panel.mkt_ret, j, es["estimation_window"], es["min_estimation_days"])
            if fit is None:
                continue
            ar = abnormal_returns(ret, panel.mkt_ret, j, fit[0], fit[1], es["panel_range"])
            rows.append({"ticker": ev.ticker, "label": ev.label, "real_t0": ev.t0,
                         "placebo_t0": pd.Timestamp(panel.days[j]), "ar0": ar.get(0),
                         **window_cars(ar, es["windows"])})

    placebo = pd.DataFrame(rows)
    placebo.to_csv(OUT, index=False)
    print(f"Placebo draws: {len(placebo)}   events with no candidate date: {no_cand}")

    real = pd.read_csv(REAL)
    cols = list(es["windows"]) + ["ar0"]
    for label in es["main_labels"]:
        r, p = real[real["label"] == label], placebo[placebo["label"] == label]
        print(f"\n{label}  real n={len(r)}  placebo n={len(p)}  (median, %)")
        for c in cols:
            print(f"  {c:12s} real {r[c].median()*100:8.3f}  placebo {p[c].median()*100:8.3f}")
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
