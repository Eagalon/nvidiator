# Nvidiator Android: the bundled eSpeak NG synthesizer. Ships in the APK (the library) and
# unpacks its voice data to device-protected storage, so it can even speak before the first
# unlock. Listed in Settings > Speech > Synthesizers as "NVDA eSpeak".
#
# The driver is complete: rate, pitch and volume follow the reader's settings and every
# speech command in a sequence, the language follows the reader's language, punctuation
# follows the symbol level, interruption stops what is playing, utterances queue in order,
# a failed engine recovers on the next utterance, and terminate shuts the engine down.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Covered by the GNU General Public License, version 2.


class _Setting:
	"""One synthesizer setting, the way NVDA's synth drivers expose them: an id, a
	display name, and the range it covers."""

	def __init__(self, id, displayName, minValue=0, maxValue=100, default=50):
		self.id = id
		self.displayName = displayName
		self.min = minValue
		self.max = maxValue
		self.default = default

	def __repr__(self):
		return "Setting(%s)" % self.id


class SynthDriver:
	name = "espeak"
	description = "NVDA eSpeak"

	#: The settings NVDA's voice panel (and anything that inspects the driver) can use.
	supportedSettings = (
		_Setting("rate", "Rate", 0, 100, 50),
		_Setting("pitch", "Pitch", 0, 100, 50),
		_Setting("inflection", "Inflection", 0, 100, 50),
		_Setting("volume", "Volume", 0, 100, 100),
		_Setting("variant", "Variant", 0, 0, 0),
		_Setting("punctuation", "Punctuation", 0, 2, 1),
	)

	def __init__(self):
		self._dirs = None
		#: Overrides for the current utterance (speech commands inside a sequence).
		self._tempRate = None
		self._tempPitch = None
		self._tempVolume = None
		self._tempLang = None
		self._selfTest()

	def _selfTest(self):
		"""On choosing eSpeak: say a short phrase into memory. If it fails, choosing fails with
		the real reason in simple words (never a silent switch back)."""
		dirs = self._ensureDirs()
		if not dirs:
			raise RuntimeError("The eSpeak files are not ready yet.")
		from nvidiator import espeakBridge

		ok, why = espeakBridge.selfTest(dirs.get("libDir"), dirs.get("dataDir"))
		if not ok:
			raise RuntimeError(why)

	def _ensureDirs(self):
		if self._dirs is not None:
			return self._dirs
		try:
			import json

			from nvidiator import androidApi

			self._dirs = json.loads(androidApi.espeakDirs())
			return self._dirs
		except Exception:
			return None

	@staticmethod
	def check():
		"""True when the eSpeak engine can run here: the library is in the APK and the
		service can point at its unpacked voice data (or will on first use)."""
		try:
			from nvidiator import androidApi

			if androidApi._service is None:
				return False
			return bool(androidApi.espeakDirs())
		except Exception:
			return False

	# --- settings -------------------------------------------------------------------------

	def _pref(self, key, default):
		try:
			from nvidiator import androidApi

			v = androidApi.getPref(key)
			if v == "" or v is None:
				return default
			return float(v)
		except Exception:
			return default

	def _pct(self, value, default):
		try:
			v = int(float(value))
		except Exception:
			return default
		return max(0, min(100, v))

	def _rateWpm(self):
		"""The reader's rate percent mapped onto espeak's words-per-minute, through the
		bridge's one mapping (0% = 80 wpm, 50% = the engine default 175, 100% = 420) so
		the setting and in-speech commands can never disagree."""
		from nvidiator import espeakBridge

		return espeakBridge._wpmFor(self._pct(self._pref("rate", 50), 50))

	def _pitchValue(self):
		"""The reader's pitch percent onto espeak's 0-99 (50% stays the default 50)."""
		from nvidiator import espeakBridge

		return espeakBridge._pitchFor(self._pct(self._pref("pitch", 50), 50))

	def _volumeValue(self):
		"""The reader's volume percent onto espeak's 0-100 (espeak itself takes up to 200
		but NVDA's volume is a plain percent)."""
		from nvidiator import espeakBridge

		return espeakBridge._volumeFor(self._pct(self._pref("volume", 100), 100))

	def _punctuationLevel(self):
		"""The symbol level from the reader's settings: none 0 / some 2 / most 2 / all 1."""
		try:
			from nvidiator import androidApi

			v = androidApi.getPref("symbolLevel")
			lvl = int(float(v)) if v not in ("", None) else 100
		except Exception:
			lvl = 100
		if lvl >= 300:
			return 1  # espeak: all punctuation is spoken
		if lvl in (100, 200):
			return 2  # some
		return 0  # none

	def _lang(self):
		try:
			from nvidiator import androidApi

			voice = androidApi.getPref("voice")
			if voice:
				return str(voice).strip()
			lang = androidApi.getPref("language")
			if lang:
				base = str(lang).replace("_", "-")
				return base if "+" in base else (base + "+max")
		except Exception:
			pass
		return "en+max"

	def _inflectionValue(self):
		return self._pct(self._pref("inflection", 50), 50)

	def _applyParams(self):
		"""Pushes the reader's current settings into the engine."""
		from nvidiator import espeakBridge

		espeakBridge.setVoice(self._tempLang if self._tempLang else self._lang())
		espeakBridge.setRate(self._tempRate if self._tempRate is not None else self._rateWpm())
		espeakBridge.setPitch(self._tempPitch if self._tempPitch is not None else self._pitchValue())
		espeakBridge.setInflection(self._inflectionValue())
		espeakBridge.setVolume(self._tempVolume if self._tempVolume is not None else self._volumeValue())
		espeakBridge.setPunctuation(self._punctuationLevel())

	# --- the NVDA synth driver API ----------------------------------------------------------

	def speak(self, speechSequence):
		"""Speaks one sequence. Strings are the text; the speech commands (rate, pitch,
		volume, language) inside the sequence apply from their position onward, exactly
		as NVDA sequences them."""
		texts = []
		for item in (speechSequence or []):
			if isinstance(item, str):
				texts.append(item)
				continue
			cls = type(item).__name__
			if cls == "RateCommand":
				try:
					from nvidiator import espeakBridge

					self._tempRate = self._rateWpm() if item.rate is None else espeakBridge._wpmFor(item.rate)
				except Exception:
					pass
			elif cls == "PitchCommand":
				try:
					from nvidiator import espeakBridge

					self._tempPitch = espeakBridge._pitchFor(getattr(item, "pitch", 50) or 50)
				except Exception:
					pass
			elif cls == "VolumeCommand":
				try:
					v = getattr(item, "volume", None)
					if v is None:
						self._tempVolume = self._volumeValue()
					else:
						# NVDA sends a percent; older callers may send a 0-1 fraction.
						fv = float(v)
						self._tempVolume = espeakBridge._volumeFor(fv * 100.0 if fv <= 1 else fv)
				except Exception:
					pass
			elif cls in ("LangChangedCommand", "LanguageCommand"):
				try:
					lang = getattr(item, "lang", None) or getattr(item, "language", None)
					if lang:
						self._tempLang = str(lang).replace("_", "-")
				except Exception:
					pass
		text = " ".join(t for t in texts if t).strip()
		if not text:
			return
		dirs = self._ensureDirs()
		if not dirs:
			raise RuntimeError("eSpeak voice data is not ready")
		from nvidiator import espeakBridge

		self._applyParams()
		try:
			spoken = espeakBridge.speak(text, dirs.get("dataDir"), dirs.get("libDir"))
		finally:
			self._tempRate = self._tempPitch = self._tempVolume = self._tempLang = None
		if not spoken:
			why = espeakBridge.lastFailure.get("simple") or "eSpeak made no sound."
			raise RuntimeError(why)

	def cancel(self):
		"""Interrupts speech at once: the engine stops and the PCM player goes silent."""
		try:
			from nvidiator import espeakBridge

			espeakBridge.cancel()
		except Exception:
			try:
				from nvidiator import androidApi

				androidApi.pcmStop()
			except Exception:
				pass

	def pause(self, switch):
		"""Pausing a phone reader is stopping what plays; the speech manager queues the
		rest, and unpausing resumes the utterance queue."""
		if switch:
			self.cancel()

	def terminate(self):
		"""The reader is shutting down (or switching synthesizers): the engine closes."""
		try:
			from nvidiator import espeakBridge

			espeakBridge.terminate()
		except Exception:
			pass
		self._dirs = None

	# --- what the voice panel can ask ---------------------------------------------------------

	def getSynthList(self):
		"""[(identifier, human name)] for every voice the engine really ships."""
		try:
			from nvidiator import espeakBridge

			voices = espeakBridge.listVoices()
			return [(v["identifier"], v["name"] or v["identifier"]) for v in voices if v.get("identifier")]
		except Exception:
			return []

	def getVoiceList(self):
		return self.getSynthList()

	def getLanguageList(self):
		out = []
		for ident, name in self.getSynthList():
			code = ident.split("+")[0]
			if code and code not in [o[0] for o in out]:
				out.append((code, name))
		return out or [("en", "English")]

	def getVariantList(self):
		"""espeak's variants: the voice personalities shipped in the data folder."""
		try:
			from nvidiator import espeakBridge

			variants = set()
			for v in espeakBridge.listVoices():
				ident = v.get("identifier", "")
				if "+" in ident:
					variants.add(ident.split("+", 1)[1])
			return sorted(variants)
		except Exception:
			return []

	def setVariant(self, variant):
		"""A variant rides on the current language: 'en+f3' style."""
		try:
			from nvidiator import espeakBridge

			espeakBridge.setVoice("%s+%s" % (self._lang(), variant) if variant else self._lang())
			return True
		except Exception:
			return False

	def setLanguage(self, lang):
		try:
			from nvidiator import espeakBridge

			espeakBridge.setVoice(str(lang or "en").replace("_", "-"))
			return True
		except Exception:
			return False

	def setProperty(self, name, value):
		"""NVDA's generic setter (setProperty('rate', 60) and friends)."""
		if name == "rate":
			try:
				from nvidiator import androidApi

				androidApi.setPref("rate", int(value))
				return True
			except Exception:
				return False
		if name == "pitch":
			try:
				from nvidiator import androidApi

				androidApi.setPref("pitch", int(value))
				return True
			except Exception:
				return False
		if name == "volume":
			try:
				from nvidiator import androidApi

				androidApi.setPref("volume", int(value))
				return True
			except Exception:
				return False
		if name == "variant":
			return self.setVariant(value)
		if name == "language":
			return self.setLanguage(value)
		return False

	def getProperty(self, name):
		if name == "rate":
			return self._pct(self._pref("rate", 50), 50)
		if name == "pitch":
			return self._pct(self._pref("pitch", 50), 50)
		if name == "volume":
			return self._pct(self._pref("volume", 100), 100)
		if name == "language":
			return self._lang()
		if name == "variant":
			return ""
		raise LookupError(name)
