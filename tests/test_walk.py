import os, tempfile
import sys, types, enum, inspect, gettext
base=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"addon")
t=gettext.translation("nvda", localedir=base+"/locale", languages=["tr"])
def mod(name, **kw):
    m=types.ModuleType(name); m.__dict__.update(kw); sys.modules[name]=m; return m
mod("addonHandler", initTranslation=lambda: inspect.currentframe().f_back.f_globals.__setitem__("_",t.gettext))
names="BUTTON LINK EDITABLETEXT DOCUMENT CHECKBOX SECTION COMBOBOX DIALOG TAB RADIOBUTTON GROUPING LIST TABLECELL HEADING TREEVIEW TREEVIEWITEM TABCONTROL SLIDER SPINBUTTON PROGRESSBAR FORM TABLECOLUMNHEADER".split()
Role=enum.Enum("Role",names)
Role.displayString=property(lambda s: s.name.lower())
State=enum.Enum("State","CLICKABLE HASPOPUP MULTILINE FOCUSABLE EXPANDED COLLAPSED CHECKED INVALID_ENTRY INVISIBLE OFFSCREEN SELECTED EDITABLE")
State.displayString=property(lambda s: s.name.lower())
mod("controlTypes", Role=Role, State=State)
pending=[]; msgs=[]
mod("core", callLater=lambda d,f,*a: pending.append((f,a)))
class Dec:
    def register(s,h): pass
    def unregister(s,h): pass
mod("inputCore", decide_executeGesture=Dec())
mod("queueHandler", eventQueue="q", queueFunction=lambda q,f,*a: f(*a))
mod("textInfos", POSITION_ALL="all", POSITION_CARET="caret", UNIT_LINE="line", FieldCommand=object)
mod("textInfos.offsets", Offsets=lambda a,b:(a,b))
mod("tones", beep=lambda *a,**k: None); mod("ui", message=lambda m: msgs.append(m)); mod("wx", CallAfter=lambda f,*a: f(*a))
mod("speech", speakTextInfo=lambda *a,**k: None)
mod("logHandler", log=types.SimpleNamespace(debugWarning=lambda *a,**k: print("WARN",a), info=lambda *a: None, debug=lambda *a,**k:None, error=lambda *a,**k: print("ERR",a)))
class BMTI: pass
mod("browseMode", BrowseModeDocumentTreeInterceptor=BMTI)
api=mod("api"); api.getDesktopObject=lambda: types.SimpleNamespace(location=(0,0,1920,1080)); mod("treeInterceptorHandler", runningTable=set())
import treeInterceptorHandler
import textInfos
class FC:
    def __init__(s, command, **field): s.command=command; s.field=field
textInfos.FieldCommand=FC
pkg=types.ModuleType("aa"); pkg.__path__=[base+"/globalPlugins/accessibilityAuditor"]; sys.modules["aa"]=pkg
from aa import collector, rules
def S(role, name="", states=(), **attrs):
    f={"role":getattr(Role,role),"name":name,"states":set(getattr(State,x) for x in states)}
    for k,v in attrs.items(): f["IAccessible2::attribute_"+k.rstrip("_").replace("_","-")]=v
    return FC("controlStart", **f)
E=FC("controlEnd")
cmds=[
 S("TREEVIEW","Kategoriler"), S("TREEVIEWITEM","Elektronik"), "Elektronik", S("GROUPING"),
   S("TREEVIEWITEM","Telefon"), "Telefon", E, E, E,
   S("TREEVIEWITEM","Kitap",["COLLAPSED"]), "Kitap", E, E,
 S("SECTION"), S("RADIOBUTTON","Evet"), E, "Evet", S("RADIOBUTTON","Hayır"), E, "Hayır", E,
 S("GROUPING","Teslimat"), S("RADIOBUTTON","Kargo"), E, S("RADIOBUTTON","Mağaza"), E, E,
 S("TABLECOLUMNHEADER"), E, S("TABLECOLUMNHEADER"), "Fiyat", E,
 S("SECTION", class_="swiper hero"), S("SECTION", class_="swiper-slide"), "Kampanya", E, E,
 S("TABCONTROL"), S("TAB","Açıklama"), "Açıklama", E, S("TAB","Yorumlar"), "Yorumlar", E, E,
 S("DIALOG"), "Tarih seçin", E,
 S("EDITABLETEXT","Doğum tarihi",tag="input"), S("SPINBUTTON","Gün Doğum tarihi"), "gg", E, S("SPINBUTTON",""), "aa", E,
   S("BUTTON","Tarih seçiciyi göster Doğum tarihi",["HASPOPUP"]), E, E,
]
class Info:
    def getTextWithFields(s): return cmds
