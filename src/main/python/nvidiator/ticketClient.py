# Nvidiator Android: this phone's own reports, and replying on them while they are open.
# A person who files a report from the app can come back and see what happened to it: its status,
# every reply with who wrote it and when, and they can add a reply of their own until it is fixed
# or closed. The ticket belongs to the installation, not to a name, so it is found through the
# per-device token the door issues at registration (docs/device-api.md in the tracker repository).
# The Java side only draws the screens; everything that touches the network is here, so it can be
# tested on a computer.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import json
import re
import urllib.error
import urllib.request

#: The tracker bot's device door. The report endpoint is the same base with /ingest on the end,
#: and this module takes whichever of the two it is given.
DEFAULT_BASE = "https://ttbot.cinovasoft.com/ttbot"

#: The door's own limits, applied here first so a person gets a plain message instead of a
#: server error, and so nothing oversized is sent only to be cut off.
BODY_MAX = 8000
REQUEST_MAX = 16384
TOKEN_MAX = 200

#: A report reference as the door makes them: NVIDIATOR-24. Checked before it is put in a path,
#: so nothing else can be, either.
_REF = re.compile(r"^[A-Za-z][A-Za-z0-9]{0,30}-[0-9]{1,9}$")

#: Where a reply came from, as the door words it.
FROM_APP = "app"
FROM_TELEGRAM = "telegram"

_USER_AGENT = "Nvidiator-Android (reports client)"
_allowInsecure = False


class TicketError(Exception):
	"""Something went wrong talking to the door. The message is fit to show a person.

	retry: sending the same request again may work.
	register: the device token was refused, so registering again is what fixes it.
	missing: the ticket is not on this device's list (unknown ref, or another phone's).
	forbidden: the owner removed this device. Registering does not undo that, so the app shows
	the door's sentence and stops rather than trying again."""

	def __init__(self, message, retry=False, register=False, missing=False, forbidden=False):
		Exception.__init__(self, message)
		self.retry = retry
		self.register = register
		self.missing = missing
		self.forbidden = forbidden


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
	def redirect_request(self, req, fp, code, msg, headers, newurl):
		if not _allowInsecure and not newurl.lower().startswith("https://"):
			raise TicketError("The server tried to send this request to an unsafe address.")
		return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener():
	return urllib.request.build_opener(_HttpsOnly())


def baseOf(endpoint):
	"""The door's base, whether it was given the report endpoint or the base itself."""
	base = (endpoint or DEFAULT_BASE).strip()
	if base.endswith("/"):
		base = base[:-1]
	if base.endswith("/ingest"):
		base = base[: -len("/ingest")]
	return base


def _checkedBase(endpoint):
	base = baseOf(endpoint)
	if not _allowInsecure and not base.lower().startswith("https://"):
		raise TicketError("Reports are only sent to a secure (https) address.")
	return base


def _checkedToken(token):
	"""A token that is safe to put in a header: no spaces, no control characters, not empty."""
	token = "" if token is None else str(token).strip()
	if not token:
		raise TicketError("This phone has not registered with the tracker yet.", retry=True, register=True)
	if len(token) > TOKEN_MAX or any(c.isspace() or ord(c) < 32 for c in token):
		raise TicketError("This phone's tracker token is not usable. Registering again fixes it.",
			retry=True, register=True)
	return token


def _checkedRef(ref):
	ref = "" if ref is None else str(ref).strip()
	if not _REF.match(ref):
		raise TicketError("That is not a report reference this app can look up.")
	return ref


def _errorBody(e):
	"""The door's own answer to a refused request, read once, or {}.

	Read once on purpose: an HTTPError body is a stream, so a second read gets nothing and a 409
	would lose the status and the sentence that make it a normal answer."""
	try:
		raw = e.read(4096).decode("utf-8", "replace").strip()
	except Exception:
		return {}
	if not raw:
		return {}
	try:
		data = json.loads(raw)
	except ValueError:
		return {}
	return data if isinstance(data, dict) else {}


def _request(url, method="GET", body=None, headers=None, timeout=30):
	"""One call to the door. Returns (status, parsed answer). Raises TicketError, worded for a
	person, on anything that is not an answer the caller asked for."""
	head = {
		"User-Agent": _USER_AGENT,
		"Accept": "application/json",
	}
	head.update(headers or {})
	data = None
	if body is not None:
		data = json.dumps(body, ensure_ascii=False).encode("utf-8")
		if len(data) > REQUEST_MAX:
			raise TicketError("That is too long to send. Shorten it and try again.")
		head["Content-Type"] = "application/json"
	req = urllib.request.Request(url, data=data, method=method, headers=head)
	try:
		with _opener().open(req, timeout=timeout) as r:
			raw = r.read(16384).decode("utf-8", "replace")
			status = r.status
	except urllib.error.HTTPError as e:
		code = e.code
		answer = _errorBody(e)
		detail = str(answer.get("error") or "") if answer else ""
		if code == 401:
			raise TicketError("This phone is no longer recognised by the tracker. Registering again fixes it.",
				retry=True, register=True)
		if code == 403:
			# Either the shared key was replaced (a registration with no sentence to explain it),
			# or the owner removed this device - which arrives with a sentence, and is shown as it
			# is. Registering does not undo a removal, so nothing here asks for a re-register.
			raise TicketError(detail or "The tracker refused this app's key. A newer build of Nvidiator carries the new one.",
				forbidden=True)
		if code == 404:
			raise TicketError("That report is not on this phone's list.", missing=True)
		if code == 409:
			# The ticket closed while the screen was open. Not a failure: it is the door saying
			# so, with the status it is now and the sentence to show.
			raise TicketClosed(answer)
		if code == 413:
			raise TicketError("That is too long for the tracker. Shorten it and try again.")
		if code == 429:
			raise TicketError(detail or "The tracker is getting a lot from this phone right now. Try again in a minute.",
				retry=True)
		if code >= 500:
			raise TicketError("The tracker could not answer. Try again in a minute.", retry=True)
		raise TicketError(detail or ("The tracker answered with error %d." % code))
	except TicketError:
		raise
	except (urllib.error.URLError, OSError, TimeoutError) as e:
		raise TicketError("Could not reach the tracker. Check your internet connection and try again.",
			retry=True) from e
	try:
		answer = json.loads(raw) if raw else {}
	except ValueError:
		answer = {}
	return status, (answer if isinstance(answer, dict) else {})


