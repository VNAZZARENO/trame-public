"""Champs numériques inline : gestes d'édition, conservation brute et liaisons protégées."""
import copy
from playwright.sync_api import expect
from banc_final_phase4 import final_scene  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_tableaux_excel import onglet
from test_personnalisation import annuler
from trame import projets


def setup_text(s, runs):
    s.create([])
    e = s.page.evaluate("() => DeckMaker.utils.createElement('text')")
    e['elementId'] = 'texte-nombre'; e['layout'].update(x=.1, y=.25, width=.8, height=.2)
    e['content'] = {'paragraphs': [{'runs': runs, 'level': 0, 'list': None}], 'text': ''.join(r['text'] for r in runs)}
    return e


def dialog(p):
    onglet(p, 'Insertion')
    p.locator('.dm-workspace-ribbon').get_by_role('button', name='Champ numérique…', exact=True).click()
    return p.get_by_role('dialog', name='Champ numérique', exact=True)


def fields(element):
    return [r['field'] for par in element['content']['paragraphs'] for r in par['runs'] if 'field' in r]


def test_inserer_et_formater_nombre_dans_phrase(final_scene):
    s, p = final_scene, final_scene.page
    prefix = 'Le rendement est de '
    e = setup_text(s, [{'text': prefix + ' ; identifiant 005.', 'style': {}}])
    pid = s.create([e]); before = s.element(pid, 'texte-nombre')
    inner = p.locator('.dm-workspace-slide .dm-workspace-text__inner')
    inner.dblclick(); p.keyboard.press('Control+Home')
    for _ in prefix: p.keyboard.press('ArrowRight')
    d = dialog(p)
    d.get_by_role('textbox', name='Valeur brute (vide = manquante)', exact=True).fill('005')
    d.get_by_role('button', name='Insérer le champ', exact=True).click(); expect(d.get_by_role('status')).to_contain_text('Nombre invalide')
    d.get_by_role('textbox', name='Valeur brute (vide = manquante)', exact=True).fill('0.10000000000000001')
    d.get_by_role('button', name='Insérer le champ', exact=True).click(); expect(d.get_by_role('status')).to_contain_text('serait arrondi')
    d.get_by_role('textbox', name='Valeur brute (vide = manquante)', exact=True).fill('12,5')
    d.get_by_role('combobox', name='Format numérique', exact=True).select_option('percent')
    d.get_by_role('spinbutton', name='Décimales', exact=True).fill('1')
    d.get_by_role('button', name='Insérer le champ', exact=True).click()
    expect(inner).to_contain_text('12,5\u202f%')
    p.keyboard.press('Escape'); s.save()
    after = s.element(pid, 'texte-nombre')
    assert after['content']['text'] == prefix + '\uFFFC ; identifiant 005.'
    assert fields(after) == [{'value': 12.5, 'format': {'kind': 'percent', 'decimals': 1, 'currency': None}, 'bindingId': None}]
    s.capture('task42_nombre_dans_phrase')
    annuler(p); s.save(); assert s.element(pid, 'texte-nombre') == before
    annuler(p, 'Control+y'); s.save(); assert s.element(pid, 'texte-nombre') == after
    p.reload(); inner.wait_for(); expect(inner).to_contain_text('12,5\u202f%')
    inner.dblclick(); p.keyboard.press('Control+End'); p.keyboard.type(' Suite 007')
    p.keyboard.press('Control+a'); p.keyboard.press('Control+c'); p.keyboard.press('Control+v')
    p.keyboard.press('Escape'); s.save()
    edited = s.element(pid, 'texte-nombre')
    assert fields(edited) == fields(after)
    assert edited['content']['text'].endswith('identifiant 005. Suite 007')
    inner.locator('.dm-numeric-field').dblclick(); d = dialog(p)
    for kind, value, decimals in [('currency', '-125.125', '3'), ('bps', '125', '0'), ('number', '', '6')]:
        d.get_by_role('combobox', name='Format numérique', exact=True).select_option(kind)
        d.get_by_role('textbox', name='Valeur brute (vide = manquante)', exact=True).fill(value)
        d.get_by_role('spinbutton', name='Décimales', exact=True).fill(decimals)
        d.get_by_role('button', name='Appliquer', exact=True).click()
        p.keyboard.press('Escape'); s.save()
        current = s.element(pid, 'texte-nombre'); assert len(fields(current)) == 1
        assert fields(current)[0]['value'] == (float(value) if value else None)
        inner.locator('.dm-numeric-field').dblclick(); d = dialog(p)
    d.get_by_role('checkbox', name='Préparer une liaison DataLoader pour ce champ', exact=True).check()
    d.get_by_role('button', name='Appliquer', exact=True).click()
    p.keyboard.press('Escape'); s.save()
    prepared = s.element(pid, 'texte-nombre')
    assert fields(prepared)[0]['bindingId'] == prepared['bindings'][0]['bindingId']
    assert prepared['bindings'][0]['role'] == 'cell' and prepared['bindings'][0]['seriesId'] is None
    # Même contrat côté navigateur et Python, sans retoucher les fixtures historiques.
    model = s.project(pid)
    for bad in [dict(value=True), dict(value=1e30), dict(format={'kind':'date','decimals':0,'currency':None}), dict(bindingId='absente')]:
        c = copy.deepcopy(model)
        f = next(r['field'] for r in c['slides'][0]['elements'][0]['content']['paragraphs'][0]['runs'] if 'field' in r)
        f.update(bad)
        assert not p.evaluate('p=>DeckMaker.utils.validateProject(p).ok', c)
        assert projets.erreurs(c)
        assert p.request.put(s.url + '/api/projets/' + pid, data={'projet':c, 'base':model['trame']['revision'], 'auteur':'Test'}).status == 422


