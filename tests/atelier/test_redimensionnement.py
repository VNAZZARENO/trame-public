"""TASK 08 — largeur du panneau latéral réglable, dans la vraie application Trame (Edge).

Projet de test et faux DataLoader (séries FICTIVES) repris de test_panneau_donnees. La largeur est une
préférence du navigateur (localStorage) : elle ne doit jamais être écrite dans la présentation.
"""
import pytest

from test_panneau_donnees import CELLULE, CREER_PROJET, GRAPHE, bouton_ruban, element, ouvrir_donnees, remplacer, trame  # noqa: F401

CLE = "trame-largeur-panneau"


def _ouvrir(navigateur, adresse, largeur=1600, hauteur=900):
    contexte = navigateur.new_context(viewport={"width": largeur, "height": hauteur})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{adresse}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    projet, graphe, tableau = page.evaluate(CREER_PROJET, [GRAPHE, CELLULE])
    page.goto(f"{adresse}/projets/{projet}")
    page.wait_for_selector(f"[data-dm-element-id='{graphe}']")
    return contexte, page, {"projet": projet, "graphe": graphe, "tableau": tableau}, erreurs


@pytest.fixture
def atelier(navigateur, trame):  # noqa: F811
    contexte, page, ids, erreurs = _ouvrir(navigateur, trame)
    yield page, ids
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def boite(page, selecteur):
    return page.locator(selecteur).first.bounding_box()


def largeur(page):
    """Largeur du panneau une fois ses animations terminées (entrée par la droite, largeur de la colonne)."""
    page.evaluate("window.__stable = 0; window.__dernier = null")
    page.wait_for_function("""() => {
      const r = document.querySelector('.dm-workspace-panel').getBoundingClientRect();
      const v = r.x + '|' + r.width;
      window.__stable = window.__dernier === v ? window.__stable + 1 : 0;
      window.__dernier = v;
      return window.__stable >= 3;
    }""", polling=100, timeout=5000)
    return round(boite(page, ".dm-workspace-panel")["width"])


def glisser(page, dx):
    """Glisse la poignée de dx pixels ; renvoie la largeur attendue (bord droit − point lâché)."""
    largeur(page)                                                 # panneau immobile avant de saisir la poignée
    b = boite(page, ".atelier-poignee")
    x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    for i in range(1, 11):
        page.mouse.move(x + dx * i / 10, y)
    page.mouse.up()
    zone = boite(page, ".dm-workspace-main")
    return round(zone["x"] + zone["width"] - (x + dx))


def defaut(page):
    """Largeur par défaut de la colonne (jetons et media queries de workspace.css), sans préférence.
    P9-06 : la sidebar Données (tableaux, textes et désormais graphiques) a sa largeur par défaut, clamp(400px, 32vw, 600px)."""
    if page.locator(".dm-workspace-panel .dm-tdp").count():
        return round(page.evaluate("Math.min(600, Math.max(400, document.documentElement.clientWidth * 0.32))"))
    return round(page.evaluate("parseFloat(getComputedStyle(document.querySelector('.dm-workspace-root')).getPropertyValue('--dm-workspace-panel-w'))"))


def maximum(page):
    return page.evaluate("""() => {
      const m = document.querySelector('.dm-workspace-main'), t = m.querySelector('.dm-workspace-thumbs');
      return Math.max(340, Math.min(960, m.clientWidth - t.offsetWidth - 360));
    }""")


def stocke(page):
    return page.evaluate(f"localStorage.getItem('{CLE}')")


def test_glisser_elargit_puis_retrecit_et_la_slide_suit(atelier):
    page, ids = atelier
    ouvrir_donnees(page, ids["graphe"])
    assert largeur(page) == defaut(page)                          # largeur par défaut inchangée
    assert page.evaluate("document.querySelector('.dm-workspace-main').style.getPropertyValue('--dm-workspace-panel-w')") == ""
    toile = boite(page, ".dm-workspace-canvas")["width"]
    attendue = glisser(page, -200)
    assert abs(largeur(page) - attendue) <= 1
    assert abs(boite(page, ".dm-workspace-canvas")["width"] - (toile - (attendue - defaut(page)))) <= 3
    slide, zone = boite(page, ".dm-workspace-slide"), boite(page, ".dm-workspace-canvas")
    assert slide["x"] >= zone["x"] - 1 and slide["x"] + slide["width"] <= zone["x"] + zone["width"] + 1   # slide recadrée
    attendue = glisser(page, 120)
    assert abs(largeur(page) - attendue) <= 1
    assert stocke(page) == str(largeur(page))


