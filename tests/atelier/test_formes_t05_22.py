"""T05.22 — nouvelles formes, connecteurs et texte dans une forme, dans la vraie application Trame (Edge).

Même banc que T05.20 / T05.23 (test_formes_rotation_styles.atelier : serveur Trame de test sur dossier temporaire, faux
DataLoader, tableau et graphique reliés). Chaque scénario lit le RENDU (SVG dessiné, extrémités du tracé mesurées à
l'écran et comparées aux sites d'ancrage), le JSON enregistré par le serveur (PUT réel, aucune reprise), l'annulation
en un pas et le rechargement, et vérifie que les objets non visés (tableau, graphique, image, texte) ne changent pas.
"""
import math

import pytest

from test_formes_rotation_styles import atelier, choisir, els, enregistrer, tourner  # noqa: F401
from test_formes_styles_avances import format_forme, intacts, liste, style_rapide
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, noeud
from test_task07_avance import serveur
from test_task24_menu_miniatures import commande

RUBAN = ".dm-workspace-ribbon"
MENU = ".dm-workspace-menu:not(.dm-anim-sortie)"
NOUVELLES = [("Triangle isocèle", "triangle"), ("Triangle rectangle", "rightTriangle"), ("Losange", "diamond"),
             ("Pentagone", "pentagon"), ("Hexagone", "hexagon"), ("Parallélogramme", "parallelogram"), ("Trapèze", "trapezoid"),
             ("Flèche droite", "arrowRight"), ("Flèche gauche", "arrowLeft"), ("Flèche haut", "arrowUp"), ("Flèche bas", "arrowDown"),
             ("Double flèche horizontale", "arrowLeftRight"), ("Double flèche verticale", "arrowUpDown"), ("Chevron", "chevron"),
             ("Pentagone (flèche)", "homePlate")]
RELIES = ("el-tab", "el-courbe", "el-img", "el-txt")   # objets à ne jamais modifier


def inserer(page, libelle):
    page.keyboard.press("Escape")
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(RUBAN).get_by_role("button", name="Formes").click()
    page.locator(MENU).get_by_role("menuitem", name=libelle, exact=True).click()


def nouveaux(page, pid, avant):
    return [k for k in els(page, pid) if k not in avant]


def selection(page):
    return page.evaluate("() => [...document.querySelectorAll('.dm-workspace-slide .dm-workspace-el--selected')].map(n => n.dataset.dmElementId)")


# Extrémités du tracé dessiné (début, fin) en coordonnées écran ; site d'ancrage d'un objet en coordonnées écran.
TRACE = """eid => { const n = document.querySelector(`.dm-workspace-slide [data-dm-element-id='${eid}'] .dm-workspace-connector__hit`);
  const m = n.getScreenCTM(), L = n.getTotalLength(), pt = s => { const q = n.getPointAtLength(s); const r = new DOMPoint(q.x, q.y).matrixTransform(m); return [r.x, r.y]; };
  return { debut: pt(0), fin: pt(L), milieu: pt(L / 2), d: n.getAttribute('d') }; }"""
SITE = """([e, site]) => { const R = DeckMaker.workspace.render, a = R.connectors.anchor(e, site), t = R.slideSize();
  const r = document.querySelector('.dm-workspace-slide').getBoundingClientRect();
  return [r.left + a.point[0] / t.widthPt * r.width, r.top + a.point[1] / t.heightPt * r.height]; }"""


def trace(page, eid):
    return page.evaluate(TRACE, eid)


def site_ecran(page, element, site):
    return page.evaluate(SITE, [element, site])


def proche(a, b, tol=2.0):
    return math.hypot(a[0] - b[0], a[1] - b[1]) <= tol


def choisir_focus(page, eid):
    """Sélection par le focus clavier (Tab) : sûr même quand une copie décalée recouvre l'objet."""
    page.keyboard.press("Escape")
    noeud(page, eid).focus()
    assert selection(page) == [eid]


