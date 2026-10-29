"""Stage 6: daily prices for event firms and benchmarks (was Day_7_stock_prices).

TODO(data lead): yfinance has no history for most delisted tickers. Check coverage against the
event list, and if the gap is large use CRSP through WRDS for the final sample.

Run: python -m biotech_es.prices
"""

import time

import pandas as pd
import yfinance as yf

from . import config

EVENTS = config.PROCESSED / "events.csv"
RAW_DIR = config.RAW / "prices"
OUT = config.PROCESSED / "prices.csv"
COVERAGE = config.PROCESSED / "price_coverage.csv"


def fetch(ticker, start, end):
    path = RAW_DIR / f"{ticker}.csv"
    if path.exists():
        return pd.read_csv(path, parse_dates=["Date"]) if path.stat().st_size else pd.DataFrame()
    try:
        df = yf.download(ticker, start=start, end=end, auto_adjust=False, progress=False)
    except Exception as exc:
        print(f"  ERROR {ticker}: {exc}")
        df = pd.DataFrame()
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    if df.empty:
        path.touch()            # empty file = fetched, no data
        return df
    df = df.reset_index()
    df.to_csv(path, index=False)
    time.sleep(0.2)
    return df


def main():
    cfg = config.load()
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    start, end = cfg["sample"]["price_start"], cfg["sample"]["price_end"]

    events = pd.read_csv(EVENTS, dtype=str)
    tickers = sorted(set(events["ticker"].dropna()) | set(cfg["event_study"]["benchmarks"]))
    print(f"{len(tickers)} tickers (including benchmarks)")

    frames, coverage, missing = [], [], []
    for t in tickers:
        df = fetch(t, start, end)
        if df.empty:
            missing.append(t)
            continue
        df = df[["Date", "Adj Close", "Volume"]].dropna(subset=["Adj Close"]).sort_values("Date")
        df.columns = ["date", "adj_close", "volume"]
        df["ticker"] = t
        frames.append(df[["ticker", "date", "adj_close", "volume"]])
        coverage.append({"ticker": t, "first_date": df["date"].min(), "last_date": df["date"].max(),
                         "zero_return_share": (df["adj_close"].diff() == 0).mean()})

    pd.concat(frames, ignore_index=True).to_csv(OUT, index=False)
    pd.DataFrame(coverage).to_csv(COVERAGE, index=False)
    print(f"No data for {len(missing)} tickers: {missing[:30]}{' ...' if len(missing) > 30 else ''}")
    print(f"-> {OUT}, {COVERAGE}")


if __name__ == "__main__":
    main()
