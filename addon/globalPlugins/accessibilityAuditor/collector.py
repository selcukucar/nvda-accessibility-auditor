# -*- coding: utf-8 -*-
# Accessibility Auditor - collecting data from NVDA
# Copyright (C) 2026 Selçuk Uçar <info@selcukucar.com>

import re

import controlTypes
import speech
import textInfos
from logHandler import log
from textInfos.offsets import Offsets

from .rules import Element, PageData

MAX_PER_TYPE = 1500


def _roles(*names):
	out = set()
	for n in names:
		r = getattr(controlTypes.Role, n, None)
		if r is not None:
			out.add(r)
	return out


_HEADER_ROLES = _roles("TABLECOLUMNHEADER", "TABLEROWHEADER", "COLUMNHEADER", "ROWHEADER")
_BUTTON_ROLES = _roles("BUTTON", "TOGGLEBUTTON", "MENUBUTTON", "SPLITBUTTON")
_EDIT_ROLES = _roles("EDITABLETEXT", "COMBOBOX", "PASSWORDEDIT")
_CHECK_ROLES = _roles("CHECKBOX", "SWITCH", "RADIOBUTTON", "TOGGLEBUTTON")
# Etkileşimli sayılmayan, "kap" niteliğindeki roller
_GENERIC_ROLES = _roles("SECTION", "PARAGRAPH", "STATICTEXT", "TEXTFRAME", "GRAPHIC", "LISTITEM", "UNKNOWN", "GROUPING")
_INTERACTIVE_ROLES = _roles(
	"BUTTON", "TOGGLEBUTTON", "MENUBUTTON", "SPLITBUTTON", "LINK", "CHECKBOX", "SWITCH", "RADIOBUTTON",
	"EDITABLETEXT", "COMBOBOX", "LIST", "MENUITEM", "TAB", "SLIDER", "SPINBUTTON", "TREEVIEWITEM",
	"CHECKMENUITEM", "RADIOMENUITEM", "PASSWORDEDIT", "LABEL",
)
# Composite widgets and controls whose name, value or state is checked from the document walk
_WIDGET_ROLES = _roles("SLIDER", "SPINBUTTON", "PROGRESSBAR", "TREEVIEW", "TREEVIEWITEM", "TABCONTROL", "TAB", "DIALOG",
                       "RADIOBUTTON")
_ROLE = {n: getattr(controlTypes.Role, n, None) for n in (
	"TREEVIEW", "TREEVIEWITEM", "TABCONTROL", "TAB", "RADIOBUTTON", "GROUPING", "FORM", "SPINBUTTON", "SLIDER", "PROGRESSBAR")}
_EDITABLE = getattr(controlTypes.State, "EDITABLE", None)
CAROUSEL_RE = re.compile(r"(carousel|karusel|swiper|slick|splide|glide|owl-|slideshow|slayt)", re.I)
_CLICKABLE = getattr(controlTypes.State, "CLICKABLE", None)
_FOCUSABLE = getattr(controlTypes.State, "FOCUSABLE", None)

CONSENT_RE = re.compile(
	r"(okudum|kabul ediyorum|kabul ettim|onaylıyorum|onaylıyorum|onay veriyorum|rıza veriyorum|"
	r"rıza gösteriyorum|izin veriyorum|i agree|i accept|i have read)",
	re.I,
)
MAX_TEXT = 600000

# Ekran okuyucu kullanıcısı için anlamlı durumlar (sırasıyla)
_STATE_NAMES = (
	"REQUIRED", "INVALID_ENTRY", "UNAVAILABLE", "READONLY", "CHECKED", "PRESSED",
	"SELECTED", "EXPANDED", "COLLAPSED", "HASPOPUP",
)
_STATES = [s for s in (getattr(controlTypes.State, n, None) for n in _STATE_NAMES) if s is not None]


def _offset(item):
	try:
		return item.textInfo._startOffset
	except Exception:
		return 0


def _iterItems(ti, nodeType, page):
	try:
		iterator = ti._iterNodesByType(nodeType, "next", None)
	except NotImplementedError:
		return
	count = 0
	try:
		for item in iterator:
			yield item
			count += 1
			if count >= MAX_PER_TYPE:
				page.truncated.append(nodeType)
				return
	except NotImplementedError:
		return  # this kind of document does not support the element type
	except Exception:
		# Not only in debug logs: without this the page would look better than it is.
		log.warning("Accessibility Auditor: error while scanning %s" % nodeType, exc_info=True)
		page.failed.append("heading" if nodeType.startswith("heading") else nodeType)


