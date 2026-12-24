# -*- coding: utf-8 -*-
# Accessibility Auditor - HTML report, CSV and ticket text
# Copyright (C) 2026 Selçuk Uçar <info@selcukucar.com>

import csv
import datetime
import io
from html import escape

try:
	import addonHandler
	addonHandler.initTranslation()
except ImportError:
	def _(s):
		return s

from . import checklist, rules

try:
	import languageHandler
	REPORT_LANG = languageHandler.getLanguage().split("_")[0] or "en"
except Exception:
	REPORT_LANG = "en"

from .rules import (
	INVENTORY_KINDS, SEVERITY_LABELS, SEVERITY_ORDER, countByCriterion, countBySeverity,
	describeLocator, elementSummary, findingsByElement, limitationText, summaryText, wcagDisplay, wcagLabel, wcagShort, WCAG_NAMES,
)


def statusLabel(status):
	return {
		# Translators: status of an issue compared with the previous scan.
		"yeni": _("New (not in the previous scan)"),
		# Translators: status of an issue compared with the previous scan.
		"devam": _("Also present in the previous scan"),
		# Translators: status of an issue compared with the previous scan.
		"duzeldi": _("Fixed"),
	}.get(status, "")


def sourceLabel(x):
	# Translators: where an issue came from.
	if x.isManual:
		return _("Added manually")
	if x.isLive:
		# Translators: source of a finding recorded while browsing.
		return _("Live monitoring")
	return _("Automatic check")


CSS = """
body{font-family:Segoe UI,Arial,sans-serif;line-height:1.5;max-width:64rem;margin:2rem auto;padding:0 1rem;color:#1a1a1a}
h1{font-size:1.8rem}h2{margin-top:3rem;border-bottom:3px solid #333}h3{margin-top:2rem;border-bottom:1px solid #ccc}
table{border-collapse:collapse;margin:1rem 0}th,td{border:1px solid #999;padding:.35rem .7rem;text-align:left;vertical-align:top}
caption{text-align:left;font-weight:bold;padding:.3rem 0}
.finding{border-left:6px solid #888;padding:.5rem 1rem;margin:1rem 0;background:#f7f7f7}
.kritik{border-color:#b00020}.ciddi{border-color:#c75000}.orta{border-color:#8a6d00}.dusuk{border-color:#3d5a80}
code{background:#eee;padding:.1rem .3rem;word-break:break-word}dt{font-weight:bold}dd{margin:0 0 .5rem 0}
.bad{color:#b00020;font-weight:bold}
"""


def elementLine(el):
	if el is None:
		return ""
	name = (el.name or "").strip()
	# Translators: element description, e.g. "button; accessible name: (empty)".
	return _("{role}; accessible name: {name}").format(
		role=el.roleLabel or "-", name="'%s'" % name if name else _("(empty)"))


def _inventory(w, p, anchorPrefix):
	byEl = findingsByElement(p.findings)
	w("<h3>%s</h3>" % escape(_("Element inventory")))
	w("<p>%s</p>" % escape(_("All elements NVDA found on the page, with their accessible names. "
	                         "Use it to judge whether names really describe their purpose, for example image alt texts.")))
	for kind, label in INVENTORY_KINDS:
		els = p.page.get(kind)
		if not els:
			continue
		w('<table id="%s-%s"><caption>%s (%d)</caption><thead><tr>' % (anchorPrefix, kind, escape(label), len(els)))
		w('<th scope="col">#</th><th scope="col">%s</th><th scope="col">%s</th><th scope="col">%s</th></tr></thead><tbody>' % (
			escape(_("Element")), escape(_("In code")), escape(_("Issues"))))
		for i, el in enumerate(els, 1):
			issues = byEl.get(id(el), [])
			issueText = "; ".join("%s: %s" % (SEVERITY_LABELS[x.severity], x.title) for x in issues)
			w("<tr><td>%d</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
				i, escape(elementSummary(el)),
				"<code>%s</code>" % escape(_loc(el)) if _loc(el) else "",
				'<span class="bad">%s</span>' % escape(issueText) if issueText else escape(_("None found"))))
		w("</tbody></table>")


def _loc(el):
	return describeLocator(el)


def _included(findings, minSeverity):
	limit = SEVERITY_ORDER.get(minSeverity, SEVERITY_ORDER["dusuk"])
	return [f for f in findings if SEVERITY_ORDER[f.severity] <= limit]


def minSeverityNote(minSeverity):
	if SEVERITY_ORDER.get(minSeverity, 3) >= 3:
		return ""
	# Translators: note in reports when lower severities are excluded, e.g. "Only findings of severity Serious and above are included."
	return _("Only findings of severity {severity} and above are included.").format(severity=SEVERITY_LABELS[minSeverity])


