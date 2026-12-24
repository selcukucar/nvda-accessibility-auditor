# -*- coding: utf-8 -*-
# Accessibility Auditor - rules
# Copyright (C) 2026 Selçuk Uçar <info@selcukucar.com>
# This module does not depend on NVDA at runtime (apart from translations) and can be tested outside NVDA.

import bisect
import re
from dataclasses import dataclass, field, replace
from typing import Any, Dict, List, Optional

try:
	import addonHandler
	addonHandler.initTranslation()
except ImportError:  # outside NVDA (tests)
	def _(s):
		return s

CRITICAL = "kritik"
SERIOUS = "ciddi"
MODERATE = "orta"
MINOR = "dusuk"

SEVERITY_ORDER = {CRITICAL: 0, SERIOUS: 1, MODERATE: 2, MINOR: 3}
SEVERITY_LABELS = {
	# Translators: severity of an accessibility issue.
	CRITICAL: _("Critical"),
	# Translators: severity of an accessibility issue.
	SERIOUS: _("Serious"),
	# Translators: severity of an accessibility issue.
	MODERATE: _("Moderate"),
	# Translators: severity of an accessibility issue.
	MINOR: _("Minor"),
}

# Translators: names of WCAG 2.2 success criteria (use the official translation if one exists).
WCAG_NAMES = {
	"1.1.1": _("Non-text Content"),
	"1.2.2": _("Captions (Prerecorded)"),
	"1.2.5": _("Audio Description (Prerecorded)"),
	"1.3.1": _("Info and Relationships"),
	"1.3.2": _("Meaningful Sequence"),
	"1.3.3": _("Sensory Characteristics"),
	"1.3.4": _("Orientation"),
	"1.3.5": _("Identify Input Purpose"),
	"1.4.1": _("Use of Color"),
	"1.4.2": _("Audio Control"),
	"1.4.3": _("Contrast (Minimum)"),
	"1.4.4": _("Resize Text"),
	"1.4.10": _("Reflow"),
	"1.4.11": _("Non-text Contrast"),
	"1.4.12": _("Text Spacing"),
	"1.4.13": _("Content on Hover or Focus"),
	"2.1.1": _("Keyboard"),
	"2.1.2": _("No Keyboard Trap"),
	"2.2.1": _("Timing Adjustable"),
	"2.2.2": _("Pause, Stop, Hide"),
	"2.3.1": _("Three Flashes or Below Threshold"),
	"2.4.1": _("Bypass Blocks"),
	"2.4.2": _("Page Titled"),
	"2.4.3": _("Focus Order"),
	"2.4.4": _("Link Purpose (In Context)"),
	"2.4.6": _("Headings and Labels"),
	"2.4.7": _("Focus Visible"),
	"2.4.11": _("Focus Not Obscured (Minimum)"),
	"2.5.3": _("Label in Name"),
	"2.5.8": _("Target Size (Minimum)"),
	"3.1.1": _("Language of Page"),
	"3.1.2": _("Language of Parts"),
	"3.2.1": _("On Focus"),
	"3.2.2": _("On Input"),
	"3.3.1": _("Error Identification"),
	"3.3.2": _("Labels or Instructions"),
	"3.3.3": _("Error Suggestion"),
	"3.3.4": _("Error Prevention (Legal, Financial, Data)"),
	"3.3.7": _("Redundant Entry"),
	"3.3.8": _("Accessible Authentication (Minimum)"),
	"4.1.2": _("Name, Role, Value"),
	"4.1.3": _("Status Messages"),
}

WCAG_RE = re.compile(r"\b\d\.\d{1,2}\.\d{1,2}\b")


def _wcagKey(n):
	try:
		return [int(p) for p in n.split(".")]
	except ValueError:
		return [99]


def wcagChoices():
	return ["%s %s" % (k, v) for k, v in sorted(WCAG_NAMES.items(), key=lambda kv: _wcagKey(kv[0]))]


def parseWcag(text):
	"""Extract criterion numbers from input such as '4.1.2 Name, Role, Value'."""
	nums = WCAG_RE.findall(text or "")
	return ", ".join(dict.fromkeys(nums)) if nums else (text or "").strip()


def wcagList(wcag):
	return [p.strip() for p in (wcag or "").split(",") if p.strip()]


def wcagDisplay(wcag):
	"""Criterion label, or a usability note for findings without a WCAG criterion."""
	if not wcagList(wcag) or wcag.strip() == "-":
		# Translators: shown instead of a WCAG criterion for usability findings.
		return _("Usability (no WCAG criterion)")
	return wcagLabel(wcag)


def wcagShort(wcag):
	"""'WCAG 4.1.2' or 'usability' for list lines."""
	if not wcagList(wcag) or wcag.strip() == "-":
		# Translators: short label for findings without a WCAG criterion.
		return _("usability")
	return "WCAG %s" % wcag


def wcagLabel(wcag):
	out = []
	for n in wcagList(wcag):
		out.append("%s %s" % (n, WCAG_NAMES[n]) if n in WCAG_NAMES else n)
	return "; ".join(out)


@dataclass
class Element:
	"""A plain summary of an element NVDA sees in browse mode."""
	kind: str  # graphic, link, button, formField, heading, landmark, table, frame, clickable, consent, manual
	name: str = ""
	roleLabel: str = ""
	level: int = 0
	value: str = ""
	attrs: Dict[str, str] = field(default_factory=dict)
	offset: int = 0
	hasHeaders: Optional[bool] = None
	landmarkRole: str = ""
	states: List[str] = field(default_factory=list)
	ref: Any = None  # object with report()/moveTo() to jump to the element

	@property
	def nvdaOutput(self):
		"""Name, role and important states passed to NVDA."""
		parts = [(self.name or "").strip(), self.roleLabel] + list(self.states)
		return ", ".join(p for p in parts if p)


@dataclass
class PageData:
	url: str = ""
	title: str = ""
	elements: Dict[str, List[Element]] = field(default_factory=dict)
	truncated: List[str] = field(default_factory=list)
	failed: List[str] = field(default_factory=list)  # parts that could not be read because of an error
	unreadable: int = 0  # elements that disappeared during the scan and were left out
	textSample: str = ""
	checkOffsets: List[int] = field(default_factory=list)
	nativeInputs: List[Any] = field(default_factory=list)  # (start, end) of native <input> elements with inner parts
	languages: Dict[str, int] = field(default_factory=dict)  # declared language -> characters (from text formatting)
	rootLanguage: str = ""  # language reported by the document object itself
	engine: str = ""
	fullSupport: bool = True  # False when the document is not an IAccessible2 browser document (e.g. UI Automation mode)

	def get(self, kind):
		return self.elements.get(kind, [])


@dataclass
class Finding:
	severity: str
	ruleId: str
	title: str
	wcag: str
	detail: str
	fix: str
	element: Optional[Element] = None
	context: str = ""
	source: str = "otomatik"  # otomatik | elle
	ignored: bool = False
	status: str = ""  # "" | yeni | devam | duzeldi
	instances: List[Element] = field(default_factory=list)  # all affected elements of a grouped finding
	groupKey: str = ""
	instanceContexts: List[str] = field(default_factory=list)  # location of each element in instances

	@property
	def count(self):
		return len(self.instances) or 1

	@property
	def locator(self):
		return describeLocator(self.element) if self.element else ""

	@property
	def isManual(self):
		return self.source == "elle"

	@property
	def isLive(self):
		return self.source == "canli"

	@property
	def key(self):
		"""Exact key of the finding. Matching between scans uses the more tolerant fingerprints() below."""
		if self.groupKey:
			return "group|%s|%s" % (self.ruleId, self.groupKey)
		name = (self.element.name or "").strip()[:80] if self.element else ""
		parts = [self.ruleId, self.locator, name, self.context]
		if self.isManual or self.isLive:
			parts.append(self.title)
		return "|".join(parts)


# ---------------------------------------------------------------- helpers

def trLower(text):
	"""casefold that handles Turkish dotted/dotless I."""
	return text.replace("İ", "i").replace("I", "ı").casefold()


def normalize(text):
	text = trLower(text or "").strip()
	text = re.sub(r"[\s\u00a0]+", " ", text)
	return text.strip(" .,:;!?…»›>-–—()[]\"'")


def shorten(text, n=60):
	text = " ".join((text or "").split())
	return text if len(text) <= n else text[:n - 1] + "…"


def describeLocator(el):
	if el is None:
		return ""
	attrs = el.attrs or {}
	tag = attrs.get("tag") or ""
	parts = []
	if attrs.get("id"):
		parts.append('id="%s"' % attrs["id"])
	if attrs.get("class"):
		classes = attrs["class"].split()
		cls = " ".join(classes[:3]) + (" …" if len(classes) > 3 else "")
		parts.append('class="%s"' % cls)
	if not tag and not parts:
		return ""
	return "<%s>" % " ".join([tag or "?"] + parts)


def describeElement(el):
	"""Short descriptor that tells similar findings apart in a list."""
	if el is None:
		return ""
	name = (el.name or "").strip()
	if name:
		return "'%s'" % shorten(name, 45)
	loc = describeLocator(el)
	# Translators: shown when an element has no text.
	return loc or _("(no text)")


