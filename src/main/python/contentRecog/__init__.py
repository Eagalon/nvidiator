"""NVDA's contentRecog package for OCR and image-recognition add-ons.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

import textInfos


class RecognitionResult:
	def makeTextInfo(self, obj, position):
		return obj.makeTextInfo(position)


class SimpleResult(RecognitionResult):
	def __init__(self, text=""):
		self.text = str(text or "")


class LinesWordsResult(RecognitionResult):
	def __init__(self, data, imageInfo=None):
		self.data = list(data or [])
		self.imageInfo = imageInfo
		self.text = "\n".join(
			" ".join(w.get("text", "") for w in line)
			for line in self.data if isinstance(line, list)
		)


class ContentRecognizer:
	def getResizeFactor(self, width, height):
		return 1

	def validateObject(self, nav):
		return True

	def recognize(self, pixels, imageInfo, onResult):
		onResult(SimpleResult(""))

	def cancel(self):
		pass