def objInfo(obj):
	"""(ad, rol, rol etiketi, değer, IA2 nitelikleri, durum etiketleri)"""
	if obj is None:
		return "", None, "", "", {}, []
	try:
		name = obj.name or ""
	except Exception:
		name = ""
	try:
		role = obj.role
		roleLabel = role.displayString
	except Exception:
		role, roleLabel = None, ""
	try:
		value = obj.value or ""
	except Exception:
		value = ""
	try:
		attrs = dict(getattr(obj, "IA2Attributes", None) or {})
	except Exception:
		attrs = {}
	states = []
	try:
		objStates = obj.states
		states = [s.displayString for s in _STATES if s in objStates]
		attrs["_states"] = " ".join(sorted(getattr(s, "name", str(s)) for s in objStates))
	except Exception:
		pass
	if getattr(role, "name", None):
		attrs["_role"] = role.name
	return name, role, roleLabel, value, attrs, states


def elementFromObj(kind, obj, offset=0, ref=None):
	name, role, roleLabel, value, attrs, states = objInfo(obj)
	el = Element(
		kind=kind, name=name, roleLabel=roleLabel, value=value, attrs=attrs,
		offset=offset, states=states, ref=ref,
	)
	if role is None or (not roleLabel and not attrs.get("tag")):
		# The object disappeared while the page was read (e.g. a carousel re-rendered its slides).
		el.attrs["_unreadable"] = "1"
	return el, role


_TEXT_ROLES = _roles("STATICTEXT")


def _visibleText(obj, limit=25):
	"""Text content of an element, independent of aria-label: first from the element's own text
	(Chromium exposes button text there, without child objects), then from static text descendants."""
	try:
		text = obj.makeTextInfo(textInfos.POSITION_ALL).text or ""
		text = " ".join(text.replace("\ufffc", " ").split())
		if text:
			return text
	except Exception:
		pass
	parts = []
	queue = [(obj, 0)]
	seen = 0
	while queue and seen < limit:
		cur, depth = queue.pop(0)
		seen += 1
		try:
			if cur is not obj and cur.role in _TEXT_ROLES:
				if cur.name:
					parts.append(cur.name)
				continue
			if depth < 4:
				queue.extend((c, depth + 1) for c in cur.children)
		except Exception:
			continue
	return " ".join(" ".join(parts).split())


def _makeLabelled(kind, item):
	"""Like _make, and for elements named by aria-label/aria-labelledby also records their visible text."""
	el, obj, role = _make(kind, item)
	if obj is not None and (el.name or "").strip():
		try:
			el.attrs["_visible"] = _visibleText(obj)
		except Exception:
			pass
	return el, obj, role


def _make(kind, item, **extra):
	try:
		obj = item.obj
	except Exception:
		obj = None
	el, role = elementFromObj(kind, obj, _offset(item), item)
	for k, v in extra.items():
		setattr(el, k, v)
	if kind == "heading" and obj is not None:
		el.attrs["_frame"] = frameKey(obj)
	return el, obj, role


def frameKey(obj, maxDepth=30):
	"""Identifies the document (page or iframe) an element belongs to: headings and labels inside an embedded
	example frame belong to that frame, not to the page around it."""
	_DOC = getattr(controlTypes.Role, "DOCUMENT", None)
	_FRAME = getattr(controlTypes.Role, "INTERNALFRAME", None)
	try:
		cur = obj.parent
	except Exception:
		return ""
	depth = 0
	while cur is not None and depth < maxDepth:
		try:
			if cur.role in (_DOC, _FRAME):
				return str(getattr(cur, "IA2UniqueID", None) or id(cur))
			cur = cur.parent
		except Exception:
			return ""
		depth += 1
	return ""


SEARCH_ANCESTOR_DEPTH = 6


def _codeSays(attrs):
	from .rules import CODE_SEARCH_RE
	return bool(CODE_SEARCH_RE.search("%s %s" % (attrs.get("id") or "", attrs.get("class") or "")))