def choisir_trace(page, eid):
    """Un connecteur se sélectionne par son tracé (son cadre laisse passer les clics)."""
    page.keyboard.press("Escape")
    x, y = trace(page, eid)["milieu"]
    page.mouse.click(x, y)
    assert selection(page) == [eid]


def relier(page, pid, a, b, libelle="Connecteur en angle avec flèche"):
    avant = els(page, pid)
    choisir(page, a)
    noeud(page, b).click(modifiers=["Control"])
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(RUBAN).get_by_role("button", name="Formes").click()
    page.locator(MENU).get_by_role("menuitem", name=libelle, exact=True).click()
    enregistrer(page)
    cid = nouveaux(page, pid, avant)
    assert len(cid) == 1
    return cid[0]


def bouts_sur_les_sites(page, pid, cid):
    """Le tracé dessiné commence et finit exactement sur les sites d'ancrage enregistrés."""
    e = els(page, pid)
    k = e[cid]["content"]["connector"]
    t = trace(page, cid)
    for bout, point in (("start", t["debut"]), ("end", t["fin"])):
        if k[bout]["elementId"]:
            s = site_ecran(page, e[k[bout]["elementId"]], k[bout]["site"])
            assert proche(point, s), (bout, point, s)
    return k


def glisser(page, depart, arrivee, etapes=8, avant_relacher=None):
    page.mouse.move(*depart)
    page.mouse.down()
    page.mouse.move(arrivee[0], arrivee[1], steps=etapes)
    if avant_relacher:
        avant_relacher()
    page.mouse.up()


def centre(page, eid):
    b = noeud(page, eid).bounding_box()
    return b["x"] + b["width"] / 2, b["y"] + b["height"] / 2


# -- A. Nouvelles formes -----------------------------------------------------------------------------------------------

def test_chaque_nouvelle_forme_inseree_dessinee_enregistree_et_rechargee(atelier):
    page, pid = atelier
    avant = els(page, pid)
    ids = {}
    for libelle, genre in NOUVELLES:
        deja = set(els(page, pid)) if not ids else set(avant) | set(ids.values())
        inserer(page, libelle)
        enregistrer(page)
        nid = [k for k in els(page, pid) if k not in deja]
        assert len(nid) == 1, libelle
        ids[genre] = nid[0]
        assert noeud(page, nid[0]).locator("svg.dm-workspace-shape-svg polygon").count() == 1, genre
    e = els(page, pid)
    points = {g: noeud(page, i).locator("polygon").get_attribute("points") for g, i in ids.items()}
    for g, i in ids.items():
        assert e[i]["content"] == {"shapeType": g} and e[i]["style"] == {"fill": "#DCE6F5", "stroke": "#24528F", "strokeWidthPt": 1}
    page.reload()
    page.wait_for_selector("[data-dm-element-id='sh-rect']")
    for g, i in ids.items():
        assert noeud(page, i).locator("polygon").get_attribute("points") == points[g], g   # même géométrie après rechargement
    intacts(avant, els(page, pid), *ids.values())


