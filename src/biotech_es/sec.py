"""Shared EDGAR client: one rate limiter, one User-Agent, cached submissions."""

import json
import os
import time

import requests

from .config import RAW

PAUSE = 0.12                    # SEC allows 10 requests/sec
SUBMISSIONS = RAW / "submissions"

_last_call = 0.0


def _headers():
    ua = os.environ.get("SEC_USER_AGENT")
    if not ua:
        raise SystemExit("Set SEC_USER_AGENT (see .env.example). SEC blocks requests without one.")
    return {"User-Agent": ua}


def get(url, max_retries=4):
    global _last_call
    for attempt in range(max_retries):
        wait = PAUSE - (time.time() - _last_call)
        if wait > 0:
            time.sleep(wait)
        _last_call = time.time()
        resp = requests.get(url, headers=_headers(), timeout=30)
        if resp.status_code in (429, 503):
            time.sleep(2 ** attempt)
            continue
        return resp
    return resp


def submissions(cik):
    """Submissions JSON for a 10-digit CIK, with older filing pages merged into `recent`.

    The SD scripts read only `filings.recent`, which holds the latest ~1,000 filings. That was
    enough for 60 small firms but silently drops 2019-era filings for busy national filers.
    """
    SUBMISSIONS.mkdir(parents=True, exist_ok=True)
    cache = SUBMISSIONS / f"CIK{cik}.json"
    if cache.exists():
        return json.loads(cache.read_text())

    resp = get(f"https://data.sec.gov/submissions/CIK{cik}.json")
    if resp.status_code != 200:
        return None
    sub = resp.json()

    recent = sub["filings"]["recent"]
    for page in sub["filings"].get("files", []):
        older = get(f"https://data.sec.gov/submissions/{page['name']}")
        if older.status_code != 200:
            continue
        for key, values in older.json().items():
            if key in recent:
                recent[key].extend(values)
    sub["filings"]["files"] = []

    cache.write_text(json.dumps(sub))
    return sub
