# -*- coding: utf-8 -*-
# Accessibility Auditor - live monitoring
# Copyright (C) 2026 Selçuk Uçar <info@selcukucar.com>
#
# While live monitoring is on, Enter and Space presses on interactive elements in browser documents are observed
# (never consumed). After a short delay the page is compared with a snapshot taken before the key press:
#  - nothing changed (page, content, focus, element state) -> "key had no effect"
#  - focus fell back to the document                       -> "focus lost"
#  - a popup trigger added content but focus stayed        -> "focus not moved into popup"

import time

import addonHandler
import api
import browseMode
import controlTypes
import core
import inputCore
import queueHandler
import textInfos
import tones
import ui
import wx
from logHandler import log

from . import collector, rules

addonHandler.initTranslation()


def _roles(*names):
	return {r for r in (getattr(controlTypes.Role, n, None) for n in names) if r is not None}


EDIT_ROLES = _roles("EDITABLETEXT", "COMBOBOX", "PASSWORDEDIT")
ACTION_ROLES = _roles(
	"BUTTON", "TOGGLEBUTTON", "MENUBUTTON", "SPLITBUTTON", "LINK", "CHECKBOX", "RADIOBUTTON", "SWITCH",
	"MENUITEM", "CHECKMENUITEM", "RADIOMENUITEM", "TAB", "TREEVIEWITEM", "LISTITEM",
)
SPACE_ROLES = ACTION_ROLES - _roles("LINK", "LISTITEM", "TREEVIEWITEM")
DOCUMENT_ROLES = _roles("DOCUMENT")
POPUP_ROLES = _roles("DIALOG", "ALERT", "POPUPMENU", "MENU")
ARROW_ROLES = _roles("TAB", "MENUITEM", "CHECKMENUITEM", "RADIOMENUITEM", "RADIOBUTTON", "TREEVIEWITEM", "LISTITEM", "SLIDER",
                     "SPINBUTTON", "MENUBUTTON", "COMBOBOX", "LIST", "TABLECELL", "GRIDCELL")
# Buttons and links that may show and hide content (accordions, "show more", disclosure widgets)
DISCLOSURE_ROLES = _roles("BUTTON", "LINK", "HEADING")
STATE_COLLAPSED = getattr(controlTypes.State, "COLLAPSED", None)
GENERIC_ROLES = _roles("SECTION", "GROUPING", "PARAGRAPH", "UNKNOWN", "STATICTEXT", "TEXTFRAME", "PANE")
FIELD_ROLES = EDIT_ROLES | _roles("CHECKBOX", "RADIOBUTTON", "LIST", "SPINBUTTON", "SLIDER", "SWITCH")
STATE_INVALID = getattr(controlTypes.State, "INVALID_ENTRY", None)
STATE_INVISIBLE = getattr(controlTypes.State, "INVISIBLE", None)
STATE_OFFSCREEN = getattr(controlTypes.State, "OFFSCREEN", None)
STATE_EXPANDED = getattr(controlTypes.State, "EXPANDED", None)
STATE_EDITABLE = getattr(controlTypes.State, "EDITABLE", None)
COMBO_ROLES = _roles("COMBOBOX")
SELECTION_ROLES = _roles("COMBOBOX", "LIST", "LISTITEM", "RADIOBUTTON")
TOGGLE_ROLES = _roles("CHECKBOX", "RADIOBUTTON", "SWITCH")
ARROW_KEYS = ("uparrow", "downarrow", "leftarrow", "rightarrow")
TAB_HISTORY = 16
TRAP_WINDOW = 12
TRAP_MAX_DISTINCT = 4
STATE_MULTILINE = getattr(controlTypes.State, "MULTILINE", None)
STATE_CLICKABLE = getattr(controlTypes.State, "CLICKABLE", None)
STATE_HASPOPUP = getattr(controlTypes.State, "HASPOPUP", None)


def _browseDoc(obj):
	ti = getattr(obj, "treeInterceptor", None)
	if isinstance(ti, browseMode.BrowseModeDocumentTreeInterceptor):
		return ti
	return None


def _outerDoc(ti, maxDepth=40):
	"""The page document that contains a nested document (NVDA may treat a role=dialog as its own document)."""
	try:
		obj = ti.rootNVDAObject.parent
	except Exception:
		return None
	depth = 0
	while obj is not None and depth < maxDepth:
		try:
			outer = getattr(obj, "treeInterceptor", None)
		except Exception:
			outer = None
		if isinstance(outer, browseMode.BrowseModeDocumentTreeInterceptor) and outer is not ti:
			return outer
		try:
			obj = obj.parent
		except Exception:
			return None
		depth += 1
	return None


def _alive(ti):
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


def _storyLength(ti):
	try:
		return ti.makeTextInfo(textInfos.POSITION_ALL)._endOffset
	except Exception:
		return None


def _states(obj):
	try:
		return frozenset(obj.states)
	except Exception:
		return None


def _value(obj):
	try:
		return obj.value
	except Exception:
		return None


def _isSelectList(obj):
	"""A selection list (native select, role=combobox without text entry, listbox): not a text field."""
	role = getattr(obj, "role", None)
	if role not in COMBO_ROLES:
		return False
	states = _states(obj) or frozenset()
	return STATE_EDITABLE is None or STATE_EDITABLE not in states


def _isNativeSelect(obj):
	try:
		return ((obj.IA2Attributes or {}).get("tag") or "").lower() == "select"
	except Exception:
		return False


def _keyLabel(key):
	# Translators: key names used in live monitoring messages.
	if key == "space":
		return _("Space")
	if key == "escape":
		return _("Escape")
	return _("Enter")


