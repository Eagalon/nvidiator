# Nvidiator Android: NVDA's eventHandler for add-ons.
# Covered by the GNU General Public License, version 2.
import inspect
import traceback
from logHandler import log

lastQueuedFocusObject = None

SUPPORTED = (
	"gainFocus", "loseFocus", "becomeNavigatorObject", "foreground",
	"stateChange", "valueChange", "nameChange", "typedCharacter",
)


class _EventFailed(Exception):
	def __init__(self, addonName, exc):
		super().__init__(addonName)
		self.addonName = addonName
		self.exc = exc


def _handlers(eventName):
	import addonHandler
	out = []
	for name, plugins in list(addonHandler._running.items()):
		for plugin in plugins:
			func = getattr(plugin, "event_" + eventName, None)
			if callable(func):
				out.append((name, func))
	return out


def wantedEvents():
	return sorted(e for e in SUPPORTED if _handlers(e))


def _callEventHandler(func, eventName, obj, nextHandler, kwargs):
	call_kw = dict(kwargs)
	if eventName == "becomeNavigatorObject" and "isFocus" not in call_kw:
		call_kw["isFocus"] = True
	try:
		sig = inspect.signature(func)
		params = sig.parameters
		has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
		if has_var_kw:
			return func(obj, nextHandler, **call_kw)
		# Filter kwargs to those accepted by func (skipping first 2 positional params obj, nextHandler)
		param_names = list(params.keys())[2:]
		accepted = {k: v for k, v in call_kw.items() if k in param_names}
		# Provide sensible defaults for any other required positional-or-keyword params
		for pname in param_names:
			p = params[pname]
			if pname not in accepted and p.default is inspect.Parameter.empty and p.kind in (
				inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY
			):
				if pname in ("isFocus", "isFocused"):
					accepted[pname] = True
				else:
					accepted[pname] = None
		return func(obj, nextHandler, **accepted)
	except (TypeError, ValueError):
		return func(obj, nextHandler, **call_kw) if call_kw else func(obj, nextHandler)


def executeEvent(eventName, obj, **kwargs):
	global lastQueuedFocusObject
	if eventName == "gainFocus":
		lastQueuedFocusObject = obj
	handlers = _handlers(eventName)
	failures = []

	def run(i):
		if i >= len(handlers):
			return
		name, func = handlers[i]
		called = []

		def nextHandler():
			if called:
				return
			called.append(True)
			run(i + 1)

		try:
			_callEventHandler(func, eventName, obj, nextHandler, kwargs)
		except BaseException as e:
			log.error("Add-on %s event_%s failed\n%s" % (name, eventName, traceback.format_exc()))
			failures.append((name, e))
			if not called:
				called.append(True)
				run(i + 1)

	run(0)
	return failures


def queueEvent(eventName, obj, **kwargs):
	executeEvent(eventName, obj, **kwargs)


def isPendingEvents(eventName=None, obj=None):
	return False
