
from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE_DIR))

from discovery.knn_discovery import GridPulseDiscovery


# Keep the original 18 questions unchanged.
TEST_CASES = [
    # CEA Energy
    ("Which states have the highest electricity shortages?",
     "cea_power_supply_energy"),

    ("How much electricity energy was not supplied?",
     "cea_power_supply_energy"),

    ("Compare electricity requirement and supply across states",
     "cea_power_supply_energy"),

    ("Find states experiencing energy deficits",
     "cea_power_supply_energy"),

    ("Show energy shortage percentages by state",
     "cea_power_supply_energy"),

    ("Which regions have unmet electricity requirements?",
     "cea_power_supply_energy"),

    # CEA Peak
    ("Compare peak power demand across states",
     "cea_power_supply_peak"),

    ("Which state recorded the highest peak demand?",
     "cea_power_supply_peak"),

    ("Show peak demand and peak met electricity",
     "cea_power_supply_peak"),

    ("Find states with unmet peak demand",
     "cea_power_supply_peak"),

    ("Compare peak demand shortages across India",
     "cea_power_supply_peak"),

    ("How much peak power demand was not met?",
     "cea_power_supply_peak"),

    # NPP Monthly Generation
    ("Show electricity generation by fuel type",
     "npp_monthly_generation_actual"),

    ("Which power stations generated the most electricity?",
     "npp_monthly_generation_actual"),

    ("Compare thermal and hydro generation",
     "npp_monthly_generation_actual"),

    ("Find monthly power plant generation",
     "npp_monthly_generation_actual"),

    ("Show generation from natural gas power stations",
     "npp_monthly_generation_actual"),

    ("Compare electricity output of different power plants",
     "npp_monthly_generation_actual"),

    # NPP Daily Station Generation
    ("Which power stations generated the most electricity today?",
     "npp_daily_generation_stations"),

    ("Show today's actual generation from power stations",
     "npp_daily_generation_stations"),

    ("Compare daily generation across power stations",
     "npp_daily_generation_stations"),

    # NPP Daily Unit Status
    ("Which power station units are under outage?",
     "npp_daily_generation_units"),

    ("Show units with the highest capacity under outage today",
     "npp_daily_generation_units"),

    # NPP Daily Fuel Generation
    ("Compare today's electricity generation across fuel categories",
     "npp_daily_fuel_generation"),

    ("Show daily coal and hydro electricity generation",
     "npp_daily_fuel_generation"),

    ("How much electricity did natural gas generate today?",
     "npp_daily_fuel_generation"),
]


def main():
    discovery = GridPulseDiscovery()

    total = len(TEST_CASES)
    top1_correct = 0
    top3_correct = 0
    reciprocal_ranks = []

    category_results = {}

    print("\nGRIDPULSE KNN DISCOVERY EVALUATION")
    print("=" * 70)

    for index, (question, expected) in enumerate(TEST_CASES, 1):

        result = discovery.discover(question, top_k=3)
        results = result.get("results", [])

        ranked_ids = [
            item["dataset_id"] for item in results
        ]

        correct_top1 = bool(
            ranked_ids and ranked_ids[0] == expected
        )

        correct_top3 = expected in ranked_ids

        if correct_top1:
            top1_correct += 1

        if correct_top3:
            top3_correct += 1
            rank = ranked_ids.index(expected) + 1
            reciprocal_ranks.append(1 / rank)
        else:
            reciprocal_ranks.append(0)

        category = (
            "daily" if "daily" in expected else
            "monthly_or_aggregate"
        )

        if category not in category_results:
            category_results[category] = {
                "total": 0,
                "top1": 0,
                "top3": 0,
            }

        category_results[category]["total"] += 1
        category_results[category]["top1"] += int(correct_top1)
        category_results[category]["top3"] += int(correct_top3)

        predicted = ranked_ids[0] if ranked_ids else "No result"
        status = "PASS" if correct_top1 else "FAIL"

        print(f"\nTest {index}: {status}")
        print(f"Question: {question}")
        print(f"Expected: {expected}")
        print(f"Predicted: {predicted}")
        print(f"Ranking: {ranked_ids}")

    top1_accuracy = top1_correct / total * 100
    top3_hit_rate = top3_correct / total * 100
    mrr = sum(reciprocal_ranks) / total

    print("\n" + "=" * 70)
    print("KNN EVALUATION SUMMARY")
    print("=" * 70)

    print(f"Total questions: {total}")
    print(f"Top-1 correct: {top1_correct}/{total}")
    print(f"Top-3 correct: {top3_correct}/{total}")
    print(f"Top-1 accuracy: {top1_accuracy:.2f}%")
    print(f"Top-3 hit rate: {top3_hit_rate:.2f}%")
    print(f"Mean Reciprocal Rank: {mrr:.4f}")

    print("\nCATEGORY-WISE RESULTS")

    for category, values in category_results.items():
        count = values["total"]

        print(f"\n{category.upper()}")
        print(f"Questions: {count}")
        print(
            f"Top-1 accuracy: "
            f"{values['top1'] / count * 100:.2f}%"
        )
        print(
            f"Top-3 hit rate: "
            f"{values['top3'] / count * 100:.2f}%"
        )

    print("\nEvaluation completed.")


if __name__ == "__main__":
    main()
