# Nvidiator Android: stand-in for NVDA's queueHandler. NVDA runs queued functions one at a time on
# its main thread; Nvidiator runs them at once on the thread that queued them, and an error in one
# is logged instead of stopping the screen reader.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
from logHandler import log

eventQueue = object()
generators = object()
interactiveUi = object()


def queueFunction(queue, func, *args, **kwargs):
	try:
		func(*args, **kwargs)
	except Exception:
		log.error("Error in a queued function", exc_info=True)


def registerGeneratorObject(generatorObj, queue=None):
	"""Runs a generator to the end. NVDA interleaves generators with events; Nvidiator does not."""
	try:
		for _ in generatorObj:
			pass
	except Exception:
		log.error("Error in a queued generator", exc_info=True)


def isRunningGenerators():
	return False


def flushQueue(queue):
	pass


def initialize():
	pass


def terminate():
	pass
