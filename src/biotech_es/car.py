"""Stage 8: market-model CARs per event (was Day_8_estimate_car).

Run: python -m biotech_es.car
"""

import pandas as pd

from . import config
from .align import FLAG_COLS
from .market import Panel, abnormal_returns, fit_market_model, window_cars

EVENTS = config.PROCESSED / "events_aligned.csv"
PRICES = config.PROCESSED / "prices.csv"
OUT_CAR = config.PROCESSED / "car.csv"
OUT_PANEL = config.PROCESSED / "ar_panel.csv"


def estimate(events, panel, es):
    rows, panel_rows, failed = [], [], 0
    for ev in events.itertuples():
        ret = panel.ret.get(ev.ticker)
        fit = None if ret is None else fit_market_model(
            ret, panel.mkt_ret, int(ev.t0_idx), es["estimation_window"], es["min_estimation_days"])
        if fit is None:
            failed += 1
            continue
        alpha, beta, resid_sd, n_obs = fit
        ar = abnormal_returns(ret, panel.mkt_ret, int(ev.t0_idx), alpha, beta, es["panel_range"])
        rows.append({"accession": ev.accession, "ticker": ev.ticker, "label": ev.label, "t0": ev.t0,
                     "alpha": alpha, "beta": beta, "resid_sd": resid_sd, "n_est": n_obs,
                     "ar0": ar.get(0), **window_cars(ar, es["windows"])})
        panel_rows += [{"accession": ev.accession, "label": ev.label, "offset": o, "ar": v}
                       for o, v in ar.items()]
    return pd.DataFrame(rows), pd.DataFrame(panel_rows), failed


def main():
    es = config.load()["event_study"]
    panel = Panel.from_csv(PRICES, es["market"])
    events = pd.read_csv(EVENTS, parse_dates=["t0"])
    events = events[~events[FLAG_COLS].any(axis=1)]

    car, ar_panel, failed = estimate(events, panel, es)
    car.to_csv(OUT_CAR, index=False)
    ar_panel.to_csv(OUT_PANEL, index=False)
    print(f"Estimated: {len(car)}   failed: {failed}")

    main_ = car[car["label"].isin(es["main_labels"])]
    cols = list(es["windows"]) + ["ar0"]
    print("\nMedian CAR by label, percent")
    print((main_.groupby("label")[cols].median() * 100).round(3).to_string())
    print(f"-> {OUT_CAR}, {OUT_PANEL}")


if __name__ == "__main__":
    main()
