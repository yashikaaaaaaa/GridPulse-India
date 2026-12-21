import unittest

import pandas as pd

from frontend.reporting import (
    available_week_ranges,
    weekly_fuel_generation,
)


class ReportingPeriodTests(unittest.TestCase):
    def test_weekly_fuel_totals_only_use_selected_week_category_records(self):
        fuel = pd.DataFrame(
            {
                "reporting_date": [
                    "2026-12-17",
                    "2026-12-18",
                    "2026-12-24",
                    "2026-12-17",
                ],
                "fuel_category": ["COAL", "COAL", "COAL", "TOTAL"],
                "record_type": [
                    "fuel_category",
                    "fuel_category",
                    "fuel_category",
                    "total",
                ],
                "today_actual_mu": [10, 4, 100, 14],
            }
        )
        weeks = available_week_ranges(fuel, "reporting_date")
        self.assertEqual(len(weeks), 2)
        totals = weekly_fuel_generation(fuel, weeks[0][1], weeks[0][2])
        self.assertEqual(totals.to_dict("records"), [{"fuel_category": "COAL", "today_actual_mu": 14}])


if __name__ == "__main__":
    unittest.main()
