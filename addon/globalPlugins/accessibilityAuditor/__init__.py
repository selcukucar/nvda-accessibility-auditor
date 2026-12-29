# -*- coding: utf-8 -*-
# Accessibility Auditor - NVDA global plugin
# Copyright (C) 2026 Selçuk Uçar <info@selcukucar.com>
# Released under the GNU General Public License version 2.
#
# Default gestures (can be changed under Input gestures > Accessibility Auditor):
#   NVDA+Ctrl+Shift+A      Audit the current page
#   NVDA+Ctrl+Shift+R      Reopen the results dialog
#   NVDA+Ctrl+Shift+N      Go to the next finding on the page
#   NVDA+Ctrl+Shift+P      Go to the previous finding on the page
#   NVDA+Ctrl+Shift+F      Add a finding manually for the current element
#   NVDA+Ctrl+Shift+C      Copy the last visited finding as ticket text
#   NVDA+Ctrl+Shift+L      Turn live monitoring on or off

import datetime
import os
import re

import addonHandler
import api
import browseMode
import core
import globalPluginHandler
import globalVars
import gui
import speech
import tones
import ui
import wx
from logHandler import log
from scriptHandler import script

from . import collector, report, rules, settings
from .live import LiveMonitor, _outerDoc
from .dialogs import ManualFindingDialog, ResultsDialog
from .session import HistoryStore, IgnoreStore, Session, compareWithPrevious, pageKey

addonHandler.initTranslation()

# Translators: category of the add-on in the Input gestures dialog.
CATEGORY = _("Accessibility Auditor")


def _addonVersion():
	try:
		return addonHandler.getCodeAddon().version
	except Exception:
		return ""


def _nvdaVersion():
	try:
		import buildVersion
		return buildVersion.version
	except Exception:
		return ""


def _fileBase(pages):
	if len(pages) == 1:
		base = re.sub(r"[^A-Za-z0-9.-]", "_", pages[0].host)[:60] or "page"
	else:
		base = "session-%dpages" % len(pages)
	return "a11y-%s-%s" % (base, datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))


def _browseDoc(obj):
	ti = getattr(obj, "treeInterceptor", None)
	if isinstance(ti, browseMode.BrowseModeDocumentTreeInterceptor):
		return ti
	return None


def _isAlive(ti):
	if ti is None:
		return False
	try:
		import treeInterceptorHandler
		if ti not in treeInterceptorHandler.runningTable:
			return False
	except Exception:
		pass
	try:
		return bool(ti.isAlive)
	except Exception:
		return True


