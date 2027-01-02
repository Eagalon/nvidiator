# Translating Nvidiator

Nvidiator speaks in two voices, and they are translated in two different places. Knowing which is
which is the whole job.

## 1. NVDA's own words

Menus, dialogs, settings names, gesture descriptions, script names, and the messages the screen
reader speaks while it works ("Browsing mode", "Not in a document", and so on) are NVDA's. The app
does not carry its own copy of them. They come from NVDA's source and NVDA's translations, through
the bridge:

- `NvdaPy.msg(key, fallback)` asks the bridge for a message by key;
- `bridge.messages()` returns the catalogue for the current NVDA locale;
- gettext looks the key up in that locale's `nvda.mo`.

So these are already translated for any language NVDA itself ships. Hindi is one: `hi/nvda.mo`
exists upstream. Nothing needs to be done here, and nothing should be added: a copy would drift
from NVDA's wording.

## 2. The app's own words

The Android side of the app has its own text: gesture and key hints, notes about how a setting
behaves on a phone, the tutorial, the quick reference, the update prompt, the speech dictionary
dialog, and the store screens. That text lives in `src/main/res/values/strings.xml` and is
translated by adding a values directory:

```
src/main/res/values-hi/strings.xml
src/main/res/values-bn/strings.xml
```

Android picks the closest match for the device language and falls back to `values/strings.xml`
per string, so a partial translation is safe: untranslated names stay English and nothing breaks.

Arabic is the worked example in this repository: `src/main/res/values-ar/strings.xml` carries 615 of
the app's 679 strings. That is the shape a translation takes here, and partial coverage is normal.

`docs/translation/strings-en.tsv` is the list to translate: one row per string, name then English.
`tools/make_translator_list.py` writes it from `strings.xml`, and a test regenerates the same rows
and compares them with the file, so it cannot go stale in either the names or the words.

## What is needed now

**Hindi (hi).** NVDA's own wording already arrives in Hindi. The app's own 679 strings do not.
They need a translator working from `strings-en.tsv`; the result is `values-hi/strings.xml`.

**Bengali (bn).** NVDA ships Bengali character and symbol dictionaries but no message catalogue, so
NVDA's own wording has no Bengali to inherit. Bengali needs both surfaces: the app's own strings
from `strings-en.tsv`, and, separately, an NVDA-side catalogue for the reader's own messages. That
is a native speaker's work. Machine translation is not a substitute here: a screen reader is read
aloud, at speed, in the user's ear, and a wrong word is worse than an English one.

## Rules for a translator

- Keep `%1$s`, `%2$s` and friends exactly as they are, in the same order unless the sentence needs
  them reordered. Android numbers them by position in the arguments, not in the sentence, so
  reordering the text is fine; dropping one is not.
- A row can contain `\n`. That is a line break the app shows or says, so keep it and put it back
  where the sentence breaks; the same goes for a row that starts or ends with one.
- The list writes apostrophes plainly. In the XML they must be escaped as `\'`, and `&` as `&amp;`.
- Do not translate `Nvidiator`, `NVDA`, `NV Access`, file paths, key names, or the text inside
  `service_summary` and `service_description` that names NVDA itself.
- Screen reader users hear punctuation and capitalization only when the reader is set to say it,
  so do not rely on either for meaning.
