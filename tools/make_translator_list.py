#!/usr/bin/env python3
"""Write docs/translation/strings-en.tsv, the list a translator works from.

One row per string in src/main/res/values/strings.xml: the name, a tab, and the English as a person
reads or hears it. The row keeps the escapes that carry meaning and drops the ones that are only
XML: an apostrophe is written plainly, and a paragraph break stays visible as \\n, because a
translator has to know where the app breaks a line and has to put it back.

Run it after changing strings.xml. tests/test_own_strings.py regenerates the same rows and compares
them with the file on disk, so a list that has drifted fails rather than being trusted.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
STRINGS = os.path.join(ROOT, "src", "main", "res", "values", "strings.xml")
OUT = os.path.join(ROOT, "docs", "translation", "strings-en.tsv")

HEADER = [
	"# The app's own strings, as English, for a translator.",
	"# Generated from src/main/res/values/strings.xml by tools/make_translator_list.py.",
	"# name<TAB>english. \\n marks a line break in the app: keep it, and keep %1$s and friends.",
	"# When you write the XML, escape an apostrophe as \\' and an ampersand as &amp;.",
]

ENTRY = re.compile(r'<string name="([^"]+)"[^>]*>(.*?)</string>', re.S)


def plain(text):
	"""The XML text as a translator should read it: apostrophes plain, line breaks still marked."""
	return text.replace("\\'", "'").replace('\\"', '"')


def rows(strings_xml):
	"""Every (name, english) pair in a strings.xml text, in file order."""
	return [(name, plain(text)) for name, text in ENTRY.findall(strings_xml)]


def read_rows(path):
	"""The rows of an existing list, in file order."""
	if not os.path.exists(path):
		return []
	out = []
	with open(path, encoding="utf-8") as fh:
		for line in fh:
			if line.startswith("#") or not line.strip():
				continue
			parts = line.rstrip("\n").split("\t")
			if len(parts) == 2:
				out.append((parts[0], parts[1]))
	return out


def main():
	with open(STRINGS, encoding="utf-8") as fh:
		pairs = rows(fh.read())
	os.makedirs(os.path.dirname(OUT), exist_ok=True)
	with open(OUT, "w", encoding="utf-8") as fh:
		for line in HEADER:
			fh.write(line + "\n")
		for name, english in pairs:
			fh.write("%s\t%s\n" % (name, english))
	print("%d rows written to %s" % (len(pairs), os.path.relpath(OUT, ROOT)))


if __name__ == "__main__":
	sys.exit(main())
