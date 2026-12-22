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
tr_text=("Üye ol. Hesabınızı oluşturmak için bilgilerinizi girin. E-posta adresiniz ve şifreniz ile giriş yapabilirsiniz. "
 "Bu sayfada kişisel verileriniz için aydınlatma metnini okuyabilirsiniz. Üyelik sözleşmesini okudum, kabul ediyorum. "
 "Kampanyalardan haberdar olmak için izin veriyorum. Daha fazla bilgi için bizimle iletişime geçin ve sorularınızı sorun. ")*3
p=rules.PageData(url="https://ornek.com/uye-ol", title="Üye ol", textSample=tr_text, languages={"en-US":5000})
p.elements={
 "heading":[],
 "landmark":[E("landmark","",landmarkRole="navigation",roleLabel="gezinme"),E("landmark","",landmarkRole="navigation",roleLabel="gezinme")],
 "formField":[E("formField","E-posta",roleLabel="düzenleme alanı",offset=50,attrs={"placeholder":"E-posta"}),
              E("formField","Şifre",roleLabel="parola alanı",offset=90),E("formField","Ad",roleLabel="düzenleme alanı",offset=30),E("formField","Ad",roleLabel="düzenleme alanı",offset=35)],
 "button":[E("button","Show password",roleLabel="buton",offset=120),E("button","×",roleLabel="buton",offset=700),E("button","Üye ol",roleLabel="buton",offset=500)],
 "link":[E("link","Giriş yap",value="https://ornek.com/uye-ol#",offset=10,roleLabel="bağlantı"),E("link","",value="https://ornek.com/",offset=5)],
 "graphic":[E("graphic","logo",offset=1)],
 "clickable":[E("clickable","",roleLabel="grafik",offset=118,attrs={"tag":"span","class":"eye-icon"}),
              E("clickable","Üyelik sözleşmesini okudum, kabul ediyorum.",roleLabel="bölüm",offset=300,attrs={"tag":"div","_focusable":"1"})],
 "consent":[E("consent","Üyelik sözleşmesini okudum, kabul ediyorum.",offset=300)],
}
f=rules.runAll(p)
for x in f: print(" ", x.severity, x.ruleId, "|", x.context)
ids={x.ruleId for x in f}
for r in ["page-lang-wrong","link-as-button","button-vague","field-placeholder-label","field-duplicate-label","landmark-unlabelled","consent-no-checkbox","clickable-no-role","no-headings","link-no-name","img-generic"]:
    assert r in ids, r
assert "label-language" not in ids  # declared en -> page language en, rule skipped
p.languages={"tr":5000}; f=rules.runAll(p); assert "label-language" in {x.ruleId for x in f} and "page-lang-wrong" not in {x.ruleId for x in f}
p.languages={}; f=rules.runAll(p); assert "page-lang-missing" in {x.ruleId for x in f}
# options
assert "clickable-no-role" not in {x.ruleId for x in rules.runAll(p,{"checkClickables":False})}
# context: password button after field
eye=[x for x in f if x.ruleId=="label-language"][0]; print("context:", eye.context); assert "Şifre" in eye.context
print(rules.summaryText(f)); print(rules.countByCriterion(f)[:4])
for k,_l in rules.INVENTORY_KINDS:
    for el in p.get(k): print("   inv", k, rules.elementSummary(el))
s=session.Session(); pr=s.addScan(p,f,"T")
h=report.buildReport(s.pages,"2026.1","0.4.0",True); html.parser.HTMLParser().feed(h)
rows=list(csv.reader(io.StringIO(report.buildCsv(s.pages)))); print(rows[0])
print(report.elementText(pr, p.get("button")[0], rules.findingsByElement(f).get(id(p.get("button")[0]),[])))
open(os.path.join(tempfile.gettempdir(),"sample-v4-%s.html")%LANG,"w",encoding="utf-8").write(h)
print("OK", LANG)