class ContextFinder:
	"""Describes where an element is, using the nearest heading and nearest labelled field/button."""

	def __init__(self, page):
		self.headings = sorted(page.get("heading"), key=lambda h: h.offset)
		anchors = []
		for el in page.get("formField"):
			if (el.name or "").strip():
				# Translators: location anchor, e.g. "after field 'Password'".
				anchors.append((el.offset, _("after field '{name}'"), el))
		for el in page.get("button"):
			if (el.name or "").strip():
				# Translators: location anchor, e.g. "after button 'Sign up'".
				anchors.append((el.offset, _("after button '{name}'"), el))
		self.anchors = sorted(anchors, key=lambda a: a[0])

	def _before(self, items, offset, key):
		best = None
		for it in items:
			if key(it) < offset:
				best = it
			else:
				break
		return best

	def __call__(self, offset, exclude=None):
		heading = self._before(self.headings, offset + 1, lambda h: h.offset)
		if heading is exclude:
			heading = self._before(self.headings, offset, lambda h: h.offset)
		anchor = self._before(self.anchors, offset, lambda a: a[0])
		parts = []
		if heading is not None and (heading.name or "").strip():
			# Translators: location of an element, e.g. "under heading 'Products'".
			parts.append(_("under heading '{name}'").format(name=shorten(heading.name, 50)))
		if anchor is not None and anchor[2] is not exclude and (heading is None or anchor[0] > heading.offset):
			parts.append(anchor[1].format(name=shorten(anchor[2].name, 40)))
		if not parts:
			# Translators: location of an element before any heading or labelled control.
			return _("At the top of the page")
		text = ", ".join(parts)
		return text[0].upper() + text[1:]


# ---------------------------------------------------------------- language

# Only words that are typical of the language: short words shared with other languages ("de", "en", "da", "ne", "in", "an",
# "as"...) made Spanish, French or German pages look Turkish.
TR_STOPWORDS = {
	"ve", "bir", "bu", "için", "ile", "veya", "daha", "olarak", "gibi", "çok", "her", "sonra", "şu", "kadar", "tüm",
	"hakkında", "sizin", "bizim", "olan", "değil", "ancak", "nasıl", "tarafından", "göre", "üzere",
}
EN_STOPWORDS = {
	"the", "and", "of", "for", "your", "with", "are", "you", "this", "that", "by", "our", "from", "will", "can",
	"have", "not", "which", "these", "their", "about",
}
TR_CHARS = set("çğıöşüÇĞİÖŞÜ")
# Letters that tell Turkish apart from German, French, Spanish, Portuguese etc. (ç, ö and ü do not).
TR_ONLY_CHARS = set("ğışĞİŞ")
MIN_LANGUAGE_WORDS = 3  # different typical words needed before a language is reported
LANGUAGE_NAMES = {
	# Translators: language name.
	"tr": _("Turkish"),
	# Translators: language name.
	"en": _("English"),
}


def languageName(code):
	"""Human readable language name, using NVDA's list when available."""
	code = lang2(code)
	if code in LANGUAGE_NAMES:
		return LANGUAGE_NAMES[code]
	try:
		import languageHandler
		desc = languageHandler.getLanguageDescription(code)
		if desc:
			return desc
	except Exception:
		pass
	return code.upper()


def lang2(code):
	return (code or "").replace("_", "-").split("-")[0].strip().lower()


def detectLanguage(text):
	"""Simple detection: 'tr', 'en' or '' when unsure or when the text is in another language."""
	raw = re.findall(r"[^\W\d_]+", text or "")
	if len(raw) < 30:
		return ""
	if sum(1 for w in raw if "ə" in w.lower()) > len(raw) * 0.05:
		return ""  # Azerbaijani shares many words and letters with Turkish
	# Turkish and English lower-case "I" differently ("İLE" / "THIS").
	trHits = [w for w in map(trLower, raw) if w in TR_STOPWORDS]
	enHits = [w for w in (w.lower() for w in raw) if w in EN_STOPWORDS]
	tr = len(trHits) + sum(1 for w in raw if TR_ONLY_CHARS & set(w)) * 0.5
	en = len(enHits)
	if tr >= 8 and tr > en * 2 and len(set(trHits)) >= MIN_LANGUAGE_WORDS and tr >= len(raw) * 0.04:
		return "tr"
	if en >= 8 and en > tr * 2 and len(set(enHits)) >= MIN_LANGUAGE_WORDS and en >= len(raw) * 0.04:
		return "en"
	return ""


def declaredLanguage(page):
	if not page.fullSupport:
		return ""  # language info outside IA2 documents comes from system settings, not from the page
	if page.rootLanguage:
		return lang2(page.rootLanguage)
	if not page.languages:
		return ""
	totals = {}
	for code, chars in page.languages.items():
		k = lang2(code)
		if k:
			totals[k] = totals.get(k, 0) + chars
	return max(totals, key=totals.get) if totals else ""


def pageLanguage(page):
	return declaredLanguage(page) or detectLanguage(page.textSample)


EN_UI_STRONG = {
	"show", "hide", "password", "sign", "login", "logout", "log", "register", "submit", "send", "search",
	"close", "open", "next", "previous", "prev", "back", "cancel", "continue", "save", "delete", "edit",
	"more", "less", "read", "accept", "agree", "decline", "yes", "home", "cart", "add", "remove", "toggle",
	"visibility", "view", "expand", "collapse", "dismiss", "skip", "play", "pause", "mute", "unmute",
	"share", "like", "follow", "subscribe", "download", "upload", "filter", "sort", "select", "clear",
	"reset", "help", "settings", "account", "forgot", "image", "picture", "apply", "confirm", "done",
	"enter", "eye", "slide", "go", "basket", "checkout", "buy", "now", "learn",
	"terms", "privacy", "policy", "cookie", "cookies", "notifications", "language", "click", "here",
}
EN_UI_WEAK = {
	"menu", "logo", "ok", "up", "in", "out", "to", "the", "a", "an", "of", "your", "my", "me", "icon",
	"button", "link", "email", "e-mail", "phone", "name", "user", "username", "new", "profile", "and",
	"for", "on", "off", "all", "this", "page", "video", "online", "info",
}


def isEnglishLabel(name):
	name = (name or "").strip()
	if not name or TR_CHARS & set(name):
		return False
	tokens = re.findall(r"[A-Za-z]+(?:-[A-Za-z]+)?", name.lower())
	if not tokens or len(tokens) > 8:
		return False
	strong = sum(1 for t in tokens if t in EN_UI_STRONG)
	known = sum(1 for t in tokens if t in EN_UI_STRONG or t in EN_UI_WEAK)
	return strong >= 1 and known / len(tokens) >= 0.6


# ---------------------------------------------------------------- rules

FILE_NAME_RE = re.compile(
	r"(\.(jpe?g|png|gif|svg|webp|bmp|avif|ico)(\?.*)?$)|(^(img|dsc|image|screenshot|photo)[-_ ]?\d+)", re.I)
GENERIC_ALT = {
	"resim", "görsel", "gorsel", "fotoğraf", "fotograf", "foto", "grafik", "ikon", "simge",
	"image", "img", "photo", "picture", "graphic", "icon", "banner", "logo",
}
VAGUE_LINKS = {
	"tıklayın", "tıkla", "buraya tıklayın", "buraya tıkla", "tıklayınız", "burada", "buraya", "bu",
	"devamı", "devamını oku", "devamını okuyun", "daha fazla", "daha fazlası", "detay", "detaylar",
	"detaylı bilgi", "incele", "git", "link", "bağlantı",
	"click here", "click", "here", "more", "read more", "learn more", "details", "more info",
}
VAGUE_BUTTONS = {
	"x", "×", "✕", "✖", "...", "…", "+", "-", "<", ">", "»", "«", "‹", "›",
	"tıkla", "tıklayın", "buton", "düğme", "button", "click", "btn",
}


def _f(severity, ruleId, title, wcag, detail, fix, el=None, ctx=""):
	return Finding(severity, ruleId, title, wcag, detail, fix, el, ctx)


def checkPage(page, ctx):
	f = []
	if not (page.title or "").strip():
		f.append(_f(
			SERIOUS, "page-title", _("Page has no title"), "2.4.2",
			_("The page has no title. Screen reader users cannot identify it among tabs and windows."),
			_("Add a title that describes the page inside <head>: <title>Cart - Shop name</title>"),
		))
	return f


def checkLanguage(page, ctx):
	f = []
	if not page.fullSupport or len(page.textSample or "") < 500:
		return f
	detected = detectLanguage(page.textSample)
	declared = declaredLanguage(page)
	if detected and not declared:
		f.append(_f(
			MODERATE, "page-lang-missing", _("Page language is not passed to NVDA"), "3.1.1",
			_("No language information reached NVDA, although the content appears to be {lang}. "
			  "The lang attribute is probably missing; speech synthesizers may read the page with the wrong pronunciation.").format(
				lang=LANGUAGE_NAMES.get(detected, detected)),
			_('Declare the page language on the html element: <html lang="{code}">').format(code=detected),
		))
	elif detected and declared and detected != declared:
		f.append(_f(
			SERIOUS, "page-lang-wrong", _("Page language passed to NVDA does not match the content"), "3.1.1",
			_("NVDA receives the page language as {declared}, but the content appears to be {lang}. "
			  "The lang attribute is wrong or missing (when it is missing, browsers pass their own default language). "
			  "NVDA switches to the wrong voice and pronunciation.").format(
				declared=languageName(declared), lang=languageName(detected)),
			_('Declare the correct language on the html element: <html lang="{code}">').format(code=detected),
		))
	return f


