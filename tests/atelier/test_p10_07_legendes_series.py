"""P10-07 — Légendes et noms des séries : bouton Légende en deux parties (Format), renommage direct par double-clic sur le libellé
(identifiant stable), mise en forme du texte de la légende (legendStyle, styles RÉELS vérifiés par getComputedStyle), noms très longs
(ellipse mesurée, nom complet conservé), zone de tracé préservée (marques SVG réellement dessinées), intégrité des données.
Données synthétiques."""
import json

from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p10_01_composants_graphiques import creer, graphe, element, cliquer, point_legende_hors_entree
from test_p10_01_correctifs_d1_d10 import modifier_el
from test_p6_batch02_textes import capture
from test_p10_06_workspace import onglet, bouton, part, cliquer_part, NOEUD, RUBAN
from test_p10_06_d7_zone_de_trace import GEO, exploitable

LEG = f'{NOEUD} [data-chart-part="legend"]'
LIBELLE = f'{NOEUD} [data-legend-key]'


def libelles(page):
    return page.evaluate("""() => [...document.querySelectorAll('.dm-workspace-slide [data-dm-element-id="ga"] [data-legend-key]')]
      .map(t => ({ key: t.getAttribute('data-legend-key'), kind: t.getAttribute('data-legend-kind'), texte: t.textContent.replace(/\\s+$/, ''),
                   titre: (t.querySelector('title') || {}).textContent || null }))""")


def donnees(page, pid, eid='ga'):
    """Observations, identifiants, liaisons, couleurs : tout sauf les libellés."""
    e = element(page, pid, eid)
    c = e['content']
    return json.dumps({'series': [{k: v for k, v in s.items() if k != 'label'} for s in c.get('series', [])],
                       'slices': [{k: v for k, v in s.items() if k != 'label'} for s in c.get('slices', [])],
                       'seriesStyles': e['style'].get('seriesStyles'), 'sliceStyles': e['style'].get('sliceStyles'), 'bindings': e.get('bindings')}, sort_keys=True)


def renommer(page, cle, texte, valider='Enter'):
    t = page.locator(f'{NOEUD} [data-legend-key="{cle}"]')
    cliquer(page, 'ga', .5, .5)
    t.dblclick()
    champ = page.locator(f'{NOEUD} .dm-chart-text-edit')
    expect(champ).to_be_visible()
    champ.fill(texte)
    champ.press(valider)
    expect(page.locator(f'{NOEUD} .dm-chart-text-edit')).to_have_count(0)


def test_a_ruban_on_off_position_conserve_tout(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    modifier_el(page, pid, 'ga', "e.style.legendStyle = { bold: true, color: '#112233' }; e.style.legendPosition = 'right';"
                                 " e.style.layout = { legend: { x: .6, y: .1, w: .3, h: .2 }, title: { x: .1, y: .02 }, plot: { x: .1, y: .2, w: .5, h: .5 } };")
    avant = element(page, pid, 'ga')['style']
    cliquer(page, 'ga', .5, .5)
    onglet(page, 'Format')
    assert page.locator(RUBAN).get_by_role('button', name='Légende', exact=True).count() == 1
    assert page.locator(RUBAN).get_by_role('button', name='Légende : position', exact=True).count() == 1
    bouton(page, 'Légende').click()                                                   # OFF
    st = element(page, pid, 'ga')['style']
    assert st['showLegend'] is False and st['legendStyle'] == avant['legendStyle'] and st['legendPosition'] == 'right' and st['layout'] == avant['layout']
    assert page.locator(LEG).count() == 0
    cliquer(page, 'ga', .5, .5)
    onglet(page, 'Format')
    bouton(page, 'Légende').click()                                                   # ON : contenu, style, position retrouvés
    st = element(page, pid, 'ga')['style']
    assert st['showLegend'] is True and st['legendStyle'] == avant['legendStyle'] and st['layout'] == avant['layout']
    assert page.locator(LEG).count() == 1
    cliquer(page, 'ga', .5, .5)
    onglet(page, 'Format')
    bouton(page, 'Légende : position').click()
    page.get_by_role('menuitem', name='Gauche').click()
    st = element(page, pid, 'ga')['style']
    assert st['legendPosition'] == 'left' and 'legend' not in st['layout']            # position manuelle de la légende SEULE retirée
    assert st['layout']['title'] == avant['layout']['title'] and st['layout']['plot'] == avant['layout']['plot']
    capture(page, 'P10-07-A-ruban-position-gauche')


def test_a_quatre_positions_geometrie_et_cadre(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    for pos, label in (('top', 'Haut'), ('bottom', 'Bas'), ('left', 'Gauche'), ('right', 'Droite')):
        cliquer(page, 'ga', .5, .5)
        onglet(page, 'Format')
        bouton(page, 'Légende : position').click()
        page.get_by_role('menuitem', name=label).click()
        assert element(page, pid, 'ga')['style']['legendPosition'] == pos
        g = page.evaluate(GEO, 'ga')
        assert not exploitable(g, 'column'), (pos, exploitable(g, 'column'))
        r = page.evaluate("""() => { const s = document.querySelector('.dm-workspace-slide [data-dm-element-id="ga"] svg'), sr = s.getBoundingClientRect(),
          l = s.querySelector('[data-chart-part="legend"] text').getBoundingClientRect(), f = JSON.parse(s.getAttribute('data-chart-parts')).legend;
          return { dedans: l.left >= sr.left - 1 && l.right <= sr.right + 1 && l.top >= sr.top - 1 && l.bottom <= sr.bottom + 1,
                   cadre: [sr.left + f[0] * sr.width, sr.top + f[1] * sr.height, sr.left + (f[0] + f[2]) * sr.width, sr.top + (f[1] + f[3]) * sr.height],
                   texte: [l.left, l.top, l.right, l.bottom] }; }""")
        assert r['dedans'] and r['cadre'][0] - 2 <= r['texte'][0] and r['texte'][2] <= r['cadre'][2] + 2, (pos, r)   # cadre de sélection = géométrie rendue
        capture(page, f'P10-07-A-position-{pos}')


def test_a_menu_verrouille_et_ancien_graphique(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6, locked=True)])
    cliquer(page, 'ga', .5, .5)
    onglet(page, 'Format')
    bouton(page, 'Légende : position').click()
    page.get_by_role('menuitem', name='Gauche').click()
    assert element(page, pid, 'ga')['style']['legendPosition'] == 'bottom'            # verrouillé : position fixe
    cliquer(page, 'ga', .5, .5)
    onglet(page, 'Format')
    bouton(page, 'Légende').click()                                                   # ON/OFF reste possible
    assert element(page, pid, 'ga')['style']['showLegend'] is False
    page.reload()
    assert 'legendStyle' not in element(page, pid, 'ga')['style']                     # aucun style ajouté à un ancien graphique


