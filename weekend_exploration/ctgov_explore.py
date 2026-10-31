"""Explore ClinicalTrials.gov: for each disease, how many industry trials posted results,
and how many of those report participants by race, sex and age.

Run:  python ctgov_explore.py
Out:  out/ctgov_trials.csv   (one row per trial)
      out/ctgov_summary.csv  (one row per disease)
"""
import time
from pathlib import Path

import pandas as pd
import requests

API = "https://clinicaltrials.gov/api/v2/studies"
DISEASES = [
    "sickle cell disease", "lupus", "HIV", "opioid use disorder", "endometriosis",
    "Alzheimer disease", "obesity", "type 2 diabetes", "multiple sclerosis", "cystic fibrosis",
]
MAX_TRIALS_PER_DISEASE = 100  # enough to judge coverage
OUT = Path("out")


def fetch_trials(disease):
    """Industry-sponsored Phase 2/3 interventional trials that posted results."""
    params = {
        "query.cond": disease,
        "filter.advanced": "AREA[LeadSponsorClass]INDUSTRY AND (AREA[Phase]PHASE2 OR AREA[Phase]PHASE3)",
        "aggFilters": "results:with",
        "pageSize": 100,
        "countTotal": "true",
    }
    studies, total = [], None
    while len(studies) < MAX_TRIALS_PER_DISEASE:
        r = requests.get(API, params=params, timeout=60)
        r.raise_for_status()
        js = r.json()
        total = js.get("totalCount", total)
        studies += js.get("studies", [])
        token = js.get("nextPageToken")
        if not token:
            break
        params["pageToken"] = token
        time.sleep(0.3)
    return studies[:MAX_TRIALS_PER_DISEASE], total


def total_group_id(module):
    """Baseline tables have one column per arm plus a 'Total' column."""
    for g in module.get("groups", []):
        if g.get("title", "").strip().lower() == "total":
            return g["id"]
    groups = module.get("groups", [])
    return groups[-1]["id"] if groups else None


def category_counts(measure, gid):
    """{category title: count} for the Total column of one baseline measure."""
    counts = {}
    for cls in measure.get("classes", []):
        for cat in cls.get("categories", []):
            title = cat.get("title") or cls.get("title") or ""
            for m in cat.get("measurements", []):
                if m.get("groupId") == gid:
                    try:
                        counts[title] = counts.get(title, 0) + float(m["value"])
                    except (KeyError, ValueError):
                        pass
    return counts


def share(counts, words, exclude=()):
    total = sum(counts.values())
    if not total:
        return None
    hit = sum(v for k, v in counts.items()
              if any(w in k.lower() for w in words) and not any(x in k.lower() for x in exclude))
    return round(hit / total, 3)


def parse_trial(study, disease):
    proto = study.get("protocolSection", {})
    base = study.get("resultsSection", {}).get("baselineCharacteristicsModule", {})
    gid = total_group_id(base)
    row = {
        "disease": disease,
        "nct_id": proto.get("identificationModule", {}).get("nctId"),
        "sponsor": proto.get("sponsorCollaboratorsModule", {}).get("leadSponsor", {}).get("name"),
        "phases": ",".join(proto.get("designModule", {}).get("phases", [])),
        "has_race": False, "share_black": None,
        "has_ethnicity": False, "share_hispanic": None,
        "has_sex": False, "share_female": None,
        "has_age_65": False, "share_65_plus": None,
    }
    for m in base.get("measures", []):
        title = m.get("title", "").lower()
        counts = category_counts(m, gid)
        if not counts:
            continue
        if "race" in title and not row["has_race"]:
            row["has_race"] = True
            row["share_black"] = share(counts, ["black"])
        if "ethnicity" in title and not row["has_ethnicity"]:
            row["has_ethnicity"] = True
            row["share_hispanic"] = share(counts, ["hispanic or latino"], exclude=["not hispanic"])
        if title.startswith("sex") and not row["has_sex"]:
            row["has_sex"] = True
            row["share_female"] = share(counts, ["female"])
        if "age" in title and "categorical" in title and not row["has_age_65"]:
            row["has_age_65"] = True
            row["share_65_plus"] = share(counts, [">=65", "≥65", "65 years and over", "> 65"])
    return row


def main():
    OUT.mkdir(exist_ok=True)
    rows, summary = [], []
    for d in DISEASES:
        studies, total = fetch_trials(d)
        trial_rows = [parse_trial(s, d) for s in studies]
        rows += trial_rows
        df = pd.DataFrame(trial_rows)
        summary.append({
            "disease": d,
            "industry_trials_with_results": total,
            "sampled": len(df),
            "pct_report_race": round(df["has_race"].mean(), 2) if len(df) else None,
            "pct_report_sex": round(df["has_sex"].mean(), 2) if len(df) else None,
            "pct_report_age_65": round(df["has_age_65"].mean(), 2) if len(df) else None,
            "median_share_black": df["share_black"].median() if len(df) else None,
            "median_share_female": df["share_female"].median() if len(df) else None,
        })
        print(f"{d}: {total} trials with results, sampled {len(df)}")
    pd.DataFrame(rows).to_csv(OUT / "ctgov_trials.csv", index=False)
    pd.DataFrame(summary).to_csv(OUT / "ctgov_summary.csv", index=False)
    print("Saved out/ctgov_trials.csv and out/ctgov_summary.csv")


if __name__ == "__main__":
    main()
