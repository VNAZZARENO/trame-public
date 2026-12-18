"""P8-10 — clôture, D1 (contre-audit) : contrôle des largeurs physiquement impossibles. Données synthétiques.

Défaut reproduit : slide de 960 pt, tableau de 20 colonnes de texte, largeur 19,2 pt (0,96 pt par colonne), police de
11 pt → frameFeasible acceptait (cellule de moins de 4 pt ignorée = « tient »). Attendu : contraintes horizontales et
verticales contrôlées (marges, fusions, retours à la ligne, texte réellement affiché), marges puis polices réduites
jusqu'à 2 pt, refus propre sinon (message de largeur ou de hauteur minimale), rien de modifié, aucune entrée Undo.
"""
import os
import sys

from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p6_batch02_fx import cell
from test_p8_10_tableaux import entier, noeud, tableau

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from trame import export_tableaux as X  # noqa: E402

N = 20
LIGNES = [['Texte %d' % j if j % 3 == 0 else (12.5 * j if j % 3 == 1 else 'Abc') for j in range(N)] for _ in range(2)]
FAISABLE = "(el) => DeckMaker.workspace.tableStructure.frameFeasible(el, 540)"
AJUSTE = "([el, h]) => { const T = DeckMaker.workspace.tables, f = T.rowLayout(el, h * 540 - T.frameBorderInsetPt(el)); return [f.hx, f.k, f.overflow]; }"


def avec(e, **layout):
    x = {**e, 'layout': {**e['layout'], **layout}}
    return x


def champ(page, nom):
    c = page.locator(f".dm-workspace-ribbon input[aria-label='{nom} (cm)']")
    for onglet in page.locator('.dm-workspace-ribbon__tabs [role=tab]').all():
        if c.is_visible():
            break
        onglet.click()
    return c


def retrait(e):
    """export_tableaux.ecrire_tableau : demi-traits haut et bas retirés du cadre (table-render.js › frameBorderInsetPt)."""
    b, n = X.bordures(e), len(e['content']['rows'])
    haut = max([v['b']['top']['trait']['w'] for (i, _), v in b.items() if i == 0 and v['b']['top']['trait']] + [0])
    bas = max([v['b']['bottom']['trait']['w'] for (i, _), v in b.items() if i + v['pos'][2] == n and v['b']['bottom']['trait']] + [0])
    return (haut + bas) / 2


def python(e, largeur=None, hauteur=None):
    """Ajustement calculé par l'export, sur le même cadre que celui de ecrire_tableau."""
    l = {**e['layout'], **({'width': largeur} if largeur else {}), **({'height': hauteur} if hauteur else {})}
    x = {**e, 'layout': l}
    larg = [w / 12700 for w in X.largeurs(x, int(l['width'] * 960 * 12700))]
    return X.ajustement(x, max(0.0, l['height'] * 540 - retrait(x)), larg)


def test_p8_10_d1_vingt_colonnes_de_096_pt_refusees_largeur_minimale_sans_undo(app):
    page, pid = app([{'rows': 2, 'cols': N, 'values': LIGNES, 'layout': {'x': .05, 'y': .1, 'width': .5, 'height': .2, 'rotation': 0}}])
    cell(page, 2, 2).click(); page.get_by_role('textbox', name='Contenu de la cellule', exact=True).fill('=B1*2'); page.keyboard.press('Enter')
    e = save(page, pid)['slides'][0]['elements'][0]
    assert e['content']['rows'][1]['cells']['c2']['formula']['expr'] == '=B1*2'           # texte, nombres et formule
    # 1. cas exact du contre-audit : 20 colonnes de 0,96 pt, police de 11 pt → refusé, contrainte horizontale
    r = page.evaluate(FAISABLE, avec(e, width=0.02))
    assert r['ok'] is False and r['narrow'] is True and r['minWidthPt'] > 19.2, r
    assert python(e, largeur=0.02)['deborde'] is True                                       # même verdict à l'export
    # 2. hauteur physiquement impossible : contrainte verticale, message de hauteur
    r = page.evaluate(FAISABLE, avec(e, height=0.008))                                     # 4,32 pt pour 2 lignes
    assert r['ok'] is False and r['narrow'] is False and r['minHeightPt'] > 4.32, r
    assert python(e, hauteur=0.008)['deborde'] is True
    assert page.evaluate(FAISABLE, avec(e, height=0.02))['ok'] is True                     # 10,8 pt : tient à 2 pt
    # 3. ruban « Largeur (cm) » : refus explicite, rien de modifié, AUCUNE entrée Undo
    entier(page)
    champ(page, 'Hauteur').fill('4'); champ(page, 'Hauteur').press('Enter')               # modification A (référence Undo)
    a = save(page, pid)['slides'][0]['elements'][0]
    assert a['layout']['height'] != e['layout']['height']
    entier(page)
    champ(page, 'Largeur').fill('0,677333'); champ(page, 'Largeur').press('Enter')        # 19,2 pt
    toast = page.locator('.dm-workspace-toast', has_text='Tableau trop étroit')
    expect(toast.first).to_be_visible()
    expect(toast.first).to_contain_text('Largeur minimale'); expect(toast.first).to_contain_text('cm')
    assert save(page, pid)['slides'][0]['elements'][0] == a                                 # rien d'enregistré
    page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    page.keyboard.press('Control+z')                                                        # annule A : le refus n'a rien empilé
    save(page, pid); assert tableau(page, pid)['layout'] == e['layout']
    # 4. un redimensionnement valide reste possible (marges horizontales puis polices réduites au besoin)
    entier(page)
    champ(page, 'Largeur').fill('5'); champ(page, 'Largeur').press('Enter')
    b = save(page, pid)['slides'][0]['elements'][0]
    assert abs(b['layout']['width'] * 960 / 72 * 2.54 - 5) < 0.01 and b['content'] == e['content']
    assert page.evaluate(FAISABLE, b)['ok'] is True