def _ancestors(obj, maxDepth=25):
	depth = 0
	try:
		obj = obj.parent
	except Exception:
		return
	while obj is not None and depth < maxDepth:
		yield obj
		try:
			obj = obj.parent
		except Exception:
			return
		depth += 1


def _isPopup(obj):
	role = getattr(obj, "role", None)
	if role in POPUP_ROLES:
		return True
	try:
		roles = ((obj.IA2Attributes or {}).get("xml-roles") or "").split()
	except Exception:
		roles = []
	return bool({"dialog", "alertdialog", "menu", "listbox"} & set(roles)) and role not in DOCUMENT_ROLES


def _popupContext(obj):
	"""The dialog/menu that contains obj (or obj itself if it is an expanded control), else None."""
	if obj is None:
		return None
	states = _states(obj) or frozenset()
	if STATE_EXPANDED is not None and STATE_EXPANDED in states:
		return obj
	if _isPopup(obj):
		return obj
	for a in _ancestors(obj):
		if getattr(a, "role", None) in DOCUMENT_ROLES:
			break
		if _isPopup(a):
			return a
	return None


def _inDialog(obj):
	for a in _ancestors(obj):
		if getattr(a, "role", None) in DOCUMENT_ROLES:
			return False
		role = getattr(a, "role", None)
		if role in _roles("DIALOG", "ALERT"):
			return True
		try:
			attrs = a.IA2Attributes or {}
		except Exception:
			attrs = {}
		if {"dialog", "alertdialog"} & set((attrs.get("xml-roles") or "").split()) or attrs.get("modal") == "true":
			return True
	return False


def _isHidden(obj):
	states = _states(obj) or frozenset()
	if (STATE_INVISIBLE is not None and STATE_INVISIBLE in states) or (STATE_OFFSCREEN is not None and STATE_OFFSCREEN in states):
		return True
	try:
		loc = obj.location
		if loc is None:
			return False
		left, top, width, height = loc[0], loc[1], loc[2], loc[3]
		if width <= 1 or height <= 1:
			return True
		# Entirely outside the screen (off-canvas menus, panels pushed to left:-9999px).
		desk = api.getDesktopObject().location
		if desk is not None:
			dl, dt, dw, dh = desk[0], desk[1], desk[2], desk[3]
			if left + width <= dl or top + height <= dt or left >= dl + dw or top >= dt + dh:
				return True
	except Exception:
		pass
	return False


def _offsetOf(ti, obj):
	try:
		return ti.makeTextInfo(obj)._startOffset
	except Exception:
		return None


def _location(obj):
	try:
		loc = obj.location
		return tuple(loc) if loc is not None else None
	except Exception:
		return None


