
import os
import re
import requests

from pathlib import Path
from dotenv import load_dotenv

from translation.language_config import LANGUAGES


# ============================================================
# 1. PROJECT CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parents[1]

load_dotenv(BASE_DIR / ".env")

API_URL = "https://api.dharun.dev/v1/translate"

PLACEHOLDER_PATTERN = re.compile(
    r"<ID\d+W[^>]*>",
    re.IGNORECASE
)


# ============================================================
# 2. TRANSLATION CLASS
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

    # --------------------------------------------------------
    # TRANSLATE TEXT
    # --------------------------------------------------------

    def translate(
        self,
        text,
        source_language,
        target_language
    ):

        # Validate input text
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Please enter text to translate.")

        if len(text) > 2000:
            raise ValueError(
                "Text is too long. Maximum allowed length is 2000 characters."
            )

        # Validate source language
        if source_language not in LANGUAGES:
            raise ValueError(
                f"Unsupported source language: {source_language}"
            )

        # Validate target language
        if target_language not in LANGUAGES:
            raise ValueError(
                f"Unsupported target language: {target_language}"
            )

        # Return original text if languages are identical
        if source_language == target_language:
            return text

        # Get language codes
        source_code = LANGUAGES[source_language]
        target_code = LANGUAGES[target_language]

        params = {
            "source": source_code,
            "target": target_code
        }

        payload = {
            "text": text
        }

        # ----------------------------------------------------
        # SEND TRANSLATION REQUEST
        # ----------------------------------------------------

        try:

            response = requests.post(
                API_URL,
                params=params,
                json=payload,
                headers=self.headers,
                timeout=60
            )

            response.raise_for_status()

        except requests.exceptions.Timeout:
            raise RuntimeError(
                "Translation request timed out. Please try again."
            )

        except requests.exceptions.HTTPError:

            if response.status_code == 401:
                raise RuntimeError(
                    "Translation API authentication failed. "
                    "Check your API key."
                )

            elif response.status_code == 429:
                raise RuntimeError(
                    "Translation API rate limit reached. "
                    "Please wait and try again."
                )

            else:
                raise RuntimeError(
                    f"Translation API error: HTTP {response.status_code}"
                )

        except requests.exceptions.RequestException as error:
            raise RuntimeError(
                f"Unable to connect to the translation service: {error}"
            )

        # ----------------------------------------------------
        # PROCESS API RESPONSE
        # ----------------------------------------------------

        try:
            result = response.json()

        except ValueError:
            raise RuntimeError(
                "Translation service returned an invalid response."
            )

        if not isinstance(result, dict):
            raise RuntimeError(
                "Unexpected translation API response format."
            )

        translated_text = result.get("data", {}).get("translation")

        if not isinstance(translated_text, str) or not translated_text.strip():
            raise RuntimeError(
                "Translation service returned an empty translation."
            )

        # ----------------------------------------------------
        # CHECK TRANSLATION QUALITY
        # ----------------------------------------------------

        translated_text = translated_text.strip()

        # Check for unresolved placeholders
        if PLACEHOLDER_PATTERN.search(translated_text):
            raise RuntimeError(
                "Translation contains unresolved placeholders. "
                "Please try again."
            )

        # Detect suspiciously truncated responses
        if len(text) > 100 and len(translated_text) < 10:
            raise RuntimeError(
                "Translation may be incomplete. Please try again."
            )

        return translated_text


# ============================================================
# 3. STANDALONE TRANSLATION TEST
# ============================================================

if __name__ == "__main__":

    print("=" * 60)
    print("GRIDPULSE INDIA - TRANSLATION TEST")
    print("=" * 60)

    translator = GridPulseTranslator()

    sample_text = (
        "India generated 4452.12 million units of electricity "
        "on 17 December 2026. The demand increased by 2.35 percent."
    )

    print("\nOriginal text:")
    print(sample_text)

    print("\nTranslating English to Odia...")

    result = translator.translate(
        text=sample_text,
        source_language="English",
        target_language="Odia"
    )

    print("\nTranslated text:")
    print(result)

    print("\nNumber preservation checks:")

    for number in ["4452.12", "17", "2026", "2.35"]:
        print(
            number,
            "PRESENT" if number in result else "CHECK"
        )

    print("\nTranslation test completed.")
