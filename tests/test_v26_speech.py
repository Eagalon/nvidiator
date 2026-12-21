"""2.6: speech interception: speech.speech.speak and speech.speak wraps, extension points, mode, cancel."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import test_fleet as tf
fails = 0
def check(l, ok, extra=""):
    global fails
    fails += (not ok); print(("PASS " if ok else "FAIL ") + l + ("" if ok else "  " + str(extra)))
tf.fresh(); androidApi, screen = tf.setup(); androidApi.setService(screen)
import speech, speech.speech as ss
from speech import extensions
from nvidiator import bridge
import speech as S
# 1 plain path
check("plain", bridge.filterSpeech("hello") == "hello", bridge.filterSpeech("hello"))
# 2 wrap speech.speech.speak (phonetic punctuation style)
orig = ss.speak
def wrapped(seq, *a, **k):
    seq = [x.replace("cat", "dog") if isinstance(x, str) else x for x in seq]
    return orig(seq, *a, **k)
ss.speak = wrapped
check("speech.speech.speak wrap honoured", bridge.filterSpeech("a cat") == "a dog", bridge.filterSpeech("a cat"))
ss.speak = orig
check("restored", bridge.filterSpeech("a cat") == "a cat")
# 3 wrap speech.speak
origP = S.speak
def wrappedP(seq, *a, **k):
    return origP([x.upper() if isinstance(x, str) else x for x in seq], *a, **k)
S.speak = wrappedP
check("speech.speak wrap honoured", bridge.filterSpeech("quiet") == "QUIET", bridge.filterSpeech("quiet"))
S.speak = origP
# 4 replacement that swallows
ss.speak = lambda seq, *a, **k: None
check("swallowing replacement honoured", bridge.filterSpeech("secret") == "", repr(bridge.filterSpeech("secret")))
ss.speak = orig
# 5 extension points
log = []
def pre(speechSequence, symbolLevel=None, priority=None): log.append(("pre", list(speechSequence)))
def flt(speechSequence): return [x + "!" if isinstance(x, str) else x for x in speechSequence]
def post(speechSequence): log.append(("post", list(speechSequence)))
extensions.pre_speech.register(pre); extensions.filter_speechSequence.register(flt); extensions.post_speech.register(post)
out = bridge.filterSpeech("hi")
check("filter applied", out == "hi!", out)
check("pre_speech ran", ("pre", ["hi"]) in log, log)
check("post_speech ran", ("post", ["hi!"]) in log, log)
# direct speak call by an add-on speaks through the service
screen.spoken.clear(); S.speak(["direct"])
check("direct speak spoken", any("direct!" in t for t in screen.spoken), screen.spoken)
extensions.pre_speech.unregister(pre); extensions.filter_speechSequence.unregister(flt); extensions.post_speech.unregister(post)
# 6 cancel + mode
c = []
def _c1(): c.append("pre")
def _c2(): c.append("post")
extensions.pre_speechCanceled.register(_c1); extensions.speechCanceled.register(_c2)
S.cancelSpeech(); check("cancel hooks", c == ["pre", "post"], c)
S.setSpeechMode(S.SpeechMode.off)
st = S.getState(); check("getState object", hasattr(st, "speechMode") and hasattr(st, "isPaused"))
sys.exit(1 if fails else 0)
