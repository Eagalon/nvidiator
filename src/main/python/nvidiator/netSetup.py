# Nvidiator Android: makes web requests from add-ons work on the phone.
# Many add-ons (the weather ones, Wiki Fusion) call urllib or requests and hide the error, so
# a missing certificate list looked like "no results". This sets up a certificate list
# that works, and says the real reason in plain words when a request fails.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
import os
import ssl
import time

_done = False
_lastSpoken = 0.0
lastError = ""


def caFile():
	"""A certificate file that exists: certifi's (bundled with requests), the app's own copy,
	or the one the environment names. None when nothing is there."""
	candidates = []
	try:
		import certifi

		candidates.append(certifi.where())
	except Exception:
		pass
	for name in ("SSL_CERT_FILE", "REQUESTS_CA_BUNDLE", "CURL_CA_BUNDLE"):
		if os.environ.get(name):
			candidates.append(os.environ[name])
	try:
		import importlib.util

		spec = importlib.util.find_spec("chaquopy")
		if spec and spec.submodule_search_locations:
			for d in spec.submodule_search_locations:
				candidates.append(os.path.join(d, "cacert.pem"))
	except Exception:
		pass
	for c in candidates:
		if c and os.path.isfile(c):
			return c
	return None


def _storeIsEmpty(ctx):
	try:
		return ctx.cert_store_stats().get("x509_ca", 0) == 0
	except Exception:
		return False


def _hasUsableStore():
	try:
		ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
		ctx.load_default_certs()
		return not _storeIsEmpty(ctx)
	except Exception:
		return False


def friendlyReason(exc):
	"""The cause of a failed request in simple words."""
	text = str(exc)
	low = text.lower()
	if "certificate" in low or isinstance(exc, ssl.SSLCertVerificationError):
		return "The secure connection was refused because the website's certificate could not be checked."
	if "timed out" in low or "timeout" in low:
		return "The website took too long to answer."
	if "name or service not known" in low or "getaddrinfo" in low or "temporary failure" in low or "nodename" in low:
		return "The phone could not find the website. Check the internet connection."
	if "refused" in low or "unreachable" in low:
		return "The phone could not reach the website."
	return "The web request failed: " + text[:120]


def _report(exc):
	"""Remembers a failed request, writes it to the log and says it once in a while."""
	global lastError, _lastSpoken
	lastError = friendlyReason(exc)
	try:
		from logHandler import log

		log.warning("Add-on web request failed: %s (%s)" % (lastError, exc))
	except Exception:
		pass
	now = time.time()
	if now - _lastSpoken > 15:
		_lastSpoken = now
		try:
			import ui

			ui.message(lastError)
		except Exception:
			pass


def install():
	"""Safe to call again."""
	global _done
	if _done:
		return
	_done = True
	path = caFile()
	if path:
		os.environ.setdefault("SSL_CERT_FILE", path)
		if not os.path.isfile(os.environ.get("SSL_CERT_FILE", "")):
			os.environ["SSL_CERT_FILE"] = path
		os.environ.setdefault("REQUESTS_CA_BUNDLE", path)
	original = ssl.create_default_context

	def create_default_context(purpose=ssl.Purpose.SERVER_AUTH, *, cafile=None, capath=None, cadata=None):
		ctx = original(purpose, cafile=cafile, capath=capath, cadata=cadata)
		try:
			if purpose == ssl.Purpose.SERVER_AUTH and cafile is None and capath is None and cadata is None:
				if _storeIsEmpty(ctx) and path:
					ctx.load_verify_locations(cafile=path)
		except Exception:
			pass
		return ctx

	ssl.create_default_context = create_default_context
	try:
		ssl._create_default_https_context = create_default_context
	except Exception:
		pass
	# Say the real reason when a request made by an add-on fails.
	try:
		import urllib.request as _ur

		_open = _ur.urlopen

		def urlopen(*args, **kwargs):
			try:
				return _open(*args, **kwargs)
			except Exception as e:
				from urllib.error import HTTPError

				if not isinstance(e, HTTPError):
					_report(e)
				raise

		_ur.urlopen = urlopen
	except Exception:
		pass


def watchRequests():
	"""Does the same for the requests library, once an add-on has loaded it."""
	import sys

	mod = sys.modules.get("requests")
	if mod is None:
		return
	try:
		from requests.adapters import HTTPAdapter

		if getattr(HTTPAdapter.send, "_nvWatched", False):
			return
		_send = HTTPAdapter.send

		def send(self, request, *a, **k):
			try:
				return _send(self, request, *a, **k)
			except Exception as e:
				_report(e)
				raise

		send._nvWatched = True
		HTTPAdapter.send = send
	except Exception:
		pass
