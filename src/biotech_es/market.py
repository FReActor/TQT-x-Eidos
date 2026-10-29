"""Trading calendar, return arrays and the market model, shared by align, car and placebo.

In the SD repo each of those scripts carried its own copy of this code.
"""

import numpy as np
import pandas as pd


class Panel:
    """Returns for every ticker on one trading calendar; NaN marks days a ticker did not trade."""

    def __init__(self, prices, market="SPY"):
        prices = prices.sort_values(["ticker", "date"]).copy()
        prices["ret"] = prices.groupby("ticker")["adj_close"].pct_change()

        mkt = prices[prices["ticker"] == market].set_index("date")
        self.days = np.sort(mkt.index.unique().values)
        self.n_days = len(self.days)
        self.mkt_ret = mkt["ret"].reindex(self.days).to_numpy()

        self.ret, self.price = {}, {}
        for ticker, grp in prices[prices["ticker"] != market].groupby("ticker"):
            s = grp.set_index("date")
            self.ret[ticker] = s["ret"].reindex(self.days).to_numpy()
            self.price[ticker] = s["adj_close"].reindex(self.days).to_numpy()

    @classmethod
    def from_csv(cls, path, market="SPY"):
        return cls(pd.read_csv(path, parse_dates=["date"]), market)


def fit_market_model(stock_ret, mkt_ret, idx, est_window, min_days):
    """Closed-form OLS of stock on market over [idx-est_window[0], idx-est_window[1]].

    Returns (alpha, beta, resid_sd, n_obs), or None if too few overlapping observations.
    """
    lo, hi = max(idx - est_window[0], 0), idx - est_window[1] + 1
    if hi <= lo:
        return None
    y, x = stock_ret[lo:hi], mkt_ret[lo:hi]
    ok = ~(np.isnan(y) | np.isnan(x))
    if ok.sum() < min_days:
        return None
    y, x = y[ok], x[ok]
    xc, yc = x - x.mean(), y - y.mean()
    denom = (xc ** 2).sum()
    if denom == 0:
        return None
    beta = (xc * yc).sum() / denom
    alpha = y.mean() - beta * x.mean()
    resid = y - (alpha + beta * x)
    return alpha, beta, np.sqrt((resid ** 2).sum() / (len(y) - 2)), int(len(y))


def abnormal_returns(stock_ret, mkt_ret, idx, alpha, beta, panel_range):
    out = {}
    for offset in range(panel_range[0], panel_range[1] + 1):
        j = idx + offset
        if 0 <= j < len(mkt_ret) and not (np.isnan(stock_ret[j]) or np.isnan(mkt_ret[j])):
            out[offset] = stock_ret[j] - (alpha + beta * mkt_ret[j])
    return out


def window_cars(ar_by_offset, windows):
    """Sum ARs per window. A window with any missing day is NaN: a partial CAR is not
    comparable to a full one and would understate the magnitude without any visible signal."""
    out = {}
    for name, (lo, hi) in windows.items():
        vals = [ar_by_offset[o] for o in range(lo, hi + 1) if o in ar_by_offset]
        out[name] = sum(vals) if len(vals) == hi - lo + 1 else np.nan
        out[f"{name}_n"] = len(vals)
    return out
