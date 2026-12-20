
import joblib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MODEL_PATH = ROOT / "models" / "multi_intent_classifier.joblib"

# Load the saved SVM model
saved = joblib.load(MODEL_PATH)

model = saved["model"]
encoder = saved["label_encoder"]


# Questions designed to test unseen wording
TEST_CASES = [
    (
        "Identify states where electricity supply fell short of demand",
        ["energy_shortage"]
    ),
    (
        "Which areas faced the largest power deficit?",
        ["energy_shortage"]
    ),
    (
        "Rank Indian states according to their maximum electricity load",
        ["peak_demand"]
    ),
    (
        "How much electricity could not be delivered during peak hours?",
        ["peak_demand"]
    ),
    (
        "Show output from coal and water-based power generation",
        ["fuel_generation"]
    ),
    (
        "List generating stations according to their monthly production",
        ["plant_generation"]
    ),
    (
        "Compare power station output with generation by fuel source",
        ["fuel_generation", "plant_generation"]
    ),
    (
        "Analyse state-level supply gaps alongside maximum demand",
        ["energy_shortage", "peak_demand"]
    ),
    (
        "Compare power production and electricity shortages",
        ["energy_shortage", "fuel_generation"]
    ),
    (
        "What is the capital of Japan?",
        ["unsupported"]
    ),
    (
        "Write a poem about the ocean",
        ["unsupported"]
    ),
    (
        "Explain how human digestion works",
        ["unsupported"]
    ),
]


def main():
    print("\nGRIDPULSE UNSEEN QUESTION EVALUATION")
    print("=" * 65)

    correct = 0

    for index, (question, expected) in enumerate(TEST_CASES, 1):

        prediction = model.predict([question])[0]

        predicted_intents = [
            encoder.classes_[i]
            for i, value in enumerate(prediction)
            if value == 1
        ]

        # Sort to compare labels independent of order
        expected_sorted = sorted(expected)
        predicted_sorted = sorted(predicted_intents)

        passed = expected_sorted == predicted_sorted

        if passed:
            correct += 1

        print(f"\nTest {index}: {'PASS' if passed else 'FAIL'}")
        print("Question:", question)
        print("Expected:", expected_sorted)
        print("Predicted:", predicted_sorted)

    total = len(TEST_CASES)

    print("\n" + "=" * 65)
    print("UNSEEN QUESTION TEST SUMMARY")
    print("=" * 65)
    print("Total questions:", total)
    print("Correct predictions:", correct)
    print("Incorrect predictions:", total - correct)
    print("Exact-match accuracy:", round(correct / total * 100, 2), "%")


if __name__ == "__main__":
    main()
