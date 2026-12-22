"""Builds the NVDA add-on package.

Usage: python build.py
Compiles every addon/locale/*/LC_MESSAGES/nvda.po into nvda.mo, then writes
accessibilityAuditor-<version>.nvda-addon next to this script.
Only the Python standard library is needed.
"""

import ast
import array
import os
import re
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ADDON = os.path.join(HERE, "addon")


def _unquote(s):
	return ast.literal_eval(s)


def readPo(path):
	"""Returns {msgid: msgstr} (msgctxt joined with \\x04, plural forms joined with \\x00)."""
	entries = {}
	cur = {}
	key = None
	fuzzy = False

	def flush():
		nonlocal cur, fuzzy
		if "msgid" in cur and not fuzzy:
			msgid = cur["msgid"]
			if "msgid_plural" in cur:
				msgid += "\0" + cur["msgid_plural"]
				msgstr = "\0".join(cur[k] for k in sorted(k for k in cur if k.startswith("msgstr[")))
			else:
				msgstr = cur.get("msgstr", "")
			if "msgctxt" in cur:
				msgid = cur["msgctxt"] + "\x04" + msgid
			if msgstr or msgid == "":
				entries[msgid] = msgstr
		cur = {}
		fuzzy = False

	with open(path, encoding="utf-8") as f:
		for line in f:
			line = line.strip()
			if line.startswith("#,") and "fuzzy" in line:
				if "msgid" in cur and "msgstr" in cur:
					flush()
				fuzzy = True
				continue
			if not line or line.startswith("#"):
				continue
			m = re.match(r"(msgctxt|msgid_plural|msgid|msgstr(?:\[\d+\])?)\s+(\".*\")$", line)
			if m:
				key = m.group(1)
				if key in ("msgid", "msgctxt") and ("msgstr" in cur or any(k.startswith("msgstr[") for k in cur)):
					keepFuzzy = fuzzy
					flush()
					fuzzy = keepFuzzy
				cur[key] = _unquote(m.group(2))
			elif line.startswith('"') and key:
				cur[key] += _unquote(line)
	flush()
	return entries


def writeMo(entries, path):
	keys = sorted(entries)
	ids = b""
	strs = b""
	offsets = []
	for k in keys:
		kb, vb = k.encode("utf-8"), entries[k].encode("utf-8")
		offsets.append((len(ids), len(kb), len(strs), len(vb)))
		ids += kb + b"\0"
		strs += vb + b"\0"
	keystart = 7 * 4 + 16 * len(keys)
	valuestart = keystart + len(ids)
	koffsets, voffsets = [], []
	for o1, l1, o2, l2 in offsets:
		koffsets += [l1, o1 + keystart]
		voffsets += [l2, o2 + valuestart]
	header = array.array("I", [0x950412de, 0, len(keys), 7 * 4, 7 * 4 + len(keys) * 8, 0, 0])
	with open(path, "wb") as f:
		f.write(header.tobytes())
		f.write(array.array("I", koffsets).tobytes())
		f.write(array.array("I", voffsets).tobytes())
		f.write(ids)
		f.write(strs)


def version():
	with open(os.path.join(ADDON, "manifest.ini"), encoding="utf-8") as f:
		m = re.search(r"^version\s*=\s*(\S+)", f.read(), re.M)
	return m.group(1)


def main():
	localeDir = os.path.join(ADDON, "locale")
	for lang in sorted(os.listdir(localeDir)):
		po = os.path.join(localeDir, lang, "LC_MESSAGES", "nvda.po")
		if os.path.isfile(po):
			writeMo(readPo(po), po[:-2] + "mo")
			print("compiled", os.path.relpath(po, HERE))
	out = os.path.join(HERE, "accessibilityAuditor-%s.nvda-addon" % version())
	with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
		for root, dirs, files in os.walk(ADDON):
			dirs[:] = [d for d in dirs if d != "__pycache__"]
			for name in sorted(files):
				if name.endswith((".po", ".pyc")):
					continue
				full = os.path.join(root, name)
				z.write(full, os.path.relpath(full, ADDON))
	print("built", os.path.relpath(out, HERE))
	return 0


if __name__ == "__main__":
	sys.exit(main())
