import os, tempfile
import sys, types, html.parser, csv, io, os, tempfile, gettext, inspect
LANG=sys.argv[1] if len(sys.argv)>1 else "en"
base=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),"addon")
if LANG=="tr":
    t=gettext.translation("nvda", localedir=base+"/locale", languages=["tr"])
    ah=types.ModuleType("addonHandler")
    def initTranslation():
        inspect.currentframe().f_back.f_globals["_"]=t.gettext
    ah.initTranslation=initTranslation; sys.modules["addonHandler"]=ah
pkg=types.ModuleType("aa"); pkg.__path__=[base+"/globalPlugins/accessibilityAuditor"]; sys.modules["aa"]=pkg
from aa import rules, report, session
E=rules.Element
E=rules.Element
def W(role, name="", states="", group="", off=0, **a):
    attrs={"_role":role,"_states":states,"_group":group}; attrs.update(a)
    return E(kind="widget", name=name, roleLabel=role.lower(), attrs=attrs, offset=off, level=a.pop("level",1) if "level" in a else 1)
def ids(page):
    return sorted(f.ruleId for f in rules.runAll(page,{"groupSimilar":False}) if f.ruleId in NEW)
NEW={"widget-no-name","widget-no-value","tabs-no-selected","tree-no-state","radio-group-no-name","table-empty-header","carousel-no-pause"}
P=rules.PageData; P0=dict(title="T", url="https://x.test/")
# bad
bad=P(**P0)
bad.elements["widget"]=[
 W("SLIDER","",_value="40",off=1), W("SPINBUTTON","Adet",_value="",off=2), W("SPINBUTTON","Yaş",_value="",_editable="1",off=3),
 W("DIALOG","",off=4), W("PROGRESSBAR","",off=5),
 W("TAB","Bir","", "c10",off=10), W("TAB","İki","", "c10",off=11),
 W("TREEVIEWITEM","Elektronik","", "c20",off=20,_hasChild="1"), W("TREEVIEWITEM","Telefon","", "c20",off=21),
 W("RADIOBUTTON","Evet","", "page",off=30), W("RADIOBUTTON","Hayır","", "page",off=31),
]
bad.elements["emptyHeader"]=[E(kind="widget", roleLabel="sütun başlığı", offset=40)]
bad.elements["carousel"]=[E(kind="widget", roleLabel="bölüm", offset=50, attrs={"class":"swiper"})]
bad.elements["button"]=[E(kind="button", name="Sonraki slayt", offset=51)]
got=ids(bad); print(got)
assert got==sorted(["widget-no-name","widget-no-name","widget-no-name","widget-no-value","tabs-no-selected","tree-no-state",
                     "radio-group-no-name","table-empty-header","carousel-no-pause"]), got
# good
good=P(**P0)
good.elements["widget"]=[
 W("SLIDER","Fiyat",_value="40",off=1), W("SPINBUTTON","Adet",_value="2",off=2), W("DIALOG","Tarih seçin",off=4),
 W("TAB","Bir","SELECTED","c10",off=10), W("TAB","İki","","c10",off=11),
 W("TREEVIEWITEM","Elektronik","EXPANDED","c20",off=20,_hasChild="1"), W("TREEVIEWITEM","Telefon","","c20",off=21),
 W("TREEVIEWITEM","Kitap","","c20",off=22),
 W("RADIOBUTTON","Evet","","g30",off=30,_groupNamed="1"), W("RADIOBUTTON","Hayır","","g30",off=31,_groupNamed="1"),
]
good.elements["carousel"]=[E(kind="widget", offset=50)]
good.elements["button"]=[E(kind="button", name="Slaytları durdur", offset=51)]
got=ids(good); print("good:",got); assert got==[]
# flat aria-level tree: leaf followed by a branch must not flag the leaf
flat=P(**P0)
flat.elements["widget"]=[W("TREEVIEWITEM","A","","t",off=1,level=1), W("TREEVIEWITEM","B","COLLAPSED","t",off=2,level=1),
 W("TREEVIEWITEM","B1","","t",off=3,level=2)]
for i,l in zip(flat.elements["widget"],(1,1,2)): i.level=l
got=ids(flat); print("flat:",got); assert got==[]
# field dedupe: spin button already a form field
d=P(**P0); d.elements["widget"]=[W("SPINBUTTON","",_value="1",off=7)]; d.elements["formField"]=[E(kind="formField",offset=7)]
assert ids(d)==[]
for f in rules.runAll(bad,{"groupSimilar":False}):
    if f.ruleId in NEW: print("-", f.title, "|", f.detail[:90])
