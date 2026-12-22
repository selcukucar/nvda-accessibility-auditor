# -*- coding: utf-8 -*-
# Accessibility Auditor - guided manual audit checklist (WCAG 2.2 A/AA criteria that need a person)
# Copyright (C) 2026 Selçuk Uçar <info@selcukucar.com>

try:
	import addonHandler
	addonHandler.initTranslation()
except ImportError:
	def _(s):
		return s

from . import rules

NOT_TESTED = ""
PASS = "pass"
FAIL = "fail"
NA = "na"
STATUSES = [NOT_TESTED, PASS, FAIL, NA]


def statusLabel(status):
	return {
		# Translators: status of a manual checklist item.
		NOT_TESTED: _("Not tested"),
		# Translators: status of a manual checklist item.
		PASS: _("Pass"),
		# Translators: status of a manual checklist item.
		FAIL: _("Fail"),
		# Translators: status of a manual checklist item.
		NA: _("Not applicable"),
	}[status]


def items():
	"""(criterion, title, how to test)"""
	return [
		("1.1.1", _("Alternative texts are accurate"),
		 _("Open the Images inventory and read each alt text. Does it convey what the image shows or does? Decorative images should be skipped by NVDA.")),
		("1.2.2", _("Videos have captions"),
		 _("Play each video with speech. Are there synchronised captions for all spoken content and important sounds?")),
		("1.2.5", _("Videos have audio description"),
		 _("Is visual information that is important to understand a video (text on screen, actions) also given in the audio track or an audio-described version?")),
		("1.3.2", _("Reading order is meaningful"),
		 _("Read the page from top to bottom in browse mode (NVDA+Down arrow). Does the content come in a logical order, without columns or cards mixed up?")),
		("1.3.3", _("Instructions do not rely only on shape, colour or position"),
		 _("Look for instructions such as 'click the green button' or 'see the box on the right'. They must also name the element.")),
		("1.3.4", _("Works in both orientations"),
		 _("On a phone or tablet, the page must work in both portrait and landscape.")),
		("1.4.1", _("Colour is not the only way to convey information"),
		 _("Required fields, errors, links in text and chart lines must also be marked with text, an icon or underline, not only colour.")),
		("1.4.2", _("Audio can be paused"),
		 _("Does any sound play automatically for more than 3 seconds? It must be possible to stop it, or it must not play at all.")),
		("1.4.3", _("Text contrast is sufficient"),
		 _("Ask a sighted colleague or use a contrast tool: normal text needs 4.5:1, large text 3:1 against the background.")),
		("1.4.4", _("Text can be resized to 200%"),
		 _("Zoom the browser to 200% (Control+Plus). Is all content still readable and usable, without cut-off text?")),
		("1.4.10", _("Content reflows at 320 pixels"),
		 _("Zoom to 400% on a 1280 pixel wide window. Content must fit without horizontal scrolling (except tables, maps).")),
		("1.4.11", _("Controls and icons have sufficient contrast"),
		 _("Borders of fields, focus indicators and meaningful icons need 3:1 contrast against their surroundings.")),
		("1.4.12", _("Text spacing can be increased"),
		 _("With increased line, letter and word spacing (a text spacing bookmarklet), no text may be cut off or overlap.")),
		("1.4.13", _("Content shown on hover or focus can be dismissed"),
		 _("Tooltips and popups that appear on hover or focus must close with Escape, stay while the pointer is over them, and not disappear on their own.")),
		("2.1.1", _("All functions work with the keyboard"),
		 _("Complete the main tasks of the page (search, add to cart, sign up, pay) with the keyboard and NVDA only. Use live monitoring to record problems.")),
		("2.1.2", _("No keyboard trap"),
		 _("Tab through the whole page, including embedded players, maps and chat widgets. Focus must always be able to move on.")),
		("2.2.1", _("Time limits can be extended"),
		 _("Is there a session timeout or countdown (payment, booking)? Users must be warned and able to extend it.")),
		("2.2.2", _("Moving content can be paused"),
		 _("Carousels, sliders, tickers and animations that move for more than 5 seconds must have a pause or stop control.")),
		("2.3.1", _("Nothing flashes more than three times per second"),
		 _("Ask a sighted colleague to check videos, animations and banners for flashing content.")),
		("2.4.3", _("Focus order is logical"),
		 _("Press Tab through the page. Does focus move in an order that matches the meaning and layout? Dialogs must receive focus when they open. Also test once with NVDA turned off (or ask a sighted keyboard user): in browse mode NVDA starts Tab from the reading cursor, which hides problems caused by positive tabindex values.")),
		("2.4.7", _("Focus is visible"),
		 _("Ask a sighted colleague to Tab through the page: the focused element must always have a visible outline or highlight.")),
		("2.4.11", _("Focus is not hidden"),
		 _("While tabbing, the focused element must not be completely covered by sticky headers, cookie banners or chat buttons.")),
		("2.5.8", _("Targets are large enough"),
		 _("On a touch screen, buttons and links must be at least 24 by 24 CSS pixels, or have enough space around them.")),
		("3.2.1", _("Focus does not change the context"),
		 _("Moving focus to a field or button must not open a new page, submit a form or move focus elsewhere.")),
		("3.2.2", _("Input does not unexpectedly change the context"),
		 _("Changing a select, checkbox or field must not submit a form or navigate unless the user was told beforehand.")),
		("3.3.1", _("Errors are identified in text"),
		 _("Submit the forms with empty and wrong values. Is each error described in text and announced by NVDA, next to the field?")),
		("3.3.3", _("Error suggestions are given"),
		 _("When the system knows how to fix an error (date format, missing @), does the message say how?")),
		("3.3.4", _("Important submissions can be reviewed or undone"),
		 _("For purchases, legal or financial submissions: can the user review, confirm or cancel before the final step?")),
		("3.3.7", _("Information is not asked twice"),
		 _("In multi-step flows, information already entered (address, e-mail) must be filled in or selectable, not typed again.")),
		("3.3.8", _("Login does not require a cognitive test"),
		 _("Sign-in must not rely only on remembering or transcribing (CAPTCHA, puzzles); password managers and paste must work.")),
		("4.1.3", _("Status messages are announced"),
		 _("Add to cart, apply a filter, submit a form: NVDA must announce the result (e.g. 'Added to cart', '24 results') without moving focus.")),
	]


def summary(checklist):
	"""checklist: dict criterion -> {"status", "note"}. Returns (tested, total, passed, failed, na)."""
	all_ = items()
	stats = {PASS: 0, FAIL: 0, NA: 0}
	for crit, title, how in all_:
		st = (checklist.get(crit) or {}).get("status", NOT_TESTED)
		if st in stats:
			stats[st] += 1
	tested = stats[PASS] + stats[FAIL] + stats[NA]
	return tested, len(all_), stats[PASS], stats[FAIL], stats[NA]


def summaryText(checklist):
	tested, total, passed, failed, na = summary(checklist)
	# Translators: progress of the manual checklist.
	return _("Manual checklist: {tested} of {total} tested ({passed} pass, {failed} fail, {na} not applicable).").format(
		tested=tested, total=total, passed=passed, failed=failed, na=na)


def findingFor(crit, title, note):
	"""Manual finding that represents a failed checklist item, so it appears in reports, CSV and tickets."""
	return rules.Finding(
		rules.SERIOUS, "checklist-%s" % crit, title, crit,
		note or _("Failed in the manual checklist."), "",
		None, "", source="elle",
	)
