"""T05.28 — volet des slides fixe : réduit (numéros) ou normal (miniatures) au choix de l'utilisateur, sans dépliage
au survol, avec ou sans panneau de droite ; largeur réglable (poignée, clavier, double-clic), sans chevauchement de la
slide ni du panneau ; sélection de plusieurs slides et menus inchangés (vraie application, Edge).
Données fictives (banc du lot A)."""
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_slides_lot_a import article, banc, choisies, mini, ordre, ruban, serveur  # noqa: F401

ETAT = """() => { const t = document.querySelector('.dm-workspace-thumbs'), f = document.querySelector('.dm-workspace-thumb__frame');
  return { rail: Math.round(t.getBoundingClientRect().width), cadre: Math.round(f.getBoundingClientRect().width),
           reduit: document.querySelector('.dm-workspace-main').classList.contains('dm-workspace-main--thumbs-collapsed'),
           panneau: document.querySelector('.dm-workspace-main').classList.contains('dm-workspace-main--panel'),
           toile: Math.round(document.querySelector('.dm-workspace-canvas').getBoundingClientRect().width) }; }"""


def etat(page):
    page.wait_for_timeout(450)   # transitions de la grille (durée « slow »)
    return page.evaluate(ETAT)


def bascule(page):
    return page.locator("[data-ref=btnThumbsToggle]")


def survoler_volet(page):
    b = mini(page, 2).bounding_box()
    page.mouse.move(b["x"] + 10, b["y"] + 10)
    page.wait_for_timeout(700)


def ouvrir_panneau(page):
    page.locator(".dm-workspace-slide .dm-workspace-el").first.click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Données", exact=True).click()
    page.wait_for_selector(".dm-workspace-main--panel")


def test_volet_normal_fixe_avec_le_panneau_et_au_survol(banc):
    page, ids, ouvrir = banc
    e0 = etat(page)
    assert not e0["reduit"] and e0["rail"] > 150 and e0["cadre"] > 100
    assert bascule(page).get_attribute("aria-expanded") == "true" and "Réduire" in bascule(page).get_attribute("aria-label")
    mini(page, 1).click()
    ouvrir_panneau(page)                                     # avant T05.28 : volet compact imposé
    page.mouse.move(900, 600)
    e = etat(page)
    assert e["panneau"] and e["rail"] == e0["rail"] and e["cadre"] == e0["cadre"], "le panneau ne réduit plus le volet"
    survoler_volet(page)
    assert etat(page)["rail"] == e0["rail"]


def test_reduire_agrandir_sans_survol_selection_et_menus(banc):
    page, ids, ouvrir = banc
    e0 = etat(page)
    bascule(page).click()
    e = etat(page)
    assert e["reduit"] and e["rail"] < 80 and e["cadre"] == 0 and e["toile"] > e0["toile"] + 80, "numéros seuls, canvas élargi"
    assert bascule(page).get_attribute("aria-expanded") == "false" and "Agrandir" in bascule(page).get_attribute("aria-label")
    survoler_volet(page)                                     # aucun dépliage au survol
    assert etat(page)["rail"] == e["rail"]
    ouvrir_panneau(page)
    page.mouse.move(900, 600)
    assert etat(page)["rail"] == e["rail"] and etat(page)["reduit"]
    # numéros : sélection de plusieurs slides et menu de slide fonctionnent, volet inchangé
    mini(page, 0).click()
    mini(page, 2).click(modifiers=["Control"])
    assert choisies(page) == ["sld-1", "sld-3"]
    mini(page, 3).click(modifiers=["Shift"])                 # plage depuis la dernière slide cliquée (3)
    assert choisies(page) == ["sld-3", "sld-4"]
    mini(page, 1).click()
    mini(page, 1).click(button="right")
    assert etat(page)["rail"] == e["rail"]
    article(page, "Dupliquer la slide").click()
    assert len(ordre(page)) == 6 and etat(page)["rail"] == e["rail"]
    # préférence de CE navigateur : gardée au rechargement, jamais dans le projet
    page.keyboard.press("Control+s")
    page.wait_for_timeout(500)
    page.reload()
    page.wait_for_selector(".dm-workspace-thumb")
    assert etat(page)["reduit"]
    assert page.evaluate("localStorage.getItem('dm-volet-slides-v1')") == "reduit"
    assert "volet" not in str(serveur(page, ids["cible"])).lower()
    # Affichage › Volet réduit : même commande, état enfoncé
    bouton = ruban(page, "Affichage").get_by_role("button", name="Volet des slides réduit", exact=True)
    assert bouton.get_attribute("aria-pressed") == "true"
    bouton.click()
    e2 = etat(page)
    assert not e2["reduit"] and e2["rail"] == e0["rail"] and e2["cadre"] == e0["cadre"]
    assert ruban(page, "Affichage").get_by_role("button", name="Volet des slides réduit", exact=True).get_attribute("aria-pressed") == "false"


