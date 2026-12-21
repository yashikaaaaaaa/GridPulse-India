
import asyncio
import re
import sys
import joblib

from pathlib import Path
from pprint import pprint

from fastmcp import Client


# ============================================================
# STEP 1: PROJECT PATHS AND MCP IMPORTS
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

MCP_PATH = ROOT / "mcp"

if str(MCP_PATH) not in sys.path:
    sys.path.insert(0, str(MCP_PATH))

from server import mcp


# ============================================================
# STEP 2: LOAD TRAINED SVM INTENT CLASSIFIER
# ============================================================

MODEL_PATH = ROOT / "models" / "multi_intent_classifier.joblib"

if not MODEL_PATH.exists():
    raise FileNotFoundError(
        f"Intent classifier not found: {MODEL_PATH}"
    )

saved_model = joblib.load(MODEL_PATH)

intent_model = saved_model["model"]
label_encoder = saved_model["label_encoder"]


# ============================================================
# STEP 3: DATASET-TO-TOOL MAPPING
# ============================================================

DATASET_TOOL_MAPPING = {

    "cea_power_supply_energy": {
        "energy_shortage": "query_energy_shortage"
    },

    "cea_power_supply_peak": {
        "peak_demand": "query_peak_demand"
    },

    "npp_monthly_generation_actual": {
        "fuel_generation": "query_generation_by_fuel",
        "plant_generation": "query_top_power_stations"
    },

    "npp_daily_generation_stations": {
        "plant_generation": "query_daily_station_generation"
    },

    "npp_daily_generation_units": {
        "plant_generation": "query_daily_unit_status"
    },

    "npp_daily_fuel_generation": {
        "fuel_generation": "query_daily_fuel_generation"
    }
}


# ============================================================
# STEP 4: INTENT CLASSIFICATION
# ============================================================

CONVERSATIONAL_FILLER = re.compile(
    r"\b(?:hey|hi|hello|please|could you|can you|would you|"
    r"will you|i was wondering if|i wonder if|i'd like to know|"
    r"i would like to know|could i see|can i see|show me|"
    r"tell me|give me|help me find|help me understand|"
    r"give me a quick look at)\b",
    re.IGNORECASE,
)


def normalize_conversational_question(question):
    """Reduce conversational phrasing while keeping the user's domain terms."""
    normalized = CONVERSATIONAL_FILLER.sub(" ", question)
    normalized = re.sub(
        r"\b(?:couldn't|could not|didn't|did not|cannot|can't) "
        r"(?:get|receive) (?:all|enough|the full amount of) "
        r"(?:the )?(?:power|electricity)(?: they needed)?\b",
        "energy shortage",
        normalized,
        flags=re.IGNORECASE,
    )
    normalized = re.sub(
        r"\b(?:demand|requirement) "
        r"(?:(?:was|is|has been) )?"
        r"(?:(?:not|never)|(?:wasn't|isn't|hasn't been)) "
        r"(?:fully |completely )?met\b",
        "energy shortage",
        normalized,
        flags=re.IGNORECASE,
    )
    normalized = re.sub(
        r"\b(?:power|electricity) supply (?:is )?(?:falling short|fell short|"
        r"comes up short|is short)\b",
        "energy shortage",
        normalized,
        flags=re.IGNORECASE,
    )
    normalized = re.sub(
        r"\b(?:power )?generators? (?:are |were )?"
        r"(?:producing|making|generating) (?:the )?most (?:electricity|power)\b",
        "top power stations",
        normalized,
        flags=re.IGNORECASE,
    )
    normalized = re.sub(
        r"\b(?:power|electricity) (?:gap|shortfall|deficit)\b",
        "energy shortage",
        normalized,
        flags=re.IGNORECASE,
    )
    normalized = re.sub(r"\bjuice\b", "electricity generation", normalized, flags=re.IGNORECASE)
    return re.sub(r"\s+", " ", normalized).strip()


def predict_intents(question):
    """
    Predict user intents using the trained SVM classifier.

    The saved label encoder returns tuples for the
    multi-label classifier. This function converts them
    into a normal list of intent strings.
    """

    prediction = intent_model.predict([normalize_conversational_question(question)])

    decoded_intents = label_encoder.inverse_transform(prediction)

    if len(decoded_intents) == 0:
        return []

    predicted_labels = decoded_intents[0]

    # Handle a single label returned as a string.
    if isinstance(predicted_labels, str):
        return [predicted_labels]

    # Handle multiple labels returned as a tuple or list.
    if isinstance(predicted_labels, (tuple, list, set)):
        return [
            str(label)
            for label in predicted_labels
            if label is not None
        ]

    # Handle other array-like return formats.
    if hasattr(predicted_labels, "tolist"):
        predicted_labels = predicted_labels.tolist()

        if isinstance(predicted_labels, str):
            return [predicted_labels]

        if isinstance(predicted_labels, (tuple, list)):
            return [
                str(label)
                for label in predicted_labels
                if label is not None
            ]

    return [str(predicted_labels)]


