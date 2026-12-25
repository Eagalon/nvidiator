import io

p = 'tools/check_version.py'
s = io.open(p, encoding='utf-8').read()
old = '''	found = re.search(r"\\d+\\.\\d+\\.\\d+ build \\d+(?: patch \\d+)?", flat)'''
new = '''	# The label the app shows carries the channel marker when the build has one - "0.2.2 rc.1
	# build 11" - so the marker is part of the shape this looks for. Without it the gate could
	# never pass for an rc, beta or dev build, because the page cannot name a build it will not
	# recognise.
	found = re.search(r"\\d+\\.\\d+\\.\\d+(?: [a-z]+\\.\\d+)? build \\d+(?: patch \\d+)?", flat)'''
assert s.count(old) == 1, 'regex'
io.open(p, 'w', encoding='utf-8').write(s.replace(old, new))

p = 'tests/test_walkthrough.py'
s = io.open(p, encoding='utf-8').read()
old = '''check("the page names this build near the top",'''
new = '''# A label on a marked version line has the marker in it, so the shape the gate looks for has to
# allow one: otherwise an rc or dev build could never pass the walkthrough check.
code, out = run("0.2.2-rc.1+build.11", DOC, label="0.2.2 rc.1 build 11")
check("a marked version's label is recognised", code, 0)
check("and the check prints its channel", out, "rc")
code, out = run("0.2.2-dev.1+build.12", DOC, label="0.2.2 dev.1 build 12")
check("a dev marker is recognised too", code, 0)

check("the page names this build near the top",'''
assert s.count(old) == 1, 'test'
io.open(p, 'w', encoding='utf-8').write(s.replace(old, new))
print('walkthrough gate accepts a marked label')
