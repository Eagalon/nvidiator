// Nvidiator Android: what a spinner shows when its list does not hold the saved value.
// The bug this exists for: the language spinner was built from a list that came back empty because
// the Python core was slow, the saved language was not in it, the spinner fell back to row 0, and
// its own selection callback wrote "" as the language and saved it. The person's language was gone
// and nothing said so. A spinner that cannot find its saved value shows that value and changes
// nothing; a spinner's own initial selection is not a choice anybody made.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
package com.irondonkey.nvidiator;

import java.util.List;

/**
 * Two rules, and no Android types, so they are checked on a plain JVM in tests/java:
 * where a spinner finds its saved value, and whether a selection event is a real choice.
 */
final class SpinnerChoice {
    private SpinnerChoice() {}

    /**
     * The row to select for {@code saved}, adding it to the values and the labels when the list
     * does not hold it. The lists are changed in place, so the row exists to be shown: falling back
     * to row 0 is what let a callback write a value the person never chose.
     *
     * @param values     the values behind the rows, in order
     * @param labels     the words shown for them, in the same order
     * @param saved      the value that is saved, possibly "" for the default row
     * @param savedLabel what to show if the value has to be added
     * @return the index to select
     */
    static int indexOfOrAdd(List<String> values, List<String> labels, String saved, String savedLabel) {
        String want = saved == null ? "" : saved;
        int found = values.indexOf(want);
        if (found >= 0) return found;
        if (values.isEmpty()) {
            values.add(want);
            labels.add(savedLabel);
            return 0;
        }
        // Beside the default row when there is one, at the end otherwise. The saved value appears
        // where a person would look for it, and nothing already in the list moves far.
        int at = (!values.isEmpty() && "".equals(values.get(0))) ? 1 : values.size();
        values.add(at, want);
        labels.add(at, savedLabel);
        return at;
    }

    /** Whether a selection event is a choice the person made: only a value that differs from what
     *  is already saved. The callback a spinner fires for its own initial selection is not one. */
    static boolean isChange(String chosen, String saved) {
        return chosen != null && !chosen.equals(saved == null ? "" : saved);
    }
}
