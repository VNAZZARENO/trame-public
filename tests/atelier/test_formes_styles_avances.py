"""T05.23 — styles avancés des formes dans la vraie application Trame (Edge) : contours continus, en tirets, pointillés,
sans contour ; transparence du contour indépendante de celle du remplissage ; épaisseurs et couleurs aux limites ;
galerie des styles rapides ; multisélection ; duplication ; reproduire la mise en forme ; zoom.

Chaque scénario lit le RENDU réel (styles calculés du navigateur), le JSON enregistré par le serveur (PUT réel, aucune
reprise), l'annulation / le rétablissement en un pas, le rechargement, et vérifie que la géométrie, le contenu, les
identifiants et les liaisons (tableau et graphique reliés au faux DataLoader) ne changent pas.
"""
import re

import pytest

from aides_ruban import choisir_couleur, ouvrir_palette
from test_formes_rotation_styles import atelier, choisir, els, enregistrer, sans_geometrie  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, noeud

RUBAN = ".dm-workspace-ribbon"
MENU = ".dm-workspace-menu:not(.dm-anim-sortie)"
AUTRES = ("el-tab", "el-courbe", "el-img", "el-txt", "sh-line", "sh-import")   # objets que les scénarios ne visent pas
MULTI = "d’autres objets que des formes"


def format_forme(page):
    page.get_by_role("tab", name="Format de la forme", exact=True).click()


def liste(page, libelle):
    return page.locator(RUBAN).locator(f"select[aria-label='{libelle}']")


def rendu(page, eid):
    """Styles calculés du dessin de la forme (div bordée, ou trait SVG d'une ligne) et échelle de la slide (px par pt)."""
    return noeud(page, eid).evaluate("""n => {
      const s = getComputedStyle(n.closest('.dm-workspace-slide')).getPropertyValue('--dm-workspace-scale');
      const f = n.querySelector('.dm-workspace-shape'), l = n.querySelector('svg line');
      if (l) { const c = getComputedStyle(l); return {scale: parseFloat(s), width: parseFloat(c.strokeWidth), dash: c.strokeDasharray,
        opacity: parseFloat(c.strokeOpacity), color: c.stroke}; }
      const c = getComputedStyle(f);
      return {scale: parseFloat(s), style: c.borderTopStyle, width: parseFloat(c.borderTopWidth), color: c.borderTopColor,
        background: c.backgroundColor}; }""")


def alpha(couleur):
    """Opacité d'une couleur calculée : rgb(…) = 1, rgba(r, g, b, a), color(srgb r g b / a)."""
    m = re.search(r"/\s*([\d.]+)\s*\)$", couleur) or re.search(r"rgba\([^)]*,\s*([\d.]+)\)$", couleur)
    return float(m.group(1)) if m else 1.0


def galerie(page):
    page.locator(RUBAN).get_by_role("button", name="Styles rapides").click()
    menu = page.locator(MENU)
    menu.wait_for()
    return menu


def style_rapide(page, libelle):
    galerie(page).get_by_role("menuitem", name=libelle, exact=True).click()


def intacts(avant, apres, *exclus):
    """Tout ce qui n'est pas visé est strictement identique (contenus, styles, liaisons, identifiants, géométrie)."""
    for k in avant:
        if k not in exclus:
            assert apres[k] == avant[k], k


# -- A. Types de contour ---------------------------------------------------------------------------------------------

