# Nvidiator Android: Report a bug and Send feedback, filed to the project's tracker bot.
# The report lands in the project's group as a ticket with a reference the person can quote back,
# which is the whole point: the reference is shown on screen after it is filed.
# The Java side only draws the form; everything that touches the network is here, so it can be
# tested on a computer.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import hashlib
import json
import re
import urllib.error
import urllib.parse
import urllib.request

#: The tracker bot's ingest door. The key is not here: the app carries it as a build constant
#: (BuildConfig.INGEST_KEY), so it is not in the source tree and can be replaced without a
#: source change. The door treats the key as a public identifier: it is in every APK, anyone can
#: extract it, and its rate limits are the defence. See docs/update-channels.md.
DEFAULT_ENDPOINT = "https://ttbot.cinovasoft.com/ttbot/ingest"

#: What the door accepts. Anything else is a 400, so it is refused here with a clearer message.
KINDS = ("bug", "feedback")

#: The door's own limits, applied here first so a person gets a plain message instead of a
#: server error, and so an oversized report is not sent only to be cut off.
SUBJECT_MIN = 4
SUBJECT_MAX = 200
BODY_MIN = 10
BODY_MAX = 8000
REPORTER_MAX = 120
CONTEXT_MAX = 4096
REQUEST_MAX = 16384

_USER_AGENT = "Nvidiator-Android (bug report client)"
_allowInsecure = False


class ReportError(Exception):
	"""Something went wrong filing a report. The message is fit to show a person.

	retry: sending it again may work. register: this phone's device token was refused, so the
	app registers again and re-files rather than showing the person an error."""

	def __init__(self, message, retry=False, register=False, forbidden=False):
		Exception.__init__(self, message)
		self.retry = retry
		self.register = register
		self.forbidden = forbidden


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
	def redirect_request(self, req, fp, code, msg, headers, newurl):
		if not _allowInsecure and not newurl.lower().startswith("https://"):
			raise ReportError("The server tried to send the report to an unsafe address.")
		return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener():
	return urllib.request.build_opener(_HttpsOnly())


def _clip(text, limit):
	text = "" if text is None else str(text)
	return text if len(text) <= limit else text[:limit]


def _contextSize(context):
	try:
		return len(json.dumps(context, ensure_ascii=False).encode("utf-8"))
	except (TypeError, ValueError):
		return CONTEXT_MAX + 1


def buildPayload(kind, subject, text, reporter="", context=None):
	"""The JSON object the door expects, validated and cut to the door's limits.

	Feedback never carries context: it is a person's own words about the app, not a diagnostic,
	and the door stores whatever it is given. Dropping it here makes that a property of the
	client rather than a promise the screens have to keep.
	Raises ReportError for anything the door would refuse."""
	k = (kind or "bug").strip().lower()
	if k not in KINDS:
		raise ReportError("That is not a kind of report this app can file.")
	subject = (subject or "").strip()
	body = (text or "").strip()
	if len(subject) < SUBJECT_MIN:
		raise ReportError("Write a subject of at least %d characters." % SUBJECT_MIN)
	if len(body) < BODY_MIN:
		raise ReportError("Write a few more words: a report needs at least %d characters." % BODY_MIN)
	payload = {
		"kind": k,
		"subject": _clip(subject, SUBJECT_MAX),
		"body": _clip(body, BODY_MAX),
	}
	reporter = (reporter or "").strip()
	if reporter:
		payload["reporter"] = _clip(reporter, REPORTER_MAX)
	if k == "bug" and context:
		if _contextSize(context) <= CONTEXT_MAX:
			payload["context"] = context
	return payload


def _serverError(e):
	"""The door's own {"error": ...} message, when it sent one, else ""."""
	try:
		raw = e.read(2048).decode("utf-8", "replace").strip()
	except Exception:
		return ""
	if not raw:
		return ""
	try:
		data = json.loads(raw)
	except ValueError:
		return ""
	return str(data.get("error") or "") if isinstance(data, dict) else ""


