"""For each trial announcement in events.csv, measure how much the company's market value changed.

Steps per event:
  1. Daily prices for the stock and XBI (biotech index) from yfinance.
  2. Abnormal return = stock return minus XBI return (simple market-adjusted model).
  3. Shares outstanding from SEC XBRL (latest value filed before the event) -> market cap.
  4. Dollar change = CAR[-1,+1] x market cap two days before the event.
  5. If patients_us is filled in, dollar change / patients = implied value per patient.

Run:  python price_event.py
In:   events.csv  (fill in one row per announcement; event_date = first trading day the market could react)
Out:  out/event_values.csv
"""
import time
from pathlib import Path

import pandas as pd
import requests
import yfinance as yf

# SEC asks for a User-Agent with a real contact email
HEADERS = {"User-Agent": "TQT-Eidos student research your_email@ucsd.edu"}
BENCH = "XBI"
OUT = Path("out")

_cik_map = None


def cik_for(ticker):
    global _cik_map
    if _cik_map is None:
        js = requests.get("https://www.sec.gov/files/company_tickers.json", headers=HEADERS, timeout=60).json()
        _cik_map = {v["ticker"].upper(): str(v["cik_str"]).zfill(10) for v in js.values()}
    return _cik_map.get(ticker.upper())


def shares_outstanding(cik, before):
    """Latest dei:EntityCommonStockSharesOutstanding filed on or before the given date."""
    url = f"https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"
    js = requests.get(url, headers=HEADERS, timeout=60).json()
    time.sleep(0.15)  # stay under SEC's 10 requests per second
    facts = js.get("facts", {}).get("dei", {}).get("EntityCommonStockSharesOutstanding", {})
    vals = [v for v in facts.get("units", {}).get("shares", []) if v.get("filed", "") <= before]
    if not vals:
        return None
    return max(vals, key=lambda v: v["filed"])["val"]


def returns(ticker, start, end):
    px = yf.download(ticker, start=start, end=end, auto_adjust=True, progress=False)["Close"]
    if isinstance(px, pd.DataFrame):
        px = px.iloc[:, 0]
    return px, px.pct_change()


def measure(row):
    day0 = pd.Timestamp(row["event_date"])
    start = (day0 - pd.Timedelta(days=20)).strftime("%Y-%m-%d")
    end = (day0 + pd.Timedelta(days=20)).strftime("%Y-%m-%d")
    px, r = returns(row["ticker"], start, end)
    _, rb = returns(BENCH, start, end)
    ar = (r - rb).dropna()
    if ar.empty:
        return {"status": "no prices (delisted or wrong ticker?)"}
    dates = ar.index
    i0 = dates.searchsorted(day0)
    if i0 >= len(dates) or i0 < 2:
        return {"status": "event date outside price window"}
    out = {
        "status": "ok",
        "trading_day0": dates[i0].date(),
        "ar_day0": round(ar.iloc[i0], 4),
        "car_m1_p1": round(ar.iloc[i0 - 1:i0 + 2].sum(), 4),
        "price_day_m2": round(float(px.loc[dates[i0 - 2]]), 2),
    }
    cik = cik_for(row["ticker"])
    shares = shares_outstanding(cik, day0.strftime("%Y-%m-%d")) if cik else None
    if shares:
        mcap = shares * out["price_day_m2"]
        out["market_cap_usd"] = round(mcap)
        out["dollar_change_usd"] = round(mcap * out["car_m1_p1"])
        patients = pd.to_numeric(row.get("patients_us"), errors="coerce")
        if pd.notna(patients) and patients > 0:
            out["usd_per_patient"] = round(out["dollar_change_usd"] / patients, 2)
    else:
        out["status"] = "ok, but no SEC share count (delisted or foreign filer?)"
    return out


def main():
    OUT.mkdir(exist_ok=True)
    events = pd.read_csv("events.csv", dtype={"ticker": str})
    results = []
    for _, row in events.iterrows():
        try:
            res = measure(row)
        except Exception as e:  # keep going; exploration wants to see every failure
            res = {"status": f"error: {e}"}
        print(row["ticker"], row["event_date"], res.get("status"), res.get("car_m1_p1"))
        results.append({**row.to_dict(), **res})
    pd.DataFrame(results).to_csv(OUT / "event_values.csv", index=False)
    print("Saved out/event_values.csv")


if __name__ == "__main__":
    main()
