import numpy as np
import pandas as pd

from biotech_es.align import align_t0
from biotech_es.market import Panel, abnormal_returns, fit_market_model, window_cars


def test_market_model_recovers_alpha_and_beta():
    rng = np.random.default_rng(0)
    mkt = rng.normal(0, 0.01, 400)
    stock = 0.001 + 1.5 * mkt + rng.normal(0, 0.001, 400)
    alpha, beta, _, n = fit_market_model(stock, mkt, 350, (250, 31), 100)
    assert n == 220
    assert abs(beta - 1.5) < 0.05
    assert abs(alpha - 0.001) < 0.0005


def test_market_model_needs_enough_days():
    mkt = np.full(400, 0.01)
    stock = np.full(400, np.nan)
    stock[200:250] = 0.02
    assert fit_market_model(stock, mkt, 350, (250, 31), 100) is None


def test_partial_window_is_nan():
    ar = {o: 0.01 for o in range(-10, 11) if o != 5}
    cars = window_cars(ar, {"event": (0, 1), "drift": (2, 10)})
    assert np.isclose(cars["event"], 0.02)
    assert np.isnan(cars["drift"])
    assert cars["drift_n"] == 8


def test_abnormal_returns_skip_missing_days():
    mkt = np.zeros(30)
    stock = np.full(30, 0.02)
    stock[15] = np.nan
    ar = abnormal_returns(stock, mkt, 15, 0.0, 1.0, (-2, 2))
    assert 0 not in ar and set(ar) == {-2, -1, 1, 2}


def test_after_close_filing_rolls_to_next_trading_day():
    days = pd.bdate_range("2024-03-04", periods=10).values   # Mon 4 Mar onwards
    acc = pd.Series([
        "2024-03-05T08:00:00-05:00",   # pre-market Tue -> Tue
        "2024-03-05T16:05:00-05:00",   # after close Tue -> Wed
        "2024-03-08T17:00:00-05:00",   # after close Fri -> Mon
        "2024-07-01T16:30:00-04:00",   # daylight saving offset still parses
    ])
    idx, after = align_t0(acc, days)
    assert list(idx[:3]) == [1, 2, 5]
    assert list(after) == [False, True, True, True]


def test_panel_puts_tickers_on_market_calendar():
    dates = pd.bdate_range("2024-01-01", periods=5)
    prices = pd.concat([
        pd.DataFrame({"ticker": "SPY", "date": dates, "adj_close": [100, 101, 102, 103, 104]}),
        pd.DataFrame({"ticker": "ABC", "date": dates[[0, 1, 3, 4]], "adj_close": [10, 11, 12, 13]}),
    ])
    p = Panel(prices)
    assert p.n_days == 5
    assert np.isnan(p.price["ABC"][2])
