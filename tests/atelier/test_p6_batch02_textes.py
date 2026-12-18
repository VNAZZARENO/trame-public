"""Phase 6 batch 02 (P6-17 à P6-19) : textes dynamiques sur le vrai serveur FastAPI et Edge, faux DataLoader déterministe,
projets synthétiques uniquement. Aucun appel au vrai DataLoader, aucune donnée métier."""
import copy
import os
import pytest
from pathlib import Path

from playwright.sync_api import expect
from trame import projets
from test_p5_batch3_clipboard import app, trame, save  # noqa: F401

OBJ = chr(0xFFFC)
PHRASE = [('Au ', {}), ('30/09/2026', {'bold': True}), (', le fonds réalise ', {}), ('+4,35 %', {'italic': True, 'color': '#1F7A4D'}),
          (', contre ', {}), ('2,18 %', {'underline': True}), (' pour son indice.', {})]


def creer_texte(page, pid, runs=None, extra=None):
    """Projet synthétique : une zone de texte multistyle (et éventuellement un tableau relié), reporting au 31/08/2026."""
    runs = runs or [{'text': t, 'style': s} for t, s in PHRASE]
    page.evaluate("""async([id,runs,extra])=>{
      const p=await(await fetch('api/projets/'+id)).json();
      p.reportingDate='2026-08-31';
      const e=DeckMaker.utils.createElement('text');e.elementId='x0';e.name='Commentaire de gestion';
      e.layout={x:.04,y:.12,width:.92,height:.25,rotation:0};e.style.fontSizePt=14;
      e.content={paragraphs:[{runs:runs,level:0,list:null},{runs:[{text:'Deuxième paragraphe intact.',style:{}}],level:0,list:null}],text:''};
      e.content.text=DeckMaker.utils.text.toPlainText(e.content.paragraphs);
      if(extra&&extra.bindings)e.bindings=extra.bindings;
      if(extra&&extra.keep)p.slides[0].elements.push(e);else p.slides[0].elements=[e];
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
      if(!r.ok)throw Error(await r.text());
    }""", [pid, runs, extra or {}])
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id=x0]')


def texte(p):
    return p['slides'][0]['elements'][0]


def champs(el):
    return [r['field'] for par in el['content']['paragraphs'] for r in par['runs'] if 'field' in r]


def runs0(el):
    return el['content']['paragraphs'][0]['runs']


def inner(page):
    return page.locator('.dm-workspace-slide [data-dm-element-id=x0] .dm-workspace-text__inner')


def onglet(page, nom):
    page.locator('.dm-workspace-ribbon [role=tab]').filter(has_text=nom).first.click()


def bouton(page):
    return page.locator('.dm-workspace-ribbon').get_by_role('button', name='Automatiser texte', exact=True)


def editer(page):
    zone = inner(page)
    zone.dblclick()
    page.wait_for_function("document.activeElement && document.activeElement.classList.contains('dm-workspace-text__inner')")
    return zone


def selectionner(page, debut, fin, paragraphe=0):
    """Sélectionne [debut, fin) dans le paragraphe (positions du modèle : chaque champ compte pour 1)."""
    page.keyboard.press('Control+Home')
    for _ in range(paragraphe):
        page.keyboard.press('ArrowDown')
    page.keyboard.press('Home')
    for _ in range(debut):
        page.keyboard.press('ArrowRight')
    for _ in range(fin - debut):
        page.keyboard.press('Shift+ArrowRight')


def capture(page, name):
    folder = os.environ.get('TRAME_P6_AUDIT_DIR')
    if folder:
        path = Path(folder) / 'captures'
        path.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(path / (name + '.png')), animations='disabled')


