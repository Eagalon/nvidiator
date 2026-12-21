# Nvidiator Android: webbrowser - real browser open through the service (an ACTION_VIEW
# intent), so add-ons' "open the store" and "donate" buttons land in the user's browser.
# Part of Nvidiator Android, an unofficial port of NVDA to Android.


def open(url, new=0, autoraise=True):
	try:
		from nvidiator import androidApi

		androidApi.openUrl(str(url))
		return True
	except Exception:
		return False


open_new = open


def register(a, b, *args, **kwargs):
	return None


def get(*args, **kwargs):
	return None


class BackgroundBrowser:
	"""webbrowser.BackgroundBrowser: on Android every browser is the system's one."""

	def __init__(self, name=""):
		self.name = name

	def open(self, url, new=0, autoraise=True):
		return open(url)


class GenericBrowser(BackgroundBrowser):
	pass


def get(using=None):
	return BackgroundBrowser(using or "")


def open_new_tab(url):
	return open(url)
