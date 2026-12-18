"""Recette synthétique des points de clôture P12-12 dans le Workspace."""
import io
import os
from pathlib import Path
from urllib.parse import urljoin

from playwright.sync_api import expect

from test_p10_d3_d4_d5_excel_workspace import classeur, env, importer, page as page_excel, trier
from test_p11_211_d5_d9 import _menu as menu_conditionnel
from test_p12_12_graphique_depuis_tableau_ui import (
    RUBAN, atelier, creer, enregistrer, graphique, onglet, points, preparer, td, trame,
)


def projet(page):
    return page.evaluate("TrameAtelier.courant().getProject()")


def graphiques(p):
    return [e for s in p["slides"] for e in s["elements"] if "tableLink" in e]


def objet(page, eid):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']")


def capture(page, nom, selecteur=None):
    if dossier := os.environ.get("TRAME_P1212_CLOTURE"):
        path = str(Path(dossier) / (nom + ".png"))
        if selecteur:
            page.locator(selecteur).screenshot(path=path, animations="disabled")
        else:
            page.screenshot(path=path, animations="disabled")


def test_c6_tableau_deplace(atelier):
    page, pid = atelier
    page.set_default_timeout(8000)
    preparer(page)
    table_initiale = next(e for e in projet(page)["slides"][0]["elements"] if e["elementId"] == "el-tab")
    if table_initiale["content"]["rows"][0]["rowKey"] == "r0":
        trier(page, "el-tab", "r1", "1re ligne = en-tête")
    trier(page, "el-tab", "r1", "Décroissant")
    td(page, "r3", "c3").click()
    page.keyboard.type("=10+20")
    page.keyboard.press("Enter")
    onglet(page, "Accueil")
    menu = menu_conditionnel(page, "el-tab", "r2", "c3")
    menu.locator("[data-dm-cf-type=threshold]").click()
    menu.locator("[data-dm-cf-action=apply]").click()
    expect(menu).to_have_attribute("data-dm-cf-mode", "manage")
    page.keyboard.press("Escape")
    creer(page)
    premier = graphique(page)
    objet(page, premier["elementId"]).click(position={"x": 10, "y": 10})
    page.keyboard.press("Control+d")
    p = projet(page)
    avant = graphiques(p)
    assert len(avant) == 2
    table = next(e for e in p["slides"][0]["elements"] if e["elementId"] == "el-tab")
    assert table["content"]["rows"][-1]["cells"]["c3"]["formula"]["state"] == "valid"
    assert points(premier, "s2")[-1] == ("ZZ Autre", 30)
    assert any(b.get("seriesId") for b in table["bindings"])
    assert table["style"]["conditionalRules"]
    assert table["content"]["sort"]["auto"]["direction"] == "desc"

    thumbs = page.locator(".dm-workspace-thumbs [data-dm-slide-id]")
    page.locator("[data-ref=btnAddSlide]").click()
    thumbs.nth(1).click(button="right")
    page.get_by_role("menuitem", name="Masquer la slide", exact=True).click()
    assert projet(page)["slides"][1]["hidden"]
    thumbs.nth(0).click()
    td(page, "r1", "c1").click(modifiers=["Alt"])
    page.keyboard.press("Control+x")
    coupe = projet(page)
    assert all(e["elementId"] != table["elementId"] for s in coupe["slides"] for e in s["elements"])
    assert all(g["tableLink"]["status"]["state"] == "broken" for g in graphiques(coupe))
    assert all(not s["cachedPoints"] for g in graphiques(coupe) for s in g["content"]["series"])

    thumbs.nth(1).click()
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+v")
    expect(page.locator(".dm-workspace-slide table").first).to_be_visible()
    apres = projet(page)
    source_ids = [e["elementId"] for e in apres["slides"][1]["elements"] if e["kind"] == "table"]
    print("C6 identité initiale et destination", table["elementId"], source_ids)
    if os.environ.get("TRAME_P1212_V293"):
        assert source_ids != [table["elementId"]]
        assert all(g["tableLink"]["status"]["state"] == "broken" for g in graphiques(apres))
        capture(page, "C6-V293")
        return
    assert source_ids == [table["elementId"]]
    moved = next(e for e in apres["slides"][1]["elements"] if e["elementId"] == table["elementId"])
    for champ in ("content", "bindings", "style"):
        assert moved[champ] == table[champ], champ
    assert graphiques(apres) == avant
    capture(page, "C6-tableau-sur-slide-masquee")

    page.keyboard.press("Control+z")
    annule = projet(page)
    assert not annule["slides"][1]["elements"]
    assert graphiques(annule) == graphiques(coupe)
    page.keyboard.press("Control+y")
    assert projet(page)["slides"] == apres["slides"]
    for _ in range(2):
        page.keyboard.press("Control+v")
        page.wait_for_timeout(200)
    p = projet(page)
    ids = [e["elementId"] for e in p["slides"][1]["elements"]]
    assert len(ids) == len(set(ids)) == 3 and table["elementId"] in ids
    assert graphiques(p) == avant
    page.evaluate('TrameAtelier.courant().selectElement("el-tab")')
    objet(page, "el-tab").focus()
    page.keyboard.press("Control+c")
    page.keyboard.press("Control+v")
    page.wait_for_timeout(250)
    p = projet(page)
    ids = [e["elementId"] for e in p["slides"][1]["elements"]]
    assert len(ids) == len(set(ids)) == 4 and table["elementId"] in ids
    assert graphiques(p) == avant
    enregistrer(page)
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    assert projet(page)["slides"] == p["slides"]
    response = page.request.post(urljoin(page.url, f"/api/projets/{pid}/export.pptx"), data={
        "revision": projet(page)["trame"]["revision"], "confirmations": ["origine-indisponible"],
    })
    assert response.ok, response.text()
    from pptx import Presentation
    pptx = Presentation(io.BytesIO(response.body()))
    values = [
        [list(s.values) for s in shape.chart.series]
        for slide in pptx.slides for shape in slide.shapes if shape.has_chart
    ]
    assert values.count([[4.2, 1.1, None], [10, 20, 30]]) == 2, values
    if dossier := os.environ.get("TRAME_P1212_CLOTURE"):
        (Path(dossier) / "C6-apres-deplacement.pptx").write_bytes(response.body())