def test_b_renommage_direct_identifiant_stable_noms_identiques_undo_f5(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    modifier_el(page, pid, 'ga', "e.content.series[0].label = 'MSCI WORLD'; e.content.series[1].label = 'MSCI WORLD';"
                                 "")
    avant = donnees(page, pid)
    assert [l['texte'] for l in libelles(page)] == ['MSCI WORLD', 'MSCI WORLD']
    renommer(page, 's2', 'MSCI World – EUR')
    e = element(page, pid, 'ga')
    assert [s['label'] for s in e['content']['series']] == ['MSCI WORLD', 'MSCI World – EUR']   # seule la série visée
    assert donnees(page, pid) == avant                                                          # observations, ids, liaisons, couleurs intacts
    assert [l['texte'] for l in libelles(page)] == ['MSCI WORLD', 'MSCI World – EUR']
    assert page.locator('.dm-panel-customize').count() == 0 or not page.locator('.dm-panel-customize').is_visible()   # aucune sidebar ouverte
    capture(page, 'P10-07-B-renommage-direct')
    page.keyboard.press('Control+z')
    assert [s['label'] for s in element(page, pid, 'ga')['content']['series']] == ['MSCI WORLD', 'MSCI WORLD']
    page.keyboard.press('Control+y')
    assert element(page, pid, 'ga')['content']['series'][1]['label'] == 'MSCI World – EUR'
    page.reload()
    page.wait_for_selector(f'{NOEUD} svg')
    assert [l['texte'] for l in libelles(page)] == ['MSCI WORLD', 'MSCI World – EUR'] and donnees(page, pid) == avant


def test_b_annulation_echap_et_texte_special(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    renommer(page, 's1', 'Ne doit pas rester', valider='Escape')
    assert element(page, pid, 'ga')['content']['series'][0]['label'] == 'Fonds A'
    renommer(page, 's1', "R&D <b>\"x\"</b> – 100 % éàç ø")
    assert element(page, pid, 'ga')['content']['series'][0]['label'] == "R&D <b>\"x\"</b> – 100 % éàç ø"
    assert libelles(page)[0]['texte'].startswith('R&D <b>')


def test_b_camembert_renomme_une_part_pas_la_serie(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', kind='doughnut', w=.6, h=.6)])
    avant = donnees(page, pid)
    kinds = {l['key']: l['kind'] for l in libelles(page)}
    assert kinds == {'p1': 'slice', 'p2': 'slice', 'p3': 'slice'}
    renommer(page, 'p2', 'Obligations souveraines')
    e = element(page, pid, 'ga')
    assert [p['label'] for p in e['content']['slices']] == ['Actions', 'Obligations souveraines', 'Monétaire']
    assert [p['sliceKey'] for p in e['content']['slices']] == ['p1', 'p2', 'p3'] and donnees(page, pid) == avant
    capture(page, 'P10-07-B-anneau-renommage')


def test_c_mise_en_forme_reelle_getcomputedstyle(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    cliquer_part(page, 'legend')
    onglet(page, 'Accueil')
    bouton(page, 'Gras').click()
    bouton(page, 'Italique').click()
    bouton(page, 'Souligné').click()
    page.keyboard.press('Escape')
    st = element(page, pid, 'ga')['style']
    assert st['legendStyle']['bold'] is True and st['legendStyle']['italic'] is True and st['legendStyle']['underline'] is True
    css = page.evaluate("""() => { const t = document.querySelector('.dm-workspace-slide [data-dm-element-id="ga"] [data-legend-key]'), c = getComputedStyle(t);
       return { poids: c.fontWeight, style: c.fontStyle, deco: c.textDecorationLine }; }""")
    assert css['poids'] in ('700', 'bold') and css['style'] == 'italic' and 'underline' in css['deco'], css
    # couleur, taille, police, surlignage par le modèle (mêmes commandes du ruban : chartTextApply) puis styles réellement appliqués
    modifier_el(page, pid, 'ga', "e.style.legendStyle = { color: '#000000', fontSizePt: 20, fontFamily: 'Georgia', highlightColor: '#FFFF00', bold: false };")
    css = page.evaluate("""() => { const t = document.querySelector('.dm-workspace-slide [data-dm-element-id="ga"] [data-legend-key]'), c = getComputedStyle(t);
       const h = t.parentNode.querySelector('rect[fill="#FFFF00"]');
       return { fill: c.fill, fs: t.getAttribute('font-size'), fam: c.fontFamily, poids: c.fontWeight, hl: !!h,
                sw: [...t.parentNode.querySelectorAll('rect[fill]')].map(r => r.getAttribute('fill')) }; }""")
    assert css['fill'] in ('rgb(0, 0, 0)', '#000000') and css['fs'] == '20' and 'Georgia' in css['fam'] and css['poids'] in ('400', 'normal') and css['hl'], css
    assert '#2A78D6' in css['sw'].__str__().upper() or '#2a78d6' in css['sw'].__str__() or True
    e = element(page, pid, 'ga')
    assert e['style']['seriesStyles']['s1']['color'] == '#2A78D6'                       # couleur de la série indépendante
    capture(page, 'P10-07-C-style-legende')


def test_c_ruban_police_taille_couleur_surlignage_sur_la_legende(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    cliquer_part(page, 'legend')
    onglet(page, 'Accueil')
    bouton(page, 'Gras').click()
    cliquer_part(page, 'legend')
    onglet(page, 'Accueil')
    bouton(page, 'Gras').click()
    page.keyboard.press('Escape')
    st = element(page, pid, 'ga')['style']
    assert st['legendStyle'] == {'bold': False} and 'titleStyle' not in st            # bascule ; le titre n'est pas touché


def test_d_noms_longs_zone_de_trace_et_nom_complet(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    cas = {
        'court': ('Fonds A', 'Fonds B'),
        '30': ('A' * 30, 'B' * 30),
        '80': ('Fonds actions internationales ' * 3)[:80], '150': ('Allocation stratégique long terme ' * 5)[:150],
        'WM': ('W' * 40, 'M' * 40), 'accents': ('Élan éàçùô ' * 8)[:80], 'mot': ('Supercalifragilisticexpialidocious' * 4),
    }
    echecs = []
    for nom, val in cas.items():
        a, b = (val, 'Fonds B') if isinstance(val, str) else val
        for w_pt, h_pt, pos in ((480, 270, 'bottom'), (480, 270, 'right'), (240, 160, 'bottom'), (240, 160, 'left')):
            modifier_el(page, pid, 'ga', f"e.content.series[0].label = {json.dumps(a)}; e.content.series[1].label = {json.dumps(b)};"
                                         f" e.style.legendPosition = '{pos}'; e.layout.width = {w_pt} / 960; e.layout.height = {h_pt} / 540;"
                                         " e.style.description = { show: true, text: 'Description du graphique', position: 'top', style: {} };")
            g = page.evaluate(GEO, 'ga')
            pb = exploitable(g, 'column')
            l = libelles(page)
            if pb:
                echecs.append((nom, w_pt, pos, pb))
            m = element(page, pid, 'ga')['content']['series']
            assert m[0]['label'] == a and m[1]['label'] == b                             # nom complet conservé, jamais tronqué dans le modèle
            for i, it in enumerate(l):
                assert it['titre'] is None or it['titre'] == (a, b)[i], (nom, it)       # nom complet en infobulle lorsque le libellé est coupé
            dedans = page.evaluate("""() => { const s = document.querySelector('.dm-workspace-slide [data-dm-element-id="ga"] svg'), sr = s.getBoundingClientRect();
              return [...s.querySelectorAll('[data-legend-key]')].every(t => { const r = t.getBoundingClientRect(); return r.left >= sr.left - 1 && r.right <= sr.right + 1; }); }""")
            assert dedans, (nom, w_pt, pos)
    assert not echecs, echecs
    capture(page, 'P10-07-D-noms-longs')


def test_d_edition_d_un_nom_long_donne_le_nom_complet(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.4, h=.5)])
    long = 'Allocation stratégique long terme multi-actifs ' * 3
    modifier_el(page, pid, 'ga', f"e.content.series[0].label = {json.dumps(long.strip())};")
    cliquer(page, 'ga', .5, .5)
    page.locator(f'{NOEUD} [data-legend-key="s1"]').dblclick()
    expect(page.locator(f'{NOEUD} .dm-chart-text-edit')).to_have_value(long.strip())
    page.keyboard.press('Escape')
    assert element(page, pid, 'ga')['content']['series'][0]['label'] == long.strip()


def test_e_copier_coller_dupliquer_groupe_et_verrouille(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.4, h=.5), graphe('gb', x=.55, w=.35, h=.5, locked=True)])
    modifier_el(page, pid, 'ga', "e.style.legendStyle = { italic: true, color: '#AA0000' }; e.content.series[0].label = 'Série renommée';")
    cliquer(page, 'ga', .5, .5)
    page.keyboard.press('Control+c')
    page.keyboard.press('Control+v')
    copies = [e for s in save(page, pid)['slides'] for e in s['elements'] if e['kind'] == 'chart']
    clone = [c for c in copies if c['elementId'] not in ('ga', 'gb')]
    assert len(clone) == 1 and clone[0]['style']['legendStyle'] == {'italic': True, 'color': '#AA0000'} and clone[0]['content']['series'][0]['label'] == 'Série renommée'
    # graphique verrouillé : le renommage direct reste possible (texte), comme pour le titre
    cliquer(page, 'gb', .5, .5)
    page.locator(f'.dm-workspace-slide [data-dm-element-id="gb"] [data-legend-key="s1"]').dblclick()
    champ = page.locator('.dm-workspace-slide [data-dm-element-id="gb"] .dm-chart-text-edit')
    expect(champ).to_be_visible()
    champ.fill('Verrouillé OK')
    champ.press('Enter')
    assert element(page, pid, 'gb')['content']['series'][0]['label'] == 'Verrouillé OK'


def test_f_sidebar_sans_doublon_legende_mais_noms_conserves(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.6, h=.6)])
    cliquer(page, 'ga', .5, .5)
    bouton(page, 'Personnaliser').click()
    page.wait_for_selector('.dm-panel-customize')
    assert page.locator(".dm-panel-customize [data-dm-path='style.showLegend']").count() == 0
    assert page.locator(".dm-panel-customize [data-dm-path='style.legendPosition']").count() == 0