@pytest.mark.parametrize("libelle, genre", [("Triangle isocèle", "triangle"), ("Flèche droite", "arrowRight"), ("Chevron", "chevron")])
def test_forme_dessinee_deplacer_redimensionner_pivoter_dupliquer_copier_supprimer_annuler(atelier, libelle, genre):
    page, pid = atelier
    avant = els(page, pid)
    inserer(page, libelle)
    enregistrer(page)
    fid = nouveaux(page, pid, avant)[0]
    l0 = els(page, pid)[fid]["layout"]
    x, y = centre(page, fid)
    glisser(page, (x, y), (x - 120, y + 40))                                               # déplacer
    enregistrer(page)
    l1 = els(page, pid)[fid]["layout"]
    assert l1["x"] < l0["x"] and l1["y"] > l0["y"] and (l1["width"], l1["height"]) == (l0["width"], l0["height"])
    h = noeud(page, fid).locator(".dm-workspace-handle[data-dir='se']").bounding_box()
    glisser(page, (h["x"] + 4, h["y"] + 4), (h["x"] + 64, h["y"] + 34))                   # redimensionner
    enregistrer(page)
    l2 = els(page, pid)[fid]["layout"]
    assert l2["width"] > l1["width"] and l2["height"] > l1["height"]
    vb = [float(v) for v in noeud(page, fid).locator("svg.dm-workspace-shape-svg").get_attribute("viewBox").split()]
    assert abs(vb[2] - l2["width"] * 960) < 0.01 and abs(vb[3] - l2["height"] * 540) < 0.01   # dessin en pt du cadre
    tourner(page, fid)                                                                      # pivoter
    enregistrer(page)
    rot = els(page, pid)[fid]["layout"]["rotation"]
    assert 80 < rot < 100
    choisir(page, fid)
    page.keyboard.press("Control+d")                                                        # dupliquer
    enregistrer(page)
    copie = [k for k in nouveaux(page, pid, avant) if k != fid]
    assert len(copie) == 1 and els(page, pid)[copie[0]]["content"] == {"shapeType": genre}
    assert els(page, pid)[copie[0]]["layout"]["rotation"] == rot
    choisir_focus(page, fid)
    page.keyboard.press("Control+c")
    page.keyboard.press("Control+v")                                                        # copier / coller
    enregistrer(page)
    assert len(nouveaux(page, pid, avant)) == 3
    garde = els(page, pid)[fid]
    choisir_focus(page, fid)
    page.keyboard.press("Delete")                                                           # supprimer
    enregistrer(page)
    assert fid not in els(page, pid)
    annuler(page)                                                                           # annuler : la forme revient
    enregistrer(page)
    assert els(page, pid)[fid] == garde
    annuler(page, "Control+y")
    enregistrer(page)
    assert fid not in els(page, pid)
    intacts(avant, els(page, pid))


def test_styles_t05_23_sur_une_forme_dessinee_et_geometrie_stable_au_zoom(atelier):
    page, pid = atelier
    avant = els(page, pid)
    inserer(page, "Triangle isocèle")
    enregistrer(page)
    fid = nouveaux(page, pid, avant)[0]
    format_forme(page)
    liste(page, "Style du trait").select_option("dashed")
    liste(page, "Transparence du contour").select_option("0.5")
    liste(page, "Transparence du remplissage").select_option("0.75")
    liste(page, "Épaisseur du contour").select_option("3")
    poly = noeud(page, fid).locator("polygon")
    r = poly.evaluate("n => { const c = getComputedStyle(n); return { dash: c.strokeDasharray, so: n.getAttribute('stroke-opacity'), fo: n.getAttribute('fill-opacity'), w: parseFloat(c.strokeWidth) }; }")
    scale = page.evaluate("() => parseFloat(getComputedStyle(document.querySelector('.dm-workspace-slide')).getPropertyValue('--dm-workspace-scale'))")
    assert r["dash"] not in ("none", "") and r["so"] == "0.5" and r["fo"] == "0.75" and abs(r["w"] - 3 * scale) < 0.05, r
    enregistrer(page)
    st = els(page, pid)[fid]["style"]
    assert (st["strokeDash"], st["strokeOpacity"], st["fillOpacity"], st["strokeWidthPt"]) == ("dashed", 0.5, 0.75, 3)
    style_rapide(page, "Or")
    enregistrer(page)
    assert els(page, pid)[fid]["style"]["fill"] == "#CC9017"
    points = poly.get_attribute("points")
    b0 = noeud(page, fid).bounding_box()
    page.get_by_role("tab", name="Affichage", exact=True).click()
    page.locator(RUBAN).get_by_role("button", name="Zoom avant", exact=True).click()
    page.locator(RUBAN).get_by_role("button", name="Zoom avant", exact=True).click()
    b1 = noeud(page, fid).bounding_box()
    scale1 = page.evaluate("() => parseFloat(getComputedStyle(document.querySelector('.dm-workspace-slide')).getPropertyValue('--dm-workspace-scale'))")
    assert poly.get_attribute("points") == points and scale1 > scale * 1.1                  # même géométrie (pt), zoom réel
    assert abs(b1["width"] / b0["width"] - scale1 / scale) < 0.02                            # taille à l'écran = échelle
    assert abs(b1["width"] / b0["width"] - b1["height"] / b0["height"]) < 0.02              # proportions gardées
    intacts(avant, els(page, pid), fid)


