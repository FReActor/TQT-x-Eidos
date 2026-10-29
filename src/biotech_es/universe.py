"""Stage 1: build the firm universe from EDGAR (was Day_2_Data_Collection + Day_2_Data_Filter).

Run: python -m biotech_es.universe
"""

import pandas as pd

from . import config, sec

OUT = config.PROCESSED / "universe.csv"


def candidate_ciks():
    """CIK -> ticker for every current EDGAR filer.

    TODO(data lead): company_tickers.json only lists firms that still file today, so firms
    acquired or delisted between 2019 and 2025 are missing (survivorship bias). Add them from
    the EDGAR quarterly form indices (8-K filers in the SIC codes) before the sample is final.
    """
    raw = sec.get("https://www.sec.gov/files/company_tickers.json").json()
    by_cik = {}
    for rec in raw.values():
        by_cik.setdefault(str(rec["cik_str"]).zfill(10), rec["ticker"])
    return by_cik


def describe(cik, ticker):
    sub = sec.submissions(cik)
    if sub is None:
        return None
    addr = sub.get("addresses", {}).get("business", {}) or {}
    return {
        "cik": cik,
        "ticker": ticker,
        "name": sub.get("name", ""),
        "sic": sub.get("sic", ""),
        "sic_desc": sub.get("sicDescription", ""),
        "city": addr.get("city", ""),
        "state": addr.get("stateOrCountry", ""),
        "zip": (addr.get("zipCode") or "")[:5],
    }


def main():
    cfg = config.load()["universe"]
    config.PROCESSED.mkdir(parents=True, exist_ok=True)

    by_cik = candidate_ciks()
    print(f"{len(by_cik)} CIKs on EDGAR")

    rows = []
    for i, (cik, ticker) in enumerate(by_cik.items(), start=1):
        row = describe(cik, ticker)
        if row:
            rows.append(row)
        if i % 500 == 0:
            print(f"  {i}/{len(by_cik)}")

    df = pd.DataFrame(rows)
    df = df[df["sic"].isin(cfg["sic_codes"])]
    if cfg["states"]:
        df = df[df["state"].isin(cfg["states"])]
    df = df[~df["cik"].isin(cfg["exclude_ciks"]) & ~df["name"].isin(cfg["exclude_names"])]

    df.to_csv(OUT, index=False)
    print(f"Universe: {len(df)} firms -> {OUT}")
    print(df.groupby(["sic", "sic_desc"]).size().to_string())


if __name__ == "__main__":
    main()
