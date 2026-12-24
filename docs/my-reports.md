# My reports: a person's own tickets, in the app

A report filed from the app used to end at the reference on the screen. Now the app knows which
tickets are its own, so a person can come back, see where each one stands, read the replies, and
reply themselves while it is open.

## What the person gets

- **My reports**, on the main screen under Help. Every ticket this phone filed, newest first, each
  one a button that reads its reference, subject, status and how many replies. An empty list says
  plainly that nothing has been filed from this phone yet.
- **A ticket screen**: the report as it was filed, the status, when it was filed, and every reply
  in order with who wrote it and when. A reply written from the app reads as "You, from the app".
- **A reply box** while the ticket is open. Once it is fixed or closed the box closes, the door's
  own sentence takes its place, and the typed text is kept so it can become a new report instead
  of being lost.

Everything is built the way the rest of the app is: plain buttons and text in a scrolling page, so
a screen reader reads a list of reports as a list of buttons and a thread as headings and text. A
failure is a sentence and a button that tries again, never a bare error.

## How a ticket becomes this phone's

The tracker's device API is the contract; it lives in the tracker repository as
`docs/device-api.md`, and this app codes against it rather than inventing shapes.

1. On first run the app makes a random **install id** (a UUID). It is not a device serial and not
   an Android id: it only has to be stable and unique, not identifying.
2. It **registers** that install id once, with the shared ingest key every APK carries, and the
   door answers with a **per-device token**. Only the token's hash is kept on the server, so a lost
   token cannot be recovered, only replaced by registering again with the same install id.
3. Reports are filed with the token in a header, so the door stores which device filed them.
4. **My reports** and the ticket screen read with the same token. Another phone's ticket answers
   `404`, exactly like a reference that never existed.

Registering again rotates the token and kills the old one, so the app registers on install, when a
call answers `401`, and never on a launch. The install id lives in the app's settings; the token is
kept encrypted with a key the Android keystore holds (`DeviceToken`), and it is never logged, never
put in a URL, and never written into a report.

If the keystore cannot be used on a phone at all, the token is kept in the app's private settings
instead, because losing it would mean losing the person's list of reports. That fallback is the one
place the token is not encrypted, and it is written here so it is not a surprise later.

## Reinstalling, and a second phone

The install id is in Android's auto backup, so it comes back when a phone is restored. The token
does not: it is encrypted under a key the keystore holds, and that key never leaves the device. A
restored phone therefore starts with the install id and no usable token, registers with that id,
and the tracker rotates the token on the same device row - which is how the person's tickets are
still there after a reinstall or a factory reset. Nothing has to be kept on the server for this.

What is backed up is the shared preferences file and nothing else (`res/xml/backup_rules.xml` for
Android 6 to 11, `res/xml/data_extraction_rules.xml` for 12 and later). The files directory holds
unpacked Python, eSpeak's voice data and installed add-ons - tens of megabytes against auto
backup's 25 MB quota, and a backup over the quota fails as a whole, which would lose the install id
along with it.

**Two phones, one backup.** A restore onto a second phone brings the same install id with it, so
both phones point at one device row and share one list of reports. Nothing splits, and the old
phone does not get a device of its own: registering with the same install id lands back on the same
row. What happens instead is a ping-pong - the phone that registered last holds the only live
token, the other one is refused with a 401 on its next call, registers again and takes the token
back. One registration per switch, for as long as both phones are used.

The door allows five registrations an hour per install id, counted over a sliding hour, so a phone
that switches back and forth enough eventually gets a 429 on both until the earlier registrations
age out of that hour. Those counters live in the tracker's memory, so a restart of the service
clears them: the limit is a guard against churn, not a wall. Tickets are unaffected throughout -
they follow the install id, so both phones always see the same list.

If two phones need two lists, that is two installations, which means two install ids: the door has
no way to give one identity to two devices.

That is accepted rather than worked around, for three reasons:

- Both phones are signed into the same Google account, so they belong to the same person. One
  device row means the same tickets on both, which is what "my reports" should mean for one person
  with two phones.
- Nothing identifies a phone across a factory reset. Any test for "is this the same device" would
  also fail the reinstall case this is all for, and would leave the person's tickets unreachable
  again.
- The cost of sharing is registration churn, not lost data: one registration per switch, and a
  rate-limit sentence on both phones if a person switches often enough to hit the sliding hour.

The app registers on a 401 at most once per screen, so a refused token cannot turn into a loop.

The project's own CI installs the app on an emulator, and the emulator is wiped between runs, so
every run would register a fresh device. `tools/emulator-install-check.sh` writes one fixed CI
install id into the app's settings before its first launch instead, which keeps CI to a single
device row at the tracker; the run fails if the app replaced that id.

## A device the owner removed

Removing a device is the owner's call, and registering does not undo it: a removed installation is
answered `403` with "this device was removed; the owner has to allow it again". The app shows that
sentence as it is and stops. It does not register again, does not retry, and does not fall back to
filing the report through the shared key - that would quietly ignore the owner's decision and tell
the person their report was attributed when it was not. The token is kept, so if the owner allows
the device back there is nothing to set up again.

## Filing a report more than once

Every report carries an idempotency key, a uuid made once for that report and kept with the draft
while its words are unchanged. The door remembers the key for good: a retry of the same report
files nothing and answers with the reference the first attempt got. The key is regenerated when the
person edits the report, because the door's rule is that the key wins over the content - reusing a
key for different words would mean the edited report was silently never filed.

## What still works without any of it

A report with no token is still filed, through the shared key, and marked **unattributed**: it
appears in the group as before, it just will not appear in anybody's My reports. A report the
person could not send is worse than one the tracker cannot attribute, so registration failing never
blocks filing.

## The closed-while-open case

The app cannot know a ticket closed while it was sitting on the screen, so it does not guess: it
posts the reply, and the door answers `409` with the current status and a sentence. The app then
takes the status from that answer, closes the box, shows the sentence as it was sent, and keeps the
typed text. Nothing was stored and nothing reached the group - the door is explicit that there is
no half state.

## Verified, and not

- **Verified here (a computer):** the client against a local server that answers the way the door
  does (`tests/test_ticket_client.py`), the wording of every line (`tests/java`, `ReportText`), and
  the shape of the screens in the source (`tests/test_reports.py`). CI runs all three.
- **Not verified:** none of this has run on a phone. What a phone still has to show is that the
  keystore gives the token back after a restart, that a ticket list reads properly with TalkBack,
  and that a reply typed while the ticket closes is kept in the box.
- The door's own contract is tested on its side; this document does not claim to have tested the
  server.
