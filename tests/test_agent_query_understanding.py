import unittest

from agent.multi_intent_agent import normalize_conversational_question, predict_intents


class AgentQueryUnderstandingTests(unittest.TestCase):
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


if __name__ == "__main__":
    unittest.main()