NUM = {'kind': 'number', 'decimals': 2, 'currency': None}
CHAMPS = [
    {'text': 'Au ', 'style': {}},
    {'text': OBJ, 'style': {'bold': True}, 'field': {'value': '2026-08-31', 'format': {'kind': 'date', 'decimals': 0, 'currency': None, 'pattern': 'd mmmm yyyy'},
                                                    'bindingId': None, 'fieldId': 'fld-date', 'dateRule': {'kind': 'report'}}},
    {'text': ', A ', 'style': {}},
    {'text': OBJ, 'style': {}, 'field': {'value': 108.31, 'format': NUM, 'bindingId': 'b-ok', 'fieldId': 'fld-ok'}},
    {'text': ' B ', 'style': {}},
    {'text': OBJ, 'style': {}, 'field': {'value': 208.28, 'format': NUM, 'bindingId': 'b-warn', 'fieldId': 'fld-warn'}},
    {'text': ' C ', 'style': {}},
    {'text': OBJ, 'style': {}, 'field': {'value': None, 'format': NUM, 'bindingId': 'b-err', 'fieldId': 'fld-err'}},
    {'text': ' souligné', 'style': {'underline': True}},
]
LIAISONS = [
    {'bindingId': 'b-ok', 'role': 'cell', 'label': 'Texte — ZZF01', 'seriesId': 'fixture_fonds|ZZF01 XX|NAV', 'universeId': 'fixture_fonds',
     'dateRule': {'kind': 'report'}, 'observation': {'requested': '2026-08-31', 'observed': '2026-08-31'}},
    {'bindingId': 'b-warn', 'role': 'cell', 'label': 'Texte — ZZF02', 'seriesId': 'fixture_fonds|ZZF02 XX|NAV', 'universeId': 'fixture_fonds',
     'dateRule': {'kind': 'fixed', 'date': '2026-08-30'}, 'observation': {'requested': '2026-08-30', 'observed': '2026-08-28'}},
    {'bindingId': 'b-err', 'role': 'cell', 'label': 'Texte — ZZF03', 'seriesId': 'fixture_fonds|ZZF03 XX|NAV', 'universeId': 'fixture_fonds', 'dateRule': {'kind': 'report'}},
]


def style_de(locator, prop):
    return locator.evaluate('(e,p)=>getComputedStyle(e)[p]', prop)


def ouvrir_donnees(page):
    """Zone sélectionnée puis Données (Accueil) : accueil de la sidebar, cartes des champs."""
    page.locator('.dm-workspace-slide [data-dm-element-id=x0]').click()
    onglet(page, 'Accueil')
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Données', exact=True).click()
    page.wait_for_selector('.dm-tdp[data-context=text][data-step=grid]')


def automatiser(page):
    bouton(page).click()
    page.wait_for_selector('.dm-tdp[data-context=text]')


def choisir_serie(page, ticker):
    search = page.locator('[data-input=catalog-search]')
    search.fill(ticker)
    search.press('Enter')
    page.locator('tr[data-series]').filter(has_text=ticker).first.click()
    page.get_by_role('button', name='Dates et format ›', exact=True).click()
    page.wait_for_selector('.dm-tdp[data-step=dates]')


def resultat(page):
    slot = page.locator('[data-result]')
    expect(slot).not_to_have_text('Lecture du DataLoader…')
    return slot.inner_text()


def valider(page):
    page.locator('[data-act=apply]').click()
    page.wait_for_selector('.dm-tdp[data-step=grid]')


def test_p617_bouton_unique_place_et_contextuel(app):
    """Bouton unique sous « Données » (Accueil › Panneaux), désactivé hors édition d'un texte, aucun autre bouton ajouté."""
    page, pid = app([{'rows': 2, 'cols': 2, 'values': [[1, 2], [3, 4]]}])
    creer_texte(page, pid)
    page.evaluate("""async id=>{const p=await(await fetch('api/projets/'+id)).json();const t=DeckMaker.utils.createElement('table');t.elementId='t9';
      t.layout={x:.05,y:.6,width:.3,height:.3,rotation:0};p.slides[0].elements.push(t);
      await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});}""", pid)
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id=x0]')
    onglet(page, 'Accueil')
    groupe = page.locator('.dm-workspace-ribbon [role=group][aria-label=Panneaux]')
    noms = [n.strip() for n in groupe.get_by_role('button').all_inner_texts() if n.strip()]
    assert noms == ['Commentaires', 'Données', 'Automatiser texte', 'Excel', 'Contrôle des'+chr(10)+'automatisations'], noms   # sous « Données », à côté de « Commentaires » ; P9-12 (A1) : Excel, colonne propre ; P9-09 (A7) : Contrôle des automatisations, sur deux lignes
    assert page.locator('.dm-workspace-ribbon').get_by_role('button', name='Insérer un champ dynamique').count() == 0
    assert page.locator('.dm-workspace-ribbon').get_by_role('button', name='Automatiser la sélection').count() == 0
    expect(bouton(page)).to_be_disabled()
    page.locator('.dm-workspace-slide [data-dm-element-id=t9]').click()
    expect(bouton(page)).to_be_disabled()
    assert 'zone de texte' in bouton(page).get_attribute('title')
    page.locator('.dm-workspace-slide [data-dm-element-id=x0]').click()
    expect(bouton(page)).to_be_disabled()   # sélectionnée sans champ ni curseur : indication explicite
    editer(page)
    expect(bouton(page)).to_be_enabled()
    capture(page, 'P6-17-ruban-bouton')


