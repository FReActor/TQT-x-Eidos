"""Stage 2: index 8-K (and supporting 10-K) filings for the universe (was Day_3_8-k_Collection).

Run: python -m biotech_es.filings
"""

from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd

from . import config, sec

ET = ZoneInfo("America/New_York")
UNIVERSE = config.PROCESSED / "universe.csv"
OUT_8K = config.PROCESSED / "filings_8k.csv"
OUT_SUPPORT = config.PROCESSED / "filings_supporting.csv"


def main():
    cfg = config.load()
    start, end = cfg["sample"]["start"], cfg["sample"]["end"]
    event_forms = set(cfg["filings"]["forms"])
    support_forms = set(cfg["filings"]["supporting_forms"])

    firms = pd.read_csv(UNIVERSE, dtype=str)
    events, support = [], []

    for i, (cik, name) in enumerate(zip(firms["cik"], firms["name"]), start=1):
        sub = sec.submissions(cik)
        if sub is None:
            continue
        r = sub["filings"]["recent"]
        for form, date, acc, adt, items, doc in zip(
                r["form"], r["filingDate"], r["accessionNumber"],
                r["acceptanceDateTime"], r["items"], r["primaryDocument"]):
            if not start <= date <= end:
                continue
            row = {"cik": cik, "name": name, "form": form, "accession": acc,
                   "filing_date": date, "primary_doc": doc}
            if form in event_forms:
                dt = datetime.fromisoformat(adt).astimezone(ET)
                row.update(acceptance_et=dt.isoformat(), after_hours=dt.hour >= 16, items=items)
                events.append(row)
            elif form in support_forms:
                support.append(row)
        if i % 100 == 0:
            print(f"  {i}/{len(firms)} firms")

    pd.DataFrame(events).to_csv(OUT_8K, index=False)
    pd.DataFrame(support).to_csv(OUT_SUPPORT, index=False)
    print(f"8-K: {len(events)} from {len({e['cik'] for e in events})} firms -> {OUT_8K}")
    print(f"Supporting: {len(support)} -> {OUT_SUPPORT}")


if __name__ == "__main__":
    main()