# -- B. Connecteurs ----------------------------------------------------------------------------------------------------

def test_connecteur_entre_deux_formes_suit_deplacement_taille_rotation_et_persiste(atelier):
    page, pid = atelier
    avant = els(page, pid)
    cid = relier(page, pid, "sh-rect", "sh-ell")
    k = bouts_sur_les_sites(page, pid, cid)
    assert (k["route"], k["start"]["elementId"], k["end"]["elementId"]) == ("elbow", "sh-rect", "sh-ell")
    assert els(page, pid)[cid]["style"]["arrowEnd"] == "triangle"
    assert noeud(page, cid).locator(".dm-workspace-connector__head").count() == 1
    # déplacement à la souris : le tracé suit PENDANT le geste, puis après
    x, y = centre(page, "sh-ell")
    pendant = {}

    def mesurer():
        pendant["fin"] = trace(page, cid)["fin"]
    glisser(page, (x, y), (x + 60, y + 120), avant_relacher=mesurer)
    enregistrer(page)
    e = els(page, pid)
    assert e["sh-ell"]["layout"]["y"] > avant["sh-ell"]["layout"]["y"]
    assert proche(pendant["fin"], site_ecran(page, e["sh-ell"], e[cid]["content"]["connector"]["end"]["site"]), 3)
    bouts_sur_les_sites(page, pid, cid)
    # redimensionnement de la forme de départ
    choisir(page, "sh-rect")
    h = noeud(page, "sh-rect").locator(".dm-workspace-handle[data-dir='e']").bounding_box()
    glisser(page, (h["x"] + 4, h["y"] + 4), (h["x"] + 54, h["y"] + 4))
    enregistrer(page)
    bouts_sur_les_sites(page, pid, cid)
    # rotation de la forme de départ (ruban) : le site tourne avec elle, la sortie aussi
    choisir(page, "sh-rect")
    format_forme(page)
    champ = page.locator(f"{RUBAN} input[aria-label='Rotation (°)']")
    champ.fill("90")
    champ.press("Enter")
    enregistrer(page)
    k = bouts_sur_les_sites(page, pid, cid)
    site = k["start"]["site"]
    assert k["start"]["exit"] == {"top": "right", "right": "bottom", "bottom": "left", "left": "top"}[site]
    annuler(page)                                                                           # un pas : rotation annulée
    enregistrer(page)
    assert els(page, pid)["sh-rect"]["layout"]["rotation"] == 0
    bouts_sur_les_sites(page, pid, cid)
    page.reload()                                                                           # toujours attaché après rechargement
    page.wait_for_selector(f"[data-dm-element-id='{cid}']")
    k = bouts_sur_les_sites(page, pid, cid)
    assert (k["start"]["elementId"], k["end"]["elementId"]) == ("sh-rect", "sh-ell")
    x, y = centre(page, "sh-ell")
    glisser(page, (x, y), (x - 80, y))                                                       # et suit encore après rechargement
    enregistrer(page)
    bouts_sur_les_sites(page, pid, cid)
    intacts(avant, els(page, pid), "sh-rect", "sh-ell", cid)
    for eid in RELIES:
        assert els(page, pid)[eid] == avant[eid]


