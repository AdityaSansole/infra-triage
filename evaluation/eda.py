"""Compare simulation assumptions to user-reviewed case history."""
import pandas as pd
from triage.data import samples, METRICS


def summarize(df):
    print("Rows:", len(df), "exact duplicates:", df.duplicated().sum())
    print("Missing:", df.isna().sum().to_dict())
    print(df.groupby("label")[METRICS].median().round(1))
    print(df.groupby(["label", "message"]).size().sort_values(ascending=False).head(10))
    print(df[METRICS].corr(method="spearman").round(2))


if __name__ == "__main__":
    print("Synthetic training set")
    summarize(samples())
    from api import history
    rows = history(1000)
    if rows:
        print("Local snapshots. Labels are model predictions. Keep this output private.")
        df = pd.DataFrame([dict(**r["evidence"], label=r["result"]["prediction"] or "unscored")
                           for r in rows]).drop(columns="details", errors="ignore")
        df[METRICS] = df[METRICS].astype(float)
        for source, group in df.groupby("source"):
            print(source)
            summarize(group)
