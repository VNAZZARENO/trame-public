"""V249 : champs stricts et concurrence pendant un geste réel, données synthétiques."""
import json
import os
import tempfile
from pathlib import Path

import pytest
from playwright.sync_api import expect

from test_calc_mode import trame  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p12_15_dimensions_tableaux import (
    cellule, champ, curseur, disposition, specs, regler, metier, hts, ratios, hauteurs, largeurs_pt,
)

PREUVES = Path(os.environ.get('P12_15_V249_PREUVES', str(Path(tempfile.gettempdir()) / 'trame-p12-15-v249-preuves')))


def observer(page):
    def script(route):
        response = route.fetch()
        route.fulfill(response=response, body=response.text() + """
;(() => {const mount = DeckMaker.workspace.mount;
DeckMaker.workspace.mount = function() {window.__dimsources=arguments[1].calculationSources;
const w = mount.apply(this, arguments); window.__dimws = w; return w;};})();
""")
    page.route('**/workspace.js*', script)
    page.reload()
    page.wait_for_function('window.__dimws')


def projet(page):
    return page.evaluate('() => __dimws.getProject()')


def table(p, eid='t0'):
    return next(e for s in p['slides'] for e in s['elements'] if e['elementId'] == eid)


def preuve(nom, **etats):
    PREUVES.mkdir(parents=True, exist_ok=True)
    (PREUVES / (nom + '.json')).write_text(json.dumps(etats, ensure_ascii=False, indent=2), encoding='utf-8')


@pytest.mark.parametrize('bad', ['12abc', '0abc'])
def test_prefixe_numerique_refuse(app, bad):
    page, pid = app(specs(rows=3, cols=3))
    regler(page, pid, 'e.style.rowStyles={r1:{heightPt:20},r2:{heightPt:30},r3:{heightPt:40}};')
    observer(page)
    cellule(page, 2, 1).click()
    f = champ(page, 'Hauteur')
    avant = projet(page)
    texte, slider = f.input_value(), curseur(page, 'Hauteur').input_value()
    f.fill(bad); f.press('Enter')
    apres = projet(page)
    preuve('prefixe_' + bad, avant=avant, apres=apres)
    assert apres == avant
    expect(f).to_have_value(texte)
    expect(curseur(page, 'Hauteur')).to_have_value(slider)
    expect(page.locator('[data-ref=btnUndo]')).to_be_disabled()


@pytest.mark.parametrize('label,invalides', [
    ('Hauteur', ['12abc', '0abc', '1 2', '12.5abc', '', '   ', 'NaN', 'Infinity', '-1', '3.99', '400.01', '1,2,3']),
    ('Largeur', ['12abc', '0abc', '1 2', '12.5abc', '', '   ', 'NaN', 'Infinity', '-1', '0.5', '100.01', '1.2.3']),
])
def test_matrice_invalide_restaure_modele_rendu_historique(app, label, invalides):
    page, pid = app(specs(rows=3, cols=3))
    observer(page)
    cellule(page, 2, 1).click()
    f = champ(page, label)
    reference = projet(page)
    texte, slider = f.input_value(), curseur(page, label).input_value()
    mesure = hauteurs(page) if label == 'Hauteur' else largeurs_pt(page)
    for valeur in invalides:
        f.fill(valeur); f.press('Enter')
        assert projet(page) == reference, (label, valeur)
        expect(f).to_have_value(texte)
        expect(curseur(page, label)).to_have_value(slider)
        expect(page.locator('[data-ref=btnUndo]')).to_be_disabled()
        assert (hauteurs(page) if label == 'Hauteur' else largeurs_pt(page)) == mesure


def debut(page, label='Hauteur', valeur=60):
    cellule(page, 2, 1).click()
    cur = curseur(page, label)
    cur.dispatch_event('pointerdown', {'button': 0})
    cur.focus()
    cur.evaluate('(n,v) => {n.value=String(v); n.dispatchEvent(new Event("input", {bubbles:true}));}', valeur)
    page.wait_for_function("([label,v]) => document.querySelector('input.dm-workspace-dim__field[aria-label^=\"'+label+'\"]').value.replace(',','.') == v", arg=[label, valeur])
    page.wait_for_function("() => __dimws.getProject().slides[0].elements[0].style.rowStyles?.r2?.heightPt === 60" if label == 'Hauteur'
                           else "() => __dimws.getProject().slides[0].elements[0].style.columnStyles.c1.widthRatio === 0.6")
    return cur