def test_bornes_minimale_et_maximale(atelier):
    page, ids = atelier
    ouvrir_donnees(page, ids["graphe"])
    glisser(page, 300)                                            # au-delà du minimum, sans quitter la fenêtre
    assert largeur(page) == 340
    glisser(page, -2000)                                          # bien au-delà du maximum
    assert largeur(page) == maximum(page)
    assert boite(page, ".dm-workspace-canvas")["width"] >= 359    # la slide garde sa place
    poignee = page.locator(".atelier-poignee")
    assert poignee.get_attribute("aria-valuenow") == str(maximum(page))
    assert poignee.get_attribute("aria-valuemin") == "340"


def test_meme_largeur_pour_donnees_choix_et_personnaliser(atelier):
    page, ids = atelier
    ouvrir_donnees(page, ids["graphe"])
    attendue = glisser(page, -120)
    voulue = largeur(page)
    assert abs(voulue - attendue) <= 1
    remplacer(page)                                               # « Choix des données » (P9-07 : page Catalogue)
    assert largeur(page) == voulue                                # et non la largeur élargie par défaut
    assert page.locator(".atelier-poignee").is_visible()          # la poignée reste disponible pendant le choix
    page.locator(".dm-cdp .dm-tdp-foot [data-act=prev]").click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")
    assert largeur(page) == voulue
    bouton_ruban(page, "Personnaliser").click()
    assert largeur(page) == voulue


def test_sans_preference_les_largeurs_par_defaut_et_double_clic(atelier):
    page, ids = atelier
    ouvrir_donnees(page, ids["graphe"])
    remplacer(page)
    choix_defaut = largeur(page)
    # P9-07 : le choix se fait dans la sidebar Données, à sa largeur par défaut (celle des tableaux)
    assert choix_defaut == min(600, max(400, round(0.32 * page.evaluate("document.documentElement.clientWidth"))))
    glisser(page, 100)
    assert largeur(page) < choix_defaut
    page.locator(".atelier-poignee").dblclick()                   # retour à la largeur d'origine
    assert largeur(page) == choix_defaut
    assert stocke(page) is None


def test_largeur_conservee_apres_rechargement_sans_toucher_au_projet(atelier):
    page, ids = atelier
    avant = page.evaluate("id => fetch('api/projets/' + id).then(r => r.text())", ids["projet"])
    ouvrir_donnees(page, ids["graphe"])
    glisser(page, -140)
    voulue = largeur(page)
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['graphe']}']")
    ouvrir_donnees(page, ids["graphe"])
    assert largeur(page) == voulue
    apres = page.evaluate("id => fetch('api/projets/' + id).then(r => r.text())", ids["projet"])
    assert apres == avant                                         # la présentation n'est pas modifiée
    assert "largeur" not in apres and str(voulue) + "px" not in apres


def test_fenetre_reduite_puis_agrandie(atelier):
    page, ids = atelier
    ouvrir_donnees(page, ids["graphe"])
    # P9-06 : la sidebar des graphiques part de la largeur par défaut des tableaux (512 px ici, et non 380) : on vise 900 px
    attendue = glisser(page, -(900 - largeur(page)))
    voulue = largeur(page)
    assert abs(voulue - attendue) <= 1 and voulue > 800
    page.set_viewport_size({"width": 1100, "height": 800})
    reduite = largeur(page)
    assert reduite == maximum(page) and reduite < voulue          # bornée à la nouvelle fenêtre
    assert boite(page, ".dm-workspace-canvas")["width"] >= 359
    assert stocke(page) == str(voulue)                            # la préférence n'est pas écrasée
    page.set_viewport_size({"width": 1600, "height": 900})
    assert largeur(page) == voulue                                # retrouvée en agrandissant