# ============================================================
# STEP 5: IDENTIFY DAILY OR MONTHLY TIME SCOPE
# ============================================================

def identify_time_scope(question):

    question = question.lower()

    daily_keywords = [
        "today",
        "daily",
        "day-wise",
        "yesterday",
        "this day",
        "current day",
        "daily generation",
        "today's generation",
        "under outage",
        "outage",
        "unit status",
        "running units",
        "station units"
    ]

    monthly_keywords = [
        "monthly",
        "month-wise",
        "this month",
        "last month",
        "monthly generation",
        "monthly demand",
        "monthly consumption"
    ]

    if any(keyword in question for keyword in daily_keywords):
        return "daily"

    if any(keyword in question for keyword in monthly_keywords):
        return "monthly"

    return "unspecified"


# ============================================================
# STEP 6: EXTRACT DATASETS FROM KNN DISCOVERY RESPONSE
# ============================================================

def extract_datasets(discovery_data):

    if not isinstance(discovery_data, dict):
        return []

    datasets = discovery_data.get("datasets")

    if datasets is None:
        datasets = discovery_data.get("results")

    if datasets is None:
        datasets = discovery_data.get("recommendations")

    if isinstance(datasets, dict):
        datasets = datasets.get("datasets", [])

    if not isinstance(datasets, list):
        return []

    return datasets


# ============================================================
# STEP 7: FILTER DATASETS USING INTENT AND TIME SCOPE
# ============================================================

def is_dataset_allowed(dataset_id, intent, time_scope):

    mapping = DATASET_TOOL_MAPPING.get(dataset_id, {})

    if intent not in mapping:
        return False

    daily_datasets = {
        "npp_daily_generation_stations",
        "npp_daily_generation_units",
        "npp_daily_fuel_generation"
    }

    monthly_datasets = {
        "npp_monthly_generation_actual"
    }

    if time_scope == "daily":
        return dataset_id in daily_datasets

    if time_scope == "monthly":
        return dataset_id in monthly_datasets

    if time_scope == "unspecified":
        return True

    return False


# ============================================================
# STEP 8: SELECT MCP TOOLS USING KNN RESULTS
# ============================================================

def select_tools(question, intents, datasets):

    selected_tools = []

    time_scope = identify_time_scope(question)

    for intent in intents:

        for dataset in datasets:

            if not isinstance(dataset, dict):
                continue

            dataset_id = dataset.get("dataset_id")

            if dataset_id is None:
                dataset_id = dataset.get("id")

            if dataset_id is None:
                continue

            if not is_dataset_allowed(
                dataset_id,
                intent,
                time_scope
            ):
                continue

            tool_mapping = DATASET_TOOL_MAPPING.get(
                dataset_id,
                {}
            )

            tool_name = tool_mapping.get(intent)

            if tool_name and tool_name not in selected_tools:

                selected_tools.append(tool_name)

                # Select the highest-ranked suitable
                # dataset for the current intent.
                break

    return selected_tools


# ============================================================
# STEP 9: MULTI-INTENT GRIDPULSE AGENT
# ============================================================

