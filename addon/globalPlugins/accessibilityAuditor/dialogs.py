# -*- coding: utf-8 -*-
# Accessibility Auditor - dialogs
# Copyright (C) 2026 Selçuk Uçar <info@selcukucar.com>

import addonHandler
import ui
import wx

from . import checklist, messages, report, rules
from .session import FIXED, LIVE, MANUAL, NEW

addonHandler.initTranslation()


def filters():
	return [
		# Translators: filter in the results dialog.
		(_("All"), None),
		(rules.SEVERITY_LABELS[rules.CRITICAL], rules.CRITICAL),
		(rules.SEVERITY_LABELS[rules.SERIOUS], rules.SERIOUS),
		(rules.SEVERITY_LABELS[rules.MODERATE], rules.MODERATE),
		(rules.SEVERITY_LABELS[rules.MINOR], rules.MINOR),
		# Translators: filter in the results dialog.
		(_("Added manually"), MANUAL),
		# Translators: filter in the results dialog.
		(_("Live monitoring"), LIVE),
		# Translators: filter in the results dialog.
		(_("New (compared with previous scan)"), NEW),
		# Translators: filter in the results dialog.
		(_("Fixed (compared with previous scan)"), FIXED),
	]


SEVERITIES = list(rules.SEVERITY_ORDER)