def test_c7_apercu_sur_fond_blanc(atelier):
    page, _ = atelier
    page.set_default_timeout(8000)
    preparer(page)
    creer(page)
    eid = graphique(page)["elementId"]
    avant = projet(page)
    objet(page, eid).click(position={"x": 10, "y": 10})
    onglet(page, "Création de graphique")
    for theme in ("light", "dark"):
        page.evaluate("theme => document.documentElement.setAttribute('data-theme', theme)", theme)
        page.locator(RUBAN).get_by_role("button", name="Modifier la source", exact=True).click()
        page.locator(".dm-tcd-preview svg").wait_for()
        suffixe = "V293" if os.environ.get("TRAME_P1212_V293") else "corrige"
        capture(page, f"C7-{suffixe}-{theme}", ".dm-tcd")
        couleurs = page.locator(".dm-tcd-preview").evaluate("""e => Object.fromEntries(
            ['title','desc','label','legend'].map(n => [n, getComputedStyle(
                e.querySelector('.dm-workspace-chart__'+n)).fill]))""")
        print(suffixe, theme, couleurs)
        if not os.environ.get("TRAME_P1212_V293") or theme == "light":
            assert couleurs == {"title": "rgb(23, 19, 31)", "desc": "rgb(69, 64, 79)",
                                "label": "rgb(69, 64, 79)", "legend": "rgb(69, 64, 79)"}
        page.locator(".dm-tcd-foot .dm-ui-btn:not(.dm-ui-btn--primary)").click()
        page.wait_for_selector(".dm-tcd", state="detached")
    assert projet(page) == avant
    if not os.environ.get("TRAME_P1212_V293"):
        page.locator(".dm-workspace-thumbs [data-dm-slide-id]").first.click()
        page.keyboard.press("Control+d")
        expect(page.locator(".dm-workspace-thumbs [data-dm-slide-id]")).to_have_count(2)
        p = projet(page)
        assert len(p["slides"]) == 2
        copie = p["slides"][1]
        source = next(e for e in copie["elements"] if e["kind"] == "table")
        graph = next(e for e in copie["elements"] if "tableLink" in e)
        assert source["elementId"] != "el-tab"
        assert graph["tableLink"]["tableElementId"] == source["elementId"]
        assert points(graph, "s2") == points(graphiques(avant)[0], "s2")
        assert graphiques(p)[0] == graphiques(avant)[0]


def test_c6_tableau_excel_conserve_son_automatisation(page_excel, env):
    page = page_excel
    page.set_default_timeout(8000)
    fichier = env["racine"] / "P1212-C6.xlsx"
    classeur(fichier, [("Alpha", 0.02), ("Beta", 0.07), ("Gamma", 0.05)])
    _, eid = importer(page, env, fichier.name, "P1212-C6")
    source = next(e for e in projet(page)["slides"][0]["elements"] if e["elementId"] == eid)
    ligne = dict(source["excelLink"]["keys"]["rows"])["Alpha"]
    cellule = f"td[data-dm-row='{ligne}'][data-dm-col='c2']"
    objet(page, eid).locator(cellule).click()
    onglet(page, "Insertion")
    page.locator(RUBAN).get_by_role("button", name="Depuis un tableau", exact=True).click()
    page.locator(".dm-tcd-foot .dm-ui-btn--primary").click()
    page.wait_for_selector(".dm-tcd", state="detached")
    # Libérer les cellules du tableau que recouvre le graphique à sa création.
    page.keyboard.press("Control+x")
    assert graphique(page) is None
    page.locator("[data-ref=btnAddSlide]").click()
    thumbs = page.locator(".dm-workspace-thumbs [data-dm-slide-id]")
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+v")
    page.wait_for_function("TrameAtelier.courant().getProject().slides[1].elements.some(e => e.tableLink)")
    avant = graphique(page)
    thumbs.nth(0).click()
    objet(page, eid).locator("td").first.click(modifiers=["Alt"])
    assert page.evaluate("TrameAtelier.courant().getSelection().elementId") == eid
    page.keyboard.press("Control+x")
    assert graphique(page)["tableLink"]["status"]["state"] == "broken", page.locator(".dm-workspace-toast").all_text_contents()
    thumbs.nth(1).click()
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+v")
    expect(objet(page, eid)).to_be_visible(timeout=8000)
    deplace = next(e for e in projet(page)["slides"][1]["elements"] if e["elementId"] == eid)
    assert deplace["excelLink"] == source["excelLink"]
    assert deplace["content"] == source["content"]
    assert graphique(page) == avant
    print("C6 Excel : automationId, cellules et graphique conservés.")
    capture(page, "C6-Excel-deplace")