def _namelessLinkOffsets(page):
	return sorted(l.offset for l in page.get("link") if not (l.name or "").strip() and l.offset is not None)


def _inNamelessLink(offsets, offset):
	"""An image at the start of a link that has no name: the link finding already covers it."""
	if offset is None:
		return False
	i = bisect.bisect_right(offsets, offset)
	return i > 0 and offset - offsets[i - 1] <= 2


def checkGraphics(page, ctx):
	f = []
	linkOffsets = _namelessLinkOffsets(page)
	for el in page.get("graphic"):
		name = (el.name or "").strip()
		c = ctx(el.offset)
		if not name and _inNamelessLink(linkOffsets, el.offset):
			continue
		if not name:
			f.append(_f(
				CRITICAL, "img-no-name", _("Image without alternative text"), "1.1.1",
				_("The image has no accessible name. NVDA only says 'graphic'; its content is not conveyed.") + _autoNote(el),
				_('If it carries information, add meaningful alt text: <img src="..." alt="Red leather bag">. '
				  'If it is decorative, use an empty alt (alt="") so screen readers skip it.'),
				el, c))
		elif FILE_NAME_RE.search(name):
			f.append(_f(
				SERIOUS, "img-filename", _("Alternative text looks like a file name"), "1.1.1",
				_("The image name looks like a file name: '{name}'. It tells the user nothing.").format(name=shorten(name, 80)),
				_("Replace the file name with alt text that describes the content or purpose of the image."),
				el, c))
		elif normalize(name) in GENERIC_ALT:
			f.append(_f(
				MODERATE, "img-generic", _("Image purpose is unclear (generic alternative text)"), "1.1.1",
				_("The image name is only '{name}'. What it shows or does is not clear.").format(name=name),
				_('Describe what the image shows. For a logo, use the company name: alt="Company name".'),
				el, c))
		elif len(name) > 150:
			f.append(_f(
				MINOR, "img-long", _("Alternative text is very long"), "1.1.1",
				_("The alternative text is {count} characters long. Long texts are tiring to listen to.").format(count=len(name)),
				_("Shorten the alt text; give long descriptions as page text or via aria-describedby."),
				el, c))
	return f


def checkLinks(page, ctx):
	f = []
	byText = {}
	for el in page.get("link"):
		name = (el.name or "").strip()
		c = ctx(el.offset)
		value = (el.value or "").strip()
		if not name:
			detail = _("The link has no accessible name. NVDA only says 'link'; where it goes is unclear.")
			if value:
				detail += " " + _("Target: {url}").format(url=value)
			if any(not (g.name or "").strip() and g.offset is not None and el.offset is not None
					and 0 <= g.offset - el.offset <= 2 for g in page.get("graphic")):
				detail += " " + _("The image inside it has no alternative text either.")
			detail += _autoNote(el)
			f.append(_f(
				CRITICAL, "link-no-name", _("Link without a name"), "2.4.4, 4.1.2", detail,
				_('Give the link visible text. For icon links: <a href="/cart" aria-label="My cart">...</a> '
				  'or give the image inside it alt text.'),
				el, c))
			continue
		if value.lower().startswith("javascript:") or value.endswith("#"):
			f.append(_f(
				MODERATE, "link-as-button", _("Link used as a button"), "4.1.2",
				_("'{name}' is a link but does not go anywhere (target: {url}). It probably performs an action; "
				  "screen reader users expect a new page and the Space key does not work.").format(name=shorten(name, 60), url=value),
				_('Use a button for actions: <button type="button">{name}</button>. Keep links for navigation.').format(name=shorten(name, 30)),
				el, c))
		norm = normalize(name)
		if norm in VAGUE_LINKS and not NAV_CLASS_RE.search(el.attrs.get("class") or "") and not _namesTarget(norm, value):
			f.append(_f(
				MODERATE, "link-vague", _("Link text is unclear"), "2.4.4",
				_("The link text is '{name}'. Read alone in the links list, its purpose is not clear.").format(name=name),
				_('Rewrite the text to describe the purpose ("Read the shipping conditions") or complete it with aria-label: '
				  '<a href="..." aria-label="Read more about shipping conditions">Read more</a>'),
				el, c))
			continue
		if value:
			byText.setdefault(norm, []).append(el)
	for norm, els in byText.items():
		targets = {_sameTarget(e.value) for e in els}
		if len(targets) > 1:
			first = els[0]
			f.append(_f(
				MINOR, "link-same-text", _("Links with the same text go to different places"), "2.4.4",
				_("{count} links with the text '{name}' go to {targets} different addresses. Users cannot tell them apart.").format(
					count=len(els), name=shorten(first.name, 60), targets=len(targets)),
				_("Make each link text distinguish its destination, or differentiate them with aria-label."),
				first, ctx(first.offset)))
	return f


# Links in menus and navigation are page names ("Details" is the name of a component page), not vague link text.
NAV_CLASS_RE = re.compile(r"nav|menu|breadcrumb|sidebar|toc", re.I)


def _namesTarget(norm, url):
	"""'Details' -> /components/details/: the text is the name of the page it opens, so it is not vague."""
	path = (url or "").split("#", 1)[0].split("?", 1)[0].rstrip("/")
	slug = path.rsplit("/", 1)[-1].replace("-", " ").replace("_", " ").lower()
	return bool(slug) and slug == norm


def _sameTarget(url):
	"""Addresses that lead to the same page: no fragment, no trailing slash, case-insensitive."""
	u = (url or "").split("#", 1)[0].strip().lower()
	return u[:-1] if u.endswith("/") else u


def checkButtons(page, ctx):
	f = []
	for el in page.get("button"):
		name = (el.name or "").strip()
		c = ctx(el.offset, exclude=el)
		if not name:
			f.append(_f(
				CRITICAL, "button-no-name", _("Button without a name"), "4.1.2",
				_("The button has no accessible name. NVDA only says 'button'; what it does is unclear."),
				_('Add visible text, or use aria-label on icon buttons: <button aria-label="Search"><svg aria-hidden="true">...</svg></button>'),
				el, c))
		elif normalize(name) in VAGUE_BUTTONS or len(normalize(name)) == 1:
			f.append(_f(
				MODERATE, "button-vague", _("Button name does not describe its purpose"), "2.4.6, 4.1.2",
				_("The button name is only '{name}'. NVDA reads it as is; the user cannot tell what it does.").format(name=name),
				_('Give a name that states the action: <button aria-label="Close dialog">×</button>'),
				el, c))
	return f


NAV_ROLES = {"TAB", "MENUITEM", "CHECKMENUITEM", "RADIOMENUITEM", "TREEVIEWITEM", "LISTITEM", "TREEVIEW"}
NAV_XML_ROLES = {"tab", "menuitem", "menuitemcheckbox", "menuitemradio", "treeitem", "option"}


def _isNav(el):
	attrs = el.attrs or {}
	return attrs.get("_role") in NAV_ROLES or bool(set((attrs.get("xml-roles") or "").split()) & NAV_XML_ROLES)


def checkFormFields(page, ctx):
	f = []
	byName = {}
	for el in page.get("formField"):
		name = (el.name or "").strip()
		c = ctx(el.offset, exclude=el)
		if not name and _isNav(el):
			# Tabs, menu items and tree items appear in NVDA's form field list, but are not fields to fill in.
			title = _("{role} without a name").format(role=el.roleLabel or _("element"))
			f.append(_f(
				SERIOUS, "widget-no-name", title[:1].upper() + title[1:], "4.1.2",
				_("NVDA announces only '{role}'. Users cannot tell what it is for.").format(role=el.roleLabel or _("element")),
				_("Put the visible tab text inside the element with role=\"tab\", or add aria-label to icon-only tabs."),
				el, c))
			continue
		if not name:
			f.append(_f(
				CRITICAL, "field-no-label", _("Form field without a label"), "1.3.1, 3.3.2, 4.1.2",
				_("{role} has no accessible label. The user cannot know what to enter.").format(role=el.roleLabel or _("Form field")),
				_('Associate a visible label: <label for="email">E-mail</label> <input id="email" type="email">. '
				  'A placeholder alone does not replace a label.'),
				el, c))
			continue
		placeholder = (el.attrs.get("placeholder") or "").strip()
		# Without a <label> (labelled-by relation) and without aria-label/aria-labelledby (explicit name),
		# a field's name can only come from its placeholder or title attribute.
		# Chromium reports where the name came from (name-from); otherwise fall back to the label relation.
		nameFrom = (el.attrs.get("name-from") or "").lower()
		if nameFrom:
			unlabelled = nameFrom in ("placeholder", "title")
		else:
			unlabelled = el.attrs.get("_labelledBy") == "0" and el.attrs.get("explicit-name") != "true"
		if (placeholder and normalize(placeholder) == normalize(name)) or unlabelled:
			f.append(_f(
				MODERATE, "field-placeholder-label", _("Field label comes only from the placeholder"), "3.3.2",
				_("The field '{name}' has no label element and no aria-label; its name comes from its placeholder or title. "
				  "The hint disappears as soon as the user types, and some assistive technologies do not read it.").format(name=shorten(name, 60)),
				_("Add a visible <label> element; use the placeholder only for an example value."),
				el, c))
		# Tabs, menu items and tree items in different widgets often share names; that is not a labelling problem.
		if el.attrs.get("_role") not in NAV_ROLES and not (set((el.attrs.get("xml-roles") or "").split()) & NAV_XML_ROLES):
			# Fields in differently named groups or in different frames (e.g. two date inputs with Day/Month/Year)
			# are told apart by their group name.
			byName.setdefault((normalize(name), el.roleLabel, el.attrs.get("_fieldGroup", "")), []).append(el)
	frameStarts = sorted(fr.offset for fr in page.get("frame"))
	for (norm, role, _group), els in byName.items():
		if len(els) > 1 and norm:
			# Copies of the same example in different iframes: same id (an id is unique within one document),
			# or each in its own frame segment of the page.
			ids = {(e.attrs.get("id") or "") for e in els}
			if len(ids) == 1 and "" not in ids:
				continue
			if frameStarts and len({bisect.bisect_right(frameStarts, e.offset) for e in els}) == len(els):
				continue
			first = els[0]
			f.append(_f(
				MINOR, "field-duplicate-label", _("Several fields share the same label"), "2.4.6",
				_("{count} fields are labelled '{name}'. Users cannot tell which one they are in.").format(
					count=len(els), name=shorten(first.name, 60)),
				_("Make the labels unique (e.g. 'Billing address' and 'Delivery address') or group them with fieldset/legend."),
				first, ctx(first.offset, exclude=first)))
	return f


