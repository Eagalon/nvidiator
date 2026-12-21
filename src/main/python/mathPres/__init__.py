# Nvidiator Android: NVDA mathPres package.
# Covered by the GNU General Public License, version 2.
interactionProvider = None


class MathPresentationProvider:
	def getSpeechForMathMl(self, mathMl):
		return []

	def getBrailleForMathMl(self, mathMl):
		return ""

	def interactWithMathMl(self, mathMl):
		pass


def registerProvider(provider, speech=False, braille=False, interaction=False):
	global interactionProvider
	if interaction:
		interactionProvider = provider


def getSpeechForMathMl(mathMl):
	if interactionProvider is not None:
		return interactionProvider.getSpeechForMathMl(mathMl)
	return []