class LiveMonitor:

	def __init__(self, plugin):
		self.plugin = plugin
		self.active = False
		self._lastGesture = None
		self._lastTime = 0.0
		self._tabHistory = []
		self._orderReported = set()
		self._arrowMisses = {}
		self._changes = []  # (time, object) from NVDA state/value/name change events
		self._keyTime = 0.0
		self._lastFocus = (None, "", None)  # (object, name, role) captured when focus arrived
		self._pages = {}
		self._lastPageInfo = None  # (title, url) of the last page that had both
		self._toggles = {}  # (name, role) -> (length before, length after) of the last content change  # tree interceptor -> (title, url), captured while the page was intact

	# ------------------------------------------------------------ on/off

	def start(self):
		"""Two observation paths are used: the plugin's getScript (asked for every key, even keys without a command,
		such as Enter in focus mode) and inputCore's execute-gesture decider. Duplicates are filtered."""
		if self.active:
			return
		self.active = True
		try:
			inputCore.decide_executeGesture.register(self._onGesture)
		except Exception:
			log.info("Accessibility Auditor live: execute-gesture decider not available, using script lookup only")

	def stop(self):
		if not self.active:
			return
		try:
			inputCore.decide_executeGesture.unregister(self._onGesture)
		except Exception:
			pass
		self.active = False

	# ------------------------------------------------------------ observing

	def _onGesture(self, gesture):
		"""Observes a gesture. Must be fast and always allow the gesture."""
		if not self.active:
			return True
		now = time.monotonic()
		if gesture is self._lastGesture and now - self._lastTime < 1.0:
			return True  # already seen through the other path
		self._lastGesture = gesture
		self._lastTime = now
		try:
			key = (getattr(gesture, "mainKeyName", "") or "").lower()
			self._keyTime = now
			try:
				mods = [m.lower() for m in (getattr(gesture, "modifierNames", None) or [])]
			except Exception:
				mods = ["?"] if getattr(gesture, "modifiers", None) else []
			# This may run on NVDA's keyboard hook thread, where browser objects cannot be read.
			# Everything that reads objects is queued to the main thread, right after the key is passed on.
			if key in ("enter", "numpadenter", "space", "escape"):
				if mods:
					log.info("Accessibility Auditor live: %s with modifiers ignored" % key)
				else:
					log.info("Accessibility Auditor live: key seen: %s" % key)
					norm = "enter" if key == "numpadenter" else key
					queueHandler.queueFunction(queueHandler.eventQueue, self._safePrepare, norm)
			elif key == "tab":
				if mods in ([], ["shift"]):
					queueHandler.queueFunction(queueHandler.eventQueue, self._safeCall, self._scheduleTab, bool(mods))
				else:
					self._tabHistory = []
			elif key in ARROW_KEYS:
				if not mods:
					queueHandler.queueFunction(queueHandler.eventQueue, self._safeCall, self._prepareArrow, key)
				self._tabHistory = []
			elif key and not getattr(gesture, "isModifier", False):
				if self._tabHistory:
					log.info("Accessibility Auditor live: key %s ends the run of Tab presses" % key)
				self._tabHistory = []  # any other key ends a run of Tab presses
		except Exception:
			log.error("Accessibility Auditor live: failed to prepare a check", exc_info=True)
		return True

	def noteChange(self, obj):
		"""Called from the plugin's state/value/name change event handlers."""
		now = time.monotonic()
		self._changes.append((now, obj))
		self._changes = [(t, o) for t, o in self._changes[-60:] if now - t < 30]

	def noteFocus(self, obj):
		"""Remember the focused object's name and role while it still exists (pages may reload on a key press)."""
		try:
			self._lastFocus = (obj, getattr(obj, "name", "") or "", getattr(obj, "role", None))
		except Exception:
			self._lastFocus = (None, "", None)
		try:
			ti = getattr(obj, "treeInterceptor", None)
			if ti is not None:
				title, url = collector.pageIdentity(ti)
				if title or url:
					self._pages = {k: v for k, v in self._pages.items() if _alive(k)}
					self._pages[ti] = (title, url)
				if title and url:
					self._lastPageInfo = (title, url)
		except Exception:
			pass

	def _identity(self, ti):
		"""Page title and URL; falls back to what was seen when focus arrived if the page is already reloading."""
		title, url = collector.pageIdentity(ti)
		try:
			cached = self._pages.get(ti)
		except Exception:
			cached = None
		if cached:
			title = title or cached[0]
			url = url or cached[1]
		return title, url

	def _focusName(self, obj):
		name = ""
		try:
			name = getattr(obj, "name", "") or ""
		except Exception:
			pass
		if not name:
			cached, cName, _cRole = self._lastFocus
			try:
				if cached is not None and cached == obj:
					name = cName
			except Exception:
				pass
		return name

	def _changedSince(self, obj, since):
		for t, o in self._changes:
			if t >= since:
				try:
					if o == obj:
						return True
				except Exception:
					continue
		return False

	def _safePrepare(self, key):
		try:
			if key == "escape":
				self._prepareEscape()
			else:
				self._prepare(key)
		except Exception:
			log.error("Accessibility Auditor live: failed to prepare a check", exc_info=True)

	@staticmethod
	def _safeCall(func, *args):
		try:
			func(*args)
		except Exception:
			log.error("Accessibility Auditor live: check failed", exc_info=True)

	def _snapshot(self, ti, focus, target, info, key, mode):
		snap = {
			"ti": ti,
			"url": self._identity(ti)[1],
			"title": self._identity(ti)[0],
			"length": _storyLength(ti),
			"focus": focus,
			"focusRole": getattr(focus, "role", None),
			"target": target,
			"targetStates": _states(target) or frozenset(),
			"targetValue": _value(target),
			"key": key,
			"mode": mode,
			"keyTime": self._keyTime,
			"role": getattr(target, "role", None),
		}
		el = None
		try:
			if info is None:
				info = ti.makeTextInfo(target)
			el, _role = collector.elementFromObj("live", target, getattr(info, "_startOffset", 0), collector.CaretRef(ti, info))
		except Exception:
			try:
				el, _role = collector.elementFromObj("live", target, 0, None)
			except Exception:
				el = None
		snap["element"] = el
		return snap

	# ------------------------------------------------------------ Escape

	def _prepareEscape(self):
		focus = api.getFocusObject()
		ti = _browseDoc(focus)
		if ti is None or not getattr(ti, "isReady", False):
			log.info("Accessibility Auditor live: skipped escape, focus is not in a browser document")
			return
		passThrough = bool(getattr(ti, "passThrough", False))
		caret = None
		if not passThrough:
			try:
				caret = ti.makeTextInfo(textInfos.POSITION_CARET).NVDAObjectAtStart
			except Exception:
				caret = None
		context = _popupContext(focus) or _popupContext(caret)
		if context is None:
			log.info("Accessibility Auditor live: skipped escape, no open dialog or menu around the caret or focus")
			return
		snap = self._snapshot(ti, focus, context, None, "escape", "focus" if passThrough else "browse")
		snap["passThrough"] = passThrough
		log.info("Accessibility Auditor live: observed escape in %s %r, checking later" % (
			getattr(context, "role", None), getattr(context, "name", "")))
		tones.beep(1500, 15, left=20, right=20)
		core.callLater(int(max(1, min(15, self.plugin.liveDelay())) * 1000), self._check, snap)

	# ------------------------------------------------------------ Tab: traps and focus targets

	def _scheduleTab(self, shift=False):
		core.callLater(400, self._safeCall, self._afterTab, shift)

	def _afterTab(self, shift=False):
		if not self.active:
			return
		focus = api.getFocusObject()
		ti = _browseDoc(focus)
		log.info("Accessibility Auditor live: after tab, focus role=%s name=%r location=%s hidden=%s history=%d" % (
			getattr(focus, "role", None), getattr(focus, "name", ""), _location(focus), _isHidden(focus), len(self._tabHistory)))
		if ti is None or getattr(focus, "role", None) in DOCUMENT_ROLES:
			self._tabHistory = []
			return
		if self._tabHistory and self._tabHistory[-1][0] is not ti:
			self._tabHistory = []
		offset = _offsetOf(ti, focus)
		prev = self._tabHistory[-1] if self._tabHistory else None
		log.info("Accessibility Auditor live: tab order %s, offset %s, previous %s" % (
			"backwards (shift)" if shift else "forwards", offset, prev[2] if prev else "none (first Tab in this run)"))
		self._tabHistory.append((ti, focus, offset))
		del self._tabHistory[:-TAB_HISTORY]
		if prev is not None and not shift:
			self._checkOrder(ti, prev, focus, offset)
		self._checkFocusTarget(ti, focus)
		self._checkTrap(ti)

	def _checkFocusTarget(self, ti, focus):
		role = getattr(focus, "role", None)
		name = (getattr(focus, "name", "") or "").strip()
		if _isHidden(focus):
			# Browsers scroll the focused element into view a moment after focus; look again before reporting.
			core.callLater(700, self._safeCall, self._recheckHidden, ti, focus)
			return
		self._checkGeneric(ti, focus, role, name)

	def _recheckHidden(self, ti, focus):
		if not self.active or api.getFocusObject() != focus:
			return
		role = getattr(focus, "role", None)
		name = (getattr(focus, "name", "") or "").strip()
		if not _isHidden(focus):
			log.info("Accessibility Auditor live: %r became visible after scrolling, not reported" % name)
			self._checkGeneric(ti, focus, role, name)
			return
		log.info("Accessibility Auditor live: focus target still hidden: location=%s states=%s" % (_location(focus), sorted(_states(focus) or [])))
		snap = self._snapshot(ti, focus, focus, None, "tab", "focus")
		self._record(ti, snap["element"], rules.MODERATE, "live-focus-hidden", _("Focus moved to an invisible element"), "2.4.3, 2.4.7",
			_("Tab moved focus to '{name}' ({role}), which is hidden, off-screen or has no size on screen. Keyboard users lose sight of "
			  "where they are; screen reader users reach content that is not meant to be available.").format(
				name=rules.shorten(name, 50) or "-", role=getattr(role, "displayString", "-")),
			_("Remove hidden elements from the tab order: use the hidden attribute or display:none, or add inert or "
			  "tabindex=\"-1\" to the content of closed menus and off-screen panels."))

	def _checkGeneric(self, ti, focus, role, name):
		if role in GENERIC_ROLES and not name:
			snap = self._snapshot(ti, focus, focus, None, "tab", "focus")
			self._record(ti, snap["element"], rules.SERIOUS, "live-focus-generic", _("Focusable element without a role or name"), "4.1.2",
				_("Tab moved focus to an element that is passed to NVDA only as '{role}', without a name. Users hear nothing "
				  "meaningful and cannot tell what it does.").format(role=getattr(role, "displayString", "-")),
				_("If it is interactive, use a native control or give it a role and an accessible name. If it is not, remove "
				  "tabindex so it does not receive focus."))

	def _checkOrder(self, ti, prev, focus, offset):
		"""Tab moved focus backwards in the document: positive tabindex or script-driven focus order."""
		_pti, prevObj, prevOff = prev
		if offset is None or prevOff is None or offset >= prevOff:
			return
		if _inDialog(focus) or _inDialog(prevObj):
			return
		key = id(ti)
		if key in self._orderReported:
			return
		self._orderReported.add(key)
		prevName = rules.shorten((getattr(prevObj, "name", "") or "").strip(), 40) or "-"
		name = rules.shorten((getattr(focus, "name", "") or "").strip(), 40) or "-"
		log.info("Accessibility Auditor live: tab moved backwards from offset %s (%r) to %s (%r)" % (prevOff, prevName, offset, name))
		snap = self._snapshot(ti, focus, focus, None, "tab", "focus")
		self._record(ti, snap["element"], rules.SERIOUS, "live-focus-order", _("Tab order does not follow the reading order"), "2.4.3",
			_("Tab moved focus from '{prev}' back to '{name}', which comes earlier on the page. Keyboard and screen reader users "
			  "jump around the page and may skip fields. Usually caused by positive tabindex values (tabindex=\"1\" and up) or "
			  "by script that moves focus.").format(prev=prevName, name=name),
			_("Remove positive tabindex values and arrange the elements in the code in the order they should be used; "
			  "use only tabindex=\"0\" or \"-1\"."))

	def _checkTrap(self, ti):
		if len(self._tabHistory) < TRAP_WINDOW:
			return
		recent = [o for t, o, _off in self._tabHistory[-TRAP_WINDOW:]]
		distinct = []
		for o in recent:
			if not any(o == d for d in distinct):
				distinct.append(o)
		log.info("Accessibility Auditor live: trap check, last %d tabs reached %d distinct elements" % (TRAP_WINDOW, len(distinct)))
		if len(distinct) > TRAP_MAX_DISTINCT:
			return
		if any(_inDialog(o) for o in distinct):
			log.info("Accessibility Auditor live: focus cycles inside a dialog (expected for modal dialogs)")
			self._tabHistory = []
			return
		names = ", ".join("'%s'" % rules.shorten(getattr(o, "name", "") or "-", 30) for o in distinct)
		snap = self._snapshot(ti, distinct[0], distinct[0], None, "tab", "focus")
		self._record(ti, snap["element"], rules.SERIOUS, "live-keyboard-trap", _("Possible keyboard trap"), "2.1.2",
			_("After {count} Tab presses focus kept cycling between only {distinct} elements ({names}) outside any dialog. "
			  "Keyboard users may be unable to leave this part of the page.").format(
				count=TRAP_WINDOW, distinct=len(distinct), names=names),
			_("Make sure Tab and Shift+Tab can move focus out of every component. Do not move focus back with script on "
			  "blur or keydown; only modal dialogs may keep focus inside, and they must close with Escape."))
		self._tabHistory = []

	# ------------------------------------------------------------ arrow keys in widgets

	def _prepareArrow(self, key):
		focus = api.getFocusObject()
		ti = _browseDoc(focus)
		if ti is None or not getattr(ti, "passThrough", False):
			log.info("Accessibility Auditor live: arrow %s skipped, not in focus mode" % key)
			return  # in browse mode arrows move NVDA's own cursor
		if getattr(focus, "role", None) not in ARROW_ROLES:
			log.info("Accessibility Auditor live: arrow %s skipped, role %s is not monitored" % (key, getattr(focus, "role", None)))
			return
		if getattr(focus, "role", None) in COMBO_ROLES and not _isSelectList(focus):
			log.info("Accessibility Auditor live: arrow %s skipped on an editable combo box (suggestions)" % key)
			return
		title, url = self._identity(ti)
		snap = {"ti": ti, "focus": focus, "states": _states(focus), "value": _value(focus),
		        "length": _storyLength(ti), "key": key, "title": title, "url": url,
		        "role": getattr(focus, "role", None) or self._lastFocus[2], "name": self._focusName(focus),
		        "keyTime": self._keyTime}
		try:
			snap["element"], _r = collector.elementFromObj("live", focus, 0, collector.CaretRef(ti, ti.makeTextInfo(focus)))
		except Exception:
			snap["element"] = None
		core.callLater(600, self._safeCall, self._afterArrow, snap)

	def _afterArrow(self, snap):
		if not self.active:
			return
		focus = snap["focus"]
		role = snap.get("role")
		navigated = not _alive(snap["ti"]) or collector.pageIdentity(snap["ti"])[1] != snap["url"]
		if navigated:
			log.info("Accessibility Auditor live: arrow %s on role=%s changed the page" % (snap["key"], role))
			if role in SELECTION_ROLES:
				self._recordContextChange(snap, _("arrow key"))
			return
		if role in SELECTION_ROLES and not snap.get("late"):
			# Page loads can take longer than the first check; look once more for a context change.
			core.callLater(2500, self._safeCall, self._lateNavigationCheck, snap)
		log.info("Accessibility Auditor live: arrow %s on role=%s value %r -> %r" % (
			snap["key"], role, snap["value"], _value(focus)))
		ident = (role, snap.get("name", ""))
		changed = (api.getFocusObject() != focus or _states(focus) != snap["states"] or _value(focus) != snap["value"]
		           or _storyLength(snap["ti"]) != snap["length"] or self._changedSince(focus, snap["keyTime"]))
		if changed:
			log.info("Accessibility Auditor live: arrow %s had an effect on %r" % (snap["key"], ident[1]))
			self._arrowMisses.pop(ident, None)
			return
		if _isNativeSelect(focus):
			log.info("Accessibility Auditor live: native select, arrow behaviour is the browser's; not evaluated")
			return
		misses = self._arrowMisses.get(ident, 0) + 1
		self._arrowMisses[ident] = misses
		log.info("Accessibility Auditor live: arrow %s had no effect on %r (%d)" % (snap["key"], ident[1], misses))
		if misses < 2:
			return  # one press may simply be at the end of a list
		self._arrowMisses.pop(ident, None)
		ti = snap["ti"]
		s2 = self._snapshot(ti, focus, focus, None, "arrow", "focus")
		self._record(ti, s2["element"], rules.SERIOUS, "live-arrow-no-effect", _("Arrow keys had no effect"), "2.1.1",
			_("Arrow keys were pressed several times on '{name}' ({role}) in focus mode, but focus, selection and value "
			  "did not change. Tabs, menus, radio groups, lists and sliders are expected to work with arrow keys.").format(
				name=rules.shorten(ident[1] or "", 50) or "-", role=getattr(ident[0], "displayString", "-")),
			_("Implement the keyboard pattern of the widget (WAI-ARIA Authoring Practices): move focus or selection with the "
			  "arrow keys and update aria-selected / aria-checked / aria-valuenow."))

	def _lateNavigationCheck(self, snap):
		if not self.active:
			return
		if not _alive(snap["ti"]) or collector.pageIdentity(snap["ti"])[1] != snap["url"]:
			log.info("Accessibility Auditor live: page changed shortly after arrow %s on a selection" % snap["key"])
			self._recordContextChange(dict(snap, late=True), _("arrow key"))

	# ------------------------------------------------------------ form errors

	def _checkFormErrors(self, ti):
		try:
			items = ti._iterNodesByType("formField", "next", None)
		except Exception:
			return
		count = 0
		try:
			for item in items:
				count += 1
				if count > 400:
					break
				try:
					obj = item.obj
				except Exception:
					continue
				states = _states(obj) or frozenset()
				if STATE_INVALID is None or STATE_INVALID not in states:
					continue
				desc = (getattr(obj, "description", "") or "").strip()
				try:
					err = getattr(obj, "errorMessage", None)
				except Exception:
					err = None
				if desc or err:
					continue
				el, _role = collector.elementFromObj("live", obj, getattr(item.textInfo, "_startOffset", 0), item)
				self._record(ti, el, rules.SERIOUS, "live-error-not-linked", _("Error message not linked to the field"), "3.3.1, 4.1.3",
					_("'{name}' became invalid after submitting, but no error description is linked to it (aria-describedby or "
					  "aria-errormessage). Screen reader users hear that the field is invalid, not what is wrong.").format(
						name=rules.shorten(obj.name or "", 50) or "-"),
					_('Link the visible error text to the field: <input aria-invalid="true" aria-describedby="email-error"> '
					  '<span id="email-error">Enter a valid e-mail address</span>. Announce a summary of errors or move focus '
					  'to the first invalid field.'))
		except Exception:
			log.debugWarning("Accessibility Auditor live: form error check failed", exc_info=True)

	def _target(self, ti, focus):
		"""(object, textInfo, mode) for the element the key acts on."""
		if getattr(ti, "passThrough", False):
			return focus, ti.makeTextInfo(focus), "focus"
		info = ti.makeTextInfo(textInfos.POSITION_CARET)
		obj = info.NVDAObjectAtStart
		depth = 0
		while obj is not None and depth < 5:
			role = getattr(obj, "role", None)
			states = _states(obj) or frozenset()
			if role in ACTION_ROLES or role in EDIT_ROLES or (STATE_CLICKABLE is not None and STATE_CLICKABLE in states):
				return obj, info, "browse"
			if role in DOCUMENT_ROLES:
				break
			obj = obj.parent
			depth += 1
		return None, None, "browse"

	def _prepare(self, key):
		focus = api.getFocusObject()
		ti = _browseDoc(focus)
		if ti is None or not getattr(ti, "isReady", False):
			log.info("Accessibility Auditor live: skipped, focus is not in a ready browser document (focus role=%s, class=%s)" % (
				getattr(focus, "role", None), type(focus).__name__))
			return
		target, info, mode = self._target(ti, focus)
		if target is None:
			log.info("Accessibility Auditor live: skipped, no interactive element at the %s (mode=%s)" % (
				"focus" if mode == "focus" else "browse mode caret", mode))
			return
		role = getattr(target, "role", None)
		states = _states(target) or frozenset()
		clickable = STATE_CLICKABLE is not None and STATE_CLICKABLE in states
		skip = None
		if key == "enter" and _isSelectList(target):
			skip = "selection list (lists open with Alt+Down arrow or Space; Enter is not expected to do anything)"
		elif key == "enter":
			if role in EDIT_ROLES:
				if STATE_MULTILINE is not None and STATE_MULTILINE in states:
					skip = "multi-line text field"
				elif mode != "focus":
					skip = "Enter on a field in browse mode only switches to focus mode"
				else:
					skip = self._enterNotExpected(target)
			elif not (role in ACTION_ROLES or clickable):
				skip = "role %s is not monitored for Enter" % role
		else:
			if not (role in SPACE_ROLES or clickable):
				skip = "role %s is not monitored for Space" % role
		if skip:
			log.info("Accessibility Auditor live: skipped %s on %r: %s" % (key, getattr(target, "name", ""), skip))
			return
		snap = {
			"ti": ti,
			"url": self._identity(ti)[1],
			"title": self._identity(ti)[0],
			"length": _storyLength(ti),
			"focus": focus,
			"focusRole": getattr(focus, "role", None),
			"target": target,
			"targetStates": states,
			"targetValue": _value(target),
			"key": key,
			"mode": mode,
			"keyTime": self._keyTime,
			"role": role,
		}
		try:
			el, _role = collector.elementFromObj("live", target, getattr(info, "_startOffset", 0), collector.CaretRef(ti, info))
		except Exception:
			el = None
		snap["element"] = el
		log.info("Accessibility Auditor live: observed %s on role=%s name=%r mode=%s, length=%s, checking later" % (
			key, role, getattr(target, "name", ""), mode, snap["length"]))
		tones.beep(1500, 15, left=20, right=20)
		delay = int(max(1, min(15, self.plugin.liveDelay())) * 1000)
		core.callLater(delay, self._check, snap)

	# ------------------------------------------------------------ evaluating

	def _check(self, snap):
		try:
			self._evaluate(snap)
		except Exception:
			log.error("Accessibility Auditor live: check failed", exc_info=True)

	def _evaluate(self, snap):
		if not self.active:
			return
		ti = snap["ti"]
		if not _alive(ti) or collector.pageIdentity(ti)[1] != snap["url"]:
			self._log(snap, "document closed, reloaded or address changed -> effect")
			if snap["key"] == "space" and snap.get("role") in TOGGLE_ROLES:
				self._recordContextChange(dict(snap, focus=snap["target"]), _("Space"))
			return  # page closed, reloaded or navigated: something happened
		if snap["key"] == "escape" and snap.get("passThrough") and not getattr(ti, "passThrough", False):
			self._log(snap, "NVDA used Escape to switch to browse mode; the page did not receive it -> not evaluated")
			return
		newFocus = api.getFocusObject()
		newTi = _browseDoc(newFocus)
		if newTi is not None and newTi is not ti:
			self._log(snap, "another document has focus -> effect")
			return
		if newTi is None:
			self._log(snap, "focus left the document -> effect")
			return
		if collector.pageIdentity(ti)[1] != snap["url"]:
			self._log(snap, "address changed -> effect")
			return
		if snap["key"] in ("enter", "space"):
			self._checkFormErrors(ti)
		length = _storyLength(ti)
		lengthChanged = length is not None and snap["length"] is not None and length != snap["length"]
		target = snap["target"]
		# In browse mode NVDA may move focus onto the activated element itself; that is not an effect of the page.
		focusChanged = newFocus != snap["focus"] and newFocus != target
		el = snap["element"]
		key = _keyLabel(snap["key"])

		if focusChanged:
			self._log(snap, "focus moved -> effect (checking focus loss)")
			if (getattr(newFocus, "role", None) in DOCUMENT_ROLES and snap["focusRole"] not in DOCUMENT_ROLES):
				self._record(ti, el, rules.MODERATE, "live-focus-lost", _("Focus lost after activation"), "2.4.3",
					_("After pressing {key} on '{name}', focus fell back to the page itself. Screen reader and keyboard users "
					  "lose their place and have to find the content again.").format(key=key, name=self._name(el)),
					_("After an action that removes or replaces the focused element (closing a dialog, deleting a row), move focus "
					  "to a logical place with element.focus(): the trigger button, the next item or the updated content."))
			return

		newStates = _states(target)
		if newStates is None:
			self._log(snap, "target gone -> effect")
			return  # element went away: something happened
		stateChanged = (newStates != snap["targetStates"] or _value(target) != snap["targetValue"]
		                or self._changedSince(target, snap.get("keyTime", 0)))
		role = getattr(target, "role", None)

		if role in EDIT_ROLES:
			# Search and other single-line fields: closing an autocomplete list or a small change is not a result.
			# A real effect is navigation (handled above), focus moving elsewhere (handled above),
			# results appearing (content grows) or the content being replaced on a large scale.
			before = snap["length"] or 0
			grew = length is not None and length > before + 150
			replaced = length is not None and before and (before - length) > max(300, before * 0.2)
			if grew or replaced:
				self._log(snap, "edit: content grew/replaced (%s -> %s) -> effect" % (before, length))
				return
			self._log(snap, "edit: no navigation, no focus move, content %s -> %s, stateChanged=%s -> NO EFFECT" % (
				before, length, stateChanged))
		elif lengthChanged:
			self._checkDisclosure(ti, snap, length, el)
			if (STATE_HASPOPUP is not None and STATE_HASPOPUP in snap["targetStates"]
					and length > snap["length"] + 100 and not stateChanged):
				self._record(ti, el, rules.MINOR, "live-popup-focus", _("Focus did not move into the opened content"), "2.4.3",
					_("'{name}' opens a popup (menu or dialog). After pressing {key} new content appeared, but focus stayed on the "
					  "trigger. Verify that keyboard users can reach the new content.").format(name=self._name(el), key=key),
					_("Move focus into the opened menu or dialog, and return it to the trigger when it closes. "
					  "For menus that stay closed, update aria-expanded."))
			self._log(snap, "content changed (%s -> %s) -> effect" % (snap["length"], length))
			return
		elif stateChanged:
			self._log(snap, "state/value changed -> effect")
			return
		else:
			self._log(snap, "nothing changed -> NO EFFECT")

		seconds = self.plugin.liveDelay()
		if snap["key"] == "escape":
			self._record(ti, el, rules.MODERATE, "live-escape-no-effect", _("Escape did not close the dialog or menu"), "",
				_("Escape was pressed in '{name}' ({role}). Within {seconds} seconds it did not close and nothing else changed. "
				  "Keyboard and screen reader users expect Escape to close dialogs, menus and popups.").format(
					name=self._name(el), role=getattr(role, "displayString", "-"), seconds=seconds),
				_("Close the dialog or popup on Escape (keydown handler on the dialog) and return focus to the element "
				  "that opened it. Native <dialog> opened with showModal() does this automatically."))
			return
		if snap["mode"] == "focus":
			how = _("in focus mode (the key went straight to the browser)")
		else:
			how = _("in browse mode (NVDA activated the element)")
		wcag = "" if role in EDIT_ROLES else "2.1.1, 4.1.3"
		self._record(ti, el, rules.SERIOUS, "live-no-effect", _("{key} had no effect").format(key=key), wcag,
			_("{key} was pressed on '{name}' {how}. Within {seconds} seconds nothing changed: no new page, no content update, "
			  "no focus change and no state change. The action may not work with the keyboard, or its result is not "
			  "conveyed to screen readers.").format(key=key, name=self._name(el), how=how, seconds=seconds),
			_("Make the action work with the keyboard (use native elements: a button for actions, a form for search so Enter "
			  "submits). If the result appears visually, update the page content accessibly or announce it with a live region "
			  "(role=\"status\")."))

	@staticmethod
	def _log(snap, decision):
		log.info("Accessibility Auditor live: key=%s mode=%s role=%s name=%r -> %s" % (
			snap["key"], snap["mode"], getattr(snap["target"], "role", None),
			(snap["element"].name if snap["element"] is not None else ""), decision))

	@staticmethod
	def _name(el):
		if el is None:
			return "-"
		return rules.shorten(el.name, 50) or el.roleLabel or "-"

	def _checkDisclosure(self, ti, snap, length, el):
		"""A button that shows content on one press and hides it again on the next, without aria-expanded."""
		target = snap["target"]
		if snap.get("role") not in DISCLOSURE_ROLES:
			return
		states = set(snap["targetStates"] or ()) | set(_states(target) or ())
		if {s for s in (STATE_EXPANDED, STATE_COLLAPSED, STATE_HASPOPUP) if s is not None} & states:
			return
		before = snap["length"] or 0
		if abs(length - before) < 20:
			return
		key = (snap.get("url"), getattr(target, "name", "") or "", snap.get("role"))
		prev = self._toggles.get(key)
		self._toggles[key] = (before, length)
		if len(self._toggles) > 200:
			self._toggles.pop(next(iter(self._toggles)))
		if prev is None:
			self._log(snap, "content changed by %d; remembering for disclosure check" % (length - before))
			return
		pBefore, pAfter = prev
		tol = max(10, abs(pAfter - pBefore) * 0.1)
		if abs(before - pAfter) <= tol and abs(length - pBefore) <= tol:
			self._toggles.pop(key, None)
			self._record(ti, el, rules.SERIOUS, "live-disclosure-no-state", _("Show/hide button does not report its state"),
				"4.1.2",
				_("'{name}' shows content on one press and hides it on the next (like an accordion), but does not tell NVDA "
				  "whether the content is expanded or collapsed.").format(name=self._name(el)),
				_('Use a <button> with aria-expanded="false" and set it to "true" while the content is shown; optionally '
				  'aria-controls="panel-id". For a heading-style accordion put the button inside the heading: '
				  '<h3><button aria-expanded="false">Shipping</button></h3>.'))

	def _enterNotExpected(self, field):
		"""Enter is expected to act only in search fields and in fields inside a form (implicit submission)."""
		try:
			inForm, inSearch = collector._formContext(field)
		except Exception:
			return None
		if inForm != "0":
			return None  # inside a form, or unknown
		try:
			attrs = dict(getattr(field, "IA2Attributes", None) or {})
		except Exception:
			attrs = {}
		attrs["_inSearch"] = inSearch
		el = rules.Element(kind="formField", name=getattr(field, "name", "") or "", attrs=attrs)
		if rules.isSearchField(el) or collector.searchAncestor(field) or collector.searchButtonNearby(field):
			return None
		return ("text field outside a form and not a search field (Enter is not expected to do anything; "
		        "id=%r class=%r ancestors: %s)" % (attrs.get("id", ""), attrs.get("class", ""), collector.ancestry(field)))

	def _recordContextChange(self, snap, keyName):
		focus = snap["focus"]
		el = snap.get("element")
		name = rules.shorten(snap.get("name") or (el.name if el is not None else "") or getattr(focus, "name", ""), 50) or "-"
		role = getattr(snap.get("role") or getattr(focus, "role", None), "displayString", "-")
		self._record(snap["ti"], el, rules.SERIOUS, "live-context-change", _("Changing the selection changed the page"), "3.2.2",
			_("On '{name}' ({role}), the selection was changed with {key} and the page changed immediately (new page or address). "
			  "Keyboard users who browse the options with the arrow keys leave the page without meaning to.").format(
				name=name, role=role, key=keyName),
			_("Do not navigate or submit on the change event. Apply the selection with a separate button (e.g. 'Apply' or 'Sort'), "
			  "or tell the user beforehand that changing it opens a new page."),
			pageInfo=(snap.get("title", ""), snap.get("url", "")))

	@staticmethod
	def _outerContext(outer, inner):
		"""'In a dialog under heading ...' using the position of the nested document in the page around it."""
		try:
			info = outer.makeTextInfo(inner.rootNVDAObject)
			heading = next(outer._iterNodesByType("heading", "previous", info), None)
			name = (heading.obj.name or heading.label or "").strip() if heading is not None else ""
		except Exception:
			return ""
		if not name:
			return _("In a dialog")
		# Translators: location of a live finding inside a dialog, e.g. "In a dialog under heading '20. Date picker'".
		return _("In a dialog under heading '{name}'").format(name=rules.shorten(name, 50))

	@staticmethod
	def _liveContext(ti, el):
		"""Nearest heading before the element in the document as it is now (offsets from the scan may be stale)."""
		ref = getattr(el, "ref", None) if el is not None else None
		try:
			info = ref._info() if hasattr(ref, "_info") else ref.textInfo.copy()
		except Exception:
			return ""
		try:
			heading = next(ti._iterNodesByType("heading", "previous", info), None)
		except Exception:
			heading = None
		if heading is None:
			return _("At the top of the page")
		try:
			name = (heading.obj.name or heading.label or "").strip()
		except Exception:
			name = ""
		if not name:
			return ""
		text = _("under heading '{name}'").format(name=rules.shorten(name, 50))
		return text[0].upper() + text[1:]

	def _record(self, ti, el, severity, ruleId, title, wcag, detail, fix, pageInfo=None):
		if pageInfo is not None:
			# The document may already be gone (the action navigated); file the finding under the page where it happened.
			title_, url = pageInfo
			pr = self.plugin.session.pageFor(None, title_, url)
			context = ""
		else:
			title_, url = self._identity(ti)
			pageTi = ti
			context = self._liveContext(ti, el)
			if not title_ and not url:
				# A dialog that NVDA opened as its own document: file the finding under the page around it.
				outer = _outerDoc(ti)
				if outer is not None:
					pageTi = outer
					title_, url = self._identity(outer)
					outerContext = self._outerContext(outer, ti)
					if outerContext and (not context or context == _("At the top of the page")):
						context = outerContext
				elif self._lastPageInfo:
					title_, url = self._lastPageInfo
			pr = self.plugin.session.pageFor(pageTi, title_, url)
		finding = rules.Finding(severity, ruleId, title, wcag, detail, fix, el, context, source="canli")
		ident = (ruleId, finding.locator, (el.name or "").strip() if el is not None else "")
		if any((f.ruleId, f.locator, (f.element.name or "").strip() if f.element is not None else "") == ident
		       for f in pr.liveFindings):
			# Translators: announced when live monitoring sees an issue that is already recorded.
			ui.message(_("Live monitoring: {title} (already recorded).").format(title=title))
			log.info("Accessibility Auditor live: already recorded %s" % ruleId)
			return
		pr.liveFindings.append(finding)
		log.info("Accessibility Auditor live: RECORDED %s: %s" % (ruleId, title))
		tones.beep(880, 60)
		# Translators: announced when live monitoring records a finding.
		ui.message(_("Live monitoring: {title}. Finding recorded.").format(title=title))
		if self.plugin.dialog:
			wx.CallAfter(self.plugin.dialog.refresh)
