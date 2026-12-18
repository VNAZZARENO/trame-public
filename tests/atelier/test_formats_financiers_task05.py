"""TASK 05 : huit scénarios financiers ciblés ; valeurs et bindings restent strictement identiques."""
import pytest

from test_panneau_donnees import trame  # noqa: F401 — serveur et faux DataLoader isolés
from test_personnalisation import annuler
from test_task07_avance import atelier, el_serveur, td  # noqa: F401
from test_tableaux_dimensions_bordures import enregistrer
from test_tableaux_excel import onglet
from test_collage_formats_task03 import coller_dans, dernier_message

RIBBON = ".dm-workspace-ribbon"


@pytest.fixture
def table_page(navigateur, adresse):
    context = navigateur.new_context(viewport={"width": 1600, "height": 950})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{adresse}/tests/contrat_poc2/page_workspace.html")
    page.evaluate("""() => {
      window.fresh = () => DeckMaker.workspace.tableStructure.create(3,3).element;
      window.render = e => {
        const before=JSON.stringify(e),host=document.createElement('div');
        DeckMaker.workspace.tables.render(host,e);
        if(JSON.stringify(e)!==before) throw Error('Le rendu a modifié les valeurs');
        return [...host.querySelectorAll('tbody tr')].map(tr=>[...tr.cells].map(td=>({text:td.textContent,title:td.title})));
      };
      window.format = (e, cols, patch) => {
        const before=JSON.stringify(e),r=DeckMaker.workspace.ops07.setColumnsFormat(e,cols,patch);
        if(!r.ok) throw Error(r.message);
        if(JSON.stringify(e)!==before) throw Error('Mutation du tableau source');
        const after=DeckMaker.utils.clone(e);after.style.columnStyles=r.value;
        if(JSON.stringify(after.content)!==JSON.stringify(e.content) || JSON.stringify(after.bindings)!==JSON.stringify(e.bindings)) throw Error('Donnée altérée');
        const p=DeckMaker.utils.createBlankProject();p.slides[0].elements=[after];
        const v=DeckMaker.utils.validateProject(p);if(!v.ok) throw Error(JSON.stringify(v.errors));
        return after;
      };
      window.mountTable = e => {const p=DeckMaker.utils.createBlankProject();p.slides[0].elements=[e];monter(p,true);return p;};
    }""")
    yield page
    context.close()
    assert not errors, errors


def select_format(page, row, col, kind):
    td(page, row, col).click()
    onglet(page, "Accueil")
    page.locator(f"{RIBBON} select[aria-label='Format de nombre']").select_option(kind)


def test_01_nombre_fr_decimales_signes_zero_et_absents(table_page):
    result = table_page.evaluate("""() => {
      let e=fresh();[1234567.89,-1234.5,0].forEach((v,i)=>e.content.rows[i].cells.c1.value=v);
      e.content.rows[0].cells.c2.value=null;e.content.rows[1].cells.c2.value='texte';e.content.rows[2].cells.c2.value='';
      const out=[];for(const decimals of [0,2,6]) {const a=format(e,['c1','c2'],{kind:'number',decimals});out.push({decimals,display:render(a),content:a.content,bindings:a.bindings});}
      return {before:e,out};
    }""")
    assert [[r[0]["text"] for r in item["display"]] for item in result["out"]] == [
        ["1\u202f234\u202f568", "-1\u202f235", "0"],
        ["1\u202f234\u202f567,89", "-1\u202f234,50", "0,00"],
        ["1\u202f234\u202f567,890000", "-1\u202f234,500000", "0,000000"],
    ]
    for item in result["out"]:
        assert [r[1]["text"] for r in item["display"]] == ["Non renseigné", "texte", ""]
        assert item["content"] == result["before"]["content"]
        assert item["bindings"] == result["before"]["bindings"]


def test_02_pourcentage_en_points_sans_facteur(table_page):
    r = table_page.evaluate("""() => {
      let e=fresh();[12.5,-0.125,0].forEach((v,i)=>e.content.rows[i].cells.c1.value=v);
      const a=format(e,['c1'],{kind:'percent',decimals:3});return {before:e,after:a,display:render(a)};
    }""")
    assert [row[0]["text"] for row in r["display"]] == ["12,500\u202f%", "-0,125\u202f%", "0,000\u202f%"]
    assert r["before"]["content"] == r["after"]["content"]
    assert r["before"]["bindings"] == r["after"]["bindings"]


