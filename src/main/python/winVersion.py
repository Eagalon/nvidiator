"""NVDA's winVersion module reporting Windows 11 compatibility for add-on OS version checks.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

from dataclasses import dataclass


@dataclass(order=True, frozen=True)
class WinVersion:
	major: int = 10
	minor: int = 0
	build: int = 22631
	revision: int = 4529
	releaseName: str = "Windows 11 23H2"
	servicePack: str = ""
	productType: str = "workstation"
	processorArchitecture: str = "ARM64"


WIN7 = WinVersion(6, 1, 7600, 0, "Windows 7")
WIN8 = WinVersion(6, 2, 9200, 0, "Windows 8")
WIN81 = WinVersion(6, 3, 9600, 0, "Windows 8.1")
WIN10 = WinVersion(10, 0, 10240, 0, "Windows 10")
WIN10_1903 = WinVersion(10, 0, 18362, 0, "Windows 10 1903")
WIN10_21H2 = WinVersion(10, 0, 19044, 0, "Windows 10 21H2")
WIN10_22H2 = WinVersion(10, 0, 19045, 5247, "Windows 10 22H2")
WIN11 = WinVersion(10, 0, 22000, 0, "Windows 11")
WIN11_22H2 = WinVersion(10, 0, 22621, 0, "Windows 11 22H2")
WIN11_23H2 = WinVersion(10, 0, 22631, 4529, "Windows 11 23H2")
WIN11_24H2 = WinVersion(10, 0, 26100, 2605, "Windows 11 24H2")


def getWinVer() -> WinVersion:
	return WIN11_23H2


def isSupportedOS() -> bool:
	return True