def checkHeadings(page, ctx):
	f = []
	headings = sorted(page.get("heading"), key=lambda h: h.offset)
	if not headings:
		f.append(_f(
			SERIOUS, "no-headings", _("The page has no headings"), "1.3.1, 2.4.6",
			_("No heading elements were found. Screen reader users cannot move between sections with the H key."),
			_("Mark text that looks like a heading with <h1>–<h6>. The main heading of the page should be <h1>."),
		))
		return f
	if not any(h.level == 1 for h in headings):
		f.append(_f(
			MODERATE, "no-h1", _("No level 1 heading (H1)"), "1.3.1",
			_("The page has no H1. Users have trouble finding where the main content starts."),
			_("Mark the main heading of the page with <h1>."),
			headings[0], _("First heading: '{name}'").format(name=shorten(headings[0].name, 60))))
	prevByFrame = {}  # heading order is checked within each document; an example iframe has its own outline
	for h in headings:
		prev = prevByFrame.get(h.attrs.get("_frame", ""))
		if not (h.name or "").strip():
			f.append(_f(
				SERIOUS, "heading-empty", _("Empty heading"), "1.3.1, 2.4.6",
				_("A level {level} heading has no text. NVDA reads an empty heading.").format(level=h.level),
				_("Add text to the heading, or remove the <h*> tag if it is not a heading."),
				h, ctx(h.offset, exclude=h)))
		if prev and h.level > prev.level + 1:
			f.append(_f(
				MODERATE, "heading-skip", _("Heading level skipped"), "1.3.1",
				_("An H{prev} heading is followed directly by an H{cur} ('{name}'). The page structure becomes hard to follow.").format(
					prev=prev.level, cur=h.level, name=shorten(h.name, 60)),
				_("Use heading levels in order (H3 under H2). Change the look with CSS, not the level."),
				h, _("After heading '{name}'").format(name=shorten(prev.name, 60))))
		prevByFrame[h.attrs.get("_frame", "")] = h
	return f


def checkLandmarks(page, ctx):
	f = []
	# A <form> is a landmark only when it has a name (ARIA); unnamed forms are ordinary sections.
	landmarks = [l for l in page.get("landmark")
	             if not ((l.attrs.get("tag") or "").lower() == "form" and not (l.name or "").strip())]
	if not landmarks:
		f.append(_f(
			MODERATE, "no-landmarks", _("The page has no landmarks"), "1.3.1, 2.4.1",
			_("No landmarks were found. Users cannot jump between the main regions with the D key."),
			_("Build the page skeleton with semantic elements: <header>, <nav>, <main>, <footer>."),
		))
		return f
	if not any(l.landmarkRole == "main" for l in landmarks):
		f.append(_f(
			MINOR, "no-main", _("No main content region (main)"), "1.3.1, 2.4.1",
			_("There are landmarks but no main region. Users cannot jump straight to the content."),
			_("Wrap the main content in <main> (one per page)."),
		))
	byRole = {}
	for l in landmarks:
		if l.landmarkRole and l.landmarkRole != "main":
			byRole.setdefault(l.landmarkRole, []).append(l)
	for role, items in byRole.items():
		unnamed = [l for l in items if not (l.name or "").strip()]
		if len(items) > 1 and len(unnamed) > 1:
			f.append(_f(
				MINOR, "landmark-unlabelled", _("Repeated landmarks without labels"), "1.3.1",
				_("There are {count} '{role}' regions and {unnamed} of them have no label. Users cannot tell them apart in the landmarks list.").format(
					count=len(items), role=unnamed[0].roleLabel or role, unnamed=len(unnamed)),
				_('Give each one a label: <nav aria-label="Main menu">, <nav aria-label="Footer links">.'),
				unnamed[0], ctx(unnamed[0].offset)))
	return f


def checkTables(page, ctx):
	f = []
	for el in page.get("table"):
		if el.hasHeaders is False:
			f.append(_f(
				SERIOUS, "table-no-headers", _("Data table without header cells"), "1.3.1",
				_("No column or row headers were found. NVDA cannot say which column a cell belongs to."),
				_('Mark header cells with <th>: <th scope="col">Price</th>. If the table is only for layout, use role="presentation".'),
				el, ctx(el.offset)))
	return f


def checkFrames(page, ctx):
	f = []
	for el in page.get("frame"):
		if not (el.name or "").strip():
			f.append(_f(
				SERIOUS, "frame-no-title", _("Frame (iframe) without a title"), "4.1.2",
				_("The frame has no accessible name. Users must enter it without knowing what it contains."),
				_('Give the frame a title that describes its content: <iframe src="..." title="Store location map"></iframe>'),
				el, ctx(el.offset)))
	return f


def checkClickables(page, ctx):
	f = []
	for el in page.get("clickable"):
		name = (el.name or "").strip()
		focusable = el.attrs.get("_focusable") == "1"
		if focusable:
			detail = _("An element that works on click is passed to the screen reader as '{role}'; it has no button, link or checkbox role. "
			           "Text: {text}. It may be a custom control (eye icon, custom checkbox, card); verify manually.")
		else:
			detail = _("An element that works on click is passed to the screen reader as '{role}'; it has no button, link or checkbox role "
			           "and cannot be focused with the keyboard. Text: {text}. It may be a custom control (eye icon, custom checkbox, card); verify manually.")
		f.append(_f(
			SERIOUS, "clickable-no-role", _("Clickable element without a role (possible custom control)"),
			"4.1.2" if focusable else "2.1.1, 4.1.2",
			detail.format(role=el.roleLabel or "-", text="'%s'" % shorten(name, 80) if name else _("(no text)")),
			_('Prefer native elements: <button type="button">, <a href>, <input type="checkbox">. '
			  'If a custom element is required, add the right role (role="button" / role="checkbox" with aria-checked), '
			  'an accessible name, tabindex="0" and Enter/Space key support.'),
			el, ctx(el.offset)))
	return f


def checkConsent(page, ctx, window=400):
	f = []
	for el in page.get("consent"):
		if any(abs(c - el.offset) <= window for c in page.checkOffsets):
			continue
		f.append(_f(
			CRITICAL, "consent-no-checkbox", _("Consent text found, but no checkbox"), "1.3.1, 4.1.2",
			_("There is no checkbox passed to the screen reader near the text '{text}'. "
			  "The box is probably a custom element without a role; the user cannot give consent and cannot complete the flow.").format(
				text=shorten(el.name, 100)),
			_('Use a native checkbox: <input type="checkbox" id="terms"> <label for="terms">I have read and accept the terms</label>. '
			  'If a custom element is required, add role="checkbox", aria-checked, tabindex="0" and Space key support.'),
			el, ctx(el.offset)))
	return f


CODE_KEBAB_RE = re.compile(r"^[a-z0-9]+(?:[-_][a-z0-9]+)+$")
CODE_CAMEL_RE = re.compile(r"^[a-z]{2,}[A-Z][A-Za-z0-9]+$")
CODE_ICON_RE = re.compile(r"(?:^|\s)(?:button\s+)?(?:icon|ikon|img|btn)$", re.I)
CODE_WORDS = {"icon", "btn", "img", "svg", "button", "wrapper", "container", "item", "image", "logo", "arrow", "close",
              "nav", "menu", "link", "banner", "slider", "toggle", "modal", "popup", "badge", "thumb", "thumbnail"}