def buildReport(pages, nvdaVersion="", addonVersion="", includeInventory=True, minSeverity="dusuk", reporter="", project=""):
	"""pages: list of session.PageResult"""
	now = datetime.datetime.now()
	allActive = [f for p in pages for f in _included(p.active, minSeverity)]
	ignoredTotal = sum(p.ignoredCount for p in pages)
	single = len(pages) == 1
	out = []
	w = out.append
	# Translators: report scope when several pages were scanned.
	docTitle = pages[0].label if single else _("{count} pages").format(count=len(pages))
	w('<!DOCTYPE html><html lang="%s"><head><meta charset="utf-8">' % REPORT_LANG)
	w("<title>%s</title>" % escape(_("Accessibility report - {scope}").format(scope=docTitle)))
	w("<style>%s</style></head><body>" % CSS)
	w("<header><h1>%s</h1><dl>" % escape(_("Accessibility audit report")))
	if project:
		w("<dt>%s</dt><dd>%s</dd>" % (escape(_("Project")), escape(project)))
	w("<dt>%s</dt><dd>%s</dd>" % (escape(_("Scope")), escape(docTitle)))
	if reporter:
		w("<dt>%s</dt><dd>%s</dd>" % (escape(_("Prepared by")), escape(reporter)))
	w("<dt>%s</dt><dd>%s</dd>" % (escape(_("Date")), now.strftime("%d.%m.%Y %H:%M")))
	tool = "%s %s" % (_("Accessibility Auditor"), addonVersion)
	if nvdaVersion:
		tool += ", NVDA %s" % nvdaVersion
	w("<dt>%s</dt><dd>%s</dd>" % (escape(_("Tool")), escape(tool.strip())))
	w("</dl></header><main>")

	w('<h2 id="summary">%s</h2>' % escape(_("Summary")))
	w("<p>%s</p>" % escape(summaryText(allActive)))
	w("<table><caption>%s</caption><thead><tr>" % escape(_("Issues by page and severity")))
	w('<th scope="col">%s</th>' % escape(_("Page")))
	for s in SEVERITY_ORDER:
		w('<th scope="col">%s</th>' % escape(SEVERITY_LABELS[s]))
	w('<th scope="col">%s</th><th scope="col">%s</th></tr></thead><tbody>' % (escape(_("Total")), escape(_("Score"))))
	for i, p in enumerate(pages, 1):
		pa = _included(p.active, minSeverity)
		c = countBySeverity(pa)
		w('<tr><th scope="row"><a href="#page%d">%s</a></th>' % (i, escape(p.label)))
		for s in SEVERITY_ORDER:
			w("<td>%d</td>" % c[s])
		w("<td>%d</td>" % len(pa))
		scored = p.scannedAt and not p.page.failed  # the score of an incomplete scan would be too good
		scoreCell = "%d" % p.score if scored else "-"
		if scored and p.previousScore is not None:
			scoreCell += " (%s %d)" % (_("previous"), p.previousScore)
		w("<td>%s</td></tr>" % escape(scoreCell))
	w("</tbody></table>")
	w("<p>%s</p>" % escape(_(
		"The score (0-100) summarises the automatic findings: each issue lowers it by its severity weight (critical 8, serious 4, "
		"moderate 1.5, minor 0.5), and repeated occurrences lower it a little more. It helps to follow progress over time; "
		"it is not a measure of WCAG conformance.")))

	crit = countByCriterion(allActive)
	if crit:
		w("<table><caption>%s</caption><thead><tr>" % escape(_("Issues by WCAG success criterion")))
		w('<th scope="col">%s</th><th scope="col">%s</th><th scope="col">%s</th></tr></thead><tbody>' % (
			escape(_("Criterion")), escape(_("Name")), escape(_("Issues"))))
		for n, cnt in crit:
			w('<tr><th scope="row">%s</th><td>%s</td><td>%d</td></tr>' % (escape(n), escape(WCAG_NAMES.get(n, "")), cnt))
		w("</tbody></table>")

	w("<p>%s</p>" % escape(_(
		"Automatic findings are based on the accessibility information NVDA received from the page; manually added findings "
		"come from the tester. Automatic checks catch only part of the issues; also apply the manual checklist at the end of the report.")))
	if minSeverityNote(minSeverity):
		w("<p><strong>%s</strong></p>" % escape(minSeverityNote(minSeverity)))
	if ignoredTotal:
		w("<p>%s</p>" % escape(_("{count} findings were marked as false positives or out of scope and are not included.").format(count=ignoredTotal)))

	n = 0
	for i, p in enumerate(pages, 1):
		w('<h2 id="page%d">%s</h2>' % (i, escape(p.label)))
		if p.page.url:
			w('<p>%s <a href="%s">%s</a></p>' % (escape(_("Address:")), escape(p.page.url, True), escape(p.page.url)))
		if p.page.truncated:
			w("<p><strong>%s</strong> %s</p>" % (escape(_("Note:")), escape(
				_("The page is very large; only part of these element types was scanned: {types}.").format(types=", ".join(p.page.truncated)))))
		if limitationText(p.page):
			w("<p><strong>%s</strong> %s</p>" % (escape(_("Note:")), escape(limitationText(p.page))))
		if rules.incompleteText(p.page):
			w("<p><strong>%s</strong> %s</p>" % (escape(_("Note:")), escape(rules.incompleteText(p.page))))
		if rules.unreadableText(p.page):
			w("<p><strong>%s</strong> %s</p>" % (escape(_("Note:")), escape(rules.unreadableText(p.page))))
		if p.comparisonText():
			w("<p>%s</p>" % escape(p.comparisonText()))
		active = _included(p.active, minSeverity)
		if not active:
			w("<p>%s</p>" % escape(_("No findings to report on this page.")))
			if p.scannedAt and rules.checkedText(p.page):
				w("<p>%s</p>" % escape(rules.checkedText(p.page)))
		for s in SEVERITY_ORDER:
			group = [x for x in active if x.severity == s]
			if not group:
				continue
			w("<h3>%s (%d)</h3>" % (escape(SEVERITY_LABELS[s]), len(group)))
			for x in group:
				n += 1
				w('<section class="finding %s">' % s)
				w("<h4>%d. %s</h4><dl>" % (n, escape(x.title)))
				w("<dt>%s</dt><dd>%s</dd>" % (escape(_("WCAG success criterion")), escape(wcagDisplay(x.wcag))))
				w("<dt>%s</dt><dd>%s</dd>" % (escape(_("Source")), escape(sourceLabel(x))))
				if statusLabel(x.status):
					w("<dt>%s</dt><dd>%s</dd>" % (escape(_("Status")), escape(statusLabel(x.status))))
				if x.context:
					w("<dt>%s</dt><dd>%s</dd>" % (escape(_("Location")), escape(x.context)))
				if x.element is not None:
					w("<dt>%s</dt><dd>%s</dd>" % (escape(_("Element")), escape(elementLine(x.element))))
					w("<dt>%s</dt><dd>%s</dd>" % (escape(_("Passed to NVDA")), escape(x.element.nvdaOutput or _("(nothing)"))))
				if x.locator:
					w("<dt>%s</dt><dd><code>%s</code></dd>" % (escape(_("In code")), escape(x.locator)))
				if x.instances:
					w("<dt>%s</dt><dd>%d" % (escape(_("Affected elements")), x.count))
					w("<details><summary>%s</summary><ol>" % escape(_("Show all")))
					for el in x.instances:
						w("<li>%s</li>" % escape(elementSummary(el)))
					w("</ol></details></dd>")
				w("<dt>%s</dt><dd>%s</dd>" % (escape(_("Problem")), escape(x.detail)))
				if x.fix:
					w("<dt>%s</dt><dd>%s</dd>" % (escape(_("Suggested fix")), escape(x.fix)))
				w("</dl></section>")
		if p.fixedFindings:
			w("<h3>%s (%d)</h3><ul>" % (escape(_("Fixed since the previous scan")), len(p.fixedFindings)))
			for x in p.fixedFindings:
				extra = (" — " + x.context) if x.context else ""
				w("<li>%s: %s (%s)%s</li>" % (escape(SEVERITY_LABELS[x.severity]), escape(x.title), escape(wcagShort(x.wcag)), escape(extra)))
			w("</ul>")
		if p.checklist:
			w("<h3>%s</h3>" % escape(_("Manual checklist")))
			w("<p>%s</p>" % escape(checklist.summaryText(p.checklist)))
			w('<table><thead><tr><th scope="col">%s</th><th scope="col">%s</th><th scope="col">%s</th><th scope="col">%s</th></tr></thead><tbody>' % (
				escape(_("Criterion")), escape(_("Check")), escape(_("Result")), escape(_("Note"))))
			for crit, title, how in checklist.items():
				res = p.checklist.get(crit) or {}
				st = res.get("status", checklist.NOT_TESTED)
				cls = ' class="bad"' if st == checklist.FAIL else ""
				w('<tr><th scope="row">%s</th><td>%s</td><td%s>%s</td><td>%s</td></tr>' % (
					escape(wcagLabel(crit)), escape(title), cls, escape(checklist.statusLabel(st)), escape(res.get("note", ""))))
			w("</tbody></table>")
		if includeInventory and any(p.page.get(k) for k, _l in INVENTORY_KINDS):
			_inventory(w, p, "page%d" % i)

	untested = [it for it in checklist.items()
	            if all((p.checklist.get(it[0]) or {}).get("status", checklist.NOT_TESTED) == checklist.NOT_TESTED for p in pages)]
	if untested:
		w('<h2 id="manual">%s</h2>' % escape(_("To be checked manually")))
		w("<p>%s</p><ul>" % escape(_("The following cannot be checked automatically and were not tested in the manual checklist. "
		                             "They must be tested by a person.")))
		for crit, title, how in untested:
			w("<li><strong>%s (%s):</strong> %s</li>" % (escape(title), escape(wcagLabel(crit)), escape(how)))
		w("</ul>")
	w("</main></body></html>")
	return "\n".join(out)


