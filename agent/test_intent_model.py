
from pathlib import Path
import joblib

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "intent_classifier.joblib"

model = joblib.load(MODEL_PATH)

test_questions = [
    "Which states have the highest electricity shortages?",
    "Compare peak demand across Indian states",
    "Show electricity generation from hydro and thermal",
    "Which power stations produce the most electricity?",
    "Tell me a joke",
    "What is the difference between energy shortage and peak demand?"
]

print("\nGRIDPULSE SVM INTENT TEST")
print("=" * 60)

for question in test_questions:

    predicted_intent = model.predict([question])[0]

    decision_scores = model.decision_function([question])[0]

    confidence_margin = sorted(decision_scores)[-1] - sorted(decision_scores)[-2]

    print("\nQuestion:", question)
    print("Predicted intent:", predicted_intent)
    print("Decision margin:", round(float(confidence_margin), 4))
