// Nvidiator Android: which services the TalkBack switch turns off and on.
// Not affiliated with or endorsed by NV Access. Licensed under the GNU GPL version 2.
//
// The switch used to take the first installed service with "talkback" in its name. On a phone
// with Google's suite that is Select to Speak, so the reader that was really on stayed on and
// two readers fought over every touch. No Android types, so tests/java can hold the rule.
package com.irondonkey.nvidiator;

import java.util.ArrayList;
import java.util.List;

final class ReaderSwitch {
	private ReaderSwitch() {}

	/** TalkBack, or a build of it under another package: the service class keeps its name. */
	static boolean isTalkBack(String component) {
		return component != null && component.endsWith("TalkBackService");
	}

	/** The enabled services without any TalkBack, and with {@code self}. */
	static List<String> toSelf(List<String> enabled, String self) {
		List<String> out = new ArrayList<>();
		for (String s : enabled) if (!isTalkBack(s) && !s.equals(self)) out.add(s);
		out.add(self);
		return out;
	}

	/** Whether another reader is using touch: Nvidiator then leaves the screen's gestures to it. */
	static boolean touchTaken(List<String> exploring, String self) {
		for (String s : exploring) if (!s.equals(self)) return true;
		return false;
	}

	/** The TalkBack to go back to: the one that was on before the switch, else the first installed. */
	static String back(String last, List<String> installed) {
		if (last != null && installed.contains(last)) return last;
		for (String s : installed) if (isTalkBack(s)) return s;
		return null;
	}
}
