# US Biotech Event Study

TQT x Eidos, weeks 5 to 10. A national extension of
[sd_biotech_event_study](https://github.com/FReActor/sd_biotech_event_study): the same 8-K
pipeline (EDGAR pull, LLM classification, market-model CARs, placebo test), run on roughly
1,000 US drug developers instead of 60 San Diego firms.

The research question is chosen at the team's first meeting (candidates: spin in trial press
releases, predicting the reaction to readouts, pre-announcement leakage). The pipeline below is
needed for all three; topic-specific work goes in its own module once the topic is set.

## Setup

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # fill in SEC_USER_AGENT and ANTHROPIC_API_KEY, then: set -a; source .env; set +a
pytest
```

## Pipeline

Every stage reads `config.yaml`, caches what it downloads under `data/raw/`, and can be re-run
safely. Run from `src/` (or after `pip install -e .`):

| Stage | Command | Output | Was (SD repo) |
|---|---|---|---|
| 1. Universe | `python -m biotech_es.universe` | `universe.csv` | `Day_2_Data_Collection`, `Day_2_Data_Filter` |
| 2. Filing index | `python -m biotech_es.filings` | `filings_8k.csv`, `filings_supporting.csv` | `Day_3_8-k_Collection` |
| 3. Filing text | `python -m biotech_es.text` | `data/raw/filings/*.txt` | `Day_4_8-k_filings_texts_downlaod` |
| 4. Classify | `python -m biotech_es.classify` | `llm_labels.csv` | `Day_6_All_701/801_filings` |
| 4b. Validate | `python -m biotech_es.validate` | console (kappa) | `Day_6_kappa` |
| 5. Events | `python -m biotech_es.merge` | `events.csv` | `Day_7_filings_merging` |
| 6. Prices | `python -m biotech_es.prices` | `prices.csv`, `price_coverage.csv` | `Day_7_stock_prices` |
| 7. Align | `python -m biotech_es.align` | `events_aligned.csv` | `Day_8_build_events` |
| 8. CAR | `python -m biotech_es.car` | `car.csv`, `ar_panel.csv` | `Day_8_estimate_car` |
| 9. Placebo | `python -m biotech_es.placebo` | `placebo_car.csv` | `Day_9_Time_placebo_test` |

Stages 7 to 9 were checked against the SD repo's own `prices.csv` and `events_final.csv`: every
AR and CAR matches to the last digit and the placebo draws are identical (clinical AR(0) median
−1.367%).

## What changed from the San Diego version

- Hard-coded paths, SIC codes, dates and windows moved to `config.yaml`. Setting
  `universe.states: ["CA"]` with the old SIC list rebuilds a regional subsample.
- The market model, return panel and CAR windows live once in `market.py`; align, car and
  placebo share them instead of each keeping a copy.
- `sec.py` merges the older submission pages, so firms with more than ~1,000 filings keep their
  2019 to 2020 8-Ks (the SD scripts read only `filings.recent`).
- The User-Agent and API key come from the environment, not the code.
- The LLM cache is keyed by model, so changing models never mixes labels.
- Data is not committed (see `data/README.md`).

## Open data issues (data lead)

1. **Survivorship bias.** `company_tickers.json` lists only current filers. Firms acquired or
   delisted in 2019 to 2025 must be added from EDGAR's quarterly indices.
2. **Delisted prices.** yfinance lacks most delisted tickers. Check `price_coverage.csv`; use
   CRSP through WRDS if the gap is large.
3. **Label validity.** The kappa set (`validation/sd_manual100.csv`) is San Diego only. Hand-label
   a national sample of about 100 filings before relying on the national labels.
4. **Cost.** About 1,000 firms will mean tens of thousands of 7.01/8.01 filings. Run the classifier
   on a 50-firm slice first and extrapolate the API cost.

See `notes/decisions.md` for the decision log.