def fieldGroup(obj, maxDepth=15):
	"""Name of the nearest named group (fieldset/legend, role=group/radiogroup) and the frame the field is in;
	fields with the same label are told apart by these."""
	_GROUP = getattr(controlTypes.Role, "GROUPING", None)
	group = ""
	frame = frameKey(obj)
	try:
		cur = obj.parent
	except Exception:
		return ""
	depth = 0
	while cur is not None and depth < maxDepth:
		try:
			role = cur.role
			if not group and role == _GROUP and (cur.name or "").strip():
				group = cur.name.strip()
				break
			cur = cur.parent
		except Exception:
			break
		depth += 1
	if not group and not frame:
		return ""
	return "%s|%s" % (frame, group)


def searchAncestor(obj, levels=SEARCH_ANCESTOR_DEPTH):
	"""An ancestor whose id or class says search, e.g. <div class="searchBox"><input placeholder="Campaign"></div>."""
	try:
		cur = obj.parent
	except Exception:
		return False
	for _i in range(levels):
		if cur is None:
			return False
		try:
			attrs = cur.IA2Attributes or {}
		except Exception:
			attrs = {}
		if (attrs.get("tag") or "").lower() in ("body", "html", "#document"):
			return False
		if _codeSays(attrs):
			return True
		try:
			cur = cur.parent
		except Exception:
			return False
	return False


def searchButtonNearby(obj, levels=2):
	"""A button or link next to the field (in its parent or grandparent) that is a search button."""
	from .rules import SEARCH_RE, normalize
	try:
		container = obj.parent
	except Exception:
		return False
	for _level in range(levels):
		if container is None:
			return False
		try:
			children = container.children[:30]
		except Exception:
			children = []
		for child in children:
			if child == obj:
				continue
			try:
				attrs = dict(getattr(child, "IA2Attributes", None) or {})
				name = child.name or ""
				role = getattr(child.role, "name", "")
			except Exception:
				continue
			if role in ("BUTTON", "LINK", "GRAPHIC") and (SEARCH_RE.search(normalize(name)) or _codeSays(attrs)):
				return True
		try:
			container = container.parent
		except Exception:
			return False
	return False


def ancestry(obj, levels=6):
	"""Short description of the field's ancestors for the log: tag#id.class > ..."""
	out = []
	try:
		cur = obj.parent
	except Exception:
		return ""
	while cur is not None and len(out) < levels:
		try:
			a = cur.IA2Attributes or {}
			out.append("%s%s%s" % (a.get("tag", "?"), "#" + a["id"] if a.get("id") else "",
				"." + ".".join((a.get("class") or "").split()[:3]) if a.get("class") else ""))
			cur = cur.parent
		except Exception:
			break
	return " < ".join(out)


def _formContext(obj, maxDepth=40):
	"""Returns ('1'|'0'|'', '1'|'') for (inside a form, inside a search landmark). '' means unknown."""
	inForm = False
	inSearch = False
	sawTags = False
	try:
		parent = obj.parent
	except Exception:
		return "", ""
	depth = 0
	while parent is not None and depth < maxDepth:
		try:
			attrs = parent.IA2Attributes or {}
		except Exception:
			attrs = {}
		tag = (attrs.get("tag") or "").lower()
		roles = (attrs.get("xml-roles") or "").split()
		if tag:
			sawTags = True
		if tag == "form" or "form" in roles:
			inForm = True
		if "search" in roles:
			inSearch = True
		if tag in ("#document", "body", "html"):
			break
		try:
			parent = parent.parent
		except Exception:
			break
		depth += 1
	if not sawTags:
		return "", "1" if inSearch else ""
	return ("1" if inForm else "0"), ("1" if inSearch else "")


def _tableHasHeaders(obj, limit=400):
	if obj is None:
		return None
	queue = [(obj, 0)]
	seen = 0
	while queue:
		cur, depth = queue.pop(0)
		seen += 1
		if seen > limit:
			return None
		try:
			if cur is not obj and cur.role in _HEADER_ROLES:
				return True
			if depth < 4:
				for child in cur.children:
					queue.append((child, depth + 1))
		except Exception:
			continue
	return False


URL_RE = re.compile(r"^(https?|file|ftp)://", re.I)


