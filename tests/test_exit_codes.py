"""A test file that prints FAIL and exits 0 is a test file that cannot fail.

Run with Python 3:  python3 tests/test_exit_codes.py

Nine files in this directory used to end after printing their failure count, so a run that
reported failures still exited 0. Anything that trusted exit codes called them green. This
checks the shape of every test file here:

- its last statement must be a sys.exit(...) call, and that call must not be a literal
  sys.exit(0), which would ignore whatever the file just reported;
- or, if it does not exit explicitly, it must fail by bare `assert`, which raises and exits
  non-zero;
- and a file that exits explicitly must import sys, or the tail cannot run.

This is a static check on purpose: running all the files from inside one of them would take
minutes and would report their missing fixtures as failures of this test. CI runs the files
themselves.
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SELF = os.path.basename(__file__)

fails = 0


def check(label, ok, extra=""):
	global fails
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ("" if ok else ": " + str(extra)))


def last_statement(text):
	"""The file's last line that is neither blank nor a comment."""
	lines = [ln.strip() for ln in text.splitlines() if ln.strip() and not ln.strip().startswith("#")]
	return lines[-1] if lines else ""


files = sorted(n for n in os.listdir(HERE) if n.startswith("test_") and n.endswith(".py") and n != SELF)
check("found the test files", len(files) > 30, len(files))

for name in files:
	text = open(os.path.join(HERE, name), encoding="utf-8").read()
	tail = last_statement(text)
	exits = re.search(r"sys\.exit\((?:[^()]|\([^()]*\))*\)\s*$", tail) is not None
	imports_sys = re.search(r"^import\b.*\bsys\b", text, re.M) is not None

	if exits:
		check(name + " exits with a code that can be non-zero", tail != "sys.exit(0)", tail)
		check(name + " imports sys", imports_sys, tail)
	else:
		check(name + " fails by assertion, so it cannot exit 0 on a failure",
			re.search(r"^\s*assert\s", text, re.M) is not None, tail)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
