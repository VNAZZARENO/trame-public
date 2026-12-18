"""P8-10 — clôture, D2 (contre-audit) : réversibilité des hauteurs de lignes personnalisées. Données synthétiques.

Défaut reproduit : lignes de 5 et 20 pt, cadre réduit de 50 % → 4 (plancher) / 10 pt, retour au cadre initial → 8 / 20 pt.
Attendu : référence proportionnelle stable (style.rowStyles.*.heightRefPt, facultative), proportions d'origine restaurées
après n'importe quel cycle, planchers conservés, largeurs personnalisées intactes, réglage manuel = nouvelle référence,
Undo / Redo et F5 pendant l'état réduit.
"""
from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p8_10_tableaux import entier, noeud, tableau
from test_p8_10_d1_largeurs import champ

STYLE = {'rowStyles': {'r1': {'heightPt': 5}, 'r2': {'heightPt': 20}},
         'columnStyles': {'c1': {'widthRatio': 0.3}, 'c2': {'widthRatio': 0.7}}}


def lignes(page, pid):
    rs = tableau(page, pid)['style']['rowStyles']
    return rs['r1']['heightPt'], rs['r2']['heightPt']


def cadre(page, pid, cm, nom='Hauteur'):
    entier(page)
    champ(page, nom).fill(str(cm).replace('.', ',')); champ(page, nom).press('Enter')
    save(page, pid)


def test_p8_10_d2_cycles_reversibles_planchers_largeurs_manuel_historique_f5(app):
    page, pid = app([{'rows': 2, 'cols': 2, 'values': [['a', 1], ['b', 2]], 'style': STYLE,
                      'layout': {'x': .1, 'y': .1, 'width': .5, 'height': .2, 'rotation': 0}}])
    e0 = save(page, pid)['slides'][0]['elements'][0]
    assert lignes(page, pid) == (5, 20)
    cols0 = e0['style']['columnStyles']
    # 1. scénario du contre-audit : 5 / 20 → réduction de 50 % → retour : 5 / 20 (avant correction : 8 / 20)
    cadre(page, pid, 1.905)                                                                 # 3,81 cm → 1,905 cm
    assert lignes(page, pid) == (4, 10)                                                     # plancher de 4 pt conservé
    assert tableau(page, pid)['style']['rowStyles']['r1']['heightRefPt'] == 2.5             # proportion exacte gardée
    cadre(page, pid, 3.81)
    assert lignes(page, pid) == (5, 20)
    assert 'heightRefPt' not in tableau(page, pid)['style']['rowStyles']['r1']               # rien de superflu
    # 2. plusieurs cycles, facteurs quelconques (arrondis et plancher), retour exact
    for cm in (1.143, 0.8, 2.5, 0.6, 1.905, 3.81):
        cadre(page, pid, cm)
    assert lignes(page, pid) == (5, 20)
    # 3. largeurs personnalisées : ratios inchangés par les redimensionnements (largeur et hauteur)
    for cm in (8, 14, 16.93):
        cadre(page, pid, cm, 'Largeur')
    assert tableau(page, pid)['style']['columnStyles'] == cols0
    # 4. Undo / Redo et F5 pendant l'état réduit
    cadre(page, pid, 1.905)
    reduit = tableau(page, pid)
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='t0'] td")
    assert tableau(page, pid) == reduit
    cadre(page, pid, 3.81)
    assert lignes(page, pid) == (5, 20)                                                     # après F5 : retour exact
    page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    page.keyboard.press('Control+z'); save(page, pid)
    assert tableau(page, pid)['style'] == reduit['style'] and tableau(page, pid)['layout'] == reduit['layout']
    page.keyboard.press('Control+y'); save(page, pid)
    assert lignes(page, pid) == (5, 20)
    # 5. réglage manuel entre deux redimensionnements : il devient la nouvelle référence
    cadre(page, pid, 1.905)
    noeud(page).locator('td').first.click()
    page.get_by_role('tab', name='Disposition', exact=True).click()
    h = page.locator(".dm-workspace-ribbon input[aria-label='Hauteur (pt)']")
    h.fill('6'); h.press('Enter'); save(page, pid)
    rs = tableau(page, pid)['style']['rowStyles']
    assert rs['r1']['heightPt'] == 6 and 'heightRefPt' not in rs['r1']
    hauteur = tableau(page, pid)['layout']['height']
    cadre(page, pid, round(hauteur * 19.05 * 2, 4))
    assert lignes(page, pid)[0] == 12                                                       # 6 × 2, pas 5
    assert tableau(page, pid)['content'] == e0['content']