print("OK widgets")
# regressions from Edge test: native date input popup button (no tag) not reported; tab names may repeat
r=P(**P0)
r.elements["button"]=[E(kind="button", name="Tarih seçiciyi göster", attrs={"_states":"HASPOPUP"}, offset=1),
                      E(kind="formField", name="Tarih seçiciyi göster Doğum tarihi", attrs={"_states":"HASPOPUP","tag":"input","text-input-type":"date"}, offset=5),
                      E(kind="button", name="Hesabım", attrs={"_states":"HASPOPUP","tag":"button"}, offset=2)]
r.elements["formField"]=[E(kind="formField", name="Açıklama", roleLabel="sekme", attrs={"_role":"TAB","tag":"button"}, offset=3),
                         E(kind="formField", name="Açıklama", roleLabel="sekme", attrs={"_role":"TAB","tag":"button"}, offset=4)]
got=[(f.ruleId, f.element.name) for f in rules.runAll(r,{"groupSimilar":False}) if f.ruleId in ("popup-no-state","field-duplicate-label")]
print("regressions:", got); assert got==[("popup-no-state","Hesabım")]
# spin button value taken from the form field object when the walk could not read it
v=P(**P0); v.elements["widget"]=[W("SPINBUTTON","Kişi sayısı",off=9)]
v.elements["formField"]=[E(kind="formField", name="Kişi sayısı", value="", attrs={"_states":"FOCUSABLE"}, offset=9)]
assert [f.ruleId for f in rules.runAll(v) if f.ruleId=="widget-no-value"]==["widget-no-value"]
print("OK regressions")
# dialog scanned as its own document: page-level rules dropped, dialog rules kept
fr=P(title="", url=""); fr.elements["widget"]=[W("DIALOG","",off=1)]
ids_=[f.ruleId for f in rules.runAll(fr,{"fragment":True})]
print("fragment:", ids_); assert ids_==["widget-no-name"]
print("OK fragment")
# names of radios and tabs come from the form field objects at the same offset
nm=P(**P0); nm.elements["widget"]=[W("RADIOBUTTON","","","page",off=30), W("RADIOBUTTON","","","page",off=31)]
nm.elements["formField"]=[E(kind="formField",name="Evet",offset=30), E(kind="formField",name="Hayır",offset=31)]
d_=[f.detail for f in rules.runAll(nm,{"groupSimilar":False}) if f.ruleId=="radio-group-no-name"][0]
print(d_); assert "'Evet', 'Hayır'" in d_
print("OK names")
# n11-like search: campaign text as name, outside a form, id says search
n=P(**P0); n.elements["formField"]=[E(kind="formField", name="Xiaomi 18 Pro Serisiyle Yeniliği Yakala!", roleLabel="yazı alanı",
   attrs={"_role":"EDITABLETEXT","tag":"input","id":"searchData","placeholder":"Xiaomi 18 Pro Serisiyle Yeniliği Yakala!","_inForm":"0"}, offset=3),
   E(kind="formField", name="E-posta", attrs={"_role":"EDITABLETEXT","tag":"input","id":"email","_inForm":"0"}, offset=9),
   E(kind="formField", name="En düşük", attrs={"_role":"EDITABLETEXT","tag":"input","class":"search-filter","_inForm":"0"}, offset=12)]
