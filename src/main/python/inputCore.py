# Nvidiator Android: stand-in for NVDA's inputCore, enough for add-ons and baseObject.
# Gesture identifiers keep NVDA's form, e.g. "kb:NVDA+shift+a" or "ts:2finger_double_tap".
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import re

import baseObject

# NVDA's script categories (inputCore.SCRCAT_*), as NVDA's own source strings.
SCRCAT_MISC = _("Miscellaneous")
SCRCAT_KBEMU = _("Emulated system keyboard keys")
SCRCAT_BROWSEMODE = _("Browse mode")


class NoInputGestureAction(LookupError):
	"""Raised by a gesture that does nothing, like NVDA's."""


def normalizeGestureIdentifier(identifier: str) -> str:
	"""NVDA's normalization: lower case, layout dropped, and the parts in a fixed order, so
	"kb:shift+NVDA+A" and "kb:nvda+shift+a" are the same gesture."""
	identifier = re.sub(r"\((desktop|laptop)\)", "", identifier)
	prefix, _sep, main = identifier.partition(":")
	parts = [p.strip().lower() for p in main.split("+") if p.strip()]
	if len(parts) > 1:
		parts = sorted(parts[:-1]) + [parts[-1]]
	return "%s:%s" % (prefix.strip().lower(), "+".join(parts))


class InputGesture(baseObject.AutoPropertyObject):
	"""A gesture that came from Android: its NVDA identifier and a spoken name."""

	cachePropertiesByDefault = True

	def __init__(self, identifier: str, displayName: str = ""):
		super().__init__()
		self._identifier = identifier
		self._displayName = displayName or identifier.partition(":")[2]

	def _get_identifiers(self):
		return (self._identifier,)

	def _get_normalizedIdentifiers(self):
		return [normalizeGestureIdentifier(self._identifier)]

	def _get_displayName(self):
		return self._displayName

	def _get_isModifier(self):
		return False

	def send(self):
		"""NVDA passes the key on to Windows. On Android the key was already handled."""

	def reportExtra(self):
		pass


#: NVDA's input manager. Nvidiator routes gestures itself, so there is none.
manager = None


# --- NVDA's input manager, the pieces add-ons touch -----------------------------------------

class GlobalGestureMap:
	"""NVDA's map of gesture identifiers to script names. Add-ons build one and read or
	register against it; Nvidiator's bindings live on the Java side, so this map keeps
	what the add-on put in it."""

	def __init__(self, entries=None):
		self.entries = []
		if entries:
			for gesture, script in entries:
				self.entries.append((gesture, script))

	def add(self, gesture, script):
		self.entries.append((gesture, script))

	def update(self, other=None, *args, **kwargs):
		items = other.entries if hasattr(other, "entries") else (other.items() if hasattr(other, "items") else (other or []))
		for gesture, script in items:
			self.entries.append((gesture, script))

	def getScriptsForGesture(self, gesture):
		return [s for g, s in self.entries if g == gesture]

	def getScriptsForAllGestures(self):
		"""Every (class, gesture, script name) entry; entries are kept as (gesture, script)."""
		for g, sc in self.entries:
			yield None, g, sc

	def getDisplayStringForGestureIdentifier(self, identifier):
		return str(identifier).partition(":")[2] or str(identifier)


class InputManager:
	"""NVDA's input manager: it owns the gesture maps and lets add-ons watch and emulate
	input. Gesture execution itself is routed on the Java side in Nvidiator."""

	def __init__(self):
		import extensionPoints

		self.userGestureMap = GlobalGestureMap()
		self.localeGestureMap = GlobalGestureMap()
		self.decide_executeGesture = extensionPoints.Decider()
		self.pre_browseMode = extensionPoints.Action()
		self.gestureEmulationLevel = 0

	def emulateGesture(self, gesture):
		"""Runs a gesture as if the user made it. Touch gestures go straight into the
		screen reader's gesture pipeline."""
		try:
			import scriptHandler
			import queueHandler

			identifiers = getattr(gesture, "identifiers", (str(gesture),))
			script = scriptHandler.findScript(gesture) if hasattr(scriptHandler, "findScript") else None
			if script:
				queueHandler.queueFunction(queueHandler.eventQueue, scriptHandler.executeScript, script, gesture)
				return
		except Exception:
			pass
		try:
			import ui

			ui.message(getattr(gesture, "displayName", "") or str(gesture))
		except Exception:
			pass

	def emulateKey(self, key, kb=None):
		"""Emulates a system keyboard key; Android has no system keys to send it to."""
		import ui

		ui.message("%s (keyboard emulation is not available on Android)" % key)

	def executeGesture(self, gesture):
		"""The input pipeline. Registered deciders may block the gesture, as in NVDA."""
		try:
			if self.decide_executeGesture.decide(gesture=gesture) is False:
				return False
		except Exception:
			pass
		self.emulateGesture(gesture)
		return True


manager = InputManager()

# v4.3: Authentic NVDA inputCore.manager._captureFunc support so add-ons like
# AI Voice Dictation can capture single keys (a, s, d, h, b, etc.) in command mode.
if not hasattr(manager, "_captureFunc"):
	manager._captureFunc = None


def hasCaptureFunc() -> bool:
	return getattr(manager, "_captureFunc", None) is not None


def dispatchCapturedKey(identifier: str, mainKeyName: str = "", modifiers=None) -> bool:
	fn = getattr(manager, "_captureFunc", None)
	if fn is None:
		return False
	try:
		from keyboardHandler import KeyboardInputGesture
		g = KeyboardInputGesture(
			modifiers=set(modifiers or ()),
			vkCode=0,
			scanCode=0,
			isExtended=False,
		)
		g.mainKeyName = str(mainKeyName or identifier.split(":")[-1].split("+")[-1]).lower()
		g._identifiers = [str(identifier).lower()]
		res = fn(g)
		return res is False or bool(res)
	except Exception:
		try:
			g = InputGesture(identifier, mainKeyName)
			g.mainKeyName = str(mainKeyName or identifier.split(":")[-1].split("+")[-1]).lower()
			res = fn(g)
			return res is False or bool(res)
		except Exception:
			return False
