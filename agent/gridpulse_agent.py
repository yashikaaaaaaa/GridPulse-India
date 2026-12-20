
import asyncio
import sys
from pathlib import Path
from pprint import pprint

import joblib

ROOT = Path(__file__).resolve().parents[1]

sys.path.insert(0, str(ROOT / "mcp"))

from fastmcp import Client
from server import mcp


# Load trained ML model
MODEL_PATH = ROOT / "models" / "intent_classifier.joblib"
intent_model = joblib.load(MODEL_PATH)


# Map ML predictions to existing MCP tools
TOOL_MAPPING = {
    "energy_shortage": "query_energy_shortage",
    "peak_demand": "query_peak_demand",
    "fuel_generation": "query_generation_by_fuel",
    "plant_generation": "query_top_power_stations"
}


def predict_intent(question):

    prediction = intent_model.predict([question])[0]

    scores = intent_model.decision_function([question])[0]

    sorted_scores = sorted(scores, reverse=True)

    margin = float(sorted_scores[0] - sorted_scores[1])

    return prediction, margin


async def run_agent(question):

    print("\n" + "=" * 65)
    print("              GRIDPULSE INDIA ML AGENT")
    print("=" * 65)

    print("\nUSER QUESTION:", question)

    # STEP 1: ML intent prediction
    print("\nSTEP 1: ML INTENT CLASSIFICATION")

    intent, margin = predict_intent(question)

    print("Predicted intent:", intent)
    print("Decision margin:", round(margin, 4))

    # Conservative prototype rejection threshold
    if intent == "unsupported":
        print("\nThis question is outside GridPulse's supported tasks.")
        return

    if margin < 0.20:
        print("\nThe model is uncertain about this question.")
        print("Please rephrase it more specifically.")
        return

    # STEP 2: Select MCP tool using ML prediction
    selected_tool = TOOL_MAPPING.get(intent)

    if selected_tool is None:
        print("\nNo MCP tool is registered for this intent.")
        return

    print("\nSTEP 2: ML-BASED TOOL SELECTION")
    print("Selected MCP tool:", selected_tool)

    # STEP 3: Connect to MCP server
    async with Client(mcp) as client:

        print("\nSTEP 3: KNN DATASET DISCOVERY")

        discovery = await client.call_tool(
            "discover_datasets",
            {
                "question": question,
                "top_k": 3
            }
        )

        if discovery.is_error:
            print("Dataset discovery failed.")
            return

        discovery_data = discovery.structured_content or {}

        print("Dataset discovery completed.")

        for dataset in discovery_data.get("datasets", []):
            print(
                "-",
                dataset["dataset_id"],
                "| Similarity:",
                round(dataset["similarity_score"], 4)
            )

        # STEP 4: Execute actual MCP query
        print("\nSTEP 4: MCP TOOL EXECUTION")

        result = await client.call_tool(
            selected_tool,
            {"limit": 10}
        )

        if result.is_error:
            print("MCP execution failed.")
            print(result)
            return

        print("\nSTEP 5: GRIDPULSE RESULTS")
        print("-" * 65)

        if result.structured_content:
            pprint(result.structured_content)
        else:
            print(result)

        print("\nGridPulse ML Agent execution completed!")


if __name__ == "__main__":

    question = input("\nAsk GridPulse a question: ").strip()

    if not question:
        print("Please enter a question.")
    else:
        asyncio.run(run_agent(question))
