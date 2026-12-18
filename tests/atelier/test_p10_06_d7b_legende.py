"""P10-06 D7-B — la légende, les axes et leurs titres comptent dans la décision de replier les textes : la zone de tracé finale reste exploitable
(oracle : marques SVG réellement dessinées dans Chromium). Repli borné : description à 1 ligne, description masquée, titre masqué ; modèle intact."""
import json
import os
from pathlib import Path

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p10_01_composants_graphiques import creer, graphe, element
from test_p10_01_correctifs_d1_d10 import modifier_el
from test_p6_batch02_textes import capture
from test_p10_06_d7_zone_de_trace import POSER, GEO, exploitable, poser as _poser

MESURES = Path(os.environ.get('TRAME_P6_AUDIT_DIR', '.')) / 'mesures_d7b.jsonl'
LONGS = "['Catégorie très longue 1', 'Catégorie très longue 2', 'Catégorie très longue 3', 'Catégorie très longue 4']"
POSER_LONG = POSER.replace("['T' + (i + 1)", "[]").replace("{ x: 'T' + (i + 1), y: v }", "{ x: (s.cats || ['T1', 'T2', 'T3', 'T4'])[i], y: v }")


def st(titre=18, desc=12, legende='bottom', axes=False, pos='bottom', **plus):
    s = {'showLegend': bool(legende)}
    if legende:
        s['legendPosition'] = legende
    if titre:
        s.update(title='Titre de test', showTitle=True, titleStyle={'fontSizePt': titre})
    if desc:
        s['description'] = {'show': True, 'text': 'Description de test assez longue pour plusieurs lignes', 'position': pos, 'style': {'fontSizePt': desc}}
    if axes:
        s['axisX'] = {'title': 'Axe des catégories'}
        s['axisY'] = {'title': 'Valeur'}
    s.update(plus)
    return s


# (nom, genre, w, h, style, catégories longues)
MATRICE = [
    ('exact_contre_audit', 'column', 120, 100, st(), False),
    ('col_haut', 'column', 120, 100, st(legende='top'), False),
    ('col_gauche', 'column', 160, 120, st(legende='left'), False),
    ('col_droite', 'column', 160, 120, st(legende='right'), False),
    ('col_axes_longs', 'column', 200, 140, st(axes=True), True),
    ('ligne_bas_axes', 'line', 140, 110, st(axes=True), False),
    ('ligne_titre_seul', 'line', 120, 100, st(desc=0), False),
    ('ligne_desc_seule_haut', 'line', 120, 100, st(titre=0, legende='top', pos='top'), False),
    ('camembert_bas', 'pie', 120, 100, st(), False),
    ('anneau_droite', 'doughnut', 140, 110, st(legende='right'), False),
    ('normal_col', 'column', 300, 220, st(axes=True), False),
]


def poser(page, pid, specs):
    for k, s in enumerate(specs):
        s['x'], s['y'] = 4 + (k % 3) * 310, 4 + (k // 3) * 230
        if s.pop('longs', False):
            s['cats'] = ['Catégorie très longue %d' % (i + 1) for i in range(4)]
    page.evaluate(POSER_LONG, [pid, specs])
    page.reload()
    page.wait_for_selector('.dm-workspace-slide svg')


def test_d7b_matrice_legende_axes(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.2, h=.2)])
    echecs = []
    for debut in range(0, len(MATRICE), 3):
        lot = MATRICE[debut:debut + 3]
        poser(page, pid, [{'eid': f'e{debut + i}', 'kind': k, 'w': w, 'h': h, 'style': s, 'longs': lg} for i, (n, k, w, h, s, lg) in enumerate(lot)])
        for i, (n, k, w, h, s, lg) in enumerate(lot):
            g = page.evaluate(GEO, f'e{debut + i}')
            pb = exploitable(g, k)
            try:
                with open(MESURES, 'a', encoding='utf-8') as f:
                    f.write(json.dumps({'scenario': n, 'geo': g, 'problemes': pb}, ensure_ascii=False) + '\n')
            except OSError:
                pass
            if pb:
                echecs.append((n, pb, g['hidden']))
        capture(page, f'D7B-matrice-lot{debut // 3 + 1}')
    assert not echecs, echecs


def test_d7b_reduction_agrandissement_modele_intact_undo_f5(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.2, h=.2)])
    poser(page, pid, [{'eid': 'r1', 'kind': 'column', 'w': 120, 'h': 100, 'style': st()}])
    petit = page.evaluate(GEO, 'r1')
    assert not exploitable(petit, 'column'), exploitable(petit, 'column')
    assert petit['hidden']                                                                       # repli : composant(s) masqué(s) temporairement
    avant = element(page, pid, 'r1')
    desc, titre = avant['style']['description'], avant['style']['title']
    assert desc['text'].startswith('Description') and desc['show'] is True and avant['style']['showTitle'] is True and avant['style']['titleStyle']['fontSizePt'] == 18
    modifier_el(page, pid, 'r1', "e.layout.width = 480 / 960; e.layout.height = 360 / 540;")
    grand = page.evaluate(GEO, 'r1')
    assert not exploitable(grand, 'column') and grand['titre'] >= 1 and grand['description'] >= 1 and not grand['hidden']   # réapparition automatique
    apres = element(page, pid, 'r1')['style']
    assert apres['description'] == desc and apres['title'] == titre and apres['showLegend'] is True
    modifier_el(page, pid, 'r1', "e.layout.width = 120 / 960; e.layout.height = 100 / 540;")
    assert not exploitable(page.evaluate(GEO, 'r1'), 'column')
    page.keyboard.press('Control+z')
    page.keyboard.press('Control+y')
    assert element(page, pid, 'r1')['style']['description'] == desc
    page.reload()
    page.wait_for_selector('.dm-workspace-slide svg')
    assert not exploitable(page.evaluate(GEO, 'r1'), 'column')
    assert element(page, pid, 'r1')['style']['description'] == desc


def test_d7b_plot_manuel_et_textes_manuels_non_modifies(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.2, h=.2)])
    manuel = st(layout={'plot': {'x': 0.1, 'y': 0.1, 'w': 0.8, 'h': 0.6}})
    poser(page, pid, [{'eid': 'm1', 'kind': 'column', 'w': 120, 'h': 100, 'style': manuel}])
    g = page.evaluate(GEO, 'm1')
    sv, pl = g['svg'], g['plot']
    assert abs((pl[0] - sv[0]) / (sv[2] - sv[0]) - 0.1) < 0.01 and abs((pl[3] - pl[1]) / (sv[3] - sv[1]) - 0.6) < 0.01
    assert element(page, pid, 'm1')['style']['layout']['plot'] == {'x': 0.1, 'y': 0.1, 'w': 0.8, 'h': 0.6}
