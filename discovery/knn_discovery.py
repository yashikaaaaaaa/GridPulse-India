
import duckdb
from pathlib import Path

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neighbors import NearestNeighbors


# ============================================================
# 1. PROJECT PATHS
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

DATABASE_FILE = ROOT / "data" / "processed" / "gridpulse.duckdb"


# ============================================================
# 2. DATASET METADATA CATALOGUE
# ============================================================

DATASET_METADATA = [

    # --------------------------------------------------------
    # DATASET 1: CEA ENERGY SHORTAGE
    # --------------------------------------------------------

    {
        "dataset_id": "cea_power_supply_energy",
        "table": "cea_energy",

        "description": (
            "CEA energy power supply position report. "
            "Electricity shortage, electricity shortages, "
            "power shortage, power shortages, energy shortage, "
            "energy shortages, energy deficit, energy deficits, "
            "electricity deficit, unmet electricity demand, "
            "unmet energy requirement, energy not supplied, "
            "power supply gap, energy requirement versus energy supplied, "
            "state wise electricity shortage, state wise energy deficit, "
            "monthly energy shortage percentage, energy requirement, "
            "energy supplied, energy availability, energy supply position, "
            "million units MU."
        ),

        "fields": [
            "geography",
            "energy_requirement_current",
            "energy_supplied_current",
            "energy_not_supplied_current",
            "energy_shortage_percentage_current"
        ]
    },


    # --------------------------------------------------------
    # DATASET 2: CEA PEAK DEMAND
    # --------------------------------------------------------

    {
        "dataset_id": "cea_power_supply_peak",
        "table": "cea_peak",

        "description": (
            "CEA peak power supply position report. "
            "Peak electricity demand, peak power demand, "
            "maximum electricity demand, maximum power load, "
            "state wise peak demand, highest peak demand, "
            "peak demand met, peak demand not met, "
            "unmet peak demand, peak shortage, "
            "peak demand shortage percentage, electricity load, "
            "power requirement, monthly peak demand, megawatts MW."
        ),

        "fields": [
            "geography",
            "peak_demand_current",
            "peak_met_current",
            "peak_demand_not_met_current",
            "peak_shortage_percentage_current"
        ]
    },


    # --------------------------------------------------------
    # DATASET 3: NPP MONTHLY GENERATION
    # --------------------------------------------------------

    {
        "dataset_id": "npp_monthly_generation_actual",
        "table": "npp_generation",

        "description": (
            "National Power Portal NPP monthly actual electricity "
            "generation report. Power plant generation, power station "
            "output, individual generating station production, "
            "plant wise generation, station wise generation, "
            "highest generating power plants, top electricity "
            "producing stations, fuel wise electricity generation, "
            "coal generation, thermal generation, hydro generation, "
            "natural gas generation, nuclear generation, "
            "renewable generation, sector wise generation, "
            "region wise generation, monthly actual generation, "
            "cumulative generation, plant load factor, "
            "monitored capacity, gigawatt hours GWh."
        ),

        "fields": [
            "state",
            "region",
            "sector",
            "record_name",
            "fuel_category",
            "record_type",
            "monthly_actual_generation_gwh",
            "cumulative_actual_generation_gwh",
            "monitored_capacity_mw"
        ]
    },


    # --------------------------------------------------------
    # DATASET 4: NPP DAILY STATION GENERATION
    # --------------------------------------------------------

    {
        "dataset_id": "npp_daily_generation_stations",
        "table": "npp_daily_generation_stations",

        "description": (
            "National Power Portal NPP daily electricity generation "
            "report for individual power stations and generating plants. "
            "Today's daily actual generation, today's generation output, "
            "daily station wise generation, power stations generating "
            "the most electricity today, top generating stations today, "
            "daily plant generation, station generation programme, "
            "daily monitored capacity, station wise daily performance, "
            "daily generation in million units MU."
        ),

        "fields": [
            "reporting_date",
            "region",
            "state",
            "sector",
            "station_name",
            "monitored_capacity_mw",
            "today_program_mu",
            "today_actual_mu",
            "fy_actual_mu",
            "capacity_under_outage_mw"
        ]
    },


    # --------------------------------------------------------
    # DATASET 5: NPP DAILY UNIT STATUS
    # --------------------------------------------------------

    {
        "dataset_id": "npp_daily_generation_units",
        "table": "npp_daily_generation_units",

        "description": (
            "National Power Portal NPP daily power station unit status "
            "and electricity generation report. Individual generating "
            "unit status, power station units under outage, units on "
            "outage, unit outage capacity, unavailable generating units, "
            "unit operational status, daily unit generation, unit number, "
            "expected synchronisation date, outage date, unit remarks, "
            "daily generation in million units MU."
        ),

        "fields": [
            "reporting_date",
            "region",
            "state",
            "station_name",
            "unit_number",
            "unit_status_indicator",
            "monitored_capacity_mw",
            "today_actual_mu",
            "capacity_under_outage_mw",
            "outage_date",
            "expected_sync_date",
            "remarks"
        ]
    },


    # --------------------------------------------------------
    # DATASET 6: NPP DAILY GENERATION AGGREGATES
    # --------------------------------------------------------

    {
        "dataset_id": "npp_daily_generation_aggregates",
        "table": "npp_daily_generation_aggregates",

        "description": (
            "National Power Portal NPP daily electricity generation "
            "aggregate report. Daily regional generation totals, "
            "state wise generation totals, sector wise generation, "
            "generation type summaries, daily electricity generation "
            "aggregates, regional and state electricity production."
        ),

        "fields": [
            "reporting_date",
            "region",
            "state",
            "record_type",
            "record_name",
            "today_program_mu",
            "today_actual_mu",
            "fy_actual_mu"
        ]
    },


    # --------------------------------------------------------
    # DATASET 7: NPP DAILY FUEL GENERATION
    # --------------------------------------------------------

    {
        "dataset_id": "npp_daily_fuel_generation",
        "table": "npp_daily_fuel_generation",

        "description": (
            "National Power Portal NPP daily electricity generation "
            "by fuel category. Today's daily generation by fuel type, "
            "daily coal generation, lignite generation, natural gas "
            "generation, diesel generation, nuclear generation, hydro "
            "generation, thermal generation, fuel wise daily electricity "
            "production, daily national electricity generation, "
            "current month generation and financial year generation. "
            "Includes thermal subtotal and Bhutan electricity imports."
        ),

        "fields": [
            "reporting_date",
            "fuel_group",
            "fuel_category",
            "record_type",
            "monitored_capacity_mw",
            "today_program_mu",
            "today_actual_mu",
            "current_month_actual_mu",
            "fy_actual_mu"
        ]
    }

]


