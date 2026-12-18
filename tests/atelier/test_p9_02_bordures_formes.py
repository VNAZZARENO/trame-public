"""P9-02 — épaisseur et style du contour des formes depuis Accueil › Police (9 - PHASE 9.md, premier BUG FEATURES N°10).

Vrai serveur Trame (banc_phase4.ws), données synthétiques. Décision (12/11) : les trois boutons des bordures des
tableaux (Accueil › Police : Bordures, Style des bordures, Couleur des bordures) servent aussi aux formes, sans bouton
supplémentaire. Style des bordures : épaisseurs 0,5 à 3 pt, trait continu / tirets / pointillés ; Bordures : contour
ON/OFF. Vérifie : modification immédiate, couleur / remplissage / dimensions préservés, sélection multiple
(dont une forme verrouillée et une forme de 1 px de haut, P8-01), refus motivés, Undo/Redo, sauvegarde, F5 et export
PowerPoint natif (a:ln w et a:prstDash).
"""
import io
import os
import zipfile
from pathlib import Path

from lxml import etree

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, serveur
from test_selection_alignement import enregistrer

os.environ.setdefault("TRAME_EXPORT_PPTX", "1")   # export lu par Settings au lancement du serveur de ce module

H1 = 0.0014   # 1 px de haut dans le modèle (960 × 540 pt), règle P8-01
AJOUTS = """[['sh-r', 'rect', .05, .62, .12, .14, false, '#24528F', '#DCE6F5'], ['sh-t', 'triangle', .21, .60, .11, .16, false, '#C00000', '#A3B1C6'],
  ['sh-e', 'ellipse', .36, .62, .10, .14, false, null, '#F2C94C'], ['sh-px', 'rect', .50, .70, .10, %s, false, '#1D2939', '#1D2939'],
  ['sh-k', 'rect', .64, .62, .10, .14, true, '#12B76A', null], ['ln-1', 'line', .80, .68, .14, .01, false, '#344054', null]]
  .map(([id, type, x, y, width, height, locked, stroke, fill]) => { const e = U.createElement('shape');
    Object.assign(e, {elementId: id, name: id, locked, layout: {x, y, width, height, rotation: 0}}); e.content.shapeType = type;
    e.style = Object.assign({}, e.style, {stroke, fill: type === 'line' ? null : fill, strokeWidthPt: stroke ? 1 : 0}); return e; })""" % H1
POLICE = ".dm-workspace-ribbon .dm-workspace-group[aria-label='Police']"
BOUTON = POLICE + " [aria-label='Style des bordures']"
MENU = ".dm-workspace-menu:not([aria-hidden=true]):not(.dm-anim-sortie)"
NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main", "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}


def preuves(nom):
    dossier = os.environ.get("TRAME_P9_PREUVES")
    if not dossier:
        return None
    chemin = Path(dossier) / ("captures" if nom.endswith(".png") else "pptx")
    chemin.mkdir(parents=True, exist_ok=True)
    return chemin / nom


def capture(page, nom):
    chemin = preuves(nom + ".png")
    if chemin:
        page.screenshot(path=str(chemin), animations="disabled")


def els(page, pid):
    return {e["elementId"]: e for e in serveur(page, pid)["slides"][0]["elements"]}


def choisir(page, *ids):
    page.keyboard.press("Escape")
    for i, eid in enumerate(ids):
        noeud = page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']")
        if eid in ('ln-1', 'sh-px'):   # tracé fin : clic au centre exact
            b = noeud.bounding_box()
            if i: page.keyboard.down("Control")
            page.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
            if i: page.keyboard.up("Control")
        else:
            noeud.click(position={"x": 12, "y": 12}, modifiers=["Control"] if i else None)
    page.get_by_role("tab", name="Accueil", exact=True).click()


def menu(page):
    page.locator(BOUTON).click()
    m = page.locator(MENU).last
    m.wait_for()
    return m


def entree(m, libelle):
    return m.locator(".dm-workspace-menu__item").filter(has=m.page.locator(".dm-workspace-menu__label", has_text=libelle)).first


def appliquer(page, *libelles):
    for libelle in libelles:
        entree(menu(page), libelle).click()