def submit(endpoint, key, kind, subject, text, reporter="", context=None, timeout=30,
		token="", idempotencyKey=""):
	"""Files one report. Returns {"ref": "NVIDIATOR-7"} on success and raises ReportError with a
	message fit to show a person otherwise.

	`token` is this phone's device token when it has one (docs/device-api.md): with it the report
	is attributed to this phone and appears in its own list of reports. Without it - the phone has
	not registered yet, or registration failed - the shared key still files the report, and it is
	unattributed, which is better than a report the person could not send.

	`idempotencyKey` is a uuid for this one report, reused when the same report is sent again, so
	the door can tell a retry from a second report. `retry` says whether sending it again is safe;
	with the key, a retry of the same report is not a second ticket."""
	endpoint = endpoint or DEFAULT_ENDPOINT
	if not _allowInsecure and not endpoint.lower().startswith("https://"):
		raise ReportError("Reports are only sent to a secure (https) address.")
	if not key:
		raise ReportError("This build carries no reporting key, so it cannot file a report. "
			"Tell the developer which build you are on.")
	payload = buildPayload(kind, subject, text, reporter, context)
	data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
	if len(data) > REQUEST_MAX:
		raise ReportError("The report is too long to send. Shorten it and try again.")
	head = {
		"Content-Type": "application/json",
		"x-ingest-key": key,
		"User-Agent": _USER_AGENT,
		"Accept": "application/json",
	}
	# The token is a secret: a header, never the URL, and never a log line.
	if token:
		head["x-device-token"] = str(token).strip()
	if idempotencyKey:
		head["x-idempotency-key"] = str(idempotencyKey).strip()
	req = urllib.request.Request(endpoint, data=data, method="POST", headers=head)
	try:
		with _opener().open(req, timeout=timeout) as r:
			raw = r.read(4096).decode("utf-8", "replace")
	except urllib.error.HTTPError as e:
		code = e.code
		detail = _serverError(e)
		if code == 400:
			raise ReportError(detail or "The tracker did not accept the report as written.")
		if code == 401:
			raise ReportError("This phone is no longer recognised by the tracker. Registering again fixes it.",
				retry=True, register=True)
		if code == 403:
			# A replaced shared key comes back with no sentence; a device the owner removed comes
			# back with one, and that one is shown as it is. Neither is retried.
			raise ReportError(detail or "The tracker refused this app's key, so the report was not filed. "
				"The key may have been replaced; a newer build of Nvidiator would carry the new one.",
				forbidden=True)
		if code == 413:
			raise ReportError("The report is too long for the tracker. Shorten it and try again.")
		if code == 429:
			raise ReportError("The tracker is getting a lot of reports right now. "
				"Try again in a minute.", retry=True)
		if code >= 500:
			raise ReportError("The tracker could not store the report. Try again in a minute.",
				retry=True)
		raise ReportError(detail or ("The tracker answered with error %d." % code))
	except ReportError:
		raise
	except (urllib.error.URLError, OSError, TimeoutError) as e:
		raise ReportError("Could not reach the tracker. Check your internet connection and try again.",
			retry=True) from e
	try:
		answer = json.loads(raw) if raw else {}
	except ValueError:
		answer = {}
	ref = str(answer.get("ref") or "").strip() if isinstance(answer, dict) else ""
	if not ref:
		raise ReportError("The tracker accepted the report but sent no reference, so it may not be "
			"filed. Try again in a minute.", retry=True)
	return {"ref": ref, "kind": payload["kind"]}


# --- the files that go with a report -----------------------------------------------------------
#
# The door's attachment path, one file per request:
#   PUT <base>/attachments/<REF>/<name>, raw bytes, x-device-token, Content-Length the real length
#   201 {"ok": true, "ref": ..., "file": ..., "bytes": N, "sha256": "<64 hex>"}
# The file name is a name only: letters, digits, dot, dash, underscore, starting with a letter or a
# digit. The sha256 is of the bytes as stored, so a file that arrived whole can be proved.
#
# Nothing here can lose a report: every failure is reported back as a sentence, and the report has
# already been filed by the time this runs. The inline body is the fallback, not this.

ATTACHMENTS = "attachments"
MAX_ATTACHMENT_BYTES = 5242880
_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,120}$")


def attachmentsBase(endpoint):
	"""The attachment path beside the ingest door: .../ttbot/ingest -> .../ttbot/attachments."""
	base = (endpoint or DEFAULT_ENDPOINT).rstrip("/")
	if base.endswith("/ingest"):
		base = base[:-len("/ingest")]
	return base + "/" + ATTACHMENTS


