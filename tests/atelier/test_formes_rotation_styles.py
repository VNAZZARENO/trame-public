"""T05.20 / T05.22 / T05.23 — rotation, formes et styles des formes, dans la vraie application Trame (Edge).

Projet synthétique : formes (rectangle, ellipse, ligne, forme « importée » sans contour), zone de texte, image, tableau
dont une cellule est reliée et graphique relié au faux DataLoader. Chaque scénario vérifie la slide, le JSON enregistré,
l'annulation en un pas, le rechargement et que contenus, identifiants et liaisons restent intacts.
"""
import copy

import pytest

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, noeud
from test_task07_avance import LIEE, elements_de_test, serveur



def enregistrer(page):
    """Ctrl+S puis attente de l'état « enregistré ». AUCUNE reprise : un refus du serveur (y compris le HTTP 500 du
    défaut Windows connu) fait échouer le test et apparaît tel quel dans le journal."""
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url) as rep:
        page.keyboard.press("Control+s")
    assert rep.value.ok, ("HTTP", rep.value.status, rep.value.text()[:300])
    page.wait_for_function("() => !/non enregistr/i.test((document.querySelector('[data-ref=saveText]') || {}).textContent || '')")


PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=="
CREER = """async ([elements, png]) => {
  const U = DeckMaker.utils;
  const cree = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'Test formes', auteur: 'Test'})})).json();
  const p = await (await fetch('api/projets/' + cree.projectId)).json();
  const f = (id, type, x, y, st) => Object.assign(U.createElement('shape'), {elementId: id, name: id,
    layout: {x, y, width: 0.12, height: 0.12, rotation: 0}, content: {shapeType: type}}, st ? {style: st} : {});
  const img = Object.assign(U.createElement('image'), {elementId: 'el-img', name: 'img', layout: {x: 0.8, y: 0.75, width: 0.1, height: 0.15, rotation: 0}});
  img.content.src = png;
  const txt = Object.assign(U.createElement('text'), {elementId: 'el-txt', name: 'txt', layout: {x: 0.05, y: 0.8, width: 0.3, height: 0.1, rotation: 0}});
  p.slides[0].elements = elements.concat([f('sh-rect', 'rect', 0.05, 0.4), f('sh-ell', 'ellipse', 0.25, 0.4), f('sh-line', 'line', 0.45, 0.45),
    f('sh-import', 'rect', 0.62, 0.4, {fill: '#DCE6F5', stroke: null, strokeWidthPt: 0}), txt, img]);
  const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(r.status + ' ' + await r.text());
  return p.projectId;
}"""


@pytest.fixture
def atelier(navigateur, trame):  # noqa: F811
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    tab, courbe = copy.deepcopy(elements_de_test()[0]), copy.deepcopy(elements_de_test()[4])
    tab["layout"].update(x=0.02, y=0.03, width=0.3, height=0.22)
    courbe["layout"].update(x=0.62, y=0.03, width=0.35, height=0.3)
    courbe["bindings"][0].update(LIEE)
    pid = page.evaluate(CREER, [[tab, courbe], PNG])
    page.goto(f"{trame}/projets/{pid}")
    page.wait_for_selector("[data-dm-element-id='sh-rect']")
    yield page, pid
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def els(page, pid):
    return {e["elementId"]: e for e in serveur(page, pid)["slides"][0]["elements"]}


def sans_geometrie(e):
    """Tout l'élément sauf sa géométrie : contenu, styles, liaisons, identifiants."""
    x = copy.deepcopy(e)
    x.pop("layout")
    return x


def positions(page):
    """Cadres des éléments en millièmes de la slide (indépendant de la fenêtre et du ruban)."""
    return page.evaluate("""() => { const s = document.querySelector('.dm-workspace-slide').getBoundingClientRect();
      return Object.fromEntries([...document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]')].map(n => {
        const r = n.getBoundingClientRect(); return [n.dataset.dmElementId, [Math.round((r.x - s.x) / s.width * 1000), Math.round((r.y - s.y) / s.height * 1000)]]; })); }""")


def choisir(page, eid):
    page.keyboard.press("Escape")
    noeud(page, eid).click()
    if eid == "el-tab":
        noeud(page, eid).locator("td").first.click(modifiers=["Alt"])    # cellules → tableau entier (TASK 12)


def tourner(page, eid, dx=200, dy=0, shift=False, finir=True):
    n = noeud(page, eid)
    h = n.locator(".dm-workspace-handle--rotate").bounding_box()
    b = n.bounding_box()
    page.mouse.move(h["x"] + h["width"] / 2, h["y"] + h["height"] / 2)
    page.mouse.down()
    if shift:
        page.keyboard.down("Shift")
    page.mouse.move(b["x"] + b["width"] / 2 + dx, b["y"] + b["height"] / 2 + dy, steps=6)
    if finir:
        page.mouse.up()
        if shift:
            page.keyboard.up("Shift")