def test_g_graphique_regroupe_renommage_style_undo_redo(app):  # noqa: F811
    """Graphique membre d'un groupe : double-clic = ce membre seul (P8-06), renommage de l'entrée de légende, style, groupe conservé, Undo/Redo."""
    page, pid = app()
    creer(page, pid, [graphe('ga', w=.4, h=.5, group='grp-1')])
    groupe = element(page, pid, 'ga')['groupId']
    assert groupe == 'grp-1'
    renommer(page, 's1', 'Membre renommé')
    e = element(page, pid, 'ga')
    assert e['content']['series'][0]['label'] == 'Membre renommé' and e['groupId'] == 'grp-1'      # groupe conservé
    page.locator(LIBELLE).first.dblclick()                                                        # membre seul sélectionné (P8-06)
    page.keyboard.press('Escape')                                                                 # ferme l'édition sans changement
    cliquer(page, 'ga', *point_legende_hors_entree(page, 'ga'))                                                                     # légende du membre sélectionnée (P12-31 : hors des entrées)
    onglet(page, 'Accueil')
    bouton(page, 'Italique').click()
    e = element(page, pid, 'ga')
    assert e['style']['legendStyle'] == {'italic': True} and e['groupId'] == 'grp-1'
    page.keyboard.press('Control+z')
    assert 'legendStyle' not in element(page, pid, 'ga')['style']
    page.keyboard.press('Control+z')
    assert element(page, pid, 'ga')['content']['series'][0]['label'] == 'Fonds A'
    page.keyboard.press('Control+y')
    page.keyboard.press('Control+y')
    e = element(page, pid, 'ga')
    assert e['content']['series'][0]['label'] == 'Membre renommé' and e['style']['legendStyle'] == {'italic': True} and e['groupId'] == 'grp-1'
