# Nvidiator Android: a real winreg for add-ons, backed by an in-memory hive. Windows add-ons
# read the registry for things like the computer's time zone; here the values come from
# Android. Opening a key that was never seeded raises FileNotFoundError, exactly like Windows
# raises for a missing key, so add-ons take their normal fallback paths.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

import os
import threading

HKEY_CLASSES_ROOT = 0x80000000
HKEY_CURRENT_USER = 0x80000001
HKEY_LOCAL_MACHINE = 0x80000002
HKEY_USERS = 0x80000003
HKEY_CURRENT_CONFIG = 0x80000005
HKEY_PERFORMANCE_DATA = 0x80000004
HKEY_DYN_DATA = 0x80000006

REG_SZ = 1
REG_EXPAND_SZ = 2
REG_BINARY = 3
REG_DWORD = 4
REG_DWORD_LITTLE_ENDIAN = 4
REG_DWORD_BIG_ENDIAN = 5
REG_LINK = 6
REG_MULTI_SZ = 7
REG_QWORD = 11
REG_QWORD_LITTLE_ENDIAN = 11
REG_NONE = 0
REG_RESOURCE_LIST = 8
REG_FULL_RESOURCE_DESCRIPTOR = 9
REG_RESOURCE_REQUIREMENTS_LIST = 10

KEY_ALL_ACCESS = 0xF003F
KEY_READ = 0x20019
KEY_WRITE = 0x20006
KEY_QUERY_VALUE = 0x0001
KEY_SET_VALUE = 0x0002
KEY_CREATE_SUB_KEY = 0x0004
ENUMERATE_SUB_KEYS = 0x0008
KEY_ENUMERATE_SUB_KEYS = 0x0008
KEY_NOTIFY = 0x0010
KEY_CREATE_LINK = 0x0020
KEY_WOW64_32KEY = 0x0200
KEY_WOW64_64KEY = 0x0100
KEY_EXECUTE = 0x20019
DELETE = 0x00010000

_hive = {
	HKEY_LOCAL_MACHINE: {},
	HKEY_CURRENT_USER: {},
	HKEY_CLASSES_ROOT: {},
	HKEY_USERS: {},
	HKEY_CURRENT_CONFIG: {},
}
_lock = threading.Lock()


def _windowsTimeZoneName():
	"""The Windows-style name of this device's time zone, e.g. 'India Standard Time'. The
	add-on's own CLDR tables turn it back into a zone."""
	try:
		from java.util import TimeZone

		zoneId = TimeZone.getDefault().getID()
	except Exception:
		try:
			with open("/etc/timezone") as f:
				zoneId = f.read().strip()
		except Exception:
			zoneId = os.environ.get("TZ", "")
	zoneId = zoneId or "UTC"
	return _IANA_TO_WINDOWS.get(zoneId, zoneId if zoneId in ("UTC", "GMT") else "UTC")