def organiser(page, libelle):
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Organiser").click()
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name=libelle, exact=True).click()


# -- T05.20 : rotation -----------------------------------------------------------------------------------------------

def test_poignee_sur_chaque_type_angle_affiche_enregistrement_et_rechargement_sans_decalage(atelier):
    page, pid = atelier
    avant = els(page, pid)
    for eid in ("sh-rect", "sh-line", "el-txt", "el-tab", "el-courbe", "el-img"):
        choisir(page, eid)
        tourner(page, eid, finir=False)
        badge = page.locator(".dm-workspace-anglebadge")
        assert badge.is_visible() and badge.inner_text().endswith("°"), eid       # angle affiché pendant le geste
        page.mouse.up()
        assert page.locator(".dm-workspace-anglebadge").count() == 0
    enregistrer(page)
    apres = els(page, pid)
    for eid in ("sh-rect", "sh-line", "el-txt", "el-tab", "el-courbe", "el-img"):
        assert 80 < apres[eid]["layout"]["rotation"] < 100, (eid, apres[eid]["layout"])
        a, b = avant[eid]["layout"], apres[eid]["layout"]
        assert (a["x"], a["y"], a["width"], a["height"]) == (b["x"], b["y"], b["width"], b["height"])   # cadre conservé
        assert sans_geometrie(apres[eid]) == sans_geometrie(avant[eid])          # données, liaisons, styles intacts
    vu = positions(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='sh-rect']")
    assert positions(page) == vu                                                  # aucun décalage au rechargement


def test_maj_par_pas_de_15_echap_annule_et_un_seul_pas_d_annulation(atelier):
    page, pid = atelier
    avant = els(page, pid)["sh-rect"]["layout"]
    choisir(page, "sh-rect")
    tourner(page, "sh-rect", 150, 90, shift=True)
    enregistrer(page)
    rot = els(page, pid)["sh-rect"]["layout"]["rotation"]
    assert rot != 0 and abs(rot / 15 - round(rot / 15)) < 1e-9, rot
    choisir(page, "sh-rect")
    tourner(page, "sh-rect", -150, 0, finir=False)
    page.keyboard.press("Escape")                                                 # le geste en cours est abandonné
    page.mouse.up()
    assert page.locator(".dm-workspace-anglebadge").count() == 0
    enregistrer(page)
    assert els(page, pid)["sh-rect"]["layout"]["rotation"] == rot
    annuler(page)                                                                 # une rotation = un pas
    enregistrer(page)
    assert els(page, pid)["sh-rect"]["layout"] == avant


def test_rotation_90_ruban_multiselection_retour_a_0_et_objet_verrouille(atelier):
    page, pid = atelier
    avant = els(page, pid)
    choisir(page, "sh-ell")
    noeud(page, "el-txt").click(modifiers=["Control"])
    noeud(page, "el-courbe").click(modifiers=["Control"])
    organiser(page, "Pivoter de 90° à droite")
    enregistrer(page)
    e = els(page, pid)
    assert [e[k]["layout"]["rotation"] for k in ("sh-ell", "el-txt", "el-courbe")] == [90, 90, 90]
    assert all(sans_geometrie(e[k]) == sans_geometrie(avant[k]) for k in e)
    annuler(page)                                                                 # trois objets, un seul pas
    enregistrer(page)
    assert all(els(page, pid)[k]["layout"]["rotation"] == 0 for k in ("sh-ell", "el-txt", "el-courbe"))
    choisir(page, "sh-rect")
    organiser(page, "Pivoter de 90° à gauche")
    page.get_by_role("tab", name="Format de la forme", exact=True).click()
    champ = page.locator(".dm-workspace-ribbon input[aria-label='Rotation (°)']")
    assert champ.input_value() in ("-90", "−90")
    champ.fill("0")                                                               # retour à 0°
    champ.press("Enter")
    enregistrer(page)
    assert els(page, pid)["sh-rect"]["layout"]["rotation"] == 0
    # objet verrouillé : ni poignée, ni rotation
    organiser(page, "Verrouiller la position et la taille")
    assert noeud(page, "sh-rect").locator(".dm-workspace-handle--rotate").count() == 0
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Organiser").click()
    assert page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name="Pivoter de 90° à droite", exact=True).is_disabled()


# -- T05.22 : formes du contrat ----------------------------------------------------------------------------------------

