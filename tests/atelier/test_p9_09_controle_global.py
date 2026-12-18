"""P9-09 — contrôle global des automatisations : modèle de comptage (JS réel, Node de Playwright) et fenêtre (navigateur).

Banc des statuts : fiches DataLoader synthétiques ZZF*. Aucun classeur Excel lu : toute requête Excel serait détectée.
"""
import subprocess
import sys
from pathlib import Path

import playwright
from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p6_batch02_textes import capture
from test_p6_batch03_statuts import lien, REPORT, reperage

RACINE = Path(__file__).resolve().parents[2]


def test_p909_modele_compteurs_coherents():
    node = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
    r = subprocess.run([str(node), str(RACINE / "tests" / "p9_09_modele_compteurs.js"), RACINE.as_posix()], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and "TOUT PASSE" in r.stdout, r.stdout + r.stderr


SETUP = """async([id, specs]) => {
  const U = DeckMaker.utils, p = await (await fetch('api/projets/' + id)).json();
  p.reportingDate = '2026-08-31';
  const bid = (n, t) => ({ bindingId: n, role: 'cell', label: n, seriesId: 'fixture_fonds|' + t + ' XX|NAV', universeId: 'fixture_fonds', dateRule: { kind: 'report' } });
  const mkTable = (eid, name, cells, y) => { const t = U.createElement('table'); t.elementId = eid; t.name = name; t.layout = { x: .03, y: y, width: .9, height: .2, rotation: 0 };
    t.content.columns = cells.map((c, i) => ({ columnKey: 'c' + (i + 1), header: 'h' + i }));
    t.content.rows = [{ rowKey: 'r1', cells: Object.fromEntries(cells.map((c, i) => ['c' + (i + 1), { value: c[2], bindingId: c[0] }])) }];
    const proto = Object.values(t.style.columnStyles)[0]; t.style.columnStyles = Object.fromEntries(t.content.columns.map(c => [c.columnKey, structuredClone(proto)]));
    t.bindings = cells.map(c => bid(c[0], c[1])); return t; };
  const slides = [];
  for (let i = 0; i < specs.length; i++) {
    const s = i === 0 ? p.slides[0] : structuredClone(p.slides[0]);
    if (i) { s.slideId = 'slide-ctl-' + i; }
    s.elements = specs[i].map((sp, j) => mkTable('t' + i + j, sp.name, sp.cells, .05 + j * .3));
    slides.push(s);
  }
  p.slides = slides;
  const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
  if (!r.ok) throw Error(await r.text());
}"""
OK = lambda n, t, v=108.31: [n, t, v]
SPECS = [
    [{'name': 'Perf fonds', 'cells': [OK('a1', 'ZZF01'), OK('a2', 'ZZF01'), ['a3', 'ZZPANNE', 12.5]]}],     # 2 verts, 1 rouge (panne)
    [{'name': 'Retard', 'cells': [['b1', 'ZZF02', 208.28]]}, {'name': 'Seul', 'cells': [OK('b2', 'ZZF01')]}],  # 1 vert + 1 non vérifiable/orange selon règle
    [],
]


def test_p909_fenetre_cartes_detail_lecture_seule(app):  # noqa: F811
    page, pid = app()
    excel = []
    page.on('request', lambda rq: excel.append(rq.url) if '/api/excel' in rq.url else None)
    page.evaluate(SETUP, [pid, SPECS])
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id]')
    before = save(page, pid)
    undo = page.locator('[data-ref="btnUndo"]')
    expect(undo).to_be_disabled()
    # bouton dans Accueil › Panneaux, sur deux lignes ; nom accessible complet
    page.get_by_role('tab', name='Accueil', exact=True).click()
    btn = page.locator('.dm-workspace-ribbon').get_by_role('button', name='Contrôle des automatisations', exact=True)
    expect(btn).to_be_visible()
    lignes = btn.locator('.dm-ac-ribbon-btn__full')
    expect(lignes).to_have_count(2)
    assert lignes.nth(0).bounding_box()['y'] < lignes.nth(1).bounding_box()['y']
    # Repérage OFF : le contrôle global fonctionne quand même (A4)
    reperage(page, False)
    assert page.locator('[data-ref=btnDetect]').get_attribute('aria-checked') != 'true'
    btn.click()
    win = page.locator('.dm-ac-dialog')
    expect(win).to_be_visible()
    page.wait_for_function("!document.querySelector('.dm-ac-busy')")
    total = {k: int(win.locator(f'.dm-ac-total [data-count={k}] b').text_content()) for k in ('ok', 'warning', 'error')}
    assert total == {'ok': 3, 'warning': 0, 'error': 2} and not win.locator('.dm-ac-total [data-count=neutral]').count(), total   # 5 liaisons, gris masqué à 0
    # une carte par slide, miniature réelle
    cartes = win.locator('.dm-ac-card')
    expect(cartes).to_have_count(3)
    for i in range(3):
        expect(cartes.nth(i).locator('.dm-xl-preview__frame .dm-workspace-slide-content')).to_have_count(1)
    expect(cartes.nth(0).locator('.dm-workspace-slide-content table')).to_have_count(1)   # vraie miniature : le tableau de la slide 1
    # même chemin de rendu que PDF / PowerPoint (modèle, jamais le DOM peint) : aucun indicateur d'interface dans les miniatures
    expect(win.locator('.dm-ac-card__thumb [data-dm-ui-only], .dm-ac-card__thumb .dm-status-dot, .dm-ac-card__thumb .dm-status-legend')).to_have_count(0)
    expect(cartes.nth(2)).to_contain_text('Aucune automatisation')
    expect(cartes.nth(2).locator('[data-act=detail]')).to_be_disabled()
    # somme des cartes = total du projet
    par_carte = {k: sum(int(c.locator(f'[data-count={k}] b').text_content()) if c.locator(f'[data-count={k}]').count() else 0 for c in [cartes.nth(i) for i in range(3)]) for k in ('ok', 'warning', 'error')}
    assert par_carte == total, (par_carte, total)
    capture(page, 'P9-09-controle-global')
    # détail de la slide 1 : une ligne par objet, au premier plan
    cartes.nth(1).locator('[data-act=detail]').click()
    detail = win.locator('.dm-ac-detail-win')
    expect(detail).to_be_visible()
    expect(detail.locator('.dm-ac-row')).to_have_count(2)
    expect(detail.locator('.dm-ac-row').nth(0)).to_contain_text('Tableau : Retard')
    expect(detail.locator('.dm-ac-row').nth(0)).to_contain_text('Trame')
    capture(page, 'P9-09-detail-slide')
    page.keyboard.press('Escape')                       # ferme le détail seulement
    expect(detail).to_have_count(0)
    expect(win).to_be_visible()
    page.keyboard.press('Escape')                       # puis la fenêtre
    expect(win).to_have_count(0)
    # lecture seule : modèle identique, aucune entrée d'historique, aucune requête Excel
    assert save(page, pid)['slides'] == before['slides']
    expect(undo).to_be_disabled()
    assert excel == [], excel