class GlobalPlugin(globalPluginHandler.GlobalPlugin):

	def __init__(self, *args, **kwargs):
		super().__init__(*args, **kwargs)
		self._disabled = bool(getattr(globalVars.appArgs, "secure", False))
		self.session = Session()
		self.navIndex = {}
		self.lastFinding = None
		self.dialog = None
		self.live = LiveMonitor(self)
		dataDir = os.path.join(globalVars.appArgs.configPath, "accessibilityAuditor")
		self.ignore = IgnoreStore(os.path.join(dataDir, "ignore.json"))
		self.history = HistoryStore(os.path.join(dataDir, "history.json"))
		settings.PLUGIN = self
		if not self._disabled:
			settings.register()
			gui.settingsDialogs.NVDASettingsDialog.categoryClasses.append(settings.AuditorSettingsPanel)

	# State, value and name changes tell live monitoring that a key press had an effect, even when the effect
	# happened before its snapshot could be taken.
	def event_gainFocus(self, obj, nextHandler):
		if self.live.active:
			self.live.noteFocus(obj)
		nextHandler()

	def event_stateChange(self, obj, nextHandler):
		if self.live.active:
			self.live.noteChange(obj)
		nextHandler()

	def event_valueChange(self, obj, nextHandler):
		if self.live.active:
			self.live.noteChange(obj)
		nextHandler()

	def event_nameChange(self, obj, nextHandler):
		if self.live.active:
			self.live.noteChange(obj)
		nextHandler()

	def event_selection(self, obj, nextHandler):
		if self.live.active:
			self.live.noteChange(obj)
		nextHandler()

	def getScript(self, gesture):
		# NVDA asks global plugins for a script for every key press, including keys without a command
		# (for example Enter in focus mode). Live monitoring observes Enter and Space here without taking them over.
		if self.live.active:
			self.live._onGesture(gesture)
		return super().getScript(gesture)

	def terminate(self):
		settings.PLUGIN = None
		self.live.stop()
		try:
			self.autoSave(announce=False)
		except Exception:
			log.error("Accessibility Auditor: automatic save on exit failed", exc_info=True)
		try:
			gui.settingsDialogs.NVDASettingsDialog.categoryClasses.remove(settings.AuditorSettingsPanel)
		except ValueError:
			pass
		if self.dialog:
			try:
				self.dialog.Destroy()
			except Exception:
				pass
			self.dialog = None
		super().terminate()

	# ------------------------------------------------------------ dialog

	def _ensureDialog(self):
		if self.dialog is None:
			self.dialog = ResultsDialog(gui.mainFrame, self)
		return self.dialog

	def showResults(self, selectPage=None, keepSelection=True, showFindings=False):
		def show():
			dlg = self._ensureDialog()
			if showFindings:
				dlg.showFindings()
			dlg.refresh(selectPage=selectPage, keepSelection=keepSelection)
			gui.mainFrame.prePopup()
			dlg.Show()
			dlg.Raise()
			dlg.list.SetFocus()
			gui.mainFrame.postPopup()
		wx.CallAfter(show)

	# ------------------------------------------------------------ audit

	@script(
		# Translators: description of a command in the Input gestures dialog.
		description=_("Audits the accessibility of the current web page and shows the results"),
		category=CATEGORY,
		gesture="kb:NVDA+control+shift+a",
	)
	def script_auditPage(self, gesture):
		if self._disabled:
			return
		ti = _browseDoc(api.getFocusObject())
		if ti is None:
			ui.message(_("Move to a web page to audit it."))
			return
		if not ti.isReady:
			ui.message(_("The page is still loading; try again in a moment."))
			return
		ui.message(_("Scanning the page…"))
		core.callLater(50, self._runAudit, ti)

	def _runAudit(self, ti):
		try:
			page = collector.collect(ti)
			options = dict(settings.ruleOptions())
			outer = _outerDoc(ti) if not (page.title or page.url) else None
			if outer is not None:
				# NVDA opened a dialog as its own document: report it as part of the page around it.
				title, url = collector.pageIdentity(outer)
				# Translators: page name for a scan made inside a dialog, e.g. "Checkout (dialog)".
				page.title = _("{page} (dialog)").format(page=title or _("Untitled page"))
				page.url = (url or "") + "#dialog"
				options["fragment"] = True
			findings = rules.runAll(page, options)
		except Exception:
			log.error("Accessibility Auditor: scan failed", exc_info=True)
			ui.message(_("An error occurred while scanning. See the NVDA log for details."))
			return
		pr = self.session.addScan(page, findings, ti)
		try:
			if self.ignore.apply(pr):
				self.ignore.save()
		except Exception:
			log.error("Accessibility Auditor: could not apply or save the ignore list", exc_info=True)
		try:
			if page.failed:
				# Missing findings would look fixed now, and new in the next complete scan: keep the stored scan as it is.
				compareWithPrevious(pr, None)
			else:
				compareWithPrevious(pr, self.history.get(page.url))
				self.history.put(page.url, pr.autoFindings, score=pr.score)
		except Exception:
			log.error("Accessibility Auditor: could not process scan history", exc_info=True)
		self.navIndex.pop(pr, None)
		try:
			self.autoSave(announce=False)
		except Exception:
			log.error("Accessibility Auditor: automatic save after scan failed", exc_info=True)
		msg = rules.resultText(page, pr.active)
		if not page.failed:
			msg = rules.scoreText(pr.score, pr.previousScore) + " " + msg
		if not page.fullSupport:
			# Translators: short spoken note after a scan with reduced coverage.
			msg += " " + _("Limited check: this document is not accessed through IAccessible2. See the summary for details.")
		if pr.ignoredCount:
			msg += " " + _("{count} ignored.").format(count=pr.ignoredCount)
		if pr.previousDate:
			new = sum(1 for f in pr.active if f.status == "yeni")
			msg += " " + _("Compared with the previous scan: {new} new, {fixed} fixed.").format(new=new, fixed=len(pr.fixedFindings))
		if settings.get("openDialogAfterScan"):
			ui.message(msg)
			self.showResults(selectPage=pr, keepSelection=False, showFindings=True)
		else:
			# Translators: hint spoken after a scan when the results window is not opened automatically.
			ui.message(msg + " " + _("NVDA+Control+Shift+N moves to the findings; NVDA+Control+Shift+R opens the results."))
			if self.dialog:
				wx.CallAfter(self.dialog.refresh, pr, False)

	@script(
		description=_("Reopens the accessibility audit results dialog"),
		category=CATEGORY,
		gesture="kb:NVDA+control+shift+r",
	)
	def script_showResults(self, gesture):
		if self._disabled:
			return
		if not self.session.pages:
			ui.message(_("No page has been audited in this session yet; a new session starts automatically when NVDA starts. Press NVDA+Control+Shift+A to audit the current page."))
			return
		ti = _browseDoc(api.getFocusObject())
		pr = self.session._find(ti=ti, url=collector.pageIdentity(ti)[1]) if ti else None
		self.showResults(selectPage=pr)

	# ------------------------------------------------------------ navigation

	def _jump(self, pr, ref, fromDialog, announce=None):
		alive = _isAlive(pr.ti)
		if alive and pr.page.url:
			# Single-page applications show another page in the same document; the stored positions no longer apply.
			url = collector.pageIdentity(pr.ti)[1]
			alive = not url or pageKey(url) == pageKey(pr.page.url)
		if not alive:
			ui.message(_("This page was closed or reloaded. Audit it again to go to elements."))
			return False

		def move():
			speech.cancelSpeech()
			try:
				if announce:
					ui.message(announce)
				ref.report()
				ref.moveTo()
			except Exception:
				log.debugWarning("Accessibility Auditor: could not move to element", exc_info=True)
				ui.message(_("Could not move to the element. The page may have changed; audit it again."))

		core.callLater(150 if fromDialog else 0, move)
		return True

	def goToFinding(self, pr, x, fromDialog=False, announce=None):
		if x.element is None or x.element.ref is None:
			if announce:
				ui.message(announce + " " + _("This finding is about the whole page."))
			return False
		if not self._jump(pr, x.element.ref, fromDialog, announce):
			return False
		self.lastFinding = (pr, x)
		active = pr.active
		if x in active:
			self.navIndex[pr] = active.index(x)
		if self.dialog:
			wx.CallAfter(self.dialog.selectFinding, x)
		return True

	def goToElement(self, pr, el, fromDialog=False):
		if el.ref is None:
			return False
		return self._jump(pr, el.ref, fromDialog)

	def _navPage(self):
		ti = _browseDoc(api.getFocusObject())
		if ti is not None:
			title, url = collector.pageIdentity(ti)
			return self.session._find(ti=ti, url=url)
		return self.session.pages[-1] if self.session.pages else None

	def _step(self, direction):
		if self._disabled:
			return
		pr = self._navPage()
		if pr is None:
			ui.message(_("No audit results for this page. Press NVDA+Control+Shift+A to audit."))
			return
		active = pr.active
		if not active:
			ui.message(_("No findings on this page."))
			return
		cur = self.navIndex.get(pr)
		idx = (0 if direction > 0 else len(active) - 1) if cur is None else cur + direction
		if idx < 0 or idx >= len(active):
			ui.message(_("Last finding.") if direction > 0 else _("First finding."))
			return
		x = active[idx]
		self.navIndex[pr] = idx
		self.lastFinding = (pr, x)
		# Translators: announced when moving between findings, e.g. "3 of 15. Critical: Button without a name."
		text = _("{index} of {total}. {severity}: {title}.").format(
			index=idx + 1, total=len(active), severity=rules.SEVERITY_LABELS[x.severity], title=x.title)
		if settings.get("announceWcag") and x.wcag and x.wcag != "-":
			text += " WCAG %s." % x.wcag
		self.goToFinding(pr, x, announce=text)

	@script(
		description=_("Moves to the next accessibility finding on the page"),
		category=CATEGORY,
		gesture="kb:NVDA+control+shift+n",
	)
	def script_nextFinding(self, gesture):
		self._step(1)

	@script(
		description=_("Moves to the previous accessibility finding on the page"),
		category=CATEGORY,
		gesture="kb:NVDA+control+shift+p",
	)
	def script_previousFinding(self, gesture):
		self._step(-1)

	# ------------------------------------------------------------ live monitoring

	def liveDelay(self):
		try:
			return int(settings.get("liveDelay"))
		except Exception:
			return 3

	@script(
		description=_("Turns live monitoring on or off: records keys without effect, focus problems, keyboard traps and unlinked form errors"),
		category=CATEGORY,
		gesture="kb:NVDA+control+shift+l",
	)
	def script_toggleLiveMonitoring(self, gesture):
		if self._disabled:
			return
		if self.live.active:
			self.live.stop()
			tones.beep(440, 80)
			count = sum(len(p.liveFindings) for p in self.session.pages)
			# Translators: announced when live monitoring is turned off.
			msg = _("Live monitoring off. {count} findings recorded in this session.").format(count=count)
			if count:
				# Translators: hint after turning off live monitoring.
				msg += " " + _("Press NVDA+Control+Shift+R to review them; choose the Live monitoring filter to see only these.")
			if self.autoSave(announce=False):
				# Translators: announced when the report was saved automatically.
				msg += " " + _("The session report was saved automatically in the Auto-saved folder.")
			ui.message(msg)
		else:
			try:
				self.live.start()
			except Exception:
				log.error("Accessibility Auditor live: could not start", exc_info=True)
				ui.message(_("Live monitoring could not be started. See the NVDA log for details."))
				return
			log.info("Accessibility Auditor live: monitoring started")
			tones.beep(880, 80)
			# Translators: announced when live monitoring is turned on.
			ui.message(_("Live monitoring on. Use the page as usual; Enter, Space, Escape, Tab and arrow key problems are recorded."))

	# ------------------------------------------------------------ manual findings

	@script(
		description=_("Adds an accessibility finding manually for the current element"),
		category=CATEGORY,
		gesture="kb:NVDA+control+shift+f",
	)
	def script_addManualFinding(self, gesture):
		if self._disabled:
			return
		focus = api.getFocusObject()
		ti = _browseDoc(focus)
		try:
			if ti is not None and ti.isReady:
				el = collector.captureCurrent(ti, focus)
				title, url = collector.pageIdentity(ti)
			else:
				ti = None
				el, role = collector.elementFromObj("manual", api.getNavigatorObject())
				fg = api.getForegroundObject()
				title, url = (fg.name if fg else "") or _("Application"), ""
		except Exception:
			log.error("Accessibility Auditor: could not capture element", exc_info=True)
			ui.message(_("Could not read the current element."))
			return
		pr = self.session.pageFor(ti, title, url)
		context = ""
		if ti is not None and pr.ti is ti and pr.page.elements:
			context = rules.ContextFinder(pr.page)(el.offset)

		def run():
			gui.mainFrame.prePopup()
			dlg = ManualFindingDialog(gui.mainFrame, el, context, pr.label)
			try:
				if dlg.ShowModal() == wx.ID_OK:
					pr.manualFindings.append(dlg.makeFinding(el, context))
					ui.message(_("Finding added. This page has {count} findings.").format(count=len(pr.active)))
					if self.dialog:
						self.dialog.refresh()
			finally:
				dlg.Destroy()
				gui.mainFrame.postPopup()

		wx.CallAfter(run)

	# ------------------------------------------------------------ export

	def copyText(self, text):
		api.copyToClip(text)
		ui.message(_("Copied to the clipboard."))

	def copyFinding(self, pr, x):
		if pr is None or x is None:
			return
		api.copyToClip(report.ticketText(pr, x))
		ui.message(_("Finding copied; you can paste it into your issue tracker."))

	@script(
		description=_("Copies the last visited finding to the clipboard as ticket text"),
		category=CATEGORY,
		gesture="kb:NVDA+control+shift+c",
	)
	def script_copyLastFinding(self, gesture):
		if self._disabled:
			return
		if not self.lastFinding:
			ui.message(_("You have not moved to a finding yet."))
			return
		self.copyFinding(*self.lastFinding)

	def setChecklist(self, pr, crit, title, status, note):
		"""Stores a manual checklist result; a failed item is also kept as a manual finding."""
		from . import checklist as cl
		pr.checklist[crit] = {"status": status, "note": note}
		ruleId = "checklist-%s" % crit
		pr.manualFindings = [f for f in pr.manualFindings if f.ruleId != ruleId]
		if status == cl.FAIL:
			pr.manualFindings.append(cl.findingFor(crit, title, note))
		if self.dialog:
			wx.CallAfter(self.dialog.refresh)

	def setIgnored(self, pr, x, value):
		x.ignored = value
		if x.isManual or x.isLive:
			return
		try:
			self.ignore.setIgnored(pr.host, x, value)
		except Exception:
			log.error("Accessibility Auditor: could not save the ignore list", exc_info=True)

	# ------------------------------------------------------------ stored data

	def ignoreCount(self):
		return sum(len(v) for v in self.ignore.data.values())

	def clearIgnoreList(self):
		self.ignore.data = {}
		try:
			self.ignore.save()
		except Exception:
			log.error("Accessibility Auditor: could not save the ignore list", exc_info=True)
		for p in self.session.pages:
			for f in p.findings:
				if not (f.isManual or f.isLive):
					f.ignored = False
		if self.dialog:
			wx.CallAfter(self.dialog.refresh)

	def historyCount(self):
		return len(self.history.data)

	def clearHistory(self):
		self.history.data = {}
		try:
			self.history.save()
		except Exception:
			log.error("Accessibility Auditor: could not save the scan history", exc_info=True)

	def _sessionSignature(self):
		"""Changes whenever findings are added, removed or (un)ignored."""
		return tuple((id(p), len(p.autoFindings), len(p.manualFindings), len(p.liveFindings), p.ignoredCount,
		              p.scannedAt) for p in self.session.pages)

	def _writeHtml(self, folder, fileName=None):
		pages = self.session.pages
		path = os.path.join(folder, fileName or (_fileBase(pages) + ".html"))
		html = report.buildReport(pages, _nvdaVersion(), _addonVersion(), **settings.reportOptions())
		with open(path, "w", encoding="utf-8") as f:
			f.write(html)
		self._savedSignature = self._sessionSignature()
		return path

	def autoSave(self, announce=True):
		"""Saves the session report into the 'Auto-saved' subfolder if anything changed since the last save.
		Returns the folder or None."""
		if not settings.get("autoSave") or not self.session.pages:
			return None
		if not any(p.findings for p in self.session.pages):
			return None
		if getattr(self, "_savedSignature", None) == self._sessionSignature():
			return None
		try:
			# Translators: name of the subfolder for automatically saved reports. Use only letters, digits and hyphens.
			folder = os.path.join(settings.reportsFolder(), _("Auto-saved"))
			os.makedirs(folder, exist_ok=True)
			# One file per session, updated on every automatic save.
			if self.session is not getattr(self, "_autoSession", None) or not getattr(self, "_autoFile", None):
				self._autoSession = self.session
				self._autoFile = "a11y-session-%s.html" % datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
			self._writeHtml(folder, self._autoFile)
		except Exception:
			log.error("Accessibility Auditor: automatic save failed", exc_info=True)
			if announce:
				ui.message(_("The report could not be saved automatically."))
			return None
		log.info("Accessibility Auditor: report saved automatically in %s" % folder)
		return folder

	def saveHtml(self):
		pages = self.session.pages
		if not pages:
			return
		try:
			folder = settings.reportsFolder()
			path = self._writeHtml(folder)
		except Exception:
			log.error("Accessibility Auditor: could not save the report", exc_info=True)
			ui.message(_("The report could not be saved."))
			return
		ui.message(_("HTML report saved in {folder}.").format(folder=folder))
		if settings.get("openReportAfterSave"):
			try:
				os.startfile(path)
			except Exception:
				log.debugWarning("Accessibility Auditor: could not open the report", exc_info=True)

	def saveCsv(self):
		pages = self.session.pages
		if not pages:
			return
		try:
			folder = settings.reportsFolder()
			name = _fileBase(pages) + ".csv"
			with open(os.path.join(folder, name), "w", encoding="utf-8-sig", newline="") as f:
				f.write(report.buildCsv(pages, settings.csvDelimiter(), settings.get("minSeverity")))
		except Exception:
			log.error("Accessibility Auditor: could not save the CSV", exc_info=True)
			ui.message(_("The CSV file could not be saved."))
			return
		ui.message(_("CSV saved: {name}, in {folder}.").format(name=name, folder=folder))
