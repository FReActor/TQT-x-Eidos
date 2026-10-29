# TQT x Eidos: Biotech Event Study

How do biotech stock prices react when companies announce news such as clinical trial results,
FDA decisions or earnings? This project studies that question across roughly 1,000 US biotech
companies from 2019 to 2025, using company filings (8-Ks) from the SEC.

The exact research question will be chosen at our first team meeting. Whatever we choose, the
data pipeline in this repo is the starting point.

This builds on an earlier study of 60 San Diego biotechs:
[sd_biotech_event_study](https://github.com/FReActor/sd_biotech_event_study).

## Setup

1. Install Python 3.10 or newer and Git.
2. Clone the repo and install the packages:
   ```
   git clone https://github.com/FReActor/TQT-x-Eidos-biotech-event-study.git
   cd TQT-x-Eidos-biotech-event-study
   pip install -r requirements.txt
   ```
3. Copy `.env.example` to `.env` and fill in your name and email (the SEC requires it). The API
   key is only needed for the classification step; ask Charles before running it.
4. Run `pytest` to check that everything works.

## What's in the repo

```
config.yaml        all settings in one place (dates, which companies, event windows)
src/biotech_es/    the pipeline, one file per step:
  universe.py        1. find the biotech companies
  filings.py         2. list their 8-K filings
  text.py            3. download the filing text
  classify.py        4. label each filing (clinical, regulatory, ...) with an LLM
  merge.py           5. build the list of events
  prices.py          6. download stock prices
  align.py           7. match each event to a trading day
  car.py             8. measure the stock's abnormal return around each event
  placebo.py         9. compare against random non-event days
prompts/           the instructions given to the LLM classifier
validation/        hand-labelled filings for checking the LLM's labels
tests/             quick checks that the math is right
notes/             decision log (record every choice we make here)
data/              downloaded data (not uploaded to GitHub)
```
