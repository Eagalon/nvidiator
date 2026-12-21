"""NVDA's brailleTables module.
Part of Nvidiator Android. Covered by the GNU GPL version 2."""

from dataclasses import dataclass


@dataclass(frozen=True)
class BrailleTable:
	fileName: str
	displayName: str
	contracted: bool = False
	output: bool = True
	input: bool = True


_TABLES = (
	BrailleTable("en-ueb-g1.ctb", "English (U.S.) grade 1", False, True, True),
	BrailleTable("en-ueb-g2.ctb", "English (U.S.) grade 2", True, True, True),
)


def listTables():
	return _TABLES


def getTable(fileName: str):
	for t in _TABLES:
		if t.fileName == fileName:
			return t
	return _TABLES[0]
