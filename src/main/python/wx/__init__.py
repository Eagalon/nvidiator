# Nvidiator Android: a small stand-in for the parts of wxPython that NVDA add-ons build their
# dialogs with. Widgets record their state here; the Java side draws them as a form and sends the
# user's actions back through wx._formAction, so an add-on's settings dialog really opens.
# Anything not modelled answers with a harmless zero-like value (see _Any), so unknown calls do
# not crash the add-on.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Covered by the GNU General Public License, version 2.

import json
import threading
from abc import ABCMeta
from nvidiator.metas import SIPABCMeta

# --- the universal stand-in -------------------------------------------------------------------

class _Any(int):
	"""A zero that can be called, indexed and chained: wx.Font(10, ...), font.SetPointSize(10),
	wx.SOME_FLAG | wx.OTHER all give back something harmless."""

	def __new__(cls, value=0, *extra):
		if extra and isinstance(value, str) and len(extra) == 2:
			# `class X(wx.SomeStub)` uses this class as the metaclass of the stub instance:
			# (name, bases, ns) arrive here. Hand back a real class on _AnyBase with the
			# add-on's class body applied, so wx-based classes (Advanced Audio Themes'
			# wx.FileDropTarget) still define and mix with real wx classes.
			name, ns = value, extra[1]
			return SIPABCMeta(name, (_AnyBase,), {k: v for k, v in ns.items() if k not in ("__dict__", "__weakref__")})
		return super().__new__(cls, value)

	def __call__(self, *args, **kwargs):
		if len(args) == 3 and isinstance(args[0], str) and isinstance(args[1], tuple) and isinstance(args[2], dict):
			name, _bases, ns = args
			return SIPABCMeta(name, (_AnyBase,), {k: v for k, v in ns.items() if k not in ("__dict__", "__weakref__")})
		return _Any(0)

	def __fspath__(self):
		# Where a path is expected, an _Any gives the add-on data folder (see compat).
		from nvidiator.compat import _homeDir

		return _homeDir

	def __getattr__(self, name):
		if name.startswith("__") and name.endswith("__"):
			raise AttributeError(name)
		return _Any(0)

	def __enter__(self): return self

	def __exit__(self, *exc): return False

	def __add__(self, other): return _Any(int(self) + _int(other))
	__radd__ = __add__

	def __or__(self, other): return _Any(int(self) | _int(other))
	__ror__ = __or__

	def __and__(self, other): return _Any(int(self) & _int(other))
	__rand__ = __and__

	def __getitem__(self, key): return _Any(0)

	def __setitem__(self, key, value): pass

	def __delitem__(self, key): pass

	def __len__(self): return 0

	def __iter__(self): return iter(())

	def __contains__(self, item): return False


def _int(v):
	try:
		return int(v)
	except Exception:
		return 0


# --- events -----------------------------------------------------------------------------------

class _AnyBase(metaclass=SIPABCMeta):
	"""The class form of _Any: when an add-on subclasses a wx stub (class X(wx.Something)),
	the class body lands on this base, so the add-on's class defines cleanly and its
	instances answer unknown calls and attributes harmlessly, like _Any does."""

	def __init__(self, *args, **kwargs):
		self._binds = []

	def __call__(self, *args, **kwargs):
		return _Any(0)

	def Bind(self, event, handler=None, source=None, id=-1, id2=-1, **kwargs):
		# A subclassed wx stub collects handlers for real, so a dialog built on a stubbed
		# wx class still runs its buttons. The order is wx's own: (event, handler, source, id).
		source, id = _bindArgs(source, id)
		self._binds.append((event, source or self, id, handler))

	def Unbind(self, event, id=-1, source=None, **kwargs):
		self._binds = [b for b in self._binds if not (b[0] is event and b[2] == id)]

	def Connect(self, *args, **kwargs):
		pass

	def __getattr__(self, name):
		if name.startswith("__") and name.endswith("__"):
			raise AttributeError(name)
		return _Any(0)

	def __getitem__(self, index):
		return _Any(0)

	def __enter__(self):
		return self

	def __exit__(self, *exc):
		return False

	def __fspath__(self):
		from nvidiator.compat import _homeDir

		return _homeDir


def _bindArgs(source, id):
	"""Old callers pass an id number as the third argument; a window there is the source."""
	if isinstance(source, int) and not isinstance(source, bool):
		return None, (source if id in (-1, None) else id)
	return source, (-1 if id is None else id)


class EventBinder:
	def __init__(self, name):
		self.name = name


class CommandEvent:
	def __init__(self, id=0, eventObject=None):
		self.Id = id
		self.eventObject = eventObject
		self._skipped = False

	def GetId(self):
		return self.Id

	def GetEventObject(self):
		return self.eventObject

	def Skip(self, skip=True):
		self._skipped = skip

	def ShouldSkip(self):
		return self._skipped

	def GetString(self):
		obj = self.eventObject
		if obj is None:
			return ""
		for fn in ("GetStringSelection", "GetValue", "GetLabel"):
			m = getattr(obj, fn, None)
			if callable(m):
				try:
					return str(m())
				except Exception:
					pass
		return ""

	def GetInt(self):
		obj = self.eventObject
		if obj is None:
			return 0
		for fn in ("GetSelection", "GetValue"):
			m = getattr(obj, fn, None)
			if callable(m):
				try:
					return int(m())
				except Exception:
					pass
		return 0

	GetSelection = GetInt

	def IsChecked(self):
		obj = self.eventObject
		if obj is None:
			return False
		for fn in ("IsChecked", "GetValue"):
			m = getattr(obj, fn, None)
			if callable(m):
				try:
					return bool(m())
				except Exception:
					pass
		return False


class TreeItemId(int):
	"""A tree row id. Like wx's TreeItemId it answers IsOk() and is truthy while valid, so
	add-ons that test `item.IsOk()` or `if not item` work. It still hashes like an int."""

	def IsOk(self):
		return int(self) >= 0

	def __bool__(self):
		return int(self) >= 0

	def __eq__(self, other):
		return int.__eq__(self, other) if isinstance(other, int) else False

	__hash__ = int.__hash__


class TreeEvent(CommandEvent):
	"""A tree event. GetItem() answers the tree item id the touch landed on."""

	def __init__(self, id=0, eventObject=None, item=None):
		super().__init__(id, eventObject)
		self._item = item

	def GetItem(self):
		return self._item


_binders = {}


def _binder(name):
	if name not in _binders:
		_binders[name] = EventBinder(name)
	return _binders[name]


EVT_BUTTON = _binder("EVT_BUTTON")
EVT_CHECKBOX = _binder("EVT_CHECKBOX")
EVT_TEXT = _binder("EVT_TEXT")
EVT_COMBOBOX = _binder("EVT_COMBOBOX")
EVT_CHOICE = _binder("EVT_CHOICE")
EVT_LISTBOX = _binder("EVT_LISTBOX")
EVT_RADIOBOX = _binder("EVT_RADIOBOX")
EVT_SLIDER = _binder("EVT_SLIDER")
EVT_SPINCTRL = _binder("EVT_SPINCTRL")
EVT_CLOSE = _binder("EVT_CLOSE")
EVT_CHAR_HOOK = _binder("EVT_CHAR_HOOK")
EVT_WINDOW_DESTROY = _binder("EVT_WINDOW_DESTROY")
EVT_MENU = _binder("EVT_MENU")
EVT_IDLE = _binder("EVT_IDLE")
EVT_PAINT = _binder("EVT_PAINT")
EVT_SIZE = _binder("EVT_SIZE")
EVT_FOCUS = _binder("EVT_FOCUS")
EVT_KILL_FOCUS = _binder("EVT_KILL_FOCUS")
EVT_ENTER_WINDOW = _binder("EVT_ENTER_WINDOW")
EVT_LEAVE_WINDOW = _binder("EVT_LEAVE_WINDOW")
EVT_TEXT_ENTER = _binder("EVT_TEXT_ENTER")
EVT_LIST_ITEM_ACTIVATED = _binder("EVT_LIST_ITEM_ACTIVATED")
EVT_LIST_ITEM_SELECTED = _binder("EVT_LIST_ITEM_SELECTED")
EVT_TREE_ITEM_ACTIVATED = _binder("EVT_TREE_ITEM_ACTIVATED")
EVT_TREE_SEL_CHANGED = _binder("EVT_TREE_SEL_CHANGED")
EVT_TOGGLEBUTTON = _binder("EVT_TOGGLEBUTTON")
EVT_CHECKLISTBOX = _binder("EVT_CHECKLISTBOX")
EVT_SPINCTRLDOUBLE = _binder("EVT_SPINCTRLDOUBLE")
EVT_SPINCTRLDOWN = _binder("EVT_SPINCTRLDOWN")
EVT_SPINCTRLUP = _binder("EVT_SPINCTRLUP")
EVT_SEARCH = _binder("EVT_SEARCH")
EVT_SEARCHCTRL_SEARCH_BTN = _binder("EVT_SEARCHCTRL_SEARCH_BTN")
EVT_NOTEBOOK_PAGE_CHANGED = _binder("EVT_NOTEBOOK_PAGE_CHANGED")
EVT_RADIOBUTTON = _binder("EVT_RADIOBUTTON")
EVT_SET_FOCUS = _binder("EVT_SET_FOCUS")
EVT_SHOW = _binder("EVT_SHOW")
EVT_TIMER = _binder("EVT_TIMER")
EVT_COMMAND_LEFT_CLICK = _binder("EVT_COMMAND_LEFT_CLICK")
EVT_COMMAND_RIGHT_CLICK = _binder("EVT_COMMAND_RIGHT_CLICK")
EVT_CONTEXT_MENU = _binder("EVT_CONTEXT_MENU")

# --- constants (the real values, verified against wxWidgets defs.h) ---------------------------

#: Button style bits, as real wxPython exposes them.
OK = 0x00000002
CANCEL = 0x00000010
YES = 0x00000002
NO = 0x00000008
APPLY = 0x00000020
CLOSE = 0x00000040
HELP = 0x00001000
YES_NO = YES | NO
OK_CANCEL = OK | CANCEL
ICON_EXCLAMATION = 0x00000100
ICON_HAND = 0x00000200
ICON_WARNING = ICON_EXCLAMATION
ICON_ERROR = ICON_HAND
ICON_QUESTION = 0x00000400
ICON_INFORMATION = 0x00000800

#: Standard widget IDs, exactly as wxWidgets defines them.
ID_LOWEST = 4999
ID_OPEN = 5000
ID_CLOSE = 5001
ID_NEW = 5002
ID_SAVE = 5003
ID_SAVEAS = 5004
ID_REVERT = 5005
ID_EXIT = 5006
ID_UNDO = 5007
ID_REDO = 5008
ID_HELP = 5009
ID_PRINT = 5010
ID_PRINT_SETUP = 5011
ID_PAGE_SETUP = 5012
ID_PREVIEW = 5013
ID_ABOUT = 5014
ID_HELP_CONTENTS = 5015
ID_HELP_INDEX = 5016
ID_HELP_SEARCH = 5017
ID_HELP_COMMANDS = 5018
ID_HELP_PROCEDURES = 5019
ID_HELP_CONTEXT = 5020
ID_CLOSE_ALL = 5021
ID_PREFERENCES = 5022
ID_CUT = 5030
ID_COPY = 5031
ID_PASTE = 5032
ID_CLEAR = 5033
ID_FIND = 5034
ID_DUPLICATE = 5035
ID_SELECTALL = 5036
ID_DELETE = 5037
ID_REPLACE = 5038
ID_REPLACE_ALL = 5039
ID_PROPERTIES = 5040
ID_FILE1 = 5050
ID_OK = 5100
ID_CANCEL = 5101
ID_APPLY = 5102
ID_YES = 5103
ID_NO = 5104
ID_STATIC = 5105
ID_FORWARD = 5106
ID_BACKWARD = 5107
ID_DEFAULT = 5108
ID_MORE = 5109
ID_SETUP = 5110
ID_RESET = 5111
ID_CONTEXT_HELP = 5112
ID_YESTOALL = 5113
ID_NOTOALL = 5114
ID_ABORT = 5115
ID_RETRY = 5116
ID_IGNORE = 5117
ID_ADD = 5118
ID_REMOVE = 5119
ID_UP = 5120
ID_DOWN = 5121
ID_HOME = 5122
ID_REFRESH = 5123
ID_STOP = 5124
ID_INDEX = 5125
ID_ANY = -1

#: Layout bits, as wxWidgets defines them.
HORIZONTAL = 0x0004
VERTICAL = 0x0008
TOP = 0x0001
BOTTOM = 0x0002
LEFT = 0x0004
RIGHT = 0x0008
ALL = TOP | BOTTOM | LEFT | RIGHT
EXPAND = 0x2000
ALIGN_LEFT = 0x0000
ALIGN_TOP = 0x0000
ALIGN_RIGHT = 0x0100
ALIGN_CENTER_HORIZONTAL = 0x0200
ALIGN_CENTRE_HORIZONTAL = ALIGN_CENTER_HORIZONTAL
ALIGN_BOTTOM = 0x0400
ALIGN_CENTER_VERTICAL = 0x0800
ALIGN_CENTRE_VERTICAL = ALIGN_CENTER_VERTICAL
ALIGN_CENTER = ALIGN_CENTER_HORIZONTAL | ALIGN_CENTER_VERTICAL
ALIGN_CENTRE = ALIGN_CENTER
ADJUST_MINSIZE = 0
FIXED_MINSIZE = 0x10000

DEFAULT_DIALOG_STYLE = 0
RESIZE_BORDER = 0
MAXIMIZE_BOX = 0
MINIMIZE_BOX = 0
STAY_ON_TOP = 0
SYSTEM_MENU = 0
CAPTION = 0
TAB_TRAVERSAL = 0
WANTS_CHARS = 0
CLOSE_BOX = 0
TE_MULTILINE = 1
TE_READONLY = 2
TE_PASSWORD = 4
TE_PROCESS_ENTER = 8
TE_RIGHT = 16
TE_CENTER = 32
TE_CENTRE = 32
TE_LEFT = 0
TE_DONTWRAP = 64
CB_READONLY = 1
CB_DROPDOWN = 2
CB_SORT = 4
LB_SINGLE = 0
TR_HAS_BUTTONS = 1
TR_LINES_AT_ROOT = 4
TR_SINGLE = 0
TR_HIDE_ROOT = 2048
TR_MULTIPLE = 32
TR_NO_BUTTONS = 0
TR_DEFAULT_STYLE = 1
LB_MULTIPLE = 2
LB_EXTENDED = 4
LB_NEEDED_SB = 8
LB_MULTIPLE_SEL = LB_MULTIPLE
LB_ALWAYS_SB = 16
LB_SORT = 32
RA_HORIZONTAL = 0x0004
RA_VERTICAL = 0x0008
RA_SPECIFY_COLS = 0x0004
RA_SPECIFY_ROWS = 0x0008
SP_ARROW_KEYS = 1
SP_WRAP = 2
GA_HORIZONTAL = 0x0004
GA_VERTICAL = 0x0008
GA_SMOOTH = 2
DEFAULT_FRAME_STYLE = 0
FRAME_FLOAT_ON_PARENT = 0
DIALOG_NO_PARENT = 0
OPEN = 1
SAVE = 2
OVERWRITE_PROMPT = 4
FILE_MUST_EXIST = 8
CHANGE_DIR = 16
MULTIPLE = 32
FD_OPEN = 1
FD_SAVE = 2
FD_OVERWRITE_PROMPT = 4
FD_FILE_MUST_EXIST = 8
FD_MULTIPLE = 32
DD_DEFAULT_STYLE = 0
DD_DIRECTORY_ONLY = 0x0010
LC_REPORT = 1
LC_SINGLE_SEL = 4
ALIGN_MASK = 0x8F00
BORDER_NONE = 0
BORDER_STATIC = 0
WS_EX_VALIDATE_RECURSIVELY = 0
WHITE_BRUSH = 0

WXK_RETURN = 13
WXK_NUMPAD_ENTER = 343
WXK_ESCAPE = 27
WXK_TAB = 9
WXK_SPACE = 32
WXK_DELETE = 127
WXK_BACK = 8
WXK_UP = 315
WXK_DOWN = 317
WXK_LEFT = 314
WXK_RIGHT = 316
WXK_HOME = 313
WXK_END = 312
WXK_PAGEUP = 366
WXK_PAGEDOWN = 367
WXK_CONTROL = 308
WXK_SHIFT = 302
WXK_ALT = 306
BITMAP_TYPE_ANY = 50
SOLID = 186
TRANSPARENT = 5
SWISS = 70
NORMAL = 90
BOLD = 92
ITALIC = 93
FONTFAMILY_DEFAULT = 70
FONTSTYLE_NORMAL = 90
FONTWEIGHT_NORMAL = 90
FONTWEIGHT_BOLD = 92
NORMAL_FONT = 92

