# -*- coding: utf-8 -*-
# Accessibility Auditor - settings
# Copyright (C) 2026 Selçuk Uçar <info@selcukucar.com>

import os

import addonHandler
import config
import wx
from gui import guiHelper
from . import messages
from gui.settingsDialogs import SettingsPanel

addonHandler.initTranslation()

SECTION = "accessibilityAuditor"
CONFSPEC = {
	"reportsFolder": "string(default='')",
	"openReportAfterSave": "boolean(default=true)",
	"includeInventory": "boolean(default=true)",
	"reporterName": "string(default='')",
	"projectName": "string(default='')",
	"minSeverity": "option('kritik', 'ciddi', 'orta', 'dusuk', default='dusuk')",
	"csvDelimiter": "option('auto', 'comma', 'semicolon', default='auto')",
	"openDialogAfterScan": "boolean(default=true)",
	"announceWcag": "boolean(default=false)",
	"liveDelay": "integer(default=3, min=1, max=15)",
	"checkClickables": "boolean(default=true)",
	"checkLabelLanguage": "boolean(default=true)",
	"groupSimilar": "boolean(default=true)",
	"autoSave": "boolean(default=true)",
}
DEFAULTS = {
	"reportsFolder": "",
	"openReportAfterSave": True,
	"includeInventory": True,
	"reporterName": "",
	"projectName": "",
	"minSeverity": "dusuk",
	"csvDelimiter": "auto",
	"openDialogAfterScan": True,
	"announceWcag": False,
	"liveDelay": 3,
	"checkClickables": True,
	"checkLabelLanguage": True,
	"groupSimilar": True,
	"autoSave": True,
}

# Set by the global plugin so the panel can clear stored data.
PLUGIN = None

SEVERITY_KEYS = ["dusuk", "orta", "ciddi", "kritik"]
DELIMITER_KEYS = ["auto", "comma", "semicolon"]


def register():
	config.conf.spec[SECTION] = CONFSPEC


def get(key):
	try:
		return config.conf[SECTION][key]
	except Exception:
		return DEFAULTS[key]


def ruleOptions():
	return {"checkClickables": get("checkClickables"), "checkLabelLanguage": get("checkLabelLanguage"),
	        "groupSimilar": get("groupSimilar")}


def windowsListSeparator():
	try:
		import ctypes
		buf = ctypes.create_unicode_buffer(8)
		LOCALE_SLIST = 0x0000000C
		if ctypes.windll.kernel32.GetLocaleInfoEx(None, LOCALE_SLIST, buf, len(buf)):
			return buf.value or ","
	except Exception:
		pass
	return ","


def csvDelimiter():
	value = get("csvDelimiter")
	if value == "comma":
		return ","
	if value == "semicolon":
		return ";"
	return ";" if windowsListSeparator() == ";" else ","


def reportOptions():
	return {
		"includeInventory": get("includeInventory"),
		"minSeverity": get("minSeverity"),
		"reporter": (get("reporterName") or "").strip(),
		"project": (get("projectName") or "").strip(),
	}


def defaultReportsFolder():
	docs = None
	try:
		from shlobj import FolderId, SHGetKnownFolderPath
		docs = SHGetKnownFolderPath(FolderId.DOCUMENTS)
	except Exception:
		docs = None
	if not docs:
		docs = os.path.join(os.path.expanduser("~"), "Documents")
	# Translators: name of the folder (inside Documents) where reports are saved. Use only letters, digits and hyphens.
	return os.path.join(docs, _("Accessibility-Reports"))


def reportsFolder():
	folder = (get("reportsFolder") or "").strip() or defaultReportsFolder()
	os.makedirs(folder, exist_ok=True)
	return folder


def _group(parent, helper, label):
	sizer = wx.StaticBoxSizer(wx.VERTICAL, parent, label=label)
	box = sizer.GetStaticBox()
	group = guiHelper.BoxSizerHelper(box, sizer=sizer)
	helper.addItem(group)
	return box, group