def actualiser(page, eid):
    result = page.evaluate("""async eid => {
      const source=__dimsources, original=source.points, rank=eid==='t0'?1:2;
      source.points=async function(id,fresh) {
        const points=await original.call(this,id,fresh);
        return points.map(p=>id==='fixture_fonds|ZZF0'+rank+' XX|NAV' && p.date==='2026-08-31'
          ? {...p,value:100*rank+108.31}:p);
      };
      try {return await __dimws.recalculate(true);} finally {source.points=original;}
    }""", eid)
    assert result['ok'], result


@pytest.mark.parametrize('fin', ['annuler', 'valider'])
@pytest.mark.parametrize('eid', ['t0', 't1'])
def test_concurrence_financiere_pendant_geste(app, fin, eid):
    page, pid = app([dict(specs(rows=3, cols=3, link=True)[0], layout={**specs()[0]['layout'], 'width': .4}),
                     dict(specs(rows=3, cols=3, link=True)[0], layout={**specs()[0]['layout'], 'x': .55, 'width': .4})])
    regler(page, pid, "const other=p.slides[0].elements[1]; other.bindings[0].seriesId='fixture_fonds|ZZF02 XX|NAV'; other.content.rows[0].cells.c2.value=208.31;")
    observer(page)
    page.locator('[data-ref=btnCalc]').click()
    cellule(page, 1, 3).click()
    page.keyboard.type('=B1/2'); page.keyboard.press('Enter')
    assert table(projet(page))['content']['rows'][0]['cells']['c3']['formula']['expr'] == '=B1/2'
    avant = projet(page)
    cur = debut(page)
    apercu = projet(page)
    actualiser(page, eid)
    concurrent = projet(page)
    assert table(concurrent, eid)['content']['rows'][0]['cells']['c2']['value'] == (208.31 if eid == 't0' else 308.31)
    if fin == 'annuler':
        cur.press('Escape')
    else:
        cur.dispatch_event('change')
    apres = projet(page)
    preuve('concurrence_' + fin + '_' + eid, avant=avant, apercu=apercu, concurrent=concurrent, apres=apres)
    if eid == 't0':
        page.screenshot(path=str(PREUVES / ('concurrence_' + fin + '.png')))
    assert metier(table(apres, eid)) == metier(table(concurrent, eid))
    assert metier(table(apres, 't1' if eid == 't0' else 't0')) == metier(table(concurrent, 't1' if eid == 't0' else 't0'))
    assert hts(table(apres))[1] == (None if fin == 'annuler' else 60)
    page.locator('[data-ref=btnUndo]').click()
    annule = projet(page)
    if fin == 'valider':
        assert hts(table(annule)) == hts(table(avant))
        assert metier(table(annule, eid)) == metier(table(concurrent, eid))
        page.locator('[data-ref=btnUndo]').click()
    assert metier(table(projet(page), eid)) == metier(table(avant, eid))
    page.locator('[data-ref=btnRedo]').click()
    assert metier(table(projet(page), eid)) == metier(table(concurrent, eid))
    if fin == 'valider':
        page.locator('[data-ref=btnRedo]').click()
        assert hts(table(projet(page)))[1] == 60
    assert metier(table(save(page, pid), eid)) == metier(table(concurrent, eid))
    page.reload(); page.wait_for_function('window.__dimws')
    assert metier(table(projet(page), eid)) == metier(table(concurrent, eid))


@pytest.mark.parametrize('label,lo,hi', [('Hauteur', 4, 400), ('Largeur', 1, 100)])
def test_decimales_separateurs_bornes_et_zero_automatique(app, label, lo, hi):
    page, pid = app(specs(rows=3, cols=1, values=[[''], [''], ['']]))
    observer(page)
    cellule(page, 2, 1).click()
    f = champ(page, label)
    for valeur in ['12,5', '12.5', '+12.5', '1.25e1', ' 12,5 ', '0 012,5', '0\u00a0012,5', '0\u202f012,5', str(lo), str(hi), '0']:
        f.fill(valeur); f.press('Enter')
        t = table(projet(page))
        stored = hts(t)[1] if label == 'Hauteur' else ratios(t)[0]
        wanted = float(valeur.strip().replace('\u00a0', '').replace('\u202f', '').replace(' ', '').replace(',', '.'))
        assert stored == ((wanted if label == 'Hauteur' else wanted / 100) if wanted else None), (label, valeur, stored)
        display = float(f.input_value().replace(',', '.'))
        slider = curseur(page, label)
        expected = max(float(slider.get_attribute('min')), min(float(slider.get_attribute('max')), display))
        assert abs(float(slider.input_value()) - expected) <= .51
    saved = table(save(page, pid))
    page.reload(); page.wait_for_function('window.__dimws')
    assert table(projet(page)) == saved