def test_chaque_type_de_contour_rendu_enregistre_et_recharge(atelier):
    page, pid = atelier
    avant = els(page, pid)
    choisir(page, "sh-rect")
    format_forme(page)
    for valeur, css in (("dashed", "dashed"), ("dotted", "dotted"), ("solid", "solid")):
        liste(page, "Style du trait").select_option(valeur)
        assert rendu(page, "sh-rect")["style"] == css, valeur                            # rendu immédiat
        assert liste(page, "Style du trait").input_value() == valeur                     # ruban à jour
        enregistrer(page)
        st = els(page, pid)["sh-rect"]["style"]
        if valeur == "solid":
            assert "strokeDash" not in st                                                 # continu = clé absente (anciens JSON)
        else:
            assert st["strokeDash"] == valeur
        assert {k: v for k, v in st.items() if k != "strokeDash"} == avant["sh-rect"]["style"]
    liste(page, "Style du trait").select_option("dotted")
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='sh-rect']")
    assert rendu(page, "sh-rect")["style"] == "dotted"                                    # après rechargement
    # aucun contour : plus de trait dessiné ; tirets et transparence du contour désactivés, avec la raison
    choisir(page, "sh-rect")
    format_forme(page)
    ouvrir_palette(page, "Couleur du contour").get_by_role("button", name="Sans contour", exact=True).click()
    r = rendu(page, "sh-rect")
    assert r["style"] == "none" or r["width"] == 0, r
    for libelle in ("Style du trait", "Transparence du contour"):
        assert liste(page, libelle).is_disabled() and "couleur de contour" in liste(page, libelle).get_attribute("title")
    enregistrer(page)
    e = els(page, pid)["sh-rect"]
    assert e["style"]["stroke"] is None and e["layout"] == avant["sh-rect"]["layout"] and e["content"] == avant["sh-rect"]["content"]
    intacts(avant, els(page, pid), "sh-rect")


def test_ligne_tirets_transparence_et_epaisseur_qui_suit_le_zoom(atelier):
    page, pid = atelier
    avant = els(page, pid)
    choisir(page, "sh-line")
    format_forme(page)
    liste(page, "Style du trait").select_option("dashed")
    liste(page, "Transparence du contour").select_option("0.5")
    liste(page, "Épaisseur du contour").select_option("3")
    r = rendu(page, "sh-line")
    assert r["dash"] not in ("none", "") and abs(r["opacity"] - 0.5) < 1e-6, r
    assert abs(r["width"] - max(1, 3 * r["scale"])) < 0.05, r                            # 3 pt à l'échelle de la slide
    enregistrer(page)
    st = els(page, pid)["sh-line"]["style"]
    assert (st["strokeDash"], st["strokeOpacity"], st["strokeWidthPt"]) == ("dashed", 0.5, 3)
    # zoom : le trait de la ligne et le contour d'une forme gardent leur épaisseur en pt de slide (contour de 4 pt :
    # Edge arrondit l'épaisseur d'une bordure au pixel inférieur, 1 pt à 150 % = 1,5 px s'afficherait 1 px)
    choisir(page, "sh-rect")
    format_forme(page)
    liste(page, "Épaisseur du contour").select_option("4")
    page.get_by_role("tab", name="Affichage", exact=True).click()
    page.locator(RUBAN).get_by_role("button", name="100 %", exact=True).click()
    base_ligne, base_forme = rendu(page, "sh-line"), rendu(page, "sh-rect")
    page.locator(RUBAN).get_by_role("button", name="Zoom avant", exact=True).click()
    page.locator(RUBAN).get_by_role("button", name="Zoom avant", exact=True).click()
    zoom_ligne, zoom_forme = rendu(page, "sh-line"), rendu(page, "sh-rect")
    assert zoom_ligne["scale"] > base_ligne["scale"] * 1.4, (base_ligne, zoom_ligne)
    assert abs(zoom_ligne["width"] / base_ligne["width"] - zoom_ligne["scale"] / base_ligne["scale"]) < 0.05
    assert abs(zoom_forme["width"] - 4 * zoom_forme["scale"]) < 1 and abs(base_forme["width"] - 4 * base_forme["scale"]) < 1
    assert zoom_forme["width"] > base_forme["width"], (base_forme, zoom_forme)
    intacts(avant, els(page, pid), "sh-line", "sh-rect")
    assert els(page, pid)["sh-line"]["layout"] == avant["sh-line"]["layout"]


# -- B. Transparences indépendantes ---------------------------------------------------------------------------------