def test_champ_relie_protege_et_copie_zone(final_scene):
    s, p = final_scene, final_scene.page
    field = {'value': 125, 'format': {'kind':'bps','decimals':0,'currency':None}, 'bindingId': 'champ-lie'}
    e = setup_text(s, [{'text': 'Écart : ', 'style': {}}, {'text':'\uFFFC', 'style':{}, 'field':field}, {'text':' ; code 005', 'style':{}}])
    e['bindings'] = [{'bindingId':'champ-lie','role':'cell','label':'Écart déclaré','seriesId':'fixture_taux|ZZTX10 XX|YIELD','universeId':'fixture_taux'}]
    pid = s.create([e]); before = s.element(pid, 'texte-nombre')
    inner = p.locator('.dm-workspace-slide .dm-workspace-text__inner')
    # Phase 6 (spec N°8 §1-3, §8, §9) : un champ RELIÉ se configure dans la sidebar Données unique, plus dans la boîte
    # « Champ numérique… » (réservée aux nombres manuels). Mêmes garanties : valeur brute non modifiable, format seul.
    inner.locator('.dm-numeric-field').dblclick()
    onglet(p, 'Insertion')
    p.locator('.dm-workspace-ribbon').get_by_role('button', name='Champ numérique…', exact=True).click()
    expect(p.get_by_role('dialog', name='Champ numérique', exact=True)).to_have_count(0)
    p.wait_for_selector('.dm-tdp[data-context=text][data-step=dates]')
    expect(p.locator('.dm-tdp [data-input=raw], .dm-tdp input[aria-label^="Valeur brute"]')).to_have_count(0)   # valeur brute non saisissable
    expect(p.locator('[data-result]')).to_contain_text('valeur conservée')
    p.locator('[data-input=fmt-decimals]').fill('2')
    p.locator('[data-act=apply]').click(); p.wait_for_selector('.dm-tdp[data-step=grid]')
    inner.dblclick()
    p.keyboard.press('Control+a'); p.keyboard.press('Backspace')
    expect(p.locator('.dm-workspace-toasts')).to_contain_text('Champ relié')
    p.keyboard.press('Escape'); s.save()
    after = s.element(pid, 'texte-nombre')
    assert fields(after)[0]['value'] == 125 and after['bindings'] == before['bindings']
    assert fields(after)[0]['format'] == {'kind': 'bps', 'decimals': 2, 'currency': None}   # le format a bien changé
    assert after['content']['text'] == before['content']['text']
    p.keyboard.press('Control+d'); s.save()
    copies = s.project(pid)['slides'][0]['elements']; assert len(copies) == 2
    assert fields(copies[1])[0]['bindingId'] != 'champ-lie'
    assert copies[1]['bindings'][0]['seriesId'] == before['bindings'][0]['seriesId']
    s.capture('task42_champ_relie')
    p.reload(); expect(p.locator('.dm-workspace-slide .dm-numeric-field')).to_have_count(2)
    # Remplacement réel de la liaison de la copie, valeur et format appliqués ensemble.
    copied_id = copies[1]['elementId']
    # Phase 6 : remplacement de source par la carte du champ dans la sidebar Données (plus de panneau « Choix Data » parallèle)
    p.locator('.dm-workspace-slide [data-dm-element-id="' + copied_id + '"]').click()
    onglet(p, 'Accueil'); p.locator('.dm-workspace-ribbon').get_by_role('button', name='Données', exact=True).click()
    p.locator('[data-field-card=f0] [data-act=field-link]').click()
    search = p.locator('[data-input=catalog-search]'); search.fill('ZZTX2'); search.press('Enter')
    p.locator('tr[data-series]').filter(has_text='ZZTX2 XX').first.click()
    p.get_by_role('button', name='Dates et format ›', exact=True).click()
    p.locator('[data-preset=fixed]').click()
    p.locator('[data-cell-date]').fill('2025-12-28'); p.locator('[data-cell-date]').dispatch_event('change')
    expect(p.locator('[data-result]')).to_contain_text('28/12/2025')
    p.locator('[data-input=confirm-replace]').check()
    p.locator('[data-act=apply]').click(); p.wait_for_selector('.dm-tdp[data-step=grid]')
    s.save(); updated = s.element(pid, copied_id)
    assert fields(updated)[0]['value'] == 12
    assert fields(updated)[0]['format'] == fields(copies[1])[0]['format']
    assert updated['bindings'][0]['seriesId'] == 'fixture_taux|ZZTX2 XX|YIELD'
    assert s.element(pid, 'texte-nombre') == after
    annuler(p); s.save(); assert s.element(pid, copied_id) == copies[1]
    annuler(p, 'Control+y'); s.save(); assert s.element(pid, copied_id) == updated


