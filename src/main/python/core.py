# Nvidiator Android: stand-in for the parts of NVDA's core module add-ons use.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
import threading

from nvidiator.compat import CallLater, callAfter

_mainThread = threading.main_thread()


class CallCancelled(Exception):
	pass


def callLater(delay, callable, *args, **kwargs):
	"""Runs callable after delay milliseconds. Returns an object with Stop()."""
	return CallLater(delay, callable, *args, **kwargs)


def requestPump(*args, **kwargs):
	pass


def isMainThread():
	return True


def restart(*args, **kwargs):
	"""NVDA restarts itself. Nvidiator has nothing to restart from here."""


def triggerNVDAExit(*args, **kwargs):
	pass


def _postNvdaStartupAction(*args, **kwargs):
	pass


class _Always:
	def register(self, handler):
		pass

	def unregister(self, handler):
		pass

	def notify(self, **kwargs):
		pass

	def apply(self, value, **kwargs):
		return value


postNvdaStartup = _Always()
pre_configProfileSwitch = _Always()
post_windowMessageReceipt = _Always()
