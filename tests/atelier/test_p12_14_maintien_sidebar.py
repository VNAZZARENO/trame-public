"""P12-14 : maintien du panneau, véritable Workspace, données synthétiques uniquement."""
import os
import tempfile
from pathlib import Path

from playwright.sync_api import expect

from test_phase5_sidebar_donnees import (  # noqa: F401
    trame, ouvrir, sidebar, ouvrir_sidebar_clic_droit, enregistrer_et_lire, tableau, cellule, relier,
)
from test_p10_26_sidebar_dates import lier_niveau, valider, resultat

PREUVES = Path(os.environ.get("P12_14_PREUVES", str(Path(tempfile.gettempdir()) / "trame-p12-14-preuves")))


def ouvert(page):
    expect(page.locator(".dm-workspace-main--panel")).to_have_count(1)
    expect(page.locator(".dm-workspace-panel")).to_be_visible()


def fond(page):
    page.locator(".dm-workspace-slide").click(position={"x": 5, "y": 5})


def sauvegarde(page, pid):
    return enregistrer_et_lire(page, pid)


def test_navigation_et_brouillon_sans_ecriture(ouvrir):
    page, pid, ids = ouvrir([{"nom": "A", "lignes": 2, "colonnes": 2}])
    avant = tableau(sauvegarde(page, pid), ids[0])
    ouvrir_sidebar_clic_droit(page, ids[0])
    lier_niveau(page, "L1C1", "ZZF01 XX")
    valeur = resultat(page)
    fond(page)
    ouvert(page)  # discriminant : V246 ferme explicitement le panneau ici
    expect(sidebar(page)).to_have_attribute("data-step", "dates")
    assert resultat(page) == valeur
    zoom = page.get_by_label("Niveau de zoom de la slide")
    zoom.select_option("2")
    canvas = page.locator('.dm-workspace-canvas')
    box = canvas.bounding_box()
    page.mouse.move(box['x'] + 100, box['y'] + 100)
    scroll = canvas.evaluate('(n) => n.scrollTop')
    page.mouse.wheel(0, 250)
    page.wait_for_function("old => document.querySelector('.dm-workspace-canvas').scrollTop !== old", arg=scroll)
    ouvert(page)
    page.keyboard.down("Control")
    page.mouse.wheel(0, -180)
    page.keyboard.up("Control")
    expect(zoom).not_to_have_value("2")
    ouvert(page)
    for onglet in ("view", "insert", "home"):
        page.locator(f".dm-workspace-tab[data-tab='{onglet}']").click()
        ouvert(page)
    page.keyboard.press("Escape")
    ouvert(page)
    expect(sidebar(page)).to_have_attribute("data-step", "dates")
    assert tableau(sauvegarde(page, pid), ids[0]) == avant
    PREUVES.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(PREUVES / "01_brouillon_navigation.png"))
    sidebar(page).locator("[data-act=close]").click()
    expect(page.locator(".dm-workspace-main--panel")).to_have_count(0)
    ouvrir_sidebar_clic_droit(page, ids[0])
    expect(sidebar(page)).to_have_attribute("data-step", "grid")
    ouvert(page)


def test_changement_cible_slide_suppression_et_asynchrone(ouvrir):
    page, pid, ids = ouvrir([{"nom": "A", "lignes": 2, "colonnes": 2},
                            {"nom": "B", "lignes": 2, "colonnes": 2}])
    avant = sauvegarde(page, pid)
    ouvrir_sidebar_clic_droit(page, ids[0])
    lier_niveau(page, "L1C1", "ZZF01 XX")
    page.locator(f".dm-workspace-slide [data-dm-element-id='{ids[1]}'] td").first.click()
    ouvert(page)
    expect(sidebar(page)).to_have_attribute("data-step", "grid")
    expect(sidebar(page).locator(".dm-tdp-title")).to_have_value("B")
    assert tableau(sauvegarde(page, pid), ids[0]) == tableau(avant, ids[0])
    assert tableau(sauvegarde(page, pid), ids[1]) == tableau(avant, ids[1])
    # La réponse lente du faux DataLoader arrive après le changement de slide.
    ouvrir_sidebar_clic_droit(page, ids[0])
    cellule(page, "L1C1").click()
    with page.expect_response(lambda r: "ZZLENT" in r.url) as lente:
        relier(page, "ZZLENT XX")
        expect(sidebar(page).locator("[data-act=apply]")).to_be_disabled()
        page.locator("[data-ref=btnAddSlide]").click()
    assert lente.value.ok
    ouvert(page)
    expect(page.locator(".dm-tdp")).to_have_count(0)
    expect(page.locator(".dm-workspace-panel")).to_contain_text("Aucun élément sélectionné")
    page.screenshot(path=str(PREUVES / "02_changement_slide.png"))
    page.locator(".dm-workspace-thumbs [data-dm-slide-id]").first.click()
    page.locator(f".dm-workspace-slide [data-dm-element-id='{ids[0]}'] td").first.click()
    ouvert(page)
    page.get_by_role("button", name="Supprimer", exact=True).click()
    ouvert(page)
    expect(page.locator(".dm-tdp")).to_have_count(0)
    assert tableau(sauvegarde(page, pid), ids[1]) == tableau(avant, ids[1])
    page.locator("[data-ref=btnPanelClose]").click()  # croix existante du panneau neutre
    expect(page.locator(".dm-workspace-main--panel")).to_have_count(0)
    ouvrir_sidebar_clic_droit(page, ids[1])
    ouvert(page)


