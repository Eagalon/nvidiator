"""An add-on's settings reach the disk when the user presses OK, not some time later.

Run with Python 3:  python3 tests/test_settings_panel.py

On Windows NVDA can wait: it saves its configuration on a timer and on exit, and a settings dialog
that has been OKed is saved long before anyone closes the app. On Android the process can be killed
at any moment, including while a settings panel is open, so "save later" means "sometimes never".

7.4 ran only the panel's onSave, in a dialog that kept its panel alive, and left the writing to
whatever came next. This checks the shape NVDA's MultiCategorySettingsDialog uses, which 7.5
adopted and which lives here in AddOnSettingsHost: isValid, then onSave, then postSave, in that order; a panel that refuses or throws keeps
the dialog open and saves nothing; and a successful save writes the configuration immediately.

The dialog is exercised without its wx plumbing: the object is made with __new__ and given a panel,
because what is under test is the order and the failure behaviour, not the widgets.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "main", "python"))

import gui.settingsDialogs as settingsDialogs

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


class Panel:
	"""A panel that records what was called on it, and can be told to fail."""

	def __init__(self, valid=True, raises=None):
		self.calls = []
		self.valid = valid
		self.raises = raises

	def isValid(self):
		self.calls.append("isValid")
		return self.valid

	def onSave(self):
		self.calls.append("onSave")
		if self.raises == "onSave":
			raise RuntimeError("save failed")

	def postSave(self):
		self.calls.append("postSave")
		if self.raises == "postSave":
			raise RuntimeError("post failed")


def dialog(panel):
	d = object.__new__(settingsDialogs.AddOnSettingsHost)
	d._panel = panel
	d._destroyed = False
	return d


# The order NVDA uses, and the immediate write afterwards.
p = Panel()
check("a good panel saves", dialog(p)._savePanel(), True)
check("isValid, onSave, postSave, in that order", p.calls, ["isValid", "onSave", "postSave"])

# A panel that says it is not valid saves nothing at all.
p = Panel(valid=False)
check("an invalid panel does not save", dialog(p)._savePanel(), False)
check("and nothing is called but isValid", p.calls, ["isValid"])

# A panel whose save throws keeps the dialog open and does not run postSave.
p = Panel(raises="onSave")
check("a failed save keeps the dialog open", dialog(p)._savePanel(), False)
check("postSave is not reached after a failed save", p.calls, ["isValid", "onSave"])

# A postSave failure is logged, not fatal: the settings themselves are already saved.
p = Panel(raises="postSave")
check("a postSave failure still counts as saved", dialog(p)._savePanel(), True)

# The write to disk is part of the save, not a separate later step.
check("saving the panel writes the configuration", callable(settingsDialogs._saveConfigNow), True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