def csvColumns():
	return [
		_("Summary"), _("Severity"), _("WCAG"), _("Page"), _("Address"), _("Location"), _("Element"),
		_("Passed to NVDA"), _("In code"), _("Problem"), _("Suggested fix"), _("Source"), _("Status"), _("Affected elements"),
	]


def _row(p, x):
	return [
		"[%s] %s" % (_("Accessibility"), x.title),
		SEVERITY_LABELS[x.severity],
		wcagDisplay(x.wcag),
		p.page.title or "",
		p.page.url or "",
		x.context or "",
		elementLine(x.element),
		x.element.nvdaOutput if x.element is not None else "",
		x.locator,
		x.detail,
		x.fix or "",
		sourceLabel(x),
		statusLabel(x.status) if x.status in ("yeni", "devam") else "",
		x.count,
	]


def buildCsv(pages, delimiter=",", minSeverity="dusuk"):
	buf = io.StringIO()
	wr = csv.writer(buf, delimiter=delimiter, lineterminator="\r\n")
	wr.writerow(csvColumns())
	for p in pages:
		for x in _included(p.active, minSeverity):
			wr.writerow(_row(p, x))
	return buf.getvalue()


def ticketText(p, x):
	"""Text ready to paste into Jira / Azure DevOps."""
	lines = [
		"[%s][%s] %s" % (_("Accessibility"), SEVERITY_LABELS[x.severity], x.title),
		"",
		"%s %s" % (_("Page:"), p.label),
	]
	if p.page.url:
		lines.append("%s %s" % (_("Address:"), p.page.url))
	lines.append("WCAG: %s" % wcagDisplay(x.wcag))
	if x.context:
		lines.append("%s %s" % (_("Location:"), x.context))
	if x.element is not None:
		lines.append("%s %s" % (_("Element:"), elementLine(x.element)))
		lines.append("%s %s" % (_("Actual (passed to NVDA):"), x.element.nvdaOutput or _("(nothing)")))
	if x.locator:
		lines.append("%s %s" % (_("In code:"), x.locator))
	if x.instances:
		lines.append("%s %d" % (_("Affected elements:"), x.count))
	lines += ["", _("Problem:"), x.detail]
	if x.fix:
		lines += ["", _("Expected / suggested fix:"), x.fix]
	lines += ["", "%s %s" % (_("Source:"), sourceLabel(x) if (x.isManual or x.isLive) else _("Accessibility Auditor (NVDA) automatic check"))]
	return "\n".join(lines)


def elementText(p, el, findings):
	"""Inventory element as text (clipboard)."""
	lines = [elementSummary(el), "%s %s" % (_("Page:"), p.label)]
	if p.page.url:
		lines.append("%s %s" % (_("Address:"), p.page.url))
	lines.append("%s %s" % (_("Element:"), elementLine(el)))
	lines.append("%s %s" % (_("Passed to NVDA:"), el.nvdaOutput or _("(nothing)")))
	if _loc(el):
		lines.append("%s %s" % (_("In code:"), _loc(el)))
	if findings:
		lines += ["", _("Issues:")] + ["- %s: %s (%s)" % (SEVERITY_LABELS[x.severity], x.title, wcagShort(x.wcag)) for x in findings]
	raw = ["%s=%s" % (k, v) for k, v in sorted((el.attrs or {}).items()) if not k.startswith("_")]
	if raw:
		# Translators: technical attributes of an element, shown in the inventory details.
		lines += ["", _("Technical attributes:"), "; ".join(raw)]
	diag = ["%s=%s" % (k[1:], v) for k, v in sorted((el.attrs or {}).items()) if k.startswith("_")]
	if diag:
		lines += ["", "Diagnostics:", "; ".join(diag)]
	return "\n".join(lines)
