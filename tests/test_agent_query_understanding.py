import asyncio
import unittest

from agent.multi_intent_agent import (
    extract_state_mentions,
    identify_time_scope,
    normalize_conversational_question,
    predict_intents,
    run_agent,
    select_tools,
)
from discovery.knn_discovery import GridPulseDiscovery
from translation.translation_service import build_english_answer


INFORMAL_QUERY_CASES = (
    ("coal vs hydro", ["fuel_generation"]),
    ("what is the energy score?", ["energy_shortage"]),
    ("energy score?", ["energy_shortage"]),
    ("how much power did we make last week?", ["fuel_generation"]),
    ("which state has shortage?", ["energy_shortage"]),
    ("is electricity enough?", ["energy_shortage"]),
    ("show Karnataka", []),
    ("what happened yesterday?", []),
    ("bijli kitni bani?", ["fuel_generation"]),
    ("bijli kitni generated?", ["fuel_generation"]),
    ("show me power generation", ["fuel_generation"]),
    ("which state has the highest shortage?", ["energy_shortage"]),
    ("power ka shortage kitna hai?", ["energy_shortage"]),
    ("how much electricity was generated yesterday", ["fuel_generation"]),
    ("tell me coal generation", ["fuel_generation"]),
    ("compare natural gas and hydro", ["fuel_generation"]),
    ("which state did not get enough power", ["energy_shortage"]),
    ("what is peak load in India", ["peak_demand"]),
    ("power shortfall by state", ["energy_shortage"]),
    ("show me station generation", ["plant_generation"]),
    ("largest energy gap", ["energy_shortage"]),
    ("state with maximum demand", ["peak_demand"]),
    ("how much did plants produce", ["plant_generation"]),
    ("daily power generation", ["fuel_generation"]),
    ("monthwise electricity generation", ["fuel_generation"]),
    ("what are the unit outages", []),
    ("demand was not fully met", ["energy_shortage"]),
    ("power is not enough in which areas", ["energy_shortage"]),
    ("electricity shortage percentage", ["energy_shortage"]),
    ("top generating stations", ["plant_generation"]),
    ("show generation for Karnataka", ["fuel_generation"]),
    ("kal bijli kitni bani", ["fuel_generation"]),
    ("bijli ki kami kitni hai", ["energy_shortage"]),
    ("hydro vs coal output", ["fuel_generation"]),
    (
        "compare power station output and shortage",
        ["energy_shortage", "plant_generation"],
    ),
    ("shrotage in TN", ["energy_shortage"]),
    ("highest load in Gujarat", ["peak_demand"]),
    ("which generators make most power", ["plant_generation"]),
)


class AgentQueryUnderstandingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.discovery = GridPulseDiscovery()

    def test_informal_supply_gap_is_normalized_and_classified(self):
        question = "Hey, can you show me where power supply is falling short?"
        normalized = normalize_conversational_question(question)
        self.assertIn("energy shortage", normalized)
        self.assertEqual(predict_intents(question), ["energy_shortage"])

    def test_conversational_generation_question_keeps_fuel_intent(self):
        question = "Could you tell me how much juice came from coal and hydro?"
        self.assertEqual(predict_intents(question), ["fuel_generation"])

    def test_informal_peak_load_question_keeps_peak_intent(self):
        question = "What's the biggest electricity load by state?"
        self.assertEqual(predict_intents(question), ["peak_demand"])

    def test_informal_unmet_supply_question_keeps_shortage_intent(self):
        question = "Which states couldn't get all the power they needed?"
        self.assertEqual(predict_intents(question), ["energy_shortage"])

    def test_contracted_unmet_demand_question_keeps_shortage_intent(self):
        question = "Could you help me find areas where demand wasn't fully met?"
        self.assertEqual(predict_intents(question), ["energy_shortage"])

    def test_informal_generator_question_keeps_station_intent(self):
        question = "Which generators are producing the most electricity?"
        self.assertEqual(predict_intents(question), ["plant_generation"])

    def test_informal_queries_keep_supported_intents(self):
        mismatches = []
        for question, expected in INFORMAL_QUERY_CASES:
            actual = predict_intents(question)
            if actual != expected:
                mismatches.append((question, expected, actual))
        self.assertEqual(mismatches, [])

    def test_generation_paraphrases_discover_and_select_the_same_mcp_tool(self):
        questions = (
            "bijli kitni bani?",
            "bijli kitni generated?",
            "bijli kitni genrated?",
            "how much power did we make?",
            "show me power generation",
        )
        canonical_queries = {
            normalize_conversational_question(question)
            for question in questions
        }
        self.assertEqual(canonical_queries, {"electricity generation"})

        discovered = self.discovery.discover(
            canonical_queries.pop(),
            top_k=3,
        )["results"]
        self.assertTrue(discovered)
        selected_tools = {
            tuple(
                select_tools(
                    question,
                    predict_intents(question),
                    discovered,
                )
            )
            for question in questions
        }
        self.assertEqual(len(selected_tools), 1)
        self.assertEqual(
            next(iter(selected_tools)),
            ("query_daily_fuel_generation",),
        )

    def test_examples_select_supported_dataset_and_mcp_tools(self):
        examples = (
            ("coal vs hydro", "query_daily_fuel_generation"),
            ("which state has the highest shortage?", "query_energy_shortage"),
            ("show me power generation", "query_daily_fuel_generation"),
            ("energy score?", "query_energy_shortage"),
        )
        for question, expected_tool in examples:
            with self.subTest(question=question):
                discovery = self.discovery.discover(
                    normalize_conversational_question(question),
                    top_k=3,
                )
                tools = select_tools(
                    question,
                    predict_intents(question),
                    discovery["results"],
                )
                self.assertEqual(tools, [expected_tool])

    def test_relative_week_scope_is_recognized_without_claiming_data(self):
        self.assertEqual(
            identify_time_scope("how much power did we make last week?"),
            "weekly",
        )
        self.assertEqual(
            identify_time_scope("what happened yesterday?"),
            "daily",
        )

    def test_time_only_question_requests_a_metric_clarification(self):
        result = asyncio.run(run_agent("what happened yesterday?"))
        self.assertTrue(result["clarification_required"])
        self.assertIn("electricity metric", result["message"])

    def test_state_names_and_common_abbreviations_are_recognized(self):
        self.assertEqual(
            extract_state_mentions("show Karnataka and demand for TN"),
            ["Karnataka", "Tamil Nadu"],
        )
        self.assertIn(
            "Uttar Pradesh",
            extract_state_mentions("shortage in UP"),
        )

    def test_agent_answer_names_source_reporting_date_and_units(self):
        answer = build_english_answer({
            "success": True,
            "question": "daily generation by fuel",
            "results": [{
                "success": True,
                "tool": "query_daily_fuel_generation",
                "data": {
                    "reporting_date": "2026-12-17",
                    "results": [{
                        "record_type": "fuel_category",
                        "fuel_category": "Hydro",
                        "today_actual_mu": 12.5,
                    }],
                },
            }],
        })
        self.assertIn("Source: National Power Portal (NPP).", answer)
        self.assertIn("17 December 2026", answer)
        self.assertIn("12.50 MU", answer)

    def test_vidyut_queries_do_not_fall_back_to_cea_or_npp(self):
        for question in (
            "show Vidyut PRAVAH data",
            "compare Vidyut PRAVAH and NPP",
        ):
            with self.subTest(question=question):
                result = asyncio.run(run_agent(question))
                self.assertFalse(result["success"])
                self.assertEqual(result["discovered_datasets"], [])
                self.assertEqual(result["selected_tools"], [])
                self.assertIn("not currently connected", result["message"])
                self.assertIn("can't answer this as a Vidyut result", result["message"])


if __name__ == "__main__":
    unittest.main()