def test_transparence_du_contour_et_du_remplissage_independantes(atelier):
    page, pid = atelier
    avant = els(page, pid)
    choisir(page, "sh-rect")
    format_forme(page)
    liste(page, "Transparence du remplissage").select_option("0.5")
    liste(page, "Transparence du contour").select_option("0.25")
    r = rendu(page, "sh-rect")
    assert abs(alpha(r["background"]) - 0.5) < 0.01 and abs(alpha(r["color"]) - 0.25) < 0.01, r
    enregistrer(page)
    st = els(page, pid)["sh-rect"]["style"]
    assert st == {**avant["sh-rect"]["style"], "fillOpacity": 0.5, "strokeOpacity": 0.25}
    liste(page, "Transparence du remplissage").select_option("0.9")                       # le contour garde la sienne
    assert abs(alpha(rendu(page, "sh-rect")["color"]) - 0.25) < 0.01
    liste(page, "Transparence du contour").select_option("1")                             # 0 % : clé retirée
    enregistrer(page)
    st = els(page, pid)["sh-rect"]["style"]
    assert st == {**avant["sh-rect"]["style"], "fillOpacity": 0.9} and alpha(rendu(page, "sh-rect")["color"]) == 1
    annuler(page)                                                                         # un réglage = un pas
    enregistrer(page)
    assert els(page, pid)["sh-rect"]["style"]["strokeOpacity"] == 0.25
    annuler(page, "Control+y")
    enregistrer(page)
    assert "strokeOpacity" not in els(page, pid)["sh-rect"]["style"]
    intacts(avant, els(page, pid), "sh-rect")


# -- Valeurs limites ---------------------------------------------------------------------------------------------------

def test_epaisseurs_et_couleurs_aux_limites(atelier):
    page, pid = atelier
    avant = els(page, pid)
    choisir(page, "sh-import")                                                            # importée : sans contour, 0 pt
    format_forme(page)
    assert liste(page, "Style du trait").is_disabled()
    liste(page, "Épaisseur du contour").select_option("0.5")                              # épaisseur sans couleur : contour par défaut
    r = rendu(page, "sh-import")
    assert r["style"] == "solid" and r["width"] > 0, r                                     # visible
    enregistrer(page)
    st = els(page, pid)["sh-import"]["style"]
    assert (st["stroke"], st["strokeWidthPt"]) == ("#24528F", 0.5)
    liste(page, "Épaisseur du contour").select_option("6")
    choisir_couleur(page, "Couleur du contour", "#000000")
    assert abs(rendu(page, "sh-import")["width"] - 6 * rendu(page, "sh-import")["scale"]) < 0.6
    choisir_couleur(page, "Remplissage", "#ffffff")
    enregistrer(page)
    st = els(page, pid)["sh-import"]["style"]
    assert (st["stroke"], st["fill"], st["strokeWidthPt"]) == ("#000000", "#FFFFFF", 6)
    r = rendu(page, "sh-import")
    assert r["color"] in ("rgb(0, 0, 0)",) and r["background"] == "rgb(255, 255, 255)", r
    liste(page, "Transparence du contour").select_option("0.1")                           # 90 % : le minimum proposé reste visible
    assert abs(alpha(rendu(page, "sh-import")["color"]) - 0.1) < 0.01
    assert [o for o in liste(page, "Transparence du contour").locator("option").all_inner_texts()] == ["0 %", "10 %", "25 %", "50 %", "75 %", "90 %"]
    enregistrer(page)
    e = els(page, pid)["sh-import"]
    assert e["layout"] == avant["sh-import"]["layout"] and e["content"] == avant["sh-import"]["content"]
    intacts(avant, els(page, pid), "sh-import")


# -- C. Styles rapides -------------------------------------------------------------------------------------------------

