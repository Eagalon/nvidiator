"""My reports: the client the app reads and replies with (docs/device-api.md in the tracker repo).

Run with Python 3:  python3 tests/test_ticket_client.py

Starts a small local server that answers the way the device door does, and checks what the app
sends and how each of the door's answers is turned into something a person can act on. The token
is a secret, so this also checks it never ends up in a URL or in a message the person sees.
"""
import http.server
import json
import os
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src", "main", "python"))
from nvidiator import ticketClient

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def ok(label, got):
	check(label, bool(got), True)


class Door(http.server.BaseHTTPRequestHandler):
	"""Answers the way the device door does. `state` says what each route answers next."""

	state = {
		"register": (201, {"ok": True, "device_id": 3, "project": "nvi", "token": "tok-abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG"}),
		"tickets": (200, {"count": 2, "tickets": [
			{"ref": "NVIDIATOR-24", "kind": "bug", "subject": "Notification shows no app name",
			 "status": "open", "filed_at": "2026-12-24T16:58:02+00:00", "replies": 1},
			{"ref": "NVIDIATOR-21", "kind": "feedback", "subject": "The rate slider is lovely",
			 "status": "fixed", "filed_at": "2026-12-20T09:00:00+00:00", "replies": 0}]}),
		"thread": (200, {"ref": "NVIDIATOR-24", "project": "nvi", "kind": "bug",
			"subject": "Notification shows no app name", "body": "It reads the text and not the app.",
			"status": "open", "filed_at": "2026-12-24T16:58:02+00:00", "reporter": "Patricus",
			"replies": [
				{"author": "app device 3", "from": "app", "body": "Still happening after the update.",
				 "at": "2026-12-24T17:10:00+00:00"},
				{"author": "Eagalon", "from": "telegram", "body": "Which build?", "at": "2026-12-24T17:20:00+00:00"}]}),
		"note": (201, {"ok": True, "ref": "NVIDIATOR-24", "status": "open"}),
		"requests": [],
	}

	def _answer(self, key):
		code, body = Door.state[key]
		raw = json.dumps(body).encode("utf-8") if body is not None else b""
		self.send_response(code)
		self.send_header("Content-Type", "application/json")
		self.send_header("Content-Length", str(len(raw)))
		self.end_headers()
		self.wfile.write(raw)

	def _record(self, body):
		Door.state["requests"].append({
			"method": self.command, "path": self.path,
			"headers": {k.lower(): v for k, v in self.headers.items()}, "body": body})

	def do_GET(self):
		self._record(None)
		if self.path == "/ttbot/tickets":
			self._answer("tickets")
		elif self.path.startswith("/ttbot/tickets/"):
			self._answer("thread")
		else:
			self._answer("missing")

	def do_POST(self):
		length = int(self.headers.get("content-length") or 0)
		body = json.loads(self.rfile.read(length).decode("utf-8")) if length else None
		self._record(body)
		if self.path == "/ttbot/register":
			self._answer("register")
		elif self.path.endswith("/notes"):
			self._answer("note")
		else:
			self._answer("missing")

	def log_message(self, *a):
		pass


server = http.server.HTTPServer(("127.0.0.1", 0), Door)
threading.Thread(target=server.serve_forever, daemon=True).start()
BASE = "http://127.0.0.1:%d/ttbot" % server.server_port
ticketClient._allowInsecure = True
KEY = "test-key-not-a-real-one"
TOKEN = "tok-abcdefghijklmnopqrstuvwxyz0123456789ABCDEFG"


def reset(**routes):
	Door.state["requests"] = []
	Door.state["missing"] = (404, {"error": "not found"})
	Door.state["thread"] = (200, {
		"ref": "NVIDIATOR-24", "project": "nvi", "kind": "bug",
		"subject": "Notification shows no app name", "body": "It reads the text and not the app.",
		"status": "open", "filed_at": "2026-12-24T16:58:02+00:00", "reporter": "Patricus",
		"replies": [
			{"author": "app device 3", "from": "app", "body": "Still happening after the update.",
			 "at": "2026-12-24T17:10:00+00:00"},
			{"author": "Eagalon", "from": "telegram", "body": "Which build?", "at": "2026-12-24T17:20:00+00:00"}]})
	for k, v in routes.items():
		Door.state[k] = v


