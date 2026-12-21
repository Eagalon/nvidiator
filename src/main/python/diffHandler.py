# Nvidiator Android: NVDA's difference engine, for real, on Python's own difflib. Braille
# and say-all use it to find what actually changed between two texts, and add-ons call it
# to highlight updates. Part of Nvidiator Android, an unofficial port of NVDA
# to Android. Covered by the GNU General Public License, version 2.

import difflib


def diff(oldText, newText):
	"""The changed region between two texts: (start, end, replacement) in the NEW text.
	start/end are code-point indexes; when nothing changed, returns None."""
	old, new = str(oldText or ""), str(newText or "")
	sm = difflib.SequenceMatcher(a=old, b=new, autojunk=False)
	opcodes = sm.get_opcodes()
	for tag, i1, i2, j1, j2 in opcodes:
		if tag == "equal":
			continue
		# The first difference decides the range; NVDA needs one span to speak.
		if tag == "replace":
			return (j1, j2, new[j1:j2])
		if tag == "insert":
			return (j1, j2, new[j1:j2])
		if tag == "delete":
			return (j1, j1, "")
	return None


def diffChunks(oldText, newText):
	"""Every change as a list of (start, end, replacement), in order."""
	old, new = str(oldText or ""), str(newText or "")
	sm = difflib.SequenceMatcher(a=old, b=new, autojunk=False)
	out = []
	for tag, i1, i2, j1, j2 in sm.get_opcodes():
		if tag == "equal":
			continue
		out.append((j1, j2, new[j1:j2]))
	return out


def getAddedLines(oldText, newText):
	"""The whole lines of newText that were added or changed, as a list."""
	old, new = str(oldText or ""), str(newText or "")
	sm = difflib.SequenceMatcher(a=old.splitlines(), b=new.splitlines(), autojunk=False)
	added = []
	for tag, i1, i2, j1, j2 in sm.get_opcodes():
		if tag in ("insert", "replace"):
			added.extend(new.splitlines()[j1:j2])
	return added


#: NVDA core names this module-level function "getDiff" in some call sites.
getDiff = diff


class _OldDiffProvider:
	"""Kept for add-ons that call the old provider-style API."""

	def getRangeOfNewTextPortion(self, oldText, newText):
		r = diff(oldText, newText)
		if r is None:
			return (0, 0)
		return (r[0], r[1])


diffProvider = _OldDiffProvider()