def test_03_points_de_base_bruts_sans_facteur(table_page):
    r = table_page.evaluate("""() => {
      let e=fresh();[125,-12.5,0.0125].forEach((v,i)=>e.content.rows[i].cells.c1.value=v);
      const a=format(e,['c1'],{kind:'bps',decimals:4});return {before:e,after:a,display:render(a)};
    }""")
    assert [row[0]["text"] for row in r["display"]] == ["125,0000\u202fpb", "-12,5000\u202fpb", "0,0125\u202fpb"]
    assert r["before"]["content"] == r["after"]["content"]
    assert r["before"]["bindings"] == r["after"]["bindings"]


def test_04_devise_eur_par_defaut_et_sans_conversion_fx(table_page):
    r = table_page.evaluate("""() => {
      let e=fresh();[1234.5,-1234.5,0].forEach((v,i)=>e.content.rows[i].cells.c1.value=v);
      const empty=format(e,['c1'],{kind:'currency',decimals:2});
      const eur=format(empty,['c1'],{currency:'EUR'}),usd=format(eur,['c1'],{currency:'USD'}),chf=format(usd,['c1'],{currency:'CHF'});
      const cleared=format(chf,['c1'],{currency:null});
      return {before:e,empty,eur,usd,chf,cleared,display:{empty:render(empty),eur:render(eur),usd:render(usd),chf:render(chf)}};
    }""")
    assert r["empty"]["style"]["columnStyles"]["c1"]["format"]["currency"] == "EUR", "EUR par défaut (décision)"
    assert r["cleared"]["style"]["columnStyles"]["c1"]["format"]["currency"] is None, "null explicite conservé"
    assert [row[0]["text"] for row in r["display"]["empty"]] == ["1\u202f234,50\u00a0€", "-1\u202f234,50\u00a0€", "0,00\u00a0€"]
    assert [row[0]["text"] for row in r["display"]["eur"]] == ["1\u202f234,50\u00a0€", "-1\u202f234,50\u00a0€", "0,00\u00a0€"]
    assert [row[0]["text"] for row in r["display"]["usd"]] == ["1\u202f234,50\u00a0$US", "-1\u202f234,50\u00a0$US", "0,00\u00a0$US"]
    assert "CHF" in r["display"]["chf"][0][0]["text"]
    for name in ["empty", "eur", "usd", "chf", "cleared"]:
        assert r[name]["content"] == r["before"]["content"]
        assert r[name]["bindings"] == r["before"]["bindings"]


def test_05_date_reelle_aucune_conversion_de_nombre_ou_de_texte(table_page):
    values = ["2024-02-29", "2023-02-29", "2026-02-31", "2026-13-01", "2026-00-10", "2026-10-00",
              "texte", "1234", 1234.5, 0, -12.5, None, "", "2026-10-25T23:30:00Z"]
    r = table_page.evaluate("""values => values.map(v => {
      let e=fresh();e.content.rows[0].cells.c1.value=v;
      const a=format(e,['c1'],{kind:'date'});return {raw:a.content.rows[0].cells.c1.value,...render(a)[0][0]};
    })""", values)
    assert r[0]["text"] == "29/02/2024"
    assert r[-1]["text"] == "26/10/2026", "horodatage ISO affiché en Europe/Paris"
    for value, item in zip(values, r):
        assert item["raw"] == value and type(item["raw"]) is type(value)
    for i in range(1, 11):
        assert r[i]["text"] == str(values[i])
        assert "Date non valide" in r[i]["title"]
    assert r[11]["text"] == "Non renseigné" and r[12]["text"] == ""


def test_06_cellule_dataloader_formatable_sans_alteration(atelier):
    page, pid = atelier
    before = el_serveur(page, pid, "el-tab")
    for kind in ["number", "percent", "bps", "currency", "date"]:
        select_format(page, "r1", "c2", kind)
        if kind == "currency":
            page.locator(f"{RIBBON} select[aria-label='Devise']").select_option("USD")
        enregistrer(page)
        after = el_serveur(page, pid, "el-tab")
        assert after["content"] == before["content"] and after["bindings"] == before["bindings"]
        assert td(page, "r1", "c2").get_attribute("data-dm-binding-id") == "b-r1-c2"
    assert td(page, "r1", "c2").inner_text() == "4.2"
    assert "Date non valide" in td(page, "r1", "c2").get_attribute("title")


