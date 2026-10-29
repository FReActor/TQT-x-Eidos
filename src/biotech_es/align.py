"""Stage 7: align filings to trading day t0, dedupe, flag exclusions (was Day_8_build_events).

Nothing is dropped here; every event is written with boolean flags.

Run: python -m biotech_es.align
"""

import numpy as np
import pandas as pd

from . import config
from .market import Panel

EVENTS = config.PROCESSED / "events.csv"
PRICES = config.PROCESSED / "prices.csv"
OUT = config.PROCESSED / "events_aligned.csv"

FLAG_COLS = ["no_price_at_t0", "insufficient_estimation_window",
             "high_zero_return_share", "insufficient_post_window"]


def window_stats(arr, start, end):
    start, end = max(start, 0), min(end, len(arr))
    if end <= start:
        return 0, 0
    w = arr[start:end]
    valid = ~np.isnan(w)
    return int(valid.sum()), int((w[valid] == 0).sum())


def align_t0(acceptance_et, days):
    """After-close filings (16:00 ET or later) roll to the next trading day."""
    # The offset changes with daylight saving, so parse as UTC then convert back to Eastern.
    dt = pd.to_datetime(acceptance_et, utc=True).dt.tz_convert("America/New_York")
    after_close = dt.dt.hour >= 16
    target = dt.dt.tz_localize(None).dt.normalize() + pd.to_timedelta(after_close.astype(int), unit="D")
    idx = np.searchsorted(days, target.values.astype("datetime64[ns]"))
    return idx, after_close


def main():
    es = config.load()["event_study"]
    panel = Panel.from_csv(PRICES, es["market"])
    events = pd.read_csv(EVENTS, dtype=str)

    idx, _ = align_t0(events["acceptance_et"], panel.days)
    events["t0_out_of_range"] = idx >= panel.n_days
    events["t0_idx"] = np.clip(idx, 0, panel.n_days - 1)
    events["t0"] = panel.days[events["t0_idx"]]

    priority = {lab: i for i, lab in enumerate(es["label_priority"])}
    events["label_priority"] = events["label"].map(priority).fillna(99)
    dedup = (events.sort_values(["ticker", "t0", "label_priority"])
                   .drop_duplicates(subset=["ticker", "t0"], keep="first").copy())
    print(f"Events before dedupe: {len(events)}   after: {len(dedup)}")

    est = es["estimation_window"]
    flags = []
    for row in dedup.itertuples():
        price, ret = panel.price.get(row.ticker), panel.ret.get(row.ticker)
        if price is None:
            flags.append((True, True, True, True))
            continue
        i = row.t0_idx
        est_valid, _ = window_stats(ret, i - est[0], i - est[1] + 1)
        zr_valid, zr_zero = window_stats(ret, i - es["zero_return_window"], i)
        flags.append((
            bool(np.isnan(price[i])),
            est_valid < es["min_estimation_days"],
            (zr_zero / zr_valid if zr_valid else 1.0) > es["zero_return_threshold"],
            (panel.n_days - 1 - i) < es["min_post_days"],
        ))
    dedup[FLAG_COLS] = pd.DataFrame(flags, index=dedup.index, columns=FLAG_COLS)

    print(dedup[FLAG_COLS].sum().to_string())
    passing = ~dedup[FLAG_COLS].any(axis=1)
    print(f"Passing all criteria: {passing.sum()}")
    print(dedup.loc[passing, "label"].value_counts().to_string())

    dedup.drop(columns="label_priority").to_csv(OUT, index=False)
    print(f"-> {OUT}")


if __name__ == "__main__":
    main()
