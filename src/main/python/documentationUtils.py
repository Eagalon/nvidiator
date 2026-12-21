# Nvidiator Android: NVDA's documentation resolver, for real. It finds an add-on's own
# readme/user guide so Help buttons can show the add-on's actual documentation.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.
# Covered by the GNU General Public License, version 2.

import os


def _addonPackage(callerDepth=1):
	"""The add-on package the caller belongs to, or None for core code."""
	import sys

	# sys._getframe, not inspect.stack(): inspect.stack() reads the source file of every frame's
	# module and fails on stand-in modules (2.7: it stopped Training Keyboard Commands).
	try:
		modname = sys._getframe(callerDepth).f_globals.get("__name__", "")
	except ValueError:
		return None
	modname = str(modname)
	if not modname.startswith("globalPlugins.") and not modname.startswith("addonModules."):
		return None
	parts = modname.split(".")
	if len(parts) < 2:
		return None
	try:
		mod = __import__(parts[0] + "." + parts[1], fromlist=["__file__"])
		return os.path.dirname(os.path.abspath(getattr(mod, "__file__", "")))
	except Exception:
		return None


def getDocFilePath(name, addon=None):
	"""The full path of a documentation file: an add-on's doc/<lang>/<name>, its readme,
	or the bundled NVDA user guide for core names. Returns None when the file really
	does not exist - callers show their own message then."""
	if not name:
		return None
	name = str(name)
	try:
		import languageHandler

		lang = languageHandler.getLanguage()
	except Exception:
		lang = "en"
	if addon is not None:
		try:
			base = os.path.dirname(os.path.abspath(getattr(addon, "__file__", "") or ""))
		except Exception:
			base = None
	else:
		base = _addonPackage(callerDepth=2)
	candidates = []
	if base:
		docdir = os.path.join(base, "doc")
		try:
			langs = sorted(os.listdir(docdir)) if os.path.isdir(docdir) else []
		except Exception:
			langs = []
		for ln in [lang] + [x for x in langs if x != lang]:
			candidates.append(os.path.join(docdir, ln, name))
		for ln in [lang] + [x for x in langs if x != lang]:
			cands2 = [os.path.join(docdir, ln, n2) for n2 in (name, "readme.md", "readme.html", "readme.txt")]
			candidates.extend(cands2)
		candidates.append(os.path.join(base, name))
	# Core documentation ships with the app: NVDA's user guide under the app assets.
	try:
		from nvidiator import androidApi

		root = getattr(androidApi, "_homeDir", None)
		if root:
			candidates.append(os.path.join(root, "documentation", name))
			candidates.append(os.path.join(root, name))
	except Exception:
		pass
	for cand in candidates:
		try:
			if cand and os.path.isfile(cand):
				return cand
		except Exception:
			continue
	return None
