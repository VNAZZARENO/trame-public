"""TASK 06 : deux tests uniquement, données synthétiques et serveur temporaire."""
import copy

import pytest

from test_panneau_donnees import trame  # noqa: F401
from test_personnalisation import annuler
from test_task07_avance import CREER, elements_de_test, el_serveur, td
from test_tableaux_dimensions_bordures import enregistrer
from test_tableaux_excel import onglet

RIBBON = ".dm-workspace-ribbon"


def button(page, increase=True):
    return page.locator(RIBBON).get_by_role(
        "button", name="Ajouter une décimale" if increase else "Réduire les décimales", exact=True
    )


def colonnes(page, premiere, derniere=None):
    """Précision de COLONNE (contrat v1.5) : colonnes entières sélectionnées, de l'en-tête à la dernière ligne ;
    une cellule seule ne change que son propre format (test_formatage_individuel.py)."""
    page.locator(f"[data-dm-element-id='el-tab'] tbody tr:first-child td[data-dm-col='{premiere}']").click()
    td(page, "r3", derniere or premiere).click(modifiers=["Shift"])


def precision_only(before, after, changes):
    expected = copy.deepcopy(before)
    for col, decimals in changes.items():
        expected["style"]["columnStyles"][col]["format"]["decimals"] = decimals
    assert after == expected, "Seul format.decimals des colonnes visées doit changer"


@pytest.fixture
def decimal_page(navigateur, adresse):
    context = navigateur.new_context(viewport={"width": 1600, "height": 950})
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(f"{adresse}/tests/contrat_poc2/page_workspace.html")
    page.evaluate("""() => {
      const U=DeckMaker.utils,e=DeckMaker.workspace.tableStructure.create(3,4).element;
      e.elementId='el-tab';e.layout={x:0.05,y:0.1,width:0.85,height:0.4,rotation:0};
      ['number','percent','bps','currency'].forEach((kind,i)=>{
        const key='c'+(i+1);e.style.columnStyles[key].format={kind,decimals:3,currency:kind==='currency'?'EUR':null};
        [1234.567,12.5,125,1234.567].forEach((v,j)=>e.content.rows[j%3].cells[key].value=v);
      });
      e.content.rows[0].cells.c1.value=1234.567;
      e.content.rows[0].cells.c2.value=12.5;e.content.rows[0].cells.c3.value=125;
      const p=U.createBlankProject();p.slides[0].elements=[e];monter(p,true);
    }""")
    yield page
    context.close()
    assert not errors, errors


def test_01_fonctionnement_numerique_et_bornes(decimal_page):
    page = decimal_page
    read = lambda: page.evaluate("() => __ws.getProject().slides[0].elements[0]")
    before = read()
    colonnes(page, "c1")
    onglet(page, "Accueil")
    assert td(page, "r1", "c1").inner_text() == "1\u202f234,567"
    for decimals, display in [(2, "1\u202f234,57"), (1, "1\u202f234,6"), (0, "1\u202f235")]:
        button(page, False).click()
        precision_only(before, read(), {"c1": decimals})
        assert td(page, "r1", "c1").inner_text() == display
    assert button(page, False).is_disabled(), "Diminuer doit être désactivé à zéro"
    button(page).click()
    assert td(page, "r1", "c1").inner_text() == "1\u202f234,6"
    for _ in range(5):
        button(page).click()
    precision_only(before, read(), {"c1": 6})
    assert button(page).is_disabled(), "Augmenter doit être désactivé à six"
    button(page, False).click()
    assert not button(page).is_disabled()
    precision_only(before, read(), {"c1": 5})

    for col, display in [("c2", "12,5000\u202f%"), ("c3", "125,0000\u202fpb"), ("c4", "1\u202f234,5670\u00a0€")]:
        colonnes(page, col)
        snapshot = read()
        button(page).click()
        precision_only(snapshot, read(), {col: 4})
        assert td(page, "r1", col).inner_text() == display
        button(page, False).click()
        assert read() == snapshot

    # Au plafond pour une colonne seulement : l'autre colonne doit encore avancer.
    colonnes(page, "c1")
    button(page).click()  # c1 : 5 -> 6
    colonnes(page, "c1", "c2")
    snapshot = read()
    assert not button(page).is_disabled()
    button(page).click()
    precision_only(snapshot, read(), {"c2": 4})
    # L'opération réutilisable protège aussi d'un doublon et d'un dépassement hors UI.
    r = page.evaluate("""() => {
      const e=__ws.getProject().slides[0].elements[0],before=JSON.stringify(e),O=DeckMaker.workspace.ops07;
      const duplicate=O.setColumnsFormat(e,['c3','c3'],{decimalsDelta:1});
      return {same:before===JSON.stringify(e),duplicate,upper:O.setColumnsFormat(e,['c1'],{decimalsDelta:1})};
    }""")
    assert r["same"] and r["duplicate"]["value"]["c3"]["format"]["decimals"] == 4
    assert not r["upper"]["ok"]


