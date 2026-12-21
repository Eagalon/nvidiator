# Nvidiator Android: the part of NVDA's hardware-I/O helper that truly works here - the
# background thread add-ons queue their I/O work onto, the raw-byte helpers, and the
# device-I/O base class. Device hardware itself (Serial ports and friends) has nothing
# behind it on a phone; those names answer stand-ins, the same way the lenient modules do.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.

# NOTE: the singleton is deliberately NOT re-exported here: add-ons do
# `from hwIo import ioThread` and must receive the hwIo.ioThread submodule, exactly as
# on Windows, where ioThread.IoThread() constructs a fresh thread.
from hwIo.base import IoBase
from hwIo.ioThread import IoThread, bgThread


def intToByte(integer: int) -> bytes:
	"""One integer as one raw byte, as NVDA's helper does."""
	return bytes([integer & 0xFF])


def intToWORD(integer: int) -> bytes:
	return int.to_bytes(integer & 0xFFFF, 2, "little")


def intToDWORD(integer: int) -> bytes:
	return int.to_bytes(integer & 0xFFFFFFFF, 4, "little")


def __getattr__(name):
	# Serial and friends: a phone has no serial ports to open.
	from nvidiator.compat import Stub

	stub = Stub("hwIo." + name)
	globals()[name] = stub
	return stub