class _Size(tuple):
	def __new__(cls, w=0, h=0):
		try:
			return super().__new__(cls, (int(w), int(h)))
		except Exception:
			return super().__new__(cls, (0, 0))

	@property
	def width(self):
		return self[0]

	@property
	def height(self):
		return self[1]


class _Point(tuple):
	def __new__(cls, x=0, y=0):
		try:
			return super().__new__(cls, (int(x), int(y)))
		except Exception:
			return super().__new__(cls, (0, 0))

	@property
	def x(self):
		return self[0]

	@property
	def y(self):
		return self[1]


def Size(w=0, h=0):
	return _Size(w, h)


def Point(x=0, y=0):
	return _Point(x, y)


def CallLater(millis, func, *args, **kwargs):
	t = threading.Timer(max(millis, 0) / 1000.0, lambda: _quiet(func, *args, **kwargs))
	t.daemon = True
	t.start()


def _quiet(func, *args, **kwargs):
	try:
		func(*args, **kwargs)
	except Exception:
		pass


def Yield():
	pass


def GetApp():
	return _Any(0)


def GetTopLevelWindows():
	"""The open top-level windows. Dialogs opened as Android screens are tracked here."""
	try:
		return list(_forms.values())
	except Exception:
		return []


def BeginBusyCursor():
	pass


def EndBusyCursor():
	pass


def GetMousePosition():
	return _Point(0, 0)


# --- the form bridge --------------------------------------------------------------------------

#: Dialogs currently on screen: token -> dialog.
_forms = {}
_lock = threading.Lock()
_nextToken = [0]


#: Names add-ons expect on wx itself.
VERSION = (4, 2, 0, "Nvidiator")


def version():
	return "4.2.0 Nvidiator"


def MilliSleep(ms):
	import time as _time

	_time.sleep(max(0, int(ms)) / 1000.0)


def Yield(*args, **kwargs):
	return True


def _showForm(dialog):
	"""Sends the dialog's widget tree to the Java side. Called by Dialog.Show/ShowModal.
	Returns False when the screen reader is not running (nothing can draw the form)."""
	from nvidiator import androidApi

	if androidApi._service is None:
		return False
	payload = dialog._tree()
	stale = []
	with _lock:
		existing = getattr(dialog, "_token", None)
		if existing and _forms.get(existing) is dialog and not getattr(dialog, "_destroyed", False):
			# Already on screen: the same dialog never opens twice. Its screen is brought
			# forward with the same token.
			token = existing
		else:
			_nextToken[0] += 1
			token = "form%d" % _nextToken[0]
			dialog._token = token
			_forms[token] = dialog
		# One live token per dialog: an older push of the same dialog must stop
		# answering taps, or a stale token could close or double-drive it.
		for old in [t for t, d in _forms.items() if d is dialog and t != token]:
			_forms.pop(old, None)
		# De-duplicate: another open, non-modal dialog of the same kind and title (an
		# add-on whose command was run twice) is closed so only one window is left.
		key = (type(dialog).__name__, getattr(dialog, "_title", None) or getattr(dialog, "title", ""))
		for t, d in list(_forms.items()):
			if d is dialog or getattr(d, "_destroyed", False) or getattr(d, "_modalEvent", None) is not None:
				continue
			if (type(d).__name__, getattr(d, "_title", None) or getattr(d, "title", "")) == key and key[1]:
				_forms.pop(t, None)
				d._destroyed = True
				stale.append(t)
	for t in stale:
		try:
			from nvidiator import androidApi as _api
			_api.closeForm(t)
		except Exception:
			pass
	# The token rides IN the payload: the screen sends every tap back with it, and
	# without it no action could ever find this dialog again.
	payload["token"] = token
	androidApi.showForm(json.dumps(payload))
	return True


_actionQueues = {}


def _formAction(token, actionJson):
	"""One action from the screen: a value changed, a button pressed, or the form closed.
	Called by the Java side on the Python thread.

	2.2: the action does not run on that shared thread. It goes to the form's own queue and
	worker thread, in order. Before, a handler that opened a dialog with ShowModal (Weather
	Report's "Search and add..." button, which opens the search dialog) held the one Python
	thread until that dialog closed, so no button of the new dialog could ever run: the
	Search button "did nothing". Now every dialog answers its own buttons, and a
	nested dialog works like on desktop."""
	import queue

	with _lock:
		dialog = _forms.get(token)
		if dialog is None:
			return
		q = _actionQueues.get(token)
		if q is None:
			q = _actionQueues[token] = queue.Queue()
			t = threading.Thread(target=_formWorker, args=(token, q), name="wx-form-" + str(token)[:6], daemon=True)
			t.start()
	q.put(actionJson)


def _formWorker(token, q):
	import queue

	while True:
		try:
			actionJson = q.get(timeout=300)
		except queue.Empty:
			with _lock:
				if token not in _forms or q.empty():
					_actionQueues.pop(token, None)
					return
			continue
		with _lock:
			dialog = _forms.get(token)
		if dialog is None:
			with _lock:
				_actionQueues.pop(token, None)
			return
		try:
			dialog._onAction(json.loads(actionJson))
		except Exception:
			import logHandler

			logHandler.log.error("form action failed", exc_info=True)


def _dropForm(token):
	with _lock:
		_forms.pop(token, None)
		q = _actionQueues.pop(token, None)
	if q is not None:
		try:
			q.put('{"kind":"noop"}')
		except Exception:
			pass


def _formClosed(token):
	"""The screen itself went away (back gesture, Android destroyed the activity, a
	safety timer). The dialog state closes with it: a modal run ends with ID_CANCEL,
	so no add-on ever waits forever, and the dialog under it comes back to the front."""
	with _lock:
		dialog = _forms.pop(token, None)
	if dialog is None:
		return
	try:
		dialog._destroyed = True
	except Exception:
		pass
	if getattr(dialog, "_modalEvent", None) is not None:
		dialog._modalEvent.set()
	try:
		_reshowTop(dialog)
	except Exception:
		pass


def _reshowTop(closing=None):
	"""Brings the newest still-open dialog back to the screen after one closed over it."""
	from nvidiator import androidApi

	with _lock:
		live = [d for t, d in list(_forms.items()) if d is not closing and not getattr(d, "_destroyed", False)]
	if live:
		top = live[-1]
		_showForm(top)


# --- windows ----------------------------------------------------------------------------------

class Win(metaclass=SIPABCMeta):
	def __new__(cls, *args, **kwargs):
		return object.__new__(cls)

	"""Common behaviour for dialogs, panels and controls."""

	def __init__(self, parent=None, id=-1, style=0, size=None, name=""):
		self.parent = parent
		self.Id = id
		self.style = style
		self._size = size
		self._binds = []  # (binder, source, id, handler)
		self._alive = True
		self._enabled = True
		self._label = ""

	def Bind(self, event, handler=None, source=None, id=-1, id2=-1, **kwargs):
		# wx's own order is (event, handler, source, id). Before 2.2 the stand-in took id as
		# the third argument, so Bind(EVT_BUTTON, handler, button) stored the button as an id
		# and the handler never ran: a button bound that way "did nothing".
		source, id = _bindArgs(source, id)
		self._binds.append((event, source or self, id, handler))

	def Unbind(self, event, id=-1, source=None, **kwargs):
		self._binds = [b for b in self._binds if not (b[0] is event and b[2] == id)]

	def _handlersFor(self, event, widget=None, id=None, chain=True):
		# Real wx propagates a child control's event to handlers bound anywhere up the
		# parent chain (the button, its panel, the dialog), so add-ons that bind on a
		# panel still run.
		out = []
		seen = []
		# With no widget (a standard-button tap), start at this window itself.
		w = widget if widget is not None else self
		while w is not None and not any(x is w for x in seen):
			seen.append(w)
			binds = getattr(w, "_binds", None)
			# Stubs (the main frame and friends) answer everything with an inert value;
			# only real windows carry a handler list.
			if isinstance(binds, list):
				for binder, source, bid, handler in list(binds):
					if binder is not event:
						continue
					# A handler bound with a source window answers only that window.
					if source is not w and source is not widget and source is not None and isinstance(source, Win):
						continue
					if id is not None and bid not in (-1, id) and source is not widget:
						continue
					out.append(handler)
				if not chain:
					# This window's own bindings only: a standard button never climbs.
					break
			w = getattr(w, "parent", None)
			# Stubs (the main frame and friends) answer .parent with a fresh inert value
			# every time; walking past the last real window would never end.
			if not isinstance(w, Win):
				break
		return out

	def GetParent(self):
		return self.parent

	def GetId(self):
		return self.Id

	def SetId(self, i):
		self.Id = i

	def _pushWinIfOpen(self):
		try:
			form = self._ownForm() if hasattr(self, "_ownForm") else None
			if form is not None and getattr(form, "_token", None) and not getattr(form, "_destroyed", False):
				form._push()
		except Exception:
			pass

	def Enable(self, enable=True):
		self._enabled = bool(enable)
		self._pushWinIfOpen()

	def Disable(self):
		self._enabled = False
		self._pushWinIfOpen()

	def IsEnabled(self):
		return getattr(self, "_enabled", True)

	def Show(self, show=True):
		self._shown = bool(show)
		self._pushWinIfOpen()
		return True

	def _sendLayoutUpdatedEvent(self, *a, **k):
		return None

	def Hide(self):
		self._shown = False
		self._pushWinIfOpen()
		return True

	def IsShown(self):
		return getattr(self, "_shown", True)

	def SetFocus(self):
		"""Asks the screen to move focus here. The form shows it on the next push (a results
		list that just filled in takes focus, so the reader says what is there)."""
		try:
			p = self.parent
			while p is not None and not hasattr(p, "_widgets"):
				p = getattr(p, "parent", None)
			if p is None and hasattr(self, "_widgets"):
				return
			if p is not None and self in p._widgets:
				p._pendingFocus = p._widgets.index(self)
				if getattr(p, "_token", None) and not getattr(p, "_destroyed", False):
					p._push()
		except Exception:
			pass

	def GetSizer(self):
		return getattr(self, "_sizer", None)

	def SetSizer(self, sizer, deleteOld=True):
		self._sizer = sizer

	def Layout(self):
		pass

	def Fit(self):
		pass

	def FitInside(self):
		pass

	def SetMinSize(self, size):
		pass

	def SetMaxSize(self, size):
		pass

	def SetSize(self, *args):
		pass

	def GetSize(self):
		return _Size(400, 300)

	def SetPosition(self, *args):
		pass

	def Centre(self, *args):
		pass

	Center = Centre

	def CentreOnScreen(self, *args):
		pass

	CenterOnScreen = CentreOnScreen

	def Refresh(self, *args):
		pass

	def Update(self):
		pass

	def SetToolTip(self, tip):
		self._tooltip = tip

	def GetToolTip(self):
		return getattr(self, "_tooltip", None)

	def SetLabel(self, label):
		self._label = label

	def GetLabel(self):
		return getattr(self, "_label", "")

	def SetWindowStyle(self, style):
		self.style = style

	def ShouldPreventAppExit(self):
		return False

	def MakeModal(self, modal=True):
		pass

	def __getattr__(self, name):
		# Internal names must stay missing so getattr(obj, "_x", default) keeps working;
		# everything else the dialogs poke at answers with a harmless zero.
		if name.startswith("_"):
			raise AttributeError(name)
		return _Any(0)

	def __bool__(self):
		return getattr(self, "_alive", True)


