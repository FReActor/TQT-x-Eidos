"""Stage 3: download 8-K text and extract the body the classifier reads (was Day_4 + Day_6 get_text).

Run: python -m biotech_es.text
"""

import re

import pandas as pd
from bs4 import BeautifulSoup

from . import config, sec

FILINGS = config.RAW / "filings"
INDEX = config.PROCESSED / "filings_8k.csv"

SKIP_SUFFIXES = (".xsd", ".xml", ".jpg", ".jpeg", ".png", ".gif", ".zip", ".css", ".js", ".xlsx")
SKIP_NAMES = {"filingsummary.xml", "metalinks.json"}

COVER_OFFSET = 1200
ITEM_SEARCH_WINDOW = 2000
COVER_END_MARKERS = [
    "emerging growth company",
    "securities registered pursuant to section 12(b)",
    "registrant's telephone number",
    "registrant’s telephone number",
]
ITEM_HEADER = re.compile(r"item\s+\d\.\d\d\.?", re.IGNORECASE)


# --- download ----------------------------------------------------------
def is_skippable(name):
    lname = name.lower()
    if lname.endswith(SKIP_SUFFIXES) or lname in SKIP_NAMES or "-index" in lname:
        return True
    return bool(re.match(r"^r\d+\.htm$", lname))


def fetch_text(url):
    html = sec.get(url).text
    return BeautifulSoup(html, "html.parser").get_text(separator=" ", strip=True)


def cache_filing_text(cik, accession, primary_doc):
    path = FILINGS / f"{accession}.txt"
    if path.exists():
        return
    base = f"https://www.sec.gov/Archives/edgar/data/{int(cik)}/{accession.replace('-', '')}"
    index = sec.get(f"{base}/index.json").json()["directory"]["item"]
    names = [f["name"] for f in index if not is_skippable(f["name"])]
    exhibits = [n for n in names
                if ("exhibit99" in n.lower() or "ex99" in n.lower()) and n != primary_doc]
    docs = list(dict.fromkeys(d for d in [primary_doc] + exhibits if d))
    path.write_text("\n\n".join(fetch_text(f"{base}/{d}") for d in docs), encoding="utf-8")


# --- extraction ----------------------------------------------------------
def strip_exhibit_preamble(body):
    return re.sub(r"^EX-99[^\n]{0,120}?Exhibit\s+99\.?\d*\s*", "", body, flags=re.IGNORECASE)


def find_cover_end(text):
    low = text.lower()
    best = None
    for marker in COVER_END_MARKERS:
        idx = low.rfind(marker)
        if idx >= 0:
            best = max(best or 0, idx + len(marker))
    return best


def body_text(accession, max_chars):
    """Press-release exhibit if there is one, else the item text after the cover page."""
    path = FILINGS / f"{accession}.txt"
    if not path.exists():
        return None
    text = path.read_text(encoding="utf-8", errors="ignore")
    if not text.strip():
        return None

    idx = text.find("EX-99")
    if idx >= 0:
        body = strip_exhibit_preamble(text[idx:])
    else:
        start = find_cover_end(text)
        if start is None:
            body = text[COVER_OFFSET:]
        else:
            m = ITEM_HEADER.search(text[start:start + ITEM_SEARCH_WINDOW])
            body = text[start + m.end():] if m else text[start:]

    body = re.sub(r"\s+", " ", body).strip()
    return body[:max_chars] or None


def main():
    cfg = config.load()["filings"]
    FILINGS.mkdir(parents=True, exist_ok=True)
    wanted = set(cfg["text_items"])

    idx = pd.read_csv(INDEX, dtype=str)
    todo = idx[idx["items"].apply(lambda s: bool(wanted & config.item_set(s)))]
    print(f"{len(todo)} of {len(idx)} filings need text")

    for i, row in enumerate(todo.itertuples(), start=1):
        try:
            cache_filing_text(row.cik, row.accession, row.primary_doc)
        except Exception as exc:
            print(f"  ERROR {row.name} {row.accession}: {exc}")
        if i % 500 == 0:
            print(f"  {i}/{len(todo)}")


if __name__ == "__main__":
    main()