def upload(endpoint, ref, name, data, token, timeout=60):
	"""Sends one file with a report. Returns {"ok": True, "bytes": N, "sha256": ...}.

	Raises ReportError with a sentence for anything else, including a size the door would refuse
	and a name it would refuse, before either is sent."""
	name = str(name or "")
	if not _NAME.match(name):
		raise ReportError("The attachment name is not one the tracker takes.")
	ref = str(ref or "").strip()
	if not ref:
		raise ReportError("There is no ticket to attach to.")
	data = data if isinstance(data, bytes) else str(data or "").encode("utf-8")
	if not data:
		raise ReportError("The attachment is empty.")
	if len(data) > MAX_ATTACHMENT_BYTES:
		raise ReportError("The attachment is bigger than the tracker takes.")
	token = str(token or "").strip()
	if not token:
		raise ReportError("This phone has no device token, so nothing can be attached.")
	url = "%s/%s/%s" % (attachmentsBase(endpoint), urllib.parse.quote(ref, safe=""),
	                    urllib.parse.quote(name, safe=""))
	if not _allowInsecure and not url.lower().startswith("https://"):
		raise ReportError("Reports are only sent to a secure (https) address.")
	digest = hashlib.sha256(data).hexdigest()
	head = {
		"Content-Type": "application/octet-stream",
		"Content-Length": str(len(data)),
		"x-device-token": token,
		"User-Agent": _USER_AGENT,
		"Accept": "application/json",
	}
	req = urllib.request.Request(url, data=data, method="PUT", headers=head)
	try:
		with _opener().open(req, timeout=timeout) as r:
			raw = r.read(4096).decode("utf-8", "replace")
	except urllib.error.HTTPError as e:
		code = e.code
		detail = _serverError(e)
		if code == 401:
			raise ReportError(detail or "This phone is no longer recognised by the tracker.")
		if code == 413:
			raise ReportError("The attachment is bigger than the tracker takes.")
		if code == 429:
			raise ReportError(detail or "The tracker is busy right now.")
		raise ReportError(detail or ("The tracker answered with error %d." % code))
	except ReportError:
		raise
	except (urllib.error.URLError, OSError, TimeoutError) as e:
		raise ReportError("Could not reach the tracker to attach the file.") from e
	try:
		answer = json.loads(raw) if raw else {}
	except ValueError:
		answer = {}
	if not isinstance(answer, dict) or not answer.get("ok"):
		raise ReportError("The tracker did not confirm the file arrived.")
	stored = str(answer.get("sha256") or "").lower()
	if stored and stored != digest:
		# The bytes that landed are not the bytes that were sent: say so rather than trust it.
		raise ReportError("The file did not arrive whole.")
	return {"ok": True, "bytes": len(data), "sha256": digest,
	        "stored": int(answer.get("bytes") or len(data))}


def uploadJson(endpoint, ref, name, text, token) -> str:
	"""upload, as {"ok": true, ...} or {"error": message}. Never raises."""
	try:
		return json.dumps(upload(endpoint, ref, name, text, token))
	except ReportError as e:
		return json.dumps({"error": str(e)})
	except Exception:
		return json.dumps({"error": "The file could not be attached."})


# --- for the Java side: never raise, always JSON ----------------------------------------------


def submitJson(endpoint, key, kind, subject, text, reporter="", contextJson="",
		token="", idempotencyKey="") -> str:
	"""submit, as {"ref": ...} or {"error": message, "retry": bool, "register": bool}."""
	context = None
	if contextJson:
		try:
			context = json.loads(contextJson)
		except ValueError:
			context = None
	try:
		return json.dumps(submit(endpoint, key, kind, subject, text, reporter, context,
			token=token, idempotencyKey=idempotencyKey))
	except ReportError as e:
		answer = {"error": str(e), "retry": bool(e.retry)}
		if e.register:
			answer["register"] = True
		if e.forbidden:
			answer["forbidden"] = True
		return json.dumps(answer)
	except Exception:
		return json.dumps({"error": "The report could not be filed.", "retry": True})
