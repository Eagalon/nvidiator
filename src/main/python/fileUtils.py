# Nvidiator Android: real NVDA fileUtils module (FaultTolerantFile atomic writer & version info).
# Covered by the GNU General Public License, version 2.
import contextlib
import os
import tempfile


def getFileVersionInfo(name, *attributes):
	return {attr: "" for attr in attributes}


@contextlib.contextmanager
def FaultTolerantFile(name):
	"""Atomic file writer: writes to a temporary sibling file and replaces target on clean exit."""
	target = os.fspath(name)
	parent = os.path.dirname(os.path.abspath(target))
	os.makedirs(parent, exist_ok=True)
	fd, tmp_path = tempfile.mkstemp(prefix=".nvda_tmp_", dir=parent)
	f = os.fdopen(fd, "wb")
	try:
		yield f
		f.flush()
		os.fsync(f.fileno())
		f.close()
		os.replace(tmp_path, target)
	except Exception:
		try:
			f.close()
		except Exception:
			pass
		try:
			os.unlink(tmp_path)
		except OSError:
			pass
		raise