def test_clavier_dans_le_volet_reduit(banc):
    page, ids, ouvrir = banc
    bascule(page).click()
    mini(page, 0).click()
    page.keyboard.press("Shift+ArrowDown")
    assert choisies(page) == ["sld-1", "sld-2"]
    page.keyboard.press("Alt+ArrowDown")                     # le groupe descend
    assert ordre(page)[:3] == ["sld-3", "sld-1", "sld-2"]
    bascule(page).focus()
    page.keyboard.press("Enter")                             # bouton au clavier
    assert not etat(page)["reduit"]


# -- largeur réglable ------------------------------------------------------------------------------------

BOITES = """() => { const r = s => document.querySelector(s).getBoundingClientRect();
  const p = document.querySelector('.dm-workspace-panel');
  return { volet: r('.dm-workspace-thumbs'), toile: r('.dm-workspace-canvas'), slide: r('.dm-workspace-slide'),
           panneau: p.hidden ? null : r('.dm-workspace-panel'), page: document.documentElement.clientWidth,
           echelle: parseFloat(document.querySelector('.dm-workspace-thumb__frame').style.getPropertyValue('--dm-workspace-scale')) }; }"""


def poignee(page):
    return page.locator("[data-ref=thumbsResizer]")


def glisser(page, dx):
    b = poignee(page).bounding_box()
    x, y = b["x"] + b["width"] / 2, b["y"] + 200
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx / 2, y, steps=4)
    page.mouse.move(x + dx, y, steps=4)
    page.mouse.up()
    page.wait_for_timeout(450)


def sans_chevauchement(page):
    # mesures une fois les entrées animées terminées (le panneau arrive en glissant de 12 px)
    page.wait_for_function("document.getAnimations().every(a => a.playState !== 'running')")
    page.wait_for_timeout(100)
    b = page.evaluate(BOITES)
    assert b["volet"]["right"] <= b["toile"]["left"] + 1, "le volet déborde sur la slide"
    assert b["slide"]["left"] >= b["volet"]["right"] - 1
    if b["panneau"]:
        assert b["toile"]["right"] <= b["panneau"]["left"] + 1, "la slide passe sous le panneau"
        assert b["panneau"]["right"] <= b["page"] + 1, "le panneau sort de la fenêtre"
    return b


def annulable(page):
    return not page.locator("[data-ref=btnUndo]").is_disabled()


def test_glisser_la_poignee_elargit_et_reduit_sans_toucher_au_projet(banc):
    page, ids, ouvrir = banc
    e0 = etat(page)
    avant = serveur(page, ids["cible"])
    mini(page, 0).click()
    mini(page, 2).click(modifiers=["Control"])               # multisélection gardée pendant le réglage
    assert poignee(page).get_attribute("role") == "separator"
    assert int(poignee(page).get_attribute("aria-valuenow")) == e0["rail"]
    glisser(page, 120)
    e = etat(page)
    assert abs(e["rail"] - (e0["rail"] + 120)) <= 2 and e["cadre"] > e0["cadre"] + 100, "miniatures agrandies"
    assert e["toile"] < e0["toile"] - 100
    b = sans_chevauchement(page)
    assert abs(b["echelle"] - e["cadre"] / 960) < 0.01, "miniatures redessinées à la nouvelle échelle"
    assert choisies(page) == ["sld-1", "sld-3"] and len(ordre(page)) == 5
    assert int(poignee(page).get_attribute("aria-valuenow")) == e["rail"]
    glisser(page, -60)
    assert abs(etat(page)["rail"] - (e0["rail"] + 60)) <= 2
    # préférence du navigateur : aucune modification du projet ni de l'historique, gardée au rechargement
    assert not annulable(page)
    assert serveur(page, ids["cible"]) == avant
    largeur = etat(page)["rail"]
    assert page.evaluate("localStorage.getItem('dm-volet-slides-largeur-v1')") == str(largeur)
    page.reload()
    page.wait_for_selector(".dm-workspace-thumb")
    assert etat(page)["rail"] == largeur
    sans_chevauchement(page)