def test_detacher_rattacher_une_extremite_et_bouton_detacher(atelier):
    page, pid = atelier
    cid = relier(page, pid, "sh-rect", "sh-ell", "Connecteur droit avec flèche")
    choisir_trace(page, cid)
    poignee = noeud(page, cid).locator(".dm-workspace-handle[data-dir='end-end']")
    assert poignee.get_attribute("data-attached") == "true"
    b = poignee.bounding_box()
    slide = page.locator(".dm-workspace-slide").bounding_box()
    libre = (slide["x"] + slide["width"] * 0.5, slide["y"] + slide["height"] * 0.9)
    glisser(page, (b["x"] + 5, b["y"] + 5), libre)                                         # détacher : extrémité libre au point lâché
    enregistrer(page)
    k = els(page, pid)[cid]["content"]["connector"]
    assert k["end"]["elementId"] is None and k["start"]["elementId"] == "sh-rect"
    assert proche(trace(page, cid)["fin"], libre, 2)
    annuler(page)                                                                           # un pas
    enregistrer(page)
    assert els(page, pid)[cid]["content"]["connector"]["end"]["elementId"] == "sh-ell"
    annuler(page, "Control+y")
    enregistrer(page)
    choisir_trace(page, cid)
    cible = site_ecran(page, els(page, pid)["el-txt"], "top")                               # rattacher à un autre objet : un texte
    b = noeud(page, cid).locator(".dm-workspace-handle[data-dir='end-end']").bounding_box()
    vus = {}
    glisser(page, (b["x"] + 5, b["y"] + 5), (cible[0] + 4, cible[1] - 3),
            avant_relacher=lambda: vus.update(sites=page.locator(".dm-workspace-site").count(), actif=page.locator(".dm-workspace-site--active").count()))
    assert vus["sites"] >= 4 and vus["actif"] == 1                                         # sites affichés, un site accroché
    enregistrer(page)
    k = bouts_sur_les_sites(page, pid, cid)
    assert (k["end"]["elementId"], k["end"]["site"]) == ("el-txt", "top")
    assert page.locator(".dm-workspace-site").count() == 0
    choisir_trace(page, cid)
    format_forme(page)
    page.locator(RUBAN).get_by_role("button", name="Détacher", exact=True).click()           # bouton Détacher
    enregistrer(page)
    k = els(page, pid)[cid]["content"]["connector"]
    assert k["start"]["elementId"] is None and k["end"]["elementId"] is None
    assert page.locator(RUBAN).get_by_role("button", name="Détacher", exact=True).is_disabled()


def test_supprimer_un_objet_relie_detache_sans_orpheline_et_annuler_rattache(atelier):
    page, pid = atelier
    cid = relier(page, pid, "sh-rect", "sh-ell")
    fin = trace(page, cid)["fin"]
    choisir(page, "sh-ell")
    page.keyboard.press("Delete")
    page.wait_for_selector(".dm-workspace-toast:has-text('détachée')")
    enregistrer(page)                                                                       # enregistrable : aucune référence orpheline
    k = els(page, pid)[cid]["content"]["connector"]
    assert "sh-ell" not in els(page, pid) and k["end"] == {**k["end"], "elementId": None, "site": None, "exit": None}
    assert proche(trace(page, cid)["fin"], fin, 1.5)                                         # l'extrémité reste à sa place
    annuler(page)
    enregistrer(page)
    k = bouts_sur_les_sites(page, pid, cid)
    assert k["end"]["elementId"] == "sh-ell"


def test_dupliquer_copier_coller_un_connecteur_et_dupliquer_la_slide(atelier):
    page, pid = atelier
    avant = els(page, pid)
    cid = relier(page, pid, "sh-rect", "sh-ell")
    choisir_trace(page, cid)
    page.keyboard.press("Control+d")                                                        # copie seule : détachée, même tracé décalé
    enregistrer(page)
    choisir_trace(page, cid)
    page.keyboard.press("Control+c")
    page.keyboard.press("Control+v")
    enregistrer(page)
    e = els(page, pid)
    copies = [k for k in e if k not in avant and k != cid]
    assert len(copies) == 2
    for c in copies:
        k = e[c]["content"]["connector"]
        assert k["start"]["elementId"] is None and k["end"]["elementId"] is None and k["route"] == "elbow"
    assert e[cid]["content"]["connector"]["start"]["elementId"] == "sh-rect"               # l'original reste attaché
    commande(page, 0, "Dupliquer la slide")   # TASK 27 : menu des miniatures (bouton du ruban retiré)
    enregistrer(page)
    p = serveur(page, pid)
    assert len(p["slides"]) == 2
    s2 = {x["elementId"]: x for x in p["slides"][1]["elements"]}
    lien = next(x for x in s2.values() if x["name"] == e[cid]["name"] and x["content"]["connector"]["start"]["elementId"])
    k = lien["content"]["connector"]
    assert k["start"]["elementId"] in s2 and k["end"]["elementId"] in s2                    # reliés aux COPIES de la slide 2
    assert s2[k["start"]["elementId"]]["name"] == "sh-rect" and s2[k["end"]["elementId"]]["name"] == "sh-ell"


