"""Check LLM labels against hand labels with Cohen's kappa (was Day_6_kappa).

Run: python -m biotech_es.validate [path/to/hand_labels.csv]
The CSV needs `my_label` and `llm_label` columns. validation/sd_manual100.csv is the SD set;
add a national hand-labelled sample before trusting the national labels.
"""

import sys

import pandas as pd
from sklearn.metrics import classification_report, cohen_kappa_score, confusion_matrix

from . import config


def main(path=config.ROOT / "validation" / "sd_manual100.csv"):
    labels = config.load()["classify"]["labels"]
    df = pd.read_csv(path)
    df["my_label"] = df["my_label"].str.upper().str.replace("OTHERS", "OTHER")
    df["llm_label"] = df["llm_label"].str.upper().str.split().str[0]

    print(f"Cohen's kappa: {cohen_kappa_score(df['my_label'], df['llm_label']):.3f}")
    print(f"Raw agreement: {(df['my_label'] == df['llm_label']).mean():.1%}\n")
    cm = confusion_matrix(df["my_label"], df["llm_label"], labels=labels)
    print("Rows = hand label, columns = LLM label")
    print(pd.DataFrame(cm, index=labels, columns=labels))
    print("\n", classification_report(df["my_label"], df["llm_label"], labels=labels, zero_division=0))


if __name__ == "__main__":
    main(*sys.argv[1:])