def _labeled(parent, sizer, label, ctrl, proportion=0):
	sizer.Add(wx.StaticText(parent, label=label), 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
	sizer.Add(ctrl, proportion, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)


def findingLine(x):
	prefix = ""
	if x.status == "yeni":
		# Translators: prefix of a new finding in the list.
		prefix += _("[New]") + " "
	elif x.status == "duzeldi":
		# Translators: prefix of a fixed finding in the list.
		prefix += _("[Fixed]") + " "
	if x.ignored:
		# Translators: prefix of an ignored finding in the list.
		prefix += _("[Ignored]") + " "
	if x.isManual:
		# Translators: prefix of a manually added finding in the list.
		prefix += _("[Manual]") + " "
	elif x.isLive:
		# Translators: prefix of a finding recorded by live monitoring.
		prefix += _("[Live]") + " "
	parts = ["%s%s: %s" % (prefix, rules.SEVERITY_LABELS[x.severity], x.title)]
	if x.instances:
		# Translators: in the findings list, number of elements a grouped finding affects.
		loc = rules.describeLocator(x.element)
		part = _("{count} elements").format(count=x.count)
		parts.append(part + (", " + loc if loc else ""))
	elif x.element is not None and x.element.kind != "consent":
		parts.append(rules.describeElement(x.element))
	if x.context:
		parts.append(x.context)
	return " — ".join(parts) + " (%s)" % rules.wcagShort(x.wcag)


def findingDetail(x):
	lines = [
		"%s %s" % (_("Severity:"), rules.SEVERITY_LABELS[x.severity]),
		"WCAG: %s" % rules.wcagDisplay(x.wcag),
		"%s %s" % (_("Source:"), report.sourceLabel(x)),
	]
	if report.statusLabel(x.status):
		lines.append("%s %s" % (_("Status:"), report.statusLabel(x.status)))
	if x.context:
		lines.append("%s %s" % (_("Location:"), x.context))
	if x.element is not None:
		lines.append("%s %s" % (_("Element:"), report.elementLine(x.element)))
		lines.append("%s %s" % (_("Passed to NVDA:"), x.element.nvdaOutput or _("(nothing)")))
	if x.locator:
		lines.append("%s %s" % (_("In code:"), x.locator))
	if x.instances:
		lines.append(_("Affected elements: {count} (Go to element moves to the first one; see the inventory for all).").format(count=x.count))
	lines += ["", "%s %s" % (_("Problem:"), x.detail)]
	if x.fix:
		lines += ["", "%s %s" % (_("Fix:"), x.fix)]
	return "\n".join(lines)


def elementLine(el, issues):
	line = rules.elementSummary(el)
	if issues:
		worst = min(issues, key=lambda x: rules.SEVERITY_ORDER[x.severity])
		# Translators: inventory line suffix, e.g. "— Critical: Button without a name (+1 more)".
		suffix = "%s: %s" % (rules.SEVERITY_LABELS[worst.severity], worst.title)
		if len(issues) > 1:
			suffix += " " + _("(+{count} more)").format(count=len(issues) - 1)
		line += " — " + suffix
	return line


class ResultsDialog(wx.Dialog):
	"""Single instance; hidden, not destroyed, when closed."""

	def __init__(self, parent, plugin):
		super().__init__(
			parent,
			# Translators: title of the results dialog.
			title=_("Accessibility Auditor"),
			style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER,
		)
		self.plugin = plugin
		self.view = []
		self.emptyText = ""
		self.FILTERS = filters()
		main = wx.BoxSizer(wx.VERTICAL)

		top = wx.FlexGridSizer(cols=2, vgap=4, hgap=6)
		top.AddGrowableCol(1)
		# Translators: label of the page selector.
		top.Add(wx.StaticText(self, label=_("&Page:")), 0, wx.ALIGN_CENTER_VERTICAL)
		self.pageChoice = wx.Choice(self, size=(420, -1))
		top.Add(self.pageChoice, 1, wx.EXPAND)
		# Translators: label of the view selector (findings or an element inventory).
		top.Add(wx.StaticText(self, label=_("&View:")), 0, wx.ALIGN_CENTER_VERTICAL)
		self.viewChoice = wx.Choice(self)
		top.Add(self.viewChoice, 1, wx.EXPAND)
		# Translators: label of the filter selector.
		top.Add(wx.StaticText(self, label=_("&Filter:")), 0, wx.ALIGN_CENTER_VERTICAL)
		self.filterChoice = wx.Choice(self, choices=[f[0] for f in self.FILTERS])
		self.filterChoice.SetSelection(0)
		top.Add(self.filterChoice, 1, wx.EXPAND)
		main.Add(top, 0, wx.EXPAND | wx.ALL, 8)

		# Translators: checkbox in the results dialog.
		self.showIgnored = wx.CheckBox(self, label=_("Show &ignored findings"))
		main.Add(self.showIgnored, 0, wx.LEFT | wx.RIGHT, 8)

		self.summary = wx.TextCtrl(self, style=wx.TE_READONLY | wx.TE_MULTILINE | wx.TE_NO_VSCROLL | wx.BORDER_NONE, size=(820, 44))
		# Translators: label of the summary text.
		_labeled(self, main, _("&Summary:"), self.summary)

		self.list = wx.ListBox(self, size=(820, 280))
		# Translators: label of the list in the results dialog.
		self.listLabel = wx.StaticText(self, label=_("&Results:"))
		main.Add(self.listLabel, 0, wx.LEFT | wx.RIGHT | wx.TOP, 8)
		main.Add(self.list, 1, wx.EXPAND | wx.LEFT | wx.RIGHT, 8)
		self.detail = wx.TextCtrl(self, style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2, size=(820, 200))
		# Translators: label of the detail text.
		_labeled(self, main, _("&Details:"), self.detail, 1)

		row1 = wx.BoxSizer(wx.HORIZONTAL)
		# Translators: button in the results dialog.
		self.goBtn = wx.Button(self, label=_("&Go to element"))
		# Translators: button in the results dialog.
		self.copyBtn = wx.Button(self, label=_("&Copy to clipboard"))
		# Translators: button in the results dialog.
		self.ignoreBtn = wx.Button(self, label=_("Ign&ore"))
		# Translators: button in the results dialog.
		self.deleteBtn = wx.Button(self, label=_("Dele&te"))
		for b in (self.goBtn, self.copyBtn, self.ignoreBtn, self.deleteBtn):
			row1.Add(b, 0, wx.ALL, 4)
		main.Add(row1, 0, wx.LEFT | wx.TOP, 4)

		row2 = wx.BoxSizer(wx.HORIZONTAL)
		# Translators: button in the results dialog.
		self.htmlBtn = wx.Button(self, label=_("&HTML report"))
		# Translators: button in the results dialog.
		self.csvBtn = wx.Button(self, label=_("E&xport CSV"))
		# Translators: button in the results dialog.
		self.checklistBtn = wx.Button(self, label=_("Manual chec&klist..."))
		# Translators: button in the results dialog.
		self.newBtn = wx.Button(self, label=_("&New session"))
		# Translators: button in the results dialog.
		closeBtn = wx.Button(self, wx.ID_CANCEL, label=_("Clos&e"))
		for b in (self.htmlBtn, self.csvBtn, self.checklistBtn, self.newBtn, closeBtn):
			row2.Add(b, 0, wx.ALL, 4)
		main.Add(row2, 0, wx.LEFT | wx.BOTTOM, 4)

		self.goBtn.SetDefault()
		self.SetEscapeId(wx.ID_CANCEL)

		self.pageChoice.Bind(wx.EVT_CHOICE, lambda e: self.refresh(keepSelection=False))
		self.viewChoice.Bind(wx.EVT_CHOICE, lambda e: self.refresh(keepSelection=False))
		self.filterChoice.Bind(wx.EVT_CHOICE, lambda e: self.refresh(keepSelection=False))
		self.showIgnored.Bind(wx.EVT_CHECKBOX, lambda e: self.refresh())
		self.list.Bind(wx.EVT_LISTBOX, self.onSelect)
		self.list.Bind(wx.EVT_LISTBOX_DCLICK, self.onGo)
		self.goBtn.Bind(wx.EVT_BUTTON, self.onGo)
		self.copyBtn.Bind(wx.EVT_BUTTON, self.onCopy)
		self.ignoreBtn.Bind(wx.EVT_BUTTON, self.onIgnore)
		self.deleteBtn.Bind(wx.EVT_BUTTON, self.onDelete)
		self.htmlBtn.Bind(wx.EVT_BUTTON, lambda e: self.plugin.saveHtml())
		self.csvBtn.Bind(wx.EVT_BUTTON, lambda e: self.plugin.saveCsv())
		self.newBtn.Bind(wx.EVT_BUTTON, self.onNewSession)
		self.checklistBtn.Bind(wx.EVT_BUTTON, self.onChecklist)
		closeBtn.Bind(wx.EVT_BUTTON, lambda e: self.Hide())
		self.Bind(wx.EVT_CLOSE, lambda e: self.Hide())

		self.SetSizerAndFit(main)
		self.CentreOnScreen()

	# ------------------------------------------------------------ state

	@property
	def pageResult(self):
		pages = self.plugin.session.pages
		i = self.pageChoice.GetSelection()
		if not pages or i == wx.NOT_FOUND or i >= len(pages):
			return None
		return pages[i]

	@property
	def inventoryKind(self):
		"""None in findings view, otherwise the element kind of the inventory."""
		i = self.viewChoice.GetSelection()
		if i <= 0 or i > len(rules.INVENTORY_KINDS):
			return None
		return rules.INVENTORY_KINDS[i - 1][0]

	@property
	def filterKey(self):
		return self.FILTERS[max(0, self.filterChoice.GetSelection())][1]

	def current(self):
		i = self.list.GetSelection()
		if i == wx.NOT_FOUND or i >= len(self.view):
			return None
		return self.view[i]

	def showFindings(self):
		self.viewChoice.SetSelection(0)

	def selectFinding(self, finding):
		if self.inventoryKind is None and finding in self.view:
			self.list.SetSelection(self.view.index(finding))
			self.onSelect(None)

	def _viewChoices(self, pr):
		# Translators: view showing the findings.
		items = [_("Findings ({count})").format(count=len(pr.active) if pr else 0)]
		for kind, label in rules.INVENTORY_KINDS:
			count = len(pr.page.get(kind)) if pr else 0
			items.append("%s (%d)" % (label, count))
		return items

	def refresh(self, selectPage=None, keepSelection=True):
		pages = self.plugin.session.pages
		prevPage = selectPage or self.pageResult
		prevItem = self.current() if keepSelection else None
		prevIndex = self.list.GetSelection() if keepSelection else 0
		viewIndex = max(0, self.viewChoice.GetSelection())

		self.pageChoice.Set([p.label for p in pages])
		if pages:
			self.pageChoice.SetSelection(pages.index(prevPage) if prevPage in pages else len(pages) - 1)
		pr = self.pageResult
		self.viewChoice.Set(self._viewChoices(pr))
		self.viewChoice.SetSelection(viewIndex)
		kind = self.inventoryKind
		self.filterChoice.Enable(kind is None)
		self.showIgnored.Enable(kind is None)

		if pr is None:
			self.view = []
			self.summary.SetValue(_("No page has been scanned in this session yet."))
			lines = []
		elif kind is None:
			self.view = pr.visible(self.showIgnored.GetValue(), self.filterKey)
			lines = [findingLine(x) for x in self.view]
			self.summary.SetValue(self._summary(pr, pages))
		else:
			self.view = list(pr.page.get(kind))
			byEl = rules.findingsByElement(pr.findings)
			lines = ["%d/%d. %s" % (i, len(self.view), elementLine(el, byEl.get(id(el), [])))
			         for i, el in enumerate(self.view, 1)]
			withIssues = sum(1 for el in self.view if byEl.get(id(el)))
			# Translators: summary of an inventory view.
			self.summary.SetValue(_("{count} elements, {issues} of them with issues.").format(count=len(self.view), issues=withIssues))

		if pr is not None and kind is None:
			self.emptyText = pr.emptyText(self.filterKey)
		else:
			# Translators: shown when the list is empty.
			self.emptyText = _("Nothing to show in this view.")
		self.list.Set(lines or [self.emptyText])
		if self.view:
			if prevItem in self.view:
				self.list.SetSelection(self.view.index(prevItem))
			else:
				self.list.SetSelection(min(max(prevIndex, 0), len(self.view) - 1))
		else:
			self.list.SetSelection(0)
		self.onSelect(None)
		self.Layout()

	def _summary(self, pr, pages):
		text = rules.resultText(pr.page, pr.active, scanned=pr.scannedAt is not None)
		if not pr.page.failed:
			text = rules.scoreText(pr.score, pr.previousScore) + " " + text
		if rules.limitationText(pr.page):
			text += " " + rules.limitationText(pr.page)
		if rules.unreadableText(pr.page):
			text += " " + rules.unreadableText(pr.page)
		manual = len([f for f in pr.manualFindings if not f.ignored])
		if manual:
			text += " " + _("Including {count} added manually.").format(count=manual)
		if pr.ignoredCount:
			text += " " + _("{count} ignored.").format(count=pr.ignoredCount)
		if pr.comparisonText():
			text += " " + pr.comparisonText()
		if pr.checklist:
			text += " " + checklist.summaryText(pr.checklist)
		if len(pages) > 1:
			text += " " + _("Session: {pages} pages, {count} findings in total.").format(
				pages=len(pages), count=self.plugin.session.totalActive)
		return text

	def _issuesFor(self, el):
		pr = self.pageResult
		if pr is None:
			return []
		return rules.findingsByElement(pr.findings).get(id(el), [])

	def _updateButtons(self):
		item = self.current()
		has = item is not None
		inventory = self.inventoryKind is not None
		if inventory:
			self.goBtn.Enable(has and item.ref is not None)
			self.ignoreBtn.Enable(False)
			self.deleteBtn.Enable(False)
			self.ignoreBtn.SetLabel(_("Ign&ore"))
		else:
			self.goBtn.Enable(has and item.element is not None and item.element.ref is not None)
			self.ignoreBtn.Enable(has and item.status != "duzeldi")
			self.ignoreBtn.SetLabel(_("Und&o ignore") if has and item.ignored else _("Ign&ore"))
			self.deleteBtn.Enable(has and (item.isManual or item.isLive))
		self.copyBtn.Enable(has)
		anyPages = bool(self.plugin.session.pages)
		self.htmlBtn.Enable(anyPages)
		self.csvBtn.Enable(anyPages)
		self.newBtn.Enable(anyPages)
		self.checklistBtn.Enable(self.pageResult is not None)

	# ------------------------------------------------------------ events

	def onSelect(self, evt):
		item = self.current()
		if item is None:
			self.detail.SetValue(self.emptyText)
		elif self.inventoryKind is None:
			self.detail.SetValue(findingDetail(item))
		else:
			issues = self._issuesFor(item)
			text = report.elementText(self.pageResult, item, issues)
			for x in issues:
				text += "\n\n" + findingDetail(x)
			self.detail.SetValue(text)
		self._updateButtons()

	def onGo(self, evt):
		item = self.current()
		pr = self.pageResult
		if item is None or pr is None:
			return
		if self.inventoryKind is not None:
			ok = self.plugin.goToElement(pr, item, fromDialog=True)
		else:
			if item.element is None or item.element.ref is None:
				ui.message(_("This finding is about the whole page; there is no element to go to."))
				return
			ok = self.plugin.goToFinding(pr, item, fromDialog=True)
		if ok:
			self.Hide()

	def onCopy(self, evt):
		item = self.current()
		pr = self.pageResult
		if item is None or pr is None:
			return
		if self.inventoryKind is None:
			self.plugin.copyFinding(pr, item)
		else:
			self.plugin.copyText(report.elementText(pr, item, self._issuesFor(item)))

	def onIgnore(self, evt):
		x = self.current()
		pr = self.pageResult
		if x is None or pr is None or self.inventoryKind is not None or x.status == "duzeldi":
			return
		self.plugin.setIgnored(pr, x, not x.ignored)
		ui.message(_("Ignored") if x.ignored else _("No longer ignored"))
		self.refresh()

	def onDelete(self, evt):
		x = self.current()
		pr = self.pageResult
		if x is None or pr is None or self.inventoryKind is not None or not (x.isManual or x.isLive):
			return
		if pr.remove(x):
			# Translators: announced after deleting a manual or live finding.
			ui.message(_("Finding deleted"))
		self.refresh()

	def onChecklist(self, evt):
		pr = self.pageResult
		if pr is None:
			return
		dlg = ChecklistDialog(self, self.plugin, pr)
		try:
			dlg.ShowModal()
		finally:
			dlg.Destroy()
		self.refresh()

	def onNewSession(self, evt):
		if messages.confirm(self,
				_("All pages and manually added findings in this session will be removed. Save the report first if you need it. Continue?"),
				_("New session")):
			self.plugin.session.clear()
			self.plugin.navIndex = {}
			self.plugin._autoFile = None  # the next automatic save starts a new file
			self.refresh(keepSelection=False)
			ui.message(_("New session started"))


class ManualFindingDialog(wx.Dialog):

	def __init__(self, parent, element, context, pageLabel):
		# Translators: title of the dialog for adding a finding manually.
		super().__init__(parent, title=_("Add finding manually"))
		main = wx.BoxSizer(wx.VERTICAL)

		info = ["%s %s" % (_("Page:"), pageLabel)]
		if context:
			info.append("%s %s" % (_("Location:"), context))
		if element is not None:
			info.append("%s %s" % (_("Element:"), report.elementLine(element)))
			info.append("%s %s" % (_("Passed to NVDA:"), element.nvdaOutput or _("(nothing)")))
			loc = rules.describeLocator(element)
			if loc:
				info.append("%s %s" % (_("In code:"), loc))
		self.info = wx.TextCtrl(self, value="\n".join(info), style=wx.TE_MULTILINE | wx.TE_READONLY, size=(580, 100))
		_labeled(self, main, _("Element &information:"), self.info)

		self.titleCtrl = wx.TextCtrl(self, size=(580, -1))
		_labeled(self, main, _("&Title:"), self.titleCtrl)

		self.sevChoice = wx.Choice(self, choices=[rules.SEVERITY_LABELS[s] for s in SEVERITIES])
		self.sevChoice.SetSelection(1)
		_labeled(self, main, _("&Severity:"), self.sevChoice)

		self.wcagCtrl = wx.ComboBox(self, choices=rules.wcagChoices(), style=wx.CB_DROPDOWN)
		_labeled(self, main, _("&WCAG criterion (separate several with commas):"), self.wcagCtrl)

		self.detailCtrl = wx.TextCtrl(self, style=wx.TE_MULTILINE, size=(580, 90))
		_labeled(self, main, _("&Problem:"), self.detailCtrl)

		self.fixCtrl = wx.TextCtrl(self, style=wx.TE_MULTILINE, size=(580, 70))
		_labeled(self, main, _("Suggested &fix (optional):"), self.fixCtrl)

		btns = self.CreateStdDialogButtonSizer(wx.OK | wx.CANCEL)
		main.Add(btns, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
		self.Bind(wx.EVT_BUTTON, self.onOk, id=wx.ID_OK)

		self.SetSizerAndFit(main)
		self.CentreOnScreen()
		self.titleCtrl.SetFocus()

	def onOk(self, evt):
		if not self.titleCtrl.GetValue().strip():
			messages.inform(self, _("Please enter a title for the finding."), _("Add finding manually"))
			self.titleCtrl.SetFocus()
			return
		evt.Skip()

	def makeFinding(self, element, context):
		title = self.titleCtrl.GetValue().strip()
		return rules.Finding(
			severity=SEVERITIES[max(0, self.sevChoice.GetSelection())],
			ruleId="manual",
			title=title,
			wcag=rules.parseWcag(self.wcagCtrl.GetValue()) or "-",
			detail=self.detailCtrl.GetValue().strip() or title,
			fix=self.fixCtrl.GetValue().strip(),
			element=element,
			context=context,
			source="elle",
		)


class ChecklistDialog(wx.Dialog):
	"""Guided manual audit: one WCAG criterion at a time, with how to test it, a status and a note."""

	def __init__(self, parent, plugin, pageResult):
		# Translators: title of the manual checklist dialog; {page} is the page name.
		super().__init__(parent, title=_("Manual checklist - {page}").format(page=pageResult.label),
		                 style=wx.DEFAULT_DIALOG_STYLE | wx.RESIZE_BORDER)
		self.plugin = plugin
		self.pr = pageResult
		self.items = checklist.items()
		self._loading = False
		main = wx.BoxSizer(wx.VERTICAL)

		self.progress = wx.TextCtrl(self, style=wx.TE_READONLY | wx.TE_MULTILINE | wx.TE_NO_VSCROLL | wx.BORDER_NONE, size=(720, 40))
		# Translators: label of the progress text in the checklist dialog.
		_labeled(self, main, _("&Progress:"), self.progress)

		self.list = wx.ListBox(self, size=(720, 260))
		# Translators: label of the criteria list in the checklist dialog.
		_labeled(self, main, _("C&riteria:"), self.list, 1)

		self.how = wx.TextCtrl(self, style=wx.TE_MULTILINE | wx.TE_READONLY, size=(720, 80))
		# Translators: label of the testing guidance in the checklist dialog.
		_labeled(self, main, _("How to &test:"), self.how)

		self.status = wx.RadioBox(self, label=_("&Status"), choices=[checklist.statusLabel(s) for s in checklist.STATUSES],
		                          majorDimension=4, style=wx.RA_SPECIFY_COLS)
		main.Add(self.status, 0, wx.ALL | wx.EXPAND, 8)

		self.note = wx.TextCtrl(self, style=wx.TE_MULTILINE, size=(720, 70))
		# Translators: label of the note field in the checklist dialog.
		_labeled(self, main, _("&Note (shown in the report; for a failed item it becomes the problem description):"), self.note)

		closeBtn = wx.Button(self, wx.ID_CANCEL, label=_("Clos&e"))
		main.Add(closeBtn, 0, wx.ALL | wx.ALIGN_RIGHT, 8)
		self.SetEscapeId(wx.ID_CANCEL)

		self.list.Bind(wx.EVT_LISTBOX, self.onSelect)
		self.status.Bind(wx.EVT_RADIOBOX, self.onChange)
		self.note.Bind(wx.EVT_KILL_FOCUS, self.onNoteDone)
		self.Bind(wx.EVT_CLOSE, self.onClose)
		closeBtn.Bind(wx.EVT_BUTTON, self.onClose)

		self.SetSizerAndFit(main)
		self.CentreOnScreen()
		self._fill()
		first = next((i for i, it in enumerate(self.items) if not self._result(it[0]).get("status")), 0)
		self.list.SetSelection(first)
		self.onSelect(None)
		self.list.SetFocus()

	def _result(self, crit):
		return self.pr.checklist.get(crit) or {}

	def _line(self, item):
		crit, title, how = item
		st = self._result(crit).get("status", checklist.NOT_TESTED)
		return "[%s] %s %s — %s" % (checklist.statusLabel(st), crit, rules.WCAG_NAMES.get(crit, ""), title)

	def _fill(self):
		sel = self.list.GetSelection()
		self.list.Set([self._line(it) for it in self.items])
		if sel != wx.NOT_FOUND:
			self.list.SetSelection(sel)
		self.progress.SetValue(checklist.summaryText(self.pr.checklist))

	def _current(self):
		i = self.list.GetSelection()
		return self.items[i] if 0 <= i < len(self.items) else None

	def onSelect(self, evt):
		item = self._current()
		if item is None:
			return
		self._loading = True
		res = self._result(item[0])
		self.how.SetValue(item[2])
		self.status.SetSelection(checklist.STATUSES.index(res.get("status", checklist.NOT_TESTED)))
		self.note.SetValue(res.get("note", ""))
		self._loading = False

	def _save(self):
		item = self._current()
		if item is None or self._loading:
			return
		status = checklist.STATUSES[self.status.GetSelection()]
		note = self.note.GetValue().strip()
		old = self._result(item[0])
		if old.get("status", checklist.NOT_TESTED) == status and old.get("note", "") == note:
			return
		self.plugin.setChecklist(self.pr, item[0], item[1], status, note)
		self._fill()

	def onChange(self, evt):
		self._save()

	def onNoteDone(self, evt):
		self._save()
		evt.Skip()

	def onClose(self, evt):
		self._save()
		self.EndModal(wx.ID_CANCEL)