def test_bornes_panneau_ouvert_reduction_et_double_clic(banc):
    page, ids, ouvrir = banc
    e0 = etat(page)
    glisser(page, 900)                                       # bien au-delà du maximum
    e = etat(page)
    assert e["rail"] <= 420 and e["rail"] > e0["rail"] + 100
    ouvrir_panneau(page)
    page.mouse.move(900, 600)
    b = sans_chevauchement(page)
    assert b["toile"]["width"] >= 360 - 1, "la slide garde au moins 360 px panneau ouvert"
    assert etat(page)["rail"] == e["rail"], "le panneau ne change pas la largeur choisie"
    glisser(page, -900)                                      # sous le seuil : numéros seuls
    r = etat(page)
    assert r["reduit"] and r["rail"] < 80 and r["cadre"] == 0
    assert poignee(page).get_attribute("aria-valuetext") == "Volet réduit aux numéros"
    sans_chevauchement(page)
    glisser(page, 200)                                       # depuis les numéros : le volet revient
    assert not etat(page)["reduit"] and etat(page)["rail"] >= 140
    poignee(page).dblclick()
    page.wait_for_timeout(450)
    e2 = etat(page)
    assert not e2["reduit"] and e2["rail"] == e0["rail"] and e2["cadre"] == e0["cadre"], "double-clic : largeur par défaut"
    assert page.evaluate("localStorage.getItem('dm-volet-slides-largeur-v1')") is None
    assert not annulable(page)


def test_poignee_au_clavier(banc):
    page, ids, ouvrir = banc
    e0 = etat(page)
    mini(page, 1).click()
    poignee(page).focus()
    page.keyboard.press("ArrowRight")
    page.wait_for_timeout(450)
    assert etat(page)["rail"] == e0["rail"] + 16
    page.keyboard.press("Shift+ArrowRight")
    page.wait_for_timeout(450)
    assert etat(page)["rail"] == e0["rail"] + 64
    assert page.locator(".dm-workspace-thumb--active").get_attribute("data-dm-slide-id") == "sld-2", "les flèches ne changent pas de slide"
    page.keyboard.press("Home")
    page.wait_for_timeout(450)
    assert etat(page)["rail"] == 140
    page.keyboard.press("ArrowLeft")                         # sous le minimum : numéros seuls
    assert etat(page)["reduit"]
    page.keyboard.press("ArrowRight")                        # retour à la dernière largeur
    assert not etat(page)["reduit"] and etat(page)["rail"] == 140
    page.keyboard.press("End")
    page.wait_for_timeout(450)
    assert etat(page)["rail"] == min(420, int(poignee(page).get_attribute("aria-valuemax")))
    page.keyboard.press("Enter")                             # Entrée : réduire / agrandir, comme le bouton
    assert etat(page)["reduit"]
    page.keyboard.press("Enter")
    assert not etat(page)["reduit"]
    sans_chevauchement(page)


def glisser_panneau(page, dx):
    """Poignée du panneau de droite (hôte Trame, lot précédent) : dx < 0 élargit le panneau."""
    page.wait_for_function("document.getAnimations().every(a => a.playState !== 'running')")   # panneau immobile
    page.wait_for_timeout(100)
    b = page.locator(".atelier-poignee").bounding_box()
    x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx / 2, y, steps=4)
    page.mouse.move(x + dx, y, steps=4)
    page.mouse.up()
    page.wait_for_timeout(450)


def test_volet_et_panneau_elargis_la_slide_garde_360_px(banc):
    page, ids, ouvrir = banc
    ouvrir_panneau(page)
    page.mouse.move(900, 600)
    glisser_panneau(page, -560)                              # panneau très large d'abord
    panneau = sans_chevauchement(page)["panneau"]["width"]
    assert panneau > 800
    glisser(page, 900)                                       # puis le volet au maximum
    b = sans_chevauchement(page)
    assert b["toile"]["width"] >= 360 - 1, "la largeur choisie du panneau est prise en compte"
    assert abs(b["panneau"]["width"] - panneau) <= 1, "le panneau garde sa largeur"
    # ordre inverse : volet au maximum, puis panneau au maximum
    page.locator(".atelier-poignee").dblclick()
    poignee(page).dblclick()
    page.wait_for_timeout(450)
    glisser(page, 900)
    glisser_panneau(page, -900)
    b = sans_chevauchement(page)
    assert b["toile"]["width"] >= 360 - 1 and b["volet"]["width"] > 300


def test_fenetre_etroite_largeur_bornee_sans_chevauchement(banc):
    page, ids, ouvrir = banc
    glisser(page, 900)
    large = etat(page)["rail"]
    page.set_viewport_size({"width": 1100, "height": 900})
    page.wait_for_timeout(600)
    ouvrir_panneau(page)
    page.mouse.move(700, 600)
    b = sans_chevauchement(page)
    assert etat(page)["rail"] < large and b["toile"]["width"] >= 360 - 1
    assert page.evaluate("localStorage.getItem('dm-volet-slides-largeur-v1')") == str(large), "préférence gardée"
    page.set_viewport_size({"width": 1600, "height": 950})
    page.wait_for_timeout(600)
    assert etat(page)["rail"] == large, "fenêtre agrandie : largeur choisie retrouvée"