# Common zones from CLDR's windowsZones data. Enough for the region and the big cities;
# anything else falls back to UTC.
_IANA_TO_WINDOWS = {
	"Asia/Calcutta": "India Standard Time",
	"Asia/Kolkata": "India Standard Time",
	"Asia/Karachi": "Pakistan Standard Time",
	"Asia/Dhaka": "Bangladesh Standard Time",
	"Asia/Kathmandu": "Nepal Standard Time",
	"Asia/Colombo": "Sri Lanka Standard Time",
	"Asia/Kabul": "Afghanistan Standard Time",
	"Asia/Dubai": "Arabian Standard Time",
	"Asia/Muscat": "Arabian Standard Time",
	"Asia/Riyadh": "Arab Standard Time",
	"Asia/Qatar": "Arab Standard Time",
	"Asia/Bahrain": "Arabian Standard Time",
	"Asia/Kuwait": "Arab Standard Time",
	"Asia/Baghdad": "Arabic Standard Time",
	"Asia/Tehran": "Iran Standard Time",
	"Asia/Jerusalem": "Israel Standard Time",
	"Asia/Amman": "Jordan Standard Time",
	"Asia/Beirut": "Middle East Standard Time",
	"Asia/Damascus": "Syria Standard Time",
	"Asia/Istanbul": "Turkey Standard Time",
	"Asia/Tokyo": "Tokyo Standard Time",
	"Asia/Seoul": "Korea Standard Time",
	"Asia/Shanghai": "China Standard Time",
	"Asia/Hong_Kong": "China Standard Time",
	"Asia/Taipei": "Taipei Standard Time",
	"Asia/Singapore": "Singapore Standard Time",
	"Asia/Kuala_Lumpur": "Malay Peninsula Standard Time",
	"Asia/Bangkok": "SE Asia Standard Time",
	"Asia/Jakarta": "SE Asia Standard Time",
	"Asia/Manila": "Singapore Standard Time",
	"Asia/Yangon": "Myanmar Standard Time",
	"Asia/Kathmandu ": "Nepal Standard Time",
	"Asia/Tashkent": "West Asia Standard Time",
	"Asia/Almaty": "Central Asia Standard Time",
	"Asia/Yekaterinburg": "Yekaterinburg Standard Time",
	"Asia/Novosibirsk": "Novosibirsk Standard Time",
	"Asia/Kolkata ": "India Standard Time",
	"Europe/London": "GMT Standard Time",
	"Europe/Dublin": "GMT Standard Time",
	"Europe/Lisbon": "GMT Standard Time",
	"Europe/Paris": "Romance Standard Time",
	"Europe/Madrid": "Romance Standard Time",
	"Europe/Berlin": "W. Europe Standard Time",
	"Europe/Rome": "W. Europe Standard Time",
	"Europe/Amsterdam": "W. Europe Standard Time",
	"Europe/Brussels": "Romance Standard Time",
	"Europe/Vienna": "W. Europe Standard Time",
	"Europe/Warsaw": "Central European Standard Time",
	"Europe/Prague": "Central Europe Standard Time",
	"Europe/Budapest": "Central Europe Standard Time",
	"Europe/Athens": "GTB Standard Time",
	"Europe/Bucharest": "GTB Standard Time",
	"Europe/Helsinki": "FLE Standard Time",
	"Europe/Kyiv": "Ukraine Standard Time",
	"Europe/Kiev": "Ukraine Standard Time",
	"Europe/Moscow": "Russian Standard Time",
	"Europe/Minsk": "Belarus Standard Time",
	"Africa/Cairo": "Egypt Standard Time",
	"Africa/Lagos": "W. Central Africa Standard Time",
	"Africa/Nairobi": "E. Africa Standard Time",
	"Africa/Johannesburg": "South Africa Standard Time",
	"Africa/Casablanca": "Morocco Standard Time",
	"Africa/Algiers": "Central European Standard Time",
	"Africa/Tunis": "W. Central Africa Standard Time",
	"America/New_York": "Eastern Standard Time",
	"America/Toronto": "Eastern Standard Time",
	"America/Chicago": "Central Standard Time",
	"America/Mexico_City": "Central Standard Time (Mexico)",
	"America/Denver": "Mountain Standard Time",
	"America/Phoenix": "US Mountain Standard Time",
	"America/Los_Angeles": "Pacific Standard Time",
	"America/Vancouver": "Pacific Standard Time",
	"America/Anchorage": "Alaskan Standard Time",
	"America/Honolulu": "Hawaiian Standard Time",
	"America/Sao_Paulo": "E. South America Standard Time",
	"America/Argentina/Buenos_Aires": "Argentina Standard Time",
	"America/Buenos_Aires": "Argentina Standard Time",
	"America/Bogota": "SA Pacific Standard Time",
	"America/Lima": "SA Pacific Standard Time",
	"America/Santiago": "Pacific SA Standard Time",
	"Australia/Sydney": "AUS Eastern Standard Time",
	"Australia/Melbourne": "AUS Eastern Standard Time",
	"Australia/Brisbane": "E. Australia Standard Time",
	"Australia/Perth": "W. Australia Standard Time",
	"Australia/Adelaide": "Cen. Australia Standard Time",
	"Pacific/Auckland": "New Zealand Standard Time",
	"UTC": "UTC",
	"GMT": "GMT Standard Time",
}


def _seed():
	"""The values every Android device can answer for, as Windows would have them."""
	with _lock:
		hklm = _hive[HKEY_LOCAL_MACHINE]
		# SOFTWARE\Classes and SOFTWARE\Microsoft\Windows\CurrentVersion exist on every
		# Windows machine; add-ons that walk these paths (remote registers its URL
		# handler under HKCU\SOFTWARE\Classes) must find them the same way.
		for hive in (HKEY_CURRENT_USER, HKEY_LOCAL_MACHINE):
			soft = _hive.setdefault(hive, {})
			soft.setdefault(r"SOFTWARE", {})
			soft.setdefault(r"SOFTWARE\Classes", {})
			soft.setdefault(r"SOFTWARE\Microsoft", {})
			soft.setdefault(r"SOFTWARE\Microsoft\Windows", {})
			soft.setdefault(r"SOFTWARE\Microsoft\Windows\CurrentVersion", {})
		hklm = _hive[HKEY_LOCAL_MACHINE]
		tzi = hklm.setdefault(r"SYSTEM\CurrentControlSet\Control\TimeZoneInformation", {})
		tzi.setdefault("TimeZoneKeyName", (_windowsTimeZoneName(), REG_SZ))
		tzi.setdefault("DynamicDaylightTimeDisabled", (0, REG_DWORD))
		tzi.setdefault("Bias", (0, REG_DWORD))
		tzi.setdefault("ActiveTimeBias", (0, REG_DWORD))
		tzi.setdefault("StandardName", (_windowsTimeZoneName(), REG_SZ))
		userProfile = _hive[HKEY_CURRENT_USER].setdefault(r"Volatile Environment", {})
		try:
			user = os.environ.get("USER", "user")
		except Exception:
			user = "user"
		if "USERPROFILE" not in userProfile:
			userProfile["USERPROFILE"] = (os.path.expanduser("~"), REG_SZ)


