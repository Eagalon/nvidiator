"""Roles, states and format fields must speak NVDA's translated wording.

Run with Python 3.11:  python3 tests/test_displaystring.py

This is the regression test for utils/displayString.py. Before the fix it reported the member's
own name ("checkbox", "editabletext"), so the 156 role labels and 51 state labels in NVDA's
translations were built at import and never used, in every language.

One trap worth knowing: bridge.setLanguage rebuilds those label tables by deleting and
re-importing controlTypes, so a class object held across a language switch keeps the old
language. The helpers below re-import after every switch on purpose.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "main", "python"))

from nvidiator import bridge

APPDIR = os.path.join(HERE, "..", "src", "main", "assets", "nvda")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def tables():
	"""The current language's label tables, re-imported so a switch is visible."""
	import controlTypes
	from controlTypes.formatFields import TextAlign
	from controlTypes.isCurrent import IsCurrent

	return controlTypes.Role, controlTypes.State, TextAlign, IsCurrent


assert bridge.init(APPDIR, "en_US") == "en"
Role, State, TextAlign, IsCurrent = tables()

# --- English: NVDA's own wording, not the member name ---------------------------------------
check("role checkbox", Role.CHECKBOX.displayString, "check box")
check("role edit field", Role.EDITABLETEXT.displayString, "edit")
check("role static text", Role.STATICTEXT.displayString, "text")
check("role title bar", Role.TITLEBAR.displayString, "title bar")
check("role tool bar", Role.TOOLBAR.displayString, "tool bar")
check("state checked", State.CHECKED.displayString, "checked")
check("state not checked", State.CHECKED.negativeDisplayString, "not checked")
check("format field text align", TextAlign.LEFT.displayString, "align left")
check("isCurrent yes", IsCurrent.YES.displayString, "current")

# --- the empty label is a label, not a miss ---------------------------------------------------
# IsCurrent.NO is translated as the empty string ("nothing extra to say for a plain item"). It
# must come back empty rather than fall through to the member name.
check("isCurrent no is empty", IsCurrent.NO.displayString, "")

# --- German: the same labels through NVDA's catalogue ---------------------------------------
bridge.setLanguage("de_DE")
Role, State, TextAlign, IsCurrent = tables()
check("german role checkbox", Role.CHECKBOX.displayString, "Kontrollfeld")
check("german role edit field", Role.EDITABLETEXT.displayString, "Eingabefeld")
check("german state checked", State.CHECKED.displayString, "aktiviert")
check("german format field text align", TextAlign.LEFT.displayString, "linksbündig")
check("german isCurrent yes", IsCurrent.YES.displayString, "Aktuell")

# --- fallback for a member with no label ------------------------------------------------------
# A role NVDA adds before its translators catch up must still say something rather than raise.
from utils.displayString import DisplayStringIntEnum, DisplayStringStrEnum


class _Bare(DisplayStringIntEnum):
	NEW_THING = 1


class _BareStr(DisplayStringStrEnum):
	OTHER_THING = "x"


check("unlabelled int member falls back to its name", _Bare.NEW_THING.displayString, "new thing")
check("unlabelled str member falls back to its name", _BareStr.OTHER_THING.displayString, "other thing")

# --- the enum still behaves like the enum it stands in for ------------------------------------
bridge.setLanguage("en")
Role, State, TextAlign, IsCurrent = tables()
check("role is still an int", isinstance(Role.CHECKBOX, int), True)
check("role value is unchanged", Role.CHECKBOX.value, 5)
check("role lookup by name", Role["CHECKBOX"], Role.CHECKBOX)
check("role comparison", Role.CHECKBOX == 5, True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