def exporter(page, pid):
    rev = page.evaluate(f"async () => (await (await fetch('api/projets/{pid}')).json()).trame.revision")
    body = {"revision": rev, "confirmations": []}
    rapport = page.evaluate("async ([u, b]) => { const r = await fetch(u, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(b)}); return [r.status, await r.json()]; }",
                            [f"api/projets/{pid}/export/rapport", body])
    assert rapport[0] == 200, rapport
    body["confirmations"] = list(rapport[1].get("confirmationsRequises") or [])
    octets = page.evaluate("async ([u, b]) => { const r = await fetch(u, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(b)}); if (!r.ok) return [r.status, await r.text()]; return [r.status, Array.from(new Uint8Array(await r.arrayBuffer()))]; }",
                           [f"api/projets/{pid}/export.pptx", body])
    assert octets[0] == 200, octets[1][:300] if isinstance(octets[1], str) else octets[0]
    return bytes(octets[1])


def trait_pptx(xml, nom):
    sp = xml.xpath(f"//p:sp[p:nvSpPr/p:cNvPr/@name='{nom}'] | //p:cxnSp[p:nvCxnSpPr/p:cNvPr/@name='{nom}']", namespaces=NS)
    assert len(sp) == 1, nom
    ln = sp[0].find("p:spPr/a:ln", NS)
    couleur = ln.find("a:solidFill/a:srgbClr", NS)
    dash = ln.find("a:prstDash", NS)
    return int(ln.get("w")), couleur.get("val") if couleur is not None else None, dash.get("val") if dash is not None else None