@pytest.mark.parametrize('action', ['selection', 'slide', 'suppression', 'undo', 'invalide'])
def test_contexte_et_evenements_residuels_ne_perdent_pas_actualisation(app, action):
    page, pid = app([dict(specs(rows=3, cols=3, link=True)[0], layout={**specs()[0]['layout'], 'width': .4}),
                     dict(specs(rows=3, cols=3, link=True)[0], layout={**specs()[0]['layout'], 'x': .55, 'width': .4}, slide=1 if action == 'slide' else 0)])
    observer(page)
    avant = projet(page)
    cur = debut(page)
    handle = cur.element_handle()
    actualiser(page, 't0')
    concurrent = projet(page)
    if action == 'selection':
        page.evaluate("__dimws.selectElement('t1')")
    elif action == 'slide':
        page.evaluate('__dimws.selectSlide(__dimws.getProject().slides[1].slideId)')
    elif action == 'suppression':
        page.get_by_role('tab', name='Accueil', exact=True).dispatch_event('click')
        page.get_by_role('button', name='Supprimer', exact=True).dispatch_event('click')
    elif action == 'undo':
        page.locator('[data-ref=btnUndo]').dispatch_event('click')
    else:
        f = champ(page, 'Hauteur')
        f.fill('12abc'); f.press('Enter')
    apres = projet(page)
    # Le reliquat de l'ancien curseur ne doit viser aucun nouvel objet.
    handle.evaluate('(n) => {n.value="80"; n.dispatchEvent(new Event("input",{bubbles:true})); n.dispatchEvent(new Event("change",{bubbles:true}));}')
    residuel = projet(page)
    preuve('contexte_' + action, avant=avant, concurrent=concurrent, apres=apres, residuel=residuel)
    assert residuel == apres
    for eid in ['t0', 't1']:
        if action == 'suppression' and eid == 't0':
            assert all(e['elementId'] != 't0' for s in apres['slides'] for e in s['elements'])
        else:
            assert metier(table(apres, eid)) == metier(table(concurrent, eid))
            assert hts(table(apres, eid)) == hts(table(avant, eid))


def test_pas_clavier_un_seul_undo_et_redo_coherent_apres_annulation(app):
    page, pid = app(specs(rows=3, cols=3, link=True))
    regler(page, pid, 'e.style.rowStyles={r2:{heightPt:20}};')
    observer(page)
    cellule(page, 2, 1).click()
    cur = curseur(page, 'Hauteur')
    for _ in range(3):
        cur.press('ArrowRight')
    assert hts(table(projet(page)))[1] == 23
    page.locator('[data-ref=btnUndo]').click()
    assert hts(table(projet(page)))[1] == 20
    expect(page.locator('[data-ref=btnUndo]')).to_be_disabled()
    debut(page).press('Escape')
    assert hts(table(projet(page)))[1] == 20
    page.locator('[data-ref=btnRedo]').click()
    assert hts(table(projet(page)))[1] == 23
    page.locator('[data-ref=btnUndo]').click()
    cur = debut(page)
    actualiser(page, 't0')
    concurrent = projet(page)
    cur.press('Escape')
    expect(page.locator('[data-ref=btnRedo]')).to_be_disabled()
    assert hts(table(projet(page)))[1] == 20
    assert metier(table(projet(page))) == metier(table(concurrent))
    page.locator('[data-ref=btnUndo]').click()
    assert table(projet(page))['content']['rows'][0]['cells']['c2']['value'] == 108.31
    page.locator('[data-ref=btnRedo]').click()
    assert metier(table(projet(page))) == metier(table(concurrent))
