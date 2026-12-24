# -*- coding: utf-8 -*-
# Accessibility Auditor - session, ignore list and scan history
# Copyright (C) 2026 Selçuk Uçar <info@selcukucar.com>

import datetime
import json
import os
import re

try:
	import addonHandler
	addonHandler.initTranslation()
except ImportError:
	def _(s):
		return s

from .rules import (
	MINOR, SCORE_VERSION, SEVERITY_ORDER, Finding, PageData, fingerprints, matchFingerprints, resultText, scoreText, sortFindings,
)

MANUAL = "manual"
LIVE = "live"
NEW = "new"
FIXED = "fixed"


def hostOf(url):
	host = re.sub(r"^[a-z][a-z0-9+.-]*://", "", url or "", flags=re.I).split("/")[0].split("?")[0]
	return host.lower()


def pageKey(url):
	"""Address without the in-page position ('#section'). Fragments that select a page or a dialog are kept."""
	base, sep, fragment = (url or "").partition("#")
	if fragment.startswith(("/", "!")) or url.endswith("#dialog"):
		return url
	return base


class PageResult:

	def __init__(self, page, findings=None, ti=None):
		self.page = page
		self.autoFindings = list(findings or [])
		self.manualFindings = []
		self.liveFindings = []
		self.checklist = {}  # criterion -> {"status": ..., "note": ...}
		self.ti = ti
		self.scannedAt = datetime.datetime.now() if findings is not None else None
		self.fixedFindings = []
		self.previousDate = None
		self.previousScore = None

	@property
	def host(self):
		return hostOf(self.page.url) or (self.page.title or "app")

	@property
	def label(self):
		title = (self.page.title or "").strip()
		host = hostOf(self.page.url)
		if title and host:
			return "%s (%s)" % (title, host)
		# Translators: label of a page without title or address.
		return title or host or _("Untitled page")

	@property
	def findings(self):
		return sortFindings(self.autoFindings + self.manualFindings + self.liveFindings)

	@property
	def active(self):
		return [f for f in self.findings if not f.ignored]

	@property
	def score(self):
		from .rules import accessibilityScore
		return accessibilityScore(self.autoFindings)

	@property
	def ignoredCount(self):
		return sum(1 for f in self.findings if f.ignored)

	def visible(self, showIgnored=False, filterKey=None):
		if filterKey == FIXED:
			return list(self.fixedFindings)
		out = []
		for f in self.findings:
			if f.ignored and not showIgnored:
				continue
			if filterKey == MANUAL and not f.isManual:
				continue
			if filterKey == LIVE and not f.isLive:
				continue
			if filterKey == NEW and f.status != "yeni":
				continue
			if filterKey in SEVERITY_ORDER and f.severity != filterKey:
				continue
			out.append(f)
		return out

	def emptyText(self, filterKey=None):
		"""Shown as the only line of an empty findings list. The list has the focus when the window opens, so this is what
		the user hears: it must tell a clean page from a filter that hides everything."""
		if self.active and filterKey is not None:
			# Translators: shown when there are findings, but the selected filter hides all of them.
			return _("No findings match the selected filter. Choose the first filter to see all findings.")
		if self.scannedAt is None or filterKey == FIXED:
			# Translators: shown when the list is empty.
			return _("Nothing to show in this view.")
		text = resultText(self.page, [])
		if not self.page.failed:
			text = scoreText(self.score, self.previousScore) + " " + text
		if self.ignoredCount:
			text += " " + _("{count} ignored.").format(count=self.ignoredCount)
		return text

	def comparisonText(self):
		if not self.previousDate:
			return ""
		auto = [f for f in self.autoFindings if not f.ignored]
		new = sum(1 for f in auto if f.status == "yeni")
		kept = sum(1 for f in auto if f.status == "devam")
		# Translators: comparison with the previous scan of the same page.
		return _("Compared with the previous scan ({date}): {new} new, {kept} still present, {fixed} fixed.").format(
			date=self.previousDate.strftime("%d.%m.%Y %H:%M"), new=new, kept=kept, fixed=len(self.fixedFindings))

	def remove(self, finding):
		for lst in (self.manualFindings, self.liveFindings):
			if finding in lst:
				lst.remove(finding)
				return True
		return False


