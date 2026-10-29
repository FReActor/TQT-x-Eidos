"""Stage 4: LLM-classify Item 7.01 / 8.01 filings (was Day_6_All_701/801_filings).

Run: python -m biotech_es.classify
"""

import time

import anthropic
import pandas as pd

from . import config
from .text import body_text

INDEX = config.PROCESSED / "filings_8k.csv"
CACHE = config.PROCESSED / "llm_cache.csv"
OUT = config.PROCESSED / "llm_labels.csv"


def make_classifier(cfg):
    client = anthropic.Anthropic()
    system = (config.ROOT / cfg["prompt"]).read_text(encoding="utf-8")
    valid = set(cfg["labels"])

    def classify(text, max_retries=5):
        for attempt in range(max_retries):
            try:
                resp = client.messages.create(
                    model=cfg["model"], max_tokens=10, system=system,
                    messages=[{"role": "user", "content": text}],
                )
                raw = "".join(b.text for b in resp.content if b.type == "text")
                label = raw.strip().split()[0].upper().strip(".,")
                return label if label in valid else f"INVALID:{raw[:40]}"
            except anthropic.RateLimitError:
                time.sleep(2 ** attempt)
            except Exception as exc:
                print(f"    error: {exc}")
                return "ERROR"
        return "RATE_LIMITED"

    return classify


def load_cache(model):
    if not CACHE.exists():
        return {}
    df = pd.read_csv(CACHE, dtype=str)
    df = df[df["model"] == model]
    return dict(zip(df["accession"], df["llm_label"]))


def save_cache(cache, model):
    # Only clean labels are cached, so errors are retried on the next run.
    rows = [{"accession": a, "model": model, "llm_label": l} for a, l in cache.items()
            if not l.startswith(("ERROR", "RATE_LIMITED", "INVALID"))]
    pd.DataFrame(rows).to_csv(CACHE, index=False)


def main():
    cfg = config.load()["classify"]
    items = set(cfg["items"])

    idx = pd.read_csv(INDEX, dtype=str)
    pool = idx[idx["items"].apply(lambda s: bool(items & config.item_set(s)))]
    print(f"{len(pool)} filings with items {sorted(items)}")

    classify = make_classifier(cfg)
    cache = load_cache(cfg["model"])
    print(f"Already classified: {len(cache)}")

    labels, calls = [], 0
    for i, row in enumerate(pool.itertuples(), start=1):
        if row.accession not in cache:
            text = body_text(row.accession, cfg["max_chars"])
            cache[row.accession] = "NO_TEXT" if text is None else classify(text)
            calls += 1
            if calls % 25 == 0:
                save_cache(cache, cfg["model"])
        labels.append(cache[row.accession])
        if i % 500 == 0:
            print(f"  {i}/{len(pool)}  (new calls: {calls})")
    save_cache(cache, cfg["model"])

    out = pool.assign(llm_label=labels)
    out.to_csv(OUT, index=False)
    print(f"New calls: {calls}\n{out['llm_label'].value_counts().to_string()}\n-> {OUT}")


if __name__ == "__main__":
    main()