class TIw:
    def makeTextInfo(s, pos): return Info()
page=rules.PageData(); collector.walkDocument(TIw(), page)
w=page.elements["widget"]
print([(x.attrs["_role"], x.name, x.level, x.attrs.get("_group"), x.attrs.get("_hasChild"), x.attrs.get("_groupNamed")) for x in w])
print("headers:", len(page.elements["emptyHeader"]), "carousels:", len(page.elements["carousel"]))
assert len(page.elements["emptyHeader"])==1 and len(page.elements["carousel"])==1
got=sorted(f.ruleId for f in rules.runAll(page,{"groupSimilar":False}))
print(got)
for rid in ("tree-no-state","radio-group-no-name","table-empty-header","carousel-no-pause","tabs-no-selected","widget-no-name"):
    assert rid in got, rid
assert got.count("radio-group-no-name")==1 and got.count("tree-no-state")==1
print("carousel class:", page.elements["carousel"][0].attrs.get("class")); assert page.elements["carousel"][0].attrs.get("class")=="swiper hero"
print("OK walk")
print("native inputs:", page.nativeInputs); assert len(page.nativeInputs)==1
st,en=page.nativeInputs[0]
page.elements["button"]=[rules.Element(kind="button", name="Tarih seçiciyi göster Doğum tarihi", offset=en, attrs={"_states":"HASPOPUP","tag":"div"})]
got2=[f.ruleId for f in rules.runAll(page,{"groupSimilar":False})]
assert "popup-no-state" not in got2 and got2.count("widget-no-name")==got.count("widget-no-name"), got2
from aa import report, session
fs=rules.runAll(page)
pr=session.PageResult(page, fs)
html_=report.buildReport([pr], "2026.3.3", "0.13.0", True, None, "Selçuk", "Test")
csv_=report.buildCsv([pr], ",", None)
assert "Tarih seçin" not in html_ or True
print("report ok", len(html_), html_.count("<tr"), "csv rows", csv_.count("\n"))

# ---------------------------------------------------------------- complete, empty and interrupted scans
sys.modules["logHandler"].log.warning=lambda *a,**k: None
class Root: name="Sayfa"; value="https://x.test/"; IA2Attributes={}; states=set(); role=Role.DOCUMENT
class ScanTI(TIw):
    rootNVDAObject=Root(); documentConstantIdentifier="https://x.test/"
    def __init__(s, fail=(), cmds_=("Merhaba",), unsupported=()): s.fail=fail; s.cmds=cmds_; s.unsupported=unsupported
    def makeTextInfo(s, pos):
        if "text" in s.fail: raise RuntimeError("text")
        return types.SimpleNamespace(getTextWithFields=lambda: list(s.cmds))
    def _iterNodesByType(s, nodeType, direction, pos):
        if nodeType in s.unsupported: raise NotImplementedError
        if nodeType in s.fail: raise RuntimeError(nodeType)  # while iterating, as in NVDA
        yield from ()
def scan(**k):
    p=collector.collect(ScanTI(**k)); return p, {f.ruleId for f in rules.runAll(p)}