class Session:

	def __init__(self):
		self.pages = []

	def _find(self, ti=None, url="", title=""):
		"""The most recent result for a page. In single-page applications several pages share one document (ti), so the
		document alone identifies a page only when the address is not known."""
		pages = list(reversed(self.pages))
		key = pageKey(url)
		if ti is not None:
			for p in pages:
				if p.ti is ti and (not key or not p.page.url or pageKey(p.page.url) == key):
					return p
		if key:
			for p in pages:
				if pageKey(p.page.url) == key:
					return p
		if not key and title:
			for p in pages:
				if not p.page.url and p.page.title == title:
					return p
		return None

	def addScan(self, page, findings, ti=None):
		existing = self._find(url=page.url) if page.url else self._find(ti=ti)
		if existing:
			existing.page = page
			existing.autoFindings = list(findings)
			existing.ti = ti
			existing.scannedAt = datetime.datetime.now()
			self.pages.remove(existing)
			self.pages.append(existing)
			return existing
		pr = PageResult(page, findings, ti)
		self.pages.append(pr)
		return pr

	def pageFor(self, ti, title, url):
		pr = self._find(ti=ti, url=url, title=title)
		if pr is None:
			pr = PageResult(PageData(url=url, title=title), None, ti)
			self.pages.append(pr)
		else:
			if ti is not None:
				pr.ti = ti
			if title and not pr.page.title:
				pr.page.title = title
		return pr

	def clear(self):
		self.pages = []

	@property
	def totalActive(self):
		return sum(len(p.active) for p in self.pages)


class IgnoreStore:
	"""Findings marked as false positives, kept per site.

	Each entry is a dict: the exact key, the fingerprints of the ignored elements and, for grouped findings, the group.
	Version 1.0.0 stored only the exact key as a string; such entries still work and are converted when they match.
	Matching is stricter than between scans: hiding a real issue is worse than showing an ignored one again."""

	def __init__(self, path):
		self.path = path
		self.data = {}
		try:
			with open(path, encoding="utf-8") as f:
				loaded = json.load(f)
			if isinstance(loaded, dict):
				self.data = {k: [e for e in v if isinstance(e, str) or (isinstance(e, dict) and e.get("key"))]
				             for k, v in loaded.items() if isinstance(v, list)}
		except (OSError, ValueError):
			self.data = {}

	def save(self):
		folder = os.path.dirname(self.path)
		if folder:
			os.makedirs(folder, exist_ok=True)
		tmp = self.path + ".tmp"
		with open(tmp, "w", encoding="utf-8") as f:
			json.dump(self.data, f, ensure_ascii=False, indent=1)
		os.replace(tmp, self.path)

	@staticmethod
	def _entry(finding):
		items = []
		for fp in fingerprints(finding):
			if fp not in items:
				items.append(fp)
		return {"key": finding.key, "items": items}

	@staticmethod
	def _sameElement(old, new):
		if old.get("rule") != new["rule"] or old.get("tag") != new["tag"] or old.get("name") != new["name"]:
			return False
		if old.get("id") and old["id"] == new["id"] and not re.search(r"\d", new["id"]):
			return True  # ids with digits are often generated and may belong to another element next time
		if old.get("stable") != new["stable"]:
			return False
		if not new["stable"] and old.get("cls") != new["cls"]:
			return False  # only generated class names, and they differ: nothing shows that it is the same element
		if old.get("ctx") == new["ctx"]:
			return True
		# The text around the element changed: enough only if the element has a name to go by.
		return bool(new["name"])

	def _matches(self, entry, finding, fps):
		if isinstance(entry, str):
			return entry == finding.key
		if entry["key"] == finding.key:
			return True
		items = [i for i in entry.get("items") or [] if isinstance(i, dict)]
		return bool(items) and all(any(self._sameElement(i, fp) for i in items) for fp in fps)

	def setIgnored(self, host, finding, value):
		entries = self.data.get(host, [])
		fps = fingerprints(finding)
		entries = [e for e in entries if not self._matches(e, finding, fps)]
		if value:
			entries.append(self._entry(finding))
		if entries:
			self.data[host] = entries
		else:
			self.data.pop(host, None)
		self.save()

	def apply(self, pageResult):
		"""Marks ignored findings. Returns True when entries of version 1.0.0 were converted and should be saved."""
		entries = self.data.get(pageResult.host, [])
		converted = False
		for f in pageResult.findings:
			if f.isManual or f.isLive:
				continue  # their state is kept in the session only
			f.ignored = False
			fps = fingerprints(f)
			for i, e in enumerate(entries):
				if self._matches(e, f, fps):
					f.ignored = True
					if isinstance(e, str):
						entries[i] = self._entry(f)
						converted = True
					break
		return converted


class _JsonStore:

	def __init__(self, path):
		self.path = path
		self.data = {}
		try:
			with open(path, encoding="utf-8") as f:
				loaded = json.load(f)
			if isinstance(loaded, dict):
				self.data = loaded
		except (OSError, ValueError):
			self.data = {}

	def save(self):
		folder = os.path.dirname(self.path)
		if folder:
			os.makedirs(folder, exist_ok=True)
		tmp = self.path + ".tmp"
		with open(tmp, "w", encoding="utf-8") as f:
			json.dump(self.data, f, ensure_ascii=False, indent=1)
		os.replace(tmp, self.path)