def test_p617_p618_date_selection_visualiser_annuler_puis_valider(app):
    page, pid = app()
    creer_texte(page, pid)
    before = save(page, pid)
    editer(page)
    selectionner(page, 3, 13)   # « 30/09/2026 », en gras
    automatiser(page)
    # la session d'édition est validée sans changement, la sidebar s'ouvre sur le catalogue avec « Date » en tête
    page.wait_for_selector('.dm-tdp[data-step=catalog]')
    cartes = page.locator('.dm-tdp-universe')
    expect(cartes.first).to_have_attribute('data-universe', '@trame-date')
    assert cartes.count() >= 3   # Date + univers DataLoader habituels
    assert page.locator('.dm-tdp-steps .dm-tdp-step').all_text_contents() == ['1Catalogue', '2Dates et format']
    capture(page, 'P6-18-catalogue-date')
    cartes.first.click()
    page.get_by_role('button', name='Dates et format ›', exact=True).click()
    page.wait_for_selector('.dm-tdp[data-step=dates]')
    assert '31/08/2026' in resultat(page)
    expect(page.locator('[data-preset=latest]')).to_be_disabled()   # sans objet pour une date interne
    page.locator('[data-input=fmt-pattern]').select_option('d mmmm yyyy')
    expect(page.locator('[data-format-sample]')).to_have_text('31 août 2026')
    # Visualiser ON : directement dans le paragraphe ; OFF : texte exactement antérieur
    page.locator('[data-act=preview]').click()
    expect(inner(page)).to_contain_text('Au 31 août 2026, le fonds réalise +4,35 %, contre 2,18 % pour son indice.')
    page.locator('[data-preset="1m"]').click()
    expect(inner(page)).to_contain_text('Au 31 juillet 2026, le fonds')
    capture(page, 'P6-18-visualiser-date')
    page.locator('[data-act=preview]').click()
    expect(inner(page)).to_contain_text('Au 30/09/2026, le fonds')
    page.locator('[data-act=preview]').click()
    expect(inner(page)).to_contain_text('Au 31 juillet 2026')
    page.locator('[data-act=cancel]').click()
    expect(inner(page)).to_contain_text('Au 30/09/2026, le fonds')
    assert save(page, pid)['slides'] == before['slides']   # annulation : aucune trace
    # second parcours, validé
    editer(page)
    selectionner(page, 3, 13)
    automatiser(page)
    page.locator('.dm-tdp-universe').first.click()
    page.get_by_role('button', name='Dates et format ›', exact=True).click()
    page.locator('[data-preset="1m"]').click()
    page.locator('[data-input=fmt-pattern]').select_option('mmmm yyyy')
    expect(page.locator('[data-format-sample]')).to_have_text('Juillet 2026')
    valider(page)
    expect(inner(page)).to_contain_text('Au Juillet 2026, le fonds réalise +4,35 %, contre 2,18 % pour son indice.')
    after = save(page, pid)
    el, el0 = texte(after), texte(before)
    r = runs0(el)
    assert r[0] == runs0(el0)[0] and r[2:] == runs0(el0)[2:]   # texte voisin et styles intacts
    assert r[1]['text'] == OBJ and r[1]['style'] == {'bold': True}
    f = r[1]['field']
    assert f['value'] == '2026-07-31' and f['bindingId'] is None
    assert f['format'] == {'kind': 'date', 'decimals': 0, 'currency': None, 'pattern': 'mmmm yyyy'}
    assert f['dateRule'] == {'kind': 'offset', 'n': 1, 'unit': 'months'}
    assert f['fieldId'].startswith('fld-') and el['bindings'] == el0['bindings']
    assert el['content']['paragraphs'][1] == el0['content']['paragraphs'][1]
    page.locator('[data-ref=btnUndo]').click()
    assert save(page, pid)['slides'] == before['slides']
    page.locator('[data-ref=btnRedo]').click()
    assert save(page, pid)['slides'] == after['slides']
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    expect(inner(page)).to_contain_text('Au Juillet 2026, le fonds')
    assert save(page, pid)['slides'] == after['slides']