async def run_agent(question):

    response = {
        "success": False,
        "question": question,
        "intents": [],
        "time_scope": "unspecified",
        "discovered_datasets": [],
        "selected_tools": [],
        "results": [],
        "message": ""
    }

    # --------------------------------------------------------
    # VALIDATE QUESTION
    # --------------------------------------------------------

    if not isinstance(question, str) or not question.strip():

        response["message"] = "Please enter a valid question."

        return response

    question = question.strip()
    discovery_question = normalize_conversational_question(question)

    response["question"] = question

    print("\n" + "=" * 70)
    print("GRIDPULSE INDIA - MULTI-INTENT AGENT")
    print("=" * 70)

    print("\nQuestion:", question)

    # --------------------------------------------------------
    # 9.1: SVM INTENT CLASSIFICATION
    # --------------------------------------------------------

    print("\n" + "-" * 70)
    print("STEP 1: INTENT CLASSIFICATION")
    print("-" * 70)

    intents = predict_intents(question)

    print("\nPredicted intents:")
    pprint(intents)

    supported_intents = [
        intent
        for intent in intents
        if intent in [
            "energy_shortage",
            "peak_demand",
            "fuel_generation",
            "plant_generation"
        ]
    ]

    response["intents"] = supported_intents

    if not supported_intents:

        response["message"] = (
            "The question is outside the currently supported "
            "electricity analytics categories."
        )

        print("\n", response["message"])

        return response

    # --------------------------------------------------------
    # 9.2: IDENTIFY DAILY OR MONTHLY TIME SCOPE
    # --------------------------------------------------------

    time_scope = identify_time_scope(question)

    response["time_scope"] = time_scope

    print("\nDetected time scope:", time_scope)

    # --------------------------------------------------------
    # 9.3: CONNECT TO MCP SERVER
    # --------------------------------------------------------

    async with Client(mcp) as client:

        # ----------------------------------------------------
        # 9.4: KNN DATASET DISCOVERY
        # ----------------------------------------------------

        print("\n" + "-" * 70)
        print("STEP 2: DATASET DISCOVERY")
        print("-" * 70)

        try:

            discovery_result = await client.call_tool(
                "discover_datasets",
                {
                    "question": discovery_question,
                    "top_k": 3
                }
            )

            if discovery_result.is_error:

                response["message"] = (
                    "Dataset discovery failed."
                )

                print(response["message"])

                return response

            discovery_data = (
                discovery_result.structured_content or {}
            )

        except Exception as error:

            response["message"] = (
                f"Dataset discovery error: {str(error)}"
            )

            print(response["message"])

            return response

        datasets = extract_datasets(discovery_data)

        if not datasets:

            response["message"] = (
                "No relevant datasets were discovered."
            )

            print(response["message"])

            return response

        response["discovered_datasets"] = datasets

        print("\nDiscovered datasets:")
        pprint(datasets)

        # ----------------------------------------------------
        # 9.5: MCP TOOL SELECTION
        # ----------------------------------------------------

        print("\n" + "-" * 70)
        print("STEP 3: MCP TOOL SELECTION")
        print("-" * 70)

        selected_tools = select_tools(
            question,
            supported_intents,
            datasets
        )

        response["selected_tools"] = selected_tools

        if not selected_tools:

            response["message"] = (
                "No suitable MCP tools were selected "
                "for the discovered datasets."
            )

            print(response["message"])

            return response

        print("\nSelected MCP tools:")
        pprint(selected_tools)

        # ----------------------------------------------------
        # 9.6: EXECUTE MCP TOOLS
        # ----------------------------------------------------

        print("\n" + "-" * 70)
        print("STEP 4: MCP TOOL EXECUTION")
        print("-" * 70)

        successful_tools = 0

        for tool in selected_tools:

            print(f"\nExecuting MCP tool: {tool}")

            try:

                result = await client.call_tool(
                    tool,
                    {
                        "limit": 10
                    }
                )

                if result.is_error:

                    error_message = str(result)

                    response["results"].append({
                        "tool": tool,
                        "success": False,
                        "error": error_message
                    })

                    print("Tool execution failed:")
                    print(error_message)

                    continue

                # Retrieve structured MCP response.
                tool_data = result.structured_content

                # Fallback when structured content is absent.
                if tool_data is None:

                    tool_data = {
                        "text": str(result)
                    }

                # Store actual data for Translation
                # and frontend integration.
                response["results"].append({
                    "tool": tool,
                    "success": True,
                    "data": tool_data
                })

                successful_tools += 1

                print("\nMCP results:")
                pprint(tool_data)

            except Exception as error:

                error_message = str(error)

                response["results"].append({
                    "tool": tool,
                    "success": False,
                    "error": error_message
                })

                print(
                    f"Error executing {tool}: {error_message}"
                )

        # ----------------------------------------------------
        # 9.7: PREPARE FINAL STRUCTURED RESPONSE
        # ----------------------------------------------------

        response["success"] = (
            successful_tools > 0
            and successful_tools == len(selected_tools)
        )

        response["message"] = (
            f"Successfully executed {successful_tools} "
            f"out of {len(selected_tools)} selected MCP tools."
        )

        print("\n" + "=" * 70)
        print("GRIDPULSE AGENT EXECUTION SUMMARY")
        print("=" * 70)

        print("Intents:", supported_intents)
        print("Time scope:", time_scope)
        print("Selected tools:", selected_tools)
        print("Successful tools:", successful_tools)
        print("Total tools:", len(selected_tools))
        print("Success:", response["success"])

    # Return the actual MCP results to the caller.
    return response


# ============================================================
# STEP 10: RUN AGENT FROM TERMINAL
# ============================================================

if __name__ == "__main__":

    question = input(
        "\nEnter your electricity question: "
    ).strip()

    agent_response = asyncio.run(
        run_agent(question)
    )

    print("\n" + "=" * 70)
    print("STRUCTURED AGENT RESPONSE")
    print("=" * 70)

    print("Success:", agent_response["success"])
    print("Message:", agent_response["message"])

    print(
        "Number of returned results:",
        len(agent_response["results"])
    )

    print("\nReturned result data:")
    pprint(agent_response["results"])
