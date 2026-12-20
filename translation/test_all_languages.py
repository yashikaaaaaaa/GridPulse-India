
from translation.translator import GridPulseTranslator
from translation.language_config import LANGUAGES


def main():

    translator = GridPulseTranslator()

    english_text = (
        "India generated 4452 MU of electricity "
        "on 17 December 2026. "
        "The electricity shortage was 2.35 percent."
    )

    print("\n" + "=" * 75)
    print("GRIDPULSE INDIA - MULTILINGUAL TRANSLATION TEST")
    print("=" * 75)

    results = []

    for language in LANGUAGES:

        if language == "English":
            continue

        print(f"\nTesting: {language}")

        try:

            translated = translator.translate(
                english_text,
                "English",
                language
            )

            if not translated.strip():
                raise RuntimeError("Empty translation")

            if "<ID" in translated:
                raise RuntimeError("Unresolved placeholder")

            results.append((language, "PASS"))

            print("Status: PASS")
            print("Output:", translated)

            missing = [
                number
                for number in ["4452", "2026", "2.35"]
                if number not in translated
            ]

            if missing:
                print("Number preservation warning:", missing)

        except Exception as error:

            results.append((language, "FAIL"))

            print("Status: FAIL")
            print("Reason:", error)

    print("\n" + "=" * 75)
    print("FINAL TEST REPORT")
    print("=" * 75)

    for language, status in results:
        print(f"{language:<15} {status}")

    passed = sum(
        1 for _, status in results
        if status == "PASS"
    )

    failed = len(results) - passed

    print("\nTotal languages:", len(results))
    print("Passed:", passed)
    print("Failed:", failed)

    print("=" * 75)


if __name__ == "__main__":
    main()