def looksLikeCode(name):
	"""Names such as 'add-icon', 'product_img', 'conceptImage' or 'Open Chatbot Button Icon'."""
	name = (name or "").strip()
	if not name or len(name) > 60:
		return False
	if CODE_CAMEL_RE.match(name):
		return True
	if CODE_KEBAB_RE.match(name):
		parts = re.split(r"[-_]", name)
		return "_" in name or any(p in CODE_WORDS for p in parts)
	return bool(CODE_ICON_RE.search(name)) and isEnglishLabel(name.replace("Icon", "icon"))


def checkCodeNames(page, ctx):
	f = []
	for kind in ("button", "link", "graphic", "formField", "clickable"):
		for el in page.get(kind):
			name = (el.name or "").strip()
			if looksLikeCode(name):
				f.append(_f(
					MODERATE, "name-looks-like-code", _("Name looks like a developer identifier"),
					"1.1.1" if kind == "graphic" else "2.4.6, 4.1.2",
					_("The name of this {role} is '{name}', which looks like a class name or file identifier rather than text for people. "
					  "NVDA reads it as is.").format(role=el.roleLabel or _("element"), name=shorten(name, 60)),
					_('Give a name that describes the purpose for people, e.g. aria-label="Add to cart" instead of "add-icon". '
					  'For decorative images use alt="".'),
					el, ctx(el.offset, exclude=el)))
	return f


def checkLabelLanguage(page, ctx):
	f = []
	lang = pageLanguage(page)
	if not lang or lang == "en":
		return f
	for kind in ("button", "link", "formField", "graphic", "clickable"):
		for el in page.get(kind):
			name = (el.name or "").strip()
			if isEnglishLabel(name) and not looksLikeCode(name):
				f.append(_f(
					MODERATE, "label-language", _("Label language differs from the page language"), "3.1.2",
					_("The page is in {lang}, but the name of this {role} is in English: '{name}'. Its language is not marked, "
					  "so NVDA reads it with the {lang} voice; users may not understand it and voice control users cannot target it.").format(
						lang=languageName(lang), role=el.roleLabel or _("element"), name=shorten(name, 80)),
					_('Translate the label into the page language (for example, the aria-label of a "Show password" button). '
					  'If it must stay in English, add lang="en" to the element.'),
					el, ctx(el.offset, exclude=el)))
	return f


SEARCH_RE = re.compile(r"(^|\s)(ara|arama|ürün ara|sitede ara|search|find)(\s|$|\W)")


CODE_SEARCH_RE = re.compile(r"search|srch|arama|query|keyword|(^|[-_\s])(q|ara)($|[-_\s])", re.I)


def _strongSearchCode(el):
	"""Search evidence in the code that is reliable enough for a scan finding."""
	attrs = el.attrs or {}
	roles = (attrs.get("xml-roles") or "").split()
	return ((attrs.get("text-input-type") or "").lower() == "search" or "searchbox" in roles
	        or attrs.get("_inSearch") == "1" or attrs.get("_searchHint") == "1"
	        or bool(CODE_SEARCH_RE.search(attrs.get("id") or "")))


def isSearchField(el, useClass=True):
	"""Search field judged from its name and placeholder, its type and role, or its id/class in the code.
	A class name alone is weak evidence (e.g. "search-filter" on a price field), so scan rules do not use it."""
	attrs = el.attrs or {}
	if _strongSearchCode(el):
		return True
	text = normalize("%s %s" % (el.name or "", attrs.get("placeholder") or ""))
	if SEARCH_RE.search(text):
		return True
	if useClass and CODE_SEARCH_RE.search(attrs.get("class") or ""):
		return True
	return False


def checkSearchNames(page, ctx):
	"""A field that is a search field in the code, but whose accessible name does not say so (e.g. a campaign text)."""
	f = []
	for el in page.get("formField"):
		if el.attrs.get("_role") not in (None, "EDITABLETEXT", "COMBOBOX"):
			continue
		if not _strongSearchCode(el) or SEARCH_RE.search(normalize(el.name or "")):
			continue
		f.append(_f(
			MODERATE, "search-name-unclear", _("Search field's name does not say it is for searching"), "2.4.6",
			_("NVDA announces this search field as '{name}'. Users hear this text instead of 'search' and cannot tell that "
			  "the field is the site search. This often happens when a changing campaign text is used as the placeholder "
			  "and there is no label.").format(name=shorten(el.name, 60) or _("(no name)")),
			_('Give the field a fixed name that says what it does, independent of the placeholder: '
			  '<input type="search" aria-label="Search products" placeholder="Xiaomi 18 Pro...">, or a visible <label>.'),
			el, ctx(el.offset, exclude=el)))
	return f


def checkSearchFields(page, ctx):
	f = []
	for el in page.get("formField"):
		if el.attrs.get("_inForm") != "0" or not isSearchField(el, useClass=False):
			continue
		if el.attrs.get("_role") == "COMBOBOX" or (el.attrs.get("autocomplete") or "").lower() in ("list", "both"):
			continue  # autocomplete search boxes handle Enter themselves (open the chosen suggestion)
		f.append(_f(
			MODERATE, "search-no-form", _("Search field is not inside a form (Enter may not search)"), "",
			_("The search field '{name}' is not inside a <form> element. Browsers submit with Enter only inside a form, "
			  "so Enter works only if the site handles it with its own script. Keyboard and screen reader users usually "
			  "press Enter after typing; verify it with live monitoring.").format(name=shorten(el.name, 60) or _("(no name)")),
			_('Put the field and its button in a form: <form role="search" action="/search"><input type="search" name="q" '
			  'aria-label="Search products"><button type="submit">Search</button></form>. '
			  'If the search runs with JavaScript, handle the form\'s submit event instead of the button\'s click.'),
			el, ctx(el.offset, exclude=el)))
	return f


def _words(text):
	return re.findall(r"[^\W\d_]{2,}", trLower(text or ""))


def labelInNameProblem(name, visible):
	"""True when visible text has words that are missing from the accessible name (WCAG 2.5.3)."""
	vis = _words(visible)
	if not vis or not (name or "").strip():
		return False
	nameText = " ".join(_words(name))
	visText = " ".join(vis)
	if visText in nameText:
		return False
	# Visible text joined from separate blocks loses its spaces ("Home PageReport"): compare without spaces too.
	if visText.replace(" ", "") in nameText.replace(" ", ""):
		return False
	if len(vis) > CARD_WORDS:
		# A card link (product name, price, badges): what users say is its first words, usually the product name.
		lead = " ".join(vis[:CARD_LEAD])
		if lead in nameText or lead.replace(" ", "") in nameText.replace(" ", ""):
			return False
	return True


CARD_WORDS = 8
CARD_LEAD = 4


def checkLabelInName(page, ctx):
	f = []
	for kind in ("button", "link"):
		for el in page.get(kind):
			visible = el.attrs.get("_visible") or ""
			if labelInNameProblem(el.name, visible):
				f.append(_f(
					MODERATE, "label-in-name", _("Accessible name does not contain the visible text"), "2.5.3",
					_("The {role} shows '{visible}' on screen, but its accessible name is '{name}'. Voice control users say what "
					  "they see and cannot activate it; screen reader users hear something different from what sighted colleagues "
					  "describe.").format(role=el.roleLabel or _("element"), visible=shorten(visible, 50), name=shorten(el.name, 60)),
					_('Start the accessible name with the visible text, or remove aria-label so the visible text is used: '
					  'visible "Send" -> aria-label="Send message", not aria-label="Submit form".'),
					el, ctx(el.offset, exclude=el)))
	return f


# ---------------------------------------------------------------- score

SCORE_WEIGHTS = {CRITICAL: 8.0, SERIOUS: 4.0, MODERATE: 1.5, MINOR: 0.5}


SCORE_VERSION = 2  # raised when the calculation changes, so that scores of different versions are not compared


def _scoreBucket(x, el):
	"""Repeated elements that count as one issue. Unlike the grouping of the findings list, this does not depend on how
	many there are: otherwise fixing one of three elements would split the group and lower the score."""
	if el is None or x.ruleId in NO_GROUP_RULES:
		return None
	key = _groupKey(replace(x, element=el, instances=[], groupKey=""))
	if key is None or key.startswith("sec:"):
		key = "any:%s:%s" % (((el.attrs or {}).get("tag") or "").lower(), el.roleLabel)
	return (x.ruleId, x.severity, key)


def accessibilityScore(findings):
	"""0-100 indicator based on automatic findings: each issue costs its severity weight, and every further affected
	element adds 10% of it, up to double the weight. Fixing an element never lowers the score.
	Not a measure of WCAG conformance."""
	penalty = 0.0
	buckets = {}
	for x in findings:
		if x.ignored or x.source != "otomatik":
			continue
		for el in (x.instances or [x.element]):
			key = _scoreBucket(x, el)
			if key is None:
				penalty += SCORE_WEIGHTS.get(x.severity, 1.0)
			else:
				buckets[key] = buckets.get(key, 0) + 1
	for (_rule, severity, _key), count in buckets.items():
		w = SCORE_WEIGHTS.get(severity, 1.0)
		penalty += w + min(w, w * 0.1 * (count - 1))
	return max(0, int(round(100 - penalty)))


