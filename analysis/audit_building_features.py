from pathlib import Path

import pandas as pd

from modeling_features import load_training_frame

DATA_PATH = Path("data/processed/yerevan_rentals_modeling.csv")

frame = load_training_frame(DATA_PATH)

for column in ("building_type", "construction_type", "is_new_build", "renovation_condition"):
    if column not in frame:
        print(f"\\n{column}: column missing")
        continue
    print(f"\\n{column} coverage")
    print(frame[column].fillna("Unknown").value_counts(dropna=False).to_string())

if {"construction_type", "is_new_build"}.issubset(frame.columns):
    print("\\nConstruction type x new-build status")
    print(pd.crosstab(
        frame["construction_type"].fillna("Unknown"),
        frame["is_new_build"].fillna("Unknown"),
    ).to_string())
