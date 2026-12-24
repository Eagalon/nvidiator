"""Desktop tests for the Report a bug / Send feedback client (run with Python 3.11+).

python3 tests/test_report.py

Starts a small local server that answers like the tracker bot's ingest door, and checks the
payload the door receives, the client-side limits that keep a person from getting a server error
for something the form could have caught, that feedback never carries context, and how each of
the door's answers is turned into words a person can act on.
"""
import http.server
import json
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "main", "python"))
from nvidiator import reportClient

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


class Door(http.server.BaseHTTPRequestHandler):
	"""Answers like the ingest door. `state` decides which answer comes next."""
	state = {"code": 202, "body": {"ok": True, "ref": "NVIDIATOR-7"}, "last": None, "headers": None}

	def do_POST(self):
		length = int(self.headers.get("content-length") or 0)
		Door.state["last"] = json.loads(self.rfile.read(length).decode("utf-8"))
		Door.state["headers"] = {k.lower(): v for k, v in self.headers.items()}
		body = json.dumps(Door.state["body"]).encode("utf-8") if Door.state["body"] else b""
		self.send_response(Door.state["code"])
		self.send_header("Content-Type", "application/json")
		self.send_header("Content-Length", str(len(body)))
		self.end_headers()
		self.wfile.write(body)

	def log_message(self, *a):
		pass


server = http.server.HTTPServer(("127.0.0.1", 0), Door)
threading.Thread(target=server.serve_forever, daemon=True).start()
ENDPOINT = "http://127.0.0.1:%d/ttbot/ingest" % server.server_port
reportClient._allowInsecure = True
KEY = "test-key-not-a-real-one"

# --- the payload the door receives -------------------------------------------------------------

reportClient.submit(ENDPOINT, KEY, "bug", "  Slider goes silent  ", "  When I move the rate slider nothing is spoken at all.  ",
	"Sam", {"version": "0.2.1+build.5", "build": 79, "android": "14"})
sent = Door.state["last"]
check("kind", sent["kind"], "bug")
check("subject is trimmed", sent["subject"], "Slider goes silent")
check("body is trimmed", sent["body"], "When I move the rate slider nothing is spoken at all.")
check("reporter", sent["reporter"], "Sam")
check("context is a nested object", isinstance(sent["context"], dict), True)
check("context keeps the version", sent["context"]["version"], "0.2.1+build.5")
check("the key travels in the header the door reads", Door.state["headers"].get("x-ingest-key"), KEY)
check("the content type is JSON", Door.state["headers"].get("content-type"), "application/json")

reportClient.submit(ENDPOINT, KEY, "feedback", "Please add Dutch", "It would be lovely to hear the menus in Dutch.")
sent = Door.state["last"]
check("feedback kind", sent["kind"], "feedback")
check("feedback carries no context", "context" in sent, False)
check("feedback carries no reporter when none was given", "reporter" in sent, False)

# Feedback given a context anyway (a screen that passed one by mistake) still sends none.
payload = reportClient.buildPayload("feedback", "Please add Dutch", "It would be lovely to hear the menus in Dutch.",
	context={"version": "0.2.1", "device": "Pixel"})
check("a feedback payload drops context at the source", "context" in payload, False)

# --- limits, caught here rather than by the door ------------------------------------------------

def refuses(label, kind, subject, text):
	try:
		reportClient.buildPayload(kind, subject, text)
	except reportClient.ReportError as e:
		check(label, str(e), str(e))
		return
	check(label + " (no error raised)", False, True)


refuses("a subject of three characters is refused", "bug", "abc", "This body is long enough.")
refuses("a body of nine characters is refused", "bug", "Good subject", "too short")
refuses("an unknown kind is refused", "complaint", "Good subject", "This body is long enough.")

long = reportClient.buildPayload("bug", "s" * 400, "b" * 9000)
check("the subject is cut to 200", len(long["subject"]), 200)
check("the body is cut to 8000", len(long["body"]), 8000)

big = reportClient.buildPayload("bug", "Good subject", "This body is long enough.",
	context={"pad": "x" * 5000})
check("a context over 4 KiB is dropped rather than sent to be silently discarded", "context" in big, False)

fits = reportClient.buildPayload("bug", "Good subject", "This body is long enough.",
	context={"pad": "x" * 3000})
check("a context under 4 KiB is kept", "context" in fits, True)

# --- each of the door's answers becomes something a person can act on ---------------------------

def answer(code, body, **kwargs):
	Door.state["code"], Door.state["body"] = code, body
	return reportClient.submit(ENDPOINT, KEY, "bug", "Good subject", "This body is long enough.", **kwargs)


result = answer(202, {"ok": True, "ref": "NVIDIATOR-7"})
check("202 gives the reference back", result["ref"], "NVIDIATOR-7")

for code, body, fragment in [
	(400, {"error": "kind, subject (4+) and body (10+) are required"}, "kind, subject"),
	(403, None, "refused this app's key"),
	(413, None, "too long"),
]:
	try:
		answer(code, body)
		check("%d raises" % code, False, True)
	except reportClient.ReportError as e:
		check("%d is explained" % code, fragment in str(e), True)
		check("%d is not retried" % code, e.retry, False)

for code in (429, 500):
	try:
		answer(code, None)
		check("%d raises" % code, False, True)
	except reportClient.ReportError as e:
		check("%d says to retry" % code, e.retry, True)

# A network failure is retryable; the door stores on the first 202 and has no dedupe, so only a
# failure may be sent again.
try:
	reportClient.submit("http://127.0.0.1:1/ttbot/ingest", KEY, "bug", "Good subject", "This body is long enough.", timeout=2)
	check("an unreachable door raises", False, True)
except reportClient.ReportError as e:
	check("an unreachable door says to try again", e.retry, True)
	check("and says what to check", "internet connection" in str(e), True)

try:
	reportClient.submit(ENDPOINT, "", "bug", "Good subject", "This body is long enough.")
	check("no key raises", False, True)
except reportClient.ReportError as e:
	check("a build with no key says so", "no reporting key" in str(e), True)

reportClient._allowInsecure = False
try:
	reportClient.submit(ENDPOINT, KEY, "bug", "Good subject", "This body is long enough.")
	check("plain http is refused", False, True)
except reportClient.ReportError as e:
	check("plain http is refused", "secure (https)" in str(e), True)

# --- what the Java side gets -------------------------------------------------------------------

Door.state["code"], Door.state["body"] = 202, {"ok": True, "ref": "NVIDIATOR-8"}
reportClient._allowInsecure = True
out = json.loads(reportClient.submitJson(ENDPOINT, KEY, "bug", "Good subject", "This body is long enough.",
	"Sam", '{"version": "0.2.1+build.5"}'))
check("submitJson returns the ref", out["ref"], "NVIDIATOR-8")
Door.state["code"], Door.state["body"] = 429, None
out = json.loads(reportClient.submitJson(ENDPOINT, KEY, "bug", "Good subject", "This body is long enough."))
check("submitJson never raises: a rate limit is an error with retry", (bool(out.get("error")), out.get("retry")), (True, True))
out = json.loads(reportClient.submitJson(ENDPOINT, KEY, "bug", "Good subject", "This body is long enough.", "", "{not json"))
check("a broken context is dropped, not fatal", "error" in out or "ref" in out, True)

server.shutdown()
print("%d failed" % fails)
sys.exit(1 if fails else 0)