got=sorted((f.ruleId, f.element.name[:8]) for f in rules.runAll(n,{"groupSimilar":False}) if f.ruleId.startswith("search"))
print(got); assert ("search-name-unclear","Xiaomi 1") in got and ("search-no-form","Xiaomi 1") in got and all(x[1]!="E-posta" for x in got)
assert not any(r=="search-name-unclear" and nm=="En düşü" for r,nm in got)
print("OK search")
h=P(**P0); h.elements["formField"]=[E(kind="formField", name="Kampanya", attrs={"_role":"EDITABLETEXT","tag":"input","_searchHint":"1","_inForm":"0"}, offset=3)]
got=sorted(f.ruleId for f in rules.runAll(h) if f.ruleId.startswith("search")); print(got); assert got==["search-name-unclear","search-no-form"]
print("OK hint")
u=P(**P0); u.elements["link"]=[E(kind="link", name="", attrs={"_unreadable":"1"}, offset=1), E(kind="link", name="", roleLabel="bağlantı", attrs={"tag":"a"}, offset=2)]
got=[f.ruleId for f in rules.runAll(u) if f.ruleId=="link-no-name"]; print(got, u.unreadable, rules.unreadableText(u)[:50])
assert got==["link-no-name"] and u.unreadable==1
print("OK unreadable")
# product cards without class under one heading -> grouped; nameless tab in form field list -> widget-no-name, not field-no-label
g=P(**P0)
g.elements["clickable"]=[E(kind="clickable", name="Ürün %d" % i, roleLabel="bölüm", attrs={"tag":"div"}, offset=100+i) for i in range(5)]
g.elements["heading"]=[E(kind="heading", name="Elektronik Fırsatlar", level=2, offset=50)]
g.elements["formField"]=[E(kind="formField", name="", roleLabel="sekme", attrs={"_role":"TAB","tag":"button","class":"new-seller-filters--item"}, offset=300)]
fs=rules.runAll(g)
cl=[f for f in fs if f.ruleId=="clickable-no-role"]; print([ (f.count, f.context) for f in cl]); assert len(cl)==1 and cl[0].count==5
ids_=[f.ruleId for f in fs]; print(ids_); assert "field-no-label" not in ids_ and "widget-no-name" in ids_
print("OK grouping")
# GOV.UK regressions
gv=P(**P0)
gv.elements["widget"]=[W("TAB","HTML","COLLAPSED","t1",off=1), W("TAB","Nunjucks","COLLAPSED","t1",off=2)]
gv.elements["formField"]=[
 E(kind="formField", name="Day", roleLabel="yazı alanı", attrs={"_role":"EDITABLETEXT","tag":"input","_fieldGroup":"|When was your passport issued?"}, offset=10),
 E(kind="formField", name="Day", roleLabel="yazı alanı", attrs={"_role":"EDITABLETEXT","tag":"input","_fieldGroup":"|What is your date of birth?"}, offset=11),
 E(kind="formField", name="Search Design system", roleLabel="seçim kutusu", attrs={"_role":"COMBOBOX","tag":"input","id":"app-site-search__input","_inForm":"0","autocomplete":"list"}, offset=12)]
gv.elements["link"]=[E(kind="link", name="Details", value="https://x/components/details/", attrs={"class":"app-subnav__link"}, offset=20),
 E(kind="link", name="Components", value="https://x/components/", offset=21), E(kind="link", name="Components", value="https://x/components", offset=22),
 E(kind="link", name="Devamı", value="https://x/a", offset=23)]
ids_=sorted(f.ruleId for f in rules.runAll(gv,{"groupSimilar":False}))
print(ids_)
for r_ in ("tabs-no-selected","field-duplicate-label","search-no-form","link-same-text"): assert r_ not in ids_, r_
assert ids_.count("link-vague")==1
# same group still flagged
dg=P(**P0); dg.elements["formField"]=[E(kind="formField", name="Ad", roleLabel="yazı alanı", attrs={"_role":"EDITABLETEXT","tag":"input"}, offset=o) for o in (1,2)]
assert "field-duplicate-label" in [f.ruleId for f in rules.runAll(dg)]
print("OK govuk")
# headings in an example iframe have their own outline; link text naming its target page is not vague
hf=P(**P0); hf.elements["heading"]=[E(kind="heading", name="Radios", level=1, offset=1, attrs={"_frame":"main"}),
 E(kind="heading", name="Where do you live?", level=1, offset=2, attrs={"_frame":"ex1"}),
 E(kind="heading", name="How it works", level=2, offset=3, attrs={"_frame":"main"}),
 E(kind="heading", name="If asking more", level=3, offset=4, attrs={"_frame":"main"}),
 E(kind="heading", name="Bad", level=4, offset=5, attrs={"_frame":"ex1"})]
hf.elements["link"]=[E(kind="link", name="Details", value="https://x/components/details/", offset=6)]
ids_=[f.ruleId for f in rules.runAll(hf,{"groupSimilar":False})]
print(ids_); assert ids_.count("heading-skip")==1 and "link-vague" not in ids_
print("OK frames")
cp=P(**P0); cp.elements["formField"]=[E(kind="formField", name="England", roleLabel="seçim düğmesi", attrs={"_role":"RADIOBUTTON","tag":"input","id":"whereDoYouLive"}, offset=o) for o in (10,50)]
assert "field-duplicate-label" not in [f.ruleId for f in rules.runAll(cp)]
sg=P(**P0); sg.elements["frame"]=[E(kind="frame", name="Ex1", offset=5), E(kind="frame", name="Ex2", offset=40)]
sg.elements["formField"]=[E(kind="formField", name="Day", roleLabel="yazı alanı", attrs={"_role":"EDITABLETEXT","tag":"input"}, offset=o) for o in (10,50)]
assert "field-duplicate-label" not in [f.ruleId for f in rules.runAll(sg)]
print("OK copies")
# BAD regressions
bd=P(**P0)
bd.elements["graphic"]=[E(kind="graphic", name="Açıklama yok.", attrs={"tag":"img"}, offset=1), E(kind="graphic", name="Resimdeki şu olabilir: icon", attrs={"tag":"img"}, offset=2)]
bd.elements["link"]=[E(kind="link", name="Açıklama yok.", value="javascript:location.href='home.html';", attrs={"tag":"a"}, offset=3),
 E(kind="link", name="Accessible Home Page Report", value="https://x/r", attrs={"tag":"a","_visible":"Accessible Home PageReport"}, offset=4)]
