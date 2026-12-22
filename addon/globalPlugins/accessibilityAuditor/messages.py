# Accessibility Auditor: confirmation and information dialogs that NVDA reads reliably.
# Copyright (C) 2026 Selçuk Uçar <info@selcukucar.com>
# This file is covered by the GNU General Public License version 2. See the file COPYING for more details.

"""Message dialogs whose text is in a focused, read-only text box.

Native message boxes opened from NVDA's settings dialog are not always read automatically, so users had to look for
the text. Here the text box receives focus when the dialog opens: NVDA reads it at once, and it can be read again
line by line with the arrow keys. Tab moves to the buttons; Enter and Escape always choose the safe answer.
"""

import addonHandler
import wx

addonHandler.initTranslation()


class _MessageDialog(wx.Dialog):

	def __init__(self, parent, message, title, yesNo):
		super().__init__(parent, title=title, style=wx.DEFAULT_DIALOG_STYLE)
		sizer = wx.BoxSizer(wx.VERTICAL)
		lines = max(2, min(8, len(message) // 60 + message.count("\n") + 1))
		self.text = wx.TextCtrl(self, value=message, size=(460, -1),
			style=wx.TE_MULTILINE | wx.TE_READONLY | wx.TE_RICH2 | wx.BORDER_NONE)
		self.text.SetMinSize((460, self.text.GetCharHeight() * (lines + 1)))
		sizer.Add(self.text, 1, wx.EXPAND | wx.ALL, 12)
		if yesNo:
			buttons = self.CreateButtonSizer(wx.YES_NO | wx.NO_DEFAULT)
			self.SetEscapeId(wx.ID_NO)
			self.SetAffirmativeId(wx.ID_NO)  # Enter in the text box must not confirm a deletion
			for bid in (wx.ID_YES, wx.ID_NO):
				self.Bind(wx.EVT_BUTTON, lambda evt, b=bid: self.EndModal(b), id=bid)
		else:
			buttons = self.CreateButtonSizer(wx.OK)
			self.SetEscapeId(wx.ID_OK)
		sizer.Add(buttons, 0, wx.ALIGN_RIGHT | wx.LEFT | wx.RIGHT | wx.BOTTOM, 12)
		self.SetSizerAndFit(sizer)
		self.CentreOnParent()
		self.text.SetFocus()
		self.text.SetInsertionPoint(0)


def _show(parent, message, title, yesNo):
	dlg = _MessageDialog(parent, message, title, yesNo)
	try:
		return dlg.ShowModal()
	finally:
		dlg.Destroy()


def confirm(parent, message, title):
	"""Yes/No question; No is the default. Returns True only for Yes."""
	return _show(parent, message, title, True) == wx.ID_YES


def inform(parent, message, title):
	_show(parent, message, title, False)
