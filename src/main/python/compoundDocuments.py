# Nvidiator Android: NVDA compoundDocuments module.
# Covered by the GNU General Public License, version 2.
import treeInterceptorHandler
import textInfos


class CompoundTextInfo(textInfos.TextInfo):
	pass


class CompoundDocument(treeInterceptorHandler.DocumentTreeInterceptor):
	TextInfo = CompoundTextInfo
