# Nvidiator Android: wx submodule. Part of Nvidiator Android; GNU General Public License, version 2.
import wx


class ListCtrlAutoWidthMixin:
	def __init__(self, *a, **k):
		pass

	def setResizeColumn(self, col):
		pass

	def resizeLastColumn(self, minWidth=0):
		pass

	def resizeColumn(self, minWidth=0):
		pass


class ColumnSorterMixin:
	def __init__(self, numColumns=0, *a, **k):
		pass

	def SetColumnCount(self, n):
		pass

	def GetListCtrl(self):
		return None

	def SortListItems(self, col=-1, ascending=1):
		pass

	def GetSortState(self):
		return (-1, 1)


class ListCtrlSelectionManagerMix:
	def __init__(self, *a, **k):
		pass


class TextEditMixin:
	def __init__(self, *a, **k):
		pass

	def make_editor(self, *a, **k):
		pass

	def OpenEditor(self, col, row):
		pass

	def CloseEditor(self, *a):
		pass


class ListRowHighlighter:
	def __init__(self, *a, **k):
		pass

def __getattr__(name):
	if name.startswith("__") and name.endswith("__"):
		raise AttributeError(name)
	import wx
	return getattr(wx, name)
