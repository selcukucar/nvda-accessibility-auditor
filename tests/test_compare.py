"""Language detection, score, comparison between scans, ignore list and pages of single-page applications."""
import json, os, sys, tempfile, types
base = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "addon")
pkg = types.ModuleType("aa"); pkg.__path__ = [base + "/globalPlugins/accessibilityAuditor"]; sys.modules["aa"] = pkg
from aa import report, rules, session
E = rules.Element
tmp = tempfile.mkdtemp()

# ---------------------------------------------------------------- language
OTHER = {
	"es": "La empresa ofrece una amplia gama de productos en todas las tiendas de la ciudad. El servicio de atención al cliente está disponible de lunes a viernes. En caso de dudas puede consultar la página de ayuda en cualquier momento. Las condiciones de envío dependen de la zona de entrega.",
	"fr": "La société propose une large gamme de produits en magasin et en ligne. Le service de livraison est disponible du lundi au vendredi. En cas de problème, vous pouvez contacter le service client de votre région. Les conditions de retour ne changent pas en période de soldes. Ça a été reçu.",
	"de": "Die Gesellschaft bietet eine große Auswahl für alle Kunden. Natürlich können Sie die Produkte auch über unsere Webseite bestellen. Die Rückgabe ist innerhalb von vierzehn Tagen möglich. Für Fragen steht Ihnen unser Kundendienst täglich zur Verfügung. Die Gebühren hängen von der Größe ab.",
	"it": "La nostra azienda offre una vasta gamma di prodotti e servizi in tutta la città. Il servizio clienti è disponibile da lunedì a venerdì e non ne esiste uno migliore. In caso di problemi mi può contattare quando vuole. Le condizioni di consegna dipendono da dove si trova il cliente.",
	"pt": "A empresa oferece uma ampla gama de produtos em todas as lojas da cidade. O serviço de atendimento está disponível de segunda a sexta. As condições de envio dependem da zona de entrega e da forma de pagamento. Não há nenhuma taxa adicional para a devolução de um produto em promoção.",
	"nl": "Wij bieden een breed aanbod van producten in al onze winkels. De klantenservice is bereikbaar van maandag tot en met vrijdag. Als u vragen heeft over de levering of de betaling, kunt u contact met ons opnemen. In de aanbieding vindt u elke week nieuwe producten en we helpen u graag.",
	"sv": "Vi erbjuder ett brett utbud av produkter i alla våra butiker. Kundtjänst är öppen från måndag till fredag och du kan alltid höra av dig om du har frågor. Leveransen sker för det mesta på morgonen och avgiften beror på paketets storlek. Det är möjligt att göra en retur inom fjorton dagar.",
	"da": "Vi tilbyder et bredt udvalg af varer i alle vores butikker. Her kan du finde alt til hjemmet, og hver uge er der nye tilbud. Du kan kontakte kundeservice, hvis du har spørgsmål om levering eller betaling. Her på siden kan du også se, hvor du kan hente din pakke. Du kan returnere varen her.",
	"pl": "Nasza firma oferuje szeroki wybór produktów we wszystkich sklepach w mieście. Biuro obsługi klienta jest czynne od poniedziałku do piątku. W razie pytań prosimy o kontakt telefoniczny lub mailowy. Warunki dostawy zależą od miejsca i sposobu płatności. Zwrot jest możliwy do dnia.",
	"ro": "Compania noastră oferă o gamă largă de produse în toate magazinele din oraş. Serviciul de relaţii cu clienţii este disponibil de luni până vineri. Dacă aveţi întrebări despre livrare sau despre plată, vă rugăm să ne contactaţi. Condiţiile de livrare depind de zonă şi de modul de plată ales.",
	"az": "Şirkətimiz şəhərin bütün mağazalarında geniş məhsul çeşidi təklif edir. Müştəri xidməti bazar ertəsindən cümə gününə qədər işləyir. Sualınız olan zaman bizimlə bir daha əlaqə saxlaya bilərsiniz. Çatdırılma şərtləri ünvandan və ödəniş üsulundan asılıdır. Bu bir daha yoxlanılır.",
	"hu": "Cégünk széles termékkínálatot kínál a város összes üzletében. Az ügyfélszolgálat hétfőtől péntekig érhető el. Ha kérdése van a szállítással vagy a fizetéssel kapcsolatban, kérjük, lépjen velünk kapcsolatba. A szállítási feltételek a helytől és a fizetési módtól függnek. Köszönjük, hogy önök minket választottak.",
}
TR = "Şirketimiz şehrin tüm mağazalarında geniş bir ürün yelpazesi sunar. Müşteri hizmetleri hafta içi her gün açıktır. Teslimat ve ödeme ile ilgili sorularınız için bize ulaşabilirsiniz. Daha fazla bilgi için bu sayfayı okuyun veya mağazamıza uğrayın. "
EN = "In our shop you will find a wide range of products for the whole family. If you have questions about the delivery or the payment, contact us and we will help you. This page explains which conditions apply to your order and how it is sent from our warehouse. "

