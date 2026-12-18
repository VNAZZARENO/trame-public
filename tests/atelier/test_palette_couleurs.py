"""Correction 6 — palette de couleurs intégrée au ruban, à la manière d'Excel / PowerPoint (Edge, vraie application).

Couleurs du thème et variantes, standard, récentes, « aucune » selon la propriété, « Autres couleurs… » (HEX) ; dernière
couleur mémorisée PAR FAMILLE (texte, remplissage, bordure) et réappliquée d'un clic ; états mixtes honnêtes ; une
opération d'historique par application ; aucune valeur ni liaison financière touchée. Données synthétiques.
"""
import pytest

from aides_ruban import RUBAN, choisir_couleur, derniere_couleur, ouvrir_palette
from test_panneau_donnees import trame  # noqa: F401
from test_personnalisation import enregistrer
from test_task07_avance import atelier, el_serveur, td, valeurs_et_liaisons  # noqa: F401


def onglet(page, nom):
    page.locator(RUBAN).get_by_role("tab", name=nom, exact=True).click()


def bouton(page, nom):
    return page.locator(RUBAN).get_by_role("button", name=nom, exact=True)


def pastille(page, hexa):
    return page.locator(f".dm-palette .dm-palette__sw[data-color='{hexa}']").first


def fond(page, r, c):
    return td(page, r, c).evaluate("n => n.style.background")


def test_couleur_predefinie_puis_derniere_couleur_en_un_clic(atelier):
    page, pid = atelier
    td(page, "r1", "c1").click()
    onglet(page, "Accueil")
    palette = ouvrir_palette(page, "Remplissage")
    assert palette.get_by_text("Couleurs du thème").count() == 1 and palette.get_by_text("Couleurs standard").count() == 1
    assert palette.locator(".dm-palette__sw").count() == 70, "10 couleurs du thème × 6 rangées + 10 standard"
    assert "Or" in pastille(page, "#CC9017").get_attribute("title") and "#CC9017" in pastille(page, "#CC9017").get_attribute("title")
    pastille(page, "#CC9017").click()                       # un clic : appliquée, palette fermée
    assert page.locator(".dm-palette").count() == 0
    assert fond(page, "r1", "c1").startswith("rgb(204, 144, 23)")
    assert derniere_couleur(page, "Remplissage") == "#CC9017", "le bouton montre la dernière couleur choisie"
    td(page, "r3", "c3").click()                            # autre cellule : la préférence ne suit pas sa couleur
    assert derniere_couleur(page, "Remplissage") == "#CC9017"
    bouton(page, "Remplissage").click()                     # partie principale : réapplique d'un seul clic
    assert fond(page, "r3", "c3").startswith("rgb(204, 144, 23)")
    enregistrer(page)
    cs = el_serveur(page, pid, "el-tab")["style"]["cellStyles"]
    assert cs["r1"]["c1"] == {"background": "#CC9017"} and cs["r3"]["c3"] == {"background": "#CC9017"}


def test_memoires_independantes_texte_remplissage_bordures_et_persistance_locale(atelier):
    page, pid = atelier
    td(page, "r2", "c1").click()
    onglet(page, "Accueil")
    ouvrir_palette(page, "Couleur du texte")
    pastille(page, "#028282").click()
    ouvrir_palette(page, "Remplissage")
    pastille(page, "#FFC000").click()
    bouton(page, "Style des bordures").click()              # crayon des bordures : même palette, mémoire « bordure »
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem").filter(has_text="Couleur du trait").click()
    pastille(page, "#96174B").click()
    assert (derniere_couleur(page, "Couleur du texte"), derniere_couleur(page, "Remplissage")) == ("#028282", "#FFC000")
    bouton(page, "Bordures").click()
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name="Toutes les bordures", exact=True).click()
    enregistrer(page)
    c = el_serveur(page, pid, "el-tab")["style"]["cellStyles"]["r2"]["c1"]
    assert c["color"] == "#028282" and c["background"] == "#FFC000" and c["borders"]["top"]["color"] == "#96174B"
    page.reload()                                           # préférences gardées dans ce navigateur (pas dans le projet)
    page.wait_for_selector("[data-dm-element-id='el-tab'] td")
    td(page, "r1", "c1").click()
    onglet(page, "Accueil")
    assert (derniere_couleur(page, "Couleur du texte"), derniere_couleur(page, "Remplissage")) == ("#028282", "#FFC000")
    projet = page.evaluate("id => fetch('api/projets/' + id).then(r => r.text())", pid)
    assert "dm-ruban-couleurs" not in projet and "recent" not in projet, "rien dans le JSON du projet"


def test_couleur_personnalisee_hex_recente_et_valeur_exacte(atelier):
    page, pid = atelier
    td(page, "r3", "c1").click()
    onglet(page, "Accueil")
    palette = ouvrir_palette(page, "Remplissage")
    palette.get_by_role("button", name="Autres couleurs…", exact=True).click()
    champ = palette.locator(".dm-palette__hex")
    champ.fill("#12AB3")                                     # invalide : refusée, rien n'est appliqué
    champ.press("Enter")
    assert "6 chiffres hexadécimaux" in palette.locator(".dm-palette__err").inner_text() and fond(page, "r3", "c1") == ""
    champ.fill("12ab3c")                                    # sans « # », minuscules : normalisée
    champ.press("Enter")
    assert fond(page, "r3", "c1").startswith("rgb(18, 171, 60)")
    palette = ouvrir_palette(page, "Remplissage")
    recentes = palette.locator(".dm-palette__grid[aria-label='Couleurs récentes'] .dm-palette__sw")
    assert recentes.count() == 1 and recentes.first.get_attribute("data-color") == "#12AB3C"
    assert pastille(page, "#12AB3C").get_attribute("aria-current") == "true", "couleur de la cellule repérée"
    page.keyboard.press("Escape")
    assert page.locator(".dm-palette").count() == 0
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab'] td")
    assert el_serveur(page, pid, "el-tab")["style"]["cellStyles"]["r3"]["c1"] == {"background": "#12AB3C"}, "valeur exacte"
    assert fond(page, "r3", "c1").startswith("rgb(18, 171, 60)")


