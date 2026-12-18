"""P7-20 final — MESURES DE FIDÉLITÉ côté TRAME (vrai Workspace) sur un tableau synthétique représentatif : position,
taille, hauteur des lignes et nombre de lignes affichées par cellule. Si TRAME_CAPTURES est défini, le projet enregistré,
les mesures et une capture sont écrits pour la comparaison avec le PDF et Microsoft PowerPoint réel (script de recette
hors dépôt). Assertions : tout le texte est visible (le tableau tient dans son cadre) et les valeurs sont intactes."""
import copy
import json
import os

from test_calc_mode import trame  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p6_batch02_fx import cell, fx

CAS = [
    ['Fonds', 'Commentaire de gestion', 'Perf.'],
    ['FUND_A Actions Europe', 'Le fonds progresse sur le trimestre grâce aux valeurs industrielles et financières, malgré un mois de septembre plus difficile.', 0.0435],
    ['IdentifiantSansAucunEspaceTresLongQuiDoitEtreCoupeEnPlusieursMorceaux', 'Ligne saisie un\nLigne saisie deux\nLigne saisie trois', -0.012],
    ['Fusion horizontale : ce texte occupe deux colonnes et doit revenir à la ligne de la même façon dans PowerPoint', None, 1234.5],
    ['Court', 'Texte moyen sur une ou deux lignes selon la largeur', 'Fusion verticale avec un texte long réparti sur deux lignes du tableau'],
    ['Dernière', 'ligne', None],
]
MERGES = [{'rowKey': 'r4', 'columnKey': 'c1', 'rowSpan': 1, 'colSpan': 2}, {'rowKey': 'r5', 'columnKey': 'c3', 'rowSpan': 2, 'colSpan': 1}]

def mesurer(page):
    return page.evaluate("""()=>{const s=document.querySelector('.dm-workspace-slide').getBoundingClientRect(),k=960/s.width,
      el=document.querySelector('.dm-workspace-slide [data-dm-element-id="t0"]'),t=el.querySelector('table.dm-workspace-table'),
      pt=r=>({x:+((r.left-s.left)*k).toFixed(2),y:+((r.top-s.top)*k).toFixed(2),w:+(r.width*k).toFixed(2),h:+(r.height*k).toFixed(2)}),
      cel={};t.querySelectorAll('td').forEach(td=>{const g=document.createRange();g.selectNodeContents(td);
        const ys=new Set([...g.getClientRects()].map(q=>Math.round(q.top)));cel[td.dataset.dmRow+'|'+td.dataset.dmCol]={lignes:ys.size,cadre:pt(td.getBoundingClientRect()),texte:td.textContent};});
      return {cadre:pt(el.getBoundingClientRect()),tableau:pt(t.getBoundingClientRect()),
        lignes_tableau:[...t.querySelectorAll('tr')].map(tr=>+(tr.getBoundingClientRect().height*k).toFixed(2)),cellules:cel};}""")


def test_mesures_trame_tableau_representatif(app):
    page, pid = app([{'rows': 6, 'cols': 3, 'values': copy.deepcopy(CAS), 'merges': MERGES,
                      'layout': {'x': .05, 'y': .08, 'width': .62, 'height': .2, 'rotation': 0}}])
    # cadre ajusté au texte comme après une saisie : une modification de contenu sur chaque ligne longue (règle P7-20)
    cell(page, 6, 2).click()
    fx(page).fill('ligne'); page.keyboard.press('Enter')
    p = save(page, pid)
    e = p['slides'][0]['elements'][0]
    besoin = page.evaluate('e=>DeckMaker.workspace.tableStructure.neededHeightPt(e)', e)
    if besoin > e['layout']['height'] * 540 + 0.5:                            # cadre initial trop petit : ajusté par fitFrame
        page2, pid2 = app([{'rows': 6, 'cols': 3, 'values': copy.deepcopy(CAS), 'merges': MERGES,
                            'layout': {'x': .05, 'y': .08, 'width': .62, 'height': round(besoin / 540 + 0.002, 4), 'rotation': 0}}])
        page, pid = page2, pid2
        cell(page, 1, 1).click(); page.keyboard.press('Escape'); page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
        p = save(page, pid)
    m = mesurer(page)
    assert m['tableau']['y'] + m['tableau']['h'] <= m['cadre']['y'] + m['cadre']['h'] + 1          # tout le texte visible
    vals = [[r['cells'][k].get('value') for k in ('c1', 'c2', 'c3')] for r in p['slides'][0]['elements'][0]['content']['rows']]
    assert vals[1][1] == CAS[1][1] and vals[2][1] == CAS[2][1] and vals[1][2] == CAS[1][2]           # valeurs intactes
    if os.environ.get('TRAME_CAPTURES'):
        d = os.environ['TRAME_CAPTURES']
        with open(os.path.join(d, 'fidelite_projet.json'), 'w', encoding='utf-8') as f:
            json.dump(p, f, ensure_ascii=False)
        with open(os.path.join(d, 'fidelite_trame.json'), 'w', encoding='utf-8') as f:
            json.dump(m, f, ensure_ascii=False, indent=1)
        page.locator('.dm-workspace-slide').screenshot(path=os.path.join(d, 'fidelite_trame.png'))