def test_p909_meme_moteur_que_les_pastilles_de_la_slide(app):  # noqa: F811
    """Les compteurs de la fenêtre sont ceux des pastilles de la slide affichée (un seul moteur, aucun double comptage)."""
    page, pid = app()
    page.evaluate(SETUP, [pid, SPECS])
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id]')
    page.evaluate("TrameAtelier.chargerCatalogue(false).then(() => null)")
    reperage(page, True)
    page.wait_for_function("!document.querySelector('.dm-workspace-slide [data-dm-status=pending]')")
    page.get_by_role('tab', name='Accueil', exact=True).click()
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Contrôle des automatisations', exact=True).click()
    carte = page.locator('.dm-ac-card').nth(0)
    page.wait_for_function("""() => {
      const card = document.querySelector('.dm-ac-card');
      const dots = [...document.querySelectorAll('.dm-workspace-slide .dm-status-dot--cell')];
      return card && dots.length === 3 && !document.querySelector('[data-busy]') &&
        ['ok', 'warning', 'error'].every(k => Number(card.querySelector('[data-count=' + k + '] b')?.textContent || 0) ===
          dots.filter(d => d.getAttribute('data-dm-status') === k).length);
    }""")
    pastilles = page.locator('.dm-workspace-slide .dm-status-dot--cell').evaluate_all("els => els.map(e => e.getAttribute('data-dm-status'))")
    for k in ('ok', 'warning', 'error'):
        n = int(carte.locator(f'[data-count={k}] b').text_content()) if carte.locator(f'[data-count={k}]').count() else 0
        assert n == pastilles.count(k), (k, n, pastilles)
    assert len(pastilles) == 3
    # Repérage ON : les pastilles de la slide affichée n'entrent pas dans les miniatures (rendu depuis le modèle)
    expect(page.locator('.dm-ac-card__thumb [data-dm-ui-only], .dm-ac-card__thumb .dm-status-dot')).to_have_count(0)


SETUP_EXCEL = """async(id) => {
  const U = DeckMaker.utils, p = await (await fetch('api/projets/' + id)).json();
  p.reportingDate = '2026-08-31';
  const link = (n, kind, type, name) => ({ automationId: 'axl-' + n, name: name, kind: kind, source: { root: 'recette', path: 'Reporting\\Fonds.xlsx', sheet: 'Perf', objectType: type, objectName: name, scope: null }, keys: {}, lastRefresh: null });
  const g = U.createElement('chart'); g.elementId = 'gx'; g.name = 'Graphique Excel'; g.layout = { x: .05, y: .1, width: .5, height: .5, rotation: 0 };
  g.excelLink = link('g1', 'chart', 'chart', 'Graphique_Perf');
  const t = U.createElement('table'); t.elementId = 'tx'; t.name = 'Tableau Excel'; t.layout = { x: .6, y: .1, width: .35, height: .2, rotation: 0 };
  t.excelLink = link('t1', 'table', 'table', 'Tableau_Perf');
  p.slides[0].elements = [g, t];
  const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
  if (!r.ok) throw Error(await r.text());
}"""


