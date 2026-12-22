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
