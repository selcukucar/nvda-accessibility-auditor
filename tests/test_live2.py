import os, tempfile
import sys, types, enum, inspect, gettext
base=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"addon")
t=gettext.translation("nvda", localedir=base+"/locale", languages=["tr"])
def mod(name, **kw):
    m=types.ModuleType(name); m.__dict__.update(kw); sys.modules[name]=m; return m
mod("addonHandler", initTranslation=lambda: inspect.currentframe().f_back.f_globals.__setitem__("_",t.gettext))
names="BUTTON LINK EDITABLETEXT DOCUMENT CHECKBOX SECTION COMBOBOX DIALOG TAB RADIOBUTTON GROUPING LIST TABLECELL HEADING".split()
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
class Obj:
    def __init__(s, role, name="", states=(), parent=None, attrs=None, loc=(0,0,100,20), desc=""):
        s.role=role; s.name=name; s.states=set(states); s.parent=parent; s.value=""; s.IA2Attributes=attrs or {}; s.location=loc; s.description=desc
class Info:
    def __init__(s,ti,obj=None): s.NVDAObjectAtStart=obj or ti.caretObj; s._startOffset=getattr(obj,'off',10); s._endOffset=ti.length; s.bookmark=(10,10)
class Item:
    def __init__(s,obj): s.obj=obj; s.textInfo=types.SimpleNamespace(_startOffset=5)
    def report(s): pass
    def moveTo(s): pass
class TI(BMTI):
    def __init__(s):
        s.isReady=True; s.passThrough=False; s.length=1000; s.isAlive=True; s.documentConstantIdentifier="https://site.com/"
        s.root=Obj(Role.DOCUMENT,"Site"); s.rootNVDAObject=s.root; s.caretObj=None; s.fields=[]
    def makeTextInfo(s, pos): return Info(s, pos if isinstance(pos,Obj) else None)
    def _iterNodesByType(s, t, d, p): return iter([Item(o) for o in s.fields])
pkg=types.ModuleType("aa"); pkg.__path__=[base+"/globalPlugins/accessibilityAuditor"]; sys.modules["aa"]=pkg
from aa import live, session
plugin=types.SimpleNamespace(session=session.Session(), dialog=None, liveDelay=lambda: 3)
mon=live.LiveMonitor(plugin); mon.start()
def G(key, mods=()): return types.SimpleNamespace(mainKeyName=key, modifierNames=list(mods), modifiers=set(mods), isModifier=False)
def run():
    while pending:
        f,a=pending.pop(0); f(*a)
def fresh():
    pending.clear(); msgs.clear(); ti=TI(); treeInterceptorHandler.runningTable.clear(); treeInterceptorHandler.runningTable.add(ti); ti.root.treeInterceptor=ti; return ti
def setFocus(o, ti): o.treeInterceptor=ti; api.getFocusObject=lambda: o

# 1 Escape in dialog, nothing happens
ti=fresh(); dlg=Obj(Role.DIALOG,"Sepet",parent=ti.root); btn=Obj(Role.BUTTON,"Tamam",parent=dlg); ti.caretObj=btn; setFocus(ti.root,ti)
mon._onGesture(G("escape")); run(); print("escape no effect:", msgs); assert msgs and "Escape" in msgs[0]
# 2 Escape closes dialog -> focus lost to document
ti=fresh(); dlg=Obj(Role.DIALOG,"Sepet",parent=ti.root); btn=Obj(Role.BUTTON,"Tamam",parent=dlg); ti.caretObj=btn; setFocus(btn,ti)
mon._onGesture(G("escape")); dlg.states=None
def closed(): setFocus(ti.root,ti); ti.length=700
f,a=pending.pop(0); closed(); f(*a); print("escape closes:", msgs)
# 2b Escape in focus mode, NVDA passes it, dialog stays -> finding
ti=fresh(); ti.passThrough=True; dlg=Obj(Role.DIALOG,"Pencere",parent=ti.root); btn=Obj(Role.BUTTON,"Tamam",parent=dlg); setFocus(btn,ti)
mon._onGesture(G("escape")); run(); print("escape focus mode:", msgs); assert msgs
# 2c Escape in focus mode, NVDA switches to browse mode -> not evaluated
ti=fresh(); ti.passThrough=True; dlg=Obj(Role.DIALOG,"Pencere2",parent=ti.root); btn=Obj(Role.BUTTON,"Tamam2",parent=dlg); setFocus(btn,ti)
mon._onGesture(G("escape")); ti.passThrough=False; run(); print("escape consumed by NVDA:", msgs); assert not msgs
# 3 Escape outside popup -> skipped
ti=fresh(); ti.caretObj=Obj(Role.BUTTON,"x",parent=ti.root); setFocus(ti.root,ti); mon._onGesture(G("escape")); run(); assert not msgs; print("escape outside: skipped")
# 4 Keyboard trap: cycle 3 elements
ti=fresh(); els=[Obj(Role.LINK,n,parent=ti.root) for n in "abc"]
for i in range(13):
    setFocus(els[i%3],ti); mon._onGesture(G("tab")); run()