def pageIdentity(ti):
	try:
		title = ti.rootNVDAObject.name or ""
	except Exception:
		title = ""
	url = ""
	for getter in (lambda: ti.documentConstantIdentifier, lambda: ti.rootNVDAObject.value):
		try:
			value = (getter() or "").strip()
		except Exception:
			value = ""
		if URL_RE.match(value):
			url = value
			break
	return title, url


def engineOf(ti):
	cls = type(ti)
	return "%s.%s" % (cls.__module__, cls.__name__)


def isIA2Document(ti):
	"""True for Firefox/Chromium documents accessed through IAccessible2 virtual buffers."""
	try:
		from virtualBuffers.gecko_ia2 import Gecko_ia2
		if isinstance(ti, Gecko_ia2):
			return True
	except Exception:
		pass
	mod = type(ti).__module__.lower()
	return "gecko_ia2" in mod or "chromium" in mod


def _u16(text):
	return len(text.encode("utf-16-le")) // 2


def _tail(parts, n):
	"""Parçaların sonundaki n karakteri döndürür."""
	if n <= 0:
		return ""
	out = []
	total = 0
	for part in reversed(parts):
		out.append(part)
		total += len(part)
		if total >= n:
			break
	return "".join(reversed(out))[-n:]


def _fieldAttrs(field):
	attrs = {}
	for key in ("tag", "id", "class", "placeholder"):
		v = field.get("IAccessible2::attribute_%s" % key)
		if v:
			attrs[key] = v
	return attrs


