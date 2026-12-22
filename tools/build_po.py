import json, re, sys, polib, datetime
sys.path.insert(0,".")
import os as _os; _H=_os.path.dirname(_os.path.abspath(__file__))
_VER=re.search(r"^version\s*=\s*(\S+)",open(_os.path.join(_os.path.dirname(_H),"addon","manifest.ini"),encoding="utf-8").read(),re.M).group(1)
ids=json.load(open(_os.path.join(_H,"msgids.json"),encoding="utf-8"))
D=json.load(open(_os.path.join(_H,"tr_dict.json"),encoding="utf-8"))
missing=[i for i in ids if i not in D]; assert not missing, missing
TR=[D[i] for i in ids]
ph=re.compile(r"\{[a-z]+\}")
bad=0
for i,(a,b) in enumerate(zip(ids,TR)):
    if sorted(ph.findall(a))!=sorted(ph.findall(b)): print("PH",i,a,"|",b); bad+=1
    if a.count("&")-a.count("&&")>1 or b.count("&")!=a.count("&"):
        # accelerator count must match for UI labels
        print("ACC",i,repr(a),repr(b)); bad+=1
assert not bad
po=polib.POFile(); po.metadata={"Project-Id-Version":"accessibilityAuditor "+_VER,"Language":"tr","MIME-Version":"1.0",
 "Content-Type":"text/plain; charset=UTF-8","Content-Transfer-Encoding":"8bit","Last-Translator":"Selçuk Uçar <info@selcukucar.com>",
 "Plural-Forms":"nplurals=2; plural=(n > 1);"}
for a,b in zip(ids,TR): po.append(polib.POEntry(msgid=a,msgstr=b))
import os; d=sys.argv[1]; os.makedirs(d,exist_ok=True)
po.save(os.path.join(d,"nvda.po")); po.save_as_mofile(os.path.join(d,"nvda.mo"))
# POT for translators
pot=polib.POFile(); pot.metadata={"Project-Id-Version":"accessibilityAuditor "+_VER,"Content-Type":"text/plain; charset=UTF-8"}
for a in ids: pot.append(polib.POEntry(msgid=a,msgstr=""))
pot.save(sys.argv[2])
print("ok", len(ids))
