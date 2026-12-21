# Nvidiator Android: NVDA's power module, the pip "power" API add-ons import to learn
# the battery state. On Windows it talks to the system power plan; here every answer
# comes from Android's own BatteryManager, so the numbers are the phone's real numbers.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

#: The power source that is feeding the computer.
POWER_TYPE_AC = 0
POWER_TYPE_BATTERY = 1
POWER_TYPE_UPS = 2

#: The low-battery warning level, as Windows' POWER_USER... levels.
POWER_LOW_BATTERY_NONE = 1
POWER_LOW_BATTERY_WARNING = 2
POWER_LOW_BATTERY_CRITICAL = 3

#: Time-estimate results: a number is seconds remaining.
POWER_TIME_UNKNOWN = -1
POWER_TIME_UNLIMITED = -2


def _battery():
	try:
		from nvidiator import androidApi

		return androidApi.battery() or {}
	except Exception:
		return {}


class PowerManagement:
	"""The object add-ons construct; every method answers from the phone's battery."""

	def get_providing_power_source_type(self):
		"""What is feeding the device right now: AC while charging, battery otherwise."""
		return POWER_TYPE_AC if _battery().get("plugged") else POWER_TYPE_BATTERY

	def get_low_battery_warning_level(self):
		"""Windows' low-battery levels: critical under 10%, warning under 20%."""
		percent = _battery().get("percent") or 0
		if _battery().get("plugged"):
			return POWER_LOW_BATTERY_NONE
		if percent <= 10:
			return POWER_LOW_BATTERY_CRITICAL
		if percent <= 20:
			return POWER_LOW_BATTERY_WARNING
		return POWER_LOW_BATTERY_NONE

	def get_time_estimate(self):
		"""Seconds until the battery is empty (on battery) or full (charging).

		Android keeps no system estimate, so this comes from the fuel gauge: the
		charge counter (microamp-hours) divided by the instantaneous current
		(microamps). Devices that do not report a current answer unknown; a charging
		device answers unlimited for the remaining-on-battery estimate.
		"""
		b = _battery()
		if b.get("plugged"):
			return POWER_TIME_UNLIMITED
		counter = b.get("chargeCounterUah") or 0
		current = abs(b.get("currentNowUa") or 0)
		if counter <= 0 or current <= 0:
			return POWER_TIME_UNKNOWN
		try:
			hours = float(counter) / float(current)
			seconds = int(hours * 3600.0)
		except Exception:
			return POWER_TIME_UNKNOWN
		return seconds if seconds > 0 else POWER_TIME_UNKNOWN

	def get_battery_percent(self):
		return int(_battery().get("percent") or 0)

	def get_temperature(self):
		"""The battery temperature in degrees Celsius (Android reports tenths)."""
		t = _battery().get("temperature") or 0
		return round(t / 10.0, 1)

	def get_voltage(self):
		"""The battery voltage in volts (Android reports millivolts)."""
		v = _battery().get("voltageUv") or 0
		if v > 100000:
			return round(v / 1000000.0, 3)  # microvolts
		return round(v / 1000.0, 3)  # millivolts


def get_status():
	"""One snapshot of everything: what monitoring add-ons usually want."""
	b = _battery()
	pm = PowerManagement()
	return {
		"percent": pm.get_battery_percent(),
		"plugged": bool(b.get("plugged")),
		"powerSource": pm.get_providing_power_source_type(),
		"warningLevel": pm.get_low_battery_warning_level(),
		"timeEstimate": pm.get_time_estimate(),
		"temperature": pm.get_temperature(),
	}


PowerManagementInstance = PowerManagement
