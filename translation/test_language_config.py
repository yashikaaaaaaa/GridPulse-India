
from language_config import (
    LANGUAGES,
    get_language_code,
    get_supported_languages,
    is_supported_language,
)

print("GRIDPULSE INDIA - LANGUAGE CONFIGURATION")
print("=" * 50)

print("Total supported languages:", len(LANGUAGES))

for language, code in LANGUAGES.items():
    print(f"{language:15} -> {code}")

print("\nKannada code:", get_language_code("Kannada"))
print("Odia code:", get_language_code("Odia"))
print("Hindi supported:", is_supported_language("Hindi"))
print("French supported:", is_supported_language("French"))

assert len(LANGUAGES) == 23
assert get_language_code("Kannada") == "kan_Knda"
assert get_language_code("Odia") == "ory_Orya"
assert not is_supported_language("French")

print("\nAll language configuration tests passed!")
