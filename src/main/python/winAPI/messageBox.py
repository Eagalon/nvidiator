# Nvidiator Android: NVDA winAPI.messageBox compatibility.
# Covered by the GNU General Public License, version 2.
import wx


def messageBox(hwnd, text, caption, style=0):
	return wx.MessageBox(text, caption, style)
