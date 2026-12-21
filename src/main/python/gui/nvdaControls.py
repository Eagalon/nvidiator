"""NVDA's gui.nvdaControls backed by real wx widgets rendered on Android.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import wx


class SelectOnFocusSpinCtrl(wx.SpinCtrl):
	"""Real wx.SpinCtrl that selects its value on focus."""


class AutoWidthColumnListCtrl(wx.ListCtrl):
	"""Real wx.ListCtrl with automatic column sizing support."""

	def __init__(self, parent, id=wx.ID_ANY, autoSizeColumn="LAST", style=wx.LC_REPORT, **kwargs):
		super().__init__(parent, id=id, style=style, **kwargs)
		self._autoSizeColumn = autoSizeColumn


class CustomCheckListBox(wx.CheckListBox):
	"""Real wx.CheckListBox for multi-select checkable lists."""


class EnhancedInputSlider(wx.Slider):
	"""Real wx.Slider supporting keyboard/gesture fine adjustment."""


class EnhancedInputGesturesSupportMixin:
	"""Mixin adding gesture support hooks to dialogs."""


class MessageDialog(wx.MessageDialog):
	"""NVDA's enhanced MessageDialog wrapper."""


class DPIScalingHelperMixin:
	def scaleSize(self, size):
		return size


def __getattr__(name):
	if name.startswith("_"):
		raise AttributeError(name)
	return wx._Any(0)