# ============================================================
# 3. KNN DISCOVERY CLASS
# ============================================================

class GridPulseDiscovery:

    def __init__(self):

        self.descriptions = [
            dataset["description"]
            for dataset in DATASET_METADATA
        ]

        # Convert dataset descriptions into TF-IDF vectors.
        self.vectorizer = TfidfVectorizer(
            lowercase=True,
            stop_words="english",
            ngram_range=(1, 2),
            sublinear_tf=True
        )

        self.dataset_vectors = self.vectorizer.fit_transform(
            self.descriptions
        )

        # Train KNN using cosine distance.
        self.model = NearestNeighbors(
            n_neighbors=len(DATASET_METADATA),
            metric="cosine",
            algorithm="brute"
        )

        self.model.fit(self.dataset_vectors)

        print(
            f"GridPulse KNN Discovery initialized "
            f"with {len(DATASET_METADATA)} datasets."
        )


    # ========================================================
    # 4. DISCOVER RELEVANT DATASETS
    # ========================================================

    def discover(self, question, top_k=3):

        if not isinstance(question, str) or not question.strip():

            raise ValueError(
                "Please enter a valid electricity question."
            )

        if (
            isinstance(top_k, bool)
            or not isinstance(top_k, int)
            or not (1 <= top_k <= len(DATASET_METADATA))
        ):

            raise ValueError(
                f"top_k must be between 1 and {len(DATASET_METADATA)}."
            )

        query_vector = self.vectorizer.transform(
            [question.strip()]
        )

        # Handle questions with no vocabulary overlap.
        if query_vector.nnz == 0:

            return {
                "question": question,
                "message": "No matching electricity dataset found.",
                "results": []
            }

        distances, indices = self.model.kneighbors(
            query_vector,
            n_neighbors=top_k
        )

        results = []

        for distance, index in zip(
            distances[0],
            indices[0]
        ):

            similarity = float(1 - distance)

            dataset = DATASET_METADATA[index]

            results.append({

                "dataset_id": dataset["dataset_id"],

                "table": dataset["table"],

                "similarity_score": round(
                    similarity, 4
                ),

                "description": dataset["description"],

                "available_fields": dataset["fields"]

            })

        # Similarity is a ranking score, not a probability.
        MINIMUM_SIMILARITY = 0.05

        relevant_results = [
            result
            for result in results
            if result["similarity_score"] >= MINIMUM_SIMILARITY
        ]

        return {

            "question": question,

            "message": (
                "Dataset discovery completed."
                if relevant_results
                else "No sufficiently relevant dataset found."
            ),

            "results": relevant_results

        }