def test_p8_10_d1_vides_fusions_et_parite_export(app):
    vide = {'rows': 2, 'cols': N, 'values': [[''] * N, [''] * N], 'layout': {'x': .05, 'y': .1, 'width': .5, 'height': .2, 'rotation': 0}}
    fusion = {'rows': 2, 'cols': N, 'values': [['Total'] + [''] * (N - 1), [''] * N],
              'merges': [{'rowKey': 'r1', 'columnKey': 'c1', 'rowSpan': 1, 'colSpan': N}],
              'layout': {'x': .05, 'y': .5, 'width': .5, 'height': .2, 'rotation': 0}}
    seule = {'rows': 2, 'cols': N, 'values': [['Total'] + [''] * (N - 1), [''] * N],
             'layout': {'x': .55, 'y': .1, 'width': .4, 'height': .2, 'rotation': 0}}
    lettres = {'rows': 1, 'cols': 4, 'values': [['W', 'W', 'W', 'W']], 'layout': {'x': .55, 'y': .5, 'width': .3, 'height': .2, 'rotation': 0}}
    page, pid = app([vide, fusion, seule, lettres])
    els = save(page, pid)['slides'][0]['elements']
    tv, tf, ts, tw = els
    # tableau vide (valeurs '') : aucune contrainte de largeur. Une valeur null AFFICHE « Non renseigné » : elle compte.
    assert page.evaluate(FAISABLE, avec(tv, width=0.02))['ok'] is True and python(tv, largeur=0.02)['deborde'] is False
    # fusion horizontale : la largeur de TOUTES les colonnes réunies compte (accepté) ; même texte non fusionné : refusé
    assert page.evaluate(FAISABLE, avec(tf, width=0.02))['ok'] is True
    assert python(tf, largeur=0.02)['deborde'] is False
    r = page.evaluate(FAISABLE, avec(ts, width=0.02))
    assert r['ok'] is False and r['narrow'] is True
    assert python(ts, largeur=0.02)['deborde'] is True
    # parité Workspace / export : marges horizontales (hx), puis polices (k) — mêmes facteurs, au 1/100
    for w in (0.06, 0.035, 0.022, 0.012):
        js = page.evaluate(AJUSTE, [avec(tw, width=w), tw['layout']['height']])
        py = python(tw, largeur=w)
        assert abs(js[0] - py['hx']) <= 0.01 and abs(js[1] - py['k']) <= 0.01 and js[2] == py['deborde'], (w, js, py)
    assert python(tw, largeur=0.022)['k'] < 1 or python(tw, largeur=0.022)['hx'] < 1
    # rendu : aucune cellule n'est dessinée plus étroite que son caractère (largeur 0,035 acceptée via le ruban)
    noeud(page, tw['elementId']).locator('td').first.click()
    noeud(page, tw['elementId']).locator('td').first.click(modifiers=['Alt'])
    champ(page, 'Largeur').fill(str(round(0.035 * 960 / 72 * 2.54, 4)).replace('.', ',')); champ(page, 'Largeur').press('Enter')
    apres = next(x for x in save(page, pid)['slides'][0]['elements'] if x['elementId'] == tw['elementId'])
    assert abs(apres['layout']['width'] - 0.035) < 1e-3, apres['layout']
    deborde = noeud(page, tw['elementId']).evaluate("n => [...n.querySelectorAll('td')].some(td => td.scrollWidth > td.clientWidth + 1)")
    assert not deborde