bd.elements["landmark"]=[E(kind="landmark", name="", roleLabel="bölüm", attrs={"tag":"form"}, offset=5), E(kind="landmark", name="", roleLabel="bölüm", attrs={"tag":"form"}, offset=6)]
fs=rules.runAll(bd,{"groupSimilar":False})
ids_=sorted(f.ruleId for f in fs); print(ids_)
assert ids_.count("img-no-name")==2 and "link-no-name" in ids_ and "label-in-name" not in ids_ and "landmark-unlabelled" not in ids_ and "no-landmarks" in ids_
print([f.detail[-90:] for f in fs if f.ruleId=="img-no-name"][0])
print("OK bad")
gi=P(**P0); gi.elements["heading"]=[E(kind="heading", name="Ana", level=1, offset=0)]
gi.elements["graphic"]=[E(kind="graphic", name="Açıklama yok.", roleLabel="grafik", attrs={"tag":"img"}, offset=o) for o in range(1,6)]
g_=[f for f in rules.runAll(gi) if f.ruleId=="img-no-name"]; print([x.count for x in g_]); assert len(g_)==1 and g_[0].count==5
print("OK group imgs")
li=P(**P0); li.elements["heading"]=[E(kind="heading", name="Ana", level=1, offset=0)]
li.elements["link"]=[E(kind="link", name="", value="https://x/a", roleLabel="bağlantı", attrs={"tag":"a"}, offset=10)]
li.elements["graphic"]=[E(kind="graphic", name="", roleLabel="grafik", attrs={"tag":"img"}, offset=10), E(kind="graphic", name="", roleLabel="grafik", attrs={"tag":"img"}, offset=50)]
r_=rules.runAll(li); ids=[f.ruleId for f in r_]
print(ids.count("img-no-name"), ids.count("link-no-name")); assert ids.count("img-no-name")==1 and ids.count("link-no-name")==1
print("OK img in link")
cv=P(**P0); cv.elements["heading"]=[E(kind="heading", name="Ana", level=1, offset=0)]
cv.elements["carousel"]=[E(kind="widget", roleLabel="bölüm", offset=100, attrs={"class":"carousel"})]
cv.elements["button"]=[E(kind="button", name="Videoyu oynat", roleLabel="düğme", offset=200), E(kind="button", name="Durdur", roleLabel="düğme", offset=50000)]
assert "carousel-no-pause" in [f.ruleId for f in rules.runAll(cv)]
cv.elements["button"].append(E(kind="button", name="Pause slides", roleLabel="düğme", offset=900))
assert "carousel-no-pause" not in [f.ruleId for f in rules.runAll(cv)]
print("OK carousel scope")
cl=P(**P0)
cl.elements["heading"]=[E(kind="heading", name="H%d"%i, level=2, offset=i*100) for i in range(5)]
cl.elements["clickable"]=[E(kind="clickable", name="Kategori %d"%i, roleLabel="grafik", attrs={"tag":"img"}, offset=i*100+10) for i in range(5)]
g_=[f for f in rules.runAll(cl) if f.ruleId=="clickable-no-role"]; print("loose", [x.count for x in g_])
ls=P(**P0); ls.elements["heading"]=[E(kind="heading", name="Ana", level=1, offset=0)]
ls.elements["link"]=[E(kind="link", name="%%%d indirim"%n, value="https://x/%d/%d"%(n,k), roleLabel="bağlantı", attrs={"tag":"a","class":"camp"}, offset=n*10+k) for n in (10,20,30) for k in (1,2)]
g_=[f for f in rules.runAll(ls) if f.ruleId=="link-same-text"]; print("same", [x.count for x in g_])
print("OK grouping2")
assert not rules.labelInNameProblem("Seiko Srpd59k1 Erkek Kol Saati Gri ÜCRETSİZ KARGO", "Seiko Srpd59k1 Erkek Kol Saati Gri 17.500 TL ÜCRETSİZ KARGO Sepete ekle")
assert rules.labelInNameProblem("1.000 TL'ye 100 TL Kupon Gıda Ürünlerinde", "Ürünleri Gör Gıda Ürünlerinde 1.000 TL'ye 100 TL Kupon geçerli koşullar")
assert rules.labelInNameProblem("Submit form", "Send")
print("OK card label")
