# Nvidiator Android: a cut-down version of NVDA's languageHandler.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
# Like NVDA, it installs _, ngettext, pgettext and npgettext as builtins from NVDA's own
# translation catalogue (nvda.mo), so NVDA's modules speak in the user's language.
import builtins
import gettext
import os

import globalVars

curLang = "en"
_translations = gettext.NullTranslations()


def _localeDir():
	return os.path.join(globalVars.appDir, "locale")


def listAvailableLanguages():
	d = _localeDir()
	langs = ["en"]
	for name in sorted(os.listdir(d)):
		if os.path.isfile(os.path.join(d, name, "LC_MESSAGES", "nvda.mo")):
			langs.append(name)
	return langs


def normalizeLanguage(lang: str) -> str:
	lang = (lang or "en").replace("-", "_")
	parts = lang.split("_")
	if len(parts) > 1:
		return parts[0].lower() + "_" + parts[1].upper()
	return parts[0].lower()


def _pickLocale(lang: str) -> str:
	"""Return the best NVDA locale directory for an Android language tag like 'ur_PK'."""
	lang = normalizeLanguage(lang)
	d = _localeDir()
	for cand in (lang, lang.split("_")[0]):
		if os.path.isdir(os.path.join(d, cand)):
			return cand
	return "en"


# Nvidiator's interface says "Nvidiator" where NVDA says "NVDA" ("Nvidiator menu", "Exit
# Nvidiator", "Welcome to Nvidiator"). Only the translated text shown or spoken to the user is
# changed; module names, APIs, gesture identifiers (kb:NVDA+n) and the add-on format stay NVDA's.
BRAND = "Nvidiator"


def brand(text):
	if isinstance(text, str) and "NVDA" in text:
		return text.replace("NVDA", BRAND)
	return text


def _installBranded(translations) -> None:
	translations.install(names=["ngettext", "pgettext", "npgettext"])
	g, ng, pg, npg = translations.gettext, translations.ngettext, translations.pgettext, translations.npgettext

	def _(message):
		return brand(g(message))

	def ngettext(singular, plural, n):
		return brand(ng(singular, plural, n))

	def pgettext(context, message):
		return brand(pg(context, message))

	def npgettext(context, singular, plural, n):
		return brand(npg(context, singular, plural, n))

	builtins._ = _
	builtins.ngettext = ngettext
	builtins.pgettext = pgettext
	builtins.npgettext = npgettext


def setLanguage(lang: str) -> str:
	global curLang, _translations
	curLang = _pickLocale(lang)
	try:
		_translations = gettext.translation("nvda", localedir=_localeDir(), languages=[curLang])
	except OSError:
		_translations = gettext.NullTranslations()
	_installBranded(_translations)
	return curLang


def getLanguage() -> str:
	return curLang


# Make sure the builtins exist even before setLanguage is called, as NVDA modules use them at import.
if not hasattr(builtins, "_"):
	_installBranded(gettext.NullTranslations())

_LANGUAGE_NAMES = {
	"auto": "Automatic",
	"af": "Afrikaans",
	"am": "Amharic",
	"ar": "Arabic",
	"az": "Azerbaijani",
	"be": "Belarusian",
	"bg": "Bulgarian",
	"bn": "Bengali",
	"bs": "Bosnian",
	"ca": "Catalan",
	"cs": "Czech",
	"cy": "Welsh",
	"da": "Danish",
	"de": "German",
	"de_CH": "German (Switzerland)",
	"el": "Greek",
	"en": "English",
	"en_GB": "English (United Kingdom)",
	"en_US": "English (United States)",
	"eo": "Esperanto",
	"es": "Spanish",
	"es_CO": "Spanish (Colombia)",
	"et": "Estonian",
	"eu": "Basque",
	"fa": "Persian",
	"fi": "Finnish",
	"fil": "Filipino",
	"fr": "French",
	"ga": "Irish",
	"gl": "Galician",
	"gu": "Gujarati",
	"he": "Hebrew",
	"hi": "Hindi",
	"hr": "Croatian",
	"hu": "Hungarian",
	"hy": "Armenian",
	"id": "Indonesian",
	"is": "Icelandic",
	"it": "Italian",
	"ja": "Japanese",
	"ka": "Georgian",
	"kk": "Kazakh",
	"km": "Khmer",
	"kn": "Kannada",
	"ko": "Korean",
	"ky": "Kyrgyz",
	"lo": "Lao",
	"lt": "Lithuanian",
	"lv": "Latvian",
	"mk": "Macedonian",
	"ml": "Malayalam",
	"mn": "Mongolian",
	"mr": "Marathi",
	"ms": "Malay",
	"mt": "Maltese",
	"my": "Burmese",
	"nb": "Norwegian Bokmal",
	"nb_NO": "Norwegian Bokmal (Norway)",
	"ne": "Nepali",
	"nl": "Dutch",
	"nn": "Norwegian Nynorsk",
	"no": "Norwegian",
	"pa": "Punjabi",
	"pl": "Polish",
	"ps": "Pashto",
	"pt": "Portuguese",
	"pt_BR": "Portuguese (Brazil)",
	"pt_PT": "Portuguese (Portugal)",
	"ro": "Romanian",
	"ru": "Russian",
	"si": "Sinhala",
	"sk": "Slovak",
	"sl": "Slovenian",
	"so": "Somali",
	"sq": "Albanian",
	"sr": "Serbian",
	"sv": "Swedish",
	"sw": "Swahili",
	"ta": "Tamil",
	"te": "Telugu",
	"th": "Thai",
	"tl": "Tagalog",
	"tr": "Turkish",
	"uk": "Ukrainian",
	"ur": "Urdu",
	"uz": "Uzbek",
	"vi": "Vietnamese",
	"zh": "Chinese",
	"zh_CN": "Chinese (Simplified)",
	"zh_HK": "Chinese (Hong Kong)",
	"zh_TW": "Chinese (Traditional)",
	"zu": "Zulu",
}


def getLanguageDescription(language: str) -> str:
	"""Return a human-readable English name for a language tag."""
	if not language:
		return ""
	norm = normalizeLanguage(str(language))
	if norm in _LANGUAGE_NAMES:
		return _LANGUAGE_NAMES[norm]
	base = norm.split("_")[0]
	if base in _LANGUAGE_NAMES:
		return _LANGUAGE_NAMES[base]
	return str(language)


def getWindowsLanguage() -> str:
	return curLang
