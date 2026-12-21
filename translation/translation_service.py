
import asyncio
import re
import sys

from pathlib import Path
from datetime import datetime


# ============================================================
# STEP 1: PROJECT PATHS AND IMPORTS
# ============================================================

ROOT = Path(__file__).resolve().parents[1]

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent.multi_intent_agent import run_agent
from translation.translator import GridPulseTranslator
from translation.language_config import LANGUAGES


# ============================================================
# STEP 2: LANGUAGE VALIDATION
# ============================================================

def normalize_language(language):

    if not isinstance(language, str):
        return None

    language = language.strip().casefold()

    for supported_language in LANGUAGES:

        if supported_language.casefold() == language:
            return supported_language

    return None


# ============================================================
# STEP 3: FORMAT REPORT DATES
# ============================================================

def format_report_date(value):

    if not value:
        return "Not specified"

    if isinstance(value, datetime):
        return value.strftime("%d %B %Y")

    value = str(value)

    date_formats = [
        "%Y-%m-%d",
        "%d/%m/%Y",
        "%d-%m-%Y",
        "%Y-%m"
    ]

    for date_format in date_formats:

        try:

            parsed_date = datetime.strptime(
                value,
                date_format
            )

            if date_format == "%Y-%m":
                return parsed_date.strftime("%B %Y")

            return parsed_date.strftime("%d %B %Y")

        except ValueError:
            continue

    return value


# ============================================================
# STEP 4: FORMAT NUMERIC VALUES
# ============================================================

def format_number(value):

    if value is None:
        return "Not available"

    try:

        number = float(value)

        return f"{number:,.2f}"

    except (ValueError, TypeError):
        return str(value)


# ============================================================
# STEP 5: BUILD READABLE ENGLISH ANSWER
# ============================================================

