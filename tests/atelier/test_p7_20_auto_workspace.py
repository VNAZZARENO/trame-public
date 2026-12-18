"""P7-20 final — comportement NATIF PowerPoint dans le vrai Workspace (serveur FastAPI temporaire, données synthétiques) :
plus de bouton « Renvoyer à la ligne » ; toute cellule revient à la ligne ; une modification de contenu (saisie, barre fx,
formule recalculée) ou de style qui demande plus de hauteur agrandit le cadre ; un texte raccourci ne le rétrécit pas ;
tableau verrouillé et bord de slide : rien n'est déplacé ni masqué en silence ; ancienne clé cellStyle.wrap : historique,
acceptée, sans effet. Critère « texte visible » : le tableau tient dans son cadre (le cadre masque ce qui dépasse)."""
import copy
import json
import os

from playwright.sync_api import expect

from test_calc_mode import trame, calc  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p6_batch02_fx import cell, fx
from test_p6_batch03_return_trial import project

RUBAN = '.dm-workspace-ribbon'
COURT = 'Court'
LONG = 'Commentaire de gestion rallongé après création ' + 'avec beaucoup de texte supplémentaire ' * 5 + 'fin.'
MOT = 'IdentifiantSansAucunEspace' * 4
LAYOUT = {'x': .1, 'y': .1, 'width': .45, 'height': .2, 'rotation': 0}


def saisir(page, r, c, texte):
    cell(page, r, c).click(); fx(page).fill(texte); page.keyboard.press('Enter')


def element(p):
    return p['slides'][0]['elements'][0]


def valeurs(p):
    return [[r['cells'][k].get('value') for k in sorted(r['cells'])] for r in element(p)['content']['rows']]


def dans_cadre(page):
    return page.evaluate("""()=>{const el=document.querySelector('.dm-workspace-slide [data-dm-element-id="t0"]'),
        t=el.querySelector('table.dm-workspace-table');return t.getBoundingClientRect().bottom<=el.getBoundingClientRect().bottom+1;}""")


def signale(page):
    return page.locator('.dm-workspace-slide [data-dm-element-id="t0"] .dm-workspace-table-host--overflow').count() == 1


def lignes_affichees(page, r, c):
    """Nombre de lignes réellement affichées dans la cellule (rectangles de lignes du texte)."""
    return page.evaluate("""n=>{const g=document.createRange();g.selectNodeContents(n);
        const ys=new Set([...g.getClientRects()].map(q=>Math.round(q.top)));return ys.size;}""", cell(page, r, c).element_handle())


def ouvrir(app, values, **extra):
    page, pid = app([dict({'rows': len(values), 'cols': len(values[0]), 'values': copy.deepcopy(values), 'layout': dict(LAYOUT)}, **extra)])
    cell(page, 1, 1).click()
    return page, pid


