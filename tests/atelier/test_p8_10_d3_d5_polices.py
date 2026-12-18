"""P8-10 — clôture, D3 et D5 (décisions du 12/11/2026). Données synthétiques.

D3 (option B) : un tableau compacté affiche dans le ruban la taille EFFECTIVE (celle du rendu et de l'export, au dixième),
la référence en infobulle ; une saisie modifiée devient la nouvelle référence ; sélection, ouverture, sortie, Entrée sans
modification ou Échap ne changent rien ; sélection de tailles différentes : aucune valeur ; zones de texte inchangées.
D5 : tableau verrouillé — la taille demandée devient la référence, le cadre ne bouge pas, l'affichage est réduit ;
déverrouillé puis agrandi : la référence revient ; modification impossible même à 2 pt : refusée, dernier état conservé.
"""
from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p6_batch02_fx import cell
from test_p8_10_tableaux import entier, noeud, tableau
from test_p8_10_d1_largeurs import X, champ, python

VALEURS = [['Actions', 1.5], ['Crédit', 2.25], ['Taux', 3.5], ['Total', 7.25]]
FACTEUR = "(el) => { const T = DeckMaker.workspace.tables; return T.rowLayout(el, el.layout.height * 540 - T.frameBorderInsetPt(el)).k; }"
FR = lambda n: str(n).replace('.', ',')  # noqa: E731


def taille_affichee(page, r, c):
    echelle = page.evaluate("() => document.querySelector('.dm-workspace-slide').getBoundingClientRect().width / 960")
    return float(cell(page, r, c).evaluate("td => parseFloat(getComputedStyle(td).fontSize)")) / echelle


def saisie(page):
    return page.get_by_role('textbox', name='Taille de police (saisie)')


def python_k(e):
    return python(e)['k']


def test_p8_10_d3_taille_effective_reference_saisie_mixte(app):
    page, pid = app([{'rows': 4, 'cols': 2, 'values': VALEURS, 'style': {'fontSizePt': 16},
                      'layout': {'x': .1, 'y': .1, 'width': .4, 'height': .08, 'rotation': 0}}])
    e = save(page, pid)['slides'][0]['elements'][0]
    k = page.evaluate(FACTEUR, e)
    eff = page.evaluate("([v, k]) => DeckMaker.workspace.tables.fitSize(v, k)", [16, k])
    assert k < 1 and eff < 16
    assert X.taille_ajustee(16, python_k(e)) == eff                                          # même précision qu'à l'export
    page.get_by_role('tab', name='Accueil', exact=True).click()
    cell(page, 1, 1).click()
    s = saisie(page)
    expect(s).to_have_value(str(eff))                                                       # taille effective affichée
    assert abs(taille_affichee(page, 1, 1) - eff) < 0.06                                    # = taille visible
    expect(s).to_have_attribute('title', f"Taille d'origine : 16 pt — Taille effective : {FR(eff)} pt (adaptation automatique au tableau)")
    # sélection, ouverture du champ, sortie, Entrée sans modification, Échap : rien n'est écrit
    s.click(); page.keyboard.press('Enter')
    s.click(); page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    cell(page, 1, 1).click(); s.click(); page.keyboard.type('20'); page.keyboard.press('Escape')
    assert save(page, pid)['slides'][0]['elements'][0]['style'] == e['style']
    # saisie modifiée : nouvelle référence, taille effective recalculée et affichée aussitôt
    cell(page, 1, 1).click(); s.click(); page.keyboard.type('12'); page.keyboard.press('Enter')
    e2 = save(page, pid)['slides'][0]['elements'][0]
    assert e2['style']['cellStyles']['r1']['c1']['fontSizePt'] == 12 and e2['style']['fontSizePt'] == 16
    k2 = page.evaluate(FACTEUR, e2)
    eff2 = page.evaluate("([v, k]) => DeckMaker.workspace.tables.fitSize(v, k)", [12, k2])
    cell(page, 1, 1).click()
    expect(s).to_have_value(str(eff2))
    if eff2 != 12:
        expect(s).to_have_attribute('title', f"Taille d'origine : 12 pt — Taille effective : {FR(eff2)} pt (adaptation automatique au tableau)")
    # décimale
    s.click(); page.keyboard.type('12,5'); page.keyboard.press('Enter')
    assert save(page, pid)['slides'][0]['elements'][0]['style']['cellStyles']['r1']['c1']['fontSizePt'] == 12.5
    # sélection de tailles différentes : aucune valeur trompeuse, rien d'uniformisé
    cell(page, 1, 1).click(); cell(page, 1, 2).click(modifiers=['Shift'])
    expect(s).to_have_value('')
    s.click(); page.keyboard.press('Enter'); page.keyboard.press('Escape')
    e3 = save(page, pid)['slides'][0]['elements'][0]
    assert e3['style']['cellStyles']['r1']['c1']['fontSizePt'] == 12.5 and 'fontSizePt' not in e3['style']['cellStyles']['r1'].get('c2', {})
    # agrandissement : les références voulues reviennent, sans taille effective
    cadre = round(0.5 * 19.05, 4)
    entier(page); champ(page, 'Hauteur').fill(FR(cadre)); champ(page, 'Hauteur').press('Enter'); save(page, pid)
    page.get_by_role('tab', name='Accueil', exact=True).click()
    cell(page, 1, 1).click(); expect(s).to_have_value('12.5'); expect(s).to_have_attribute('title', 'Taille de police (pt)')
    cell(page, 2, 1).click(); expect(s).to_have_value('16')
    assert abs(taille_affichee(page, 1, 1) - 12.5) < 0.06 and abs(taille_affichee(page, 2, 1) - 16) < 0.06
    # zone de texte ordinaire : comportement inchangé (taille enregistrée, aucune adaptation)
    page.get_by_role('tab', name='Insertion').click()
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Zone de texte', exact=True).click()
    page.keyboard.press('Escape')
    zone = next(x for x in save(page, pid)['slides'][0]['elements'] if x['kind'] == 'text')
    noeud(page, zone['elementId']).click(); page.get_by_role('tab', name='Accueil', exact=True).click()
    expect(s).to_have_attribute('title', 'Taille de police (pt)')
    s.click(); page.keyboard.type('9'); page.keyboard.press('Enter')
    assert '"fontSizePt": 9' in __import__('json').dumps(next(x for x in save(page, pid)['slides'][0]['elements'] if x['elementId'] == zone['elementId']))