def lang(text, declared):
	return [x.ruleId for x in rules.checkLanguage(rules.PageData(textSample=text, rootLanguage=declared), None)]

for code, text in OTHER.items():
	for n in (2, 5, 20):
		assert rules.detectLanguage(text * n) == "", (code, n, rules.detectLanguage(text * n))
		assert lang(text * n, code) == [], code
assert rules.detectLanguage(TR * 3) == "tr" and rules.detectLanguage(EN * 3) == "en"
assert rules.detectLanguage(EN.upper() * 3) == "en"
assert rules.detectLanguage(TR.replace("i", "İ").upper() * 3) == "tr"
assert lang(TR * 4, "en-US") == ["page-lang-wrong"] and lang(EN * 4, "tr") == ["page-lang-wrong"]
assert lang(TR * 4, "tr") == [] and lang(EN * 4, "en") == [] and lang(TR * 4, "") == ["page-lang-missing"]
print("ok language")

# ---------------------------------------------------------------- helpers
def page(buttons, url="https://x.test/a", heading="Products"):
	p = rules.PageData(url=url, title="t")
	p.elements = {
		"heading": [E("heading", heading, level=1, offset=0)],
		"landmark": [E("landmark", "m", landmarkRole="main", offset=0)],
		"button": [E("button", b.get("name", ""), roleLabel="button", offset=10 + 10 * i,
			attrs={"tag": "button", **{k: v for k, v in b.items() if k in ("id", "class")}}) for i, b in enumerate(buttons)],
	}
	return p

def result(p):
	return session.PageResult(p, rules.runAll(p))

def compare(before, after):
	h = session.HistoryStore(os.path.join(tmp, "history.json"))
	a = result(before); h.put("u", a.autoFindings, score=a.score)
	h = session.HistoryStore(os.path.join(tmp, "history.json"))  # as after a restart of NVDA
	b = result(after); session.compareWithPrevious(b, h.get("u"))
	return b, (sum(f.status == "yeni" for f in b.active), sum(f.status == "devam" for f in b.active), len(b.fixedFindings))

icon = {"class": "icon-btn"}

# ---------------------------------------------------------------- score
for make in (lambda i: dict(icon), lambda i: {}, lambda i: {"class": "c%s" % "abcdefghij"[i % 10]}):
	scores = [result(page([make(i) for i in range(n)])).score for n in range(0, 40)]
	assert scores == sorted(scores, reverse=True), scores  # fewer issues never give a lower score
b, _c = compare(page([icon] * 3), page([icon] * 2))
assert b.score >= b.previousScore == result(page([icon] * 3)).score
p = page([icon] * 5)
assert session.PageResult(p, rules.runAll(p, {"groupSimilar": False})).score == result(p).score
print("ok score")

# ---------------------------------------------------------------- comparison
b, c = compare(page([icon] * 3), page([icon] * 2))
assert c == (0, 2, 1), c
assert "1 of 3" in b.fixedFindings[0].context
b, c = compare(page([icon] * 75), page([icon] * 3)); assert c == (0, 1, 1) and "72 of 75" in b.fixedFindings[0].context
b, c = compare(page([icon] * 2), page([icon] * 3)); assert c == (0, 1, 0) and "1 of these" in b.active[0].detail
assert compare(page([icon] * 2), page([icon] * 2))[1] == (0, 2, 0)
assert compare(page([{"class": "btn_a1b2"}] * 2), page([{"class": "btn_c3d4"}] * 2))[1] == (0, 2, 0)
assert compare(page([icon]), page([icon], heading="Our products"))[1] == (0, 1, 0)
assert compare(page([{"class": "btn_a1b2"}]), page([{"class": "btn_c3d4"}], heading="Our products"))[1] == (0, 1, 0)
assert compare(page([icon]), page([]))[1] == (0, 0, 1)
assert compare(page([]), page([icon]))[1] == (1, 0, 0)
# a really different element is new, the old one fixed
assert compare(page([{"name": "x", "class": "close"}]), page([{"name": "+", "class": "add"}], heading="Other"))[1] == (1, 0, 1)
# page-level finding whose element changes
a, z = page([]), page([], heading="Other")
a.elements["heading"][0].level = z.elements["heading"][0].level = 2
assert compare(a, z)[1] == (0, 1, 0)
# history written by 1.0.0
r = result(page([icon]))
old = {"date": "2026-12-20T10:00:00", "score": 50, "findings": [
	{"key": f.key, "title": f.title, "severity": f.severity, "wcag": f.wcag, "context": f.context} for f in r.autoFindings]
	+ [{"key": "gone", "title": "Gone"}]}