class HistoryStore(_JsonStore):
	"""Her adres için son otomatik taramanın bulgularını saklar (karşılaştırma için)."""

	MAX_URLS = 300

	def get(self, url):
		entry = self.data.get(url) if url else None
		if not isinstance(entry, dict) or not isinstance(entry.get("findings"), list):
			return None
		return entry

	def put(self, url, findings, when=None, score=None):
		if not url:
			return
		when = when or datetime.datetime.now()
		self.data[url] = {
			"date": when.isoformat(timespec="seconds"),
			"score": score,
			"scoreVersion": SCORE_VERSION,
			"findings": [
				{"key": f.key, "title": f.title, "severity": f.severity, "wcag": f.wcag, "context": f.context,
				 "items": fingerprints(f)}
				for f in findings if not (f.isManual or f.isLive)
			],
		}
		if len(self.data) > self.MAX_URLS:
			oldest = sorted(self.data, key=lambda u: self.data[u].get("date", ""))
			for u in oldest[:len(self.data) - self.MAX_URLS]:
				self.data.pop(u, None)
		self.save()


def compareWithPrevious(pageResult, entry):
	"""Bulgulara yeni/devam durumu verir; düzelenleri pageResult.fixedFindings'e yazar."""
	auto = pageResult.autoFindings
	if not entry:
		for f in auto:
			f.status = ""
		pageResult.fixedFindings = []
		pageResult.previousDate = None
		pageResult.previousScore = None
		return
	if all(isinstance(d, dict) and d.get("items") for d in entry["findings"]):
		pageResult.fixedFindings = _compareElements(auto, entry["findings"])
	else:
		pageResult.fixedFindings = _compareKeys(auto, entry["findings"])
	# A score from a version that calculated it differently would look like progress or regression.
	comparable = isinstance(entry.get("score"), int) and entry.get("scoreVersion") == SCORE_VERSION
	pageResult.previousScore = entry["score"] if comparable else None
	try:
		pageResult.previousDate = datetime.datetime.fromisoformat(entry.get("date", ""))
	except ValueError:
		pageResult.previousDate = datetime.datetime.now()


def _fixedFinding(d, detail):
	return Finding(
		d.get("severity") if d.get("severity") in SEVERITY_ORDER else MINOR,
		"fixed", d.get("title") or _("Issue"), d.get("wcag") or "-", detail, "",
		context=d.get("context") or "", status="duzeldi",
	)


def _compareElements(auto, previous):
	"""Compares element by element, so a changed class name, heading or group size does not look like a new issue."""
	old = [(i, fp) for i, d in enumerate(previous) for fp in d["items"]]
	new = [(f, fp) for f in auto for fp in fingerprints(f)]
	oldMatched, newMatched = matchFingerprints([fp for _i, fp in old], [fp for _f, fp in new])
	matched = {}
	for j, (f, _fp) in enumerate(new):
		matched.setdefault(id(f), [0, 0])[0 if j in newMatched else 1] += 1
	for f in auto:
		kept, added = matched[id(f)]
		f.status = "devam" if kept else "yeni"
		if kept and added:
			# Translators: added to a grouped finding that was already present, when it now affects more elements.
			f.detail += " " + _("{count} of these elements were not affected in the previous scan.").format(count=added)
	fixedCount = {}
	for j, (i, _fp) in enumerate(old):
		if j not in oldMatched:
			fixedCount[i] = fixedCount.get(i, 0) + 1
	fixed = []
	for i, count in sorted(fixedCount.items()):
		d = previous[i]
		total = len(d["items"])
		if count == total:
			fixed.append(_fixedFinding(d, _("Present in the previous scan, not found in this one.")))
			continue
		# Translators: a repeated issue that was fixed on some of its elements, e.g. "Fixed on 2 of 3 elements".
		part = _("Fixed on {fixed} of {total} elements").format(fixed=count, total=total)
		x = _fixedFinding(d, part + ".")
		x.context = "%s — %s" % (part, x.context) if x.context else part
		fixed.append(x)
	return sortFindings(fixed)


def _compareKeys(auto, previous):
	"""Comparison with a scan stored by version 1.0.0, which kept only exact keys."""
	prev = {}
	for d in previous:
		if isinstance(d, dict) and d.get("key"):
			prev[d["key"]] = d
	current = set()
	for f in auto:
		f.status = "devam" if f.key in prev else "yeni"
		current.add(f.key)
	fixed = []
	for key, d in prev.items():
		if key in current:
			continue
		fixed.append(_fixedFinding(d, _("Present in the previous scan, not found in this one.")))
	return sortFindings(fixed)