def last():
	return Door.state["requests"][-1] if Door.state["requests"] else {}


# --- the base, and what is refused before anything is sent ------------------------------------

check("the report endpoint gives the same base as the base itself",
	ticketClient.baseOf("https://ttbot.cinovasoft.com/ttbot/ingest"), "https://ttbot.cinovasoft.com/ttbot")
check("and a trailing slash is not doubled", ticketClient.baseOf("https://x/ttbot/"), "https://x/ttbot")

reset()
answer = json.loads(ticketClient.registerJson(BASE, "", "12345678-abcd"))
ok("a build with no key cannot register", answer.get("error"))
check("and nothing was sent", len(Door.state["requests"]), 0)

reset()
answer = json.loads(ticketClient.ticketsJson(BASE, ""))
check("a phone with no token is asked to register", answer.get("register"), True)
check("and nothing was sent", len(Door.state["requests"]), 0)

reset()
answer = json.loads(ticketClient.ticketsJson(BASE, "a token with a space"))
check("a token that cannot go in a header is refused, not sent", answer.get("register"), True)
check("and nothing was sent", len(Door.state["requests"]), 0)

reset()
answer = json.loads(ticketClient.threadJson(BASE, TOKEN, "../../admin"))
ok("a ref that is not a ref is refused", answer.get("error"))
check("and nothing was sent", len(Door.state["requests"]), 0)

ticketClient._allowInsecure = False
reset()
answer = json.loads(ticketClient.ticketsJson("http://example.com/ttbot", TOKEN))
ok("a plain http base is refused", answer.get("error"))
ticketClient._allowInsecure = True

# --- registering ------------------------------------------------------------------------------

reset()
answer = json.loads(ticketClient.registerJson(BASE, KEY, "9f0c8d2e-1111-2222-3333-444455556666"))
check("register returns the token", answer.get("token"), TOKEN)
check("and the device number", answer.get("device"), 3)
sent = last()
check("register posts the install id", sent["body"], {"install_id": "9f0c8d2e-1111-2222-3333-444455556666"})
check("and carries the shared key", sent["headers"].get("x-ingest-key"), KEY)
check("the token is not in the request path", TOKEN in sent["path"], False)

# --- the list ---------------------------------------------------------------------------------

reset()
answer = json.loads(ticketClient.ticketsJson(BASE, TOKEN))
check("the list comes back as the door sent it", answer.get("count"), 2)
check("with the newest first, as the door ordered it", answer["tickets"][0]["ref"], "NVIDIATOR-24")
sent = last()
check("the list is a GET of /tickets", (sent["method"], sent["path"]), ("GET", "/ttbot/tickets"))
check("the token goes in the Authorization header", sent["headers"].get("authorization"), "Bearer " + TOKEN)
check("and never in the URL", TOKEN in sent["path"], False)

reset(tickets=(200, {"count": 0, "tickets": []}))
answer = json.loads(ticketClient.ticketsJson(BASE, TOKEN))
check("a revoked token answers with an empty list, not an error", answer, {"count": 0, "tickets": []})

reset(tickets=(401, {"error": "device token required"}))
answer = json.loads(ticketClient.ticketsJson(BASE, TOKEN))
check("a refused token asks the app to register again", answer.get("register"), True)
check("and offers a retry", answer.get("retry"), True)

reset(tickets=(429, {}))
answer = json.loads(ticketClient.ticketsJson(BASE, TOKEN))
check("a rate limit is retryable", answer.get("retry"), True)
ok("and says so in words", answer.get("error"))

reset(tickets=(503, {}))
answer = json.loads(ticketClient.ticketsJson(BASE, TOKEN))
check("a broken door is retryable", answer.get("retry"), True)