class Dialog(Win):
	"""A window that the Java side draws as a form."""

	def __init__(self, parent=None, id=-1, title="", style=0, size=None, name=""):
		super().__init__(parent, id, style, size, name)
		self.title = title
		self._returnCode = None
		self._modalEvent = None
		self._widgets = []  # ordered, flat: what the form shows
		self._dropTargets = {}   # widget -> FileDropTarget (a tap on the widget opens the picker)
		self._pendingDrop = None # the drop target waiting for a picked file
		self._stdButtons = None  # set only by CreateButtonSizer; otherwise derived from the widgets
		self._destroyed = False

	# -- widget recording

	def _dialog(self):
		return self

	def _addWidget(self, w):
		self._widgets.append(w)
		return w

	# -- buttons

	def CreateButtonSizer(self, flags):
		return ButtonSizer(self, flags)

	def CreateSeparatedButtonSizer(self, flags):
		return ButtonSizer(self, flags, separated=True)

	# -- showing

	def _layoutRows(self):
		"""Every widget's layout row, from the real sizer structure: a vertical sizer puts
		each item on its own row, a horizontal sizer keeps its items on one shared row, a
		grid sizer chunks its items by columns. Widgets added without the sizer get their
		own rows, in the order they were created."""
		rows = {}
		counter = [0]
		placed = set()

		def walk(sz, horizontal):
			grid = isinstance(sz, GridSizer) and sz.cols > 1
			perRow = sz.cols if grid else 1
			for idx, entry in enumerate(list(sz.items)):
				item = entry[0] if isinstance(entry, tuple) else entry
				if isinstance(item, str):  # a spacer takes a row of its own when stacked
					if not horizontal:
						counter[0] += 1
					continue
				if isinstance(item, Sizer):
					walk(item, item.orientation == HORIZONTAL)
					if not horizontal:
						counter[0] += 1
					continue
				if isinstance(item, Win):
					rows[id(item)] = counter[0] + (idx // perRow if grid else 0)
					placed.add(id(item))
					if not horizontal and not grid:
						counter[0] += 1
			if grid and horizontal:
				# a grid laid out horizontally still needs its row count accounted
				counter[0] += (len(sz.items) + perRow - 1) // perRow - 1

		root = getattr(self, "_sizer", None)
		if root is not None:
			walk(root, root.orientation == HORIZONTAL)
		for w in self._widgets:
			if id(w) not in placed:
				rows[id(w)] = counter[0]
				counter[0] += 1
		return rows

	def _tree(self):
		buttons = self._stdButtons
		if buttons is None:
			# Like real wx: only the buttons the add-on made. A dialog with no buttons of
			# its own still gets OK/Cancel, so a bare confirmation stays usable.
			buttons = ["ok", "cancel"] if not any(getattr(w, "_kind", lambda: "")() == "button" for w in self._widgets) else []
		rows = self._layoutRows()
		widgets = []
		for i, w in enumerate(self._widgets):
			s = w._spec(i)
			s["row"] = rows.get(id(w), i)
			# Empty container Panels (such as SettingsPanel itself) are not visible widgets.
			if isinstance(w, Panel) and not s.get("drop") and not (s.get("label") or "").strip():
				s["shown"] = False
				s["decorative"] = True
			widgets.append(s)
		# Merge a preceding StaticText label onto an unlabeled input/choice/slider control and
		# mark the duplicate StaticText decorative so screen reader users tap directly on the
		# interactive control (e.g. "select sound: default" button) instead of a dead label.
		_inputs = ("list", "choice", "combo", "text", "spin", "slider", "tree", "check_list", "listctrl")
		for i, s in enumerate(widgets):
			if s.get("t") in _inputs and not (s.get("label") or s.get("name") or "").strip():
				for j in range(i - 1, -1, -1):
					prev = widgets[j]
					if prev.get("t") == "label" and (prev.get("label") or "").strip():
						s["label"] = prev["label"].strip().rstrip(":").strip()
						prev["decorative"] = True
						break
					if prev.get("t") in _inputs or prev.get("t") == "button":
						break
		out = {
			"title": mnemonicOff(self.title or ""),
			"buttons": buttons,
			"widgets": widgets,
		}
		if getattr(self, "_isAlert", False):
			out["alert"] = True
			out["message"] = getattr(self, "_alertMessage", "")
		focus = getattr(self, "_pendingFocus", None)
		if focus is not None:
			out["focus"] = focus
			self._pendingFocus = None
		return out

	def Show(self, show=True):
		if self._destroyed:
			return False
		return _showForm(self)

	def ShowModal(self):
		if self._destroyed:
			return ID_CANCEL
		self._modalEvent = threading.Event()
		if not _showForm(self):
			# No screen reader to draw the form: never wait forever.
			return ID_CANCEL
		self._modalEvent.wait()
		code = self._returnCode
		return code if code is not None else ID_CANCEL

	def DestroyLater(self):
		self._destroyed = True
		if getattr(type(self), "_instance", None) is self:
			try:
				type(self)._instance = None
			except Exception:
				pass
		try:
			token = getattr(self, "_token", None)
			if token:
				from nvidiator import androidApi

				androidApi.closeForm(token)
				_dropForm(token)
		except Exception:
			pass
		# A message box opened over a dialog: when it closes, the dialog underneath
		# comes back to the screen.
		if not getattr(self, "_isAlert", False):
			try:
				_reshowTop(self)
			except Exception:
				pass
		# The modal run must wake even if the screen could not be told to close.
		if self._modalEvent is not None:
			self._modalEvent.set()

	# wx dialogs work as context managers (`with MyDialog(parent) as dlg:`), and add-ons
	# such as nav sounds open their donation dialog that way.
	def __enter__(self):
		return self

	def __exit__(self, *exc):
		self.DestroyLater()
		return False

	Destroy = DestroyLater

	def Close(self, force=False):
		# wx's Close: a close event runs so cleanup can happen, and then the dialog goes
		# away - always, whatever the handler did. A close button that can leave the
		# window open is a broken button.
		_ran, raised = self._fire(EVT_CLOSE, id=ID_CANCEL, evt=CommandEvent(ID_CANCEL, self))
		if not self._destroyed:
			self._standardClose(ID_CANCEL)
		if raised:
			self._speakCloseFailure()
		return True

	def Raise(self):
		return True

	def Center(self, direction=0x30):
		return True

	Centre = Center

	def InitDialog(self):
		try:
			self.TransferDataToWindow()
		except Exception:
			pass
		return True

	def SetEscapeId(self, i):
		return i

	def GetAffirmativeId(self):
		return ID_OK

	def SetTitle(self, title):
		self.title = title

	def GetTitle(self):
		return self.title

	def SetReturnCode(self, code):
		self._returnCode = code

	def GetReturnCode(self):
		return self._returnCode

	def IsModal(self):
		return self._modalEvent is not None

	# -- values and validation (NVDA dialogs call these on OK)

	def Validate(self):
		return True

	def TransferDataFromWindow(self):
		return True

	def TransferDataToWindow(self):
		return True

	# -- the action loop

	def _applyValues(self, values):
		for i, w in enumerate(self._widgets):
			if str(i) in values:
				try:
					w._setValue(values[str(i)])
				except Exception:
					pass

	def _push(self):
		from nvidiator import androidApi

		token = getattr(self, "_token", None)
		if token and not self._destroyed:
			androidApi.updateForm(json.dumps({"token": token, **self._tree()}))

	def _fire(self, event, widget=None, id=None, evt=None, chain=True):
		"""Runs the handlers bound to an event. Returns (ran, raised): "ran" is True when at
		least one handler ran, "raised" True when one of them raised - the caller closes the
		dialog on a raise, so a crashing handler can never leave a stuck window."""
		ran = False
		raised = False
		for handler in self._handlersFor(event, widget=widget, id=id, chain=chain):
			ran = True
			e = evt if evt is not None else CommandEvent(id if id is not None else -1, widget)
			try:
				handler(e)
			except Exception:
				import logHandler

				raised = True
				logHandler.log.error("dialog handler failed", exc_info=True)
		return ran, raised

	def _onAction(self, action):
		kind = action.get("kind")
		if kind == "value":
			i = int(action.get("i", -1))
			if 0 <= i < len(self._widgets):
				w = self._widgets[i]
				w._setValue(action.get("value"))
				binder = w._changeEvent()
				wid = w.Id if w.Id not in (-1, None) else -1
				if binder is not None:
					self._fire(binder, widget=w, id=wid, evt=CommandEvent(wid, w))
				# A tap on a list row is also its "open" on a touch screen (the double click
				# in wx), so a results list opens what was tapped.
				if getattr(w, "_kind", lambda: "")() == "list" and not isinstance(action.get("value"), list):
					if not self._destroyed:
						self._fire(_binder("EVT_LISTBOX_DCLICK"), widget=w, id=wid, evt=CommandEvent(wid, w))
			return
		self._applyValues(action.get("values") or {})
		if kind == "dismiss":
			# The back gesture: the screen is already gone; run the close handlers for
			# cleanup and close the dialog state, whatever they did.
			self._fire(EVT_CLOSE, id=ID_CANCEL, evt=CommandEvent(ID_CANCEL, self))
			if not self._destroyed:
				self._standardClose(ID_CANCEL)
			return
		if kind == "std":
			b = action.get("b")
			code = {"ok": ID_OK, "cancel": ID_CANCEL, "apply": ID_APPLY, "close": ID_CLOSE,
				"yes": ID_YES, "no": ID_NO, "help": ID_HELP}.get(b, ID_OK)
			if code in (ID_CANCEL, ID_CLOSE, ID_YES, ID_NO):
				# The close family: the dialog closes, always. A handler runs first (so
				# cleanup happens), but nothing it does - not even raising - can keep the
				# window open. That is the whole job of a close button.
				ran, raised = self._fire(EVT_BUTTON, id=code, evt=CommandEvent(code, self), chain=False)
				if not self._destroyed and self._returnCode is None:
					self._standardClose(code)
				if raised:
					self._speakCloseFailure()
			elif code == ID_OK:
				# OK: a dialog with no handler closes itself. A handler decides: it closes
				# by setting the return code (saving first), or keeps the dialog open
				# (failed validation - NVDA says why). A crashing handler can NOT hold the
				# dialog hostage: the dialog closes and the error is spoken.
				ran, raised = self._fire(EVT_BUTTON, id=code, evt=CommandEvent(code, self), chain=False)
				if raised:
					if not self._destroyed and self._returnCode is None:
						self._standardClose(ID_CANCEL)
					self._speakCloseFailure()
					return
				if not ran and not self._destroyed and self._returnCode is None:
					self._standardClose(code)
			else:  # apply and friends: the dialog stays open
				self._fire(EVT_BUTTON, id=code, evt=CommandEvent(code, self), chain=False)
				self._push()
			return
		if kind == "button":
			i = int(action.get("i", -1))
			w = self._widgets[i] if 0 <= i < len(self._widgets) else None
			bid = w.Id if w is not None and w.Id not in (-1, None) else i
			ran, raised = self._fire(EVT_BUTTON, widget=w, id=bid, evt=CommandEvent(bid, w or self))
			if raised and bid in (ID_OK, ID_CANCEL, ID_YES, ID_NO, ID_CLOSE):
				if not self._destroyed and self._returnCode is None:
					self._standardClose(ID_CANCEL)
				self._speakCloseFailure()
				return
			if self._destroyed or self._returnCode is not None:
				return
			if bid in (ID_CANCEL, ID_YES, ID_NO, ID_CLOSE):
				# A standard close-id button closes the dialog, always, like real wx.
				if not self._destroyed and self._returnCode is None:
					self._standardClose(bid)
				return
			if bid == ID_OK and not ran:
				self._standardClose(bid)
				return
			self._push()
		if kind == "tree":
			# A touch on a results row: the add-on decides what opening it means.
			raw = action.get("i")
			if raw is None:
				return
			i = int(raw)
			w = self._widgets[i] if 0 <= i < len(self._widgets) else None
			if w is not None and hasattr(w, "_activate"):
				try:
					item = int(action.get("item"))
				except (TypeError, ValueError):
					item = None
				if item is not None:
					w._activate(item)
			return
		if kind == "lv":
			raw = action.get("i")
			if raw is None:
				return
			i = int(raw)
			w = self._widgets[i] if 0 <= i < len(self._widgets) else None
			if w is not None and hasattr(w, "_activate"):
				w._activate(int(action.get("row", -1)))
			return
		if kind == "drop":
			# A drop area was tapped: hand over to Android's file picker; the picked
			# file comes back through filePicked to the bound OnDropFiles.
			raw = action.get("i")
			if raw is None:
				return
			i = int(raw)
			w = self._widgets[i] if 0 <= i < len(self._widgets) else None
			target = self._dropTargets.get(w)
			if target is not None and w is not None:
				self._pendingDrop = (w, target)
				from nvidiator import androidApi
				svc = androidApi._service
				if svc is not None and hasattr(svc, "pyPickFileForForm"):
					svc.pyPickFileForForm(self._token)
				self._fire(EVT_BUTTON, widget=w, id=w.Id, evt=CommandEvent(w.Id, w))
			return
		if kind == "enter":
			# The keyboard's search/send key on a text field (a search box that
			# runs on Enter behaves exactly as when the Search button is pressed).
			i = int(action.get("i", -1))
			w = self._widgets[i] if 0 <= i < len(self._widgets) else None
			if w is not None:
				w._setValue(action.get("value"))
				self._fire(EVT_TEXT_ENTER, widget=w, id=w.Id if w.Id not in (-1, None) else i,
					evt=CommandEvent(w.Id if w.Id not in (-1, None) else i, w))
				self._push()
			return

	def _speakCloseFailure(self):
		try:
			import ui

			ui.message("The dialog's own action failed, so it was closed")
		except Exception:
			pass

	def _standardClose(self, code):
		self.SetReturnCode(code)
		self.DestroyLater()

	def EndModal(self, code):
		"""Finish a modal run with this return code, as on Windows."""
		self.SetReturnCode(code)
		self.DestroyLater()
		return code


def wx_ID_CANCEL():
	return ID_CANCEL


# --- sizers -----------------------------------------------------------------------------------

class Sizer(Win):
	"""A real sizer: it records every item with the proportion, flags and border the
	add-on asked for, and the dialog's layout rows come from this structure, so the
	form shows the same grouping the add-on designed."""

	def __init__(self, orientation=VERTICAL):
		super().__init__(None)
		self.orientation = orientation
		self.items = []  # (item, proportion, flag, border); spacers are ("spacer", size)

	def Add(self, window, proportion=0, flag=0, border=0, userData=None, **kwargs):
		if window is not None and getattr(window, "__class__", None).__name__ == "ButtonHelper":
			window = getattr(window, "sizer", window)
		self.items.append((window, int(proportion), int(flag), int(border)))
		return True

	def AddSpacer(self, size):
		self.items.append(("spacer", int(size), 0, 0))
		return True

	def AddStretchSpacer(self, proportion=1):
		self.items.append(("spacer", int(proportion), 0, 0))
		return True

	def Insert(self, pos, window, proportion=0, flag=0, border=0, **kwargs):
		self.items.insert(pos, (window, int(proportion), int(flag), int(border)))
		return True

	def Remove(self, window):
		keep = []
		removed = False
		for entry in self.items:
			item = entry[0] if isinstance(entry, tuple) else entry
			if item is window and not removed:
				removed = True
				continue
			keep.append(entry)
		self.items = keep
		return removed

	def Clear(self, delete=True):
		self.items = []

	def GetItemCount(self):
		return len(self.items)

	def GetMinSize(self):
		return _Size(300, 200)

	def SetMinSize(self, size):
		pass

	def Layout(self):
		pass

	def Fit(self, window):
		pass

	def Detach(self, item):
		return self.Remove(item)

	def Show(self, item=True, show=True, recursive=False):
		"""sizer.Show(window, False) hides one item (or a whole nested sizer)."""
		if isinstance(item, bool):
			return True
		try:
			item.Show(show)
		except Exception:
			pass
		if isinstance(item, Sizer):
			for entry in item.items:
				w = entry[0]
				if w != "spacer":
					try:
						w.Show(show)
					except Exception:
						pass
		return True

	def Hide(self, item, recursive=False):
		return self.Show(item, False)

	def ShowItems(self, show):
		return True


class BoxSizer(Sizer):
	pass


class StaticBoxSizer(Sizer):
	def __init__(self, flag, parent=None, label=""):
		super().__init__(flag)
		self.label = label


class GridSizer(Sizer):
	def __init__(self, rows=0, cols=0, vgap=0, hgap=0, *args):
		if args:  # GridSizer(cols, vgap, hgap) form
			cols, vgap, hgap = rows, cols, vgap
			rows = 0
		super().__init__(HORIZONTAL)
		self.rows, self.cols = int(rows), int(cols)
		self.vgap, self.hgap = int(vgap), int(hgap)


class FlexGridSizer(GridSizer):
	def __init__(self, cols=0, vgap=0, hgap=0, *args):
		super().__init__(0, cols, vgap, hgap)

	def AddGrowableCol(self, col, proportion=1):
		pass

	def AddGrowableRow(self, row, proportion=1):
		pass


class StdDialogButtonSizer(Sizer):
	pass


class ButtonSizer(Sizer):
	"""Remembers which standard buttons the dialog asked for."""

	def __init__(self, dialog, flags, separated=False):
		super().__init__(HORIZONTAL)
		self.dialog = dialog
		self.flags = flags
		names = []
		if flags & NO:
			# wx.NO (0x8) only ever rides in a yes/no sizer: OK and YES share the same
			# bit in wxWidgets (0x2), so YES_NO alone would catch OK|CANCEL too.
			names = ["yes", "no"]
		else:
			if flags & OK:
				names.append("ok")
			if flags & APPLY:
				names.append("apply")
			if flags & CLOSE:
				names.append("close")
			if flags & CANCEL:
				names.append("cancel")
			if flags & HELP:
				names.append("help")
		if not names:
			names = ["ok", "cancel"]
		dialog._stdButtons = names


# --- controls ---------------------------------------------------------------------------------

def mnemonicOff(label):
	"""Strips wx's mnemonic ampersands the way real wx draws labels: "&&About" keeps one
	ampersand, "&About" becomes "About". Add-ons write Windows-style labels; the phone
	screen shows them clean."""
	if not label or not isinstance(label, str):
		return label
	if "&" not in label:
		return label
	return label.replace("&&", "\x00").replace("&", "").replace("\x00", "&")


class Control(Win):
	def __init__(self, parent, id=-1, pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, style, size, name)
		self._value = None
		self._label = ""
		if parent is not None and hasattr(parent, "_addWidget"):
			parent._addWidget(self)

	def _spec(self, i):
		form = self._ownForm() if hasattr(self, "_ownForm") else None
		drop = bool(form is not None and hasattr(form, "_dropTargets") and form._dropTargets.get(self))
		return {"i": i, "t": self._kind(), "label": mnemonicOff(self._label if self._label is not None else ""), "value": self._value if self._value is not None else "",
			"enabled": self.IsEnabled(), "shown": self.IsShown(), "drop": drop}

	def _kind(self):
		return "label"

	def _setValue(self, value):
		self._value = value

	def _ownForm(self):
		p = self.parent
		while p is not None and not hasattr(p, "_push"):
			p = getattr(p, "parent", None)
		return p

	def SetDropTarget(self, target):
		# On Android a drop is a tap: the tap opens the file manager, and the picked
		# file reaches the add-on's OnDropFiles as if it had been dropped.
		if target is not None:
			f = self._ownForm()
			if f is not None and hasattr(f, "_dropTargets"):
				if self not in f._widgets:
					f._widgets.append(self)
				target._bindWindow(f, self)

	def _changeEvent(self):
		return None

	# common explicit API
	def GetValue(self):
		return self._value

	def SetValue(self, v):
		self._value = v

	def GetLabel(self):
		return self._label

	def SetLabel(self, v):
		self._label = v

	# Real wxPython exposes these as properties; add-ons read `widget.Value` on save,
	# so each alias must be the property and NOT fall through to the lenient
	# attribute host, which would answer a falsy stand-in (silent data loss).
	@property
	def Value(self):
		return self.GetValue()

	@Value.setter
	def Value(self, v):
		self.SetValue(v)

	@property
	def Label(self):
		return self.GetLabel()

	@Label.setter
	def Label(self, v):
		self.SetLabel(v)

	@property
	def Enabled(self):
		return self.IsEnabled()

	@Enabled.setter
	def Enabled(self, v):
		self.Enable(bool(v))


class Panel(Control):
	"""A container. As a Control it also registers with its parent, so a panel (or a
	drop target nested in one) is a real, tappable widget on the form."""

	def __init__(self, parent, id=-1, pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, pos, size, style, name)
		self._widgets = []
		self._stdButtons = None

	def _dialog(self):
		p = self.parent
		while p is not None:
			if isinstance(p, Dialog):
				return p
			p = getattr(p, "parent", None)
		return None

	def _addWidget(self, w):
		self._widgets.append(w)
		d = self._dialog()
		if d is not None:
			d._addWidget(w)
		return w

	def Show(self, show=True):
		return True


class Frame(Dialog):
	"""A top-level window. On a phone it opens as a form, just as a dialog does, so an
	add-on that builds its window with wx.Frame is shown (it used to open nothing)."""

	def __init__(self, parent=None, id=-1, title="", pos=None, size=None, style=0, name=""):
		Dialog.__init__(self, parent, id, title, style, size, name)

	def CreateStatusBar(self, number=1, style=0, name=""):
		return _Any(0)

	def CreateToolBar(self, style=0, id=-1, name=""):
		return _Any(0)

	def Iconize(self, *a):
		pass

	def Maximize(self, *a):
		pass

	def Raise(self):
		pass

	def SetMenuBar(self, bar):
		self._menuBar = bar

	def GetMenuBar(self):
		return getattr(self, "_menuBar", None)

	def SetStatusText(self, *a, **k):
		pass



#: The main-loop pump: when an add-on runs a real wx App, CallAfter jobs are queued
#: here and MainLoop runs them until the loop is told to exit - the honest equivalent
#: of wx's event loop on a phone.
_mainLoopQueue = None
_mainLoopRunning = [False]


def CallAfter(func, *args, **kwargs):
	q = _mainLoopQueue
	if q is not None:
		q.put((func, args, kwargs))
		return
	t = threading.Timer(0.0, lambda: _quiet(func, *args, **kwargs))
	t.daemon = True
	t.start()


class App:
	def __init__(self, *args, **kwargs):
		self._exitOnFrameDelete = True

	def MainLoop(self):
		global _mainLoopQueue
		import queue

		_mainLoopQueue = queue.Queue()
		_mainLoopRunning[0] = True
		try:
			while _mainLoopRunning[0]:
				try:
					func, args, kwargs = _mainLoopQueue.get(timeout=0.25)
				except Exception:
					continue
				try:
					func(*args, **kwargs)
				except Exception:
					import logHandler

					logHandler.log.error("wx main loop job failed", exc_info=True)
		finally:
			_mainLoopRunning[0] = False
			_mainLoopQueue = None

	def ExitMainLoop(self):
		_mainLoopRunning[0] = False

	def SetTopWindow(self, w):
		pass

	def GetTopWindow(self):
		return None

	def ProcessPendingEvents(self):
		q = _mainLoopQueue
		if q is None:
			return
		while True:
			try:
				func, args, kwargs = q.get_nowait()
			except Exception:
				return
			try:
				func(*args, **kwargs)
			except Exception:
				pass


# --- controls ---------------------------------------------------------------------------------

class StaticText(Control):
	def __init__(self, parent, id=-1, label="", pos=None, size=None, style=0, name=""):
		if isinstance(pos, int) and not isinstance(pos, bool):
			pos, style = None, pos
		super().__init__(parent, id, pos, size, style, name)
		self._label = label
		self._value = label

	def _kind(self):
		return "label"

	def SetLabel(self, label):
		self._label = label
		self._value = label

	def GetLabel(self):
		return self._label


class TextCtrl(Control):
	def __init__(self, parent, id=-1, value="", pos=None, size=None, style=0, name=""):
		# Real wx order is pos, size, style. A caller that put a style number where the
		# position goes (the older order here) still works.
		if isinstance(pos, int) and not isinstance(pos, bool):
			pos, style = None, pos
		super().__init__(parent, id, pos, size, style, name)
		self._value = "" if value is None else str(value)
		self._label = ""
		self._multiline = bool(style & TE_MULTILINE)
		self._editable = not bool(style & TE_READONLY)
		self._readonly = bool(style & TE_READONLY)
		self._password = bool(style & TE_PASSWORD)

	def _kind(self):
		return "multiline" if self._multiline else "text"

	def _spec(self, i):
		s = super()._spec(i)
		if self._readonly:
			s["readonly"] = True
		if self._password:
			s["password"] = True
		return s

	def _changeEvent(self):
		return EVT_TEXT

	def GetValue(self):
		return self._value

	def SetValue(self, v):
		self._value = "" if v is None else str(v)

	ChangeValue = SetValue

	def GetText(self):
		return self._value

	def AppendText(self, text):
		self._value += str(text)

	def Clear(self):
		self._value = ""

	def GetLineText(self, line):
		try:
			return self._value.split("\n")[line]
		except Exception:
			return ""

	def GetNumberOfLines(self):
		return self._value.count("\n") + 1

	def SetEditable(self, editable=True):
		self._editable = bool(editable)
		self._readonly = not self._editable

	def IsEditable(self):
		return self._editable

	def SetReadOnly(self, ro=True):
		self._readonly = bool(ro)
		self._editable = not self._readonly

	def IsReadOnly(self):
		return self._readonly

	def SetInsertionPoint(self, pos):
		pass

	def GetInsertionPoint(self):
		return len(self._value)

	def SetMaxLength(self, n):
		pass

	def WriteText(self, text):
		self.AppendText(text)


class CheckBox(Control):
	def __init__(self, parent, id=-1, label="", style=0, pos=None, size=None, name=""):
		super().__init__(parent, id, pos, size, style, name)
		self._label = label
		self._value = False

	def _kind(self):
		return "check"

	def _changeEvent(self):
		return EVT_CHECKBOX

	def GetValue(self):
		return bool(self._value)

	def SetValue(self, v):
		self._value = bool(v)

	def IsChecked(self):
		return bool(self._value)


class ToggleButton(Control):
	"""A real push-toggle: two states, announced with which state it is in, EVT_TOGGLEBUTTON
	when the user flips it."""

	def __init__(self, parent, id=-1, label="", pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, pos, size, style, name)
		self._label = label
		self._value = False

	def _kind(self):
		return "toggle"

	def _changeEvent(self):
		return _binder("EVT_TOGGLEBUTTON")

	def GetValue(self):
		return bool(self._value)

	def SetValue(self, v):
		self._value = bool(v)

	def SetValue_(self, v):
		self.SetValue(v)

	GetValue_ = GetValue


class SpinCtrlDouble(Control):
	"""A real numeric spin for fractional values: +/- buttons step by incr, the value is
	a float, and EVT_SPINCTRLDOUBLE fires on a change."""

	def __init__(self, parent, id=-1, value="", pos=None, size=None, style=0, min=0.0,
			max=100.0, initial=0.0, inc=1.0, name=""):
		super().__init__(parent, id, pos, size, style, name)
		try:
			self._value = float(initial if initial else (value or 0.0))
		except Exception:
			self._value = 0.0
		self._min, self._max = float(min), float(max)
		try:
			self._inc = float(inc)
		except Exception:
			self._inc = 1.0
		self._decimals = 2
		self._label = ""

	def _kind(self):
		return "spin"

	def _changeEvent(self):
		return _binder("EVT_SPINCTRLDOUBLE")

	def _spec(self, i):
		s = super()._spec(i)
		s["value"] = self.GetValue()
		s["min"], s["max"] = self._min, self._max
		s["double"] = True
		s["decimals"] = self._decimals
		s["inc"] = self._inc
		return s

	def GetValue(self):
		return float(self._value)

	def GetMin(self):
		return self._min

	def GetMax(self):
		return self._max

	def GetIncrement(self):
		return self._inc

	def GetDigits(self):
		return self._decimals

	def SetDigits(self, n):
		self._decimals = int(n)

	def SetIncrement(self, v):
		self._inc = float(v)

	def SetRange(self, lo, hi):
		self._min, self._max = float(lo), float(hi)

	def SetValue(self, v):
		try:
			self._value = float(v)
		except Exception:
			pass

	def _setValue(self, value):
		try:
			self._value = float(value)
		except Exception:
			pass


class RadioButton(Control):
	def __init__(self, parent, id=-1, label="", style=0, pos=None, size=None, name=""):
		super().__init__(parent, id, pos, size, style, name)
		self._label = label
		self._value = False

	def _kind(self):
		return "radio"

	def _changeEvent(self):
		return EVT_CHECKBOX

	def GetValue(self):
		return bool(self._value)

	def SetValue(self, v):
		self._value = bool(v)

	def GetValue(self):  # noqa: F811 - wx uses the same name for both senses
		return bool(self._value)


class RadioBox(Control):
	"""A real radio box: the label sits above a group of radio buttons, one of them
	always selected, and the choice reaches the add-on through EVT_RADIOBOX."""

	def __init__(self, parent, id=-1, label="", choices=None, majorDimension=0, style=0,
			pos=None, size=None, name=""):
		super().__init__(parent, id, pos, size, style, name)
		self._label = label
		self._options = [str(c) for c in (choices or [])]
		self._value = 0

	def _kind(self):
		return "radiobox"

	def _changeEvent(self):
		return EVT_RADIOBOX

	def GetSelection(self):
		if not self._options:
			return -1
		try:
			i = int(self._value if self._value is not None else 0)
		except (TypeError, ValueError):
			return 0
		return i if 0 <= i < len(self._options) else 0

	def SetSelection(self, i):
		try:
			i = int(i)
		except (TypeError, ValueError):
			return
		if self._options and not 0 <= i < len(self._options):
			return
		self._value = i

	def GetStringSelection(self):
		try:
			return self._options[int(self._value or 0)]
		except Exception:
			return ""

	def SetStringSelection(self, text):
		try:
			self._value = self._options.index(str(text))
			return True
		except Exception:
			return False

	def GetString(self, i=None):
		i = self.GetSelection() if i is None else i
		try:
			return self._options[i]
		except Exception:
			return ""

	def GetCount(self):
		return len(self._options)

	def GetStrings(self):
		return list(self._options)

	def _setValue(self, value):
		if isinstance(value, int):
			if 0 <= value < len(self._options):
				self._value = value
			return
		try:
			self._value = self._options.index(str(value))
		except Exception:
			pass

	def _spec(self, i):
		s = super()._spec(i)
		s["options"] = list(self._options)
		return s


class _ItemList:
	"""wx's ItemContainer: the list-changing methods that Choice, ComboBox and ListBox share.
	2.2: ListBox had none of them, so Weather Report's results list (resultsList.Set(...))
	silently stayed empty - an unknown method was answered with an inert value."""

	def _resetSelection(self):
		if isinstance(self, ListBox):
			self._value = []
		elif isinstance(self, ComboBox):
			self._value = self._options[0] if self._options else ""
		else:
			self._value = 0 if self._options else -1

	def _pushIfOpen(self):
		try:
			form = self._ownForm() if hasattr(self, "_ownForm") else None
			if form is not None and getattr(form, "_token", None) and not getattr(form, "_destroyed", False):
				form._push()
		except Exception:
			pass

	def Set(self, items, clientData=None):
		self._options = [str(i) for i in (items or [])]
		self._data = list(clientData) if clientData else [None] * len(self._options)
		self._resetSelection()
		self._pushIfOpen()

	SetItems = Set
	SetChoices = Set

	def GetItems(self):
		return list(self._options)

	def Clear(self):
		self._options = []
		self._data = []
		self._resetSelection()
		self._pushIfOpen()

	def Append(self, item, clientData=None):
		if isinstance(item, (list, tuple)):
			for i in item:
				self.Append(i)
			return len(self._options) - 1
		was = list(self._options)
		self._options.append(str(item))
		if not hasattr(self, "_data") or len(self._data) != len(was):
			self._data = [None] * len(was)
		self._data.append(clientData)
		if not was and not isinstance(self, ListBox):
			self._resetSelection()
		self._pushIfOpen()
		return len(self._options) - 1

	def AppendItems(self, items):
		for i in items:
			self.Append(i)

	def Insert(self, item, pos, clientData=None):
		if isinstance(item, (list, tuple)):
			for k, i in enumerate(item):
				self.Insert(i, pos + k)
			return pos
		if not hasattr(self, "_data") or len(self._data) != len(self._options):
			self._data = [None] * len(self._options)
		pos = max(0, min(int(pos), len(self._options)))
		self._options.insert(pos, str(item))
		self._data.insert(pos, clientData)
		if isinstance(self, ListBox):
			self._value = [v + 1 if v >= pos else v for v in self._value]
		elif not isinstance(self, ComboBox) and self._value is not None and self._value >= pos and len(self._options) > 1:
			self._value += 1
		return pos

	def InsertItems(self, items, pos):
		self.Insert(list(items), pos)

	def Delete(self, n):
		n = int(n)
		if not 0 <= n < len(self._options):
			return
		del self._options[n]
		if hasattr(self, "_data") and n < len(self._data):
			del self._data[n]
		if isinstance(self, ListBox):
			self._value = [v - 1 if v > n else v for v in self._value if v != n]
		elif isinstance(self, ComboBox):
			pass
		else:
			self._value = min(int(self._value or 0), len(self._options) - 1) if self._options else -1

	def SetString(self, n, s):
		if 0 <= int(n) < len(self._options):
			self._options[int(n)] = str(s)

	def FindString(self, s, caseSensitive=False):
		for i, o in enumerate(self._options):
			if o == s or (not caseSensitive and o.lower() == str(s).lower()):
				return i
		return -1

	def GetClientData(self, n):
		try:
			return self._data[int(n)]
		except Exception:
			return None

	def SetClientData(self, n, data):
		if not hasattr(self, "_data") or len(self._data) != len(self._options):
			self._data = [None] * len(self._options)
		if 0 <= int(n) < len(self._data):
			self._data[int(n)] = data

	GetClientObject = GetClientData
	SetClientObject = SetClientData

	def IsEmpty(self):
		return not self._options


class Choice(_ItemList, Control):
	def __init__(self, parent, id=-1, choices=None, pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, pos, size, style, name)
		self._options = [str(c) for c in (choices or [])]
		self._value = 0 if self._options else -1
		self._label = ""

	def _kind(self):
		return "choice"

	def _changeEvent(self):
		return EVT_CHOICE

	def GetSelection(self):
		return int(self._value or 0)

	def SetSelection(self, i):
		self._value = int(i)
		self._pushIfOpen()

	def GetString(self, i=None):
		i = self.GetSelection() if i is None else i
		try:
			return self._options[i]
		except Exception:
			return ""

	def GetCount(self):
		return len(self._options)

	def GetStringSelection(self):
		# A phone list always has one row selected, so a choice with rows never answers an
		# empty text (an add-on saving "" for a theme name was the 2.1 "sound type not found"
		# error). A bad index falls back to the first row, and -1 never reads the last one.
		if not self._options:
			return ""
		try:
			i = int(self._value if self._value is not None else 0)
		except (TypeError, ValueError):
			i = 0
		if not 0 <= i < len(self._options):
			i = 0
		return self._options[i]

	def SetStringSelection(self, text):
		s = str(text)
		try:
			self._value = self._options.index(s)
			self._pushIfOpen()
			return True
		except Exception:
			low = s.casefold()
			for idx, opt in enumerate(self._options):
				if opt.casefold() == low:
					self._value = idx
					self._pushIfOpen()
					return True
			self._value = 0 if self._options else -1
			self._pushIfOpen()
			return False

	def _setValue(self, value):
		if isinstance(value, int) and not isinstance(value, bool):
			if 0 <= value < len(self._options):
				self._value = value
			return
		s = str(value)
		if s in self._options:
			self._value = self._options.index(s)
			return
		if s.isdigit():
			idx = int(s)
			if 0 <= idx < len(self._options):
				self._value = idx
			return
		low = s.casefold()
		for idx, opt in enumerate(self._options):
			if opt.casefold() == low:
				self._value = idx
				return

	def GetStrings(self):
		return list(self._options)

	def _spec(self, i):
		s = super()._spec(i)
		s["options"] = list(self._options)
		return s


class ComboBox(Choice):
	def __init__(self, parent, id=-1, value="", choices=None, pos=None, size=None, style=0,
			name=""):
		Choice.__init__(self, parent, id, choices, pos, size, style, name)
		self._value = value if value else (self._options[0] if self._options else "")
		self._editable = not bool(style & CB_READONLY)

	def _kind(self):
		return "combo"

	def _changeEvent(self):
		return EVT_COMBOBOX

	def GetValue(self):
		return self._value if self._value is not None else ""

	def SetValue(self, v):
		self._value = "" if v is None else str(v)

	def GetSelection(self):
		try:
			return self._options.index(self._value)
		except ValueError:
			return -1

	def SetSelection(self, i):
		try:
			self._value = self._options[i]
		except Exception:
			pass

	def _setValue(self, value):
		# the form sends either an index or the typed text
		if isinstance(value, int) or (isinstance(value, str) and value.isdigit()
				and self._options and not self._editable):
			try:
				self._value = self._options[int(value)]
				return
			except Exception:
				pass
		self._value = value

	def _spec(self, i):
		s = Control._spec(self, i)
		s["t"] = "combo"
		s["options"] = list(self._options)
		s["editable"] = self._editable
		s["value"] = self.GetValue()
		return s


class ListBox(_ItemList, Control):
	def __init__(self, parent, id=-1, choices=None, pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, pos, size, style, name)
		self._options = list(choices or [])
		self._value = []
		self._label = ""
		self._multi = bool(style & (LB_MULTIPLE | LB_EXTENDED))
		# 2.5: a single-choice list with rows starts on the first row, so add-ons that read the
		# selection straight away get a real value, not -1 or an empty text.
		if self._options and not self._multi and type(self).__name__ != "CheckListBox":
			self._value = [0]

	def _kind(self):
		return "list"

	def _changeEvent(self):
		return EVT_LISTBOX

	def GetSelection(self):
		if not self._value:
			return -1
		return self._value[0]

	def GetSelections(self):
		return list(self._value)

	def SetSelection(self, i, select=True):
		i = int(i)
		if select:
			if not getattr(self, "_multi", False):
				self._value = [i] if i >= 0 else []
			elif i not in self._value:
				self._value.append(i)
				self._value.sort()
		elif i in self._value:
			self._value.remove(i)
		self._pushIfOpen()

	def GetString(self, i=None):
		i = self.GetSelection() if i is None else i
		try:
			return self._options[i]
		except Exception:
			return ""

	def GetCount(self):
		return len(self._options)

	def GetStrings(self):
		return list(self._options)

	def GetStringSelection(self):
		return self.GetString()

	def SetStringSelection(self, text):
		i = self.FindString(text, True)
		if i < 0:
			return False
		self._value = [i]
		return True

	def _setValue(self, value):
		if isinstance(value, list):
			self._value = [int(v) for v in value]
		else:
			try:
				self._value = [int(value)]
			except Exception:
				self._value = []

	def _spec(self, i):
		s = super()._spec(i)
		s["options"] = list(self._options)
		s["multi"] = self._multi
		return s


class CheckListBox(ListBox):
	"""A list where every row has its own checkbox - wx.CheckListBox as a real multi-select
	list on screen, with the checked indexes coming back through EVT_CHECKLISTBOX."""

	def __init__(self, parent, id=-1, choices=None, pos=None, size=None, style=0, name=""):
		ListBox.__init__(self, parent, id, choices, pos, size, LB_MULTIPLE | (style & ~LB_SINGLE), name)

	def _kind(self):
		return "list"

	def _changeEvent(self):
		return _binder("EVT_CHECKLISTBOX")

	def IsChecked(self, i):
		return i in self._value

	def Check(self, i, check=True):
		self.SetSelection(i, bool(check))

	def GetCheckedItems(self):
		return tuple(sorted(i for i in self._value if 0 <= i < len(self._options)))

	def SetCheckedItems(self, items):
		self._value = [int(i) for i in items]

	def SetCheckedStrings(self, strings):
		self._value = [i for i, o in enumerate(self._options) if o in list(strings)]

	def GetCheckedStrings(self):
		return [self._options[i] for i in self._value if 0 <= i < len(self._options)]


class Button(Control):
	def __init__(self, parent, id=-1, label="", pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, pos, size, style, name)
		self._label = label
		self._value = None

	def _kind(self):
		return "button"

	def _changeEvent(self):
		return None


EVT_FILEPICKER_CHANGED = _binder("EVT_FILEPICKER_CHANGED")
EVT_DIRPICKER_CHANGED = _binder("EVT_DIRPICKER_CHANGED")
FLP_OPEN = 0x0400
FLP_SAVE = 0x0800
FLP_FILE_MUST_EXIST = 0x1000
FLP_CHANGE_DIR = 0x2000
FLP_USE_TEXTCTRL = 0x0002
FLP_DEFAULT_STYLE = FLP_OPEN | FLP_FILE_MUST_EXIST
DIRP_DIR_MUST_EXIST = 0x0008
DIRP_CHANGE_DIR = 0x0010
DIRP_USE_TEXTCTRL = 0x0002
DIRP_DEFAULT_STYLE = DIRP_DIR_MUST_EXIST
FileSelectorPromptStr = "Select a file"
DirSelectorPromptStr = "Select a folder"


class _PickerCtrl(Button):
	"""A file or folder picker as a button: tapping it opens the phone's real picker, then
	the chosen path is read with GetPath() and the picker event runs (as wx does)."""

	_picker = "file"

	def __init__(self, parent=None, id=-1, path="", message="", wildcard="", pos=None, size=None,
			style=0, validator=None, name="", **kwargs):
		super().__init__(parent, id, "", pos, size, style, name)
		self._path = path or ""
		self._message = message or (DirSelectorPromptStr if self._picker == "dir" else FileSelectorPromptStr)
		self._wildcard = wildcard
		self._refreshLabel()
		self.Bind(EVT_BUTTON, self._onPick)

	def _refreshLabel(self):
		import os

		shown = os.path.basename(self._path.rstrip("/")) if self._path else ""
		self._label = ("%s: %s" % (self._message, shown)) if shown else self._message

	def _onPick(self, event=None):
		dlg = DirDialog(None, self._message) if self._picker == "dir" else FileDialog(None, self._message)
		if dlg.ShowModal() == ID_OK and dlg.GetPath():
			self._path = dlg.GetPath()
			self._refreshLabel()
			ev = CommandEvent(self.Id, self)
			ev.GetPath = lambda: self._path
			ev.Path = self._path
			try:
				win = self
				while getattr(win, "parent", None) is not None:
					win = win.parent
				if hasattr(win, "_fire"):
					win._fire(EVT_DIRPICKER_CHANGED if self._picker == "dir" else EVT_FILEPICKER_CHANGED,
						widget=self, id=self.Id, evt=ev, chain=True)
			except Exception:
				pass

	def GetPath(self):
		return self._path

	def SetPath(self, path):
		self._path = path or ""
		self._refreshLabel()

	def GetTextCtrlValue(self):
		return self._path

	@property
	def Path(self):
		return self._path

	@Path.setter
	def Path(self, v):
		self.SetPath(v)


class FilePickerCtrl(_PickerCtrl):
	_picker = "file"


class DirPickerCtrl(_PickerCtrl):
	_picker = "dir"


class StaticBox(Control):
	def __init__(self, parent, id=-1, label="", pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, pos, size, style, name)
		self._label = label

	def _kind(self):
		return "group"


class StaticLine(Control):
	def __init__(self, parent, id=-1, size=None, style=0, name=""):
		super().__init__(parent, id, None, size, style, name)

	def _kind(self):
		return "divider"


class Slider(Control):
	def __init__(self, parent, id=-1, value=0, minValue=0, maxValue=100, pos=None, size=None,
			style=0, name=""):
		super().__init__(parent, id, pos, size, style, name)
		self._value = int(value)
		self._min, self._max = int(minValue), int(maxValue)
		self._label = ""

	def _kind(self):
		return "slider"

	def _changeEvent(self):
		return EVT_SLIDER

	def GetValue(self):
		return int(self._value)

	def SetValue(self, v):
		self._value = int(v)

	def GetMin(self):
		return self._min

	def GetMax(self):
		return self._max

	def _spec(self, i):
		s = super()._spec(i)
		s["min"], s["max"] = self._min, self._max
		return s


max_ = max
min_ = min


class SpinCtrl(Control):
	def __init__(self, parent, id=-1, value="", min=0, max=100, initial=0, pos=None, size=None,
			style=0, name=""):
		super().__init__(parent, id, pos, size, style, name)
		try:
			self._value = int(initial if initial else (value or 0))
		except Exception:
			self._value = 0
		self._min, self._max = int(min), int(max)
		self._value = max_(self._min, min_(self._value, self._max))
		self._label = ""

	def _kind(self):
		return "spin"

	def _changeEvent(self):
		return EVT_SPINCTRL

	def GetValue(self):
		return int(self._value)

	def SetValue(self, v):
		try:
			self._value = int(v)
		except Exception:
			pass

	def GetMin(self):
		return self._min

	def GetMax(self):
		return self._max

	def SetRange(self, lo, hi):
		self._min, self._max = int(lo), int(hi)

	def _spec(self, i):
		s = super()._spec(i)
		s["min"], s["max"] = self._min, self._max
		return s


class Gauge(Control):
	def __init__(self, parent, id=-1, range=100, pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, pos, size, style, name)
		self._value = 0
		self._max = int(range)
		self._label = ""

	def _kind(self):
		return "gauge"

	def SetValue(self, v):
		self._value = int(v)

	def GetValue(self):
		return int(self._value)

	def SetRange(self, r):
		self._max = int(r)

	def Pulse(self):
		pass

	def _spec(self, i):
		s = super()._spec(i)
		s["max"] = self._max
		return s


class Notebook(Control):
	def __init__(self, parent, id=-1, pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, pos, size, style, name)
		self._pages = []

	def AddPage(self, page, text, select=False, imageId=-1):
		self._pages.append((page, text))
		return True

	def RemovePage(self, n):
		try:
			del self._pages[n]
			return True
		except Exception:
			return False

	def GetPageCount(self):
		return len(self._pages)

	def GetPage(self, n):
		return self._pages[n][0]

	def ChangeSelection(self, n):
		pass

	def SetSelection(self, n):
		pass

	def GetSelection(self):
		return 0


class ListCtrl(Control):
	def __init__(self, parent, id=-1, pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, pos, size, style, name)
		self._columns = []
		self._rows = []
		self._value = -1   # selected row

	def _kind(self):
		return "lv"

	def _spec(self, i):
		rows = [" | ".join(col for col in row if col) for row in self._rows]
		return {"i": i, "t": "lv", "label": mnemonicOff(self._label),
			"options": rows, "value": self._value if -1 <= self._value < len(rows) else -1,
			"enabled": self.IsEnabled()}

	def InsertColumn(self, i, heading, width=-1, format=0):
		self._columns.insert(i, heading)
		return i

	def InsertItem(self, i, text):
		self._rows.insert(i, [text])
		self._listChanged()
		return i

	def SetItem(self, i, col, text, imageId=-1):
		while len(self._rows) <= i:
			self._rows.append([])
		row = self._rows[i]
		while len(row) <= col:
			row.append("")
		row[col] = text
		self._listChanged()
		return True

	def GetItem(self, i, col):
		class _I:
			def __init__(self, t):
				self.GetText = lambda: t
		try:
			return _I(self._rows[i][col])
		except Exception:
			return _I("")

	def GetItemCount(self):
		return len(self._rows)

	def GetColumnCount(self):
		return len(self._columns)

	def DeleteItem(self, i):
		try:
			del self._rows[i]
			if self._value >= len(self._rows):
				self._value = len(self._rows) - 1
			self._listChanged()
			return True
		except Exception:
			return False

	def DeleteAllItems(self):
		self._rows = []
		self._value = -1
		self._listChanged()
		return True

	def _listChanged(self):
		f = self._treeForm() if hasattr(self, "_treeForm") else None
		if f is None:
			p = self.parent
			while p is not None and not hasattr(p, "_push"):
				p = getattr(p, "parent", None)
			f = p
		if f is not None and getattr(f, "_token", None) and not f._destroyed:
			f._push()

	def GetFirstSelected(self):
		return self._value if 0 <= self._value < len(self._rows) else -1

	def GetNextSelected(self, start):
		return -1

	def Select(self, i, on=True):
		self._value = i if on else -1

	def SetItemImage(self, i, image):
		pass

	def SetColumnWidth(self, i, w):
		pass

	def AutoSizeColumn(self, i):
		pass

	def SortItems(self, fn):
		pass

	def _activate(self, row):
		"""A touch on a row: select it and run the add-on's handlers."""
		self._value = row
		p = self.parent
		while p is not None and not hasattr(p, "_push"):
			p = getattr(p, "parent", None)
		if p is not None:
			self._fire(EVT_LIST_ITEM_SELECTED, widget=self, id=self.Id,
				evt=CommandEvent(self.Id, self))
			self._fire(EVT_LIST_ITEM_ACTIVATED, widget=self, id=self.Id,
				evt=CommandEvent(self.Id, self))
			if not p._destroyed:
				p._push()


class TreeCtrl(Control):
	"""A real tree. Items live in Python, and every mutation pushes the visible
	rows to the screen, so a results tree fills in when a search finishes."""

	def __init__(self, parent, id=-1, pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, pos, size, style, name)
		self._treeItems = {}   # item id -> {"text", "parent", "children", "expanded"}
		self._treeNext = 1
		self._treeRoot = None
		self._treeSel = None

	def _treeForm(self):
		p = self.parent
		while p is not None and not hasattr(p, "_push"):
			p = getattr(p, "parent", None)
		return p

	def _treeChanged(self):
		f = self._treeForm()
		if f is not None and getattr(f, "_token", None) and not f._destroyed:
			f._push()

	def _treeRow(self, item, depth):
		info = self._treeItems.get(item)
		if info is None:
			return [], []
		rows, ids = [], []
		hidden = item == self._treeRoot and bool(self.style & TR_HIDE_ROOT)
		if not hidden:
			text = info["text"]
			if info["children"]:
				# Words, not symbols: a screen reader reads a triangle as a strange sign.
				text += ", expanded" if info["expanded"] else ", collapsed"
			rows.append("  " * depth + text)
			ids.append(item)
		if info["expanded"] or hidden:
			for child in info["children"]:
				subRows, subIds = self._treeRow(child, depth if hidden else depth + 1)
				rows.extend(subRows)
				ids.extend(subIds)
		return rows, ids

	def _spec(self, i):
		rows, ids = ([], [])
		if self._treeRoot is not None:
			rows, ids = self._treeRow(self._treeRoot, 0)
		return {"i": i, "t": "tree", "label": mnemonicOff(self._label),
			"options": rows, "ids": ids,
			"value": ids.index(self._treeSel) if self._treeSel in ids else -1,
			"enabled": self.IsEnabled()}

	def _kind(self):
		return "tree"

	def AddRoot(self, text):
		item = TreeItemId(self._treeNext)
		self._treeNext += 1
		# Like wx, the root is expanded: children added to it are visible straight
		# away (a results tree that starts with only "root" was exactly this).
		self._treeItems[item] = {"text": str(text), "parent": None, "children": [], "expanded": True}
		self._treeRoot = item
		return item

	def AppendItem(self, parent, text):
		if parent not in self._treeItems:
			parent = self._treeRoot
		item = TreeItemId(self._treeNext)
		self._treeNext += 1
		self._treeItems[item] = {"text": str(text), "parent": parent, "children": [], "expanded": True}
		self._treeItems[parent]["children"].append(item)
		self._treeChanged()
		return item

	def SetItemText(self, item, text):
		if item in self._treeItems:
			self._treeItems[item]["text"] = str(text)
			self._treeChanged()

	def GetItemText(self, item):
		info = self._treeItems.get(item)
		return info["text"] if info else ""

	def SetItemData(self, item, data):
		if item in self._treeItems:
			self._treeItems[item]["data"] = data

	def GetItemData(self, item):
		return self._treeItems.get(item, {}).get("data")

	def GetItemParent(self, item):
		return self._treeItems.get(item, {}).get("parent")

	def Expand(self, item):
		if item in self._treeItems:
			self._treeItems[item]["expanded"] = True
			self._treeChanged()

	def Collapse(self, item):
		if item in self._treeItems:
			self._treeItems[item]["expanded"] = False
			self._treeChanged()

	def IsExpanded(self, item):
		return self._treeItems.get(item, {}).get("expanded", False)

	def SelectItem(self, item):
		self._treeSel = item
		self._treeChanged()

	def EnsureVisible(self, item):
		pass

	def GetSelection(self):
		return self._treeSel if self._treeSel is not None else TreeItemId(-1)

	def GetRootItem(self):
		return self._treeRoot if self._treeRoot is not None else TreeItemId(-1)

	def UnselectAll(self):
		self._treeSel = None
		self._treeChanged()

	def Delete(self, item):
		info = self._treeItems.pop(item, None)
		if info is None:
			return
		for child in list(info["children"]):
			self.Delete(child)
		parent = info["parent"]
		if parent in self._treeItems and item in self._treeItems[parent]["children"]:
			self._treeItems[parent]["children"].remove(item)
		if self._treeRoot == item:
			self._treeRoot = None
		if self._treeSel == item:
			self._treeSel = None
		self._treeChanged()

	def DeleteChildren(self, item):
		info = self._treeItems.get(item)
		if info is None:
			return
		for child in list(info["children"]):
			self.Delete(child)
		info["children"] = []
		self._treeChanged()

	def GetChildren(self, item):
		return list(self._treeItems.get(item, {}).get("children", []))

	def ItemHasChildren(self, item):
		return bool(self._treeItems.get(item, {}).get("children"))

	def GetCount(self):
		return len(self._treeItems)

	def _activate(self, item):
		"""A touch on a row: select it and run the add-on's handlers."""
		item = TreeItemId(item)
		self._treeSel = item
		f = self._treeForm()
		if f is None:
			return
		f._fire(EVT_TREE_SEL_CHANGED, widget=self, id=self.Id,
			evt=TreeEvent(self.Id, self, item))
		f._fire(EVT_TREE_ITEM_ACTIVATED, widget=self, id=self.Id,
			evt=TreeEvent(self.Id, self, item))
		if not f._destroyed:
			f._push()


class HtmlWindow(Control):
	def __init__(self, parent, id=-1, pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, pos, size, style, name)

	def SetPage(self, html):
		self._value = html

	def LoadPage(self, url):
		self._value = url


class Font:
	def __init__(self, pointSize=10, family=SWISS, style=0, weight=90, underline=False,
			face="", encoding=0):
		self.pointSize = pointSize
		self.family = family
		self.style = style
		self.weight = weight

	def SetPointSize(self, n):
		self.pointSize = n

	def GetPointSize(self):
		return self.pointSize

	def SetWeight(self, w):
		self.weight = w

	def SetStyle(self, s):
		self.style = s

	def GetFamily(self):
		return self.family

	def GetStyle(self):
		return self.style

	def GetWeight(self):
		return self.weight

	def GetFaceName(self):
		return ""


class Colour:
	def __init__(self, r=0, g=0, b=0, a=255):
		self.r, self.g, self.b, self.a = r, g, b, a

	def Get(self):
		return (self.r, self.g, self.b)

	def Red(self):
		return self.r

	def Green(self):
		return self.g

	def Blue(self):
		return self.b

	def Alpha(self):
		return self.a

	def __repr__(self):
		return "Colour(%d, %d, %d)" % (self.r, self.g, self.b)


#: The named colours wx ships (wx.ColourDatabase names used by add-ons).
RED = Colour(255, 0, 0)
GREEN = Colour(0, 255, 0)
BLUE = Colour(0, 0, 255)
WHITE = Colour(255, 255, 255)
BLACK = Colour(0, 0, 0)
GREY = Colour(128, 128, 128)
YELLOW = Colour(255, 255, 0)
CYAN = Colour(0, 255, 255)
MAGENTA = Colour(255, 0, 255)


class Icon:
	def __init__(self, *args, **kwargs):
		pass


class Bitmap:
	def __init__(self, *args, **kwargs):
		pass

	def IsOk(self):
		return False


class Image:
	def __init__(self, *args, **kwargs):
		pass

	def IsOk(self):
		return False


# --- module level unknowns: harmless zeros that can be called ----------------------------------

_unknown = {}


def __getattr__(name):
	if name.startswith("EVT_"):
		return _binder(name)
	if name not in _unknown:
		_unknown[name] = _Any(0)
	return _unknown[name]


class FileDropTarget:
	"""wx's file-drop target, made real: on Android there is no drag, so the drop area
	is a tap target. A tap opens the file picker (the file manager the user knows), and
	the picked file is delivered to the add-on's OnDropFiles exactly as a drop would."""

	def __init__(self):
		self._dropForm = None
		self._dropWidget = None

	def OnDropFiles(self, x, y, filenames):
		return False

	def _bindWindow(self, form, widget):
		self._dropForm = form
		self._dropWidget = widget
		if form is not None:
			form._dropTargets[widget] = self

	def _dropped(self, paths):
		try:
			return self.OnDropFiles(0, 0, list(paths))
		except Exception:
			return False


class DirDropTarget(FileDropTarget):
	"""Same as the file target, but the picker lands on a directory."""


# --- real dialogs and helpers add-ons open every day -----------------------------------------


class Event:
	"""The base wx event: add-ons make one and post it to their own handlers."""

	def __init__(self, eventType=0, id=-1):
		self._type = eventType
		self.Id = id
		self._skipped = False
		self.eventObject = None

	def GetId(self):
		return self.Id

	def GetEventType(self):
		return self._type

	def GetEventObject(self):
		return self.eventObject

	def Skip(self, skip=True):
		self._skipped = bool(skip)

	def GetSkipped(self):
		return self._skipped


class Timer:
	"""A real wx.Timer: Start fires Notify on a background thread every so often until
	Stop. Add-ons' monitors (battery chimes and friends) run through this."""

	def __init__(self, owner=None, tid=-1):
		self.owner = owner
		self._timer = None
		self._interval = 0
		self._oneshot = False
		self._running = False
		self._binds = []

	def Bind(self, event, handler=None, source=None, **kwargs):
		"""wx.Timer's Bind: the handler runs every time the timer fires."""
		self._binds.append((event, handler))

	def Unbind(self, event, handler=None, **kwargs):
		self._binds = [b for b in self._binds if b[0] is not event or (handler is not None and b[1] is not handler)]

	def Start(self, milliseconds=1000, oneShot=False):
		import threading

		self.Stop()
		self._interval = max(int(milliseconds), 10)
		self._oneshot = bool(oneShot)
		self._running = True

		def _fire():
			if not self._running:
				return
			try:
				handled = False
				if self._binds:
					evt = Event(0, -1)
					for _event, handler in list(self._binds):
						if callable(handler):
							try:
								handler(evt)
								handled = True
							except Exception:
								pass
				if not handled:
					if self.owner is not None and hasattr(self.owner, "Notify"):
						self.owner.Notify()
					elif hasattr(self, "Notify"):
						self.Notify()
			except Exception:
				pass
			if self._running and not self._oneshot:
				self._timer = threading.Timer(self._interval / 1000.0, _fire)
				self._timer.daemon = True
				self._timer.start()
			elif self._oneshot:
				self._running = False

		self._timer = threading.Timer(self._interval / 1000.0, _fire)
		self._timer.daemon = True
		self._timer.start()

	def Stop(self):
		self._running = False
		if self._timer is not None:
			try:
				self._timer.cancel()
			except Exception:
				pass
			self._timer = None

	def IsRunning(self):
		return self._running

	def GetInterval(self):
		return self._interval

	def __enter__(self):
		return self

	def __exit__(self, *exc):
		self.Stop()
		return False


def Bell():
	"""wx's bell: NVDA's error tone."""
	import tones

	try:
		tones.beep(1200, 60)
	except Exception:
		pass


def FindWindowById(id, parent=None):
	"""The window with this id. Android widgets are Java-side, so None is the honest
	answer; callers already handle it."""
	return None


class MessageBoxResult:
	"""What wx.MessageBox answered; on Android the message is spoken, so OK is assumed."""
	OK = 5100


def MessageBox(message, caption="", style=0, parent=None, x=-1, y=-1, **kwargs):
	"""wx's message box as a real form: the text is spoken as it opens, then shown with
	the buttons the style asks for; the button's code is returned, as on Windows."""
	try:
		import ui

		text = (mnemonicOff(caption) + ": " if caption else "") + mnemonicOff(str(message))
		ui.message(text)
	except Exception:
		pass
	d = Dialog(title=mnemonicOff(caption or "Message"))
	d._isAlert = True
	d._alertMessage = mnemonicOff(str(message))
	StaticText(d, label=mnemonicOff(str(message)))
	buttons = []
	if (style & YES_NO) == YES_NO:
		buttons = ["yes", "no"]
		if style & CANCEL:
			buttons.append("cancel")
	elif style & OK and style & CANCEL:
		buttons = ["ok", "cancel"]
	elif style & CANCEL:
		buttons = ["cancel"]
	else:
		buttons = ["ok"]
	d._stdButtons = buttons
	rc = d.ShowModal()
	return rc if rc is not None else ID_OK


class MessageDialog:
	"""wx's MessageDialog as a real form: the message is on screen with the buttons the
	style asks for (Yes/No, OK/Cancel...), and the add-on gets the button that was tapped."""

	def __init__(self, parent=None, message="", caption="", style=0, **kwargs):
		self._message = message
		self._caption = caption
		self._style = style
		self._extended = ""
		self._okLabel = ""
		self._yesLabel = ""
		self._noLabel = ""
		self._dialog = None
		self._return = ID_OK

	def SetMessage(self, message):
		self._message = message

	def SetExtendedMessage(self, message):
		self._extended = message

	def SetCaption(self, caption):
		self._caption = caption

	def SetOKLabel(self, label):
		self._okLabel = label

	def SetYesNoLabels(self, yes="", no=""):
		self._yesLabel = yes
		self._noLabel = no

	def _buttons(self):
		if self._style & YES_NO:
			out = ["yes", "no"]
			if self._style & CANCEL:
				out.append("cancel")
			return out
		if self._style & OK and self._style & CANCEL:
			return ["ok", "cancel"]
		if self._style & CANCEL:
			return ["cancel"]
		return ["ok"]

	def ShowModal(self):
		try:
			import ui

			ui.message((mnemonicOff(self._caption) + ": " if self._caption else "") + mnemonicOff(str(self._message)))
		except Exception:
			pass
		d = Dialog(title=mnemonicOff(self._caption or ""))
		text = str(self._message)
		if self._extended:
			text = str(self._extended) + "\n" + text
		d._addWidget(StaticText(d, label=mnemonicOff(text)))
		d._stdButtons = self._buttons()
		self._dialog = d
		rc = d.ShowModal()
		self._dialog = None
		return rc if rc is not None else ID_OK

	def Show(self):
		return self.ShowModal()

	def Destroy(self):
		if self._dialog is not None:
			self._dialog.DestroyLater()
			self._dialog = None


class TextEntryDialog:
	"""wx's text entry dialog as a real form: the entry is editable on screen, OK brings
	back what was typed, Cancel answers ID_CANCEL and keeps the old value. Style bit
	TE_PASSWORD hides what is typed."""

	def __init__(self, parent=None, message="", caption="", defaultValue="", style=0, **kwargs):
		self._message = message
		self._caption = caption
		self._value = defaultValue
		self._style = style
		self._entry = None
		self._dialog = None

	def SetValue(self, value):
		self._value = value
		if self._entry is not None:
			self._entry.SetValue(value)

	def GetValue(self):
		if self._entry is not None:
			try:
				return self._entry.GetValue()
			except Exception:
				pass
		return self._value

	def ShowModal(self):
		try:
			import ui

			ui.message(mnemonicOff(str(self._message)) if self._message else (mnemonicOff(self._caption) if self._caption else ""))
		except Exception:
			pass
		d = Dialog(title=mnemonicOff(self._caption or ""))
		if self._message:
			d._addWidget(StaticText(d, label=mnemonicOff(str(self._message))))
		self._entry = TextCtrl(d, value=self._value, style=TE_PASSWORD if self._style & TE_PASSWORD else 0)
		d._stdButtons = ["ok", "cancel"]
		self._dialog = d
		rc = d.ShowModal()
		if rc == ID_OK:
			try:
				self._value = self._entry.GetValue()
			except Exception:
				pass
		self._entry = None
		self._dialog = None
		return rc if rc is not None else ID_OK

	def Destroy(self):
		if self._dialog is not None:
			self._dialog.DestroyLater()
			self._dialog = None


class ColourData:
	def __init__(self):
		self.colour = Colour(0, 0, 0)

	def GetColour(self):
		return self.colour

	def SetColour(self, c):
		self.colour = c


class ColourDialog:
	"""wx's colour dialog as a real form: three sliders (red, green, blue) and a live
	preview; OK answers the colour the sliders chose."""

	def __init__(self, parent=None, data=None):
		self._data = data if data is not None else ColourData()
		self._dialog = None

	def GetColourData(self):
		return self._data

	def SetColourData(self, d):
		self._data = d

	def GetColour(self):
		return self._data.GetColour()

	def ShowModal(self):
		col = self._data.GetColour()
		d = Dialog(title="Choose a colour")
		self._dialog = d
		red = Slider(d, value=max(0, min(255, col.Red())), maxValue=255)
		green = Slider(d, value=max(0, min(255, col.Green())), maxValue=255)
		blue = Slider(d, value=max(0, min(255, col.Blue())), maxValue=255)
		d._addWidget(StaticText(d, label="Red"))
		d._addWidget(red)
		d._addWidget(StaticText(d, label="Green"))
		d._addWidget(green)
		d._addWidget(StaticText(d, label="Blue"))
		d._addWidget(blue)
		d._stdButtons = ["ok", "cancel"]
		rc = d.ShowModal()
		self._dialog = None
		if rc == ID_OK:
			self._data.SetColour(Colour(red.GetValue(), green.GetValue(), blue.GetValue()))
			return ID_OK
		return rc if rc is not None else ID_CANCEL

	def Destroy(self):
		if self._dialog is not None:
			self._dialog.DestroyLater()
			self._dialog = None


def _waitPicker(event, seconds):
	"""Waits for Android's file or folder picker. 2.7: it sends a "still working" beat every
	second, because the watchdog treated a button press waiting more than about 24 seconds as a
	freeze and restarted Python - so a slow choice in the picker looked like "select sound does
	nothing". Returns True when the user chose (or cancelled), False on time out."""
	import time

	from nvidiator import androidApi

	end = time.monotonic() + seconds
	while time.monotonic() < end:
		if event.wait(timeout=1.0):
			return True
		androidApi.heartbeat()
	return False


class FileDialog:
	"""wx's file dialog, wired to Android's real file picker: ShowModal opens the picker
	and waits for the user's choice, and GetPath hands back what they picked."""

	_tokenCounter = [0]

	def __init__(self, parent=None, message="", defaultDir="", defaultFile="", wildcard="", style=0, **kwargs):
		self._message = message
		self._path = ""
		self._cancelled = False
		FileDialog._tokenCounter[0] += 1
		self._token = "filedlg%d" % FileDialog._tokenCounter[0]

	def ShowModal(self):
		"""Opens Android's file picker and waits (up to five minutes) for the choice."""
		import threading

		from nvidiator import androidApi

		done = threading.Event()
		bridge = None
		try:
			from nvidiator import bridge

			bridge._fileDialogResults[self._token] = done
			androidApi.pickFile(self._token, self._message)
		except Exception:
			return ID_CANCEL
		if not _waitPicker(done, 300):
			return ID_CANCEL
		try:
			self._path = bridge._fileDialogResults.pop("%s:path" % self._token, "")
		except Exception:
			self._path = ""
		self._cancelled = not self._path
		return ID_CANCEL if self._cancelled else ID_OK

	def GetPath(self):
		return self._path

	def __enter__(self):
		return self

	def __exit__(self, *exc):
		return False

	def GetPaths(self):
		return [self._path] if self._path else []

	def GetFilenames(self):
		import os

		return [os.path.basename(self._path)] if self._path else []

	def SetDirectory(self, d):
		pass

	def SetFilename(self, f):
		pass

	def SetPath(self, p):
		pass

	def SetWildcard(self, w):
		pass

	def SetMessage(self, m):
		self._message = m

	def GetDirectory(self):
		import os

		return os.path.dirname(self._path) if self._path else ""

	def GetFilename(self):
		import os

		return os.path.basename(self._path) if self._path else ""

	def Destroy(self):
		pass

	def __enter__(self):
		return self

	def __exit__(self, *exc):
		self.Destroy()
		return False

class DirDialog:
	"""wx's directory dialog, wired to Android's real directory picker (the same
	Storage Access Framework picker the file dialog uses). ShowModal opens the system
	picker and waits; GetPath hands back the picked folder's content URI, which is the
	address Android gives for it."""

	_tokenCounter = [0]

	def __init__(self, parent=None, message="", defaultPath="", style=0, **kwargs):
		self._message = message or "Choose a folder"
		self._path = str(defaultPath or "")
		DirDialog._tokenCounter[0] += 1
		self._token = "dirdlg%d" % DirDialog._tokenCounter[0]

	def ShowModal(self):
		import threading

		from nvidiator import androidApi

		done = threading.Event()
		bridge = None
		try:
			from nvidiator import bridge

			bridge._fileDialogResults[self._token] = done
			androidApi.pickDir(self._token, self._message)
		except Exception:
			return ID_CANCEL
		if not _waitPicker(done, 300):
			return ID_CANCEL
		try:
			self._path = bridge._fileDialogResults.pop("%s:path" % self._token, "")
		except Exception:
			self._path = ""
		return ID_OK if self._path else ID_CANCEL

	def GetPath(self):
		return self._path

	def GetPaths(self):
		return [self._path] if self._path else []

	def SetPath(self, p):
		self._path = str(p or "")

	def SetMessage(self, m):
		self._message = str(m or "")

	def Destroy(self):
		pass

	def __enter__(self):
		return self

	def __exit__(self, *exc):
		self.Destroy()
		return False

	def Destroy(self):
		pass

	def __enter__(self):
		return self

	def __exit__(self, *exc):
		return False


class ProgressDialog(Dialog):
	"""wx's progress dialog as a real form: the message, a progress bar the add-on
	updates, and working Cancel/Close buttons. Update(value, newmsg) moves the bar."""

	def __init__(self, title, message="", maximum=100, parent=None, style=1, **kwargs):
		super().__init__(parent=parent, title=title)
		self._maximum = int(maximum)
		self._message = message
		self._text = StaticText(self, label=mnemonicOff(message))
		self._addWidget(self._text)
		self._bar = Gauge(self, range=self._maximum)
		self._addWidget(self._bar)
		self._stdButtons = ["cancel"]
		self._cancelled = False

	def Update(self, value, newmsg="", **kwargs):
		self._bar.SetValue(int(value))
		if newmsg:
			self._message = str(newmsg)
			self._text.SetLabel(mnemonicOff(self._message))
			self._text._value = self._message
		self._push()
		return not self._cancelled

	def Pulse(self, newmsg=""):
		return self.Update(self._bar.GetValue() + 1, newmsg)

	def WasCancelled(self):
		return self._cancelled

	def Resume(self):
		self._cancelled = False

	def GetRange(self):
		return self._maximum

	def ShowModal(self):
		self.Bind(EVT_BUTTON, self._onCancel, id=ID_CANCEL)
		return super().ShowModal()

	def _onCancel(self, evt):
		self._cancelled = True

	def Show(self, show=True):
		self.Bind(EVT_BUTTON, self._onCancel, id=ID_CANCEL)
		return super().Show(show)


class TextDataObject:
	"""wx's clipboard data holder for plain text."""

	def __init__(self, text=""):
		self._text = str(text or "")

	def GetText(self):
		return self._text

	def SetText(self, t):
		self._text = str(t or "")


class Clipboard:
	"""wx's clipboard against the reader's real clipboard service: SetData copies,
	GetData reads back what is on the clipboard."""

	_the = None

	def __init__(self):
		pass

	@staticmethod
	def Get():
		if Clipboard._the is None:
			Clipboard._the = Clipboard()
		return Clipboard._the

	def Open(self):
		return True

	def Close(self):
		return True

	def IsOpened(self):
		return True

	def SetData(self, data):
		try:
			from nvidiator import androidApi

			androidApi.copyToClip(data.GetText())
			return True
		except Exception:
			return False

	def GetData(self, data):
		try:
			from nvidiator import androidApi

			text = androidApi.getClip()
			if isinstance(data, TextDataObject):
				data.SetText(text or "")
			return True
		except Exception:
			return False

	def IsSupported(self):
		return True

	def IsUsingPrimarySelection(self):
		return False

	def Flush(self):
		return True

	def AddData(self, data):
		return self.SetData(data)


def GetTextFromUser(message, caption="", value="", parent=None, **kwargs):
	"""wx's helper: opens a real entry dialog and returns what was typed, or None on Cancel."""
	d = TextEntryDialog(parent=parent, message=message, caption=caption, defaultValue=value)
	rc = d.ShowModal()
	if rc == ID_OK:
		return d.GetValue()
	return None


def GetPasswordFromUser(message, caption="", value="", parent=None, **kwargs):
	"""Like GetTextFromUser, but what is typed stays hidden on screen."""
	d = TextEntryDialog(parent=parent, message=message, caption=caption, defaultValue=value, style=TE_PASSWORD)
	rc = d.ShowModal()
	if rc == ID_OK:
		return d.GetValue()
	return None


def GetNumberFromUser(message, caption="", value=0, parent=None, min=0, max=100, **kwargs):
	"""wx's helper: a real numeric entry with +/- buttons; returns the number, or 0 on Cancel."""
	d = Dialog(title=mnemonicOff(caption or ""))
	if message:
		d._addWidget(StaticText(d, label=mnemonicOff(str(message))))
	spin = SpinCtrl(d, min=int(min), max=int(max), initial=int(value))
	d._addWidget(spin)
	d._stdButtons = ["ok", "cancel"]
	rc = d.ShowModal()
	if rc == ID_OK:
		return spin.GetValue()
	return 0


def GetSingleChoice(message, caption="", choices=None, parent=None, initial="", **kwargs):
	"""wx's helper: a real single-choice dialog; returns the chosen string, or None."""
	d = Dialog(title=mnemonicOff(caption or ""))
	if message:
		d._addWidget(StaticText(d, label=mnemonicOff(str(message))))
	box = ListBox(d, choices=[str(c) for c in (choices or [])])
	d._addWidget(box)
	d._stdButtons = ["ok", "cancel"]
	rc = d.ShowModal()
	if rc == ID_OK:
		return box.GetStringSelection()
	return None


def GetSingleChoiceIndex(message, caption="", choices=None, parent=None, initial=0, **kwargs):
	d = Dialog(title=mnemonicOff(caption or ""))
	if message:
		d._addWidget(StaticText(d, label=mnemonicOff(str(message))))
	box = ListBox(d, choices=[str(c) for c in (choices or [])])
	d._addWidget(box)
	d._stdButtons = ["ok", "cancel"]
	rc = d.ShowModal()
	if rc == ID_OK:
		return box.GetSelection()
	return -1



# ---------------------------------------------------------------------------------------
# Round two: pieces add-ons need for their dialogs - menus, scrolling panels, choice
# dialogs, the book controls, ids. Each is a real class with real behaviour, not a stand-in.
# ---------------------------------------------------------------------------------------

DefaultPosition = (-1, -1)
DefaultSize = (-1, -1)
NOT_FOUND = -1
ID_NONE = -3
ID_SEPARATOR = -2
ITEM_SEPARATOR = -1
ITEM_NORMAL = 0
ITEM_CHECK = 1
ITEM_RADIO = 2
ITEM_DROPDOWN = 3
CHOICEDLG_STYLE = 0x20000000 | 0x0040 | 0x0020
_idCounter = [20000]


def NewId():
	_idCounter[0] += 1
	return _idCounter[0]


def NewIdRef(count=1):
	if count == 1:
		return NewId()
	return [NewId() for _ in range(count)]


def RegisterId(i):
	return i


def PostEvent(handler, event):
	"""Hands an event to a window or handler the way wx's event queue would."""
	try:
		fn = getattr(handler, "ProcessEvent", None)
		if callable(fn):
			return fn(event)
		binder = getattr(event, "_type", None)
		for h in handler._handlersFor(binder, widget=None):
			h(event)
	except Exception:
		pass


class PyEvent(Event):
	pass


class KeyEvent(Event):
	def __init__(self, eventType=0):
		super().__init__(eventType)
		self._key = 0
		self._mods = 0

	def GetKeyCode(self):
		return self._key

	def GetModifiers(self):
		return self._mods

	def ControlDown(self):
		return bool(self._mods & 2)

	def ShiftDown(self):
		return bool(self._mods & 4)

	def AltDown(self):
		return bool(self._mods & 1)


class CloseEvent(Event):
	def __init__(self, eventType=0, id=0):
		super().__init__(eventType, id)
		self._veto = False

	def Veto(self, veto=True):
		self._veto = bool(veto)

	def GetVeto(self):
		return self._veto

	def CanVeto(self):
		return True


class Rect(tuple):
	def __new__(cls, x=0, y=0, width=0, height=0):
		return tuple.__new__(cls, (x, y, width, height))

	x = property(lambda s: s[0])
	y = property(lambda s: s[1])
	width = property(lambda s: s[2])
	height = property(lambda s: s[3])

	def GetX(self):
		return self[0]

	def GetY(self):
		return self[1]

	def GetWidth(self):
		return self[2]

	def GetHeight(self):
		return self[3]


class Window(Panel):
	"""wx.Window: a plain container."""


class ScrolledWindow(Panel):
	"""A panel that scrolls. A phone form already scrolls, so the scroll calls only record."""

	def SetScrollbars(self, *args, **kwargs):
		pass

	def SetScrollRate(self, *args, **kwargs):
		pass

	def FitInside(self):
		pass

	def Scroll(self, *args):
		pass

	def EnableScrolling(self, *args):
		pass

	def ShowScrollbars(self, *args):
		pass


class SplitterWindow(Panel):
	def __init__(self, parent, id=-1, pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, pos, size, style, name)
		self._panes = []

	def SplitVertically(self, a, b, sashPosition=0):
		self._panes = [a, b]
		return True

	SplitHorizontally = SplitVertically

	def Initialize(self, w):
		self._panes = [w]

	def SetMinimumPaneSize(self, n):
		pass

	def SetSashPosition(self, n, redraw=True):
		pass

	def SetSashGravity(self, g):
		pass

	def Unsplit(self, toRemove=None):
		return True

	def IsSplit(self):
		return len(self._panes) > 1


class _Book(Notebook):
	"""Choicebook, Listbook, Toolbook, Simplebook: one page at a time, like a notebook."""

	def AddPage(self, page, text="", select=False, imageId=-1):
		return Notebook.AddPage(self, page, text, select, imageId)

	def InsertPage(self, n, page, text="", select=False, imageId=-1):
		self._pages.insert(n, (page, text))
		return True

	def GetPageText(self, n):
		return self._pages[n][1]

	def SetPageText(self, n, text):
		self._pages[n] = (self._pages[n][0], text)

	def DeleteAllPages(self):
		self._pages = []
		return True

	def DeletePage(self, n):
		return self.RemovePage(n)

	def AssignImageList(self, il):
		pass

	def SetImageList(self, il):
		pass

	def GetCurrentPage(self):
		return self._pages[0][0] if self._pages else None


Simplebook = Choicebook = Listbook = Toolbook = Treebook = _Book
Notebook.GetPageText = _Book.GetPageText
Notebook.SetPageText = _Book.SetPageText
Notebook.InsertPage = _Book.InsertPage
Notebook.DeleteAllPages = _Book.DeleteAllPages
Notebook.DeletePage = _Book.DeletePage
Notebook.GetCurrentPage = _Book.GetCurrentPage
Notebook.AssignImageList = _Book.AssignImageList
Notebook.SetImageList = _Book.SetImageList


class SearchCtrl(TextCtrl):
	def ShowSearchButton(self, show):
		pass

	def ShowCancelButton(self, show):
		pass

	def SetDescriptiveText(self, text):
		pass


class HyperlinkCtrl(Button):
	"""A link: tapping opens the address, and EVT_HYPERLINK handlers run first."""

	def __init__(self, parent, id=-1, label="", url="", pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, label or url, pos, size, style, name)
		self._url = url
		Win.Bind(self, EVT_BUTTON, self._openLink, source=self)

	def _openLink(self, evt=None):
		handlers = self._handlersFor(_binder("EVT_HYPERLINK"), widget=self)
		for h in handlers:
			h(evt)
		if not handlers and self._url:
			try:
				from nvidiator import androidApi

				androidApi.openUrl(self._url)
			except Exception:
				pass

	def GetURL(self):
		return self._url

	def SetURL(self, url):
		self._url = url

	def GetVisited(self):
		return False

	def SetVisited(self, v=True):
		pass


class StaticBitmap(StaticText):
	"""A picture holder. Nothing is drawn; it keeps the bitmap for GetBitmap."""

	def __init__(self, parent, id=-1, bitmap=None, pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, "", pos, size, style, name)
		self._bitmap = bitmap

	def SetBitmap(self, b):
		self._bitmap = b

	def GetBitmap(self):
		return self._bitmap


class MenuItem:
	"""One menu entry. A handler bound to it runs when the entry is chosen."""

	def __init__(self, parentMenu=None, id=-1, text="", helpString="", kind=0, subMenu=None):
		self.menu = parentMenu
		if id in (None, -1):
			id = NewId()
		self.Id = id
		self._text = str(text)
		self._help = helpString
		self.kind = kind
		self.subMenu = subMenu
		self._enabled = True
		self._checked = False
		self._handler = None

	def GetId(self):
		return self.Id

	def GetItemLabel(self):
		return self._text

	GetLabel = GetItemLabel
	GetText = GetItemLabel

	def GetItemLabelText(self):
		return mnemonicOff(self._text.split("\t")[0])

	def SetItemLabel(self, t):
		self._text = str(t)

	SetText = SetItemLabel
	SetLabel = SetItemLabel

	def GetHelp(self):
		return self._help

	def SetHelp(self, h):
		self._help = h

	def Enable(self, enable=True):
		self._enabled = bool(enable)

	def IsEnabled(self):
		return self._enabled

	def Check(self, check=True):
		self._checked = bool(check)

	def IsChecked(self):
		return self._checked

	def IsCheckable(self):
		return self.kind in (ITEM_CHECK, ITEM_RADIO)

	def IsSeparator(self):
		return self.kind == ITEM_SEPARATOR

	def IsSubMenu(self):
		return self.subMenu is not None

	def GetSubMenu(self):
		return self.subMenu

	def GetMenu(self):
		return self.menu

	def SetSubMenu(self, m):
		self.subMenu = m

	def SetBitmap(self, b):
		pass


class Menu:
	"""A menu: it records entries; the add-on's Tools entries become rows in Nvidiator's
	NVDA menu. Bind attaches a handler to an entry."""

	def __init__(self, title="", style=0):
		self._title = title
		self.items = []
		self._binds = []

	def _make(self, args, kwargs, kind):
		item = None
		id = kwargs.get("id", -1)
		text = kwargs.get("text", kwargs.get("label", kwargs.get("item", "")))
		help_ = kwargs.get("helpString", kwargs.get("help", ""))
		strings = []
		for a in args:
			if isinstance(a, MenuItem):
				item = a
			elif isinstance(a, bool):
				continue
			elif isinstance(a, int) and not strings:
				id = a
			elif isinstance(a, str):
				strings.append(a)
			elif isinstance(a, Menu):
				kwargs["subMenu"] = a
		if isinstance(text, MenuItem):
			item, text = text, ""
		if strings:
			text = strings[0]
			if len(strings) > 1:
				help_ = strings[1]
		if item is None:
			item = MenuItem(self, id, text, help_, kwargs.get("kind", kind))
		item.menu = self
		return item

	def Append(self, *args, **kwargs):
		item = self._make(args, kwargs, ITEM_NORMAL)
		self.items.append(item)
		return item

	AppendItem = Append

	def AppendCheckItem(self, *args, **kwargs):
		kwargs.setdefault("kind", ITEM_CHECK)
		return self.Append(*args, **kwargs)

	def AppendRadioItem(self, *args, **kwargs):
		kwargs.setdefault("kind", ITEM_RADIO)
		return self.Append(*args, **kwargs)

	def AppendSeparator(self):
		item = MenuItem(self, ID_SEPARATOR, "", "", ITEM_SEPARATOR)
		self.items.append(item)
		return item

	def AppendSubMenu(self, submenu, text, help=""):
		item = MenuItem(self, -1, text, help, ITEM_NORMAL, submenu)
		self.items.append(item)
		return item

	def Insert(self, pos, *args, **kwargs):
		item = self._make(args, kwargs, ITEM_NORMAL)
		self.items.insert(max(0, int(pos)), item)
		return item

	def InsertItem(self, pos, item):
		self.items.insert(pos, item)
		return item

	def InsertSeparator(self, pos):
		item = MenuItem(self, ID_SEPARATOR, "", "", ITEM_SEPARATOR)
		self.items.insert(pos, item)
		return item

	def InsertSubMenu(self, pos, id, text, submenu, help=""):
		item = MenuItem(self, id, text, help, ITEM_NORMAL, submenu)
		self.items.insert(pos, item)
		return item

	def Prepend(self, *args, **kwargs):
		return self.Insert(0, *args, **kwargs)

	def PrependSeparator(self):
		return self.InsertSeparator(0)

	def _find(self, ident):
		for it in self.items:
			if it is ident or (isinstance(ident, int) and it.Id == ident):
				return it
			if it.subMenu is not None:
				r = it.subMenu._find(ident)
				if r is not None:
					return r
		return None

	def FindItemById(self, i):
		return self._find(i)

	def FindItem(self, label):
		for it in self.items:
			if it._text == label or it.GetItemLabelText() == label:
				return it.Id
		return -1

	def GetMenuItems(self):
		return list(self.items)

	def GetMenuItemCount(self):
		return len(self.items)

	def GetTitle(self):
		return self._title

	def SetTitle(self, t):
		self._title = t

	def Remove(self, item):
		it = self._find(item)
		if it is None:
			return None
		for m in [self] + [x.subMenu for x in self.items if x.subMenu is not None]:
			if it in m.items:
				m.items.remove(it)
		return it

	Delete = Remove
	DestroyItem = Remove
	RemoveItem = Remove

	def Destroy(self):
		pass

	def Enable(self, id, enable):
		it = self._find(id)
		if it is not None:
			it.Enable(enable)

	def Check(self, id, check):
		it = self._find(id)
		if it is not None:
			it.Check(check)

	def IsChecked(self, id):
		it = self._find(id)
		return bool(it and it.IsChecked())

	def Bind(self, event, handler, source=None, id=-1, id2=-1, **kwargs):
		target = None
		if isinstance(source, MenuItem):
			target = source
		elif id not in (-1, None):
			target = self._find(id)
		elif isinstance(source, int):
			target = self._find(source)
		if target is not None:
			target._handler = handler
		else:
			self._binds.append((event, handler))

	def Unbind(self, event, source=None, id=-1, **kwargs):
		target = source if isinstance(source, MenuItem) else self._find(id)
		if target is not None:
			target._handler = None

	def GetParent(self):
		return None


class MenuBar:
	def __init__(self, style=0):
		self.menus = []

	def Append(self, menu, title):
		self.menus.append((menu, title))
		return True

	def GetMenuCount(self):
		return len(self.menus)

	def GetMenu(self, i):
		return self.menus[i][0]

	def Insert(self, pos, menu, title):
		self.menus.insert(pos, (menu, title))
		return True

	def Remove(self, pos):
		return self.menus.pop(pos)[0]


def _chooserDialog(multi):
	class _Chooser:
		def __init__(self, parent=None, message="", caption="", choices=None, *args, **kwargs):
			self._message = message
			self._caption = caption
			self._choices = [str(c) for c in (choices or [])]
			self._sel = -1
			self._sels = []
			self._string = ""

		def SetSelection(self, n):
			self._sel = int(n)
			self._sels = [int(n)]

		def SetSelections(self, sels):
			self._sels = [int(x) for x in sels]

		def GetSelection(self):
			return self._sel

		def GetSelections(self):
			return list(self._sels)

		def GetStringSelection(self):
			return self._string

		def ShowModal(self):
			try:
				import ui

				ui.message(mnemonicOff(str(self._message or self._caption)))
			except Exception:
				pass
			d = Dialog(title=mnemonicOff(self._caption or ""))
			if self._message:
				d._addWidget(StaticText(d, label=mnemonicOff(str(self._message))))
			style = (LB_MULTIPLE | LB_EXTENDED) if multi else LB_SINGLE
			box = ListBox(d, choices=list(self._choices), style=style)
			if self._sels:
				box._value = list(self._sels)
			d._stdButtons = ["ok", "cancel"]
			rc = d.ShowModal()
			if rc == ID_OK:
				sels = list(box.GetSelections())
				self._sels = sels
				self._sel = sels[0] if sels else -1
				self._string = self._choices[self._sel] if 0 <= self._sel < len(self._choices) else ""
			return rc if rc is not None else ID_CANCEL

		def Destroy(self):
			pass

		def Show(self, show=True):
			return self.ShowModal()

		def GetValue(self):
			return self._sel

	return _Chooser


SingleChoiceDialog = _chooserDialog(False)
MultiChoiceDialog = _chooserDialog(True)


def GetSingleChoice(message, caption, choices, parent=None, *args, **kwargs):
	d = SingleChoiceDialog(parent, message, caption, choices)
	if d.ShowModal() == ID_OK:
		return d.GetStringSelection()
	return ""


def GetSingleChoiceIndex(message, caption, choices, parent=None, *args, **kwargs):
	d = SingleChoiceDialog(parent, message, caption, choices)
	return d.GetSelection() if d.ShowModal() == ID_OK else -1


def GetMultipleChoices(message, caption, choices, parent=None, *args, **kwargs):
	d = MultiChoiceDialog(parent, message, caption, choices)
	return d.GetSelections() if d.ShowModal() == ID_OK else []


class GridBagSizer(FlexGridSizer):
	"""Items with a (row, column) position: they are laid out row by row in that order."""

	def __init__(self, vgap=0, hgap=0):
		FlexGridSizer.__init__(self, 0, vgap, hgap)
		self._cells = []

	def Add(self, item, pos=(0, 0), span=(1, 1), flag=0, border=0, userData=None, **kwargs):
		try:
			r, c = int(pos[0]), int(pos[1])
		except Exception:
			r, c = len(self._cells), 0
		self._cells.append((r, c, item, int(flag), int(border)))
		self._cells.sort(key=lambda t: (t[0], t[1]))
		self.items = [(i, 0, f, b) for (_r, _c, i, f, b) in self._cells]
		try:
			self.cols = max(self.cols, max(cc for _r, cc, *_x in self._cells) + 1)
		except Exception:
			pass
		return True

	def AddGrowableCol(self, col, proportion=0):
		pass

	def AddGrowableRow(self, row, proportion=0):
		pass


class _TheClipboard:
	"""wx.TheClipboard: same calls as wx.Clipboard."""

	def __getattr__(self, name):
		if name.startswith("__"):
			raise AttributeError(name)
		return getattr(Clipboard.Get(), name)


TheClipboard = _TheClipboard()


# More constants and classes that dialogs name.
CENTER = CENTRE = 0x0300
LC_NO_HEADER = 0x0400
LC_VIRTUAL = 0x0200
RB_GROUP = 0x0004
SL_HORIZONTAL = 0x0004


class ListView(ListCtrl):
	"""wx.ListView: a list control with selection helpers."""

	def Select(self, n, on=True):
		try:
			self.SetItemState(n, 4 if on else 0, 4)
		except Exception:
			pass

	def Focus(self, n):
		try:
			self.EnsureVisible(n)
		except Exception:
			pass

	def GetFirstSelected(self):
		return self.GetFirstSelectedItem() if hasattr(self, "GetFirstSelectedItem") else -1

	def GetFocusedItem(self):
		return self.GetFirstSelected()


class Accessible:
	"""wx.Accessible: the accessibility hooks of a control. Android's own accessibility
	reads the form, so this only keeps the add-on's subclass defining."""

	def __init__(self, win=None):
		self._win = win

	def GetWindow(self):
		return self._win


class StyledTextCtrl(TextCtrl):
	"""wx.stc.StyledTextCtrl as a multi-line text box."""

	def __init__(self, parent, id=-1, pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, "", pos, size, style | TE_MULTILINE, name)

	def GetText(self):
		return self.GetValue()

	def SetText(self, t):
		self.SetValue(t)

	def GetLength(self):
		return len(self.GetValue())

	def GetTextLength(self):
		return len(self.GetValue())

	def SetReadOnly(self, ro):
		self.SetEditable(not ro)

	def StyleSetFont(self, *a):
		pass

	def StyleSetSpec(self, *a):
		pass

	def SetMarginWidth(self, *a):
		pass

	def SetLexer(self, *a):
		pass

	def SetWrapMode(self, *a):
		pass

	def SetUseTabs(self, *a):
		pass

	def SetTabWidth(self, *a):
		pass

	def EmptyUndoBuffer(self):
		pass

	def SetSavePoint(self):
		pass


def FileSelector(message="Select a file", default_path="", default_filename="", default_extension="",
		wildcard="", flags=0, parent=None, x=-1, y=-1):
	"""Opens the phone's file picker and answers the chosen path ("" when cancelled)."""
	d = FileDialog(parent, message)
	return d.GetPath() if d.ShowModal() == ID_OK else ""


def DirSelector(message="Select a folder", defaultPath="", style=0, pos=None, parent=None):
	d = DirDialog(parent, message)
	return d.GetPath() if d.ShowModal() == ID_OK else ""


# v3.0: siplib.wrappertype and EvtHandler on SIPABCMeta so add-ons mixing wx + ABC / NVDA
# metaclasses never hit metaclass conflicts.
class EvtHandler(Win):
	pass


class _SipLib:
	wrappertype = SIPABCMeta


siplib = _SipLib()


class DateTime:
	"""Real wx.DateTime backed by Python datetime, so dayOfTheWeek and date add-ons work."""

	def __init__(self, day=None, month=None, year=None, hour=0, minute=0, second=0, millisec=0):
		import datetime as _dt
		if year is not None and month is not None and day is not None:
			# wx.DateTime months are 0-based (0=Jan..11=Dec)
			m = int(month) + 1 if 0 <= int(month) <= 11 else max(1, min(12, int(month)))
			self._dt = _dt.datetime(int(year), m, max(1, min(31, int(day))), int(hour), int(minute), int(second), int(millisec) * 1000)
		else:
			self._dt = _dt.datetime.now()

	@classmethod
	def Now(cls):
		return cls()

	@classmethod
	def Today(cls):
		import datetime as _dt
		obj = cls()
		t = _dt.date.today()
		obj._dt = _dt.datetime(t.year, t.month, t.day)
		return obj

	@classmethod
	def FromDMY(cls, day, month, year):
		return cls(day=day, month=month, year=year)

	@classmethod
	def FromYMD(cls, year, month, day):
		return cls(day=day, month=month, year=year)

	@classmethod
	def parse(cls, text):
		import datetime as _dt, re as _re
		s = str(text or "").strip()
		if not s:
			return cls.Today()
		for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%d/%m/%Y", "%m/%d/%Y", "%d-%m-%Y", "%d.%m.%Y", "%Y.%m.%d"):
			try:
				d = _dt.datetime.strptime(s, fmt)
				obj = cls()
				obj._dt = d
				return obj
			except ValueError:
				pass
		m = _re.match(r"^(\d{1,4})[/\.\-](\d{1,2})[/\.\-](\d{1,4})$", s)
		if m:
			a, b, c = int(m.group(1)), int(m.group(2)), int(m.group(3))
			try:
				d = _dt.datetime(a, b, c) if a > 31 else _dt.datetime(c, b, a)
				obj = cls()
				obj._dt = d
				return obj
			except ValueError:
				pass
		return cls.Today()

	def Format(self, fmt="%c"):
		f = str(fmt or "%c")
		days_full = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
		days_abbr = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
		if f == "%A":
			return days_full[self._dt.weekday()]
		if f == "%a":
			return days_abbr[self._dt.weekday()]
		if f == "%w":
			return str((self._dt.weekday() + 1) % 7)
		try:
			out = self._dt.strftime(f)
		except Exception:
			out = self._dt.isoformat()
		return out

	def FormatISODate(self):
		return self._dt.strftime("%Y-%m-%d")

	def FormatISOTime(self):
		return self._dt.strftime("%H:%M:%S")

	def FormatDate(self):
		return self.FormatISODate()

	def FormatTime(self):
		return self.FormatISOTime()

	def GetYear(self):
		return self._dt.year

	def GetMonth(self):
		return self._dt.month - 1

	def GetDay(self):
		return self._dt.day

	def GetWeekDay(self):
		# wx.DateTime: 0=Sunday .. 6=Saturday
		return (self._dt.weekday() + 1) % 7

	def IsValid(self):
		return True

	def __str__(self):
		return self.FormatISODate()


# --- Expanded wx widgets & standard dialogs (v3.5) --------------------------------------------

EVT_COLLAPSIBLEPANE_CHANGED = _binder("EVT_COLLAPSIBLEPANE_CHANGED")
EVT_SPIN = _binder("EVT_SPIN")
EVT_SPIN_UP = _binder("EVT_SPIN_UP")
EVT_SPIN_DOWN = _binder("EVT_SPIN_DOWN")
CP_DEFAULT_STYLE = 0x0001
CP_NO_TLW_RESIZE = 0x0002


class CollapsiblePane(Panel):
	"""Real wx.CollapsiblePane: toggleable section with GetPane(), Collapse(), Expand()."""

	def __init__(self, parent, id=-1, label="", pos=None, size=None, style=CP_DEFAULT_STYLE, name=""):
		super().__init__(parent, id, pos, size, style, name)
		self._label = label
		self._collapsed = True
		self._pane = Panel(self)

	def GetPane(self):
		return self._pane

	def Collapse(self, collapse=True):
		self._collapsed = bool(collapse)
		self._pane.Show(not self._collapsed)

	def Expand(self):
		self.Collapse(False)

	def IsCollapsed(self):
		return self._collapsed

	def IsExpanded(self):
		return not self._collapsed


class SpinButton(SpinCtrl):
	"""wx.SpinButton backed by real SpinCtrl."""


class BitmapButton(Button):
	"""wx.BitmapButton backed by real Button."""

	def __init__(self, parent, id=-1, bitmap=None, pos=None, size=None, style=0, name=""):
		super().__init__(parent, id, label=name or "Button", pos=pos, size=size, style=style, name=name)
		self._bitmap = bitmap


class StatusBar(StaticText):
	"""wx.StatusBar with real SetStatusText/GetStatusText."""

	def __init__(self, parent, id=-1, style=0, name="statusBar"):
		super().__init__(parent, id, label="", style=style, name=name)
		self._fields = [""]

	def SetFieldsCount(self, number=1, widths=None):
		self._fields = [""] * max(1, int(number))

	def SetStatusText(self, text, i=0):
		idx = max(0, int(i))
		while len(self._fields) <= idx:
			self._fields.append("")
		self._fields[idx] = str(text or "")
		self.SetLabel(" | ".join(f for f in self._fields if f))

	def GetStatusText(self, i=0):
		idx = max(0, int(i))
		return self._fields[idx] if idx < len(self._fields) else ""


class ToolBar(Panel):
	"""wx.ToolBar storing real toolbar buttons."""

	def AddTool(self, toolId, label, bitmap=None, shortHelp="", kind=0):
		btn = Button(self, id=toolId, label=label or shortHelp or "Tool")
		return btn

	def Realize(self):
		return True


class StandardPaths:
	"""Real wx.StandardPaths backed by Android app/config/temp directories."""

	@classmethod
	def Get(cls):
		return cls()

	def GetUserConfigDir(self):
		try:
			import NVDAState
			return NVDAState.WritePaths.configDir
		except Exception:
			import os
			return os.path.expanduser("~")

	def GetUserDataDir(self):
		return self.GetUserConfigDir()

	def GetUserLocalDataDir(self):
		return self.GetUserConfigDir()

	def GetDocumentsDir(self):
		return self.GetUserConfigDir()

	def GetTempDir(self):
		import tempfile
		return tempfile.gettempdir()

	def GetExecutablePath(self):
		import sys
		return sys.executable or ""


class SingleChoiceDialog(Dialog):
	"""Real wx.SingleChoiceDialog backed by Dialog + ListBox."""

	def __init__(self, parent, message, caption, choices, clientData=None, style=OK | CANCEL):
		super().__init__(parent, title=caption)
		sizer = BoxSizer(VERTICAL)
		if message:
			sizer.Add(StaticText(self, label=message))
		self._lb = ListBox(self, choices=list(choices or []))
		sizer.Add(self._lb)
		self.CreateButtonSizer(style)
		self.SetSizer(sizer)
		self._clientData = list(clientData) if clientData else None

	def SetSelection(self, sel):
		self._lb.SetSelection(sel)

	def GetSelection(self):
		return self._lb.GetSelection()

	def GetStringSelection(self):
		return self._lb.GetStringSelection()

	def GetSelectionClientData(self):
		idx = self.GetSelection()
		if self._clientData and 0 <= idx < len(self._clientData):
			return self._clientData[idx]
		return None


class MultiChoiceDialog(Dialog):
	"""Real wx.MultiChoiceDialog backed by Dialog + CheckListBox."""

	def __init__(self, parent, message, caption, choices, style=OK | CANCEL):
		super().__init__(parent, title=caption)
		sizer = BoxSizer(VERTICAL)
		if message:
			sizer.Add(StaticText(self, label=message))
		self._lb = CheckListBox(self, choices=list(choices or []))
		sizer.Add(self._lb)
		self.CreateButtonSizer(style)
		self.SetSizer(sizer)

	def SetSelections(self, selections):
		self._lb.SetCheckedItems(selections)

	def GetSelections(self):
		return list(self._lb.GetCheckedItems())


class PasswordEntryDialog(TextEntryDialog):
	"""Real wx.PasswordEntryDialog with masked text input."""

	def __init__(self, parent, message, caption="Enter password", value="", style=OK | CANCEL):
		super().__init__(parent, message, caption, value, style=style | TE_PASSWORD)


class NumberEntryDialog(Dialog):
	"""Real wx.NumberEntryDialog backed by Dialog + SpinCtrl."""

	def __init__(self, parent, message, prompt, caption, value, min, max):
		super().__init__(parent, title=caption)
		sizer = BoxSizer(VERTICAL)
		if message:
			sizer.Add(StaticText(self, label=message))
		if prompt:
			sizer.Add(StaticText(self, label=prompt))
		self._spin = SpinCtrl(self, min=int(min), max=int(max), initial=int(value))
		sizer.Add(self._spin)
		self.CreateButtonSizer(OK | CANCEL)
		self.SetSizer(sizer)

	def GetValue(self):
		return self._spin.GetValue()

# v5.0: Expose wx.adv, DatePickerCtrl, and GenericDatePickerCtrl on wx directly so Day of the Week
# never falls back to a Stub returning 0.
try:
	from . import adv  # noqa: E402, F401
	DatePickerCtrl = adv.DatePickerCtrl
	GenericDatePickerCtrl = adv.DatePickerCtrl
except Exception:
	pass