def test_plusieurs_connecteurs_sur_le_meme_objet_suivent_ensemble(atelier):
    page, pid = atelier
    c1 = relier(page, pid, "sh-rect", "sh-ell", "Connecteur droit")
    c2 = relier(page, pid, "sh-rect", "el-txt", "Connecteur courbe avec flèche")
    assert "C" in trace(page, c2)["d"]
    x, y = centre(page, "sh-rect")
    glisser(page, (x, y), (x + 40, y - 60))
    enregistrer(page)
    for c in (c1, c2):
        k = bouts_sur_les_sites(page, pid, c)
        assert k["start"]["elementId"] == "sh-rect"


def test_trace_fleches_rotation_refusee_et_selection_mixte(atelier):
    page, pid = atelier
    cid = relier(page, pid, "sh-rect", "sh-ell", "Connecteur droit")
    choisir_trace(page, cid)
    format_forme(page)
    liste(page, "Tracé du connecteur").select_option("curved")
    liste(page, "Flèche au début").select_option("triangle")
    liste(page, "Flèche à la fin").select_option("triangle")
    enregistrer(page)
    e = els(page, pid)[cid]
    assert e["content"]["connector"]["route"] == "curved" and (e["style"]["arrowStart"], e["style"]["arrowEnd"]) == ("triangle", "triangle")
    assert "C" in trace(page, cid)["d"] and noeud(page, cid).locator(".dm-workspace-connector__head").count() == 2
    bouts_sur_les_sites(page, pid, cid)
    liste(page, "Flèche au début").select_option("none")
    enregistrer(page)
    assert "arrowStart" not in els(page, pid)[cid]["style"]
    choisir_trace(page, cid)
    format_forme(page)
    assert page.locator(f"{RUBAN} input[aria-label='Rotation (°)']").is_disabled()
    assert noeud(page, cid).locator(".dm-workspace-handle--rotate").count() == 0
    assert liste(page, "Type de forme").is_disabled() and liste(page, "Transparence du remplissage").is_disabled()
    choisir(page, "sh-rect")                                                                # forme pleine : réglages du connecteur grisés
    format_forme(page)
    assert liste(page, "Tracé du connecteur").is_disabled()


# -- C. Texte dans une forme -------------------------------------------------------------------------------------------

def saisir(page, eid, *lignes):
    noeud(page, eid).dblclick()
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] .dm-workspace-text__inner[contenteditable]")
    for i, t in enumerate(lignes):
        if i:
            page.keyboard.press("Enter")
        page.keyboard.type(t)


