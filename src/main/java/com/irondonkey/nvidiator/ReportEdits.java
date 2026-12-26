// Nvidiator Android: what a report carries when the person trims it before sending.
// The preview used to be read-only: the person could see exactly what would leave, and the only way
// to take a line out was to untick the whole file. His words: "let the user trim those messages in
// an edit window". So the preview is editable now, and this is the rule for what that means: the
// text in the box is the text that uploads, the file says in its own header that a person trimmed
// it and by how much, and a file trimmed to nothing is not sent at all rather than sent empty.
// No Android types, so the rule is checked on a plain JVM (tests/java).
package com.irondonkey.nvidiator;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

final class ReportEdits {
    /** File name to the text the person left in the preview. Absent means they never changed it. */
    private final Map<String, String> edited = new LinkedHashMap<>();

    private ReportEdits() {
    }

    static ReportEdits empty() {
        return new ReportEdits();
    }

    /** Records the text the person left for one file. An empty string is a real answer: they
     *  deleted everything, and that file does not go. */
    ReportEdits put(String name, String text) {
        if (name != null && !name.isEmpty()) edited.put(name, text == null ? "" : text);
        return this;
    }

    boolean touched(String name) {
        return name != null && edited.containsKey(name);
    }

    /** The person's text for one file, or null when they never opened it. */
    String text(String name) {
        return name == null ? null : edited.get(name);
    }

    /** One file as it will be uploaded, after the person's trimming and the tracker's limit. */
    static final class Item {
        final String name;
        final String mime;
        final String text;
        /** The person edited it, so its header says so. */
        final boolean trimmed;
        /** The tracker's byte limit cut it further, which its header also says. */
        final boolean cut;

        Item(String name, String mime, String text, boolean trimmed, boolean cut) {
            this.name = name;
            this.mime = mime;
            this.text = text;
            this.trimmed = trimmed;
            this.cut = cut;
        }
    }

    /** What will be sent, and what the person trimmed away entirely. */
    static final class Plan {
        final List<Item> send = new ArrayList<>();
        final List<String> emptied = new ArrayList<>();
    }

    /**
     * What each ticked file will upload as.
     *
     * <p>{@code shown} is the text the preview put in front of them, which is the same text the
     * uploader would send untouched. A file they left alone goes exactly as it would have before
     * the preview was editable, cap note and all, so nothing about an untouched report changed.
     */
    Plan plan(List<ReportUploads.Attachment> files) {
        Plan plan = new Plan();
        if (files == null) return plan;
        // Taken off the screen's thread while the person can still be typing in the editor, so the
        // plan is built from a copy rather than from a map that can change under it.
        Map<String, String> edited = new LinkedHashMap<>(this.edited);
        for (ReportUploads.Attachment f : files) {
            String shown = ReportAttachments.forUpload(f.text());
            if (!edited.containsKey(f.name)) {
                if (shown.isEmpty()) continue;
                plan.send.add(new Item(f.name, f.mime, shown, false,
                        ReportAttachments.cut(f.text())));
                continue;
            }
            String kept = edited.get(f.name);
            if (kept == null || kept.trim().isEmpty()) {
                // Trimmed to nothing: not uploaded at all, and the screen says so. An empty body
                // is refused by the door, and a refusal reads like the report failed.
                plan.emptied.add(f.name);
                continue;
            }
            String text = ReportAttachments.forUpload(shown, kept);
            if (text.isEmpty()) {
                plan.emptied.add(f.name);
                continue;
            }
            plan.send.add(new Item(f.name, f.mime, text, true,
                    ReportAttachments.cutAfterEdit(shown, kept)));
        }
        return plan;
    }
}
