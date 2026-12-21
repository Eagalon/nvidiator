"""Real HTML sanitizer matching NVDA's bundled nh3 API (clean, clean_text, is_html).
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import html as _html
import re

ALLOWED_TAGS = frozenset({
	"a", "abbr", "b", "blockquote", "br", "code", "dd", "del", "div", "dl", "dt",
	"em", "h1", "h2", "h3", "h4", "h5", "h6", "hr", "i", "ins", "kbd", "li", "mark",
	"ol", "p", "pre", "q", "s", "small", "span", "strong", "sub", "sup", "table",
	"tbody", "td", "tfoot", "th", "thead", "tr", "u", "ul",
})

ALLOWED_ATTRIBUTES = {
	"a": {"href", "title"},
	"ul": {"style"},
	"ol": {"style"},
	"li": {"style"},
}

_SCRIPT_RE = re.compile(r"(?is)<(script|style|iframe|object|embed)[^>]*>.*?</\1>")
_TAG_RE = re.compile(r"<(/?)([a-zA-Z0-9]+)([^>]*)>")
_EVENT_ATTR_RE = re.compile(r"""(?i)\son[a-z]+\s*=\s*(?:"[^"]*"|'[^']*'|[^\s>]+)""" )


def clean_text(text: str) -> str:
	"""Escapes HTML special characters in plain text so it can be embedded safely in HTML."""
	return _html.escape(str(text or ""), quote=True)


def is_html(text: str) -> bool:
	return bool(_TAG_RE.search(str(text or "")))


def clean(html: str, tags=None, attributes=None, strip_comments: bool = True, **kwargs) -> str:
	"""Sanitizes HTML by removing dangerous elements/event handlers and disallowed tags."""
	s = str(html or "")
	if strip_comments:
		s = re.sub(r"<!--.*?-->", "", s, flags=re.S)
	s = _SCRIPT_RE.sub("", s)
	allowed = set(tags) if tags is not None else ALLOWED_TAGS

	def _filter_tag(m):
		closing, name, attrs = m.group(1), m.group(2).lower(), m.group(3)
		if name not in allowed:
			return ""
		if closing:
			return f"</{name}>"
		safe_attrs = _EVENT_ATTR_RE.sub("", attrs)
		safe_attrs = re.sub(r"(?i)javascript:", "", safe_attrs)
		return f"<{name}{safe_attrs}>"

	return _TAG_RE.sub(_filter_tag, s)