session.compareWithPrevious(r, old)
assert [f.status for f in r.active] == ["devam"] and len(r.fixedFindings) == 1 and r.previousScore is None
session.compareWithPrevious(r, {"date": "", "score": 100, "findings": []}); assert r.active[0].status == "yeni"
s = session.Session(); s.pages.append(b); report.buildReport(s.pages); report.buildCsv(s.pages)
print("ok comparison")

# ---------------------------------------------------------------- stable class names
for name, want in {"btn_a1b2c": "btn", "Button_root__3xYz9": "Button_root", "Button_root__aBcDe": "Button_root", "css-1q2w3e": "",
		"sc-bdVaJa": "", "jsx-1234567": "", "icon-btn": "icon-btn", "col-md-6": "col-md-6", "card__title": "card__title",
		"card__Title": "card__Title", "icon-24px": "icon-24px", "h-100vh": "h-100vh", "navBar": "navBar", "product-item-fav-button": "product-item-fav-button"}.items():
	assert rules.stableClass(name) == want, (name, rules.stableClass(name))
print("ok classes")

# ---------------------------------------------------------------- ignore list
def ignored(store, p):
	r = result(p); store.apply(r); return [f.ignored for f in r.autoFindings]

path = os.path.join(tmp, "ignore.json")
def fresh(p, index=0):
	if os.path.exists(path): os.remove(path)
	st = session.IgnoreStore(path); r = result(p); st.setIgnored(r.host, r.autoFindings[index], True)
	return session.IgnoreStore(path)

st = fresh(page([{"name": "x", "class": "close_a1b2"}]))
assert ignored(st, page([{"name": "x", "class": "close_z9y8"}], heading="Changed")) == [True]
assert ignored(st, page([{"name": "+", "class": "close_a1b2"}])) == [False]
assert ignored(st, page([{"name": "x", "class": "other"}])) == [False]
st = fresh(page([icon]))
assert ignored(st, page([icon])) == [True]
assert ignored(st, page([icon], heading="Elsewhere")) == [False]  # nameless element in another place: show it
st = fresh(page([{"class": "css-1a2b3c"}])); assert ignored(st, page([{"class": "css-9z8y7x"}])) == [False]
st = fresh(page([icon] * 3)); assert ignored(st, page([icon] * 2)) == [True, True]  # group falls apart
st = fresh(page([icon] * 2)); assert ignored(st, page([icon] * 3)) == [True]  # singles become a group
r = result(page([icon] * 2)); st.apply(r); st.setIgnored(r.host, r.autoFindings[0], False)
assert ignored(session.IgnoreStore(path), page([icon])) == [False] and st.data == {}
# list written by 1.0.0
r = result(page([{"name": "x", "class": "close_a1b2"}]))
json.dump({"x.test": [r.autoFindings[0].key]}, open(path, "w", encoding="utf-8"))
st = session.IgnoreStore(path); assert st.apply(r) is True and r.autoFindings[0].ignored
st.save(); st = session.IgnoreStore(path)
assert st.apply(r) is False and ignored(st, page([{"name": "x", "class": "close_q7w8"}])) == [True]
print("ok ignore")

# ---------------------------------------------------------------- single-page applications
s = session.Session(); ti = object()
A = s.addScan(page([], url="https://x.test/a"), [], ti); B = s.addScan(page([], url="https://x.test/b"), [], ti)
assert s._find(ti=ti, url="https://x.test/b") is B and s._find(ti=ti, url="https://x.test/a") is A
assert s._find(ti=ti, url="https://x.test/c") is None and s._find(ti=ti) is B
assert s._find(ti=ti, url="https://x.test/b#reviews") is B  # link to a section of the same page
assert s.pageFor(ti, "C", "https://x.test/c") not in (A, B)
H = s.addScan(page([], url="https://x.test/#/one"), [], ti); assert s._find(ti=ti, url="https://x.test/#/two") is None
dlg = object(); D = s.addScan(page([], url="https://x.test/b#reviews#dialog"), [], dlg)
assert D is not B and s._find(ti=dlg) is D and s._find(ti=ti, url="https://x.test/b") is B
print("OK compare")