def walkDocument(ti, page):
	"""Belge metnini alanlarıyla birlikte bir kez dolaşır: özel kontrolleri, onay kutularını ve onay metinlerini toplar."""
	info = ti.makeTextInfo(textInfos.POSITION_ALL)
	parts = []
	py = 0
	u16 = 0
	stack = []  # [field, pyStart, u16Start, hasInteractiveChild, extra]
	clickables = []
	widgets = []
	carousels = []
	headerCells = []
	consent = []
	lastConsent = -10000
	curLang = ""
	for cmd in info.getTextWithFields():
		if isinstance(cmd, str):
			if curLang:
				page.languages[curLang] = page.languages.get(curLang, 0) + len(cmd)
			if py < MAX_TEXT:
				parts.append(cmd)
			if py < MAX_TEXT:
				m = CONSENT_RE.search(cmd)
				if m and u16 - lastConsent > 400:
					lastConsent = u16
					snippet = " ".join(cmd.split())[:120]
					consent.append(Element(kind="consent", name=snippet, roleLabel="metin", offset=u16,
						ref=OffsetRef(ti, u16, u16 + _u16(cmd))))
			py += len(cmd)
			u16 += _u16(cmd)
			continue
		if not isinstance(cmd, textInfos.FieldCommand):
			continue
		if cmd.command == "formatChange":
			try:
				curLang = cmd.field.get("language") or ""
			except Exception:
				curLang = ""
			continue
		if cmd.command == "controlStart":
			field = cmd.field
			role = field.get("role")
			if role in _CHECK_ROLES:
				page.checkOffsets.append(u16)
			if role in _INTERACTIVE_ROLES:
				for entry in stack:
					entry[3] = True
			extra = {}
			if role is not None and role == _ROLE["TREEVIEWITEM"]:
				depth = 0
				for entry in reversed(stack):
					if entry[0].get("role") == _ROLE["TREEVIEWITEM"]:
						if depth == 0:
							entry[4]["hasChild"] = True
						depth += 1
					elif entry[0].get("role") == _ROLE["TREEVIEW"]:
						break
				extra["depth"] = depth + 1
			stack.append([field, py, u16, False, extra])
		elif cmd.command == "controlEnd" and stack:
			field, pyStart, u16Start, hasInteractive, extra = stack.pop()
			states = field.get("states") or set()
			role = field.get("role")
			if extra.get("hasChildField") and (field.get("IAccessible2::attribute_tag") or "").lower() == "input":
				page.nativeInputs.append((u16Start, u16))
			if stack:
				stack[-1][4]["hasChildField"] = True
			try:
				if role in _WIDGET_ROLES:
					text = " ".join(_tail(parts, py - pyStart).split())[:80] if py < MAX_TEXT else ""
					w = _widget(ti, field, role, states, stack, extra, u16Start, u16, text)
					if w is not None:
						widgets.append(w)
				elif role in _HEADER_ROLES and py < MAX_TEXT:
					text = " ".join(_tail(parts, py - pyStart).split())
					corner = str(field.get("table-rownumber")) == "1" and str(field.get("table-columnnumber")) == "1"
					if not text and not (field.get("name") or "").strip() and not corner:
						# An empty top-left corner cell of a table with row and column headers is not a problem.
						headerCells.append(_simpleElement(ti, field, role, u16Start, u16))
				# Carousels: report the outermost matching container once, not every slide.
				desc = " ".join(str(field.get("IAccessible2::attribute_%s" % k) or "") for k in ("roledescription", "class"))
				idx = extra.get("carouselIdx")
				if desc.strip() and CAROUSEL_RE.search(desc):
					el = _simpleElement(ti, field, role, u16Start, u16)
					if idx is not None:
						carousels[idx] = el
					elif stack and stack[-1][4].get("carouselIdx") is not None:
						idx = stack[-1][4]["carouselIdx"]
					else:
						carousels.append(el)
						idx = len(carousels) - 1
				if idx is not None and stack:
					stack[-1][4].setdefault("carouselIdx", idx)
			except Exception:
				log.debugWarning("Accessibility Auditor: widget check failed", exc_info=True)
			if (_CLICKABLE is not None and _CLICKABLE in states and role in _GENERIC_ROLES
					and not hasInteractive and py - pyStart <= 400 and py < MAX_TEXT):
				text = _tail(parts, py - pyStart)
				text = " ".join(text.split())
				if len(text) <= 80:
					name = (field.get("name") or "").strip() or text
					attrs = _fieldAttrs(field)
					if _FOCUSABLE is not None and _FOCUSABLE in states:
						attrs["_focusable"] = "1"
					try:
						roleLabel = role.displayString
					except Exception:
						roleLabel = ""
					clickables.append(Element(kind="clickable", name=name, roleLabel=roleLabel, attrs=attrs,
						offset=u16Start, ref=OffsetRef(ti, u16Start, u16)))
					for entry in stack:
						entry[3] = True  # dıştaki kapları tekrar raporlama
	if py >= MAX_TEXT:
		page.truncated.append("metin")
	page.textSample = "".join(parts)[:30000]
	page.elements["clickable"] = clickables[:MAX_PER_TYPE]
	page.elements["consent"] = consent
	page.elements["widget"] = widgets[:MAX_PER_TYPE]
	page.elements["carousel"] = carousels[:50]
	page.elements["emptyHeader"] = headerCells[:MAX_PER_TYPE]


def _stateLabels(states):
	out = []
	for st in _STATES:
		if st in states:
			try:
				out.append(st.displayString)
			except Exception:
				out.append(st.name.lower())
	return out


def _simpleElement(ti, field, role, start, end, kind="widget"):
	try:
		roleLabel = role.displayString
	except Exception:
		roleLabel = ""
	attrs = _fieldAttrs(field)
	states = field.get("states") or set()
	attrs["_role"] = getattr(role, "name", "") or ""
	attrs["_states"] = " ".join(getattr(st, "name", "") for st in _STATES if st in states)
	return Element(kind=kind, name=(field.get("name") or "").strip(), roleLabel=roleLabel, attrs=attrs,
		states=_stateLabels(states), offset=start, ref=OffsetRef(ti, start, end))


def _valueAt(ti, role, start):
	"""Value of a leaf control (slider, spin button) read from its object. None when it cannot be confirmed."""
	try:
		import textInfos.offsets
		info = ti.makeTextInfo(textInfos.offsets.Offsets(start, start))
		obj = info.NVDAObjectAtStart
		# An empty control has no text of its own; the object at its offset may be a parent or the next element.
		for _i in range(3):
			if obj is None or obj.role == role:
				break
			obj = obj.parent
		if obj is None or obj.role != role:
			log.info("Accessibility Auditor: value of %s at %d not readable (object role %r)" % (
				getattr(role, "name", role), start, getattr(getattr(info, "NVDAObjectAtStart", None), "role", None)))
			return None
		return obj.value or ""
	except Exception:
		return None