def test_p618_valeur_dataloader_formats_et_insertion_au_curseur(app):
    page, pid = app()
    creer_texte(page, pid)
    before = save(page, pid)
    editer(page)
    selectionner(page, 32, 39)   # « +4,35 % », italique coloré
    automatiser(page)
    choisir_serie(page, 'ZZF02')
    assert '31/08/2026' in resultat(page) and '208,31' in resultat(page)
    expect(page.locator('[data-format-sample]')).to_have_text('208,31')
    page.locator('[data-input=fmt-decimals]').fill('1')
    page.locator('[data-input=fmt-plus]').check()
    page.locator('[data-input=fmt-suffix]').fill('pts')
    expect(page.locator('[data-format-sample]')).to_have_text('+208,3' + chr(160) + 'pts')
    page.locator('[data-act=preview]').click()
    expect(inner(page)).to_contain_text('le fonds réalise +208,3' + chr(160) + 'pts, contre 2,18 %')
    page.locator('[data-input=fmt-thousands]').uncheck()
    page.locator('[data-input=fmt-kind]').select_option('currency')
    expect(page.locator('[data-format-sample]')).to_contain_text('€')
    expect(inner(page)).to_contain_text('€')   # l'aperçu suit le format sans relire les données
    page.locator('[data-input=fmt-kind]').select_option('number')
    page.locator('[data-input=fmt-thousands]').check()
    capture(page, 'P6-18-format-valeur')
    valider(page)
    after = save(page, pid)
    el = texte(after)
    f = runs0(el)[3]['field']
    b = next(x for x in el['bindings'] if x['bindingId'] == f['bindingId'])
    assert f['value'] == 208.31 and isinstance(f['value'], float)   # valeur brute intacte, type numérique
    assert f['format'] == {'kind': 'number', 'decimals': 1, 'currency': None, 'plusSign': True, 'suffix': 'pts'}
    assert runs0(el)[3]['style'] == {'italic': True, 'color': '#1F7A4D'}
    assert b['seriesId'] == 'fixture_fonds|ZZF02 XX|NAV' and b['role'] == 'cell'
    assert b['dateRule'] == {'kind': 'report'} and b['observation'] == {'requested': '2026-08-31', 'observed': '2026-08-31'}
    # insertion au curseur, en fin de phrase, avec une date précise tombant un dimanche (observation du vendredi)
    zone = editer(page)
    page.keyboard.press('Control+Home')
    page.keyboard.press('End')
    page.keyboard.press('ArrowLeft')   # avant le point final
    page.keyboard.type(' (VL ')
    automatiser(page)
    choisir_serie(page, 'ZZF03')
    page.locator('[data-preset=fixed]').click()
    page.locator('[data-cell-date]').fill('2026-08-30')
    page.locator('[data-cell-date]').dispatch_event('change')
    assert 'demandée 30/08/2026, écart 2 j' in resultat(page) and '308,28' in resultat(page)
    valider(page)
    zone.dblclick()
    page.keyboard.press('Control+Home')
    page.keyboard.press('End')
    page.keyboard.press('ArrowLeft')
    page.keyboard.type(')')
    page.keyboard.press('Escape')
    final = save(page, pid)
    el = texte(final)
    assert el['content']['text'].startswith('Au 30/09/2026, le fonds réalise ' + OBJ + ', contre 2,18 % pour son indice (VL ' + OBJ + ').')
    expect(inner(page)).to_contain_text('le fonds réalise +208,3' + chr(160) + 'pts, contre 2,18 % pour son indice (VL 308,28).')
    fs = champs(el)
    assert len(fs) == 2 and len({x['fieldId'] for x in fs}) == 2 and len(el['bindings']) == 2
    b2 = next(x for x in el['bindings'] if x['bindingId'] == fs[1]['bindingId'])
    assert fs[1]['value'] == 308.28 and b2['observation'] == {'requested': '2026-08-30', 'observed': '2026-08-28'}
    assert b2['dateRule'] == {'kind': 'fixed', 'date': '2026-08-30'}
    assert el['content']['paragraphs'][1] == texte(before)['content']['paragraphs'][1]
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    assert save(page, pid)['slides'] == final['slides']
    capture(page, 'P6-18-deux-champs')