def scoreText(score, previous=None):
	if previous is None:
		# Translators: spoken/displayed accessibility score, e.g. "Score 62 of 100."
		return _("Score {score} of 100.").format(score=score)
	# Translators: accessibility score with the previous value, e.g. "Score 62 of 100 (previous scan 55)."
	return _("Score {score} of 100 (previous scan {previous}).").format(score=score, previous=previous)


def _stateNames(el):
	return set((el.attrs.get("_states") or "").split())


def insideNativeInput(page, el):
	"""True for parts the browser draws inside a native input (date picker button, day/month/year fields)."""
	return any(start <= el.offset <= end for start, end in page.nativeInputs)


def checkPopupState(page, ctx):
	f = []
	for kind in ("button", "formField", "link"):
		for el in page.get(kind):
			tag = (el.attrs.get("tag") or "").lower()
			if (page.fullSupport and not tag) or tag == "input" or insideNativeInput(page, el):
				# Native inputs (date, time, color, datalist) open the browser's own picker; its state is not the page's job.
				continue
			states = _stateNames(el)
			if "HASPOPUP" in states and not ({"EXPANDED", "COLLAPSED"} & states):
				f.append(_f(
					MODERATE, "popup-no-state", _("Open/closed state of a popup is not reported"), "4.1.2",
					_("'{name}' ({role}) opens a menu, list or dialog, but does not report whether it is open or closed. "
					  "Screen reader users do not hear 'collapsed' / 'expanded' and cannot tell whether their action worked.").format(
						name=shorten(el.name, 50) or _("(no name)"), role=el.roleLabel or _("element")),
					_('Add aria-expanded="false" to the trigger and switch it to "true" while the popup is open: '
					  '<button aria-haspopup="listbox" aria-expanded="false">Sort</button>.'),
					el, ctx(el.offset, exclude=el)))
	return f


def _byRole(page, *roles):
	return [el for el in page.get("widget") if el.attrs.get("_role") in roles]


def _fieldOffsets(page):
	return {el.offset for el in page.get("formField")}


# Names the browser or screen reader invents for images without alt text (Edge "image descriptions", NVDA/Windows OCR):
# they are not provided by the page, so the element is treated as unnamed.
AUTO_NAME_RE = re.compile(
	r"^\s*(açıklama yok\.?|no description\.?|resimdeki şu olabilir\s*:|bu resimde şunlar olabilir\s*:|"
	r"appears to be\s*:|image may contain\s*:|may be an image of|görüntüde şunlar olabilir\s*:)", re.I)


def isAutoName(name):
	return bool(AUTO_NAME_RE.match(name or ""))


def _autoNote(el):
	auto = (el.attrs or {}).get("_autoName")
	if not auto:
		return ""
	# Translators: added to "no name" findings when the browser invented a description for an image without alt text.
	return " " + _("The browser filled in an automatic description ('{auto}'); it does not come from the page and is not "
	               "available to every user.").format(auto=shorten(auto, 60))


def _clearAutoNames(page):
	for kind in ("graphic", "link", "button"):
		for el in page.get(kind):
			if isAutoName(el.name):
				el.attrs["_autoName"] = el.name
				el.name = ""


def _dropUnreadable(page):
	"""Elements whose object vanished during the scan have no name, role or code: checking them would only produce
	false 'no name' findings. They are left out and counted."""
	for kind, els in list(page.elements.items()):
		kept = [el for el in els if not (el.attrs or {}).get("_unreadable")]
		page.unreadable += len(els) - len(kept)
		page.elements[kind] = kept


# Findings of the "there is no ..." kind, which mean nothing when that part of the page could not be read.
ABSENCE_RULES = {
	"heading": {"no-headings", "no-h1", "heading-skip"},
	"landmark": {"no-landmarks", "no-main"},
	"button": {"carousel-no-pause"},
	"link": {"carousel-no-pause"},
}
ABSENCE_RULES["page"] = set().union(*ABSENCE_RULES.values())


def incompleteText(page):
	"""Warning for a scan that could not read the whole page, or ''."""
	if not page.failed:
		return ""
	if "page" in page.failed:
		# Translators: warning when a scan read nothing at all.
		return _("The page could not be read: no text or elements reached the add-on. This does not mean that the page has "
		         "no issues. Wait until the page has loaded, or reload it, and scan again.")
	# Translators: warning when an error interrupted the scan.
	return _("Part of the page could not be read, so the result is incomplete and issues may be missing. Scan again; if this "
	         "happens repeatedly, see the NVDA log.")


def checkedText(page):
	"""What was examined, e.g. "Checked: Headings 12, Links 88." Tells a clean page from one that was not read."""
	labels = [(k, label) for k, label in INVENTORY_KINDS if k not in ("widget", "clickable")]
	parts = ["%s %d" % (label, len(page.get(k))) for k, label in labels if page.get(k)]
	if not parts:
		return ""
	# Translators: list of what a scan examined, e.g. "Checked: Headings 12, Links 88, Buttons 19."
	return _("Checked: {parts}.").format(parts=", ".join(parts))


def resultText(page, findings, scanned=True):
	"""Result of a scan in words: a warning first if it is incomplete, and what was checked if nothing was found."""
	incomplete = incompleteText(page)
	parts = [incomplete] if incomplete else []
	if findings or not incomplete:
		parts.append(summaryText(findings))
	if scanned and not findings and checkedText(page):
		parts.append(checkedText(page))
	return " ".join(parts)


def unreadableText(page):
	if not page.unreadable:
		return ""
	# Translators: note in the results and report when some elements could not be read during the scan.
	return _("{count} elements changed or disappeared while the page was being read (for example in moving carousels) "
	         "and were not checked. Scan again when the page is still to include them.").format(count=page.unreadable)


def _fillWidgetNames(page):
	"""Names from labels or content are not in the document walk; take them from the same element's object."""
	named = {}
	for kind in ("formField", "button", "link"):
		for el in page.get(kind):
			if (el.name or "").strip():
				named.setdefault(el.offset, el.name)
	for el in page.get("widget"):
		if not (el.name or "").strip() and el.offset in named:
			el.name = named[el.offset]


def checkWidgetNames(page, ctx):
	"""Sliders, spin buttons, progress bars, trees, tab lists, tabs and dialogs need an accessible name."""
	f = []
	fieldOffsets = _fieldOffsets(page)
	fixes = {
		"DIALOG": _('Name the dialog after its heading: <div role="dialog" aria-modal="true" aria-labelledby="dlg-title">'
		            '<h2 id="dlg-title">Choose a date</h2>.'),
		"TAB": _("Put the visible tab text inside the element with role=\"tab\", or add aria-label to icon-only tabs."),
		"TREEVIEW": _('Name the tree: <ul role="tree" aria-label="Categories">.'),
		"PROGRESSBAR": _('Name the progress bar: <div role="progressbar" aria-label="Upload progress" aria-valuenow="40">.'),
	}
	defaultFix = _('Connect the visible label with aria-labelledby, or add aria-label: '
	               '<div role="slider" aria-label="Price" aria-valuenow="40">.')
	for el in _byRole(page, "SLIDER", "SPINBUTTON", "PROGRESSBAR", "TREEVIEW", "TAB", "DIALOG"):
		if (el.name or "").strip() or el.offset in fieldOffsets or insideNativeInput(page, el):
			continue
		role = el.attrs.get("_role")
		severity = MODERATE if role == "PROGRESSBAR" else SERIOUS
		# Translators: finding title, e.g. "Slider without a name"; {role} is NVDA's role name in lower case.
		title = _("{role} without a name").format(role=el.roleLabel or _("element"))
		f.append(_f(
			severity, "widget-no-name", title[:1].upper() + title[1:],
			"4.1.2",
			_("NVDA announces only '{role}'. Users cannot tell what it is for.").format(
				role=el.roleLabel or _("element")),
			fixes.get(role, defaultFix), el, ctx(el.offset, exclude=el)))
	return f


def checkWidgetValues(page, ctx):
	f = []
	fields = {x.offset: x for x in page.get("formField")}
	for el in _byRole(page, "SLIDER", "SPINBUTTON"):
		if el.attrs.get("_editable") or insideNativeInput(page, el):
			continue
		if "_value" not in el.attrs:
			other = fields.get(el.offset)
			if other is None or "EDITABLE" in _stateNames(other):
				continue
			el.attrs["_value"] = other.value or ""
		if el.attrs["_value"].strip():
			continue
		f.append(_f(
			SERIOUS, "widget-no-value", _("Current value is not reported"), "4.1.2",
			_("'{name}' ({role}) does not tell NVDA its current value. Users cannot hear where it is set or whether "
			  "their arrow key presses changed it.").format(name=shorten(el.name, 50) or _("(no name)"), role=el.roleLabel),
			_('Set aria-valuenow, aria-valuemin and aria-valuemax and update aria-valuenow on every change. '
			  'If the number alone is unclear, add aria-valuetext="250 TL".'),
			el, ctx(el.offset, exclude=el)))
	return f


def _groups(elements):
	out = {}
	for el in elements:
		out.setdefault(el.attrs.get("_group", ""), []).append(el)
	return out