def _widget(ti, field, role, states, stack, extra, start, end, text=""):
	el = _simpleElement(ti, field, role, start, end)
	a = el.attrs
	if not el.name and text and role == _ROLE["TAB"]:
		el.name = text  # tabs are named from their content
	if _EDITABLE is not None and _EDITABLE in states:
		a["_editable"] = "1"
	if role in (_ROLE["SLIDER"], _ROLE["SPINBUTTON"], _ROLE["PROGRESSBAR"]):
		value = field.get("value")
		if value is None:
			value = field.get("IAccessible2::attribute_valuetext")
		source = "field"
		if value is None and role != _ROLE["PROGRESSBAR"]:
			value = _valueAt(ti, role, start)
			source = "object"
		if value is not None:
			a["_value"] = str(value)
			el.value = str(value)
		log.info("Accessibility Auditor: %s %r value=%r (from %s)" % (getattr(role, "name", role), el.name, value, source))
	elif role == _ROLE["TREEVIEWITEM"]:
		level = field.get("level") or field.get("IAccessible2::attribute_level") or extra.get("depth") or 1
		try:
			el.level = int(level)
		except Exception:
			el.level = 1
		if extra.get("hasChild"):
			a["_hasChild"] = "1"
		a["_group"] = _containerKey(stack, (_ROLE["TREEVIEW"],))
	elif role == _ROLE["TAB"]:
		a["_group"] = _containerKey(stack, (_ROLE["TABCONTROL"],))
	elif role == _ROLE["RADIOBUTTON"]:
		group = None
		for entry in reversed(stack):
			r = entry[0].get("role")
			roles = (entry[0].get("IAccessible2::attribute_xml-roles") or "").split()
			if r == _ROLE["GROUPING"] or "radiogroup" in roles:
				group = entry
				break
		if group is not None:
			a["_group"] = "g%d" % group[2]
			if (group[0].get("name") or "").strip():
				a["_groupNamed"] = "1"
		else:
			a["_group"] = _containerKey(stack, (_ROLE["FORM"],), default="page")
	return el


def _containerKey(stack, roles, default="none"):
	for entry in reversed(stack):
		r = entry[0].get("role")
		tag = (entry[0].get("IAccessible2::attribute_tag") or "").lower()
		if r in roles or (tag == "form" and _ROLE["FORM"] in roles):
			return "c%d" % entry[2]
	return default


def _rootLanguage(ti):
	"""Language reported by the document object (html lang), if the browser exposes it."""
	root = getattr(ti, "rootNVDAObject", None)
	if root is None:
		return "", {}
	info = {}
	lang = ""
	try:
		lang = root.language or ""
		info["obj.language"] = lang
	except Exception as e:
		info["obj.language"] = "error: %s" % e
	try:
		attrs = dict(getattr(root, "IA2Attributes", None) or {})
		info["IA2Attributes"] = {k: v for k, v in attrs.items() if k in ("language", "lang", "tag", "xml-roles")}
		if not lang:
			lang = attrs.get("language") or attrs.get("lang") or ""
	except Exception as e:
		info["IA2Attributes"] = "error: %s" % e
	return lang, info