def test_p619_reperage_double_soulignement_trois_couleurs(app):
    page, pid = app()
    creer_texte(page, pid, CHAMPS, {'bindings': LIAISONS})   # le serveur accepte le contrat étendu
    before = save(page, pid)
    spans = inner(page).locator('.dm-text-field--auto')
    expect(spans).to_have_count(4)
    expect(inner(page)).to_contain_text('Au 31 août 2026, A 108,31 B 208,28 C Non renseigné souligné')
    souligne = inner(page).locator('.dm-workspace-tr').filter(has_text='souligné')
    if page.locator('[data-ref=btnDetect]').get_attribute('aria-checked') == 'true':
        page.locator('[data-ref=btnDetect]').click()   # le banc démarre en Repérage ON : on part de OFF
    for i in range(4):
        assert style_de(spans.nth(i), 'borderBottomStyle') == 'none'   # Repérage OFF : aucun repère
    assert 'underline' in style_de(souligne, 'textDecorationLine')
    page.locator('[data-ref=btnDetect]').click()
    # P6-21 (N°10 règle 5) : statuts vérifiés contre le DataLoader ; gris tant que la lecture est en cours, puis l'état réel
    page.wait_for_function("!document.querySelector('.dm-workspace-slide [data-dm-field-status=pending]')")
    couleurs = [style_de(spans.nth(i), 'borderBottomColor') for i in range(4)]
    assert couleurs == ['rgb(18, 183, 106)', 'rgb(18, 183, 106)', 'rgb(247, 144, 9)', 'rgb(240, 68, 56)'], couleurs
    for i in range(4):
        assert style_de(spans.nth(i), 'borderBottomStyle') == 'double'
        assert style_de(spans.nth(i), 'backgroundColor') == 'rgba(0, 0, 0, 0)' and style_de(spans.nth(i), 'outlineStyle') == 'none'
    assert style_de(inner(page).locator('.dm-workspace-tr').nth(2), 'borderBottomStyle') == 'none'   # texte statique voisin
    assert 'underline' in style_de(souligne, 'textDecorationLine') and style_de(souligne, 'borderBottomStyle') == 'none'
    assert page.locator('.dm-workspace-slide .dm-text-field--auto .dm-workspace-badge, .dm-workspace-slide [class*=pastille]').count() == 0
    # P6-21 (N°10) : la raison du statut est dans la mini-fenêtre au survol (remplace l'info-bulle native de P6-19)
    pop = page.locator('.dm-status-pop')
    spans.nth(2).hover()
    expect(pop).to_be_visible()
    expect(pop).to_contain_text('Champ texte · Avertissement')
    for attendu in ('DataLoader · Fonds fictif 02 · NAV', 'Date demandée30/08/2026', 'Date observée28/08/2026', 'Décalage2 jours', 'date antérieure'):
        expect(pop).to_contain_text(attendu)
    spans.nth(3).hover()
    expect(pop).to_contain_text('Champ texte · Erreur')
    expect(pop).to_contain_text('Valeur absente')
    page.mouse.move(2, 2)
    largeur = [spans.nth(i).bounding_box()['width'] for i in range(4)]
    onglet(page, 'Affichage')
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Zoom avant', exact=True).click()
    assert style_de(spans.nth(2), 'borderBottomStyle') == 'double'
    assert spans.nth(2).bounding_box()['width'] > largeur[2]   # suit le zoom et la longueur du champ
    capture(page, 'P6-19-reperage-trois-couleurs')
    page.locator('[data-ref=btnDetect]').click()
    assert style_de(spans.nth(2), 'borderBottomStyle') == 'none'
    assert save(page, pid)['slides'] == before['slides']   # surcouche d'éditeur : rien n'est enregistré dans le modèle


