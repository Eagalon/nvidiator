# Nvidiator Android: real NVDA synthSettingsRing module.
# Covered by the GNU General Public License, version 2.
import synthDriverHandler


class SynthSetting:
	def __init__(self, synth, setting, minVal=0, maxVal=100, step=1):
		self.synth = synth
		self.setting = setting
		self.min = getattr(setting, "min", minVal)
		self.max = getattr(setting, "max", maxVal)
		self.step = getattr(setting, "normalStep", step) or 1

	def _get_value(self):
		return getattr(self.synth, self.setting.id, 50)

	def _set_value(self, value):
		setattr(self.synth, self.setting.id, value)

	value = property(_get_value, _set_value)

	def increase(self):
		val = min(self.max, self.value + self.step)
		self.value = val
		return self.reportValue

	def decrease(self):
		val = max(self.min, self.value - self.step)
		self.value = val
		return self.reportValue

	@property
	def reportValue(self):
		return str(self.value)

	@property
	def displayName(self):
		return getattr(self.setting, "displayName", self.setting.id)


class NumericSynthSetting(SynthSetting):
	pass


class BooleanSynthSetting(SynthSetting):
	def increase(self):
		self.value = not bool(self.value)
		return self.reportValue

	def decrease(self):
		return self.increase()


class StringSynthSetting(SynthSetting):
	pass


class SynthSettingsRing:
	def __init__(self, synth=None):
		self._current = 0
		self.settings = []
		self.updateSupportedSettings(synth or synthDriverHandler.getSynth())

	def updateSupportedSettings(self, synth):
		self.settings = []
		if synth is None:
			return
		for s in getattr(synth, "supportedSettings", ()):
			self.settings.append(SynthSetting(synth, s))
		self._current = 0

	@property
	def currentSettingName(self):
		if not self.settings:
			return ""
		return self.settings[self._current].displayName

	@property
	def currentSettingValue(self):
		if not self.settings:
			return ""
		return self.settings[self._current].reportValue

	def next(self):
		if self.settings:
			self._current = (self._current + 1) % len(self.settings)
		return self.currentSettingName

	def previous(self):
		if self.settings:
			self._current = (self._current - 1) % len(self.settings)
		return self.currentSettingName

	def increase(self):
		if not self.settings:
			return ""
		return self.settings[self._current].increase()

	def decrease(self):
		if not self.settings:
			return ""
		return self.settings[self._current].decrease()