def test_bouton_supprime_et_texte_rallonge_raccourci_undo_redo_f5(app):
    page, pid = ouvrir(app, [[None, None, None], [None, None, None], [None, None, None]])
    page.locator(RUBAN).get_by_role('tab', name='Accueil', exact=True).click()
    assert page.locator(RUBAN).locator('[aria-label="Renvoyer à la ligne automatiquement"]').count() == 0   # bouton supprimé
    saisir(page, 1, 1, COURT); saisir(page, 1, 2, '12'); saisir(page, 2, 2, MOT)
    p0 = save(page, pid); h0 = element(p0)['layout']['height']
    assert lignes_affichees(page, 1, 1) == 1 and dans_cadre(page)
    assert lignes_affichees(page, 2, 2) >= 2                                   # mot sans espace : coupé, pas tronqué
    saisir(page, 1, 1, LONG)                                                   # texte rallongé : renvoi + cadre agrandi
    assert lignes_affichees(page, 1, 1) >= 3 and dans_cadre(page)
    p1 = save(page, pid)
    assert element(p1)['layout']['height'] > h0
    assert valeurs(p1)[0] == [LONG, 12, None] and valeurs(p1)[1][1] == MOT     # valeurs exactes, aucune coupure insérée
    assert 'wrap' not in json.dumps(element(p1)['style'])                      # aucune clé écrite
    saisir(page, 1, 1, COURT)                                                  # texte raccourci : cadre jamais rétréci
    p2 = save(page, pid)
    assert element(p2)['layout']['height'] == element(p1)['layout']['height'] and dans_cadre(page)
    page.keyboard.press('Escape'); page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    page.keyboard.press('Control+z'); expect(cell(page, 1, 1)).to_have_text(LONG); assert dans_cadre(page)
    page.keyboard.press('Control+y'); expect(cell(page, 1, 1)).to_have_text(COURT)
    page.keyboard.press('Control+z')
    saved = save(page, pid); page.reload(); page.wait_for_selector('.dm-workspace-slide [data-dm-element-id="t0"]')
    assert dans_cadre(page) and lignes_affichees(page, 1, 1) >= 3              # F5 : rendu conservé
    assert project(page, pid)['slides'] == saved['slides']
    cell(page, 1, 1).click(); expect(fx(page)).to_have_value(LONG)
    if os.environ.get('TRAME_CAPTURES'):
        page.screenshot(path=os.path.join(os.environ['TRAME_CAPTURES'], 'p7-20_auto_apres_f5.png'))


def test_police_taille_gras_et_largeur_recalculent(app):
    page, pid = ouvrir(app, [[LONG, 'b'], ['c', 'd']])
    saisir(page, 2, 2, 'e')                                                    # une modification : le cadre suit le texte existant
    assert dans_cadre(page)
    h1 = element(save(page, pid))['layout']['height']
    cell(page, 1, 1).click(); page.locator(RUBAN).get_by_role('tab', name='Accueil', exact=True).click()
    page.locator(RUBAN).locator('[aria-label="Augmenter la taille"]').click()   # taille de police : plus de lignes
    page.locator(RUBAN).locator('[aria-label="Augmenter la taille"]').click()
    assert dans_cadre(page)
    p = save(page, pid)
    assert element(p)['layout']['height'] > h1 and valeurs(p)[0][0] == LONG
    e = element(p)
    r = page.evaluate('''e=>{const T=DeckMaker.workspace.tables,c=x=>JSON.parse(JSON.stringify(x)),b=T.naturalHeights(e).rows.r1;
        const n=c(e);n.layout.width/=2;const g=c(e);g.style.cellStyles=g.style.cellStyles||{};g.style.cellStyles.r1=g.style.cellStyles.r1||{};
        g.style.cellStyles.r1.c1=Object.assign({},g.style.cellStyles.r1.c1,{bold:true});
        return {base:b,etroit:T.naturalHeights(n).rows.r1,gras:T.naturalHeights(g).rows.r1,encore:T.naturalHeights(e).rows.r1};}''', e)
    assert r['etroit'] > r['base'] and r['gras'] >= r['base'] and r['encore'] == r['base']   # mesures invalidées, cache stable


def test_formule_dont_le_resultat_s_allonge(app):
    page, pid = ouvrir(app, [[0, None], ['x', 'y']])
    calc(page, True)
    saisir(page, 1, 2, '=SI(A1>0;"' + LONG + '";"court")')
    expect(cell(page, 1, 2)).to_have_text('court')
    h0 = element(save(page, pid))['layout']['height']
    saisir(page, 1, 1, '1')                                                    # recalcul : le résultat s'allonge
    expect(cell(page, 1, 2)).to_have_text(LONG)
    assert dans_cadre(page)
    p = save(page, pid)
    c = element(p)['content']['rows'][0]['cells']['c2']
    assert c['value'] == LONG and c['formula']['expr'].startswith('=SI(') and element(p)['layout']['height'] > h0
    saisir(page, 1, 1, '0'); saisir(page, 1, 1, '1')                           # recalculs répétés : pas de croissance infinie
    assert element(save(page, pid))['layout']['height'] == element(p)['layout']['height']


