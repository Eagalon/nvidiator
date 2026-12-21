# Nvidiator Android: text utilities NVDA add-ons import, for real: unicode
# normalization, UTF-16 offset handling (what Windows APIs expose), and the
# language/paragraph helpers speech uses. Part of Nvidiator Android, an unofficial
# experimental port of NVDA to Android. Covered by the GNU General Public License,
# version 2.

import unicodedata
import re


def normalize(text, form="NFC"):
	"""Unicode-normalizes text the way NVDA stores it (NFC by default)."""
	try:
		return unicodedata.normalize(form, str(text or ""))
	except Exception:
		return str(text or "")


def utf16Length(text):
	"""The length of the text in UTF-16 code units: what a Windows character offset means."""
	count = 0
	for ch in str(text or ""):
		count += 2 if ord(ch) > 0xFFFF else 1
	return count


def utf16OffsetToCodePoint(text, offset16):
	"""Converts a UTF-16 offset into a code-point index of the text."""
	offset16 = int(offset16)
	seen = 0
	for i, ch in enumerate(str(text or "")):
		if seen >= offset16:
			return i
		seen += 2 if ord(ch) > 0xFFFF else 1
	return len(text or "")


def codePointOffsetToUtf16(text, offset):
	"""Converts a code-point index into a UTF-16 offset."""
	offset = int(offset)
	t = str(text or "")
	seen = 0
	for i, ch in enumerate(t):
		if i >= offset:
			return seen
		seen += 2 if ord(ch) > 0xFFFF else 1
	return utf16Length(t)


def getLeadingNonSpaceChars(text):
	"""The run of non-space characters at the start of the text (speech's context probe)."""
	m = re.match(r"\s*(\S+)", str(text or ""))
	return m.group(1)[:1] if m else ""


def isSuspiciousRTL(text):
	"""True when strong right-to-left characters dominate the text."""
	t = str(text or "")
	rtl = sum(1 for ch in t if unicodedata.bidirectional(ch) in ("R", "AL"))
	ltr = sum(1 for ch in t if unicodedata.bidirectional(ch) in ("L",))
	return rtl > ltr and rtl > 0


def startsNewParagraph(prev, cur):
	"""True when the new text should be spoken as its own paragraph."""
	p = str(prev or "")
	c = str(cur or "")
	if not p:
		return True
	return (p.endswith("\n") or p.endswith(". ") or p.endswith(".\n")) and bool(c.strip())