def test_clavier_sans_effet_sur_la_slide(atelier):
    page, ids = atelier
    ouvrir_donnees(page, ids["graphe"])
    position = element(page, ids["graphe"]).evaluate("el => [el.style.left, el.style.top]")
    poignee = page.locator(".atelier-poignee")
    depart = largeur(page)
    poignee.focus()
    page.keyboard.press("ArrowLeft")
    assert largeur(page) == depart + 16
    page.keyboard.press("Shift+ArrowLeft")
    assert largeur(page) == depart + 80
    page.keyboard.press("ArrowRight")
    assert largeur(page) == depart + 64
    page.keyboard.press("Home")
    assert largeur(page) == 340
    page.keyboard.press("End")
    assert largeur(page) == maximum(page)
    page.keyboard.press("Delete")
    assert element(page, ids["graphe"]).count() == 1              # ni supprimé…
    assert element(page, ids["graphe"]).evaluate("el => [el.style.left, el.style.top]") == position   # …ni déplacé


@pytest.mark.parametrize("dimensions", [(1600, 900), (1366, 768)])
def test_largeur_minimale_sans_debordement_et_fonctions_intactes(navigateur, trame, dimensions):  # noqa: F811
    contexte, page, ids, erreurs = _ouvrir(navigateur, trame, *dimensions)
    try:
        ouvrir_donnees(page, ids["graphe"])
        glisser(page, 300)
        assert largeur(page) == 340
        remplacer(page)
        assert largeur(page) == 340
        panneau, zone, ruban = boite(page, ".dm-workspace-panel"), boite(page, ".dm-workspace-main"), boite(page, ".dm-workspace-ribbon")
        assert abs(panneau["x"] + panneau["width"] - (zone["x"] + zone["width"])) <= 1   # collé à droite
        assert panneau["y"] >= ruban["y"] + ruban["height"] - 1 and abs(panneau["height"] - zone["height"]) <= 1
        toile = boite(page, ".dm-workspace-canvas")
        assert toile["x"] + toile["width"] <= panneau["x"] + 1                            # aucun chevauchement
        assert page.evaluate("() => { const c = document.querySelector('.dm-cdp .dm-tdp-body'); return c.scrollWidth <= c.clientWidth + 1; }")
        recherche = page.locator(".dm-cdp [data-input=catalog-search]")
        assert boite(page, ".dm-cdp [data-input=catalog-search]")["width"] > 130
        recherche.fill("aquila")
        recherche.press("Enter")
        assert page.locator(".dm-cdp .dm-tdp-results tr[data-series] td:first-child strong").all_text_contents() == ["ZZAQ XX"]
        assert page.evaluate("""() => ['.dm-cdp .dm-tdp-body', '.dm-cdp .dm-tdp-results'].every(sel => {
          const n = document.querySelector(sel); return n.scrollWidth <= n.clientWidth + 1; })""")   # pas de défilement horizontal
        page.locator(".dm-cdp [data-universe=fixture_actions]").click()
        assert page.locator(".dm-cdp [data-universe=fixture_actions]").get_attribute("aria-pressed") == "true"
        page.locator(".dm-cdp .dm-tdp-results tr[data-series]").first.click()
        assert page.locator(".dm-cdp .dm-tdp-foot [data-act=next]").is_enabled()
        page.locator(".dm-cdp .dm-tdp-foot [data-act=prev]").click()
        page.wait_for_selector(".dm-cdp[data-step=grid]")
        bouton_ruban(page, "Personnaliser").click()
        page.locator(".dm-panel-customize [data-dm-section=texts]").click()
        element(page, ids["graphe"]).locator(".dm-workspace-chart__title").dblclick()   # P10-06 : édition directe
        titre = element(page, ids["graphe"]).locator(".dm-chart-text-edit")
        titre.fill("Titre étroit")
        titre.press("Enter")
        assert element(page, ids["graphe"]).locator(".dm-workspace-chart__title").text_content() == "Titre étroit"
        assert page.evaluate("() => { const s = document.querySelector('.dm-panel-scroll'); return s.scrollWidth <= s.clientWidth + 1; }")
        assert not erreurs, f"Erreurs JavaScript : {erreurs}"
    finally:
        contexte.close()
