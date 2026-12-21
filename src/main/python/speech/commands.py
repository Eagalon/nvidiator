# Nvidiator Android: the speech commands add-ons put in speech sequences (speech/commands.py).
# Wave and beep commands play; the voice commands are accepted and ignored by Android speech.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.


class SpeechCommand:
	pass


class SynthCommand(SpeechCommand):
	pass


class BaseCallbackCommand(SpeechCommand):
	"""NVDA's base for commands that call a function when speech reaches them. Add-ons
	subclass it for their own synchronous commands (Advanced Audio Themes does)."""

	def run(self):
		raise NotImplementedError()


class BeepCommand(BaseCallbackCommand):
	def __init__(self, hz, length, left=50, right=50):
		self.hz, self.length, self.left, self.right = hz, length, left, right

	def run(self):
		import tones

		tones.beep(self.hz, self.length, left=self.left, right=self.right)

	def __repr__(self):
		return "BeepCommand(%r, %r, left=%r, right=%r)" % (self.hz, self.length, self.left, self.right)


class WaveFileCommand(SpeechCommand):
	def __init__(self, fileName):
		self.fileName = fileName

	def __repr__(self):
		return "WaveFileCommand(%r)" % self.fileName


class _Ignored(SynthCommand):
	def __init__(self, *args, **kwargs):
		self.args, self.kwargs = args, kwargs


class IndexCommand(_Ignored):
	pass


class CharacterModeCommand(_Ignored):
	pass


class LangChangeCommand(_Ignored):
	pass


class BreakCommand(_Ignored):
	pass


class EndUtteranceCommand(_Ignored):
	pass


class BaseProsodyCommand(SynthCommand):
	"""NVDA's prosody base. phoneticPunctuation walks sequences with it."""

	def __init__(self, multiplier=1, offset=0):
		self.multiplier = multiplier
		self.offset = offset


class PitchCommand(_Ignored):
	pass


class VolumeCommand(_Ignored):
	pass


class RateCommand(_Ignored):
	pass


class PhonemeCommand(_Ignored):
	pass


class _CancellableSpeechCommand(SpeechCommand):
	"""A command that can be cancelled: NVDA flips isCanceled when the speech that
	carries it is interrupted. Add-ons filter on it; the engine honours it."""

	isCanceled = False

	def cancel(self):
		self.isCanceled = True


class CallbackCommand(BaseCallbackCommand):
	def __init__(self, callback, name=None):
		self._callback = callback
		self._name = name if name else repr(callback)

	def run(self, *args, **kwargs):
		return self._callback(*args, **kwargs)

	def __repr__(self):
		return "CallbackCommand(name=%s)" % self._name