def checkTabs(page, ctx):
	f = []
	for key, tabs in _groups(_byRole(page, "TAB")).items():
		if len(tabs) < 2:
			continue
		if any({"SELECTED", "EXPANDED", "COLLAPSED"} & _stateNames(t) for t in tabs):
			continue  # selected, or disclosure-style tabs that report expanded/collapsed
		el = tabs[0]
		f.append(_f(
			SERIOUS, "tabs-no-selected", _("No tab is marked as selected"), "4.1.2",
			_("A tab list with {count} tabs (first: '{name}') does not mark any tab as selected. NVDA cannot say which "
			  "tab's content is shown.").format(count=len(tabs), name=shorten(el.name, 40) or _("(no name)")),
			_('Set aria-selected="true" on the active tab and aria-selected="false" on the others, and update it when the '
			  'user switches tabs.'),
			el, ctx(el.offset, exclude=el)))
	return f


def checkTrees(page, ctx):
	f = []
	for key, items in _groups(_byRole(page, "TREEVIEWITEM")).items():
		items = sorted(items, key=lambda x: x.offset)  # the walk records items when they end; use document order
		levels = [i.level for i in items]
		for idx, it in enumerate(items):
			hasChild = it.attrs.get("_hasChild") or (idx + 1 < len(items) and levels[idx + 1] > it.level)
			if not hasChild:
				continue
			if {"EXPANDED", "COLLAPSED"} & _stateNames(it):
				continue
			f.append(_f(
				SERIOUS, "tree-no-state", _("Tree branch does not report expanded/collapsed"), "4.1.2",
				_("'{name}' has sub-items, but does not tell NVDA whether it is expanded or collapsed. Users cannot tell "
				  "that it can be opened or closed.").format(name=shorten(it.name, 50) or _("(no name)")),
				_('Add aria-expanded="true" or "false" to tree items that have children, and update it when the branch '
				  'opens or closes.'),
				it, ctx(it.offset, exclude=it)))
	return f


def checkRadioGroups(page, ctx):
	f = []
	for key, radios in _groups(_byRole(page, "RADIOBUTTON")).items():
		if len(radios) < 2 or radios[0].attrs.get("_groupNamed"):
			continue
		el = radios[0]
		names = ", ".join("'%s'" % shorten(x.name, 20) for x in radios[:4])
		f.append(_f(
			MODERATE, "radio-group-no-name", _("Radio buttons without a group label"), "1.3.1",
			_("{count} radio buttons ({names}) are not inside a named group. NVDA reads each option, but not the "
			  "question they answer.").format(count=len(radios), names=names),
			_('Wrap them in <fieldset> with a <legend> that states the question, or use '
			  '<div role="radiogroup" aria-labelledby="question-id">.'),
			el, ctx(el.offset, exclude=el)))
	return f


def checkEmptyHeaders(page, ctx):
	f = []
	for el in page.get("emptyHeader"):
		f.append(_f(
			MODERATE, "table-empty-header", _("Empty table header cell"), "1.3.1",
			_("A header cell has no text. NVDA announces cells in this column or row without a header, or with an empty one."),
			_("Put text in the header cell. If the column only holds actions, use a visually hidden text such as "
			  "<th><span class=\"visually-hidden\">Actions</span></th>. An empty corner cell can be a <td>."),
			el, ctx(el.offset)))
	return f


VIDEO_RE = re.compile(r"video|youtube", re.I)
CAROUSEL_BEFORE = 500
CAROUSEL_AFTER = 6000
PAUSE_RE = re.compile(r"\b(pause|stop|play)\b|durdur|duraklat|beklet|oynat|başlat", re.I)


def checkCarousels(page, ctx):
	carousels = page.get("carousel")
	if not carousels:
		return []
	controls = page.get("button") + page.get("link")

	def nearPause(car):
		# A pause control belongs to the carousel only if it is close to it; a video player's 'Play' elsewhere does not count.
		for c in controls:
			name = c.name or ""
			if not PAUSE_RE.search(name) or VIDEO_RE.search(name):
				continue
			if car.offset is None or c.offset is None or -CAROUSEL_BEFORE <= c.offset - car.offset <= CAROUSEL_AFTER:
				return True
		return False

	carousels = [c for c in carousels if not nearPause(c)]
	if not carousels:
		return []
	el = carousels[0]
	return [_f(
		MINOR, "carousel-no-pause", _("Carousel without a pause button"), "2.2.2",
		_("The page contains a carousel or slideshow{count}, but no pause or stop button was found. If it moves on its own "
		  "for more than 5 seconds, users must be able to stop it; moving content also changes what NVDA reads.").format(
			count=(" " + _("({n} on this page)").format(n=len(carousels))) if len(carousels) > 1 else ""),
		_("Do not rotate automatically, or add a visible pause button at the start of the carousel and stop rotation "
		  "while it has keyboard focus or the mouse is over it."),
		el, ctx(el.offset))]


PAGE_RULES = {"page-title", "page-lang-missing", "page-lang-wrong", "no-headings", "no-h1", "heading-skip", "no-landmarks",
              "no-main", "label-language"}

DEFAULT_OPTIONS = {"checkClickables": True, "checkLabelLanguage": True, "groupSimilar": True}


def limitationText(page):
	"""Explains reduced coverage, or '' when the document is fully supported."""
	if page.fullSupport:
		return ""
	# Translators: shown when the page is not accessed through the browser's IAccessible2 layer.
	return _("This document is not accessed through the browser's IAccessible2 layer (for example, Microsoft Edge in UI Automation "
	         "mode, or another application). Page language, code locators, placeholder and clickable-element checks are not available. "
	         "For full coverage, open the page in Firefox or Chrome, or set \"Use UI Automation to access Microsoft Edge and other "
	         "Chromium based browser controls\" to \"Only when necessary\" in NVDA's Advanced settings.")


def runAll(page, options=None):
	opts = dict(DEFAULT_OPTIONS)
	opts.update(options or {})
	_dropUnreadable(page)
	_clearAutoNames(page)
	ctx = ContextFinder(page)
	_fillWidgetNames(page)
	findings = []
	for check in (checkPage, checkLanguage, checkGraphics, checkLinks, checkButtons, checkFormFields,
	              checkHeadings, checkLandmarks, checkTables, checkFrames, checkConsent, checkSearchFields, checkCodeNames,
	              checkLabelInName, checkPopupState, checkWidgetNames, checkWidgetValues, checkTabs, checkTrees,
	              checkRadioGroups, checkEmptyHeaders, checkCarousels, checkSearchNames):
		findings += check(page, ctx)
	if opts.get("checkClickables"):
		findings += checkClickables(page, ctx)
	if opts.get("checkLabelLanguage") and not any(x.ruleId == "page-lang-wrong" for x in findings):
		# With a wrong or missing page language every label would be "in another language"; the page finding covers it.
		findings += checkLabelLanguage(page, ctx)
	absent = set().union(*(ABSENCE_RULES.get(k, ()) for k in page.failed))
	findings = [x for x in findings if x.ruleId not in absent]
	if opts.get("fragment"):
		# A dialog scanned on its own: rules about the whole page (title, language, headings, landmarks) do not apply.
		findings = [x for x in findings if x.ruleId not in PAGE_RULES]
	findings = sortFindings(findings)
	if opts.get("groupSimilar"):
		findings = groupFindings(findings)
	return findings


GROUP_MIN = 3
# Rules that already aggregate or describe the page as a whole are never grouped.
SECTION_GROUP_RULES = {"clickable-no-role"}
NO_GROUP_RULES = {"field-duplicate-label", "landmark-unlabelled"}
NAME_GROUP_RULES = {"label-language"}
# Classes that only describe a passing state (lazy loading, active slide); they must not split one problem into several.
STATE_CLASS_RE = re.compile(r"(^|[-_])(loading|loaded|lazy|active|visible|next|prev|current|duplicate|selected|hover|focus)$", re.I)


def _groupKey(x):
	if x.element is None or x.isManual or x.isLive or x.ruleId in NO_GROUP_RULES:
		return None
	attrs = x.element.attrs or {}
	if x.ruleId in NAME_GROUP_RULES and normalize(x.element.name):
		# e.g. carousel buttons 'Go to slide 1', 'Go to slide 2', 'Next slide' in different markup
		return "name:" + re.sub(r"\d+", "#", normalize(x.element.name))
	cls = [c for c in (attrs.get("class") or "").split() if not STATE_CLASS_RE.search(c)]
	if cls:
		return "loc:%s.%s" % ((attrs.get("tag") or "").lower(), ".".join(sorted(cls[:4])))
	if x.ruleId in SECTION_GROUP_RULES and x.context:
		# e.g. product cards without a class: each has its own name, but they are the same problem in one section
		section = x.context.split(", ")[0]
		return "sec:%s:%s:%s" % (section, (attrs.get("tag") or "").lower(), x.element.roleLabel)
	name = normalize(x.element.name)
	if name:
		return "name:" + re.sub(r"\d+", "#", name)
	if x.context:
		# Nameless elements without a class (e.g. images without alt): group the same problem within one section.
		return "sec:%s:%s:%s" % (x.context.split(", ")[0], (attrs.get("tag") or "").lower(), x.element.roleLabel)
	return None


