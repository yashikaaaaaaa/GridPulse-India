
from pathlib import Path
import sys
import duckdb


# --------------------------------------------------
# 1. PROJECT PATH CONFIGURATION
# --------------------------------------------------

BASE_DIR = Path(__file__).resolve().parents[1]
DATABASE_PATH = BASE_DIR / "data" / "processed" / "gridpulse.duckdb"

if str(BASE_DIR) not in sys.path:
    sys.path.insert(0, str(BASE_DIR))


# --------------------------------------------------
# 2. IMPORT DISCOVERY ENGINE
# --------------------------------------------------

from discovery.knn_discovery import GridPulseDiscovery


# --------------------------------------------------
# 3. GRIDPULSE QUERY ENGINE
# --------------------------------------------------

class GridPulseQueryEngine:

    def __init__(self):
        self.discovery = GridPulseDiscovery()

        if not DATABASE_PATH.exists():
            raise FileNotFoundError(
                f"GridPulse database not found: {DATABASE_PATH}"
            )

    # --------------------------------------------------
    # DATASET DISCOVERY
    # --------------------------------------------------

    def discover_dataset(self, question):

        discovery_output = self.discovery.discover(
            question,
            top_k=3
        )

        return discovery_output.get("results", [])

    # --------------------------------------------------
    # QUESTION INTENT IDENTIFICATION
    # --------------------------------------------------

    def identify_intent(self, question):

        question = question.lower()

        if any(word in question for word in [
            "shortage", "shortages", "shortfall",
            "energy deficit", "energy not supplied"
        ]):
            return "energy_shortage"

        if any(word in question for word in [
            "peak demand", "peak power",
            "maximum demand", "peak load"
        ]):
            return "peak_demand"

        if any(word in question for word in [
            "fuel", "thermal", "hydro",
            "natural gas", "generation by type"
        ]):
            return "fuel_generation"

        if any(word in question for word in [
            "plant", "power station",
            "power plants", "stations"
        ]):
            return "plant_generation"

        return "unsupported"

    # --------------------------------------------------
    # SQL QUERY DEFINITIONS
    # --------------------------------------------------

    def get_query(self, intent):

        queries = {

            "energy_shortage": """
                SELECT
                    geography,
                    reporting_month,
                    energy_requirement_current,
                    energy_supplied_current,
                    energy_not_supplied_current,
                    energy_shortage_percentage_current
                FROM cea_energy
                WHERE geography_type = 'state_or_ut'
                  AND energy_shortage_percentage_current IS NOT NULL
                ORDER BY energy_shortage_percentage_current DESC
                LIMIT ?
            """,

            "peak_demand": """
                SELECT
                    geography,
                    reporting_month,
                    peak_demand_current,
                    peak_met_current,
                    peak_demand_not_met_current,
                    peak_shortage_percentage_current
                FROM cea_peak
                WHERE geography_type = 'state_or_ut'
                  AND peak_demand_current IS NOT NULL
                ORDER BY peak_demand_current DESC
                LIMIT ?
            """,

            "fuel_generation": """
                SELECT
                    reporting_period,
                    fuel_category,
                    SUM(monthly_actual_generation_gwh)
                        AS total_monthly_generation_gwh,
                    SUM(cumulative_actual_generation_gwh)
                        AS total_cumulative_generation_gwh,
                    COUNT(*) AS contributing_records
                FROM npp_generation
                WHERE record_type = 'sector_fuel_summary'
                  AND monthly_actual_generation_gwh IS NOT NULL
                GROUP BY reporting_period, fuel_category
                ORDER BY total_monthly_generation_gwh DESC
                LIMIT ?
            """,

            "plant_generation": """
                SELECT
                    reporting_period,
                    state,
                    record_name,
                    fuel_category,
                    monitored_capacity_mw,
                    monthly_actual_generation_gwh,
                    cumulative_actual_generation_gwh
                FROM npp_generation
                WHERE record_type = 'plant_candidate'
                  AND monthly_actual_generation_gwh IS NOT NULL
                ORDER BY monthly_actual_generation_gwh DESC
                LIMIT ?
            """
        }

        return queries.get(intent)

    # --------------------------------------------------
    # SOURCE PROVENANCE
    # --------------------------------------------------

    def get_source_provenance(self, table):

        allowed_tables = {
            "cea_energy",
            "cea_peak",
            "npp_generation"
        }

        if table not in allowed_tables:
            raise ValueError("Invalid source table.")

        query = f"""
            SELECT DISTINCT
                source_download_url,
                retrieved_at_utc,
                source_sha256
            FROM {table}
            LIMIT 1
        """

        connection = duckdb.connect(
            str(DATABASE_PATH),
            read_only=True
        )

        try:
            result = connection.execute(query).fetchone()

            if result is None:
                return {}

            return {
                "source_download_url": result[0],
                "retrieved_at_utc": result[1],
                "source_sha256": result[2]
            }

        finally:
            connection.close()

    # --------------------------------------------------
    # MAIN QUERY EXECUTION
    # --------------------------------------------------

    def execute_query(self, question, limit=10):

        print("\n" + "=" * 75)
        print("                 GRIDPULSE INDIA")
        print("                  QUERY ENGINE")
        print("=" * 75)

        print(f"\nUSER QUESTION: {question}")

        # Discover relevant datasets
        discovered_datasets = self.discover_dataset(question)

        print("\nDISCOVERY RESULTS:")

        for dataset in discovered_datasets:
            print(
                f"\nDataset: {dataset['dataset_id']}"
                f"\nTable: {dataset['table']}"
                f"\nSimilarity: {dataset['similarity_score']:.4f}"
            )

        # Identify query intent
        intent = self.identify_intent(question)

        print(f"\nIDENTIFIED INTENT: {intent}")

        if intent == "unsupported":
            return {
                "success": False,
                "question": question,
                "message": "Sorry, this question is not supported yet.",
                "results": []
            }

        # Select SQL query
        sql_query = self.get_query(intent)

        if sql_query is None:
            return {
                "success": False,
                "question": question,
                "message": "No query is available for this intent.",
                "results": []
            }

        # Choose the actual source table
        table_mapping = {
            "energy_shortage": "cea_energy",
            "peak_demand": "cea_peak",
            "fuel_generation": "npp_generation",
            "plant_generation": "npp_generation"
        }

        table = table_mapping[intent]

        connection = duckdb.connect(
            str(DATABASE_PATH),
            read_only=True
        )

        try:

            result = connection.execute(
                sql_query,
                [limit]
            ).fetchdf()

            records = result.to_dict(orient="records")

        finally:
            connection.close()

        # Retrieve provenance
        provenance = self.get_source_provenance(table)

        # Display results
        print("\nQUERY RESULTS:")
        print("-" * 75)

        if records:
            print(result.to_string(index=False))
        else:
            print("No matching records found.")

        print("\nSOURCE INFORMATION:")
        print(f"Dataset table: {table}")
        print(f"Source URL: {provenance.get('source_download_url')}")
        print(f"Retrieved: {provenance.get('retrieved_at_utc')}")

        print("\nDatabase connection closed.")

        return {
            "success": True,
            "question": question,
            "intent": intent,
            "dataset_table": table,
            "records_found": len(records),
            "results": records,
            "source": provenance
        }


# --------------------------------------------------
# 4. TESTING
# --------------------------------------------------

def run_tests():

    engine = GridPulseQueryEngine()

    test_questions = [
        "Which states have the highest electricity shortages?",
        "Compare peak power demand across states.",
        "Show electricity generation by fuel type.",
        "Which power plants generate the most electricity?"
    ]

    for question in test_questions:

        output = engine.execute_query(question, limit=10)

        print("\nSUCCESS:", output["success"])
        print("RECORDS FOUND:", output["records_found"])
        print("\n" + "=" * 75)


# --------------------------------------------------
# 5. PROGRAM ENTRY POINT
# --------------------------------------------------

if __name__ == "__main__":
    run_tests()