# ============================================================
# 5. VERIFY DATABASE AVAILABILITY
# ============================================================

def verify_database(results):

    if not DATABASE_FILE.exists():

        raise FileNotFoundError(
            f"GridPulse database not found: {DATABASE_FILE}"
        )

    con = duckdb.connect(
        str(DATABASE_FILE),
        read_only=True
    )

    try:

        available_tables = {
            row[0]
            for row in con.execute("SHOW TABLES").fetchall()
        }

        for item in results:

            table = item["table"]

            if table not in available_tables:

                item["database_status"] = "Table not found"
                item["available_records"] = 0

                continue

            count = con.execute(
                f'SELECT COUNT(*) FROM "{table}"'
            ).fetchone()[0]

            item["database_status"] = "Available"
            item["available_records"] = count

    finally:

        con.close()

    return results


# ============================================================
# 6. TEST QUESTIONS
# ============================================================

def run_tests():

    discovery = GridPulseDiscovery()

    test_questions = [

        # CEA energy
        "Which states have electricity shortages?",

        "Which states have the highest energy deficit?",

        "How much electricity energy was not supplied?",

        # CEA peak
        "Compare peak power demand across states.",

        "Which states have the highest peak demand?",

        # Monthly NPP
        "Show monthly electricity generation by fuel type.",

        "Which power plants generate the most electricity monthly?",

        # Daily NPP stations
        "Which power stations generated the most electricity today?",

        "Show daily station wise generation.",

        # Daily NPP units
        "Which power station units are under outage?",

        "Show generating units with outage capacity.",

        # Daily NPP fuel
        "Compare today's electricity generation across fuel categories.",

        "Show daily coal, hydro, nuclear and thermal generation.",

        # Daily aggregates
        "Show daily state wise electricity generation totals."

    ]

    for question in test_questions:

        print("\n" + "=" * 75)

        print("USER QUESTION:", question)

        response = discovery.discover(
            question,
            top_k=7
        )

        results = verify_database(
            response["results"]
        )

        print("\nMESSAGE:", response["message"])

        if not results:

            print("No relevant datasets discovered.")

            continue

        print("\nDISCOVERY RESULTS:")

        for result in results:

            print("\nDataset:", result["dataset_id"])

            print("Table:", result["table"])

            print(
                "Similarity:",
                result["similarity_score"]
            )

            print(
                "Database status:",
                result["database_status"]
            )

            print(
                "Available records:",
                result["available_records"]
            )

            print(
                "Fields:",
                ", ".join(result["available_fields"])
            )


# ============================================================
# 7. MAIN PROGRAM
# ============================================================

if __name__ == "__main__":

    print("\n")
    print("=" * 75)
    print("              GRIDPULSE INDIA")
    print("             KNN DISCOVERY ENGINE")
    print("=" * 75)

    run_tests()

    print("\n" + "=" * 75)
    print("DISCOVERY TESTING COMPLETED.")
    print("=" * 75)