def groupFindings(findings, minSize=GROUP_MIN):
	"""Merges repeated findings (same rule, same class or same name pattern) into one finding with instances."""
	buckets = {}
	order = []
	for x in findings:
		k = _groupKey(x)
		if k is None:
			order.append(("single", x))
			continue
		bk = (x.ruleId, k)
		if bk not in buckets:
			buckets[bk] = []
			order.append(("group", bk))
		buckets[bk].append(x)
	# Second pass: the same nameless or classless control spread over many sections (one per section) is still one problem.
	loose = {}
	for bk in list(buckets):
		if len(buckets[bk]) < minSize and bk[1].startswith("sec:"):
			for m in buckets[bk]:
				attrs = m.element.attrs or {}
				lk = (m.ruleId, "any:%s:%s" % ((attrs.get("tag") or "").lower(), m.element.roleLabel))
				loose.setdefault(lk, []).append(m)
	for lk, members in loose.items():
		if len(members) < minSize:
			continue
		ids = {id(m) for m in members}
		first = True
		newOrder = []
		for kind, item in order:
			if kind == "group" and any(id(m) in ids for m in buckets[item]):
				buckets[item] = [m for m in buckets[item] if id(m) not in ids]
				if first:
					newOrder.append(("group", lk))
					first = False
			newOrder.append((kind, item))
		order = newOrder
		buckets[lk] = members
	out = []
	for kind, item in order:
		if kind == "single":
			out.append(item)
			continue
		members = buckets[item]
		if not members:
			continue
		if len(members) < minSize:
			out.extend(members)
			continue
		first = members[0]
		examples = []
		for m in members:
			n = shorten(m.element.name, 40) if (m.element.name or "").strip() else ""
			if n and n not in examples:
				examples.append(n)
			if len(examples) >= 5:
				break
		detail = _("This issue occurs on {count} elements of the page.").format(count=len(members))
		if examples:
			detail += " " + _("Examples: {examples}.").format(examples=", ".join("'%s'" % e for e in examples))
		out.append(replace(first, detail=detail + " " + first.detail, instances=[m.element for m in members],
			instanceContexts=[m.context for m in members], groupKey=item[1]))
	return sortFindings(out)


# ---------------------------------------------------------------- recognising the same issue in another scan

# Rules with at most one finding per page: the element they point to (e.g. the first heading) does not identify them.
SINGLE_RULES = {"page-title", "page-lang-missing", "page-lang-wrong", "no-headings", "no-h1", "no-landmarks", "no-main",
                "carousel-no-pause"}
HASH_CLASS_RE = re.compile(r"^(.+?)(?:__|--|_|-)([A-Za-z0-9]+)$")


def stableClass(name):
	"""Class name without the part that build tools generate: 'btn_a1b2c' and 'btn_x9y8z' -> 'btn'; '' if nothing is left."""
	m = HASH_CLASS_RE.match(name)
	if not m:
		return name
	base, tail = m.groups()
	digits = sum(c.isdigit() for c in tail)
	mixed = digits and digits < len(tail)
	innerUpper = any(c.isupper() for c in tail[1:]) and any(c.islower() for c in tail)
	generated = (len(tail) >= 4 and mixed and not re.match(r"^\d+[a-z]{1,3}$", tail)) or (len(tail) >= 6 and digits == len(tail))
	if base in ("css", "sc", "jsx"):  # CSS-in-JS libraries
		return "" if generated or innerUpper else name
	if generated or (len(tail) == 5 and innerUpper and "__" in name):  # CSS modules: 'Button_root__aBcDe'
		return base.rstrip("_-")
	return name


def fingerprint(ruleId, el, context=""):
	"""What is known about an affected element, as plain data that can be stored and matched later."""
	attrs = (el.attrs or {}) if el is not None else {}
	classes = [c for c in (attrs.get("class") or "").split() if not STATE_CLASS_RE.search(c)]
	return {
		"rule": ruleId,
		"tag": (attrs.get("tag") or "").lower(),
		"id": attrs.get("id") or "",
		"cls": " ".join(sorted(classes)),
		"stable": " ".join(sorted({c for c in map(stableClass, classes) if c})),
		"name": ((el.name or "").strip()[:80]) if el is not None else "",
		"ctx": context or "",
	}


def fingerprints(x):
	"""One fingerprint per affected element of a finding."""
	if x.ruleId in SINGLE_RULES:
		return [fingerprint(x.ruleId, None)]
	if not x.instances:
		return [fingerprint(x.ruleId, x.element, x.context)]
	contexts = x.instanceContexts or [x.context] * len(x.instances)
	return [fingerprint(x.ruleId, el, c) for el, c in zip(x.instances, contexts)]


def _field(*names, needs=()):
	"""Key function for matching; None when a field that makes the match meaningful is empty."""
	def key(fp):
		if any(not fp.get(n) for n in needs):
			return None
		return tuple(fp.get(n, "") for n in ("rule", "tag") + names)
	return key


# From exact to tolerant. Each pass only sees the elements that earlier passes left over.
MATCH_PASSES = (
	_field("id", "cls", "name", "ctx"),
	_field("id", "name", needs=("id",)),
	_field("name", "stable", "ctx", needs=("name",)),
	_field("name", "stable", needs=("name",)),
	_field("name", needs=("name",)),
	_field("name", "stable", "ctx"),
	_field("name", "stable", needs=("stable",)),
	_field("name", "ctx", needs=("ctx",)),
)


def matchFingerprints(old, new):
	"""Pairs elements of two scans one to one. Returns the matched indexes of both lists as two sets."""
	oldLeft, newLeft = list(range(len(old))), list(range(len(new)))
	for key in MATCH_PASSES:
		if not oldLeft or not newLeft:
			break
		index = {}
		for i in oldLeft:
			k = key(old[i])
			if k is not None:
				index.setdefault(k, []).append(i)
		used, rest = set(), []
		for j in newLeft:
			k = key(new[j])
			candidates = index.get(k) if k is not None else None
			if candidates:
				used.add(candidates.pop(0))
			else:
				rest.append(j)
		oldLeft = [i for i in oldLeft if i not in used]
		newLeft = rest
	return set(range(len(old))) - set(oldLeft), set(range(len(new))) - set(newLeft)


def sortFindings(findings):
	findings.sort(key=lambda x: (SEVERITY_ORDER[x.severity], x.element.offset if x.element else -1))
	return findings


def countBySeverity(findings):
	counts = {s: 0 for s in SEVERITY_ORDER}
	for x in findings:
		counts[x.severity] += 1
	return counts


def countByCriterion(findings):
	counts = {}
	for x in findings:
		for n in wcagList(x.wcag):
			counts[n] = counts.get(n, 0) + 1
	return sorted(counts.items(), key=lambda kv: _wcagKey(kv[0]))


def summaryText(findings):
	if not findings:
		# Translators: summary when no issues were found.
		return _("No issues found by the automatic check.")
	c = countBySeverity(findings)
	parts = ["%s %d" % (SEVERITY_LABELS[s], c[s]) for s in SEVERITY_ORDER if c[s]]
	total = sum(x.count for x in findings)
	if total != len(findings):
		# Translators: summary with grouped findings, e.g. "40 issues found on 449 elements: Critical 5, Serious 20."
		return _("{count} issues found on {total} elements: {parts}.").format(count=len(findings), total=total, parts=", ".join(parts))
	# Translators: summary, e.g. "18 issues found: Critical 2, Serious 14."
	return _("{count} issues found: {parts}.").format(count=len(findings), parts=", ".join(parts))


# ---------------------------------------------------------------- inventory

INVENTORY_KINDS = [
	("heading", _("Headings")),
	("landmark", _("Landmarks")),
	("link", _("Links")),
	("button", _("Buttons")),
	("formField", _("Form fields")),
	("graphic", _("Images")),
	("table", _("Tables")),
	("frame", _("Frames")),
	("widget", _("Widgets (sliders, tabs, trees, dialogs, radio buttons)")),
	("clickable", _("Clickable elements without a role")),
]


def findingsByElement(findings):
	out = {}
	for x in findings:
		if x.ignored:
			continue
		for el in (x.instances or ([x.element] if x.element is not None else [])):
			out.setdefault(id(el), []).append(x)
	return out


def _target(value):
	value = (value or "").strip()
	m = re.match(r"^[a-z][a-z0-9+.-]*://[^/]+(/.*)?$", value, re.I)
	if m:
		return m.group(1) or "/"
	return value


def elementSummary(el):
	"""One-line description of an element for the inventory."""
	name = (el.name or "").strip()
	q = "'%s'" % shorten(name, 70) if name else _("(no name)")
	if el.kind == "heading":
		return "H%d: %s" % (el.level, q)
	if el.kind == "link":
		t = _target(el.value)
		return "%s → %s" % (q, shorten(t, 60)) if t else q
	if el.kind == "formField":
		extra = ", ".join([el.roleLabel] + list(el.states)) if el.roleLabel else ", ".join(el.states)
		return "%s (%s)" % (q, extra) if extra else q
	if el.kind == "graphic":
		return q if name else _("(no alt text)")
	if el.kind == "table":
		headers = {True: _("has header cells"), False: _("no header cells"), None: _("headers not verified")}[el.hasHeaders]
		return "%s — %s" % (q, headers) if name else headers
	if el.kind == "landmark":
		return ("%s %s" % (el.roleLabel or el.landmarkRole, q if name else "")).strip()
	if el.kind == "clickable":
		loc = describeLocator(el)
		return "%s %s" % (q, loc) if loc else q
	return q