def test_p619_modifier_remplacer_delier_supprimer_undo_f5(app):
    page, pid = app()
    creer_texte(page, pid, CHAMPS, {'bindings': LIAISONS})
    before = save(page, pid)
    # clic simple sur un champ d'une zone déjà sélectionnée → ses réglages, sans relire les données
    page.locator('.dm-workspace-slide [data-dm-element-id=x0]').click()
    inner(page).locator('.dm-text-field--auto').nth(2).click()
    page.wait_for_selector('.dm-tdp[data-context=text][data-step=dates]')
    assert page.locator('.dm-tdp-summary').inner_text().startswith('Champ 3')
    assert 'valeur et date d’observation conservées' in resultat(page)
    page.locator('[data-input=fmt-decimals]').fill('3')
    expect(page.locator('[data-format-sample]')).to_have_text('208,280')
    valider(page)
    el = texte(save(page, pid))
    f = champs(el)[2]
    assert f['value'] == 208.28 and f['fieldId'] == 'fld-warn' and f['bindingId'] == 'b-warn' and f['format']['decimals'] == 3
    assert el['bindings'] == texte(before)['bindings']   # format seul : source, règle et observation intactes
    # accueil : une carte par champ ; Remplacer la source (DataLoader → Date) exige une confirmation, sans liaison orpheline
    ouvrir_donnees(page)
    expect(page.locator('[data-field-card]')).to_have_count(4)
    capture(page, 'P6-19-cartes-champs')
    page.locator('[data-field-card=f1] [data-act=field-link]').click()
    page.wait_for_selector('.dm-tdp[data-step=catalog]')
    page.locator('.dm-tdp-universe').first.click()
    page.get_by_role('button', name='Dates et format ›', exact=True).click()
    page.locator('[data-act=apply]').click()
    expect(page.locator('.dm-tdp-notice--danger')).to_contain_text('Confirmez le remplacement')
    page.locator('[data-input=confirm-replace]').check()
    valider(page)
    el = texte(save(page, pid))
    f = champs(el)[1]
    assert f['fieldId'] == 'fld-ok' and f['bindingId'] is None and f['format']['kind'] == 'date' and f['value'] == '2026-08-31'
    assert [b['bindingId'] for b in el['bindings']] == ['b-warn', 'b-err']
    # Délier : la dernière valeur affichée devient un texte statique ; Supprimer : le champ et son contenu disparaissent
    ouvrir_donnees(page)
    page.locator('[data-field-card=f3] [data-act=field-unlink]').click()
    expect(page.locator('.dm-tdp-confirm')).to_contain_text('reste dans le texte')
    page.locator('[data-act=field-confirm]').click()
    page.locator('[data-field-card=f2] [data-act=field-delete]').click()
    page.locator('[data-act=field-no]').click()
    expect(page.locator('[data-field-card]')).to_have_count(3)
    page.locator('[data-field-card=f2] [data-act=field-delete]').click()
    page.locator('[data-act=field-confirm]').click()
    expect(page.locator('[data-field-card]')).to_have_count(2)
    final = save(page, pid)
    el = texte(final)
    assert el['content']['text'] == 'Au ' + OBJ + ', A ' + OBJ + ' B  C Non renseigné souligné\nDeuxième paragraphe intact.'
    assert el['bindings'] == [] and runs0(el)[-1] == {'text': ' souligné', 'style': {'underline': True}}
    for _ in range(4):
        page.locator('[data-ref=btnUndo]').click()
    assert save(page, pid)['slides'] == before['slides']
    for _ in range(4):
        page.locator('[data-ref=btnRedo]').click()
    assert save(page, pid)['slides'] == final['slides']
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    assert save(page, pid)['slides'] == final['slides']


