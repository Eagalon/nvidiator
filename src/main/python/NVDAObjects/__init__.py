# Nvidiator Android: NVDA objects for add-ons. Each one describes an Android on-screen item with
# NVDA's own properties (role, states, name, value, description, positionInfo), built with the
# same role and state mapping Nvidiator speaks with. They are snapshots: they don't change.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
import baseObject

# NVDA's own NVDAObjects module exposes these at module level, and add-ons reach for them
# directly (Advanced Audio Themes reads NVDAObjects.controlTypes.OutputReason), so the
# imports must sit here, not only inside methods.
import controlTypes
import textInfos


class NVDAObject(baseObject.ScriptableObject):
	def __init__(self, role=None, states=None, name="", value=None, description="", windowClassName="",
			appName="", positionInfo=None, roleText=None, node=None, parent=None):
		super().__init__()
		self.role = role if role is not None else controlTypes.Role.UNKNOWN
		self.states = set(states or ())
		self.name = name or ""
		self.value = value
		self.description = description or ""
		self.windowClassName = windowClassName or ""
		self.positionInfo = positionInfo or {}
		self.roleText = roleText
		self.keyboardShortcut = ""
		self.location = (0, 0, 0, 0)
		self.isFocusable = True
		self.hasFocus = True
		self.processID = 0
		self.windowHandle = 0
		self.windowControlID = 0
		self.parent = parent
		self.treeInterceptor = None
		self._node = node
		import appModuleHandler

		self.appModule = appModuleHandler.AppModule(appName=appName)

	@property
	def roleTextOrName(self):
		return self.roleText or self.role.displayString

	def makeTextInfo(self, position=None):
		"""A TextInfo covering this object's text, as NVDA objects provide."""
		return NVDAObjectTextInfo(self, position)

	def doAction(self):
		"""The object's main action: a real click on the Android item (NVDA's doAction)."""
		return self.clickAction()

	def clickAction(self):
		node = getattr(self, "_node", None)
		if node is None:
			return False
		try:
			# ACTION_CLICK is 16; some nodes also answer performClick.
			return bool(node.performAction(16))
		except Exception:
			try:
				return bool(node.performClick())
			except Exception:
				return False

	def __repr__(self):
		return "<NVDAObject role=%s name=%r>" % (getattr(self.role, "name", self.role), self.name)

	@classmethod
	def fromNodeInfo(cls, n: dict, node=None):
		"""An NVDA object for a node as Nodes.toJson describes it."""
		from nvidiator import androidRoles

		props = androidRoles.propertiesForNode(n)
		pos = {}
		if props.get("positionInfo_indexInGroup"):
			pos["indexInGroup"] = props["positionInfo_indexInGroup"]
			pos["similarItemsInGroup"] = props.get("positionInfo_similarItemsInGroup", 0)
		if props.get("positionInfo_level"):
			pos["level"] = props["positionInfo_level"]
		clsOut = AndroidNVDAObject if node is not None else cls
		loc = None
		b = n.get("bounds")
		if isinstance(b, (list, tuple)) and len(b) == 4:
			try:
				from locationHelper import RectLTWH
				loc = RectLTWH(int(b[0]), int(b[1]), int(b[2]), int(b[3]))
			except Exception:
				loc = tuple(int(x) for x in b)
		obj = clsOut(
			role=props.get("role"),
			states=props.get("states"),
			name=props.get("name", ""),
			value=props.get("value"),
			description=props.get("description", ""),
			windowClassName=n.get("cls", ""),
			appName=n.get("pkg", ""),
			positionInfo=pos,
			roleText=props.get("roleText"),
			node=node,
		)
		if loc is not None:
			obj.location = loc
		return obj


# NVDA's Windows object classes, so add-ons that import them still load. Android items are never
# instances of these, so checks such as isinstance(obj, IAccessible) are simply False.
class Window(NVDAObject):
	pass


class AndroidNVDAObject(NVDAObject):
	"""An NVDA object wrapped around the real Android AccessibilityNodeInfo. NVDA attributes
	work first (treeInterceptor, role, name, states...); anything NVDA does not have falls
	through to the Java node's own methods, so obj.getText() keeps working too."""

	def __getattr__(self, name):
		if name.startswith("__"):
			raise AttributeError(name)
		node = object.__getattribute__(self, "_node")
		if node is not None:
			try:
				return getattr(node, name)
			except Exception:
				pass
		raise AttributeError(name)


class NVDAObjectTextInfo(textInfos.TextInfo):
	"""A TextInfo over an NVDA object's own text, the one add-ons ask for with
	obj.makeTextInfo(textInfos.POSITION_ALL)."""

	def __init__(self, obj, position=None):
		super().__init__(obj, position)
		self.position = position

# Expose NVDAObjects submodules on the package (NVDAObjects.behaviors, IAccessible, UIA, window)
# so add-ons that do `import NVDAObjects; NVDAObjects.behaviors.EditableText` work identically to NVDA.
from . import behaviors  # noqa: E402, F401
try:
	from . import IAccessible  # noqa: E402, F401
except Exception:
	pass
try:
	from . import UIA  # noqa: E402, F401
except Exception:
	pass
try:
	from . import window  # noqa: E402, F401
except Exception:
	pass