print("trap:", msgs); assert any("trap" in m.lower() or "tuza" in m.lower() for m in msgs)
# 5 cycle inside dialog -> no finding
ti=fresh(); dlg=Obj(Role.DIALOG,"D",parent=ti.root); els=[Obj(Role.BUTTON,n,parent=dlg) for n in "ab"]
for i in range(13): setFocus(els[i%2],ti); mon._onGesture(G("tab")); run()
print("dialog cycle:", msgs); assert not msgs
# 6 many distinct -> no trap; another key resets
ti=fresh()
for i in range(20): setFocus(Obj(Role.LINK,"l%d"%i,parent=ti.root),ti); mon._onGesture(G("tab")); run()
assert not msgs; print("normal tabbing: none")
# 7 hidden focus + generic focus
ti=fresh(); setFocus(Obj(Role.LINK,"Gizli",parent=ti.root,loc=(0,0,0,0)),ti); mon._onGesture(G("tab")); run()
setFocus(Obj(Role.SECTION,"",parent=ti.root),ti); mon._onGesture(G("tab")); run(); print("focus checks:", msgs); assert len(msgs)==2
# 7b offscreen link
ti=fresh(); setFocus(Obj(Role.LINK,"Menü bağlantısı",parent=ti.root,loc=(-9999,100,120,20)),ti); mon._onGesture(G("tab")); run(); print("offscreen:", msgs); assert msgs
# 7c visible link -> nothing
ti=fresh(); setFocus(Obj(Role.LINK,"Görünür",parent=ti.root,loc=(100,100,120,20)),ti); mon._onGesture(G("tab")); run(); assert not msgs
# 8 arrows on tab without effect twice
ti=fresh(); ti.passThrough=True; tab=Obj(Role.TAB,"Ürünler",parent=ti.root); setFocus(tab,ti)
mon._onGesture(G("rightArrow")); run(); mon._onGesture(G("rightArrow")); run(); print("arrows:", msgs); assert msgs
# 9 arrows that work
ti=fresh(); ti.passThrough=True; t1=Obj(Role.TAB,"A",parent=ti.root); t2=Obj(Role.TAB,"B",parent=ti.root); setFocus(t1,ti)
mon._onGesture(G("rightArrow")); setFocus(t2,ti); run(); assert not msgs; print("arrows ok: none")
# 10 form error not linked, after Enter on submit button
ti=fresh(); ti.passThrough=True; submit=Obj(Role.BUTTON,"Gönder",parent=ti.root); setFocus(submit,ti)
email=Obj(Role.EDITABLETEXT,"E-posta",states=[State.INVALID_ENTRY]); ok=Obj(Role.EDITABLETEXT,"Ad",states=[State.INVALID_ENTRY],desc="Ad zorunlu")
ti.fields=[email,ok]; mon._onGesture(G("enter")); ti.length=1300; run(); print("form errors:", msgs); assert len([m for m in msgs if ("bağlan" in m or "linked" in m)])==1
# 11 shift+tab counts, ctrl+tab resets
mon._onGesture(G("tab",["control"])); assert mon._tabHistory==[]
# 12 Enter on native select in focus mode -> skipped
ti=fresh(); ti.passThrough=True; sel=Obj(Role.COMBOBOX,"Sırala",states=[State.COLLAPSED,State.HASPOPUP],parent=ti.root); setFocus(sel,ti)
mon._onGesture(G("enter")); run(); assert not msgs; print("enter on select: skipped")
# 13 custom combobox, arrows do nothing twice -> finding
ti=fresh(); ti.passThrough=True; cb=Obj(Role.COMBOBOX,"Ülke",parent=ti.root); setFocus(cb,ti)
mon._onGesture(G("downArrow")); run(); mon._onGesture(G("downArrow")); run(); print("custom combobox arrows:", msgs); assert msgs
# 14 editable combobox -> skipped
ti=fresh(); ti.passThrough=True; ecb=Obj(Role.COMBOBOX,"Ara",states=[State.EDITABLE],parent=ti.root); setFocus(ecb,ti)
mon._onGesture(G("downArrow")); run(); mon._onGesture(G("downArrow")); run(); assert not msgs; print("editable combobox: skipped")
# 15 arrow on select navigates -> 3.2.2
ti=fresh(); ti.passThrough=True; sel=Obj(Role.COMBOBOX,"Sıralama ölçütü",parent=ti.root); setFocus(sel,ti)
mon._onGesture(G("downArrow")); treeInterceptorHandler.runningTable.clear(); run(); print("select navigates:", msgs); assert msgs
# 16 space on checkbox navigates -> 3.2.2
ti=fresh(); ti.passThrough=True; chk=Obj(Role.CHECKBOX,"Stokta olanlar",parent=ti.root); setFocus(chk,ti)
mon._onGesture(G("space")); treeInterceptorHandler.runningTable.clear(); run(); print("checkbox navigates:", msgs); assert msgs
# 17 native select, arrows "no effect" -> not evaluated
ti=fresh(); ti.passThrough=True; ns=Obj(Role.COMBOBOX,"Beden",states=[State.COLLAPSED],parent=ti.root,attrs={"tag":"select"}); setFocus(ns,ti)
mon._onGesture(G("downArrow")); run(); mon._onGesture(G("downArrow")); run(); print("native select:", msgs); assert not msgs
# 18 late navigation after arrow on select
ti=fresh(); ti.passThrough=True; s2=Obj(Role.COMBOBOX,"Sırala2",parent=ti.root,attrs={"tag":"select"}); setFocus(s2,ti)
mon._onGesture(G("downArrow"))
f,a=pending.pop(0); f(*a)   # first check: nothing yet, schedules late check
treeInterceptorHandler.runningTable.clear(); run(); print("late navigation:", msgs); assert msgs
# 19 checkbox toggles before snapshot is read: state already changed, but change event says effect -> no finding
ti=fresh(); ti.passThrough=True; cb2=Obj(Role.CHECKBOX,"Bülten",states=[State.CHECKED],parent=ti.root); setFocus(cb2,ti)
mon._onGesture(G("space")); mon.noteChange(cb2); run(); print("fast toggle:", msgs); assert not msgs
# 20 select navigation after object died: role from snapshot used
ti=fresh(); ti.passThrough=True; s3=Obj(Role.COMBOBOX,"Sırala3",parent=ti.root); setFocus(s3,ti)
mon._onGesture(G("downArrow")); s3.role=None; treeInterceptorHandler.runningTable.clear(); run(); print("dead select:", msgs); assert msgs
# 21 name gone before snapshot: cached focus name used
ti=fresh(); ti.passThrough=True; s4=Obj(Role.COMBOBOX,"Sıralama",parent=ti.root); setFocus(s4,ti); mon.noteFocus(s4)
s4.name=""; mon._onGesture(G("downArrow")); treeInterceptorHandler.runningTable.clear(); run()
det=[f.detail for pg in plugin.session.pages for f in pg.liveFindings if f.ruleId=="live-context-change"][-1]
print("cached name:", det[:60]); assert "Sıralama" in det
# 22 title gone before snapshot: cached page title used
import aa.collector as col
ti=fresh(); ti.passThrough=True; s5=Obj(Role.COMBOBOX,"Sıralama",parent=ti.root); setFocus(s5,ti)
orig=col.pageIdentity
col.pageIdentity=lambda t: ("Test tezgâhı","https://tezgah.test/")
mon.noteFocus(s5)
col.pageIdentity=lambda t: ("","")
mon._onGesture(G("downArrow")); treeInterceptorHandler.runningTable.clear(); run()
col.pageIdentity=orig
titles=[pg.page.title for pg in plugin.session.pages]
print("titles:", titles, [pg.page.url for pg in plugin.session.pages]); assert "Test tezgâhı" in titles
# 23 accordion: Space toggles content open then closed, no aria-expanded -> finding on second press
ti=fresh(); ti.passThrough=True; acc=Obj(Role.BUTTON,"Kargo bilgisi",parent=ti.root); setFocus(acc,ti); ti.length=1000
mon._onGesture(G("space")); ti.length=1200; run(); assert not msgs, msgs
mon._onGesture(G("space")); ti.length=1000; run(); print("accordion:", msgs); assert msgs and ("Göster" in msgs[0] or "Show" in msgs[0])
# 24 accordion with aria-expanded -> nothing
ti=fresh(); ti.passThrough=True; acc2=Obj(Role.BUTTON,"İade",states=[State.COLLAPSED],parent=ti.root); setFocus(acc2,ti); ti.length=1000
mon._onGesture(G("space")); ti.length=1200; acc2.states={State.EXPANDED}; run()
mon._onGesture(G("space")); ti.length=1000; acc2.states={State.COLLAPSED}; run(); print("accordion ok:", msgs); assert not msgs
# 25 "load more" twice -> nothing
ti=fresh(); ti.passThrough=True; more=Obj(Role.BUTTON,"Daha fazla",parent=ti.root); setFocus(more,ti); ti.length=1000
mon._onGesture(G("space")); ti.length=1500; run(); mon._onGesture(G("space")); ti.length=2000; run(); print("load more:", msgs); assert not msgs
# 26 grid cell arrows with no effect -> finding after misses
ti=fresh(); ti.passThrough=True; cell=Obj(Role.TABLECELL,"15",parent=ti.root); setFocus(cell,ti)
mon._onGesture(G("rightArrow")); run(); mon._onGesture(G("rightArrow")); run(); print("grid:", msgs); assert msgs
# 27 Enter in a plain text field outside a form -> not evaluated; search field outside a form -> evaluated
ti=fresh(); ti.passThrough=True; body=Obj(Role.SECTION,"",parent=None,attrs={"tag":"body"})
tf=Obj(Role.EDITABLETEXT,"Teslim tarihi",parent=body,attrs={"tag":"input"}); setFocus(tf,ti)
mon._onGesture(G("enter")); run(); print("plain field:", msgs); assert not msgs
ti=fresh(); ti.passThrough=True; sf=Obj(Role.EDITABLETEXT,"Ürün ara",parent=body,attrs={"tag":"input"}); setFocus(sf,ti)
mon._onGesture(G("enter")); run(); print("search field:", msgs); assert msgs
form=Obj(Role.SECTION,"",parent=body,attrs={"tag":"form"})
ti=fresh(); ti.passThrough=True; ff=Obj(Role.EDITABLETEXT,"Ad",parent=form,attrs={"tag":"input"}); setFocus(ff,ti)
mon._onGesture(G("enter")); run(); print("form field:", msgs); assert msgs
# 28 grid inside a dialog that NVDA opened as its own document -> finding filed under the outer page
outer=fresh(); inner=TI(); treeInterceptorHandler.runningTable.add(inner)
inner.root.parent=outer.root; inner.root.treeInterceptor=inner; inner.passThrough=True
cellD=Obj(Role.TABLECELL,"3",parent=inner.root); setFocus(cellD,inner)
orig=col.pageIdentity
col.pageIdentity=lambda t: ("Test tezgâhı","https://tezgah2.test/") if t is outer else ("","")
mon._onGesture(G("rightArrow")); run(); mon._onGesture(G("rightArrow")); run()
col.pageIdentity=orig
pages=[(pg.page.title, len(pg.liveFindings)) for pg in plugin.session.pages]
print("dialog grid:", msgs, pages); assert msgs and ("Test tezgâhı",1) in pages and ("",1) not in pages
# 29 n11-like: campaign text as name, outside a form, id="searchData" -> Enter is evaluated
ti=fresh(); ti.passThrough=True
n11=Obj(Role.EDITABLETEXT,"Xiaomi 18 Pro Serisiyle Yeniliği Yakala!",parent=body,attrs={"tag":"input","id":"searchData"}); setFocus(n11,ti)
mon._onGesture(G("enter")); run(); print("n11:", msgs); assert msgs
# 30 field with no id/class inside <div class="searchBox"> -> Enter evaluated
ti=fresh(); ti.passThrough=True; box=Obj(Role.SECTION,"",parent=body,attrs={"tag":"div","class":"header-searchBox"})
n2=Obj(Role.EDITABLETEXT,"Kampanya metni",parent=box,attrs={"tag":"input"}); box.children=[n2]; setFocus(n2,ti)
mon._onGesture(G("enter")); run(); print("search container:", msgs); assert msgs
# 31 field with no hints but an "Ara" button next to it -> evaluated
ti=fresh(); ti.passThrough=True; wrap=Obj(Role.SECTION,"",parent=body,attrs={"tag":"div"})
n3=Obj(Role.EDITABLETEXT,"Kampanya metni 2",parent=wrap,attrs={"tag":"input"}); btnA=Obj(Role.BUTTON,"Ara",parent=wrap,attrs={"tag":"button"})
wrap.children=[n3,btnA]; setFocus(n3,ti)
mon._onGesture(G("enter")); run(); print("search button:", msgs); assert msgs
# 32 plain field with a non-search button next to it -> still skipped
ti=fresh(); ti.passThrough=True; wrap2=Obj(Role.SECTION,"",parent=body,attrs={"tag":"div"})
n4=Obj(Role.EDITABLETEXT,"Teslim tarihi 2",parent=wrap2,attrs={"tag":"input"}); b2=Obj(Role.BUTTON,"Takvimi aç",parent=wrap2,attrs={"tag":"button"})
wrap2.children=[n4,b2]; setFocus(n4,ti)
mon._onGesture(G("enter")); run(); print("plain+button:", msgs); assert not msgs
# 33 tab order backwards, hidden recheck
ti=fresh(); a=Obj(Role.EDITABLETEXT,"From",parent=ti.root); a.off=500; b=Obj(Role.LINK,"Help!",parent=ti.root); b.off=20
setFocus(a,ti); mon._onGesture(G("tab")); run(); msgs.clear()
setFocus(b,ti); mon._onGesture(G("tab")); run(); print("order:", msgs); assert any("Sekme" in m or "sıra" in m.lower() for m in msgs), msgs
c=Obj(Role.LINK,"X",parent=ti.root); c.off=5; msgs.clear(); setFocus(c,ti); mon._onGesture(G("tab")); run(); assert not msgs, msgs  # once per page
ti=fresh(); a=Obj(Role.LINK,"A",parent=ti.root); a.off=500; b=Obj(Role.LINK,"B",parent=ti.root); b.off=20
setFocus(a,ti); mon._onGesture(G("tab")); run(); msgs.clear(); setFocus(b,ti); mon._onGesture(G("tab",["shift"])); run(); assert not msgs, msgs
ti=fresh(); h=Obj(Role.LINK,"Gizli",parent=ti.root,states=[State.OFFSCREEN]); h.off=30; setFocus(h,ti)
mon._onGesture(G("tab")); pending.pop(0)[0](*()) if False else None
f,a_=pending.pop(0); f(*a_); h.states=set(); run(); print("scrolled:", msgs); assert not msgs
ti=fresh(); h=Obj(Role.LINK,"Gizli",parent=ti.root,states=[State.OFFSCREEN]); h.off=30; setFocus(h,ti)
mon._onGesture(G("tab")); run(); print("hidden:", msgs); assert msgs
print("OK live2")
