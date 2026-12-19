"""Pull CRSP daily prices for the events, so delisted/acquired tickers (BLUE, SAGE, ...) get prices.

Run this yourself: WRDS data stays on your machine. It is written to ../data/crsp_daily.csv
(data/ is gitignored) and only row counts are printed. Never commit or share those files.

Run:  python -m pip install "psycopg[binary]"
      python wrds_fetch.py events_fda_wrds_missing.csv events_fda2023.csv
(asks for your WRDS username and password; approve the Duo push if one comes)

Long window for the market model (draft 2): add --days-before N (calendar days before the event).
That writes ../data/crsp_daily_long.csv instead, so the short file above is not overwritten:
      python wrds_fetch.py --days-before 230 events_fda_wrds_missing.csv events_fda2023.csv
New rows are added to the existing file (same ticker+date replaced), so later pulls keep earlier ones:
      python wrds_fetch.py --days-before 230 ..\draft2\crsp_pull_nov18.csv

Connects straight to WRDS's PostgreSQL server instead of using the `wrds` package,
because that package pins pandas<2.3, which has no wheel for Python 3.14.
"""
import getpass
import sys
from pathlib import Path

import pandas as pd
import psycopg

DATA = Path(__file__).resolve().parent.parent / "data"
DEST = DATA / "crsp_daily.csv"
DEST_LONG = DATA / "crsp_daily_long.csv"

# legacy CRSP daily stock file; ticker must be valid on the event date, since tickers get reused
QUERY = """
    select n.ticker, d.permno, d.date, abs(d.prc) as prc, d.ret, d.shrout
    from crsp.dsf d
    join crsp.stocknames n
      on d.permno = n.permno and %(day0)s between n.namedt and n.nameenddt
    where n.ticker = %(ticker)s and d.date between %(start)s and %(end)s
"""
COLS = ["ticker", "permno", "date", "prc", "ret", "shrout"]


def main():
    args = sys.argv[1:]
    days_before, dest = 20, DEST
    if "--days-before" in args:
        i = args.index("--days-before")
        days_before, dest = int(args[i + 1]), DEST_LONG
        del args[i:i + 2]
    files = args or ["events_fda_wrds_missing.csv"]
    events = pd.concat([pd.read_csv(f, dtype={"ticker": str}) for f in files])
    events = events.drop_duplicates(["ticker", "event_date"])
    db = psycopg.connect(
        host="wrds-pgdata.wharton.upenn.edu", port=9737, dbname="wrds", sslmode="require",
        user=input("WRDS username: ").strip(), password=getpass.getpass("WRDS password: "),
    )
    frames = []
    for _, row in events.iterrows():
        day0 = pd.Timestamp(row["event_date"])
        params = {
            "ticker": row["ticker"].upper(),
            "day0": day0.date(),
            "start": (day0 - pd.Timedelta(days=days_before)).date(),
            "end": (day0 + pd.Timedelta(days=20)).date(),
        }
        df = pd.DataFrame(db.execute(QUERY, params).fetchall(), columns=COLS)
        print(row["ticker"], row["event_date"], f"{len(df)} rows" if len(df) else "NOT FOUND in CRSP")
        frames.append(df)
    db.close()
    out = pd.concat(frames)
    if dest.exists():  # add to the file instead of overwriting it, so earlier pulls are kept
        out = pd.concat([pd.read_csv(dest, parse_dates=["date"]), out.assign(date=pd.to_datetime(out["date"]))])
    out = out.drop_duplicates(["ticker", "date"], keep="last")
    dest.parent.mkdir(exist_ok=True)
    out.to_csv(dest, index=False)
    print(f"Saved {len(out)} rows to {dest} (do not commit or share)")


if __name__ == "__main__":
    main()