def build_english_answer(agent_response):

    if not isinstance(agent_response, dict):

        return "The Agent returned an invalid response."

    if not agent_response.get("success"):

        return agent_response.get(
            "message",
            "The electricity query could not be completed."
        )

    answer_lines = [
        "GRIDPULSE INDIA - ELECTRICITY ANALYSIS",
        ""
    ]

    results = agent_response.get("results", [])

    if not isinstance(results, list):

        return "No readable electricity results were returned."

    original_question = str(
        agent_response.get("question", "")
    )

    question_lower = original_question.casefold()

    for tool_result in results:

        if not isinstance(tool_result, dict):
            continue

        if not tool_result.get("success"):
            continue

        tool_name = tool_result.get("tool")

        data = tool_result.get("data", {})

        if not isinstance(data, dict):
            continue

        rows = data.get("results", [])

        if not isinstance(rows, list):
            rows = []

        source_labels = {
            "query_energy_shortage": "CEA Power Supply Position Report (Energy)",
            "query_peak_demand": "CEA Power Supply Position Report (Peak)",
            "query_generation_by_fuel": "National Power Portal (NPP)",
            "query_top_power_stations": "National Power Portal (NPP)",
            "query_daily_station_generation": "National Power Portal (NPP)",
            "query_daily_unit_status": "National Power Portal (NPP)",
            "query_daily_fuel_generation": "National Power Portal (NPP)",
        }
        source_label = source_labels.get(tool_name)
        if source_label:
            answer_lines.extend([f"Source: {source_label}.", ""])

        # ----------------------------------------------------
        # A. DAILY POWER STATION GENERATION
        # ----------------------------------------------------

        if tool_name == "query_daily_station_generation":

            report_date = format_report_date(
                data.get("reporting_date")
            )

            answer_lines.append(
                f"Daily station generation report: {report_date}"
            )

            answer_lines.append("")

            answer_lines.append(
                "Top power station candidates by daily actual generation:"
            )

            for index, row in enumerate(rows, start=1):

                if not isinstance(row, dict):
                    continue

                station = row.get(
                    "station_name",
                    "Unknown station"
                )

                state = row.get(
                    "state",
                    "Unknown state"
                )

                generation = format_number(
                    row.get("today_actual_mu")
                )

                answer_lines.append(
                    f"{index}. {station}, {state}: "
                    f"{generation} MU"
                )

            note = data.get("interpretation_note")

            if note:

                answer_lines.append("")
                answer_lines.append(
                    "Important note: " + str(note)
                )

        # ----------------------------------------------------
        # B. MONTHLY GENERATION BY FUEL
        # ----------------------------------------------------

        elif tool_name == "query_generation_by_fuel":

            answer_lines.append(
                "Monthly electricity generation by fuel category:"
            )

            if rows:

                reporting_period = format_report_date(
                    rows[0].get("reporting_period")
                )

                answer_lines.append(
                    f"Reporting period: {reporting_period}"
                )

            answer_lines.append("")

            for row in rows:

                if not isinstance(row, dict):
                    continue

                category = row.get(
                    "fuel_category",
                    "Unknown category"
                )

                generation = format_number(
                    row.get("total_monthly_generation_gwh")
                )

                answer_lines.append(
                    f"{category}: {generation} GWh"
                )

            answer_lines.append("")

            answer_lines.append(
                "Coverage note: These are the available "
                "monthly sector/fuel summary records. "
                "They are not a verified exhaustive "
                "all-India total across every fuel type."
            )

        # ----------------------------------------------------
        # C. DAILY GENERATION BY FUEL
        # ----------------------------------------------------

        elif tool_name == "query_daily_fuel_generation":

            report_date = format_report_date(
                data.get("reporting_date")
            )

            answer_lines.append(
                f"Daily fuel generation report: {report_date}"
            )

            answer_lines.append("")

            thermal_subtotal = None

            for row in rows:

                if not isinstance(row, dict):
                    continue

                record_type = row.get("record_type")

                if record_type == "national_total":
                    continue

                if record_type == "category_subtotal":

                    thermal_subtotal = format_number(
                        row.get("today_actual_mu")
                    )

                    continue

                category = (
                    row.get("fuel_category")
                    or row.get("record_name")
                    or row.get("fuel_group")
                    or "Unknown category"
                )

                generation = format_number(
                    row.get("today_actual_mu")
                )

                answer_lines.append(
                    f"{category}: {generation} MU"
                )

            if thermal_subtotal is not None:

                answer_lines.append(
                    f"Thermal subtotal: {thermal_subtotal} MU"
                )

            answer_lines.append("")

            answer_lines.append(
                "Do not add the thermal subtotal to "
                "its individual fuel categories."
            )

            answer_lines.append(
                "The national total includes Bhutan electricity imports."
            )

        # ----------------------------------------------------
        # D. DAILY UNIT STATUS AND OUTAGES
        # ----------------------------------------------------

        elif tool_name == "query_daily_unit_status":

            report_date = format_report_date(
                data.get("reporting_date")
            )

            answer_lines.append(
                f"Power station unit status and reported outages: {report_date}"
            )

            answer_lines.append("")

            for index, row in enumerate(rows, start=1):

                if not isinstance(row, dict):
                    continue

                station = (
                    row.get("station_name")
                    or row.get("record_name")
                    or "Unknown station"
                )

                unit = row.get(
                    "unit_number",
                    "Not specified"
                )

                capacity = format_number(
                    row.get("capacity_under_outage_mw")
                )

                answer_lines.append(
                    f"{index}. {station}, Unit {unit}: "
                    f"{capacity} MW capacity under outage"
                )

            answer_lines.append("")

            answer_lines.append(
                "Outage capacity is not the same as "
                "electricity generation lost."
            )

        # ----------------------------------------------------
        # E. CEA ENERGY SHORTAGE AND PEAK DEMAND
        # ----------------------------------------------------

        elif tool_name in [
            "query_energy_shortage",
            "query_peak_demand"
        ]:

            # CEA uses the field "geography" rather than "state".
            valid_rows = [
                row
                for row in rows
                if isinstance(row, dict)
            ]

            # Detect a requested location among returned records.
            matching_rows = []

            for row in valid_rows:

                location = (
                    row.get("geography")
                    or row.get("state")
                    or row.get("state_name")
                    or row.get("record_name")
                )

                if not location:
                    continue

                pattern = (
                    r"\b"
                    + re.escape(str(location).casefold())
                    + r"\b"
                )

                if re.search(pattern, question_lower):

                    matching_rows.append(row)

            # Show only the requested location when found.
            # Otherwise, retain the full ranked result set.
            display_rows = (
                matching_rows
                if matching_rows
                else valid_rows
            )

            if tool_name == "query_peak_demand":

                answer_lines.append(
                    "State-wise electricity peak demand:"
                )

            else:

                answer_lines.append(
                    "State-wise electricity energy shortage:"
                )

            answer_lines.append("")

            if matching_rows:

                answer_lines.append(
                    "Showing the specifically requested location."
                )

            if not display_rows:

                answer_lines.append(
                    "No matching records were returned."
                )

            for index, row in enumerate(
                display_rows,
                start=1
            ):

                location = (
                    row.get("geography")
                    or row.get("state")
                    or row.get("state_name")
                    or row.get("record_name")
                    or "Unknown location"
                )

                reporting_month = format_report_date(
                    row.get("reporting_month")
                )

                if tool_name == "query_peak_demand":

                    demand = format_number(
                        row.get("peak_demand_current")
                    )

                    met = format_number(
                        row.get("peak_met_current")
                    )

                    unmet = format_number(
                        row.get("peak_demand_not_met_current")
                    )

                    shortage = format_number(
                        row.get(
                            "peak_shortage_percentage_current"
                        )
                    )

                    answer_lines.append(
                        f"{index}. {location} "
                        f"(Report: {reporting_month}): "
                        f"Peak demand: {demand} MW; "
                        f"peak met: {met} MW; "
                        f"unmet demand: {unmet} MW; "
                        f"shortage: {shortage}%."
                    )

                else:

                    requirement = format_number(
                        row.get("energy_requirement_current")
                    )

                    supplied = format_number(
                        row.get("energy_supplied_current")
                    )

                    not_supplied = format_number(
                        row.get("energy_not_supplied_current")
                    )

                    shortage = format_number(
                        row.get(
                            "energy_shortage_percentage_current"
                        )
                    )

                    answer_lines.append(
                        f"{index}. {location} "
                        f"(Report: {reporting_month}): "
                        f"Energy requirement: {requirement} MU; "
                        f"energy supplied: {supplied} MU; "
                        f"energy not supplied: {not_supplied} MU; "
                        f"shortage: {shortage}%."
                    )

        # ----------------------------------------------------
        # F. GENERIC FALLBACK
        # ----------------------------------------------------

        else:

            answer_lines.append(
                f"Results from {tool_name}:"
            )

            answer_lines.append("")

            for index, row in enumerate(rows[:10], start=1):

                if isinstance(row, dict):

                    fields = [
                        f"{key.replace('_', ' ')}: {value}"
                        for key, value in row.items()
                        if value is not None
                    ]

                    answer_lines.append(
                        f"{index}. " + ", ".join(fields)
                    )

                else:

                    answer_lines.append(
                        f"{index}. {row}"
                    )

        answer_lines.append("")

    return "\n".join(answer_lines)