def test_fusions_hauteur_imposee_verrou_et_bord_de_slide(app):
    vals = [['a', 'b', 'c'], ['d', 'e', None], ['f', None, 'g']]
    page, pid = ouvrir(app, vals, merges=[{'rowKey': 'r1', 'columnKey': 'c3', 'rowSpan': 2, 'colSpan': 1},
                                          {'rowKey': 'r3', 'columnKey': 'c1', 'rowSpan': 1, 'colSpan': 2}],
                       style={'rowStyles': {'r1': {'heightPt': 14}}})
    saisir(page, 1, 3, LONG)                                                   # fusion verticale rallongée
    saisir(page, 3, 1, LONG)                                                   # fusion horizontale rallongée
    assert dans_cadre(page)
    p = save(page, pid)
    assert element(p)['style']['rowStyles']['r1']['heightPt'] == 14            # hauteur imposée conservée (minimum)
    assert element(p)['content']['merges'] == [{'rowKey': 'r1', 'columnKey': 'c3', 'rowSpan': 2, 'colSpan': 1},
                                               {'rowKey': 'r3', 'columnKey': 'c1', 'rowSpan': 1, 'colSpan': 2}]
    assert valeurs(p)[0][2] == LONG and valeurs(p)[2][0] == LONG
    # tableau verrouillé près du bas de la slide : cadre inchangé, rien de déplacé, débordement SIGNALÉ
    page2, pid2 = ouvrir(app, [['a', 'b'], ['c', 'd']], locked=True, layout={'x': .1, 'y': .85, 'width': .3, 'height': .1, 'rotation': 0})
    avant = element(save(page2, pid2))
    apres = copy.deepcopy(avant); apres['content']['rows'][0]['cells']['c1']['value'] = LONG * 3
    r2 = page2.evaluate('a=>DeckMaker.workspace.tableStructure.fitContentChange(a[0],a[1],540).layout', [avant, apres])
    assert r2 == avant['layout']                                               # verrouillé : cadre inchangé, rien de déplacé
    libre = copy.deepcopy(avant); libre['locked'] = False; libre2 = copy.deepcopy(apres); libre2['locked'] = False
    assert page2.evaluate('a=>DeckMaker.workspace.tableStructure.fitContentChange(a[0],a[1],540).layout.height', [libre, libre2]) > .1
    # tableau libre près du bas : grandit sans dépasser la slide ; ce qui ne tient pas est signalé
    page3, pid3 = ouvrir(app, [['a', 'b'], ['c', 'd']], layout={'x': .1, 'y': .85, 'width': .3, 'height': .1, 'rotation': 0})
    saisir(page3, 1, 1, LONG * 6)
    l3 = element(save(page3, pid3))['layout']
    assert l3['y'] + l3['height'] <= 1 + 1e-9 and (dans_cadre(page3) or signale(page3))
    assert avant['layout'] == {'x': .1, 'y': .85, 'width': .3, 'height': .1, 'rotation': 0}


def test_ancien_projet_avec_cle_wrap_historique(app):
    style = {'cellStyles': {'r1': {'c1': {'wrap': True}, 'c2': {'wrap': False}}}}
    page, pid = ouvrir(app, [[LONG, LONG], ['a', 'b']], style=style)
    assert lignes_affichees(page, 1, 1) == lignes_affichees(page, 1, 2) >= 2   # même rendu : la clé ne commande plus rien
    saisir(page, 2, 2, 'c')                                                    # modification puis sauvegarde : aucun 422
    p = save(page, pid)
    st = element(p)['style']['cellStyles']['r1']
    assert st['c1'] == {'wrap': True} and st['c2'] == {'wrap': False}          # clés historiques conservées, sans migration
    assert valeurs(p)[0] == [LONG, LONG] and dans_cadre(page)