def collect(ti):
	page = PageData()
	page.title, page.url = pageIdentity(ti)
	page.engine = engineOf(ti)
	page.fullSupport = isIA2Document(ti)
	els = page.elements
	try:
		walkDocument(ti, page)
	except Exception:
		log.warning("Accessibility Auditor: could not walk document text", exc_info=True)
		page.failed.append("text")
	rootInfo = {}
	try:
		page.rootLanguage, rootInfo = _rootLanguage(ti)
	except Exception:
		log.debugWarning("Accessibility Auditor: could not read document language", exc_info=True)
	log.debug("Accessibility Auditor diagnostics: engine=%s fullSupport=%s url=%r textLength=%d formattingLanguages=%r root=%r" % (
		page.engine, page.fullSupport, page.url, len(page.textSample), page.languages, rootInfo))

	els["graphic"] = [_make("graphic", it)[0] for it in _iterItems(ti, "graphic", page)]
	els["link"] = [_makeLabelled("link", it)[0] for it in _iterItems(ti, "link", page)]
	els["button"] = [_makeLabelled("button", it)[0] for it in _iterItems(ti, "button", page)]
	els["frame"] = [_make("frame", it)[0] for it in _iterItems(ti, "frame", page)]

	fields = []
	for it in _iterItems(ti, "formField", page):
		el, obj, role = _make("formField", it)
		if role in _BUTTON_ROLES:
			continue
		if obj is not None and role in _EDIT_ROLES:
			# Only when this NVDA version can report label relations; otherwise every field would look unlabelled.
			supported = any("_get_labeledBy" in c.__dict__ for c in type(obj).__mro__)
			el.attrs["_diagLabelSupport"] = "yes" if supported else "no"
			if supported:
				try:
					lb = obj.labeledBy
					el.attrs["_labelledBy"] = "1" if lb is not None else "0"
					el.attrs["_diagLabelledByName"] = repr(getattr(lb, "name", None)) if lb is not None else "None"
				except Exception as e:
					el.attrs["_diagLabelledByName"] = "error: %s" % type(e).__name__
			try:
				el.attrs["_diagPlaceholder"] = repr(getattr(obj, "placeholder", None))
			except Exception as e:
				el.attrs["_diagPlaceholder"] = "error: %s" % type(e).__name__
			try:
				inForm, inSearch = _formContext(obj)
				if inForm:
					el.attrs["_inForm"] = inForm
				group = fieldGroup(obj)
				if group:
					el.attrs["_fieldGroup"] = group
				if inSearch:
					el.attrs["_inSearch"] = inSearch
				elif searchAncestor(obj) and searchButtonNearby(obj):
					el.attrs["_searchHint"] = "1"  # search box by layout: search container and a search button
			except Exception:
				pass
		fields.append(el)
	els["formField"] = fields

	headings = []
	for level in range(1, 7):
		for it in _iterItems(ti, "heading%d" % level, page):
			el, obj, role = _make("heading", it, level=level)
			if not el.name.strip():
				try:
					el.name = (it.label or "").strip()
				except Exception:
					pass
			headings.append(el)
	headings.sort(key=lambda h: h.offset)
	els["heading"] = headings

	landmarks = []
	for it in _iterItems(ti, "landmark", page):
		el, obj, role = _make("landmark", it)
		xmlRoles = (el.attrs.get("xml-roles") or "").split()
		tag = (el.attrs.get("tag") or "").lower()
		el.landmarkRole = "main" if ("main" in xmlRoles or tag == "main") else (xmlRoles[0] if xmlRoles else tag)
		landmarks.append(el)
	els["landmark"] = landmarks

	tables = []
	for it in _iterItems(ti, "table", page):
		el, obj, role = _make("table", it)
		el.hasHeaders = _tableHasHeaders(obj)
		tables.append(el)
	els["table"] = tables

	if not page.textSample.strip() and not any(els.values()):
		page.failed.append("page")  # nothing at all was read: not the same as a page without issues
	return page


class CaretRef:
	"""Elle eklenen bulgular için: belgedeki konuma geri dönmeyi sağlar."""

	def __init__(self, ti, info):
		self.ti = ti
		self.bookmark = info.bookmark

	def _info(self):
		return self.ti.makeTextInfo(self.bookmark)

	def report(self):
		info = self._info()
		info.expand(textInfos.UNIT_LINE)
		speech.speakTextInfo(info, reason=controlTypes.OutputReason.CARET)

	def moveTo(self):
		if getattr(self.ti, "passThrough", False):
			self.ti.passThrough = False
		self.ti.selection = self._info()


class OffsetRef(CaretRef):
	"""Belgedeki bir metin konumuna dönmek için."""

	def __init__(self, ti, start, end):
		self.ti = ti
		self.bookmark = Offsets(start, start)


def captureCurrent(ti, focus):
	"""Tarama kipinde imlecin (odak kipinde odağın) bulunduğu öğeyi yakalar."""
	if getattr(ti, "passThrough", False):
		info = ti.makeTextInfo(focus)
	else:
		info = ti.makeTextInfo(textInfos.POSITION_CARET)
	obj = info.NVDAObjectAtStart
	offset = getattr(info, "_startOffset", 0)
	el, role = elementFromObj("manual", obj, offset, CaretRef(ti, info))
	return el