# ============================================================
# STEP 6: SPLIT TEXT FOR TRANSLATION
# ============================================================

def split_text_for_translation(
    text,
    max_chars=700,
    max_sentences=8
):
    """
    Split a long answer into smaller translation requests.

    Each request stays comfortably below the API's
    documented character and sentence limits.
    """

    paragraphs = text.splitlines()

    chunks = []

    current_parts = []
    current_chars = 0
    current_sentences = 0

    for paragraph in paragraphs:

        if not paragraph.strip():

            if current_parts:

                current_parts.append(
                    ("\n", "")
                )

            continue

        sentences = re.split(
            r"(?<=[.!?])\s+",
            paragraph.strip()
        )

        units = []

        for sentence in sentences:

            sentence = sentence.strip()

            if not sentence:
                continue

            # Break unusually long sentences at word boundaries.
            if len(sentence) > max_chars:

                words = sentence.split()
                current_word_part = ""

                for word in words:

                    candidate = (
                        current_word_part + " " + word
                    ).strip()

                    if len(candidate) > max_chars:

                        if current_word_part:
                            units.append(current_word_part)

                        current_word_part = word

                    else:
                        current_word_part = candidate

                if current_word_part:
                    units.append(current_word_part)

            else:
                units.append(sentence)

        for unit_index, unit in enumerate(units):

            separator = (
                " "
                if unit_index > 0
                else "\n"
            )

            additional_chars = len(unit) + len(separator)

            exceeds_chars = (
                current_chars + additional_chars > max_chars
            )

            exceeds_sentences = (
                current_sentences + 1 > max_sentences
            )

            if current_parts and (
                exceeds_chars or exceeds_sentences
            ):

                chunks.append(
                    "".join(
                        separator_part + part
                        for separator_part, part in current_parts
                    )
                )

                current_parts = []
                current_chars = 0
                current_sentences = 0

            if current_parts:
                current_parts.append((separator, unit))
            else:
                current_parts.append(("", unit))

            current_chars += len(unit) + len(separator)
            current_sentences += 1

    if current_parts:

        chunks.append(
            "".join(
                separator_part + part
                for separator_part, part in current_parts
            )
        )

    return chunks


# ============================================================
# STEP 7: TRANSLATE TEXT IN SMALL CHUNKS
# ============================================================

def translate_text(
    translator,
    text,
    source_language,
    target_language
):

    if not text:
        return text

    if source_language == target_language:
        return text

    chunks = split_text_for_translation(
        text,
        max_chars=700,
        max_sentences=8
    )

    translated_chunks = []

    for index, chunk in enumerate(chunks, start=1):

        print(
            f"Translating section {index}/{len(chunks)}..."
        )

        translated_chunk = translator.translate(
            chunk,
            source_language,
            target_language
        )

        if (
            not isinstance(translated_chunk, str)
            or not translated_chunk.strip()
        ):

            raise RuntimeError(
                f"Translation API returned an invalid result "
                f"for section {index}."
            )

        translated_chunks.append(
            translated_chunk.strip()
        )

    return "\n".join(translated_chunks)


# ============================================================
# STEP 8: GRIDPULSE TRANSLATION SERVICE
# ============================================================