# --- a device the owner removed ---------------------------------------------------------------

reset(register=(403, {"error": "this device was removed; the owner has to allow it again"}))
answer = json.loads(ticketClient.registerJson(BASE, KEY, "9f0c8d2e-1111-2222-3333-444455556666"))
check("a removed device is told so in the door's own words", answer.get("error"),
	"this device was removed; the owner has to allow it again")
check("and is marked as refused, not as something to retry", answer.get("forbidden"), True)
check("registering again is not offered", answer.get("register"), None)
check("and no retry is offered either", bool(answer.get("retry")), False)

reset(register=(403, None))
answer = json.loads(ticketClient.registerJson(BASE, KEY, "9f0c8d2e-1111-2222-3333-444455556666"))
ok("a bare 403 still says something a person can read", answer.get("error"))
check("and is a refusal, not a retry", bool(answer.get("retry")), False)

reset(tickets=(403, {"error": "this device was removed; the owner has to allow it again"}))
answer = json.loads(ticketClient.ticketsJson(BASE, TOKEN))
check("a removed device reading its list is told, not asked to register", answer.get("forbidden"), True)
check("and is not sent round the 401 path", answer.get("register"), None)

# --- one ticket -------------------------------------------------------------------------------

reset()
answer = json.loads(ticketClient.threadJson(BASE, TOKEN, "NVIDIATOR-24"))
check("the thread carries what was filed", answer.get("body"), "It reads the text and not the app.")
check("and every reply", len(answer.get("replies")), 2)
check("each reply says where it came from", [r["from"] for r in answer["replies"]], ["app", "telegram"])
sent = last()
check("the thread is read by ref", sent["path"], "/ttbot/tickets/NVIDIATOR-24")

reset(thread=(404, {"error": "not found"}))
answer = json.loads(ticketClient.threadJson(BASE, TOKEN, "NVIDIATOR-99"))
check("a ref that is not this phone's is missing, not an error to explain", answer.get("missing"), True)

# --- replying ---------------------------------------------------------------------------------

reset()
answer = json.loads(ticketClient.noteJson(BASE, TOKEN, "NVIDIATOR-24", "  Still happening.  "))
check("a reply on an open ticket is in", answer.get("status"), "open")
sent = last()
check("the reply is posted to the notes route", (sent["method"], sent["path"]),
	("POST", "/ttbot/tickets/NVIDIATOR-24/notes"))
check("with the text, trimmed", sent["body"], {"body": "Still happening."})
check("and the token in the header, not the URL", TOKEN in sent["path"], False)

reset(note=(202, {"ok": True, "ref": "NVIDIATOR-24", "status": "open", "repeat": True}))
answer = json.loads(ticketClient.noteJson(BASE, TOKEN, "NVIDIATOR-24", "Still happening."))
check("a repeated reply is still in", answer.get("status"), "open")
check("and is marked as the same note kept once", answer.get("repeat"), True)

reset(note=(409, {"error": "this ticket is not open", "status": "fixed", "ref": "NVIDIATOR-24",
	"hint": "This ticket is fixed. File a new report instead."}))
answer = json.loads(ticketClient.noteJson(BASE, TOKEN, "NVIDIATOR-24", "Still happening."))
check("a ticket that closed under the app is a normal answer, not a failure", answer.get("closed"), True)
check("with the status it is now", answer.get("status"), "fixed")
check("and the door's own sentence, word for word", answer.get("hint"),
	"This ticket is fixed. File a new report instead.")
check("a refused reply carries no error", "error" in answer, False)

reset()
answer = json.loads(ticketClient.noteJson(BASE, TOKEN, "NVIDIATOR-24", "   "))
ok("an empty reply is refused with words", answer.get("error"))
check("and nothing was sent", len(Door.state["requests"]), 0)

