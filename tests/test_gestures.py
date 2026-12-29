"""Default gestures: no conflict with NVDA in either keyboard layout, and the same keys in messages and documents."""
import glob, html, os, re, sys
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
read = lambda *p: open(os.path.join(root, *p), encoding="utf-8").read()
src = read("addon", "globalPlugins", "accessibilityAuditor", "__init__.py")
got = dict(re.findall(r'gesture="kb:([^"]+)",\n\t\)\n\tdef script_(\w+)', src))
got = {v: k for k, v in got.items()}
want = {"auditPage": "a", "showResults": "r", "nextFinding": "n", "previousFinding": "p", "addManualFinding": "f",
	"copyLastFinding": "c", "toggleLiveMonitoring": "l"}
assert got == {k: "NVDA+control+shift+" + v for k, v in want.items()}, got

# Every gesture named in messages, translations and documents exists (NVDA+Down arrow is NVDA's own command).
allowed = {"nvda+control+shift+" + v for v in want.values()}
files = ["README.md", "addon/doc/en/readme.html", "addon/doc/tr/readme.html", "addon/locale/tr/LC_MESSAGES/nvda.po"]
files += [os.path.relpath(p, root) for p in glob.glob(os.path.join(root, "addon", "globalPlugins", "*", "*.py"))]
for name in files:
	for g in re.findall(r"NVDA\+(?:(?:Ctrl|Control|Shift)\+)+(?:Page \w+|\w+)", read(name), re.I):
		assert g.lower().replace("ctrl", "control") in allowed, (name, g)
for name in files[:3]:
	for v in want.values():
		assert "NVDA+Ctrl+Shift+%s" % v.upper() in read(name) or (name == "README.md" and v == "p"), (name, v)

# With NVDA installed, compare with its own user guide.
guide = os.path.join(os.environ.get("ProgramFiles", ""), "NVDA", "documentation", "en", "userGuide.html")
note = "no NVDA user guide found, conflict check skipped"
if os.path.isfile(guide):
	text = html.unescape(re.sub("<[^>]+>", "\n", open(guide, encoding="utf-8").read())).lower().replace(" ", "")
	used = {frozenset(g.split("+")) for g in re.findall(r"(?:nvda|control|shift|alt|windows)(?:\+[\w.,;=/\[\]\\-]+)+", text)}
	assert frozenset(("nvda", "shift", "a")) in used  # the guide was read correctly
	for g in allowed:
		assert frozenset(g.split("+")) not in used, "conflict with NVDA: " + g
	note = "%d key combinations of the NVDA user guide checked" % len(used)
print("OK gestures,", note)