class GridPulseTranslationService:

    def __init__(self):

        self.translator = None

    def get_translator(self):

        if self.translator is None:

            self.translator = GridPulseTranslator()

        return self.translator

    async def ask(
        self,
        question,
        user_language="English"
    ):

        response = {
            "success": False,
            "original_question": question,
            "english_question": None,
            "language": user_language,
            "english_answer": "",
            "answer": "",
            "translation_success": False,
            "agent_response": None,
            "message": ""
        }

        # ----------------------------------------------------
        # 8.1: VALIDATE QUESTION
        # ----------------------------------------------------

        if not isinstance(question, str) or not question.strip():

            response["message"] = (
                "Please enter a valid question."
            )

            return response

        question = question.strip()

        response["original_question"] = question

        # ----------------------------------------------------
        # 8.2: NORMALIZE AND VALIDATE LANGUAGE
        # ----------------------------------------------------

        user_language = normalize_language(user_language)

        if user_language is None:

            response["message"] = (
                "The selected language is not supported."
            )

            return response

        response["language"] = user_language

        print("\n" + "=" * 70)
        print("GRIDPULSE INDIA - MULTILINGUAL QUERY")
        print("=" * 70)

        print("\nSelected language:", user_language)
        print("Original question:", question)

        # ----------------------------------------------------
        # 8.3: TRANSLATE USER QUESTION INTO ENGLISH
        # ----------------------------------------------------

        if user_language == "English":

            english_question = question

        else:

            print("\nTranslating question into English...")

            try:

                translator = self.get_translator()

                english_question = translate_text(
                    translator,
                    question,
                    user_language,
                    "English"
                )

            except Exception as error:

                response["message"] = (
                    f"Input translation failed: {str(error)}"
                )

                print(response["message"])

                return response

        response["english_question"] = english_question

        print("\nEnglish question:", english_question)

        # ----------------------------------------------------
        # 8.4: SEND QUESTION TO EXISTING GRIDPULSE AGENT
        # ----------------------------------------------------

        print("\nSending question to GridPulse Agent...")

        try:

            agent_response = await run_agent(
                english_question
            )

            response["agent_response"] = agent_response

        except Exception as error:

            response["message"] = (
                f"Agent execution failed: {str(error)}"
            )

            print(response["message"])

            return response

        # ----------------------------------------------------
        # 8.5: BUILD READABLE ENGLISH ANSWER
        # ----------------------------------------------------

        english_answer = build_english_answer(
            agent_response
        )

        response["english_answer"] = english_answer

        print("\nEnglish answer prepared.")

        # ----------------------------------------------------
        # 8.6: TRANSLATE ANSWER INTO SELECTED LANGUAGE
        # ----------------------------------------------------

        if user_language == "English":

            translated_answer = english_answer

            translation_success = True

        else:

            print(
                f"\nTranslating answer into {user_language}..."
            )

            try:

                translator = self.get_translator()

                translated_answer = translate_text(
                    translator,
                    english_answer,
                    "English",
                    user_language
                )

                translation_success = True

            except Exception as error:

                # Preserve the original English answer if
                # response translation fails.

                translated_answer = english_answer

                translation_success = False

                response["message"] = (
                    "The Agent completed, but answer translation "
                    f"failed: {str(error)}"
                )

                print(response["message"])

        response["answer"] = translated_answer

        response["translation_success"] = translation_success

        # Keep Agent success and translation success separate.
        response["success"] = bool(
            agent_response.get("success", False)
        )

        if not response["message"]:

            response["message"] = agent_response.get(
                "message",
                "Query completed."
            )

        print("\n" + "=" * 70)
        print("TRANSLATION SERVICE SUMMARY")
        print("=" * 70)

        print("Selected language:", user_language)
        print("Agent success:", response["success"])
        print("Translation success:", translation_success)

        return response


# ============================================================
# STEP 9: RUN TRANSLATION SERVICE FROM TERMINAL
# ============================================================

if __name__ == "__main__":

    print("\nGRIDPULSE INDIA - LANGUAGE SELECTION")

    print("\nAvailable languages:")

    for language in LANGUAGES:
        print("-", language)

    selected_language = input(
        "\nEnter your language: "
    ).strip()

    user_question = input(
        "\nEnter your electricity question: "
    ).strip()

    service = GridPulseTranslationService()

    final_response = asyncio.run(
        service.ask(
            user_question,
            selected_language
        )
    )

    print("\n" + "=" * 70)
    print("FINAL GRIDPULSE RESPONSE")
    print("=" * 70)

    print("\nAgent success:", final_response["success"])

    print("\nAnswer:")
    print(final_response["answer"])

    print("\nTranslation success:")
    print(final_response["translation_success"])

    print("\nMessage:")
    print(final_response["message"])

    print(
        "\nStructured Agent data preserved:",
        final_response["agent_response"] is not None
    )
