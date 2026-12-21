"""NVDA's virtualBuffers compatibility package.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import browseMode


class VirtualBufferTextInfo(browseMode.BrowseModeDocumentTextInfo):
	pass


class VirtualBuffer(browseMode.BrowseModeDocumentTreeInterceptor):
	TextInfo = VirtualBufferTextInfo