class TicketClosed(TicketError):
	"""The door answered 409: the ticket is fixed or closed and nothing was stored."""

	def __init__(self, answer):
		hint = str((answer or {}).get("hint") or "").strip()
		status = str((answer or {}).get("status") or "").strip()
		TicketError.__init__(self, hint or "This ticket is not open any more. File a new report instead.")
		self.status = status
		self.hint = hint


# --- the calls the app makes ------------------------------------------------------------------


def register(endpoint, key, installId, timeout=30):
	"""Registers this installation and returns its token.

	Registering again with the same install id rotates the token and the old one stops working,
	so this is called on install, when a call answers 401, and never on every launch."""
	base = _checkedBase(endpoint)
	if not key:
		raise TicketError("This build carries no reporting key, so it cannot register with the tracker. "
			"Tell the developer which build you are on.")
	installId = "" if installId is None else str(installId).strip()
	if not (8 <= len(installId) <= 120):
		raise TicketError("This install has no usable id, so it cannot register with the tracker.")
	status, answer = _request(base + "/register", "POST", {"install_id": installId},
		{"x-ingest-key": key}, timeout)
	token = str(answer.get("token") or "").strip()
	if not token:
		raise TicketError("The tracker accepted the registration but sent no token. Try again in a minute.",
			retry=True)
	return {"token": token, "device": answer.get("device_id"), "project": answer.get("project")}


def tickets(endpoint, token, timeout=30):
	"""This device's tickets, newest first, as the door sends them."""
	base = _checkedBase(endpoint)
	return _request(base + "/tickets", "GET", None,
		{"Authorization": "Bearer " + _checkedToken(token)}, timeout)[1]


def thread(endpoint, token, ref, timeout=30):
	"""One ticket with every reply on it."""
	base = _checkedBase(endpoint)
	return _request(base + "/tickets/" + _checkedRef(ref), "GET", None,
		{"Authorization": "Bearer " + _checkedToken(token)}, timeout)[1]


def note(endpoint, token, ref, body, timeout=30):
	"""Adds a reply to one of this device's tickets. Raises TicketClosed when it is not open."""
	base = _checkedBase(endpoint)
	text = "" if body is None else str(body).strip()
	if not text:
		raise TicketError("Write a reply first.")
	if len(text) > BODY_MAX:
		raise TicketError("That reply is too long. Shorten it and try again.")
	answer = _request(base + "/tickets/" + _checkedRef(ref) + "/notes", "POST", {"body": text},
		{"Authorization": "Bearer " + _checkedToken(token)}, timeout)[1]
	return {"status": str(answer.get("status") or ""), "repeat": bool(answer.get("repeat"))}


# --- for the Java side: never raise, always JSON ----------------------------------------------


def _errorJson(e):
	out = {"error": str(e), "retry": bool(getattr(e, "retry", False))}
	if getattr(e, "register", False):
		out["register"] = True
	if getattr(e, "missing", False):
		out["missing"] = True
	if getattr(e, "forbidden", False):
		out["forbidden"] = True
	return out


def _run(fn, *args):
	try:
		return json.dumps(fn(*args), ensure_ascii=False)
	except TicketClosed as e:
		return json.dumps({"closed": True, "status": e.status, "hint": str(e)})
	except TicketError as e:
		return json.dumps(_errorJson(e))
	except Exception:
		return json.dumps({"error": "The tracker could not be reached. Try again in a minute.", "retry": True})


def registerJson(endpoint, key, installId) -> str:
	"""register, as {"token": ...} or {"error": message, "retry": bool}."""
	return _run(register, endpoint, key, installId)


def ticketsJson(endpoint, token) -> str:
	"""tickets, as the door's own {"count": n, "tickets": [...]} or an error object."""
	return _run(tickets, endpoint, token)


def threadJson(endpoint, token, ref) -> str:
	"""thread, as the door's own ticket object or an error object."""
	return _run(thread, endpoint, token, ref)


def noteJson(endpoint, token, ref, body) -> str:
	"""note, as {"status": ..., "repeat": bool}, {"closed": true, ...} or an error object."""
	return _run(note, endpoint, token, ref, body)
