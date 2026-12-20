
from fastapi import FastAPI

app = FastAPI(
    title="GridPulse India API",
    description="Backend API for the GridPulse electricity intelligence platform",
    version="1.0.0"
)


@app.get("/")
def home():
    return {
        "project": "GridPulse India",
        "message": "Welcome to GridPulse API",
        "status": "running"
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "application": "GridPulse India"
    }


@app.get("/api/v1/modules")
def get_modules():
    return {
        "modules": [
            {
                "name": "Discovery",
                "model": "KNN",
                "purpose": "Government dataset discovery"
            },
            {
                "name": "Translation",
                "model": "SVM",
                "purpose": "User intent classification"
            },
            {
                "name": "Execution",
                "model": "Random Forest",
                "purpose": "Electricity demand forecasting"
            }
        ]
    }
