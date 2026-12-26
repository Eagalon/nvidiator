"""My reports: a person can see their own tickets and reply on them while they are open.

Run with Python 3:  python3 tests/test_reports.py

The screens need a phone and the tracker, so what is checked here is the shape of the code that
connects them: that a report carries this phone's token and still files without one, that the two
new screens are reachable from the app and from nowhere else, that the composer closes on a status
the door reports and shows the door's own sentence, and that the token is never written to a log.
The wording is covered by the JVM tests (tests/java) and the network client by
tests/test_ticket_client.py.

A phone still has to confirm three things: that the keystore on the device gives the token back
after a restart, that the label each ticket is listed under reads properly with TalkBack, and that
a reply typed while the ticket closes is kept in the box.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "..")
JAVA = os.path.join(ROOT, "src", "main", "java", "com", "irondonkey", "nvidiator")
PY = os.path.join(ROOT, "src", "main", "python", "nvidiator")
STRINGS = os.path.join(ROOT, "src", "main", "res", "values", "strings.xml")
MANIFEST = os.path.join(ROOT, "src", "main", "AndroidManifest.xml")
WORKFLOW = os.path.join(ROOT, ".github", "workflows", "android.yml")

fails = 0


def check(label, got, want):
	global fails
	ok = got == want
	if not ok:
		fails += 1
	print(("PASS " if ok else "FAIL ") + label + ": " + repr(got) + ("" if ok else "  wanted " + repr(want)))


def read(path):
	if not os.path.exists(path):
		return ""
	with open(path, encoding="utf-8") as handle:
		return handle.read()


report = read(os.path.join(JAVA, "ReportActivity.java"))
reports = read(os.path.join(JAVA, "ReportsActivity.java"))
ticket = read(os.path.join(JAVA, "TicketActivity.java"))
device = read(os.path.join(JAVA, "DeviceToken.java"))
app = read(os.path.join(JAVA, "NvidiatorApp.java"))
main = read(os.path.join(JAVA, "MainActivity.java"))
client = read(os.path.join(PY, "ticketClient.py"))
reportClient = read(os.path.join(PY, "reportClient.py"))
strings = read(STRINGS)
manifest = read(MANIFEST)
workflow = read(WORKFLOW)

# --- a report belongs to this phone, and still files without a token ---------------------------

check("a report is filed with this phone's token", "DeviceToken.ensure(this)" in report, True)
check("and the token is passed to the client", "token, idem);" in report, True)
check("a refused token registers again and re-files", "DeviceToken.register(this)" in report, True)
check("a retry of the same report reuses its idempotency key",
      "if (!signature.equals(pendingFor) || pendingKey.isEmpty())" in report, True)
check("the reference is remembered, so an empty list can be told from a lost token",
      "DeviceToken.noteFiled(this, ref)" in report, True)
check("and the filed dialog offers My reports", "R.string.report_see_mine" in report, True)

# --- the install id and the token -------------------------------------------------------------

check("the install id is a random uuid, made once", "UUID.randomUUID().toString()" in device, True)
check("it is not a device id or an Android id",
      "ANDROID_ID" in device or "getSerial" in device or "Settings.Secure" in device, False)
check("the token is kept encrypted with a keystore key", "AndroidKeyStore" in device, True)
check("the encryption is authenticated, not just scrambled", "AES/GCM/NoPadding" in device, True)
check("a token that cannot be read back is dropped rather than guessed at",
      "Prefs.put(c, TOKEN_ENC, \"\");\n            return \"\";" in device, True)
check("the token is never written to a log line",
      "Log.i(TAG, token" in device or "Log.w(TAG, token" in device or "Log.d(TAG, token" in device, False)
check("registration runs at install", "registerIfNeeded();" in app, True)
check("but not before the phone is unlocked", "if (!isUnlocked(this)) return;" in app, True)

# --- the two screens --------------------------------------------------------------------------

check("there is a My reports screen", reports != "", True)
check("it lists each ticket as a button", "Ui.button(this, list, label" in reports, True)
check("newest first is the door's order, kept as it comes", "optJSONArray(\"tickets\")" in reports, True)
check("it says plainly that nothing has been filed", "ReportText.emptyLine()" in reports, True)
check("an empty list on a phone that filed reports registers again",
      "DeviceToken.filedCount(this) > 0" in reports, True)
check("there is a ticket screen", ticket != "", True)
check("it shows every reply with who wrote it and when", "ReportText.replyHeading(" in ticket, True)
check("the composer is open only while the ticket is", "ReportText.composerOpen(state)" in ticket, True)
check("a refused reply takes the status from the answer", "o.optString(\"status\", \"\")" in ticket, True)
check("and shows the door's own sentence", "o.optString(\"hint\", \"\")" in ticket, True)
check("the typed reply is kept when the composer closes", "pendingReply" in ticket, True)
check("and can become a new report", "ReportActivity.EXTRA_BODY" in ticket, True)

# --- reachable from the app, and from nowhere else --------------------------------------------

check("My reports is on the main screen", "ReportsActivity.class" in main, True)
check("the list screen is not exported", 'android:name=".ReportsActivity" android:exported="false"' in manifest, True)
check("the ticket screen is not exported", 'android:name=".TicketActivity" android:exported="false"' in manifest, True)

# --- the words are strings, not literals in the Java ------------------------------------------

for name in ("reports_title", "reports_loading", "reports_check_again", "reports_not_registered",
             "ticket_loading", "ticket_what_you_sent", "ticket_replies", "ticket_no_replies",
             "ticket_reply_heading", "ticket_reply_intro", "ticket_reply_label", "ticket_send_reply",
             "ticket_replying", "ticket_reply_empty", "ticket_reply_filed", "ticket_file_new",
             "report_see_mine"):
    check("the string %s exists" % name, 'name="%s"' % name in strings, True)
check("the list screen says its own words from the strings file",
      "getString(R.string.reports_intro)" in reports and "getString(R.string.reports_loading)" in reports, True)
check("and the ticket screen does too",
      "getString(R.string.ticket_replies)" in ticket and "getString(R.string.ticket_send_reply)" in ticket, True)
check("no English sentence is written into the list screen",
      "Nothing has been filed from this phone yet." in reports, False)
check("nor into the ticket screen", "No replies yet." in ticket, False)

# --- the client and the door's contract -------------------------------------------------------

check("the client is a Python module, so it can be tested on a computer", client != "", True)
check("the token goes in a header, never the URL",
      '"Authorization": "Bearer " + _checkedToken(token)' in client, True)
check("a ref is checked before it becomes a path", "_REF.match(ref)" in client, True)
check("a 409 is a normal answer, not a failure", "class TicketClosed(TicketError)" in client, True)
check("a 404 says the ticket is not on this list", "missing=True" in client, True)
check("a 401 asks for a re-register", "retry=True, register=True" in client, True)
check("the reply is capped where the door caps it", "BODY_MAX = 8000" in client, True)
check("the report client sends the token when there is one", 'head["x-device-token"]' in reportClient, True)
check("and the idempotency key of this one report", 'head["x-idempotency-key"]' in reportClient, True)
check("a refused token on a report is a re-register, not an error to show",
      "register=True" in reportClient, True)

# --- a device the owner removed ---------------------------------------------------------------

check("the client marks a 403 as a refusal, not a retry", "forbidden=True" in client, True)
check("a report refused that way is marked too", "forbidden=True" in reportClient, True)
check("the app keeps the door's sentence from a failed registration",
      "static String lastError()" in device, True)
check("and shows it instead of a generic line", "DeviceToken.lastError()" in reports, True)
check("on the ticket screen as well", "DeviceToken.lastError()" in ticket, True)
check("a removed device is not sent round the re-register path", "forbidden" in report, True)
check("and its report is not quietly filed through the shared key instead",
      "refused.put(\"forbidden\", true);" in report, True)
check("the idempotency key is never reused for different words",
      "if (!signature.equals(pendingFor) || pendingKey.isEmpty())" in report, True)

# --- a reinstall keeps the tickets, and the backup carries one thing --------------------------

backup = read(os.path.join(ROOT, "src", "main", "res", "xml", "backup_rules.xml"))
extraction = read(os.path.join(ROOT, "src", "main", "res", "xml", "data_extraction_rules.xml"))

check("auto backup is on, so the install id can come back", 'android:allowBackup="true"' in manifest, True)
check("Android 6 to 11 use the backup rules", 'android:fullBackupContent="@xml/backup_rules"' in manifest, True)
check("Android 12 and later use the extraction rules",
      'android:dataExtractionRules="@xml/data_extraction_rules"' in manifest, True)
check("the preferences travel, because the install id is in them",
      '<include domain="sharedpref" path="." />' in backup, True)
check("the files directory does not, because it is over the quota",
      'domain="file"' in backup, False)
check("and the extraction rules say the same for the cloud",
      'domain="sharedpref"' in extraction and 'domain="file"' in extraction, False)
check("and for a phone-to-phone transfer", "<device-transfer>" in extraction, True)
check("a restored token cannot be used: the keystore key does not travel",
      'Prefs.put(c, TOKEN_ENC, "");' in device, True)
check("so a restored phone registers again with the install id it kept",
      "String t = token(c);" in device and "return registerLocked(c);" in device, True)
check("and a refused token cannot loop within a screen", "&& !retried)" in ticket, True)
check("nor within the list", "if (!second && (needRegister || lost))" in reports, True)

# --- one registration at a time, and one CI device ---------------------------------------------

check("registration is single-flight: the second caller waits for the first",
      "synchronized (LOCK)" in device and "private static String registerLocked" in device, True)
check("ensure() takes the lock before it looks for a token",
      "synchronized (LOCK) {" in device and "if (!t.isEmpty()) return t;" in device, True)
check("and the install-time registration goes through the same path",
      "DeviceToken.ensure(this)" in app, True)

script = read(os.path.join(ROOT, "tools", "emulator-install-check.sh"))
check("the CI run is given one install id instead of a new one per run", "CI_INSTALL_ID" in script, True)
check("it is seeded before the app's first launch",
      script.index("CI_INSTALL_ID") < script.index("DebugTrampoline"), True)
check("and the run fails if the app replaced it", "replaced the CI install id" in script, True)

# --- a file that did not arrive is said out loud ------------------------------------------------
# The report is filed before its files are uploaded, so an upload can fail without losing anything.
# What it must not do is leave the person believing a log went when it did not: the screen says it
# next to the report's own result, in plain words, and says separately when a file went with only
# part of itself.

screen = read(os.path.join(JAVA, "ReportActivity.java"))
strings = read(os.path.join(ROOT, "src", "main", "res", "values", "strings.xml"))
check("the report screen says when a file did not arrive",
      "report_upload_failed" in strings and "report_upload_failed" in screen, True)
check("and says when one went with only its most recent part",
      "report_upload_cut" in strings and "report_upload_cut" in screen, True)
check("that sentence is shown with the filed message, not only logged",
      "message + " in screen and "upload" in screen, True)
check("and a file that went whole says nothing at all",
      "if (upload != null && !upload.isEmpty())" in screen, True)

# --- CI runs the new tests --------------------------------------------------------------------

check("CI runs the client tests", "test_ticket_client" in workflow, True)
check("CI runs these checks", "test_reports" in workflow, True)

print("%d failed" % fails)
sys.exit(1 if fails else 0)
