"""NVDA's keyboardHandler module for KeyboardInputGesture creation and inspection.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import inputCore

supportedModifiers = {"control", "shift", "alt", "windows", "NVDA"}
currentModifiers = set()


class KeyboardInputGesture(inputCore.InputGesture):
	def __init__(self, modifiers=None, vkCode=0, scanCode=0, isExtended=False):
		super().__init__("")
		self.modifiers = set(modifiers or ())
		self.vkCode = int(vkCode or 0)
		self.scanCode = int(scanCode or 0)
		self.isExtended = bool(isExtended)
		self.mainKeyName = ""
		self.modifierNames = sorted(self.modifiers)
		self.generalizedModifiers = set(self.modifiers)

	@classmethod
	def fromName(cls, name: str):
		parts = [p.strip() for p in str(name or "").split("+") if p.strip()]
		mods = set(parts[:-1]) if len(parts) > 1 else set()
		main = parts[-1] if parts else ""
		g = cls(modifiers=mods)
		g.mainKeyName = main
		g.modifierNames = [p for p in parts[:-1]]
		return g

	@property
	def identifiers(self):
		parts = [m.lower() for m in self.modifierNames]
		if self.mainKeyName:
			parts.append(self.mainKeyName.lower())
		return ["kb:" + "+".join(parts)] if parts else []

	@property
	def displayName(self):
		parts = list(self.modifierNames)
		if self.mainKeyName:
			parts.append(self.mainKeyName)
		return "+".join(parts)

	def send(self):
		pass


def injectRawKeyboardInput(isPress, code, isExtended):
	pass


def internal_keyDownEvent(vkCode, scanCode, extended, injected):
	return True


def internal_keyUpEvent(vkCode, scanCode, extended, injected):
	return True
