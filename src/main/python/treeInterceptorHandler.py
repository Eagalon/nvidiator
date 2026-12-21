# Nvidiator Android: NVDA's tree interceptor layer, for real. A tree interceptor takes
# over navigation inside one document-like view; add-ons subclass TreeInterceptor to
# provide their own. The handler decides which interceptor serves the focus, creates and
# destroys them as the focus moves, and routes script execution into the active one.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Covered by the GNU General Public License, version 2.

import baseObject
import api
import scriptHandler


class TreeInterceptor(baseObject.ScriptableObject):
	"""Base class for document interceptors. Subclasses override shouldAcceptFocus and
	(optionally) events, and provide scripts for their own commands."""

	#: Set to False in a subclass that should never be cached.
	shouldCache = True

	def __init__(self, obj=None):
		super().__init__()
		self.rootNVDAObject = obj

	def terminate(self):
		"""Called when the interceptor goes away: clear any timers here."""
		pass

	def shouldAcceptFocus(self, focusableObj):
		"""Whether this interceptor wants to handle focus on this object."""
		return True

	def getScript(self, gesture):
		"""Scripts come from this object first, then the focused object's module chain."""
		return super().getScript(gesture)

	def __eq__(self, other):
		return isinstance(other, TreeInterceptor) and type(self) is type(other) and (
			self.rootNVDAObject is other.rootNVDAObject)

	def __hash__(self):
		return hash((type(self), id(self.rootNVDAObject)))


class DocumentTreeInterceptor(TreeInterceptor):
	"""The base class for interceptors that take over a whole document view (browse
	mode and friends subclass this). On Android a document is rendered by the app's
	own view, so there is nothing to render here; what this class provides is the
	lifecycle contract NVDA and add-ons expect: prepare() is called once before the
	interceptor is used, isReady flips when that is done, and events for the root
	object arrive through the normal event routing."""

	#: True once prepare() has completed; callers must wait for this.
	shouldCache = True
	containsCaret = False

	def __init__(self, obj=None):
		super().__init__(obj)
		self._isReady = False
		self._prepareDone = False

	@staticmethod
	def shouldPrepare(obj):
		"""Whether prepare() should run for this root object. Real document
		interceptors override this to sniff the object type."""
		return True

	def prepare(self):
		"""Puts the interceptor into a ready state. The default does the bookkeeping
		and nothing more, which is honest on Android: there is no off-screen buffer."""
		pass

	def _ready(self):
		"""Runs prepare() exactly once and records readiness."""
		if self._prepareDone:
			return
		self._prepareDone = True
		try:
			self.prepare()
			self._isReady = True
		except Exception:
			self._isReady = False

	@property
	def isReady(self):
		if not self._prepareDone:
			self._ready()
		return self._isReady


class _Handler:
	"""The interceptor handler: at most one interceptor is active for the focus."""

	def __init__(self):
		self._interceptor = None
		self._creatorModule = None

	def reset(self):
		"""Drops the active interceptor (the focus left its document)."""
		if self._interceptor is not None:
			try:
				self._interceptor.terminate()
			except Exception:
				pass
			self._interceptor = None

	def findExisting(self, obj):
		"""The interceptor already serving this object's document, if any."""
		return self._interceptor

	def shouldCreate(self, obj):
		"""True when an add-on declares an interceptor for this object, the way NVDA
		add-ons do: either the object carries a treeInterceptorClass attribute, or its
		appModule implements shouldCreateTreeInterceptor(obj) returning a subclass."""
		if obj is None:
			return False
		cls = getattr(obj, "treeInterceptorClass", None)
		if isinstance(cls, type) and issubclass(cls, TreeInterceptor):
			self._creatorModule = cls
			return True
		appModule = getattr(obj, "appModule", None)
		if appModule is not None and hasattr(appModule, "shouldCreateTreeInterceptor"):
			try:
				cls = appModule.shouldCreateTreeInterceptor(obj)
				if isinstance(cls, type) and issubclass(cls, TreeInterceptor):
					self._creatorModule = cls
					return True
			except Exception:
				return False
		return False

	def update(self, obj):
		"""Called on focus changes: creates, keeps or drops the interceptor."""
		if self._interceptor is not None:
			try:
				if self._interceptor.shouldAcceptFocus(obj):
					return self._interceptor
			except Exception:
				pass
			self.reset()
		if obj is None:
			return None
		if self.shouldCreate(obj):
			try:
				self._interceptor = self._creatorModule(obj)
			except Exception:
				self._interceptor = None
				return None
		return self._interceptor

	@property
	def activeInterceptor(self):
		return self._interceptor


handler = _Handler()


def getTreeInterceptor(obj):
	"""The tree interceptor currently serving this object, or None."""
	return handler.findExisting(obj)


def clearTreeInterceptor(obj=None):
	handler.reset()


# Extension points add-ons subscribe to (browse mode turning on and off). The reader has no
# browse mode, so they are never notified; subscribing and unsubscribing just work.
try:
	from extensionPoints import Action as _Action

	post_browseModeStateChange = _Action()
	post_browseModeStateChange.__doc__ = "Notified when browse mode state changes."
except Exception:  # pragma: no cover
	post_browseModeStateChange = None