def test_p8_10_d5_verrouille_reference_28_puis_deverrouille_agrandi(app):
    page, pid = app([{'rows': 4, 'cols': 2, 'values': VALEURS, 'locked': True,
                      'layout': {'x': .1, 'y': .1, 'width': .4, 'height': .2, 'rotation': 0}}])
    e = save(page, pid)['slides'][0]['elements'][0]
    cell(page, 1, 1).click(); cell(page, 4, 2).click(modifiers=['Shift'])                   # toutes les cellules
    page.get_by_role('tab', name='Accueil', exact=True).click()
    s = saisie(page)
    s.click(); page.keyboard.type('28'); page.keyboard.press('Enter')
    e1 = save(page, pid)['slides'][0]['elements'][0]
    tailles = {(r, c): x.get('fontSizePt') for r, ligne in e1['style']['cellStyles'].items() for c, x in ligne.items()}
    assert len(tailles) == 8 and set(tailles.values()) == {28}, tailles                      # 28 pt = référence enregistrée
    assert e1['layout'] == e['layout'] and e1['locked'] is True                             # cadre et verrou intacts
    k = page.evaluate(FACTEUR, e1)
    eff = page.evaluate("([v, k]) => DeckMaker.workspace.tables.fitSize(v, k)", [28, k])
    assert k < 1 and 2 <= eff < 28
    cell(page, 1, 1).click()
    expect(s).to_have_value(str(eff))
    expect(s).to_have_attribute('title', f"Taille d'origine : 28 pt — Taille effective : {FR(eff)} pt (adaptation automatique au tableau)")
    assert abs(taille_affichee(page, 1, 1) - eff) < 0.06
    # Undo / Redo, F5
    page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    page.keyboard.press('Control+z'); assert save(page, pid)['slides'][0]['elements'][0]['style'] == e['style']
    page.keyboard.press('Control+y'); assert save(page, pid)['slides'][0]['elements'][0] == e1
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='t0'] td")
    assert tableau(page, pid) == e1
    # déverrouillage puis agrandissement : la référence de 28 pt revient
    cell(page, 1, 1).click()
    cell(page, 1, 1).click(button='right')                                                  # menu contextuel
    page.get_by_role('menuitem', name='Déverrouiller').click()
    assert save(page, pid)['slides'][0]['elements'][0]['locked'] is False
    entier(page); champ(page, 'Hauteur').fill(FR(round(0.9 * 19.05, 4))); champ(page, 'Hauteur').press('Enter')
    e2 = save(page, pid)['slides'][0]['elements'][0]
    assert page.evaluate(FACTEUR, e2) == 1 and abs(taille_affichee(page, 1, 1) - 28) < 0.06 and e2['style']['cellStyles'] == e1['style']['cellStyles']


def test_p8_10_d5_modification_impossible_refusee_tableau_verrouille(app):
    # 6 colonnes sur 19,2 pt : 2,2 pt utiles au plus compact. « W » Verdana à 2 pt : 1,98 pt (tient) ; en gras : 2,26 pt
    page, pid = app([{'rows': 1, 'cols': 6, 'values': [['W'] * 6], 'locked': True, 'style': {'fontFamily': 'Verdana'},
                      'layout': {'x': .1, 'y': .1, 'width': .02, 'height': .2, 'rotation': 0}}])
    e = save(page, pid)['slides'][0]['elements'][0]
    assert page.evaluate("(el) => DeckMaker.workspace.tableStructure.frameFeasible(el, 540).ok", e) is True
    assert X.glyphe_max('W', 2, 'Verdana', True) > 0.02 * 960 / 6 - 1 >= X.glyphe_max('W', 2, 'Verdana')
    cell(page, 1, 1).click(); cell(page, 1, 6).click(modifiers=['Shift']); page.get_by_role('tab', name='Accueil', exact=True).click()
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Gras', exact=True).click()
    toast = page.locator('.dm-workspace-toast', has_text='Modification refusée')
    expect(toast.first).to_be_visible(); expect(toast.first).to_contain_text('tableau verrouillé')
    assert save(page, pid)['slides'][0]['elements'][0] == e                                 # dernier état valide conservé
    page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    page.keyboard.press('Control+z')                                                        # rien à annuler : état identique
    assert save(page, pid)['slides'][0]['elements'][0] == e
