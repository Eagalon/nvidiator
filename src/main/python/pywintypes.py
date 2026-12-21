# Nvidiator Android: pywintypes compatibility module.
# Covered by the GNU General Public License, version 2.
import datetime


class error(Exception):
	def __init__(self, winerror=0, funcname="", strerror=""):
		self.winerror = winerror
		self.funcname = funcname
		self.strerror = strerror
		super().__init__(winerror, funcname, strerror)


class com_error(Exception):
	def __init__(self, hresult=0, strerror="", excepinfo=None, argerror=None):
		self.hresult = hresult
		self.strerror = strerror
		self.excepinfo = excepinfo
		self.argerror = argerror
		super().__init__(hresult, strerror, excepinfo, argerror)


TimeType = datetime.datetime


def Time(val=None):
	if isinstance(val, datetime.datetime):
		return val
	return datetime.datetime.now()
