"""NVDA's documentFormatting compatibility module.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import config

DEFAULT_DOCUMENT_FORMATTING = {
	"detectFormatAfterCursor": False,
	"reportFontName": False,
	"reportFontSize": False,
	"reportFontAttributes": False,
	"reportSuperscriptsAndSubscripts": False,
	"reportColor": False,
	"reportAlignment": False,
	"reportLineSpacing": False,
	"reportStyle": False,
	"reportSpellingErrors": True,
	"reportPage": True,
	"reportLineNumber": False,
	"reportLineIndentation": 0,
	"reportParagraphIndentation": False,
	"reportTables": True,
	"includeLayoutTables": False,
	"reportTableHeaders": 3,
	"reportTableCellCoords": True,
	"reportBorderStyle": False,
	"reportBorderColor": False,
	"reportLinks": True,
	"reportGraphics": True,
	"reportHeadings": True,
	"reportLists": True,
	"reportBlockQuotes": True,
	"reportGroupings": True,
	"reportLandmarks": True,
	"reportArticles": False,
	"reportFrames": True,
	"reportClickable": True,
	"reportComments": True,
	"reportRevisions": True,
	"reportEmphasis": False,
	"reportHighlight": True,
}

if "documentFormatting" not in config.conf:
	config.conf.spec["documentFormatting"] = {
		k: (f"boolean(default={v})" if isinstance(v, bool) else f"integer(default={v})")
		for k, v in DEFAULT_DOCUMENT_FORMATTING.items()
	}


def getDocumentFormattingConfig():
	return config.conf["documentFormatting"]
