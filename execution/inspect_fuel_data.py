
import duckdb

# Connect to the existing database in read-only mode
connection = duckdb.connect(
    "data/processed/gridpulse.duckdb",
    read_only=True
)

print("\n--- RECORD TYPE AND FUEL COUNTS ---")

fuel_counts = connection.execute("""
    SELECT
        record_type,
        fuel_category,
        COUNT(*) AS records
    FROM npp_generation
    GROUP BY record_type, fuel_category
    ORDER BY record_type, records DESC
""").fetchdf()

print(fuel_counts.to_string(index=False))


print("\n--- FUEL SUMMARY EXAMPLES ---")

fuel_examples = connection.execute("""
    SELECT
        state,
        sector,
        record_name,
        fuel_category,
        monthly_actual_generation_gwh
    FROM npp_generation
    WHERE record_type = 'sector_fuel_summary'
    LIMIT 20
""").fetchdf()

print(fuel_examples.to_string(index=False))


connection.close()
