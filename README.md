# Who Gets Tested, and Does Wall Street Care?

An event study of FDA novel drug approvals (2019–2024) that asks whether the stock market rewards or
penalizes companies whose pivotal trials under-represent the patients the drug is meant for.

A student research project from the **TQT (Triton Quantitative Trading) x Eidos** collaboration at UC San Diego.

## Question

Clinical trials often enroll fewer Black, Hispanic, female or older patients than the disease affects.
We measure that gap for each approved drug and test whether the approval-day stock reaction depends on it.

- **Participation-to-prevalence ratio (PPR)** = a group's share of trial participants ÷ its share of
  patients with the disease. PPR < 1 means the group is under-represented.
- **Market reaction** = cumulative abnormal return CAR[-1,+1] around the FDA approval date, from a
  market model (XBI benchmark, 120-trading-day estimation window, days -150 to -31).
- **Sample**: FDA CDER novel approvals 2019–2024 whose sponsor is US-listed, under $10B market cap and
  not big pharma (107 events), where a single approval can move the stock.

Main regression:

```
CAR_i = a + b * PPR_i + g1 * log(market cap_i) + g2 * product_dependence_i
        + disease-group FE + year FE + e_i
```

with HC1 robust standard errors, plus winsorized, median-regression, alternative-window and
permutation-placebo checks.

## Finding (short version)

Approvals earn a positive abnormal return (median CAR[-1,+1] +2.9%, 62% of events positive), and under-representation in trials does not come
with a measurable market penalty: the PPR coefficient is small and not significant in every
specification. Under-representation and positive returns **coexist**; with about 50 events that have
a usable PPR, the study cannot rule out a modest effect. The approval date is also not when trial
demographics first become public, which limits what the test can say (see the paper's limitations).

## Repository layout

```
draft2/
  a_market_model_car.py     market-model CAR[-1,+1], [0,+1], [-1,+5] and SCAR for each event
  a_regression.py           Table 1 (descriptives) and Table 2 (CAR on PPR + controls), robustness, figures
  fig_paper.py              paper Figures 1 and 2
  fig1_car_distribution.py  CAR distribution figure
  paper_style.py            shared figure style
  event_controls.csv        hand-coded product dependence and disease group per event, with sources
  shares_fill_nov26.csv     trial and patient demographic shares with source URLs (FDA Drug Trials
                            Snapshots, disease prevalence literature)
  crsp_pull_nov18.csv       tickers/dates that needed CRSP prices (delisted sponsors)
  out/                      derived CAR estimates and summary
data_prep/
  fda_sponsors_2019_2024.csv  sponsor, ticker and listing status for every 2019–2024 novel approval
  events_fda*.csv             event lists used for price pulls
  wrds_fetch.py               pulls CRSP daily prices for delisted tickers (needs your own WRDS account)
```

## Data sources

- FDA Novel Drug Approvals lists and Drug Trials Snapshots (trial demographics)
- ClinicalTrials.gov (trial records, linked by NCT ID)
- Published prevalence studies and CDC/NIH statistics (patient demographics); each share has a source URL
- Stock prices from Yahoo Finance; CRSP (via WRDS) only for delisted tickers

**CRSP/WRDS data is licensed and is not included in this repository.** `wrds_fetch.py` writes it to a local,
gitignored `data/` folder, and only derived statistics (CARs, model parameters) are committed.

## Reproduce

```
pip install -r requirements.txt
cd draft2
python a_market_model_car.py <drugs workbook.xlsx>
python a_regression.py <drugs workbook.xlsx> --fill shares_fill_nov26.csv
python fig_paper.py <drugs workbook.xlsx> --market-model
```

The drugs workbook (one row per approval: ticker, event date, market cap, indication, CAR from draft 1)
is the team's working spreadsheet and is not included yet. Python 3.10+.

## Team

Charles Cheng, Keenan, Saket Bhanvadia. Built on the infrastructure of an earlier study,
[sd_biotech_event_study](https://github.com/FReActor/sd_biotech_event_study).
