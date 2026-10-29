"""Stage 5: build the labelled event list (was Day_7_filings_merging).

Pure Item 2.02 filings become EARNINGS; 2.02 filed together with 7.01/8.01 is confounded and dropped.

Run: python -m biotech_es.merge
"""

import pandas as pd

from . import config

INDEX = config.PROCESSED / "filings_8k.csv"
LABELS = config.PROCESSED / "llm_labels.csv"
UNIVERSE = config.PROCESSED / "universe.csv"
OUT = config.PROCESSED / "events.csv"
CONFOUNDED = config.PROCESSED / "events_confounded.csv"

COLUMNS = ["accession", "cik", "ticker", "name", "filing_date", "acceptance_et",
           "after_hours", "items", "label"]


def main():
    idx = pd.read_csv(INDEX, dtype=str)
    llm = pd.read_csv(LABELS, dtype=str).rename(columns={"llm_label": "label"})
    tickers = pd.read_csv(UNIVERSE, dtype=str)[["cik", "ticker"]]

    confounded_mask = llm["items"].apply(
        lambda s: "2.02" in config.item_set(s) and bool({"7.01", "8.01"} & config.item_set(s)))
    llm[confounded_mask].to_csv(CONFOUNDED, index=False)
    llm = llm[~confounded_mask]
    print(f"Confounded (2.02 + 7.01/8.01): {confounded_mask.sum()}")

    earnings = idx[idx["items"].apply(lambda s: config.item_set(s) - {"9.01"} == {"2.02"})].copy()
    earnings["label"] = "EARNINGS"

    events = pd.concat([llm, earnings], ignore_index=True).drop_duplicates("accession")
    events = events.merge(tickers, on="cik", how="left")
    events[COLUMNS].to_csv(OUT, index=False)
    print(f"{len(events)} events from {events['cik'].nunique()} firms -> {OUT}")
    print(events["label"].value_counts().to_string())


if __name__ == "__main__":
    main()