def test_p909_p908_objets_excel_statut_reel_jamais_vert_sans_lecture(app):  # noqa: F811
    """Objets reliés à Excel (P9-12) : un statut par objet, repris tel quel ; non vérifié = gris, jamais vert ; aucune lecture de classeur."""
    page, pid = app()
    excel = []
    page.on('request', lambda rq: excel.append(rq.url) if '/api/excel' in rq.url else None)
    page.evaluate(SETUP_EXCEL, pid)
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id]')
    reperage(page, True)
    # P9-08 (A8) : une pastille pour le graphique Excel, avec son vrai statut (non vérifié = gris), nommée comme l'automatisation
    entree = page.locator('.dm-workspace-slide [data-dm-element-id=gx] .dm-status-dot--legend')
    expect(entree).to_have_count(1)
    assert entree.get_attribute('data-dm-status') == 'neutral' and entree.inner_text().strip() == 'Graphique_Perf'
    entree.click()
    expect(page.locator('.dm-status-pop')).to_contain_text('Graphique Excel')
    page.keyboard.press('Escape')
    # P9-09 : deux liaisons Excel, toutes deux grises ; aucune verte
    reperage(page, False)
    page.get_by_role('tab', name='Accueil', exact=True).click()
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Contrôle des automatisations', exact=True).click()
    win = page.locator('.dm-ac-dialog')
    expect(win.locator('.dm-ac-total [data-count=neutral] b')).to_have_text('2')
    expect(win.locator('.dm-ac-total [data-count=ok] b')).to_have_text('0')
    win.locator('[data-act=detail]').first.click()
    lignes = win.locator('.dm-ac-detail-win .dm-ac-row')
    expect(lignes).to_have_count(2)
    expect(lignes.nth(0)).to_contain_text('Excel')
    lignes.nth(0).locator('[data-act=object]').click()
    details = win.locator('.dm-ac-table')
    expect(details).to_contain_text('Fonds.xlsx')
    expect(details).to_contain_text('Perf')
    details.get_by_role('button', name='Graphique_Perf').click()
    expect(details.locator('.dm-ac-diagnostic')).to_contain_text('Source non vérifiée')
    assert excel == [], excel


def test_p909_repli_controle_sur_petit_ecran(app):  # noqa: F811
    page, pid = app()
    page.set_viewport_size({'width': 1200, 'height': 800})
    page.get_by_role('tab', name='Accueil', exact=True).click()
    btn = page.locator('.dm-workspace-ribbon').get_by_role('button', name='Contrôle des automatisations', exact=True)
    expect(btn.locator('.dm-ac-ribbon-btn__short')).to_be_visible()
    expect(btn.locator('.dm-ac-ribbon-btn__full').first).to_be_hidden()
    assert 'automatisations' in (btn.get_attribute('title') or '')      # infobulle = nom complet


def test_p909_fenetre_lisible_en_theme_sombre(app):  # noqa: F811
    page, pid = app()
    page.evaluate(SETUP, [pid, SPECS])
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id]')
    page.evaluate("document.documentElement.setAttribute('data-theme', 'dark')")
    page.get_by_role('tab', name='Accueil', exact=True).click()
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Contrôle des automatisations', exact=True).click()
    win = page.locator('.dm-ac-dialog')
    page.wait_for_function("!document.querySelector('.dm-ac-busy')")
    fond = win.evaluate("e => getComputedStyle(e).backgroundColor")
    texte = win.locator('.dm-ac-title h2').evaluate("e => getComputedStyle(e).color")
    assert fond != texte and fond != 'rgb(255, 255, 255)', (fond, texte)    # fenêtre sombre, texte distinct
    win.locator('[data-act=detail]').first.click()
    capture(page, 'P9-09-controle-theme-sombre')


def test_p909_cloture_d1_d4_moteur_reel():
    """D1 vérification fraîche, D2 signature complète, D3 mutualisation et limite de lectures, D4 compteur gris (JS réel)."""
    node = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
    r = subprocess.run([str(node), str(RACINE / "tests" / "p9_09_cloture_d1_d4.js"), RACINE.as_posix()], capture_output=True, text=True, timeout=120)
    assert r.returncode == 0 and "TOUT PASSE" in r.stdout, r.stdout + r.stderr