def test_galerie_apercus_application_retrait_annuler_retablir(atelier):
    page, pid = atelier
    choisir(page, "sh-rect")
    format_forme(page)
    champ = page.locator(f"{RUBAN} input[aria-label='Rotation (°)']")
    champ.fill("30")
    champ.press("Enter")
    enregistrer(page)
    avant = els(page, pid)
    menu = galerie(page)
    assert "dm-workspace-menu--gallery" in menu.get_attribute("class")
    items = menu.get_by_role("menuitem")
    assert items.count() == 13 and menu.locator(".dm-workspace-qs-preview .dm-workspace-shape").count() == 13
    apercu = lambda nom: menu.get_by_role("menuitem", name=nom, exact=True).locator(".dm-workspace-shape").evaluate(
        "n => { const c = getComputedStyle(n); return {style: c.borderTopStyle, color: c.borderTopColor, background: c.backgroundColor}; }")
    assert apercu("Contour en tirets (bleu)")["style"] == "dashed"
    assert apercu("Contour pointillé (ardoise)")["style"] == "dotted"
    assert abs(alpha(apercu("Marine translucide")["background"]) - 0.25) < 0.01 and abs(alpha(apercu("Marine translucide")["color"]) - 0.5) < 0.01
    page.keyboard.press("ArrowRight")                                                     # navigation au clavier dans la grille
    assert page.evaluate("document.activeElement.textContent") == "Bleu clair"
    page.keyboard.press("Escape")
    style_rapide(page, "Contour en tirets (bleu)")
    assert rendu(page, "sh-rect")["style"] == "dashed"
    enregistrer(page)
    tirets = els(page, pid)["sh-rect"]
    assert tirets["style"] == {"fill": "#DCE6F5", "stroke": "#24528F", "strokeWidthPt": 1, "strokeDash": "dashed"}
    style_rapide(page, "Marine translucide")
    r = rendu(page, "sh-rect")
    assert r["style"] == "solid" and abs(alpha(r["background"]) - 0.25) < 0.01 and abs(alpha(r["color"]) - 0.5) < 0.01
    enregistrer(page)
    marine = {"fill": "#1D4274", "stroke": "#1D4274", "strokeWidthPt": 1, "fillOpacity": 0.25, "strokeOpacity": 0.5}
    e = els(page, pid)["sh-rect"]
    assert e["style"] == marine
    assert e["layout"] == avant["sh-rect"]["layout"] and e["layout"]["rotation"] == 30   # géométrie et rotation conservées
    assert sans_geometrie(e) == {**sans_geometrie(avant["sh-rect"]), "style": marine}     # contenu, identifiants intacts
    annuler(page)                                                                         # un style rapide = un pas
    enregistrer(page)
    assert els(page, pid)["sh-rect"]["style"] == tirets["style"]
    annuler(page, "Control+y")
    enregistrer(page)
    assert els(page, pid)["sh-rect"]["style"] == marine
    choisir(page, "sh-rect")
    style_rapide(page, "Style par défaut")                                                # retrait : style d'une forme insérée
    enregistrer(page)
    assert els(page, pid)["sh-rect"]["style"] == {"fill": "#DCE6F5", "stroke": "#24528F", "strokeWidthPt": 1}
    page.reload()
    page.wait_for_selector("[data-dm-element-id='sh-rect']")
    assert rendu(page, "sh-rect")["style"] == "solid" and alpha(rendu(page, "sh-rect")["background"]) == 1
    intacts(avant, els(page, pid), "sh-rect")
    # une ligne : styles rapides affichés mais désactivés, avec la raison
    choisir(page, "sh-line")
    menu = galerie(page)
    assert all(menu.get_by_role("menuitem").nth(i).is_disabled() for i in range(13))
    assert "ligne" in menu.get_by_role("menuitem").first.get_attribute("title")


# -- D. Sélections -----------------------------------------------------------------------------------------------------

