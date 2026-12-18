"""P10-06 contre-audit D1 à D3 dans le véritable moteur (Chromium) : styles réellement appliqués (getComputedStyle),
cadre de sélection synchronisé avec le texte, description bornée dans le graphique. Données synthétiques."""
import json
import os
from pathlib import Path

from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p10_01_composants_graphiques import creer, graphe, element, cliquer
from test_p10_01_correctifs_d1_d10 import modifier_el
from test_p6_batch02_textes import capture

RUBAN = '.dm-workspace-ribbon'
NOEUD = '.dm-workspace-slide [data-dm-element-id="ga"]'
PETIT = dict(w=.25, h=200 / 540)   # 240 × 200 pt
MESURES = Path(os.environ.get('TRAME_P6_AUDIT_DIR', '.')) / 'mesures_d1_d3.jsonl'

JS_STYLE = """([sel, props]) => { const n = document.querySelector(sel); const c = getComputedStyle(n);
  return Object.fromEntries(props.map(p => [p, c.getPropertyValue(p)])); }"""
JS_GEO = """([noeud, part]) => {
  const root = document.querySelector(noeud + ' svg'), sr = root.getBoundingClientRect();
  const fr = JSON.parse(root.getAttribute('data-chart-parts'))[part];
  const g = root.querySelector('[data-chart-part="' + part + '"]');
  const texts = [...g.querySelectorAll('text')].map(t => t.getBoundingClientRect());
  const u = texts.reduce((a, r) => ({ l: Math.min(a.l, r.left), t: Math.min(a.t, r.top), r: Math.max(a.r, r.right), b: Math.max(a.b, r.bottom) }), { l: 1e9, t: 1e9, r: -1e9, b: -1e9 });
  const f = document.querySelector(noeud + ' .dm-chart-part'), fb = f ? f.getBoundingClientRect() : null;
  return { svg: [sr.left, sr.top, sr.right, sr.bottom], publie: [sr.left + fr[0] * sr.width, sr.top + fr[1] * sr.height, sr.left + (fr[0] + fr[2]) * sr.width, sr.top + (fr[1] + fr[3]) * sr.height],
           texte: [u.l, u.t, u.r, u.b], cadre: fb ? [fb.left, fb.top, fb.right, fb.bottom] : null,
           tronque: g.getAttribute('data-text-truncated') }; }"""


def journal(nom, valeur):
    try:
        with open(MESURES, 'a', encoding='utf-8') as f:
            f.write(json.dumps({'mesure': nom, **valeur}, ensure_ascii=False) + '\n')
    except OSError:
        pass


def part(page, nom):
    return page.locator(f'{NOEUD} [data-chart-part="{nom}"]')


def selectionner(page, nom):
    cliquer(page, 'ga', .5, .5)
    part(page, nom).click()


def mesures(page, nom):
    return page.evaluate(JS_GEO, [NOEUD, nom])


def onglet(page, nom):
    page.locator(RUBAN).get_by_role('tab', name=nom, exact=True).click()


def bouton(page, nom):
    return page.locator(RUBAN).get_by_role('button', name=nom, exact=True)


# --- D1 ---------------------------------------------------------------------------------------------------------------
def test_d1_styles_reellement_appliques(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6), graphe('gb', x=.7, w=.25, h=.3)])
    modifier_el(page, pid, 'ga', "e.style.title = 'Titre'; e.style.showTitle = true;"
                " e.style.titleStyle = { color: '#FF0000', bold: false, italic: true, underline: true, fontFamily: 'Arial', fontSizePt: 22, highlightColor: '#FFFF00', align: 'center' };"
                " e.style.description = { show: true, text: 'Description', style: { color: '#00AA00', bold: true, italic: false, fontSizePt: 14, align: 'right' } };")
    t = page.evaluate(JS_STYLE, [f'{NOEUD} [data-chart-part="title"] text', ['fill', 'font-weight', 'font-style', 'text-decoration-line', 'font-size', 'font-family']])
    d = page.evaluate(JS_STYLE, [f'{NOEUD} [data-chart-part="description"] text', ['fill', 'font-weight', 'font-style', 'font-size']])
    journal('d1_titre', t)
    journal('d1_description', d)
    assert t['fill'] == 'rgb(255, 0, 0)' and t['font-weight'] == '400' and t['font-style'] == 'italic'
    assert 'underline' in t['text-decoration-line'] and 'Arial' in t['font-family'] and t['font-size'] != d['font-size']
    assert d['fill'] == 'rgb(0, 170, 0)' and d['font-weight'] == '700' and d['font-style'] == 'normal'
    assert page.locator(f'{NOEUD} [data-chart-part="title"] rect[fill="#FFFF00"]').count() == 1      # surlignage
    capture(page, 'D1-styles-appliques')
    # sombre : la couleur personnalisée ne change pas ; le titre historique d'un autre graphique suit le thème
    modifier_el(page, pid, 'gb', "e.style.title = 'Ancien'; e.style.showTitle = true;")
    clair = page.evaluate(JS_STYLE, ['.dm-workspace-slide [data-dm-element-id="gb"] [data-chart-part="title"] text', ['fill', 'font-weight']])
    assert clair['font-weight'] == '700'                                                              # ancien titre : gras historique
    page.evaluate("document.documentElement.setAttribute('data-theme', 'dark')")
    t2 = page.evaluate(JS_STYLE, [f'{NOEUD} [data-chart-part="title"] text', ['fill']])
    sombre = page.evaluate(JS_STYLE, ['.dm-workspace-slide [data-dm-element-id="gb"] [data-chart-part="title"] text', ['fill', 'font-weight']])
    journal('d1_sombre', {'perso': t2, 'ancien_clair': clair, 'ancien_sombre': sombre})
    assert t2['fill'] == 'rgb(255, 0, 0)' and sombre['font-weight'] == '700'
    page.evaluate("document.documentElement.removeAttribute('data-theme')")


