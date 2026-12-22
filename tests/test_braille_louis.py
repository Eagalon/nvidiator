"""Tests for the liblouis seam: the library loads, a real table translates text to braille
cells, and back translation returns the text it started from.

Run: python3 tests/test_braille_louis.py

Needs the pieces tools/build_liblouis_android.sh produces:
  build/liblouis/host/liblouis.so          (or LOUIS_LIB=/path/to/liblouis.so)
  src/main/assets/liblouis-tables.zip      (or LOUIS_TABLES=/path/to/tables)

The tables are read out of the archive the app ships, not out of the source tree, so what is
tested here is what an installed Nvidiator carries.
"""
import os
import shutil
import sys
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
sys.path.insert(0, os.path.join(ROOT, "src", "main", "python"))

fails = 0


def check(name, got, wanted):
	global fails
	if got == wanted:
		print("PASS %s: %r" % (name, got))
	else:
		fails += 1
		print("FAIL %s: %r  wanted %r" % (name, got, wanted))


tmp = tempfile.mkdtemp()
try:
	lib = os.environ.get("LOUIS_LIB") or os.path.join(ROOT, "build", "liblouis", "host", "liblouis.so")
	tables = os.environ.get("LOUIS_TABLES") or os.path.join(tmp, "tables")
	asset = os.path.join(ROOT, "src", "main", "assets", "liblouis-tables.zip")
	if not os.environ.get("LOUIS_TABLES"):
		if not os.path.isfile(asset):
			print("FAIL no %s: run tools/build_liblouis_android.sh first" % asset)
			sys.exit(1)
		os.makedirs(tables, exist_ok=True)
		with zipfile.ZipFile(asset) as z:
			z.extractall(tables)
	if not os.path.isfile(lib):
		print("FAIL no %s: run tools/build_liblouis_android.sh first" % lib)
		sys.exit(1)
	os.environ["LOUIS_LIB"] = lib
	os.environ["LOUIS_TABLES"] = tables

	from nvidiator import louis

	check("the library loads", louis.available(), True)
	check("the shipped tables are there", os.path.isfile(os.path.join(tables, "en-us-g2.ctb")), True)
	check("more than 200 tables shipped", len(louis.tables()) > 200, True)

	# Grade 2 English: "hello world" is five letters, a space, then the one-cell contraction for
	# "world". The cells are pinned exactly, so a changed table or a changed mode shows up here
	# rather than on someone's display.
	cells = louis.translate("hello world")
	check("grade 2 translates to cells", cells, [19, 17, 7, 7, 21, 0, 56, 58])
	check("and to Unicode braille", louis.translateToUnicode("hello world"), "⠓⠑⠇⠇⠕⠀⠸⠺")

	# Back translation is what a braille keyboard needs: cells in, text out.
	check("back translation returns the text", louis.backTranslate(cells), "hello world")

	# Grade 1 leaves the letters alone and is the table to check a plain mapping against.
	check("grade 1 maps letters one to one", louis.translate("abc", "en-us-g1.ctb"), [1, 3, 9])

	# Computer braille is the other thing a keyboard needs: what the user pressed.
	check("computer braille maps digits and letters", louis.translate("a1", "en-us-comp8.ctb"), [1, 2])

	check("empty text is no cells", louis.translate(""), [])

	# The keyboard sends its cells to Python as text ("19,17,7"), because that is what crosses the
	# bridge; this is the parser on the other side, and the word it gives back.
	check("cells parse from the keyboard", louis.cellsFromCsv("19,17,7,7,21,0,56,58"),
		[19, 17, 7, 7, 21, 0, 56, 58])
	check("and make the word again",
		louis.backTranslate(louis.cellsFromCsv("19,17,7,7,21,0,56,58")), "hello world")
	check("nonsense cells are dropped, not guessed", louis.cellsFromCsv("19, x, ,17"), [19, 17])
	check("nothing is no cells", louis.cellsFromCsv(""), [])
	try:
		louis.translate("hello", "no-such-table.ctb")
		got = "translated"
	except louis.LouisError:
		got = "refused"
	check("a missing table is refused", got, "refused")

	# A library that cannot be found must report itself as unavailable rather than crash the
	# reader, because braille is optional and speech is not.
	louis._lib = None
	louis._libError = ""
	louis._dirs = (tables, os.path.join(tmp, "no-such-dir"))
	check("a missing library is unavailable, not fatal", louis.available(), False)
	try:
		louis.translate("hello")
		got = "translated"
	except louis.LouisError:
		got = "raised"
	check("and translating says so", got, "raised")
	louis._lib = None
	louis._libError = ""
	louis._dirs = None
	os.environ["LOUIS_LIB"] = lib
	check("and it comes back when the library is there again", louis.available(), True)
finally:
	shutil.rmtree(tmp, ignore_errors=True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
