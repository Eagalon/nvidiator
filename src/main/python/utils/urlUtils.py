# Nvidiator Android: NVDA utils.urlUtils compatibility.
# Covered by the GNU General Public License, version 2.
import urllib.parse


def isValidUrl(url: str) -> bool:
	try:
		p = urllib.parse.urlparse(str(url or ""))
		return p.scheme in ("http", "https") and bool(p.netloc)
	except Exception:
		return False
