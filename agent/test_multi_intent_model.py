
import joblib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

MODEL_PATH = ROOT / "models" / "multi_intent_classifier.joblib"

saved = joblib.load(MODEL_PATH)

model = saved["model"]
encoder = saved["label_encoder"]


test_questions = [
    "Compare energy shortages and peak demand across states",
    "Show hydro generation and thermal generation",
    "Find the top power stations and compare their output",
    "Analyse energy shortages, peak demand and fuel generation",
    "Which states have the highest electricity deficit?",
    "Tell me a joke",
    "Explain photosynthesis",
    "Compare plant generation with energy shortages"
]


print("\nGRIDPULSE MULTI-INTENT MODEL TEST")
print("=" * 65)

for question in test_questions:

    prediction = model.predict([question])[0]

    predicted_intents = encoder.inverse_transform(
        prediction.reshape(1, -1)
    )[0]

    print("\nQuestion:", question)
    print("Predicted intents:", list(predicted_intents))

    if len(predicted_intents) == 0:
        print("No supported intent detected.")

print("\nTesting completed.")