def test_02_integrite_selections_historique_et_persistance(navigateur, trame):
    context = navigateur.new_context(viewport={"width": 1600, "height": 950})
    context.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.goto(f"{trame}/donnees")
        page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        e = elements_de_test()[0]
        e["layout"].update(width=0.85, height=0.4)
        e["content"]["columns"].append({"columnKey": "c4", "header": "Devise"})
        for i, row in enumerate(e["content"]["rows"]):
            row["cells"]["c3"]["value"] = "2026-10-26"
            row["cells"]["c4"] = {"value": [1234.567, None, -12.5][i], "bindingId": None}
        for col, kind, decimals in [("c1", "text", 4), ("c2", "number", 2), ("c3", "date", 3), ("c4", "currency", 4)]:
            e["style"]["columnStyles"][col] = {"align": "left", "widthRatio": None,
                "format": {"kind": kind, "decimals": decimals, "currency": "USD" if col == "c4" else None}}
        pid = page.evaluate(CREER, [e])
        page.goto(f"{trame}/projets/{pid}")
        td(page, "r1", "c2").wait_for()
        before = el_serveur(page, pid, "el-tab")
        for col in ["c1", "c3"]:
            td(page, "r1", col).click()
            onglet(page, "Accueil")
            assert button(page).is_disabled() and button(page, False).is_disabled()
            assert "Texte" in button(page).get_attribute("title") and "Date" in button(page).get_attribute("title")

        # Une colonne entière avec une cellule liée : la colonne change, contenu et liaison restent identiques.
        colonnes(page, "c2")
        button(page).click()
        enregistrer(page)
        single = el_serveur(page, pid, "el-tab")
        precision_only(before, single, {"c2": 3})
        assert td(page, "r1", "c2").get_attribute("data-dm-binding-id") == "b-r1-c2"

        # Trois lignes, quatre colonnes : UNE augmentation par colonne compatible seulement.
        colonnes(page, "c1", "c4")
        title = button(page).get_attribute("title")
        assert "colonne" in title and "Texte" in title and "Date" in title
        button(page).click()
        assert "Texte et Date" in page.locator(".dm-workspace-toast__msg").last.inner_text()
        enregistrer(page)
        mixed = el_serveur(page, pid, "el-tab")
        precision_only(single, mixed, {"c2": 4, "c4": 5})
        annuler(page)
        enregistrer(page)
        assert el_serveur(page, pid, "el-tab") == single
        annuler(page, "Control+y")
        enregistrer(page)
        assert el_serveur(page, pid, "el-tab") == mixed

        # Toute la colonne : un seul décrément.
        colonnes(page, "c2")
        button(page, False).click()
        enregistrer(page)
        final = el_serveur(page, pid, "el-tab")
        precision_only(mixed, final, {"c2": 3})
        # Une opération directe sur Texte/Date seulement doit être refusée, sans résultat à appliquer.
        rejected = page.evaluate("""e => {
          const before=JSON.stringify(e),r=DeckMaker.workspace.ops07.setColumnsFormat(e,['c1','c3'],{decimalsDelta:1});
          return {same:JSON.stringify(e)===before,r};
        }""", final)
        assert rejected["same"] and not rejected["r"]["ok"]
        page.reload()
        td(page, "r1", "c2").wait_for()
        assert el_serveur(page, pid, "el-tab") == final
        assert td(page, "r1", "c2").inner_text() == "4,200"
        assert td(page, "r1", "c3").inner_text() == "26/10/2026"
        assert final["content"] == before["content"] and final["bindings"] == before["bindings"]
    finally:
        context.close()
    assert not errors, errors
