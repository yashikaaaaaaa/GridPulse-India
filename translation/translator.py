
import os
import re
import requests

from pathlib import Path
from dotenv import load_dotenv

from .language_config import LANGUAGES


# ============================================================
# 1. CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR / ".env")

API_URL = "https://api.dharun.dev/v1/translate"

PLACEHOLDER_PATTERN = re.compile(
    r"<ID\d+W[^>]*>",
    re.IGNORECASE
)


# ============================================================
# 2. GRIDPULSE TRANSLATOR
# ============================================================

class GridPulseTranslator:

    def __init__(self):

        self.api_key = os.getenv("INDIA_API_KEY")

        if not self.api_key:
            raise RuntimeError(
                "INDIA_API_KEY is missing. "
                "Check your project root .env file."
            )

        self.headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }

    # ========================================================
    # 3. TRANSLATE
    # ========================================================

    def translate(
        self,
        text,
        source_language,
        target_language
    ):

        if not isinstance(text, str) or not text.strip():
            raise ValueError("Text cannot be empty.")

        text = text.strip()

        if len(text) > 2000:
            raise ValueError(
                "Text exceeds the 2000-character API limit."
            )

        if source_language not in LANGUAGES:
            raise ValueError(
                f"Unsupported source language: {source_language}"
            )

        if target_language not in LANGUAGES:
            raise ValueError(
                f"Unsupported target language: {target_language}"
            )

        if source_language == target_language:
            return text

        params = {
            "from": LANGUAGES[source_language],
            "to": LANGUAGES[target_language]
        }

        # Send original text directly.
        # Do not insert artificial number placeholders.
        payload = {
            "text": text
        }

        try:

            response = requests.post(
                API_URL,
                params=params,
                json=payload,
                headers=self.headers,
                timeout=60
            )

            response.raise_for_status()

        except requests.exceptions.Timeout as error:

            raise RuntimeError(
                "Translation service timed out."
            ) from error

        except requests.exceptions.HTTPError as error:

            status_code = (
                error.response.status_code
                if error.response is not None
                else None
            )

            if status_code == 401:
                message = "Translation API key is invalid or expired."

            elif status_code == 429:
                message = "Translation API rate limit reached."

            else:
                message = (
                    f"Translation API error: HTTP {status_code}"
                )

            raise RuntimeError(message) from error

        except requests.exceptions.RequestException as error:

            raise RuntimeError(
                f"Could not connect to translation service: {error}"
            ) from error

        # ----------------------------------------------------
        # PROCESS RESPONSE
        # ----------------------------------------------------

        try:
            result = response.json()

        except ValueError as error:

            raise RuntimeError(
                "Translation API returned invalid JSON."
            ) from error

        if not isinstance(result, dict):
            raise RuntimeError(
                "Unexpected translation API response."
            )

        data = result.get("data")

        if not isinstance(data, dict):
            raise RuntimeError(
                "Translation API response has no valid data."
            )

        translated_text = data.get("translation")

        if (
            not isinstance(translated_text, str)
            or not translated_text.strip()
        ):
            raise RuntimeError(
                "Translation API returned an empty translation."
            )

        translated_text = translated_text.strip()

        # Reject truncated output.
        if data.get("truncated"):
            raise RuntimeError(
                "Translation API returned truncated sentences."
            )

        # Reject unresolved internal placeholders.
        if PLACEHOLDER_PATTERN.search(translated_text):
            raise RuntimeError(
                "Translation contains unresolved internal "
                "placeholder tokens."
            )

        return translated_text


# ============================================================
# 4. ODIA TRANSLATION TEST
# ============================================================

if __name__ == "__main__":

    translator = GridPulseTranslator()

    test_text = (
        "India generated 4452.12 MU of electricity "
        "on 17 December 2026. "
        "The electricity shortage was 2.35%."
    )

    print("\nGRIDPULSE INDIA - ODIA TRANSLATION TEST")

    try:

        result = translator.translate(
            text=test_text,
            source_language="English",
            target_language="Odia"
        )

        print("\nOriginal:")
        print(test_text)

        print("\nOdia translation:")
        print(result)

        print("\nNumber checks:")

        for number in ["4452.12", "17", "2026", "2.35"]:
            print(
                number,
                "PRESENT" if number in result else "CHECK"
            )

        print("\nTranslation test completed.")

    except Exception as error:

        print("\nTRANSLATION TEST FAILED:")
        print(error)