def test_multiselection_de_formes_en_un_seul_pas_et_refus_explicite_d_une_selection_mixte(atelier):
    page, pid = atelier
    avant = els(page, pid)
    choisir(page, "sh-rect")
    noeud(page, "sh-ell").click(modifiers=["Control"])
    format_forme(page)
    liste(page, "Style du trait").select_option("dotted")
    liste(page, "Transparence du contour").select_option("0.5")
    style_rapide(page, "Or")
    for eid in ("sh-rect", "sh-ell"):
        assert rendu(page, eid)["style"] == "solid" and rendu(page, eid)["background"] == "rgb(204, 144, 23)", eid
    enregistrer(page)
    e = els(page, pid)
    for eid in ("sh-rect", "sh-ell"):
        assert e[eid]["style"] == {"fill": "#CC9017", "stroke": "#9A6C10", "strokeWidthPt": 1}, eid
        assert e[eid]["layout"] == avant[eid]["layout"] and e[eid]["content"] == avant[eid]["content"]
    annuler(page)                                                                         # deux formes, un seul pas
    enregistrer(page)
    e = els(page, pid)
    for eid in ("sh-rect", "sh-ell"):
        assert e[eid]["style"] == {**avant[eid]["style"], "strokeDash": "dotted", "strokeOpacity": 0.5}, eid
    # sélection mixte (texte + forme principale) : réglages désactivés avec la raison, rien n'est modifié
    avant_mixte = els(page, pid)
    choisir(page, "el-txt")
    noeud(page, "sh-rect").click(modifiers=["Control"])
    format_forme(page)
    for libelle in ("Style du trait", "Transparence du contour", "Épaisseur du contour", "Transparence du remplissage"):
        assert liste(page, libelle).is_disabled() and MULTI in liste(page, libelle).get_attribute("title"), libelle
    assert page.locator(RUBAN).get_by_role("button", name="Styles rapides").is_disabled()
    page.get_by_role("tab", name="Accueil", exact=True).click()
    for groupe in ("Remplissage", "Contour"):
        assert page.locator(f"{RUBAN} [role=group][aria-label='{groupe}'] .dm-workspace-color__main").is_disabled(), groupe
    assert not re.search("non enregistr", page.locator("[data-ref=saveText]").text_content() or "", re.I)   # rien de modifié
    assert els(page, pid) == avant_mixte
    intacts(avant, els(page, pid), "sh-rect", "sh-ell")


def test_duplication_et_reproduire_la_mise_en_forme(atelier):
    page, pid = atelier
    avant = els(page, pid)
    choisir(page, "sh-rect")
    format_forme(page)
    liste(page, "Style du trait").select_option("dashed")
    liste(page, "Transparence du contour").select_option("0.75")
    stylee = {**avant["sh-rect"]["style"], "strokeDash": "dashed", "strokeOpacity": 0.75}
    # reproduire la mise en forme : tirets et transparence recopiés ; une source sans ces clés les retire (défaut)
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(RUBAN).get_by_role("button", name="Reproduire la mise en forme").click()
    noeud(page, "sh-ell").click()
    enregistrer(page)
    assert els(page, pid)["sh-ell"]["style"] == els(page, pid)["sh-rect"]["style"] == stylee
    assert rendu(page, "sh-ell")["style"] == "dashed"
    choisir(page, "sh-import")
    page.locator(RUBAN).get_by_role("button", name="Reproduire la mise en forme").click()
    noeud(page, "sh-ell").click()
    enregistrer(page)
    assert els(page, pid)["sh-ell"]["style"] == avant["sh-import"]["style"]
    assert rendu(page, "sh-ell")["style"] == "none" or rendu(page, "sh-ell")["width"] == 0
    # duplication : la copie garde tirets et transparence, enregistrés et dessinés
    choisir(page, "sh-rect")
    page.keyboard.press("Control+d")
    enregistrer(page)
    e = els(page, pid)
    copies = [k for k in e if k not in avant]
    assert len(copies) == 1 and e[copies[0]]["style"] == e["sh-rect"]["style"] == stylee
    assert rendu(page, copies[0])["style"] == "dashed" and abs(alpha(rendu(page, copies[0])["color"]) - 0.75) < 0.01
    intacts(avant, els(page, pid), "sh-rect", "sh-ell")
