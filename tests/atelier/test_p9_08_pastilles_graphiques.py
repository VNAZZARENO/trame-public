"""P9-08 — pastilles individuelles sous les graphiques (anneau + nom de la série), interface seule.

Banc des statuts (serveur réel, fiches DataLoader synthétiques ZZF*). Aucun classeur Excel lu.
"""
from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p6_batch02_textes import capture
from test_p6_batch03_statuts import creer, reperage, attendre, lien, REPORT, A31

SERIES = [{'label': 'Fonds 01', 'ticker': 'ZZF01', 'points': [['2026-06-30', 106.3], ['2026-07-31', 107.31], ['2026-08-31', 108.31]]},
          {'label': 'Fonds 02', 'ticker': 'ZZF02', 'points': [['2026-07-31', 207.31], ['2026-08-28', 208.28]]},
          {'label': 'Fonds 03 avec un nom particulièrement long pour tester la coupure', 'ticker': 'ZZF03', 'points': [['2026-06-30', 306.3], ['2026-07-31', 307.31]]},
          {'label': 'Panne', 'ticker': 'ZZPANNE', 'points': [['2026-07-31', 1], ['2026-08-31', 2]]},
          {'label': 'Saisie', 'ticker': None, 'points': [['2026-07-31', 5], ['2026-08-31', 6]]}]
LEG = '.dm-workspace-slide [data-dm-element-id=g0] .dm-status-legend'


def test_p908_une_pastille_par_serie_sous_le_graphique(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, graphe={'series': SERIES})
    before = save(page, pid)
    reperage(page, True)
    attendre(page)
    entrees = page.locator(LEG + ' .dm-status-dot--legend')
    expect(entrees).to_have_count(4)                                    # séries reliées seulement ; la série saisie n'a pas de pastille
    assert [entrees.nth(i).get_attribute('data-dm-status') for i in range(4)] == ['ok', 'warning', 'error', 'error']
    assert entrees.nth(0).inner_text().strip() == 'Fonds 01'
    # interface seule : exclue des exports, jamais dans le modèle
    assert page.locator(LEG).get_attribute('data-dm-ui-only') is not None
    # sous le graphique, sans cadre ni fond
    g = page.locator('.dm-workspace-slide [data-dm-element-id=g0]').bounding_box()
    lg = page.locator(LEG).bounding_box()
    assert lg['y'] >= g['y'] + g['height'] - 1, (g, lg)
    style = entrees.nth(0).evaluate("e => { const s = getComputedStyle(e); return [s.backgroundColor, s.borderTopWidth, s.boxShadow]; }")
    assert style[0] == 'rgba(0, 0, 0, 0)' and style[1] == '0px', style
    # nom long : coupé avec ellipse, infobulle complète
    long = entrees.nth(2)
    assert 'Fonds 03 avec un nom' in long.get_attribute('title')
    assert long.locator('.dm-status-legend__name').evaluate("e => e.scrollWidth > e.clientWidth")
    # clic : la mini-fenêtre de statut existante s'ouvre sur la série
    entrees.nth(1).click()
    pop = page.locator('.dm-status-pop')
    expect(pop).to_be_visible()
    expect(pop).to_contain_text('Série en retard dans la tolérance')
    capture(page, 'P9-08-pastilles-sous-graphique')
    page.keyboard.press('Escape')
    # la pastille de coin reste
    expect(page.locator('.dm-workspace-slide [data-dm-element-id=g0] .dm-status-dot--corner')).to_have_count(1)
    # aucune écriture : modèle identique, aucune entrée d'historique
    assert save(page, pid)['slides'] == before['slides']
    expect(page.locator('[data-ref="btnUndo"]')).to_be_disabled()
    # Repérage OFF : plus aucune pastille, sous le graphique non plus
    reperage(page, False)
    expect(page.locator(LEG + ' .dm-status-dot--legend')).to_have_count(0)


def test_p908_suit_le_deplacement_et_les_couleurs_des_statuts(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, graphe={'series': SERIES[:2]})
    reperage(page, True)
    attendre(page)
    g = page.locator('.dm-workspace-slide [data-dm-element-id=g0]')
    y0 = page.locator(LEG).bounding_box()['y'] - g.bounding_box()['y'] - g.bounding_box()['height']
    box = g.bounding_box()
    # P10-03 (arbitrage validé) : sur un graphique DÉJÀ sélectionné, glisser depuis la zone de traçage la déplace, elle ;
    # le graphique entier se déplace en le saisissant avant de le sélectionner (ou par sa zone du graphique)
    page.mouse.move(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
    page.mouse.down(); page.mouse.move(box['x'] + box['width'] / 2 + 40, box['y'] + box['height'] / 2 - 30, steps=5); page.mouse.up()
    attendre(page)
    g2, lg2 = g.bounding_box(), page.locator(LEG).bounding_box()
    assert abs(g2['x'] - box['x']) > 5, 'le graphique a bien été déplacé'
    assert abs((lg2['y'] - g2['y'] - g2['height']) - y0) < 1.5 and abs(lg2['x'] - g2['x']) < 2     # la rangée suit l'objet
    couleurs = page.locator(LEG + ' .dm-status-dot--legend').evaluate_all("els => els.map(e => [getComputedStyle(e).color, getComputedStyle(e.querySelector('.dm-status-legend__ring')).borderTopColor])")
    assert couleurs[0][1] == 'rgb(18, 183, 106)' and couleurs[1][1] == 'rgb(247, 144, 9)', couleurs   # anneau = couleur du statut
    assert couleurs[0][0] != couleurs[1][0]                                                            # nom dans la couleur du statut


def test_p908_lisible_en_theme_sombre(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, graphe={'series': SERIES[:2]})
    reperage(page, True)
    attendre(page)
    page.evaluate("document.documentElement.setAttribute('data-theme', 'dark')")
    entrees = page.locator(LEG + ' .dm-status-dot--legend')
    couleurs = entrees.evaluate_all("els => els.map(e => [getComputedStyle(e).color, getComputedStyle(e.querySelector('.dm-status-legend__ring')).borderTopColor])")
    assert couleurs[0] == ['rgb(71, 205, 137)', 'rgb(18, 183, 106)'] and couleurs[1][0] == 'rgb(253, 176, 34)', couleurs   # noms éclaircis, anneaux inchangés
    capture(page, 'P9-08-pastilles-theme-sombre')