def test_plage_un_seul_annuler_etat_mixte_et_liaisons_intactes(atelier):
    page, pid = atelier
    avant = valeurs_et_liaisons(el_serveur(page, pid, "el-tab"))
    td(page, "r1", "c1").click()
    td(page, "r2", "c3").click(modifiers=["Shift"])          # 6 cellules dont la cellule RELIÉE r1/c2
    onglet(page, "Accueil")
    choisir_couleur(page, "Remplissage", "#DCE6F5")
    assert all(fond(page, r, c).startswith("rgb(220, 230, 245)") for r in ("r1", "r2") for c in ("c1", "c2", "c3"))
    page.keyboard.press("Control+z")                         # une seule opération
    assert all(fond(page, r, c) == "" for r in ("r1", "r2") for c in ("c1", "c2", "c3"))
    page.keyboard.press("Control+y")
    td(page, "r1", "c1").click()
    ouvrir_palette(page, "Remplissage")
    pastille(page, "#FFFF00").click()                       # r1/c1 jaune, les autres bleu clair
    td(page, "r1", "c1").click()
    td(page, "r1", "c2").click(modifiers=["Shift"])
    assert "plusieurs couleurs" in page.locator(RUBAN).get_by_role("button", name="Remplissage : choisir une couleur").get_attribute("title")
    palette = ouvrir_palette(page, "Remplissage")
    assert "Plusieurs couleurs dans la sélection" in palette.inner_text() and palette.locator("[aria-current=true]").count() == 0, "jamais la première au hasard"
    page.keyboard.press("Escape")
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert valeurs_et_liaisons(e) == avant, "valeurs et liaison reliée intactes"
    assert e["style"]["cellStyles"]["r1"]["c2"] == {"background": "#DCE6F5"}


def test_aucun_remplissage_seulement_si_la_propriete_le_permet(atelier):
    page, pid = atelier
    td(page, "r1", "c1").click()
    td(page, "r1", "c1").click(modifiers=["Alt"])            # P5: le fond de base du tableau peut aussi etre retire
    onglet(page, "Accueil")
    assert ouvrir_palette(page, "Remplissage").locator(".dm-palette__none").count() == 1
    page.keyboard.press("Escape")
    td(page, "r2", "c2").click()
    ouvrir_palette(page, "Remplissage")
    pastille(page, "#FFC000").click()
    palette = ouvrir_palette(page, "Remplissage")
    palette.locator(".dm-palette__none").click()             # cellule : « Aucun remplissage » rend celui du tableau
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab")["style"]["cellStyles"] == {"r0": {c: {"format": {"kind": "text", "decimals": 0, "currency": None}} for c in ("c1", "c2", "c3")}}


def test_clavier_echap_et_clic_exterieur(atelier):
    page, pid = atelier
    td(page, "r1", "c3").click()
    onglet(page, "Accueil")
    ouvrir_palette(page, "Couleur du texte")
    assert page.evaluate("() => document.activeElement.classList.contains('dm-palette__sw')"), "focus dans la palette"
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowDown")
    choisie = page.evaluate("() => document.activeElement.getAttribute('data-color')")
    page.keyboard.press("Enter")
    assert page.locator(".dm-palette").count() == 0
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab")["style"]["cellStyles"]["r1"]["c3"] == {"color": choisie}
    ouvrir_palette(page, "Couleur du texte")
    page.mouse.click(5, 900)                                 # clic extérieur : fermée, rien appliqué
    assert page.locator(".dm-palette").count() == 0


@pytest.mark.parametrize("largeur, hauteur", [(1366, 768), (1440, 900), (1920, 1080)])
def test_palette_entierement_visible_aux_trois_resolutions(atelier, largeur, hauteur):
    page, _ = atelier
    page.set_viewport_size({"width": largeur, "height": hauteur})
    td(page, "r1", "c1").click()
    for nom, libelle in (("Accueil", "Couleur du texte"), ("Accueil", "Remplissage"), ("Disposition", "Texte de la ligne")):
        onglet(page, nom)
        palette = ouvrir_palette(page, libelle)
        palette.get_by_role("button", name="Autres couleurs…", exact=True).click()   # la plus grande hauteur
        b = palette.bounding_box()
        assert b["x"] >= 0 and b["y"] >= 0 and b["x"] + b["width"] <= largeur and b["y"] + b["height"] <= hauteur, (libelle, b)
        page.keyboard.press("Escape")
        deborde = page.evaluate("() => { const r = document.querySelector('.dm-workspace-ribbon__body'); return r.scrollWidth - r.clientWidth; }")
        assert deborde <= 1, (nom, deborde)
