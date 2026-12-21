"""NVDA's speech.types module.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

from typing import Any, Generator, Iterable, List, Union

SequenceItemT = Any
SpeechSequence = List[SequenceItemT]
GeneratorWithReturn = Generator[SequenceItemT, None, Any]


def _flattenNestedSequences(nestedSequences: Iterable[Any]):
	for item in nestedSequences:
		if isinstance(item, (list, tuple)):
			yield from _flattenNestedSequences(item)
		else:
			yield item
