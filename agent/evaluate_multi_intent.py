
import pandas as pd

from pathlib import Path
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.multiclass import OneVsRestClassifier
from sklearn.preprocessing import MultiLabelBinarizer
from sklearn.svm import LinearSVC
from sklearn.pipeline import Pipeline
from sklearn.model_selection import train_test_split

from sklearn.metrics import (
    accuracy_score,
    classification_report,
    precision_score,
    recall_score,
    f1_score,
    hamming_loss,
    multilabel_confusion_matrix
)


ROOT = Path(__file__).resolve().parents[1]
DATA_PATH = ROOT / "agent" / "multi_intent_training_data.csv"


# STEP 1: Load and validate data
print("\nGRIDPULSE SVM MULTI-INTENT EVALUATION")
print("=" * 65)

data = pd.read_csv(DATA_PATH)
data = data.dropna(subset=["question", "intents"])

# Remove accidental header rows if present
data = data[
    (data["question"].str.lower() != "question") &
    (data["intents"].str.lower() != "intents")
]

X = data["question"].astype(str)

labels = [
    [intent.strip() for intent in value.split("|")]
    for value in data["intents"].astype(str)
]

encoder = MultiLabelBinarizer()
y = encoder.fit_transform(labels)

print("Total examples:", len(X))
print("Intent categories:", list(encoder.classes_))


# STEP 2: Define the SVM model
model = Pipeline([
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


# STEP 3: Split data
X_train, X_test, y_train, y_test = train_test_split(
    X,
    y,
    test_size=0.25,
    random_state=42
)

print("\nTraining examples:", len(X_train))
print("Testing examples:", len(X_test))


# STEP 4: Train evaluation model
print("\nTraining SVM evaluation model...")

model.fit(X_train, y_train)


# STEP 5: Generate predictions
predictions = model.predict(X_test)


# STEP 6: Calculate evaluation metrics
print("\n" + "=" * 65)
print("OVERALL EVALUATION METRICS")
print("=" * 65)

print(
    "Subset Accuracy:",
    round(accuracy_score(y_test, predictions), 4)
)

print(
    "Hamming Loss:",
    round(hamming_loss(y_test, predictions), 4)
)

for average in ["micro", "macro", "weighted"]:
    print(f"\n{average.upper()} METRICS")

    print(
        "Precision:",
        round(precision_score(
            y_test, predictions,
            average=average, zero_division=0
        ), 4)
    )

    print(
        "Recall:",
        round(recall_score(
            y_test, predictions,
            average=average, zero_division=0
        ), 4)
    )

    print(
        "F1-score:",
        round(f1_score(
            y_test, predictions,
            average=average, zero_division=0
        ), 4)
    )


# STEP 7: Per-intent classification report
print("\n" + "=" * 65)
print("PER-INTENT CLASSIFICATION REPORT")
print("=" * 65)

print(
    classification_report(
        y_test,
        predictions,
        target_names=encoder.classes_,
        zero_division=0
    )
)


# STEP 8: Multi-label confusion matrices
print("\n" + "=" * 65)
print("MULTI-LABEL CONFUSION MATRICES")
print("=" * 65)

matrices = multilabel_confusion_matrix(y_test, predictions)

for intent, matrix in zip(encoder.classes_, matrices):
    print(f"\nIntent: {intent}")
    print(matrix)

print("\nSVM evaluation completed.")
print("The existing saved model was not modified.")
