
"""
GridPulse India - Translation Language Configuration

Supported languages:
English + 22 languages in the Eighth Schedule.
"""

LANGUAGES = {
    "English": "eng_Latn",
    "Assamese": "asm_Beng",
    "Bengali": "ben_Beng",
    "Bodo": "brx_Deva",
    "Dogri": "doi_Deva",
    "Gujarati": "guj_Gujr",
    "Hindi": "hin_Deva",
    "Kannada": "kan_Knda",
    "Kashmiri": "kas_Arab",
    "Konkani": "gom_Deva",
    "Maithili": "mai_Deva",
    "Malayalam": "mal_Mlym",
    "Manipuri": "mni_Beng",
    "Marathi": "mar_Deva",
    "Nepali": "npi_Deva",
    "Odia": "ory_Orya",
    "Punjabi": "pan_Guru",
    "Sanskrit": "san_Deva",
    "Santali": "sat_Olck",
    "Sindhi": "snd_Arab",
    "Tamil": "tam_Taml",
    "Telugu": "tel_Telu",
    "Urdu": "urd_Arab",
}

DEFAULT_LANGUAGE = "English"
DEFAULT_LANGUAGE_CODE = "eng_Latn"


def get_language_code(language_name):
    """Return the IndicTrans2 code for a language."""
    return LANGUAGES.get(language_name)


def get_supported_languages():
    """Return all supported language names."""
    return list(LANGUAGES.keys())


def is_supported_language(language_name):
    """Check whether a language is supported."""
    return language_name in LANGUAGES