def test_remplacer_tout_conserve_les_champs(final_scene):
    """Rechercher et remplacer un mot voisin : champs numériques (reliés ou non) et liaisons intacts."""
    s, p = final_scene, final_scene.page
    def champ(value, binding):
        return {'text': '\uFFFC', 'style': {'bold': True}, 'field': {'value': value, 'format': {'kind': 'percent', 'decimals': 1, 'currency': None}, 'bindingId': binding}}
    e = setup_text(s, [{'text': 'Taux du mois : ', 'style': {}}, champ(3.25, 'champ-lie'), {'text': ' ; écart du mois : ', 'style': {}}, champ(-0.5, None), {'text': ' (mois).', 'style': {}}])
    e['bindings'] = [{'bindingId': 'champ-lie', 'role': 'cell', 'label': 'Taux déclaré', 'seriesId': 'fixture_taux|ZZTX10 XX|YIELD', 'universeId': 'fixture_taux'}]
    pid = s.create([e]); before = s.element(pid, 'texte-nombre')
    onglet(p, 'Accueil'); p.locator('.dm-workspace-ribbon').get_by_role('button', name='Remplacer', exact=True).click()
    p.get_by_label('Rechercher dans les slides').fill('mois'); p.get_by_label('Remplacer par').fill('trimestre')
    p.get_by_role('button', name='Remplacer tout', exact=True).click()
    expect(p.locator('.dm-workspace-toasts')).to_contain_text('3 remplacement(s)')
    s.save(); after = s.element(pid, 'texte-nombre')
    assert fields(after) == fields(before) and after['bindings'] == before['bindings']
    assert after['content']['text'] == before['content']['text'].replace('mois', 'trimestre')