def test_p9_02_epaisseur_et_style_du_contour_des_formes(ws):  # noqa: F811
    page, pid = ws([elements_de_test()[0]], ajouts=AJOUTS)
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='sh-t']")
    avant = els(page, pid)

    # 1. Trio des bordures des tableaux (Accueil › Police), aucun bouton ajouté ailleurs ; mêmes entrées que pour un tableau
    choisir(page, 'sh-t')
    police = page.locator(POLICE)
    for libelle in ("Bordures", "Style des bordures", "Couleur des bordures"):
        assert police.locator(f"[aria-label='{libelle}']").first.is_enabled(), libelle
    assert page.locator(".dm-workspace-ribbon [aria-label='Style du contour']").count() == 0   # pas de doublon dans Dessin
    assert page.locator(".dm-workspace-ribbon .dm-workspace-group[aria-label='Dessin'] [aria-label='Contour']").count() >= 1   # existant conservé
    m = menu(page)
    assert [t.strip() for t in m.locator(".dm-workspace-menu__label").all_inner_texts()] == [
        "Épaisseur : 0,5 pt", "Épaisseur : 1 pt", "Épaisseur : 1,5 pt", "Épaisseur : 2 pt", "Épaisseur : 3 pt", "Trait continu", "Tirets", "Pointillés"]
    assert [t.strip() for t in m.locator(".dm-workspace-menu__item--checked .dm-workspace-menu__label").all_inner_texts()] == ["Épaisseur : 1 pt", "Trait continu"]
    capture(page, "P9-02-menu-style-du-contour")
    page.keyboard.press("Escape")

    # 2. Modification immédiate (rendu SVG) : 3 pt puis tirets, couleur / remplissage / cadre conservés
    appliquer(page, "Épaisseur : 3 pt", "Tirets")
    assert page.evaluate("""() => [...document.querySelectorAll(".dm-workspace-slide [data-dm-element-id='sh-t'] svg *")]
      .some(n => getComputedStyle(n).strokeDasharray !== 'none' && parseFloat(getComputedStyle(n).strokeWidth) > 3)""")   # tirets, 3 pt à l'écran
    enregistrer(page)
    t = els(page, pid)['sh-t']
    assert t['style'] == dict(avant['sh-t']['style'], strokeWidthPt=3, strokeDash='dashed') and t['layout'] == avant['sh-t']['layout']

    # 3. Sélection multiple : forme verrouillée et forme de 1 px de haut comprises, une seule entrée d'historique
    choisir(page, 'sh-r', 'sh-px', 'sh-k')
    appliquer(page, "Épaisseur : 2 pt")
    appliquer(page, "Pointillés")
    enregistrer(page)
    apres = els(page, pid)
    for eid in ('sh-r', 'sh-px', 'sh-k'):
        assert apres[eid]['style'] == dict(avant[eid]['style'], strokeWidthPt=2, strokeDash='dotted'), eid
        assert apres[eid]['layout'] == avant[eid]['layout'] and apres[eid]['locked'] == avant[eid]['locked'], eid
    assert apres['sh-px']['layout']['height'] == H1                                    # 1 px conservé (P8-01)

    # 4. Forme sans contour : le trait se choisit après la couleur (refus motivé), l'épaisseur reste réglable
    choisir(page, 'sh-e')
    m = menu(page)
    assert entree(m, "Tirets").is_disabled() and entree(m, "Tirets").get_attribute("title") == "Choisissez d'abord une couleur de contour."
    assert entree(m, "Épaisseur : 0,5 pt").is_enabled()
    page.keyboard.press("Escape")
    # Ligne dans une sélection mixte tableau + ligne : seule la ligne (compatible) change, le tableau reste intact
    choisir(page, 'el-tab', 'ln-1')
    appliquer(page, "Épaisseur : 1,5 pt", "Tirets")
    enregistrer(page)
    capture(page, "P9-02-formes-personnalisees")
    final = els(page, pid)
    assert final['ln-1']['style'] == dict(avant['ln-1']['style'], strokeWidthPt=1.5, strokeDash='dashed')
    assert final['sh-e'] == avant['sh-e'] and final['el-tab'] == avant['el-tab']

    # 5. Undo / Redo : le pointillé de la sélection multiple s'annule d'un seul pas pour les trois formes
    page.keyboard.press("Escape")
    for _ in range(3):   # ligne : tirets, épaisseur ; puis pointillés des trois formes
        page.keyboard.press("Control+z")
    enregistrer(page)
    u = els(page, pid)
    assert all(u[eid]['style'] == dict(avant[eid]['style'], strokeWidthPt=2) for eid in ('sh-r', 'sh-px', 'sh-k'))
    for _ in range(3):
        page.keyboard.press("Control+y")
    enregistrer(page)
    assert els(page, pid) == final

    # 6. F5 : réglages conservés et coches du menu à jour
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='sh-r']")
    assert els(page, pid) == final
    choisir(page, 'sh-r')
    m = menu(page)
    assert [t.strip() for t in m.locator(".dm-workspace-menu__item--checked .dm-workspace-menu__label").all_inner_texts()] == ["Épaisseur : 2 pt", "Pointillés"]
    page.keyboard.press("Escape")

    # 7. Export PowerPoint natif : contours en a:ln (épaisseur, couleur, tirets), aucune image
    octets = exporter(page, pid)
    chemin = preuves("P9-02_bordures_formes.pptx")
    if chemin:
        chemin.write_bytes(octets)
    z = zipfile.ZipFile(io.BytesIO(octets))
    xml = etree.fromstring(z.read("ppt/slides/slide1.xml"))
    assert trait_pptx(xml, 'sh-t') == (38100, "C00000", "dash")
    for eid, couleur in (('sh-r', "24528F"), ('sh-px', "1D2939"), ('sh-k', "12B76A")):
        assert trait_pptx(xml, eid) == (25400, couleur, "sysDot"), eid
    assert trait_pptx(xml, 'ln-1') == (19050, "344054", "dash")
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")]

    # 8. Bordures (⊞) d'une forme : interrupteur du contour seulement (une forme n'a pas de côtés), annulable
    choisir(page, 'sh-e')
    page.locator(POLICE + " [aria-label='Bordures']").click()
    m = page.locator(MENU).last
    inter = m.locator(".dm-workspace-frame-picker__switch")
    assert m.locator(".dm-workspace-frame-picker__side").count() == 0 and inter.get_attribute("aria-checked") == "false"
    inter.click()
    assert inter.get_attribute("aria-checked") == "true"
    capture(page, "P9-02-bordures-forme-interrupteur")
    page.keyboard.press("Escape")
    enregistrer(page)
    assert els(page, pid)['sh-e']['style']['stroke'] and els(page, pid)['sh-e']['layout'] == avant['sh-e']['layout']
    page.keyboard.press("Control+z")
    enregistrer(page)
    assert els(page, pid)['sh-e'] == avant['sh-e']
