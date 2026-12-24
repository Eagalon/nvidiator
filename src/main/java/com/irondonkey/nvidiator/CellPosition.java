// Nvidiator Android: where a cell sits in a table, for the "row 2 column 3" NVDA says.
// Part of Nvidiator Android, an unofficial port of NVDA to Android.
// Not affiliated with NV Access. Covered by the GNU General Public License, version 2.
//
// A list reports a position ("2 of 7") and so does a table, but not in the same words: NVDA says
// "row 2 column 3" for a table cell. The two were tangled in Nodes.toJson, which sent a position
// only when the collection had a single row or a single column, so a real table sent nothing at
// all and a cell was announced with no idea where it was. The rule is here, with no Android
// types, so the JVM tests hold it (tests/java).
package com.irondonkey.nvidiator;

final class CellPosition {
	private CellPosition() {}

	/**
	 * The row and column to report for a cell, both one-based, or null when this is not a table.
	 *
	 * @param rows the collection's row count, or -1 when the app does not say
	 * @param cols the collection's column count, or -1 when the app does not say
	 * @param rowIndex the cell's zero-based row, or -1 when unknown
	 * @param colIndex the cell's zero-based column, or -1 when unknown
	 */
	static int[] forCell(int rows, int cols, int rowIndex, int colIndex) {
		if (rows <= 1 || cols <= 1) return null;   // a list, not a table
		if (rowIndex < 0 || colIndex < 0) return null;
		if (rowIndex >= rows || colIndex >= cols) return null;
		return new int[]{rowIndex + 1, colIndex + 1};
	}
}
