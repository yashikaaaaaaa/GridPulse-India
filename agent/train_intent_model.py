
from pathlib import Path

import joblib
import pandas as pd

from sklearn.model_selection import (
    train_test_split,
    StratifiedKFold,
    cross_val_score
)
from sklearn.pipeline import Pipeline
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.svm import LinearSVC
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix
)


# Project paths
ROOT = Path(__file__).resolve().parents[1]

DATA_PATH = ROOT / "agent" / "intent_training_data.csv"
MODEL_PATH = ROOT / "models" / "intent_classifier.joblib"


# Step 1: Load training data
data = pd.read_csv(DATA_PATH)

X = data["question"].astype(str)
y = data["intent"].astype(str)

print("=" * 65)
print("       GRIDPULSE INDIA - ML INTENT CLASSIFIER")
print("=" * 65)

print("\nTraining examples:", len(data))
print("\nIntent categories:")
print(y.value_counts())


# Step 2: Create the ML pipeline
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
            "svm",
            LinearSVC(
                C=1.0,
                class_weight="balanced",
                random_state=42
            )
        )
    ])


# Step 3: Split data for evaluation
X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.20,
    random_state=42,
    stratify=y
)


# Step 4: Train evaluation model
evaluation_model = create_model()

evaluation_model.fit(X_train, y_train)

predictions = evaluation_model.predict(X_test)


# Step 5: Evaluate the model
print("\n" + "=" * 65)
print("MODEL EVALUATION")
print("=" * 65)

accuracy = accuracy_score(y_test, predictions)

print(f"\nTest accuracy: {accuracy:.2%}")

print("\nClassification report:")
print(
    classification_report(
        y_test,
        predictions,
        zero_division=0
    )
)

labels = sorted(y.unique())

print("\nConfusion matrix:")
print(
    pd.DataFrame(
        confusion_matrix(y_test, predictions, labels=labels),
        index=labels,
        columns=labels
    )
)


# Step 6: Five-fold cross-validation
cross_validation = StratifiedKFold(
    n_splits=5,
    shuffle=True,
    random_state=42
)

cv_scores = cross_val_score(
    create_model(),
    X,
    y,
    cv=cross_validation,
    scoring="accuracy"
)

print("\n5-Fold Cross-Validation Scores:")
print(cv_scores)

print(f"Mean CV accuracy: {cv_scores.mean():.2%}")
print(f"CV standard deviation: {cv_scores.std():.2%}")


# Step 7: Train final model using all 50 examples
final_model = create_model()

final_model.fit(X, y)

# Save the trained model
MODEL_PATH.parent.mkdir(parents=True, exist_ok=True)

joblib.dump(final_model, MODEL_PATH)

print("\n" + "=" * 65)
print("FINAL MODEL SAVED")
print("=" * 65)

print("Model:", MODEL_PATH)
print("Training examples:", len(X))
print("Classes:", list(final_model.classes_))

print("\nGridPulse intent classifier training completed!")
