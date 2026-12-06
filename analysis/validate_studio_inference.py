from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]

DATA_FILE = ROOT / "data/processed/all_sources_normalized.csv"
ISSUES_FILE = ROOT / "data/processed/normalization_issues.csv"

df = pd.read_csv(DATA_FILE)

print("\nSTUDIO INFERENCE VALIDATION")
print("Total listings:", len(df))
print("Missing room counts:", df["rooms"].isna().sum())

if ISSUES_FILE.exists():
    issues = pd.read_csv(ISSUES_FILE)

    studio_issues = issues[
        issues["issue"] == "rooms_inferred_from_studio_text"
    ]

    print("Studio inferences recorded:", len(studio_issues))
else:
    print("Normalization issues file not found.")

print("\nROOM COUNT DISTRIBUTION")
print(df["rooms"].value_counts(dropna=False).sort_index())
