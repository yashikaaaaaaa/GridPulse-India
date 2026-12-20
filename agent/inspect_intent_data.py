from pathlib import Path
import pandas as pd

BASE_DIR = Path(__file__).resolve().parents[1]
AGENT_DIR = BASE_DIR / "agent"

files = [
    "intent_training_data.csv",
    "multi_intent_training_data.csv"
]

for filename in files:
    file_path = AGENT_DIR / filename

    print("\n" + "=" * 60)
    print("FILE:", filename)
    print("=" * 60)

    if not file_path.exists():
        print("File not found.")
        continue

    df = pd.read_csv(file_path)

    print("Rows:", len(df))
    print("Columns:", df.columns.tolist())

    label_column = "intent" if "intent" in df.columns else "intents"

    print("\nIntent labels:")
    print(df[label_column].value_counts(dropna=False).to_string())

    print("\nFirst 5 examples:")
    print(df.head(5).to_string(index=False))