reset()
answer = json.loads(ticketClient.noteJson(BASE, TOKEN, "NVIDIATOR-24", "x" * 8001))
ok("a reply over the door's limit is refused here, not by the door", answer.get("error"))
check("and nothing was sent", len(Door.state["requests"]), 0)

reset(note=(429, {"error": "too many replies from this device; try later"}))
answer = json.loads(ticketClient.noteJson(BASE, TOKEN, "NVIDIATOR-24", "Hello?"))
check("a rate limit on a reply is retryable", answer.get("retry"), True)

reset(note=(401, {"error": "device token required"}))
answer = json.loads(ticketClient.noteJson(BASE, TOKEN, "NVIDIATOR-24", "Hello?"))
check("a refused token on a reply asks for a re-register", answer.get("register"), True)

# --- no network --------------------------------------------------------------------------------

dead = "http://127.0.0.1:1/ttbot"
answer = json.loads(ticketClient.ticketsJson(dead, TOKEN))
check("no connection is a retryable error", answer.get("retry"), True)
ok("in words a person can act on", "internet" in (answer.get("error") or "").lower())

# --- the token never leaks into what a person reads --------------------------------------------

everything = [
	ticketClient.ticketsJson(dead, TOKEN),
	ticketClient.threadJson(BASE, TOKEN, "bad ref"),
	ticketClient.noteJson(BASE, TOKEN, "bad ref", "text"),
	json.dumps(json.loads(ticketClient.ticketsJson(BASE, TOKEN))),
]
check("the token never appears in an answer the app would show", any(TOKEN in e for e in everything), False)

# --- the report client now carries the same token ----------------------------------------------

from nvidiator import reportClient

reset()
reportClient._allowInsecure = True
state = {"code": 202, "body": {"ok": True, "ref": "NVIDIATOR-25"}, "headers": None, "last": None}


class Ingest(http.server.BaseHTTPRequestHandler):
	def do_POST(self):
		length = int(self.headers.get("content-length") or 0)
		state["last"] = json.loads(self.rfile.read(length).decode("utf-8"))
		state["headers"] = {k.lower(): v for k, v in self.headers.items()}
		body = json.dumps(state["body"]).encode("utf-8")
		self.send_response(state["code"])
		self.send_header("Content-Type", "application/json")
		self.send_header("Content-Length", str(len(body)))
		self.end_headers()
		self.wfile.write(body)

	def log_message(self, *a):
		pass


ingest = http.server.HTTPServer(("127.0.0.1", 0), Ingest)
threading.Thread(target=ingest.serve_forever, daemon=True).start()
ENDPOINT = "http://127.0.0.1:%d/ttbot/ingest" % ingest.server_port

reportClient.submit(ENDPOINT, KEY, "bug", "Notification shows no app name",
	"It reads the text and not the app.", "Patricus", {"version": "0.2.1+build.9"},
	token=TOKEN, idempotencyKey="11111111-2222-3333-4444-555555555555")
check("a report carries the device token", state["headers"].get("x-device-token"), TOKEN)
check("and the idempotency key of this one report",
	state["headers"].get("x-idempotency-key"), "11111111-2222-3333-4444-555555555555")
check("the token is not in the report body", TOKEN in json.dumps(state["last"]), False)

state["code"], state["body"] = 202, {"ok": True, "ref": "NVIDIATOR-26"}
reportClient.submit(ENDPOINT, KEY, "bug", "Notification shows no app name",
	"It reads the text and not the app.", token="")
check("a phone with no token still files, through the shared key",
	state["headers"].get("x-ingest-key"), KEY)
check("and sends no token at all", "x-device-token" in state["headers"], False)

state["code"], state["body"] = 401, {"error": "device token not recognised; register again"}
answer = json.loads(reportClient.submitJson(ENDPOINT, KEY, "bug", "Notification shows no app name",
	"It reads the text and not the app.", token="stale-token", idempotencyKey="k1"))
check("a refused token on a report asks the app to register again", answer.get("register"), True)
check("and the report may be retried", answer.get("retry"), True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
