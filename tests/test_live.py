import os, tempfile
import sys, types, enum, inspect, gettext
base=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"addon")
t=gettext.translation("nvda", localedir=base+"/locale", languages=["tr"])
def mod(name, **kw):
    m=types.ModuleType(name); m.__dict__.update(kw); sys.modules[name]=m; return m
mod("addonHandler", initTranslation=lambda: inspect.currentframe().f_back.f_globals.__setitem__("_",t.gettext))
class Role(enum.Enum):
    BUTTON=1; LINK=2; EDITABLETEXT=3; DOCUMENT=4; CHECKBOX=5; SECTION=6; COMBOBOX=7
    @property
    def displayString(self): return {"BUTTON":"buton","EDITABLETEXT":"düzenleme alanı","DOCUMENT":"belge"}.get(self.name,self.name.lower())
class State(enum.Enum):
    CLICKABLE=1; HASPOPUP=2; MULTILINE=3; FOCUSABLE=4; EXPANDED=5; COLLAPSED=6; CHECKED=7
    @property
    def displayString(self): return self.name.lower()
mod("controlTypes", Role=Role, State=State)
pending=[]; msgs=[]
mod("core", callLater=lambda d,f,*a: pending.append((f,a)))
class Decider:
    def __init__(s): s.h=[]
    def register(s,h): s.h.append(h)
    def unregister(s,h): s.h.remove(h)
    def decide(s,g): return all(h(g) for h in s.h)
dec=Decider(); mod("inputCore", decide_executeGesture=dec)
mod("textInfos", POSITION_ALL="all", POSITION_CARET="caret", UNIT_LINE="line", FieldCommand=object)
mod("textInfos.offsets", Offsets=lambda a,b:(a,b))
mod("queueHandler", eventQueue="q", queueFunction=lambda q,f,*a: f(*a))
mod("tones", beep=lambda *a, **k: None); mod("ui", message=lambda m: msgs.append(m)); mod("wx", CallAfter=lambda f,*a: f(*a))
mod("speech", speakTextInfo=lambda *a,**k: None)
mod("logHandler", log=types.SimpleNamespace(debugWarning=lambda *a,**k: print("WARN",a), info=lambda *a: None, debug=lambda *a,**k:None, error=print))
class BMTI: pass
mod("browseMode", BrowseModeDocumentTreeInterceptor=BMTI)
api=mod("api")
class Obj:
    def __init__(s, role, name="", states=(), parent=None): s.role=role; s.name=name; s.states=set(states); s.parent=parent; s.value=""; s.IA2Attributes={}
class Info:
    def __init__(s,ti,obj=None,length=0): s.ti=ti; s.NVDAObjectAtStart=obj or ti.caretObj; s._startOffset=10; s._endOffset=ti.length; s.bookmark=(10,10)
class TI(BMTI):
    def __init__(s): s.isReady=True; s.passThrough=False; s.length=1000; s.isAlive=True; s.documentConstantIdentifier="https://site.com/"; s.root=Obj(Role.DOCUMENT,"Site"); s.rootNVDAObject=s.root; s.caretObj=None
    def makeTextInfo(s, pos): return Info(s, pos if isinstance(pos,Obj) else None)
mod("treeInterceptorHandler", runningTable=set())
pkg=types.ModuleType("aa"); pkg.__path__=[base+"/globalPlugins/accessibilityAuditor"]; sys.modules["aa"]=pkg
from aa import live, session, rules
plugin=types.SimpleNamespace(session=session.Session(), dialog=None, liveDelay=lambda: 3)
mon=live.LiveMonitor(plugin); mon.start()
import treeInterceptorHandler
def scenario(name, setup, after):
    pending.clear(); msgs.clear()
    ti=TI(); treeInterceptorHandler.runningTable.clear(); treeInterceptorHandler.runningTable.add(ti)
    focus=setup(ti); focus.treeInterceptor=ti; ti.root.treeInterceptor=ti; api.getFocusObject=lambda: cur[0]; cur=[focus]
    g=types.SimpleNamespace(mainKeyName="enter", modifiers=set())
    assert dec.decide(g) is True
    assert mon._onGesture(g) is True  # second path (getScript) must not double-schedule
    assert len(pending)<=1, pending
    after(ti, cur)
    for f,a in pending: f(*a)
    print(f"{name}: {msgs}")
    return msgs[:]
def searchBox(ti):
    ti.passThrough=True; return Obj(Role.EDITABLETEXT,"Search")
m=scenario("enter no effect in search", searchBox, lambda ti,cur: None); assert m and "Enter" in m[0]
m=scenario("enter loads results", searchBox, lambda ti,cur: setattr(ti,"length",1500)); assert not m
def closeSuggestions(ti,cur):
    ti.length=900; cur[0].states.add(State.COLLAPSED)
m=scenario("enter only closes suggestions", searchBox, closeSuggestions); assert m
m=scenario("enter replaces page content", searchBox, lambda ti,cur: setattr(ti,"length",400)); assert not m
m=scenario("enter navigates", searchBox, lambda ti,cur: treeInterceptorHandler.runningTable.clear()); assert not m
def btn(ti):
    ti.caretObj=Obj(Role.BUTTON,"Kaydet"); return ti.root
def focusLost(ti,cur):
    cur[0]=ti.root  # unchanged doc -> but focus was doc already
m=scenario("browse button no effect", btn, lambda ti,cur: None); assert m
def btnFocused(ti):
    ti.passThrough=True; b=Obj(Role.BUTTON,"Kapat"); return b
def lose(ti,cur):
    cur[0]=ti.root; ti.length=800
m=scenario("focus lost", btnFocused, lose); assert m and ("focus" in m[0].lower() or "odak" in m[0].lower())
def popup(ti):
    ti.passThrough=True; return Obj(Role.BUTTON,"Menü",states=[State.HASPOPUP])
m=scenario("popup focus", popup, lambda ti,cur: setattr(ti,"length",1400)); assert m
def checkbox(ti):
    ti.passThrough=True; return Obj(Role.CHECKBOX,"Kabul")
def toggle(ti,cur): cur[0].states.add(State.CHECKED)
m=scenario("checkbox toggles", checkbox, toggle); assert not m
m=scenario("enter no effect again (dedupe)", searchBox, lambda ti,cur: None)
pr=plugin.session.pages[0]; print([ (f.ruleId,f.wcag,f.context) for f in pr.liveFindings][:5])
print(pr.liveFindings[0].detail)
mon.stop(); assert not dec.h; print("OK live")