@pytest.mark.parametrize("libelle,type_", [("Rectangle", "rect"), ("Rectangle arrondi", "roundRect"), ("Ellipse", "ellipse"), ("Ligne", "line")])
def test_inserer_chaque_forme_la_tourner_l_enregistrer(atelier, libelle, type_):
    page, pid = atelier
    avant = set(els(page, pid))
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Formes").click()
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name=libelle, exact=True).click()
    enregistrer(page)
    nouveaux = [e for k, e in els(page, pid).items() if k not in avant]
    assert len(nouveaux) == 1 and nouveaux[0]["kind"] == "shape" and nouveaux[0]["content"]["shapeType"] == type_
    eid = nouveaux[0]["elementId"]
    dessin = "svg line" if type_ == "line" else f".dm-workspace-shape--{type_}"   # une ligne est dessinée en SVG
    assert noeud(page, eid).locator(dessin).count() == 1
    tourner(page, eid)
    enregistrer(page)
    assert 80 < els(page, pid)[eid]["layout"]["rotation"] < 100
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}']")
    assert "rotate(" in noeud(page, eid).evaluate("n => n.style.transform")


# -- T05.23 : styles des formes ----------------------------------------------------------------------------------------

def test_contour_seul_sur_une_forme_sans_contour_reste_visible(atelier):
    page, pid = atelier
    avant = els(page, pid)["sh-import"]
    choisir(page, "sh-import")
    page.get_by_role("tab", name="Format de la forme", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Styles rapides").click()
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name="Contour seul (marine)", exact=True).click()
    bord = noeud(page, "sh-import").locator(".dm-workspace-shape").evaluate("n => getComputedStyle(n).borderTopWidth")
    assert float(bord.replace("px", "")) >= 1, bord                               # la forme reste visible
    enregistrer(page)
    st = els(page, pid)["sh-import"]["style"]
    assert st["fill"] is None and st["stroke"] == "#1D4274" and st["strokeWidthPt"] == 1
    assert els(page, pid)["sh-import"]["layout"] == avant["layout"]
    annuler(page)                                                                 # remplissage + contour + épaisseur : un pas
    enregistrer(page)
    assert els(page, pid)["sh-import"]["style"] == avant["style"]


def test_couleur_du_contour_epaisseur_transparence_sans_contour(atelier):
    page, pid = atelier
    from aides_ruban import choisir_couleur
    avant = els(page, pid)["sh-import"]
    choisir(page, "sh-import")
    page.get_by_role("tab", name="Format de la forme", exact=True).click()
    choisir_couleur(page, "Couleur du contour", "#96174b")                       # épaisseur 0 → 1 pt
    enregistrer(page)
    assert els(page, pid)["sh-import"]["style"]["strokeWidthPt"] == 1
    ruban = page.locator(".dm-workspace-ribbon")
    ruban.locator("select[aria-label='Épaisseur du contour']").select_option("3")
    ruban.locator("select[aria-label='Transparence du remplissage']").select_option("0.5")   # T05.23 : ≠ du contour
    fond = noeud(page, "sh-import").locator(".dm-workspace-shape").evaluate("n => getComputedStyle(n).backgroundColor")
    assert "0.5" in fond, fond                                                    # remplissage à 50 % (color-mix)
    choisir_couleur(page, "Couleur du contour", "#028282")                       # épaisseur choisie gardée
    enregistrer(page)
    st = els(page, pid)["sh-import"]["style"]
    assert st == {"fill": "#DCE6F5", "stroke": "#028282", "strokeWidthPt": 3, "fillOpacity": 0.5}
    e = els(page, pid)["sh-import"]
    assert e["layout"] == avant["layout"] and e["content"] == avant["content"] and e["elementId"] == avant["elementId"]
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Couleur du contour : choisir une couleur", exact=True).click()
    page.locator(".dm-palette").get_by_role("button", name="Sans contour", exact=True).click()
    enregistrer(page)
    assert els(page, pid)["sh-import"]["style"]["stroke"] is None
    page.reload()
    page.wait_for_selector("[data-dm-element-id='sh-import']")
    assert els(page, pid)["sh-import"]["style"]["fillOpacity"] == 0.5


def test_une_ligne_garde_son_trait(atelier):
    page, pid = atelier
    choisir(page, "sh-line")
    page.get_by_role("tab", name="Format de la forme", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Styles rapides").click()
    assert page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name="Marine plein", exact=True).is_disabled()
    page.keyboard.press("Escape")
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Couleur du contour : choisir une couleur", exact=True).click()
    assert page.locator(".dm-palette").get_by_role("button", name="Sans contour", exact=True).count() == 0