_seed()


class _Key:
	"""An open key handle. Context-manager like the real one."""

	def __init__(self, hive, path):
		self.hive = hive
		self.path = path

	def _map(self):
		key = _hive.get(self.hive)
		if key is None:
			raise FileNotFoundError(self.path)
		return key

	def __enter__(self):
		return self

	def __exit__(self, *exc):
		self.Close()
		return False

	def Close(self):
		pass

	def QueryValueEx(self, name):
		with _lock:
			node = self._map().get(self.path)
		if node is None or name not in node:
			raise FileNotFoundError(2, "The system cannot find the file specified", name)
		return node[name]

	def QueryValue(self, name):
		return self.QueryValueEx(name)[0]

	def EnumKey(self, index):
		with _lock:
			prefix = (self.path + "\\") if self.path else ""
			kids = sorted({k[len(prefix):].split("\\", 1)[0]
				for k in self._map() if k.startswith(prefix) and len(k) > len(prefix)})
		if index >= len(kids):
			raise OSError(259, "No more data is available")
		return kids[index]

	def EnumValue(self, index):
		with _lock:
			node = self._map().get(self.path, {})
			names = sorted(node)
		if index >= len(names):
			raise OSError(259, "No more data is available")
		name = names[index]
		return (name, node[name][0], node[name][1])


def _resolve(key, subKey):
	"""Turns (parent, subKey) into (hive, fullPath): a parent that is an open _Key nests
	below it, a hive constant starts at the root. Real winreg accepts both."""
	if isinstance(key, _Key):
		sub = subKey.strip("\\") if isinstance(subKey, str) else (subKey or "")
		if sub:
			return key.hive, key.path + "\\" + sub
		return key.hive, key.path
	return key, subKey.strip("\\") if isinstance(subKey, str) else subKey


def OpenKey(key, subKey, reserved=0, access=KEY_READ):
	hive, path = _resolve(key, subKey)
	with _lock:
		hiveMap = _hive.get(hive)
		if hiveMap is None or (path and path not in hiveMap):
			raise FileNotFoundError(2, "The system cannot find the file specified", str(subKey))
	return _Key(hive, path)


def OpenKeyEx(key, subKey, reserved=0, access=KEY_READ):
	return OpenKey(key, subKey, reserved, access)


def CreateKey(key, subKey):
	"""Opens the key, creating it and every missing ancestor, exactly like Windows."""
	hive, path = _resolve(key, subKey)
	with _lock:
		hiveMap = _hive.setdefault(hive, {})
		if path:
			cur = []
			for part in path.split("\\"):
				cur.append(part)
				hiveMap.setdefault("\\".join(cur), {})
	return _Key(hive, path)


def CreateKeyEx(key, subKey, reserved=0, access=KEY_WRITE):
	return CreateKey(key, subKey)


def CloseKey(key):
	if hasattr(key, "Close"):
		key.Close()


def QueryValueEx(key, name):
	return key.QueryValueEx(name)


def QueryValue(key, name):
	return key.QueryValue(name)


def SetValueEx(key, name, reserved, type_, value):
	with _lock:
		node = _hive.get(key.hive, {}).get(key.path)
		if node is None:
			raise FileNotFoundError(key.path)
		node[name] = (value, type_)


def SetValue(key, name, type_, value):
	SetValueEx(key, name, 0, type_, value)


def DeleteKey(key, subKey):
	path = (key.path + "\\" + subKey.strip("\\")) if isinstance(key, _Key) and key.path else subKey.strip("\\")
	with _lock:
		hiveMap = _hive.get(key.hive if isinstance(key, _Key) else key, {})
		hiveMap.pop(path, None)


def DeleteValue(key, name):
	with _lock:
		node = _hive.get(key.hive, {}).get(key.path)
		if node is not None:
			node.pop(name, None)


def ConnectRegistry(computerName, key):
	return key


def FlushKey(key):
	pass


def ExpandEnvironmentStrings(value):
	if isinstance(value, str):
		return os.path.expandvars(value)
	return value