def test_d1_commandes_reelles_du_ruban(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    modifier_el(page, pid, 'ga', "e.style.title = 'Titre'; e.style.showTitle = true; e.style.description = { show: true, text: 'Description' };")
    base = page.evaluate(JS_STYLE, [f'{NOEUD} [data-chart-part="title"] text', ['font-weight', 'font-size']])
    assert base['font-weight'] == '700'
    selectionner(page, 'title')
    onglet(page, 'Accueil')
    bouton(page, 'Gras').click()                                                                       # gras désactivé
    bouton(page, 'Italique').click()
    bouton(page, 'Souligné').click()
    bouton(page, "Augmenter la taille").click()
    t = page.evaluate(JS_STYLE, [f'{NOEUD} [data-chart-part="title"] text', ['font-weight', 'font-style', 'text-decoration-line', 'font-size']])
    d = page.evaluate(JS_STYLE, [f'{NOEUD} [data-chart-part="description"] text', ['font-weight', 'font-style', 'font-size']])
    journal('d1_ruban', {'titre': t, 'description': d})
    assert t['font-weight'] == '400' and t['font-style'] == 'italic' and 'underline' in t['text-decoration-line']
    assert float(t['font-size'].rstrip('px')) > float(base['font-size'].rstrip('px'))
    assert d['font-weight'] == '400' and d['font-style'] == 'normal'                                   # description indépendante


# --- D2 ---------------------------------------------------------------------------------------------------------------
def _proche(a, b, tol=3.0):
    return abs(a - b) <= tol


def test_d2_cadre_suit_le_texte_selon_alignement_et_position(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', **PETIT)])
    for align in ('left', 'center', 'right'):
        for pos in ('top', 'bottom', 'left', 'right'):
            modifier_el(page, pid, 'ga', f"e.style.title = 'ABC'; e.style.showTitle = true; e.style.titleStyle = {{ align: '{align}' }}; e.style.titlePosition = '{pos}';")
            selectionner(page, 'title')
            m = mesures(page, 'title')
            journal(f'd2_{align}_{pos}', m)
            assert _proche(m['publie'][0], m['texte'][0]) and _proche(m['cadre'][0], m['texte'][0]), (align, pos, m)
            assert m['cadre'][2] >= m['texte'][2] - 3 and m['cadre'][0] >= m['svg'][0] - 1 and m['cadre'][2] <= m['svg'][2] + 1, (align, pos, m)
    modifier_el(page, pid, 'ga', "e.style.title = 'ABC'; e.style.showTitle = true; e.style.titleStyle = { align: 'right' }; delete e.style.titlePosition;")
    selectionner(page, 'title')
    capture(page, 'D2-titre-droite-cadre')


def test_d2_descriptions_courte_longue_et_geste_deplacer_puis_double_clic(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    modifier_el(page, pid, 'ga', "e.style.title = 'Titre'; e.style.showTitle = true; e.style.description = { show: true, text: 'Une description assez longue pour passer sur plusieurs lignes dans ce graphique de test', style: { align: 'center' } };")
    selectionner(page, 'description')
    m = mesures(page, 'description')
    assert _proche(m['publie'][0], m['cadre'][0]) and m['texte'][0] >= m['cadre'][0] - 2 and m['texte'][2] <= m['cadre'][2] + 2 and m['texte'][3] <= m['cadre'][3] + 3, m
    # déplacer le titre puis double-cliquer : le texte suit, le cadre aussi, l'édition s'ouvre sur le titre
    selectionner(page, 'title')
    b = mesures(page, 'title')
    x, y = (b['cadre'][0] + b['cadre'][2]) / 2, (b['cadre'][1] + b['cadre'][3]) / 2
    page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x + 40, y + 30, steps=6); page.mouse.up()
    a = mesures(page, 'title')
    journal('d2_deplacement', {'avant': b, 'apres': a})
    assert _proche(a['texte'][0], b['texte'][0] + 40, 6) and _proche(a['cadre'][0], a['texte'][0])
    part(page, 'title').dblclick()
    expect(page.locator(f'{NOEUD} .dm-chart-text-edit')).to_be_visible()


# --- D3 ---------------------------------------------------------------------------------------------------------------
LONG = 'Description longue ' * 12


def test_d3_description_bornee_dans_le_graphique(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', **PETIT)])
    for nom, dispo, size in (('bas_manuel', "{ x: .1, y: .95, w: .5, h: .05 }", 11), ('bas_manuel_gros', "{ x: .05, y: .9, w: .6, h: .05 }", 20),
                             ('haut_gauche', "{ x: 0, y: 0, w: .3, h: .05 }", 11), ('etroit_bas', "{ x: .3, y: .94, w: .3, h: .05 }", 11), ('droite_bas', "{ x: .7, y: .94, w: .3, h: .05 }", 14)):
        corps = LONG if nom != 'etroit_bas' else 'Description longue ' * 3   # étroit : peu de lignes à pleine largeur, beaucoup à largeur manuelle (cas du contre-audit)
        modifier_el(page, pid, 'ga', f"e.style.title = null; e.style.showTitle = false; e.style.description = {{ show: true, text: '{corps}', style: {{ fontSizePt: {size} }} }};"
                    f" e.style.layout = {{ description: {dispo} }};")
        selectionner(page, 'description')
        m = mesures(page, 'description')
        journal('d3_' + nom, m)
        assert m['texte'][3] <= m['svg'][3] + 1 and m['publie'][3] <= m['svg'][3] + 1 and m['cadre'][3] <= m['svg'][3] + 1, (nom, m)
        assert m['texte'][2] <= m['svg'][2] + 1 and m['texte'][1] >= m['svg'][1] - 1, (nom, m)
        assert _proche(m['publie'][3], m['cadre'][3]) and m['texte'][3] <= m['cadre'][3] + 3, (nom, m)
        if nom == 'bas_manuel':
            capture(page, 'D3-description-bas')


def test_d3_largeur_seule_redimensionnable_texte_complet_conserve(app):  # noqa: F811
    page, pid = app()
    texte = 'Texte complet conserve ' * 20
    creer(page, pid, [graphe('ga', **PETIT)])
    modifier_el(page, pid, 'ga', f"e.style.description = {{ show: true, text: '{texte}', style: {{ fontSizePt: 12 }} }}; e.style.showTitle = false; e.style.title = null;")
    selectionner(page, 'description')
    assert page.locator(f'{NOEUD} .dm-chart-part__handle').count() == 2                                 # largeur seulement (hauteur automatique)
    m = mesures(page, 'description')
    journal('d3_tronque', m)
    assert m['tronque'] == '1'                                                                         # affichage coupé : signalé
    assert element(page, pid, 'ga')['style']['description']['text'] == texte                           # enregistré = complet
    part(page, 'description').dblclick()
    assert page.locator(f'{NOEUD} .dm-chart-text-edit').input_value() == texte                        # édition = texte complet
    page.keyboard.press('Escape')
    assert element(page, pid, 'ga')['style']['description']['text'] == texte                           # rien n'est perdu


def test_d3_redimensionnement_du_graphique_et_undo_f5(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.5, h=.5)])
    modifier_el(page, pid, 'ga', f"e.style.description = {{ show: true, text: '{LONG}' }}; e.style.showTitle = false; e.style.title = null;"
                " e.style.layout = { description: { x: .1, y: .9, w: .5, h: .05 } };")
    selectionner(page, 'description')
    grand = mesures(page, 'description')
    cliquer(page, 'ga', .5, .3)
    modifier_el(page, pid, 'ga', "e.layout.width = .25; e.layout.height = .37;")
    selectionner(page, 'description')
    petit = mesures(page, 'description')
    journal('d3_redim', {'grand': grand, 'petit': petit})
    assert petit['texte'][3] <= petit['svg'][3] + 1 and petit['publie'][3] <= petit['svg'][3] + 1
    # déplacer vers le bas puis Undo / Redo / F5 : toujours borné
    x, y = (petit['cadre'][0] + petit['cadre'][2]) / 2, (petit['cadre'][1] + petit['cadre'][3]) / 2
    page.mouse.move(x, y); page.mouse.down(); page.mouse.move(x, y + 300, steps=6); page.mouse.up()
    bas = mesures(page, 'description')
    assert bas['texte'][3] <= bas['svg'][3] + 1 and bas['publie'][3] <= bas['svg'][3] + 1, bas
    page.keyboard.press('Control+z')
    page.keyboard.press('Control+y')
    assert element(page, pid, 'ga')['style']['layout']['description']['y'] > .5
    page.reload()
    page.wait_for_selector(f'{NOEUD} svg')
    selectionner(page, 'description')
    apres = mesures(page, 'description')
    assert apres['texte'][3] <= apres['svg'][3] + 1 and _proche(apres['publie'][1], bas['publie'][1], 2)