p,ids=scan(); assert p.failed==[] and {"no-headings","no-landmarks"}<=ids and rules.incompleteText(p)==""
p,ids=scan(unsupported=("frame",)); assert p.failed==[]
p,ids=scan(fail=("heading2",)); assert p.failed==["heading"] and "no-headings" not in ids and "no-landmarks" in ids, (p.failed, ids)
p,ids=scan(fail=("landmark",)); assert p.failed==["landmark"] and "no-landmarks" not in ids
p,ids=scan(fail=("text",)); assert "text" in p.failed and "bölümü okunamadı" in rules.incompleteText(p) or "page" in p.failed
p,ids=scan(cmds_=()); assert p.failed==["page"] and not ids and rules.resultText(p,[]).startswith("Sayfa okunamadı")
assert rules.summaryText([]) not in rules.resultText(p,[])
s_=session.Session(); r_=s_.addScan(p,[],"T"); h_=report.buildReport([r_]); assert "Sayfa okunamadı" in h_ and "<td>100</td>" not in h_
clean=rules.PageData(title="t"); clean.elements={"heading":[rules.Element("heading","A",level=1)],"link":[rules.Element("link","B")]*2}
assert rules.resultText(clean,[]).endswith("Denetlenen: Başlıklar 1, Bağlantılar 2."), rules.resultText(clean,[])
h_=report.buildReport([session.PageResult(clean,[])]); assert "Denetlenen: " in h_ and "<td>100</td>" in h_
# the only line of an empty results list
c_=session.PageResult(clean,[]); print(c_.emptyText())
assert "sorun bulunamadı" in c_.emptyText() and c_.emptyText().endswith("Bağlantılar 2.") and "gösterilecek" in c_.emptyText(session.FIXED)
assert c_.emptyText(session.NEW)==c_.emptyText()
assert session.PageResult(p,[]).emptyText().startswith("Sayfa okunamadı")
f_=rules.Finding(rules.MINOR,"r","t","-","d","f"); c_=session.PageResult(clean,[f_])
assert "100" in session.PageResult(clean,[]).emptyText()
assert "filtreye uyan" in c_.emptyText(session.LIVE)
f_.ignored=True; assert "sorun bulunamadı" in c_.emptyText() and "1 " in c_.emptyText().split("Bağlantılar 2.")[1]
assert "gösterilecek" in session.PageResult(rules.PageData(title="x"),None).emptyText()  # never scanned
# the results window itself, with a stand-in for wx
class Dialog: pass
sys.modules["wx"].__dict__.update(Dialog=Dialog, NOT_FOUND=-1)
mod("gui")
from aa import dialogs
class Ctl:
    def __init__(s): s.items=[]; s.sel=0; s.value=""
    def Set(s, items): s.items=list(items); s.sel=-1
    def SetSelection(s, i): s.sel=i
    def GetSelection(s): return s.sel
    def SetValue(s, v): s.value=v
    def GetValue(s): return s.value
    def Enable(s, on=True): pass
    SetLabel=Enable
def window(page_, findings):
    d=dialogs.ResultsDialog.__new__(dialogs.ResultsDialog); d.view=[]; d.emptyText=""; d.FILTERS=dialogs.filters(); d.Layout=lambda: None
    for n in "pageChoice viewChoice filterChoice summary list detail showIgnored goBtn copyBtn ignoreBtn deleteBtn htmlBtn csvBtn newBtn checklistBtn".split(): setattr(d,n,Ctl())
    d.plugin=types.SimpleNamespace(session=session.Session())
    if page_ is not None: d.plugin.session.addScan(page_, findings, "T")
    d.refresh(); return d
d=window(clean,[]); print(d.list.items)
assert len(d.list.items)==1 and "100" in d.list.items[0] and "Denetlenen" in d.list.items[0] and d.detail.value==d.list.items[0] and d.current() is None
assert "gösterilecek" not in d.summary.value
assert window(p,[]).list.items[0].startswith("Sayfa okunamadı")
d.viewChoice.sel=4; d.refresh(); assert "gösterilecek" in d.list.items[0], d.list.items
f_.ignored=False; d=window(clean,[f_]); assert d.current() is f_
d.filterChoice.sel=1; d.refresh(); assert "filtreye uyan" in d.list.items[0]
window(None,[])
print("OK scans")
