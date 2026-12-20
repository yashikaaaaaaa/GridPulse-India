
import pandas as pd
import joblib

from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.multiclass import OneVsRestClassifier
from sklearn.preprocessing import MultiLabelBinarizer
from sklearn.svm import LinearSVC
from sklearn.pipeline import Pipeline
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, accuracy_score


ROOT = Path(__file__).resolve().parents[1]

DATA_PATH = ROOT / "agent" / "multi_intent_training_data.csv"
MODEL_PATH = ROOT / "models" / "multi_intent_classifier.joblib"


# STEP 1: Load dataset
print("\nLoading training data...")

data = pd.read_csv(DATA_PATH)
data = data.dropna(subset=["question", "intents"])

X = data["question"].astype(str)

labels = [
    [intent.strip() for intent in value.split("|")]
    for value in data["intents"].astype(str)
]

# STEP 2: Encode multiple labels
encoder = MultiLabelBinarizer()
y = encoder.fit_transform(labels)

print("Total examples:", len(X))
print("Intent categories:", list(encoder.classes_))


# STEP 3: Define model
def create_model():
    return Pipeline([
        (
            "tfidf",
            TfidfVectorizer(
                lowercase=True,
                ngram_range=(1, 2),
                sublinear_tf=True
            )
        ),
        (
            "classifier",
            OneVsRestClassifier(
                LinearSVC(
                    C=1.0,
                    class_weight="balanced",
                    random_state=42
                )
            )
        )
    ])


# STEP 4: Split data for evaluation
X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.25,
    random_state=42
)


# STEP 5: Train evaluation model
print("\nTraining evaluation model...")

evaluation_model = create_model()
evaluation_model.fit(X_train, y_train)


# STEP 6: Evaluate
print("\nEvaluating model...")

predictions = evaluation_model.predict(X_test)

print(
    "\nSubset accuracy:",
    round(accuracy_score(y_test, predictions), 4)
)

print("\nClassification report:")

print(
    classification_report(
        y_test,
        predictions,
        target_names=encoder.classes_,
        zero_division=0
    )
)


# STEP 7: Retrain final model on ALL examples
print("\nRetraining final model using all examples...")

final_model = create_model()
final_model.fit(X, y)


# STEP 8: Save model and encoder
MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)

joblib.dump(
    {
        "model": final_model,
        "label_encoder": encoder
    },
    MODEL_PATH
)

print("\nFinal multi-intent model saved!")
print("Training examples used:", len(X))
print("Model location:", MODEL_PATH)