def test_07_ruban_mixte_acces_pourcentage_et_historique(table_page):
    page = table_page
    before = page.evaluate("""() => {
      let e=fresh();e.elementId='el-tab';
      e=format(e,['c1'],{kind:'percent',decimals:1});e=format(e,['c2'],{kind:'number',decimals:2});
      e.content.rows[0].cells.c1.value=12.5;e.content.rows[0].cells.c2.value=125;
      mountTable(e);return __ws.getProject().slides[0].elements[0];
    }""")
    td(page, "r1", "c1").click()
    onglet(page, "Accueil")
    fmt = page.locator(f"{RIBBON} select[aria-label='Format de nombre']")
    quick = page.locator(RIBBON).get_by_role("button", name="Format pourcentage", exact=True)
    assert fmt.input_value() == "percent" and quick.get_attribute("aria-pressed") == "true"
    td(page, "r1", "c2").click(modifiers=["Shift"])
    assert fmt.input_value() == "" and "plusieurs formats" in fmt.get_attribute("title")
    assert quick.get_attribute("aria-pressed") == "mixed"
    currency = page.locator(f"{RIBBON} select[aria-label='Devise']")
    assert currency.is_disabled() and "Choisissez" in currency.get_attribute("title")
    quick.click()
    assert fmt.input_value() == "percent" and quick.get_attribute("aria-pressed") == "true"
    after = page.evaluate("() => __ws.getProject().slides[0].elements[0]")
    assert after["content"] == before["content"] and after["bindings"] == before["bindings"]
    assert after["style"]["columnStyles"]["c3"] == before["style"]["columnStyles"]["c3"]
    annuler(page)
    assert page.evaluate("() => __ws.getProject().slides[0].elements[0]") == before
    annuler(page, "Control+y")
    assert page.evaluate("() => __ws.getProject().slides[0].elements[0]") == after
    td(page, "r1", "c1").click()
    td(page, "r1", "c2").click(modifiers=["Shift"])
    fmt.select_option("currency")
    assert not currency.is_disabled() and currency.input_value() == "EUR", "EUR par défaut"
    currency.select_option("EUR")
    td(page, "r1", "c2").click()
    currency.select_option("USD")
    td(page, "r1", "c1").click()
    td(page, "r1", "c2").click(modifiers=["Shift"])
    assert currency.input_value() == "" and "plusieurs devises" in currency.get_attribute("title")
    # Un code existant hors de la liste courte reste lisible dans le ruban.
    page.evaluate("""() => {__ws.destroy();let e=fresh();e.elementId='el-tab';e=format(e,['c1'],{kind:'currency',currency:'CAD'});mountTable(e);}""")
    td(page, "r1", "c1").click()
    onglet(page, "Accueil")
    assert page.locator(f"{RIBBON} select[aria-label='Devise']").input_value() == "CAD"


def test_08_persistance_json_exact_saisie_task03_et_dates(atelier):
    page, pid = atelier
    original = el_serveur(page, pid, "el-tab")
    for col, kind in [("c1", "date"), ("c2", "percent"), ("c3", "currency")]:
        select_format(page, "r2", col, kind)
    page.locator(f"{RIBBON} select[aria-label='Devise']").select_option("EUR")
    coller_dans(page, "r2", "c1", "29/02/2024")
    coller_dans(page, "r2", "c2", "12,5 %")
    coller_dans(page, "r2", "c3", "1 234,50 €")
    enregistrer(page)
    saved = el_serveur(page, pid, "el-tab")
    assert saved["content"]["rows"][2]["cells"]["c1"]["value"] == "2024-02-29"
    assert saved["content"]["rows"][2]["cells"]["c2"]["value"] == 12.5
    assert saved["content"]["rows"][2]["cells"]["c3"]["value"] == 1234.5
    assert saved["bindings"] == original["bindings"]
    assert saved["content"]["rows"][1] == original["content"]["rows"][1]
    coller_dans(page, "r3", "c3", "99 EUR")                                   # P11-17 : unité d'un autre format → Texte, valeur brute gardée (jamais 99)
    enregistrer(page)
    saved = el_serveur(page, pid, "el-tab")
    assert next(r for r in saved["content"]["rows"] if r["rowKey"] == "r3")["cells"]["c3"]["value"] == "99 EUR"
    coller_dans(page, "r2", "c1", "31/02/2026")
    assert "date attendue" in dernier_message(page)
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab") == saved
    page.reload()
    td(page, "r2", "c1").wait_for()
    assert el_serveur(page, pid, "el-tab") == saved
    assert td(page, "r2", "c1").inner_text() == "29/02/2024"
    assert td(page, "r2", "c3").inner_text() == "1\u202f234,50\u00a0€", "D2 : 2 décimales en Devise depuis Texte, montant brut inchangé"
    select_format(page, "r2", "c2", "bps")
    enregistrer(page)
    final = el_serveur(page, pid, "el-tab")
    assert final["content"] == saved["content"] and final["bindings"] == saved["bindings"]
    page.reload()
    td(page, "r2", "c2").wait_for()
    assert el_serveur(page, pid, "el-tab") == final
    assert td(page, "r2", "c2").inner_text() == "12,5\u202fpb", "D2 : précision du % (1) conservée en pb, sans facteur"
