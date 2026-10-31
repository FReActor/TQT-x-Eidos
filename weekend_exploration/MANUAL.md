# Weekend exploration manual (Oct 31 – Nov 1)

**Goal:** find out which humanities angle has data we can actually get and link to the stock market. Nothing here has to be polished. What we need on Monday is an honest answer to "was this easy, doable or too hard?"

For every disease you explore, we want to link three things:

1. **Who the patients are, who was tested, and who pays:** race, sex, age, income or insurance
2. **The trial:** did it pass or fail, which company ran it, and when was the result announced
3. **The stock reaction:** how much the company's market value moved on the news

## Step 0: Setup (30 minutes)

Run these in PowerShell, one line at a time:

```
git clone <repo url>
cd <repo folder>
git checkout -b <your-name>
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r weekend_exploration/requirements.txt
```

Open `weekend_exploration/price_event.py` and replace `your_email@ucsd.edu` in `HEADERS` with your own email. The SEC requires a real contact email.

## Step 1: Pick your track and 1 or 2 diseases

We split by **question and data source**, not by demographic variable. Race, sex and age show up in every track. Each track asks a different "who":

| Person | Track | Question | Main data sources |
|---|---|---|---|
| 1 | **Who gets sick** (patients) | Who are the real patients of each disease, by race, sex and age? | CDC and NIH disease pages, published prevalence studies |
| 2 | **Who gets tested** (evidence) | Who were the trial participants, and how far do they differ from the real patients? | ClinicalTrials.gov results, FDA Drug Trials Snapshots, journal papers |
| 3 | **Who pays** (money) | How much does the drug cost, who pays for it (Medicaid, Medicare), and did the 2023 Medicare price negotiations hit some drugs harder? | KFF, MEPS, CMS, news and ICER reports |

Tracks 1 and 2 combine into a **representation gap**: the share of Black patients in trials minus their share among real patients, for example. That gap can become a research variable.

**Optional extra tracks** for anyone with spare time:

- **4. Where patients live (geography):** do patients cluster in the South, rural areas or low-income counties, and where are the trial sites? ClinicalTrials.gov lists each trial's site locations, so this can be mapped.
- **5. Who gets ignored (attention):** compare each disease's burden (deaths, patient count) with research effort (number of trials, NIH funding from NIH RePORTER). Which diseases are heavy but under-researched, and does the market value them lower too?

Choose diseases where your track shows a clear contrast. The 10 diseases already in `disease_profile.csv` are only a suggestion, so add or replace rows freely. Other ideas are welcome too.

## Step 2: Find the data for your track

Fill your numbers into `disease_profile.csv` (add columns if you need them), **always with a source link**.

- **Track 1, who gets sick:** search Google Scholar for "<disease> prevalence by race" or "by sex", and check CDC and NIH disease pages. Record the US patient count too, because it's the denominator for value per patient.
- **Track 2, who gets tested:**
    - **By hand:** go to clinicaltrials.gov, enter the disease under Condition, filter to "With results", open a trial, go to the **Results** tab, and find **Baseline Characteristics**. It lists participants by sex, age, race and ethnicity.
    - **By code:** `python weekend_exploration/ctgov_explore.py` pulls those tables for hundreds of industry trials. `out/ctgov_summary.csv` shows what share of trials report race (`pct_report_race`), sex and age.
    - **For approved drugs:** search fda.gov for "Drug Trials Snapshots" plus the drug name. Since 2015 it gives the share of women, each race and over-65s in the key trials.
    - **Limits to note:** only trials that posted results have data, some trials (often outside the US) skip race, and race categories vary.
- **Track 3, who pays:** KFF (kff.org) for Medicaid enrollment and drug spending, MEPS (meps.ahrq.gov) for spending by insurance type, CMS for the Medicare negotiation drug list, and news or ICER reports for list prices.

**Feel free to write your own code for your track!** A scraper, an API call or a chart all count. Put it in `weekend_exploration/<your-name>/` on your branch.

## Step 3: Find 1 or 2 trial announcements

1. Search Google for `<disease> phase 3 met primary endpoint`, or use EDGAR full-text search (efts.sec.gov/LATEST/search-index). Alternatively, pick a sponsor company from `out/ctgov_trials.csv`.
2. Prefer **small or mid-size US-listed biotechs**: one trial barely moves a giant like Pfizer.
3. Note the company, ticker, announcement date and time, and the press release link.

## Step 4: Measure the stock reaction

Add one row per announcement to `weekend_exploration/events.csv`, and delete the example row:

| Column | What to fill in |
|---|---|
| `person` | Your name |
| `disease` | Spelled exactly as in `disease_profile.csv` |
| `company` | Company name |
| `ticker` | e.g. VRTX (required) |
| `event_date` | YYYY-MM-DD, the **first trading day the market could react** (if announced after 4 pm ET, use the next trading day; required) |
| `headline` | One line (optional) |
| `source_url` | Press release link |
| `patients_us` | US patient count (optional; needed for value per patient) |

Then run:

```
cd weekend_exploration
python price_event.py
```

Open `out/event_values.csv`:

- `car_m1_p1`: the stock's move beyond the XBI biotech index over days −1 to +1 (0.22 = 22%)
- `dollar_change_usd`: that move in dollars of market value
- `usd_per_patient`: dollar change divided by US patients, the market's implied value per patient

If `status` isn't "ok" (for example a delisted stock or a missing share count), keep the row and write down what happened. That's useful information too.

## Step 5: Bring this to Monday's meeting

Push your branch and open a PR. Then answer these four questions for your track:

1. **Found it?** What data did you get, and from where?
2. **Quality?** Year, precision, and how many diseases are missing
3. **Linkable?** Could you find the trial announcement and the stock prices?
4. **Rating:** easy, doable or too hard, plus one sentence on how it felt to work with

## Known caveats

- The code was written in one pass and hasn't been run against the live websites yet. If something breaks, note the error message and share it in the group chat.
- No API key is needed.
- Don't commit the `out/` folder.
