# Nvidiator Android: winsound for add-ons. Beep, PlaySound and MessageBeep really play,
# through the phone's audio. Not affiliated with NV Access. GPL v2.
from nvidiator.winApi import (  # noqa: F401
	SND_SYNC, SND_ASYNC, SND_NODEFAULT, SND_MEMORY, SND_LOOP, SND_NOSTOP, SND_NOWAIT, SND_ALIAS,
	SND_FILENAME, SND_PURGE, SND_APPLICATION, MB_ICONASTERISK, MB_ICONEXCLAMATION, MB_ICONHAND,
	MB_ICONQUESTION, MB_OK, beep as Beep, playSound as PlaySound, messageBeep as MessageBeep,
)
