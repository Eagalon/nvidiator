"""NVDA's virtualBuffers.gecko_ia2 compatibility module.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

from . import VirtualBuffer, VirtualBufferTextInfo


class Gecko_ia2_TextInfo(VirtualBufferTextInfo):
	pass


class Gecko_ia2(VirtualBuffer):
	TextInfo = Gecko_ia2_TextInfo