def test_texte_dans_une_forme_double_clic_multiligne_alignements_annuler_recharger(atelier):
    page, pid = atelier
    avant = els(page, pid)
    choisir(page, "sh-rect")
    saisir(page, "sh-rect", "Ligne un", "Ligne deux")
    page.keyboard.press("Escape")
    enregistrer(page)
    e = els(page, pid)["sh-rect"]
    assert e["content"]["text"] == "Ligne un\nLigne deux" and len(e["content"]["paragraphs"]) == 2
    assert (e["style"]["align"], e["style"]["verticalAlign"], e["style"]["fontSizePt"]) == ("center", "middle", 18)
    assert e["layout"] == avant["sh-rect"]["layout"] and e["content"]["shapeType"] == "rect"
    inner = noeud(page, "sh-rect").locator(".dm-workspace-shape__text .dm-workspace-text__inner")
    assert inner.inner_text() == "Ligne un\nLigne deux" and inner.evaluate("n => getComputedStyle(n).textAlign") == "center"
    assert noeud(page, "sh-rect").locator(".dm-workspace-shape").count() == 1               # la forme reste dessinée dessous
    # alignements depuis le ruban (forme sélectionnée, toute la zone)
    choisir(page, "sh-rect")
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(RUBAN).get_by_role("button", name="Aligner à droite", exact=True).click()
    enregistrer(page)
    assert els(page, pid)["sh-rect"]["style"]["align"] == "right"
    assert inner.evaluate("n => getComputedStyle(n).textAlign") == "right"
    # gras sur un mot pendant l'édition (même éditeur que les zones de texte)
    noeud(page, "sh-rect").dblclick()
    page.keyboard.press("Control+Home")
    page.keyboard.press("Shift+End")
    page.keyboard.press("Control+b")
    page.keyboard.press("Escape")
    enregistrer(page)
    p0 = els(page, pid)["sh-rect"]["content"]["paragraphs"][0]
    assert p0["runs"][0]["style"].get("bold") is True and p0["runs"][0]["text"] == "Ligne un"
    annuler(page)                                                                           # la session d'édition = un pas
    enregistrer(page)
    assert not els(page, pid)["sh-rect"]["content"]["paragraphs"][0]["runs"][0]["style"].get("bold")
    annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='sh-rect']")
    assert noeud(page, "sh-rect").locator(".dm-workspace-text__inner").inner_text() == "Ligne un\nLigne deux"
    assert noeud(page, "sh-rect").locator(".dm-workspace-text__inner [style*='font-weight']").count() >= 1
    intacts(avant, els(page, pid), "sh-rect")


def test_texte_d_une_forme_dessinee_suit_rotation_deplacement_duplication(atelier):
    page, pid = atelier
    avant = els(page, pid)
    inserer(page, "Flèche droite")
    enregistrer(page)
    fid = nouveaux(page, pid, avant)[0]
    saisir(page, fid, "Étape 1")
    page.keyboard.press("Escape")
    enregistrer(page)
    choisir(page, fid)
    format_forme(page)
    champ = page.locator(f"{RUBAN} input[aria-label='Rotation (°)']")
    champ.fill("30")
    champ.press("Enter")
    x, y = centre(page, fid)
    glisser(page, (x, y), (x + 50, y + 30))
    enregistrer(page)
    e = els(page, pid)[fid]
    assert e["layout"]["rotation"] == 30 and e["content"]["text"] == "Étape 1"
    assert "rotate(30deg)" in noeud(page, fid).evaluate("n => n.style.transform")
    assert noeud(page, fid).locator(".dm-workspace-text__inner").inner_text() == "Étape 1"   # le texte est dans la forme qui tourne
    choisir(page, fid)
    page.keyboard.press("Control+d")
    enregistrer(page)
    copie = [k for k in nouveaux(page, pid, avant) if k != fid][0]
    c = els(page, pid)[copie]
    assert c["content"] == e["content"] and c["style"] == e["style"]
    assert noeud(page, copie).locator(".dm-workspace-text__inner").inner_text() == "Étape 1"


def test_vider_le_texte_rend_la_forme_d_origine_et_ligne_sans_texte(atelier):
    page, pid = atelier
    avant = els(page, pid)
    choisir(page, "sh-ell")
    saisir(page, "sh-ell", "Provisoire")
    page.keyboard.press("Escape")
    enregistrer(page)
    assert els(page, pid)["sh-ell"]["content"]["text"] == "Provisoire"
    noeud(page, "sh-ell").dblclick()
    page.keyboard.press("Control+a")
    page.keyboard.press("Delete")
    page.keyboard.press("Escape")
    enregistrer(page)
    assert els(page, pid)["sh-ell"] == avant["sh-ell"]                                        # texte et style de zone retirés
    choisir(page, "sh-line")                                                                 # une ligne ne porte pas de texte
    noeud(page, "sh-line").dblclick()
    assert page.locator("[data-dm-element-id='sh-line'] [contenteditable]").count() == 0
    intacts(avant, els(page, pid))
