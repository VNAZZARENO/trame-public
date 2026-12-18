"""Intégration Phase 6 batchs 02 — test croisé dans UNE présentation (FastAPI + Edge réels, faux DataLoader, données
synthétiques) : tableau relié, demi-anneau (P6-15) et texte à plusieurs champs dynamiques (P6-17 à P6-19).

Date du reporting changée depuis la sidebar du tableau → recalcul des valeurs dépendantes (tableau + texte), format d'un
champ, Repérage ON/OFF, Undo/Redo, sauvegarde/F5, aucune perte de données ni de liaison."""
import pytest
from playwright.sync_api import expect
from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p6_batch02_textes import CHAMPS, LIAISONS, OBJ, champs, creer_texte, inner, style_de, resultat, valider, capture

DATE_FIXE = {'text': OBJ, 'style': {}, 'field': {'value': '2026-06-30', 'format': {'kind': 'date', 'decimals': 0, 'currency': None, 'pattern': 'dd/mm/yyyy'},
                                                 'bindingId': None, 'fieldId': 'fld-fixe', 'dateRule': {'kind': 'fixed', 'date': '2026-06-30'}}}


def par_id(p):
    return {e['elementId']: e for e in p['slides'][0]['elements']}


@pytest.mark.skip(reason="P10-26 (D2) : le scénario change la « date du reporting » depuis la sidebar du tableau (data-input=report-date) pour un recalcul collectif ; champ et recalcul supprimés (ancre = date du jour à Paris). Voir rapport de clôture P10-26")
def test_integration_tableau_demi_anneau_texte_reporting_formats_undo_f5(app):
    page, pid = app([{'rows': 2, 'cols': 2, 'values': [['Fonds', None], ['Autre', 'texte']], 'link': True,
                      'layout': {'x': .05, 'y': .55, 'width': .4, 'height': .3, 'rotation': 0}}])
    creer_texte(page, pid, CHAMPS[:6] + [{'text': ' fixe ', 'style': {}}, DATE_FIXE], {'bindings': LIAISONS[:2], 'keep': True})
    page.evaluate("""async id=>{const p=await(await fetch('api/projets/'+id)).json();
      const d=DeckMaker.utils.createElement('chart');DeckMaker.workspace.ops07.newChart(d,'halfDoughnut');
      d.elementId='d0';d.layout={x:.55,y:.5,width:.4,height:.42,rotation:0};p.slides[0].elements.push(d);
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
      if(!r.ok)throw Error(await r.text());}""", pid)
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id=d0] .dm-workspace-chart__pie--half')
    before = save(page, pid)
    e0 = par_id(before)
    assert set(e0) == {'t0', 'x0', 'd0'} and e0['d0']['style']['pie']['arc'] == 'half'
    expect(inner(page)).to_contain_text('Au 31 août 2026, A 108,31 B 208,28 fixe 30/06/2026')

    # 4-5. date du reporting changée depuis la sidebar du tableau → recalcul collectif tableau + texte, en une opération
    cellule = page.locator('.dm-workspace-slide [data-dm-element-id=t0] td[data-dm-row=r1][data-dm-col=c2]')
    cellule.click()
    cellule.click(button='right')
    page.locator('.dm-workspace-menu__label').filter(has_text='Ouvrir Données').click()
    page.wait_for_selector('.dm-tdp[data-context=table][data-step=grid]')
    page.locator('[data-act=dates]').click()
    page.locator('[data-input=report-date]').fill('2026-07-31')
    page.locator('[data-input=report-date]').dispatch_event('change')
    expect(page.locator('[data-extra]')).to_contain_text('1 autre(s) cellule(s)')
    expect(page.locator('[data-act=apply]')).to_be_enabled()
    page.locator('[data-act=apply]').click()
    page.wait_for_selector('.dm-tdp[data-step=grid]')
    apres_reporting = save(page, pid)
    e1 = par_id(apres_reporting)
    assert apres_reporting['reportingDate'] == '2026-07-31'
    assert e1['t0']['content']['rows'][0]['cells']['c2']['value'] == 107.31
    fs = {f['fieldId']: f for f in champs(e1['x0'])}
    assert fs['fld-ok']['value'] == 107.31 and fs['fld-date']['value'] == '2026-07-31'
    assert fs['fld-warn']['value'] == 208.28 and fs['fld-fixe']['value'] == '2026-06-30'          # références fixes intactes
    assert e1['d0'] == e0['d0']                                                                    # demi-anneau intact

    # 6. format d'un champ (clic sur le champ d'une zone sélectionnée) : valeur, source et observation inchangées
    page.locator('.dm-workspace-slide [data-dm-element-id=x0]').click()
    inner(page).locator('.dm-text-field--auto').nth(2).click()
    page.wait_for_selector('.dm-tdp[data-context=text][data-step=dates]')
    assert 'valeur et date d’observation conservées' in resultat(page)
    page.locator('[data-input=fmt-decimals]').fill('1')
    page.locator('[data-input=fmt-suffix]').fill('pts')
    valider(page)
    final = save(page, pid)
    e2 = par_id(final)
    f = {x['fieldId']: x for x in champs(e2['x0'])}['fld-warn']
    assert f['value'] == 208.28 and f['format'] == {'kind': 'number', 'decimals': 1, 'currency': None, 'suffix': 'pts'}
    assert e2['x0']['bindings'] == e1['x0']['bindings'] and e2['t0'] == e1['t0'] and e2['d0'] == e0['d0']

    # 9. Repérage ON/OFF : surcouche seulement (double trait sur les champs), rien d'enregistré
    bouton = page.locator('[data-ref=btnDetect]')
    if bouton.get_attribute('aria-checked') != 'true':
        bouton.click()
    assert style_de(inner(page).locator('.dm-text-field--auto').first, 'borderBottomStyle') == 'double'
    capture(page, 'INTEGRATION-tableau-demi-anneau-texte-reperage')
    bouton.click()
    assert style_de(inner(page).locator('.dm-text-field--auto').first, 'borderBottomStyle') == 'none'
    assert save(page, pid)['slides'] == final['slides']

    # 7. Undo/Redo : format puis reporting annulés pas à pas, puis rétablis
    page.locator('[data-ref=btnUndo]').click()
    assert save(page, pid)['slides'] == apres_reporting['slides']
    page.locator('[data-ref=btnUndo]').click()
    retour = save(page, pid)
    assert retour['slides'] == before['slides'] and (retour.get('reportingDate') or None) == (before.get('reportingDate') or None)
    page.locator('[data-ref=btnRedo]').click()
    page.locator('[data-ref=btnRedo]').click()
    assert save(page, pid)['slides'] == final['slides']

    # 8. sauvegarde + F5 : état final relu à l'identique, rendu des trois objets
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id=d0] .dm-workspace-chart__pie--half')
    relu = save(page, pid)
    assert relu['slides'] == final['slides'] and relu['reportingDate'] == '2026-07-31'
    expect(inner(page)).to_contain_text('Au 31 juillet 2026, A 107,31 B 208,3' + chr(160) + 'pts fixe 30/06/2026')

    # 10. aucune perte : mêmes éléments, mêmes liaisons (identifiants et séries) qu'au départ
    for eid in ('t0', 'x0', 'd0'):
        avant = sorted((b['bindingId'], b['seriesId']) for b in e0[eid]['bindings'])
        assert sorted((b['bindingId'], b['seriesId']) for b in par_id(relu)[eid]['bindings']) == avant, eid