def test_p617_p619_cas_limites_sans_mutation(app):
    page, pid = app()
    creer_texte(page, pid, CHAMPS[:4] + [{'text': ' fin, puis du texte normal et du gras', 'style': {}}, {'text': ' ici.', 'style': {'bold': True}}], {'bindings': LIAISONS[:1]})
    before = save(page, pid)
    toasts = page.locator('.dm-workspace-toasts')
    # sélection contenant un champ : refus explicite
    editer(page)
    selectionner(page, 2, 6)
    automatiser_refuse = bouton(page)
    automatiser_refuse.click()
    expect(toasts).to_contain_text('contient déjà un champ dynamique')
    # sélection sur deux paragraphes : refus explicite
    page.keyboard.press('Control+a')
    bouton(page).click()
    expect(toasts).to_contain_text('plusieurs paragraphes')
    page.keyboard.press('Escape')
    assert save(page, pid)['slides'] == before['slides']
    # curseur juste après un champ existant : modification directe de ce champ (étape Dates et format)
    editer(page)
    selectionner(page, 4, 4)
    automatiser(page)
    page.wait_for_selector('.dm-tdp[data-step=dates]')
    assert page.locator('.dm-tdp-summary').inner_text().startswith('Champ 1')
    page.locator('[data-act=cancel]').click()
    # sélection à plusieurs mises en forme (« as » normal + « ici. » gras) : confirmation explicite exigée
    editer(page)
    page.keyboard.press('Control+Home')
    page.keyboard.press('End')
    for _ in range(7):
        page.keyboard.press('Shift+ArrowLeft')
    automatiser(page)
    page.locator('.dm-tdp-universe').first.click()
    page.get_by_role('button', name='Dates et format ›', exact=True).click()
    page.locator('[data-act=apply]').click()
    expect(page.locator('.dm-tdp-notice--danger')).to_contain_text('plusieurs mises en forme')
    page.locator('[data-input=confirm-style]').check()
    # Visualiser ON puis Fermer l'onglet : aucune modification provisoire ne subsiste
    page.locator('[data-act=preview]').click()
    expect(inner(page)).to_contain_text('du gr31/08/2026')
    page.locator('[data-act=close]').click()
    expect(inner(page)).to_contain_text('du gras ici.')
    assert save(page, pid)['slides'] == before['slides']
    # texte modifié pendant la configuration : opération abandonnée, rien n'est écrit
    editer(page)
    selectionner(page, 0, 2)
    automatiser(page)
    editer(page)
    page.keyboard.press('Control+End')
    page.keyboard.type(' Ajout')
    page.keyboard.press('Escape')
    expect(page.locator('.dm-tdp-notice--warning')).to_contain_text('Le texte a changé')
    after = save(page, pid)
    assert after['slides'][0]['elements'][0]['content']['text'].endswith('intact. Ajout')
    assert champs(texte(after)) == champs(texte(before)) and texte(after)['bindings'] == texte(before)['bindings']


@pytest.mark.skip(reason="P10-26 (D2) : changement de la « date du reporting » depuis un tableau (champ supprimé, ancre = date du jour à Paris). Voir rapport micro-patch")
def test_p618_reporting_change_depuis_un_tableau_recalcule_les_textes(app):
    """Non-régression tableaux + cohérence : la date du reporting changée dans la sidebar d'un tableau recalcule aussi les
    champs de texte qui en dépendent (DataLoader relu, Date recalculée), en UNE opération ; les références fixes restent."""
    page, pid = app([{'rows': 2, 'cols': 2, 'values': [['Fonds', None], ['Autre', 'texte']], 'link': True,
                      'layout': {'x': .05, 'y': .55, 'width': .4, 'height': .3, 'rotation': 0}}])
    runs = CHAMPS[:6] + [{'text': ' fixe ', 'style': {}},
                         {'text': OBJ, 'style': {}, 'field': {'value': '2026-06-30', 'format': {'kind': 'date', 'decimals': 0, 'currency': None, 'pattern': 'dd/mm/yyyy'},
                                                             'bindingId': None, 'fieldId': 'fld-fixe', 'dateRule': {'kind': 'fixed', 'date': '2026-06-30'}}}]
    creer_texte(page, pid, runs, {'bindings': LIAISONS[:2], 'keep': True})
    before = save(page, pid)
    cellule = page.locator('.dm-workspace-slide [data-dm-element-id=t0] td[data-dm-row=r1][data-dm-col=c2]')
    cellule.click()
    cellule.click(button='right')
    page.locator('.dm-workspace-menu__label').filter(has_text='Ouvrir Données').click()
    page.wait_for_selector('.dm-tdp[data-context=table][data-step=grid]')
    page.locator('[data-act=dates]').click()
    page.wait_for_selector('.dm-tdp[data-step=dates]')
    page.locator('[data-input=report-date]').fill('2026-07-31')
    page.locator('[data-input=report-date]').dispatch_event('change')
    expect(page.locator('[data-extra]')).to_contain_text('1 autre(s) cellule(s)')   # le champ DataLoader du texte (b-ok)
    expect(page.locator('[data-act=apply]')).to_be_enabled()
    page.locator('[data-act=apply]').click()
    page.wait_for_selector('.dm-tdp[data-step=grid]')
    after = save(page, pid)
    assert after['reportingDate'] == '2026-07-31'
    t = next(e for e in after['slides'][0]['elements'] if e['elementId'] == 'x0')
    fs = {f['fieldId']: f for f in champs(t)}
    assert fs['fld-ok']['value'] == 107.31 and fs['fld-date']['value'] == '2026-07-31'
    assert fs['fld-warn']['value'] == 208.28 and fs['fld-fixe']['value'] == '2026-06-30'   # références fixes intactes
    b = {x['bindingId']: x for x in t['bindings']}
    assert b['b-ok']['observation'] == {'requested': '2026-07-31', 'observed': '2026-07-31'} and b['b-warn'] == LIAISONS[1]
    page.locator('[data-ref=btnUndo]').click()
    assert save(page, pid)['slides'] == before['slides']
    page.locator('[data-ref=btnRedo]').click()
    assert save(page, pid)['slides'] == after['slides']