def test_validation_explicite_apres_deselection(ouvrir):
    page, pid, ids = ouvrir([{"nom": "A", "lignes": 2, "colonnes": 2},
                            {"nom": "B", "lignes": 2, "colonnes": 2}])
    avant = tableau(sauvegarde(page, pid), ids[1])
    ouvrir_sidebar_clic_droit(page, ids[0])
    lier_niveau(page, "L1C1", "ZZF01 XX")
    fond(page)
    ouvert(page)
    valider(page)
    lu = sauvegarde(page, pid)
    assert tableau(lu, ids[0])["content"]["rows"][0]["cells"]["c1"]["value"] == 108.26  # niveau J-5
    assert len(tableau(lu, ids[0])["bindings"]) == 1
    assert tableau(lu, ids[1]) == avant
    page.reload()
    ouvrir_sidebar_clic_droit(page, ids[0])
    fond(page)
    assert tableau(sauvegarde(page, pid), ids[0]) == tableau(lu, ids[0])


def test_objets_non_automatisables_et_modification_workspace(ouvrir):
    page, pid, ids = ouvrir([{"nom": "A", "lignes": 2, "colonnes": 2}])
    autres = page.evaluate("""async pid => {
      const p = await (await fetch('api/projets/' + pid)).json();
      const objets = ['shape', 'text', 'image'].map((kind, i) => {
        const e = DeckMaker.utils.createElement(kind);
        e.layout = {x: 0.6, y: 0.1 + i * 0.25, width: 0.2, height: 0.15, rotation: 0};
        p.slides[0].elements.push(e); return e;
      });
      const r = await fetch('api/projets/' + pid, {method: 'PUT', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({projet:p, auteur:'Test', base:p.trame.revision})});
      if (!r.ok) throw Error(await r.text());
      return objets.map(e => e.elementId);
    }""", pid)
    page.reload()
    avant = tableau(sauvegarde(page, pid), ids[0])
    for eid in autres:
        ouvrir_sidebar_clic_droit(page, ids[0])
        lier_niveau(page, "L1C1", "ZZF01 XX")
        page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']").click(position={"x": 3, "y": 3})
        ouvert(page)
        expect(page.locator(".dm-tdp")).to_have_count(0)
        expect(page.locator(".dm-workspace-panel")).to_contain_text("Aucun élément sélectionné")
        page.locator(f".dm-workspace-slide [data-dm-element-id='{ids[0]}'] td").first.click()
        expect(sidebar(page)).to_have_attribute("data-step", "grid")
    assert tableau(sauvegarde(page, pid), ids[0]) == avant
    ouvrir_sidebar_clic_droit(page, ids[0])
    lier_niveau(page, "L1C1", "ZZF01 XX")
    # Poignée native du tableau : déplacement réel, puis renommage dans le panneau.
    cible = page.locator(f".dm-workspace-slide [data-dm-element-id='{ids[0]}']")
    box = cible.locator('.dm-workspace-handle--move').bounding_box()
    x, y = box['x'] + box['width'] / 2, box['y'] + box['height'] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 25, y + 15, steps=4)
    page.mouse.up()
    ouvert(page)
    expect(sidebar(page)).to_have_attribute("data-step", "dates")
    titre = sidebar(page).locator(".dm-tdp-title")
    titre.fill("A renommé")
    titre.press("Tab")
    ouvert(page)
    apres = tableau(sauvegarde(page, pid), ids[0])
    assert apres['layout'] != avant['layout']
    assert apres['name'] == 'A renommé'
    assert apres['content'] == avant['content'] and apres['bindings'] == avant['bindings']
    page.screenshot(path=str(PREUVES / '03_deplacement_modification.png'))


def test_modification_financiere_invalide_le_brouillon(ouvrir):
    page, pid, ids = ouvrir([{"nom": "A", "lignes": 2, "colonnes": 2}])
    ouvrir_sidebar_clic_droit(page, ids[0])
    lier_niveau(page, "L1C1", "ZZF01 XX")
    td = page.locator(f".dm-workspace-slide [data-dm-element-id='{ids[0]}'] td").first
    td.dblclick()
    td.fill('42')
    page.keyboard.press('Enter')
    ouvert(page)
    expect(sidebar(page)).to_have_attribute('data-step', 'grid')
    lu = tableau(sauvegarde(page, pid), ids[0])
    assert lu['content']['rows'][0]['cells']['c1']['value'] == 42
    assert lu['bindings'] == []
