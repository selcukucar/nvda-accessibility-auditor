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

from .rules import MINOR, SEVERITY_ORDER, Finding, PageData, sortFindings

MANUAL = "manual"
LIVE = "live"
NEW = "new"
FIXED = "fixed"


def hostOf(url):
	host = re.sub(r"^[a-z][a-z0-9+.-]*://", "", url or "", flags=re.I).split("/")[0].split("?")[0]
	return host.lower()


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
		if ti is not None:
			for p in self.pages:
				if p.ti is ti:
					return p
		if url:
			for p in self.pages:
				if p.page.url == url:
					return p
		if not url and title:
			for p in self.pages:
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
	"""Yanlış pozitif olarak işaretlenen bulguları site bazında kalıcı saklar."""

	def __init__(self, path):
		self.path = path
		self.data = {}
		try:
			with open(path, encoding="utf-8") as f:
				loaded = json.load(f)
			if isinstance(loaded, dict):
				self.data = {k: list(v) for k, v in loaded.items() if isinstance(v, list)}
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

	def isIgnored(self, host, key):
		return key in self.data.get(host, [])

	def setIgnored(self, host, key, value):
		keys = self.data.setdefault(host, [])
		if value and key not in keys:
			keys.append(key)
		elif not value and key in keys:
			keys.remove(key)
		if not keys:
			self.data.pop(host, None)
		self.save()

	def apply(self, pageResult):
		for f in pageResult.findings:
			f.ignored = self.isIgnored(pageResult.host, f.key)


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
			"findings": [
				{"key": f.key, "title": f.title, "severity": f.severity, "wcag": f.wcag, "context": f.context}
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
	prev = {}
	for d in entry["findings"]:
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
		sev = d.get("severity") if d.get("severity") in SEVERITY_ORDER else MINOR
		fixed.append(Finding(
			sev, "fixed", d.get("title") or _("Issue"), d.get("wcag") or "-",
			_("Present in the previous scan, not found in this one."), "",
			context=d.get("context") or "", status="duzeldi",
		))
	pageResult.fixedFindings = sortFindings(fixed)
	pageResult.previousScore = entry.get("score") if isinstance(entry.get("score"), int) else None
	try:
		pageResult.previousDate = datetime.datetime.fromisoformat(entry.get("date", ""))
	except ValueError:
		pageResult.previousDate = datetime.datetime.now()