def test_p618_contrat_etendu_parite_navigateur_python_et_refus_serveur(app):
    page, pid = app()
    creer_texte(page, pid, CHAMPS, {'bindings': LIAISONS})
    model = page.evaluate("id=>fetch('api/projets/'+id).then(r=>r.json())", pid)
    assert page.evaluate('p=>DeckMaker.utils.validateProject(p).ok', model) and not projets.erreurs(model)
    def variante(fn):
        c = copy.deepcopy(model)
        fn([r['field'] for r in texte(c)['content']['paragraphs'][0]['runs'] if 'field' in r], texte(c))
        return c
    bonnes = [
        lambda f, e: f[1]['format'].update(thousands=False, plusSign=True, suffix='pts'),
        lambda f, e: f[0].update(dateRule={'kind': 'offset', 'n': 5, 'unit': 'days', 'reference': '2026-08-15'}),
        lambda f, e: f[0]['format'].update(pattern='yyyy'),
        lambda f, e: f[1].pop('fieldId'),
    ]
    mauvaises = [
        lambda f, e: f[1].update(fieldId='fld-date'),                       # identifiant dupliqué dans la zone
        lambda f, e: f[1].update(fieldId='a b'),
        lambda f, e: f[0].update(bindingId='b-ok'),                         # date interne reliée
        lambda f, e: f[0].pop('dateRule'),
        lambda f, e: f[0].update(dateRule={'kind': 'latest'}),
        lambda f, e: f[0].update(value='2026-02-30'),
        lambda f, e: f[0]['format'].update(pattern='dd.mm.yy'),
        lambda f, e: f[0]['format'].update(decimals=2),
        lambda f, e: f[1].update(dateRule={'kind': 'report'}),              # règle d'une valeur : sur sa liaison
        lambda f, e: f[1].update(value='108,31'),
        lambda f, e: f[1]['format'].update(suffix=' pts'),
        lambda f, e: f[1]['format'].update(suffix='<b>'),
        lambda f, e: f[1]['format'].update(suffix='x' * 17),
        lambda f, e: f[1]['format'].update(plusSign='oui'),
        lambda f, e: f[1]['format'].update(kind='date'),
        lambda f, e: f[1].update(inconnu=1),
    ]
    for fn in bonnes:
        c = variante(fn)
        assert page.evaluate('p=>DeckMaker.utils.validateProject(p).errors', c) == [] and projets.erreurs(c) == []
    for i, fn in enumerate(mauvaises):
        c = variante(fn)
        assert page.evaluate('p=>DeckMaker.utils.validateProject(p).errors', c), i
        assert projets.erreurs(c), i
    c = variante(mauvaises[0])
    r = page.request.put(page.url.split('/projets/')[0] + '/api/projets/' + pid, data={'projet': c, 'base': model['trame']['revision'], 'auteur': 'Test'})
    assert r.status == 422
