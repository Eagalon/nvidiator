#!/usr/bin/env python3
"""Builds the add-ons Nvidiator ships inside the APK (currently the YouTube ad skipper).

	run python3 tools/make_default_addons.py

Writes src/main/assets/addons/<name>.nvda-addon - a normal .nvda-addon zip that
addonHandler.installBundle reads. Run it after changing any default add-on's source.
"""
import os
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "src", "main", "assets", "addons")

MANIFEST = """\
name = youtubeSkip
summary = Skips YouTube ads automatically
author = Nvidiator
version = 1.0.0
description = Presses Skip on a YouTube ad as soon as the Skip button appears, and does nothing when there is none. Toggle it with NVDA+shift+y, or run Toggle from the Add-ons screen, or give it a touch gesture in Input Gestures.
"""

PLUGIN = '''\
# YouTube ad skipper: watches for the Skip button and clicks it the moment it is visible.
# Part of Nvidiator Android, an unofficial port of NVDA to Android, and licensed under the GNU
# General Public License version 2 or later, like the rest of Nvidiator's own code. NVDA's add-on
# manifest has no field for a licence, so it is stated here, inside the package.
import threading
import time

import addonHandler
import autoClick
import globalPluginHandler
import ui
from scriptHandler import script

addonHandler.initTranslation()

#: What YouTube's ad skip button says (English and Hindi). Only ad wording - never the
#: page's own "skip navigation" link, which is always there.
SKIP_TEXTS = ["skip", "skip ad", "skip ads", "skip video",
	"स्किप", "स्किप ऐड", "विज्ञापन छोड़ें"]
YOUTUBE = "com.google.android.youtube"


class GlobalPlugin(globalPluginHandler.GlobalPlugin):
	def __init__(self):
		super().__init__()
		self.enabled = True
		self._stop = False
		self._thread = threading.Thread(target=self._loop, daemon=True)
		self._thread.start()

	def _loop(self):
		"""Clicks Skip whenever it shows up; stays quiet when it does not."""
		while not self._stop:
			time.sleep(1.2)
			if not self.enabled:
				continue
			try:
				autoClick.findAndClick(SKIP_TEXTS, package=YOUTUBE)
			except Exception:
				pass

	@script(description=_("Skip YouTube ads automatically"), gesture="kb:NVDA+shift+y")
	def script_toggleSkipAds(self, gesture):
		self.enabled = not self.enabled
		ui.message(_("YouTube ad skip: %s") % (_("on") if self.enabled else _("off")))

	def terminate(self):
		self._stop = True
'''


def build():
	os.makedirs(ASSETS, exist_ok=True)
	out = os.path.join(ASSETS, "youtubeSkip.nvda-addon")
	with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
		z.writestr("manifest.ini", MANIFEST)
		z.writestr("globalPlugins/youtubeSkip/__init__.py", PLUGIN)
	print("wrote", out, os.path.getsize(out), "bytes")


if __name__ == "__main__":
	build()