class AuditorSettingsPanel(SettingsPanel):
	# Translators: title of the settings panel.
	title = _("Accessibility Auditor")

	def makeSettings(self, settingsSizer):
		helper = guiHelper.BoxSizerHelper(self, sizer=settingsSizer)

		# ---- reports
		# Translators: group in the settings panel.
		box, group = _group(self, helper, _("Reports"))
		self.folderEdit = group.addLabeledControl(
			# Translators: setting label.
			_("Reports &folder (leave empty for Documents\\{folder}):").format(folder=os.path.basename(defaultReportsFolder())),
			wx.TextCtrl,
		)
		self.folderEdit.SetValue(get("reportsFolder"))
		# Translators: button that opens a folder picker.
		browse = group.addItem(wx.Button(box, label=_("&Browse...")))
		browse.Bind(wx.EVT_BUTTON, self.onBrowse)
		# Translators: setting label.
		self.projectEdit = group.addLabeledControl(_("&Project name (shown in reports):"), wx.TextCtrl)
		self.projectEdit.SetValue(get("projectName"))
		# Translators: setting label.
		self.reporterEdit = group.addLabeledControl(_("Prepared b&y (shown in reports):"), wx.TextCtrl)
		self.reporterEdit.SetValue(get("reporterName"))
		self.severityChoice = group.addLabeledControl(
			# Translators: setting label.
			_("Include in reports and CSV from se&verity:"), wx.Choice,
			choices=[
				# Translators: choice for the minimum severity included in reports.
				_("Minor and above (all findings)"),
				# Translators: choice for the minimum severity included in reports.
				_("Moderate and above"),
				# Translators: choice for the minimum severity included in reports.
				_("Serious and above"),
				# Translators: choice for the minimum severity included in reports.
				_("Critical only"),
			],
		)
		self.severityChoice.SetSelection(SEVERITY_KEYS.index(get("minSeverity")) if get("minSeverity") in SEVERITY_KEYS else 0)
		self.delimiterChoice = group.addLabeledControl(
			# Translators: setting label.
			_("CSV &separator:"), wx.Choice,
			choices=[
				# Translators: CSV separator choice; {sep} is the separator from Windows regional settings.
				_("Automatic (Windows regional settings: {sep})").format(sep=windowsListSeparator()),
				# Translators: CSV separator choice.
				_("Comma (Jira, Google Sheets)"),
				# Translators: CSV separator choice.
				_("Semicolon (Excel with Turkish and many European regional settings)"),
			],
		)
		self.delimiterChoice.SetSelection(DELIMITER_KEYS.index(get("csvDelimiter")) if get("csvDelimiter") in DELIMITER_KEYS else 0)
		# Translators: setting label.
		self.openAfter = group.addItem(wx.CheckBox(box, label=_("&Open the HTML report after saving")))
		self.openAfter.SetValue(get("openReportAfterSave"))
		# Translators: setting label.
		self.inventory = group.addItem(wx.CheckBox(box, label=_("Include the element &inventory in the HTML report")))
		self.inventory.SetValue(get("includeInventory"))
		self.autoSave = group.addItem(wx.CheckBox(box, label=_(
			# Translators: setting label.
			"Save the session report a&utomatically (Auto-saved subfolder) after each scan, when live monitoring is turned off and when NVDA exits")))
		self.autoSave.SetValue(get("autoSave"))

		# ---- scanning and navigation
		# Translators: group in the settings panel.
		box, group = _group(self, helper, _("Scanning and navigation"))
		# Translators: setting label.
		self.openDialog = group.addItem(wx.CheckBox(box, label=_("Open the results &window after a scan")))
		self.openDialog.SetValue(get("openDialogAfterScan"))
		# Translators: setting label.
		self.announceWcag = group.addItem(wx.CheckBox(box, label=_("Announce the WCAG crit&erion when moving between findings")))
		self.announceWcag.SetValue(get("announceWcag"))
		self.liveDelay = group.addLabeledControl(
			# Translators: setting label (seconds).
			_("Live monitoring: wai&t time in seconds for a reaction after Enter or Space:"), wx.SpinCtrl, min=1, max=15,
			initial=int(get("liveDelay")),
		)

		# ---- rules
		# Translators: group in the settings panel.
		box, group = _group(self, helper, _("Rules"))
		# Translators: setting label.
		self.clickables = group.addItem(wx.CheckBox(box, label=_("Report &clickable elements without a role (may produce false positives)")))
		self.clickables.SetValue(get("checkClickables"))
		# Translators: setting label.
		self.labelLang = group.addItem(wx.CheckBox(box, label=_("Report English &labels on pages in other languages")))
		self.labelLang.SetValue(get("checkLabelLanguage"))
		# Translators: setting label.
		self.group = group.addItem(wx.CheckBox(box, label=_("Group repeated findings (same rule and same class or na&me)")))
		self.group.SetValue(get("groupSimilar"))

		# ---- stored data
		# Translators: group in the settings panel.
		box, group = _group(self, helper, _("Stored data"))
		buttons = guiHelper.ButtonHelper(wx.HORIZONTAL)
		# Translators: button in the settings panel.
		clearIgnore = buttons.addButton(box, label=_("Clear the i&gnore list..."))
		# Translators: button in the settings panel.
		clearHistory = buttons.addButton(box, label=_("Clear the scan &history..."))
		group.addItem(buttons)
		clearIgnore.Bind(wx.EVT_BUTTON, self.onClearIgnore)
		clearHistory.Bind(wx.EVT_BUTTON, self.onClearHistory)

	def onBrowse(self, evt):
		start = self.folderEdit.GetValue().strip() or defaultReportsFolder()
		# Translators: title of the folder picker.
		with wx.DirDialog(self, _("Choose the reports folder"), defaultPath=start) as dlg:
			if dlg.ShowModal() == wx.ID_OK:
				self.folderEdit.SetValue(dlg.GetPath())

	def _confirm(self, message):
		# Translators: title of a confirmation dialog in the settings panel.
		return messages.confirm(self, message, _("Accessibility Auditor"))

	def onClearIgnore(self, evt):
		if PLUGIN is None:
			return
		count = PLUGIN.ignoreCount()
		if not count:
			messages.inform(self, _("The ignore list is empty."), _("Accessibility Auditor"))
			return
		if self._confirm(_("{count} ignored findings will be shown again in all sites. Continue?").format(count=count)):
			PLUGIN.clearIgnoreList()
			messages.inform(self, _("The ignore list was cleared."), _("Accessibility Auditor"))

	def onClearHistory(self, evt):
		if PLUGIN is None:
			return
		count = PLUGIN.historyCount()
		if not count:
			messages.inform(self, _("The scan history is empty."), _("Accessibility Auditor"))
			return
		if self._confirm(_("The stored scans of {count} addresses will be deleted. The next scans will not be compared with earlier ones. Continue?").format(count=count)):
			PLUGIN.clearHistory()
			messages.inform(self, _("The scan history was cleared."), _("Accessibility Auditor"))

	def onSave(self):
		conf = config.conf[SECTION]
		conf["reportsFolder"] = self.folderEdit.GetValue().strip()
		conf["projectName"] = self.projectEdit.GetValue().strip()
		conf["reporterName"] = self.reporterEdit.GetValue().strip()
		conf["minSeverity"] = SEVERITY_KEYS[max(0, self.severityChoice.GetSelection())]
		conf["csvDelimiter"] = DELIMITER_KEYS[max(0, self.delimiterChoice.GetSelection())]
		conf["openReportAfterSave"] = self.openAfter.GetValue()
		conf["includeInventory"] = self.inventory.GetValue()
		conf["autoSave"] = self.autoSave.GetValue()
		conf["openDialogAfterScan"] = self.openDialog.GetValue()
		conf["announceWcag"] = self.announceWcag.GetValue()
		conf["liveDelay"] = int(self.liveDelay.GetValue())
		conf["checkClickables"] = self.clickables.GetValue()
		conf["checkLabelLanguage"] = self.labelLang.GetValue()
		conf["groupSimilar"] = self.group.GetValue()
