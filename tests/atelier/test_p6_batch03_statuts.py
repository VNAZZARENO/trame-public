"""Phase 6 batch 03 (P6-21, P6-22) : statuts d'automatisation du mode Repérage, sur le vrai serveur FastAPI et Edge, avec
le faux DataLoader déterministe (ZZF.. jours ouvrés jusqu'au 31/08/2026, ZZLENT lent, ZZPANNE en erreur 500). Données
synthétiques uniquement. Les statuts sont des indicateurs d'interface : le projet (valeurs, liaisons, historique) ne change pas."""
import json

import pytest

from playwright.sync_api import expect
from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p6_batch02_textes import OBJ, capture

NUM = {'kind': 'number', 'decimals': 2, 'currency': None}


def lien(bid, ticker, regle=None, obs=None):
    b = {'bindingId': bid, 'role': 'cell', 'label': 'Lien ' + ticker, 'seriesId': f'fixture_fonds|{ticker} XX|NAV', 'universeId': 'fixture_fonds'}
    if regle is not None:
        b['dateRule'] = regle
    if obs is not None:
        b['observation'] = {'requested': obs[0], 'observed': obs[1]}
    return b


REPORT, A31 = {'kind': 'report'}, ('2026-08-31', '2026-08-31')
# Tableau 1 ligne × 7 : chaque cellule illustre un cas de statut
CELLULES = [
    ('ok', 108.31, lien('c-ok', 'ZZF01', REPORT, A31)),                                                       # à jour
    ('decale', 208.28, lien('c-dec', 'ZZF02', {'kind': 'fixed', 'date': '2026-08-30'}, ('2026-08-30', '2026-08-28'))),   # obs. antérieure
    ('perime', 999.0, lien('c-per', 'ZZF03', REPORT, A31)),                                                   # valeur périmée
    ('absente', 401.01, lien('c-abs', 'ZZF04', {'kind': 'fixed', 'date': '2024-06-28'}, ('2024-06-28', '2024-06-28'))),  # aucune donnée
    ('panne', 12.5, lien('c-pan', 'ZZPANNE', REPORT, A31)),                                                   # échec DataLoader
    ('ancienne', 505.0, lien('c-anc', 'ZZF05')),                                                              # liaison sans règle
    ('manuelle', 'texte libre', None),                                                                        # non automatisée
]
# décisions validées : périmée = rouge (1) ; sans règle = gris creux « non vérifiable » (2) ; toutes les cellules comptent (3)
ATTENDU = {'ok': 'ok', 'decale': 'ok', 'perime': 'error', 'absente': 'error', 'panne': 'error', 'ancienne': 'neutral'}


def creer(page, pid, table=None, texte=None, graphe=None, reporting='2026-08-31'):
    page.evaluate("""async([id,table,texte,graphe,rep])=>{
      const U=DeckMaker.utils,p=await(await fetch('api/projets/'+id)).json();
      p.reportingDate=rep;p.slides[0].elements=[];
      if(table){const t=U.createElement('table');t.elementId='t0';t.name='Indicateurs';t.layout={x:.03,y:.06,width:.9,height:.22,rotation:0};
        t.content.columns=table.map((c,i)=>({columnKey:'c'+(i+1),header:c[0]}));
        t.content.rows=[{rowKey:'r1',cells:Object.fromEntries(table.map((c,i)=>['c'+(i+1),{value:c[1],bindingId:c[2]?c[2].bindingId:null}]))}];
        const proto=Object.values(t.style.columnStyles)[0];t.style.columnStyles=Object.fromEntries(t.content.columns.map(c=>[c.columnKey,structuredClone(proto)]));
        t.bindings=table.filter(c=>c[2]).map(c=>c[2]);p.slides[0].elements.push(t);}
      if(texte){const x=U.createElement('text');x.elementId='x0';x.layout={x:.03,y:.32,width:.9,height:.12,rotation:0};x.style.fontSizePt=14;
        x.content={paragraphs:[{runs:texte.runs,level:0,list:null}],text:''};x.content.text=U.text.toPlainText(x.content.paragraphs);
        x.bindings=texte.bindings;p.slides[0].elements.push(x);}
      if(graphe){const g=U.createElement('chart');g.elementId=graphe.id||'g0';g.layout={x:.05,y:.48,width:.42,height:.45,rotation:0};
        if(graphe.demi){DeckMaker.workspace.ops07.newChart(g,'halfDoughnut');
          graphe.parts.forEach((pt,i)=>{const sl=g.content.slices[i];sl.value=pt.value;if(pt.lien){Object.assign(g.bindings.find(b=>b.bindingId===sl.bindingId),pt.lien,{bindingId:sl.bindingId});}});}
        else{const style=Object.values(g.style.seriesStyles)[0];g.content.series=[];g.bindings=[];g.style.seriesStyles={};
          graphe.series.forEach((s,i)=>{const k='s'+(i+1),b={bindingId:'gb'+i,role:'series',label:s.label,seriesId:s.ticker?`fixture_fonds|${s.ticker} XX|NAV`:null,universeId:s.ticker?'fixture_fonds':null};
            g.bindings.push(b);g.content.series.push({seriesKey:k,label:s.label,bindingId:b.bindingId,cachedPoints:s.points.map(q=>({x:q[0],y:q[1]}))});
            g.style.seriesStyles[k]=Object.assign(structuredClone(style),{color:['#2A78D6','#1BAF7A','#EDA100','#D94F70'][i]});});
          g.style.showLegend=true;}
        p.slides[0].elements.push(g);}
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
      if(!r.ok)throw Error(await r.text());}""", [pid, table, texte, graphe, reporting])
    # P10-26 (D2/D3) : l'ancre PIT est la date du jour à Paris ; horloge injectée = date de la fixture (déterministe, jamais l'horloge réelle)
    page.add_init_script(f"window.TRAME_PARIS_TODAY = '{reporting or '2026-08-31'}'")
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id]')


def reperage(page, on):
    b = page.locator('[data-ref=btnDetect]')
    if (b.get_attribute('aria-checked') == 'true') != on:
        b.click()


def attendre(page):
    page.wait_for_function("!document.querySelector('.dm-workspace-slide [data-dm-status=pending], .dm-workspace-slide [data-dm-field-status=pending]')")


def statut(page, key):
    return page.locator(f'.dm-workspace-slide [data-dm-status-key="{key}"]').get_attribute('data-dm-status')


def table_cas(cles):
    return [[k, v, l] for k, v, l in CELLULES if k in cles]


def ouvrir_pop(page, key):
    page.locator(f'.dm-workspace-slide [data-dm-status-key="{key}"]').click()
    pop = page.locator('.dm-status-pop')
    expect(pop).to_be_visible()
    return pop


def test_p621_tableau_mini_pastilles_global_et_mini_fenetre(app):
    page, pid = app()
    creer(page, pid, table=[[k, v, l] for k, v, l in CELLULES])
    before = save(page, pid)
    page.evaluate("TrameAtelier.chargerCatalogue(false).then(() => null)")
    reperage(page, True)
    attendre(page)
    dots = page.locator('.dm-workspace-slide [data-dm-element-id=t0] .dm-status-dot--cell')
    expect(dots).to_have_count(6)                                     # une mini-pastille par cellule automatisée, pas la manuelle
    for i, (k, _, l) in enumerate(CELLULES[:6]):
        assert statut(page, f't0|cell|r1|c{i + 1}') == ATTENDU[k], k
    assert statut(page, 't0|global') == 'error'                       # rouge > orange > gris > vert
    capture(page, 'P6-21-tableau-pastilles')
    pop = ouvrir_pop(page, 't0|global')
    for t in ('Tableau · automatisation en erreur', '6 cellules reliées · 3 erreurs', 'Le tableau est rouge',
              'Non exporté dans PowerPoint'):
        expect(pop).to_contain_text(t)
    capture(page, 'P6-21-tableau-mini-fenetre')
    page.keyboard.press('Escape')
    expect(pop).to_be_hidden()
    cas = {'t0|cell|r1|c2': ('Cellule · Validé', 'Décalage2 jours', 'observation vérifiée avant le week-end'), 't0|cell|r1|c3': ('Cellule · Erreur', 'Valeur affichée (999) plus à jour', 'ne modifie pas la valeur'),
           't0|cell|r1|c4': ('Cellule · Erreur', 'Aucune observation'), 't0|cell|r1|c5': ('Cellule · Erreur', 'Échec de lecture DataLoader'),
           't0|cell|r1|c6': ('Cellule · Non vérifiable', 'sans règle de date', 'impossible de déterminer'), 't0|cell|r1|c1': ('Cellule · Validé', 'observée à la date demandée')}
    for key, textes in cas.items():
        pop = ouvrir_pop(page, key)
        for t in textes:
            expect(pop).to_contain_text(t)
        page.keyboard.press('Escape')
    # Repérage OFF : tout disparaît ; aucune entrée d'historique, modèle strictement inchangé
    reperage(page, False)
    expect(page.locator('.dm-workspace-slide [data-dm-ui-only]')).to_have_count(0)
    expect(page.locator('[data-ref=btnUndo]')).to_be_disabled()
    after = save(page, pid)
    assert after['slides'] == before['slides'] and 'dm-ui-only' not in json.dumps(after) and 'pending' not in json.dumps(after['slides'])


def test_p621_gris_pendant_la_lecture_jamais_vert_avant_validation(app):
    page, pid = app()
    lent = lien('c-lent', 'ZZLENT', REPORT, A31)
    runs = [{'text': 'VL ', 'style': {}}, {'text': OBJ, 'style': {}, 'field': {'value': 108.31, 'format': NUM, 'bindingId': 'f-lent', 'fieldId': 'fld-lent'}}]
    creer(page, pid, table=[['lent', 108.31, lent]], texte={'runs': runs, 'bindings': [lien('f-lent', 'ZZLENT', REPORT, A31)]})
    reperage(page, False)
    reperage(page, True)                                               # nouvelle vérification : lectures fraîches (1,5 s)
    assert statut(page, 't0|cell|r1|c1') == 'pending' and statut(page, 't0|global') == 'pending'
    champ = page.locator('.dm-workspace-slide [data-dm-element-id=x0] .dm-text-field--auto')
    assert champ.get_attribute('data-dm-field-status') == 'pending'
    assert champ.evaluate("e=>getComputedStyle(e).borderBottomColor") == 'rgb(152, 162, 179)'   # gris, jamais vert
    pop = ouvrir_pop(page, 't0|global')
    expect(pop).to_contain_text('Vérification en cours')
    capture(page, 'P6-21-gris-lecture-en-cours')
    page.keyboard.press('Escape')
    attendre(page)
    assert statut(page, 't0|cell|r1|c1') == 'ok' and statut(page, 't0|global') == 'ok'
    assert champ.get_attribute('data-dm-field-status') == 'ok'


@pytest.mark.skip(reason="P10-26 (D2/D3) : le scénario repose sur le champ « date du reporting » de l'étape Dates des tableaux (recalcul collectif), supprimé par l'ancre PIT Paris ; voir rapport micro-patch § D3")
def test_p621_textes_et_tableau_reporting_change_undo_redo_f5(app):
    page, pid = app()
    runs = [{'text': 'Au ', 'style': {}},
            {'text': OBJ, 'style': {}, 'field': {'value': '2026-08-31', 'format': {'kind': 'date', 'decimals': 0, 'currency': None, 'pattern': 'dd/mm/yyyy'},
                                                'bindingId': None, 'fieldId': 'fld-d', 'dateRule': {'kind': 'report'}}},
            {'text': ', VL ', 'style': {}},
            {'text': OBJ, 'style': {}, 'field': {'value': 108.31, 'format': NUM, 'bindingId': 'f-ok', 'fieldId': 'fld-ok'}},
            {'text': ', indice ', 'style': {}},
            {'text': OBJ, 'style': {}, 'field': {'value': 3.0, 'format': NUM, 'bindingId': 'f-pan', 'fieldId': 'fld-pan'}}]
    creer(page, pid, table=table_cas(['ok']), texte={'runs': runs, 'bindings': [lien('f-ok', 'ZZF01', REPORT, A31), lien('f-pan', 'ZZPANNE', REPORT, A31)]})
    reperage(page, True)
    attendre(page)
    champs = page.locator('.dm-workspace-slide [data-dm-element-id=x0] .dm-text-field--auto')
    assert [champs.nth(i).get_attribute('data-dm-field-status') for i in range(3)] == ['ok', 'ok', 'error']
    assert page.locator('.dm-workspace-slide [data-dm-element-id=x0] .dm-status-dot').count() == 0   # aucune pastille dans le texte
    champs.nth(2).hover()
    pop = page.locator('.dm-status-pop')
    expect(pop).to_contain_text('Champ texte · Erreur')
    expect(pop).to_contain_text('Échec de lecture DataLoader')
    expect(pop).to_contain_text('dernière valeur validée, pas une donnée fraîche')
    assert pop.evaluate("e=>getComputedStyle(e).pointerEvents") == 'none'   # survol : n'empêche ni l'édition ni la sélection
    page.mouse.move(2, 2)
    expect(pop).to_be_hidden()
    pin = ouvrir_pop(page, 't0|cell|r1|c1')                                 # clic sur une pastille : épinglée, interactive
    assert pin.evaluate("e=>getComputedStyle(e).pointerEvents") == 'auto'
    pin.locator('[data-dm-pop-close]').click()
    expect(pin).to_be_hidden()
    before = save(page, pid)
    # date du reporting changée dans la sidebar du tableau (recalcul collectif) → statuts revérifiés sur les nouvelles valeurs
    cell = page.locator('.dm-workspace-slide [data-dm-element-id=t0] td[data-dm-row=r1][data-dm-col=c1]')
    cell.click()
    cell.click(button='right')
    page.locator('.dm-workspace-menu__label').filter(has_text='Ouvrir Données').click()
    page.wait_for_selector('.dm-tdp[data-context=table][data-step=grid]')
    page.locator('[data-act=dates]').click()
    page.locator('[data-input=report-date]').fill('2026-07-31')
    page.locator('[data-input=report-date]').dispatch_event('change')
    expect(page.locator('[data-extra]')).to_contain_text('Validation impossible')   # ZZPANNE : le collectif refuse, rien n'est écrit
    page.locator('[data-act=cancel]').click()
    assert save(page, pid)['slides'] == before['slides']
    # une donnée périmée (reporting changé sans recalcul, par API) est signalée, jamais présentée comme fraîche
    p = page.evaluate("id=>fetch('api/projets/'+id).then(r=>r.json())", pid)
    p['reportingDate'] = '2026-07-31'
    r = page.request.put(page.url.split('/projets/')[0] + '/api/projets/' + pid, data={'projet': p, 'base': p['trame']['revision'], 'auteur': 'Test'})
    assert r.ok
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id=x0]')
    reperage(page, True)
    attendre(page)
    # décision 1 : valeurs et date affichées plus à jour = rouge, jamais présentées comme fraîches ; rien n'est réécrit
    assert statut(page, 't0|cell|r1|c1') == 'error' and statut(page, 't0|global') == 'error'
    assert [champs.nth(i).get_attribute('data-dm-field-status') for i in range(3)] == ['error', 'error', 'error']
    pop = ouvrir_pop(page, 't0|cell|r1|c1')
    expect(pop).to_contain_text('Valeur affichée (108.31) plus à jour')
    expect(pop).to_contain_text('107.31 au 31/07/2026')
    page.keyboard.press('Escape')
    # recalcul réel (sans la série en panne) : statuts revenus au vert, Undo/Redo et F5 cohérents
    page.evaluate("""async id=>{const p=await(await fetch('api/projets/'+id)).json();const x=p.slides[0].elements.find(e=>e.elementId==='x0');
      x.content.paragraphs[0].runs.splice(4,2);x.bindings=x.bindings.filter(b=>b.bindingId!=='f-pan');x.content.text=DeckMaker.utils.text.toPlainText(x.content.paragraphs);
      await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});}""", pid)
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id=x0]')
    cell = page.locator('.dm-workspace-slide [data-dm-element-id=t0] td[data-dm-row=r1][data-dm-col=c1]')
    cell.click()
    cell.click(button='right')
    page.locator('.dm-workspace-menu__label').filter(has_text='Ouvrir Données').click()
    page.wait_for_selector('.dm-tdp[data-context=table][data-step=grid]')
    page.locator('[data-act=refresh]').click()
    expect(page.locator('[data-act=apply]')).to_be_enabled()
    page.locator('[data-act=apply]').click()
    page.wait_for_selector('.dm-tdp[data-step=grid]')
    reperage(page, True)
    attendre(page)
    assert statut(page, 't0|global') == 'ok'
    page.locator('[data-ref=btnUndo]').click()
    attendre(page)
    assert statut(page, 't0|global') == 'error'                       # Undo : valeur périmée restaurée, statut revérifié (rouge)
    page.locator('[data-ref=btnRedo]').click()
    attendre(page)
    assert statut(page, 't0|global') == 'ok'
    final = save(page, pid)
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id=t0]')
    reperage(page, True)
    attendre(page)
    assert statut(page, 't0|global') == 'ok' and save(page, pid)['slides'] == final['slides']


def test_p622_graphique_plusieurs_series_pastille_de_coin_et_sidebar(app):
    page, pid = app()
    # décision 6 (seuil quotidien existant : 7 j) : Fonds 02 en retard de 3 j = orange ; Fonds 03 en retard de 31 j = rouge
    series = [{'label': 'Fonds 01', 'ticker': 'ZZF01', 'points': [['2026-06-30', 106.3], ['2026-07-31', 107.31], ['2026-08-31', 108.31]]},
              {'label': 'Fonds 02', 'ticker': 'ZZF02', 'points': [['2026-07-31', 207.31], ['2026-08-28', 208.28]]},
              {'label': 'Fonds 03', 'ticker': 'ZZF03', 'points': [['2026-06-30', 306.3], ['2026-07-31', 307.31]]},
              {'label': 'Panne', 'ticker': 'ZZPANNE', 'points': [['2026-07-31', 1], ['2026-08-31', 2]]},
              {'label': 'Saisie', 'ticker': None, 'points': [['2026-07-31', 5], ['2026-08-31', 6]]}]
    creer(page, pid, graphe={'series': series})
    before = save(page, pid)
    reperage(page, True)
    attendre(page)
    g = page.locator('.dm-workspace-slide [data-dm-element-id=g0]')
    expect(g.locator('.dm-status-dot--corner')).to_have_count(1)         # pastille de coin conservée (P9-08 ajoute les pastilles par série)
    assert statut(page, 'g0|global') == 'error'
    g.click()
    page.locator('.dm-workspace-ribbon [role=tab]').filter(has_text='Accueil').first.click()
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Données', exact=True).click()
    bloc = page.locator('.dm-panel-data__status')
    expect(bloc).to_be_visible()
    expect(bloc.locator('header')).to_contain_text('Statut global : Erreur')
    lignes = bloc.locator('li')
    expect(lignes).to_have_count(4)                                      # séries reliées seulement
    assert [lignes.nth(i).get_attribute('data-dm-status') for i in range(4)] == ['ok', 'warning', 'error', 'error']
    expect(lignes.nth(1)).to_contain_text('Série en retard dans la tolérance')
    expect(lignes.nth(1)).to_contain_text('seuil 7 j')
    expect(lignes.nth(2)).to_contain_text('Série en retard hors tolérance')
    expect(lignes.nth(3)).to_contain_text('Échec de lecture DataLoader')
    capture(page, 'P6-22-graphique-sidebar')
    reperage(page, False)
    expect(bloc).to_be_hidden()                                          # Repérage OFF : statut retiré de la sidebar aussi
    expect(g.locator('.dm-status-dot')).to_have_count(0)
    assert save(page, pid)['slides'] == before['slides']


def test_p622_point_futur_interdit_et_demi_anneau(app):
    page, pid = app()
    futur = [{'label': 'Futur', 'ticker': 'ZZF01', 'points': [['2026-08-31', 108.31], ['2026-09-30', 109.3]]}]
    creer(page, pid, graphe={'series': futur})
    reperage(page, True)
    attendre(page)
    assert statut(page, 'g0|global') == 'error'
    pop = ouvrir_pop(page, 'g0|global')
    expect(pop).to_contain_text('Graphique · automatisation en erreur')
    page.keyboard.press('Escape')
    page.locator('.dm-workspace-slide [data-dm-element-id=g0]').click()
    page.locator('.dm-workspace-ribbon [role=tab]').filter(has_text='Accueil').first.click()
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Données', exact=True).click()
    expect(page.locator('.dm-panel-data__status li')).to_contain_text('donnée future interdite')
    # demi-anneau P6-15 : parts reliées vérifiées (la partie manuelle n'a pas de statut) : pastille de coin unique + une pastille par part reliée (P9-08)
    parts = [{'value': 108.31, 'lien': {'seriesId': 'fixture_fonds|ZZF01 XX|NAV', 'universeId': 'fixture_fonds'}},
             {'value': 1.0, 'lien': {'seriesId': 'fixture_fonds|ZZF02 XX|NAV', 'universeId': 'fixture_fonds'}},
             {'value': 25}]
    creer(page, pid, graphe={'id': 'd0', 'demi': True, 'parts': parts})
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id=d0] .dm-workspace-chart__pie--half')
    reperage(page, True)
    attendre(page)
    d = page.locator('.dm-workspace-slide [data-dm-element-id=d0]')
    expect(d.locator('.dm-status-dot--corner')).to_have_count(1)
    expect(d.locator('.dm-status-dot--legend')).to_have_count(2)
    assert statut(page, 'd0|global') == 'error'                        # part 2 : valeur plus à jour (décision 1)
    d.click()
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Données', exact=True).click()
    lignes = page.locator('.dm-panel-data__status li')
    expect(lignes).to_have_count(2)
    assert [lignes.nth(i).get_attribute('data-dm-status') for i in range(2)] == ['ok', 'error']
    expect(lignes.nth(1)).to_contain_text('plus à jour')
    capture(page, 'P6-22-demi-anneau')


def test_p621_p622_cohabitation_meme_slide_modele_et_historique_intacts(app):
    page, pid = app()
    runs = [{'text': 'VL ', 'style': {}}, {'text': OBJ, 'style': {}, 'field': {'value': 208.28, 'format': NUM, 'bindingId': 'f-dec', 'fieldId': 'fld-dec'}}]
    creer(page, pid, table=table_cas(['ok', 'decale']), texte={'runs': runs, 'bindings': [lien('f-dec', 'ZZF02', {'kind': 'fixed', 'date': '2026-08-30'}, ('2026-08-30', '2026-08-28'))]},
          graphe={'series': [{'label': 'Fonds 01', 'ticker': 'ZZF01', 'points': [['2026-07-31', 107.31], ['2026-08-31', 108.31]]}]})
    before = save(page, pid)
    page.evaluate("TrameAtelier.chargerCatalogue(false).then(() => null)")
    for _ in range(3):                                                  # bascules répétées : aucune écriture, aucun historique
        reperage(page, True)
        attendre(page)
        reperage(page, False)
    reperage(page, True)
    attendre(page)
    assert (statut(page, 't0|global'), statut(page, 'g0|global')) == ('ok', 'ok')
    assert page.locator('.dm-workspace-slide [data-dm-element-id=x0] .dm-text-field--auto').get_attribute('data-dm-field-status') == 'ok'
    capture(page, 'P6-21-P6-22-cohabitation')
    expect(page.locator('[data-ref=btnUndo]')).to_be_disabled()
    # séparation interface / contenu exportable : tous les indicateurs portent data-dm-ui-only et le modèle n'en contient aucun
    marqueurs = page.evaluate("()=>[...document.querySelectorAll('.dm-status-dot,.dm-status-pop')].every(n=>n.hasAttribute('data-dm-ui-only'))")
    assert marqueurs
    after = save(page, pid)
    assert after['slides'] == before['slides'] and after.get('reportingDate') == before.get('reportingDate')
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id=g0]')
    page.evaluate("TrameAtelier.chargerCatalogue(false).then(() => null)")
    reperage(page, True)
    attendre(page)
    assert (statut(page, 't0|global'), statut(page, 'g0|global')) == ('ok', 'ok')


@pytest.mark.skip(reason="P10-26 (D2/D3) : l'état « non vérifiable faute de date du reporting » ne peut plus se produire (ancre = date du jour à Paris, toujours définie) ; "
                         "gris creux des liaisons sans règle, panne rouge et date précise vérifiée : couverts par test_p621_tableau_mini_pastilles_global_et_mini_fenetre")
def test_p621_p622_non_verifiable_gris_creux_et_panne_rouge_sans_reporting(app):
    """Décisions 2 et 5 : date du reporting indispensable mais absente = gris creux « non vérifiable » (aucun calcul
    arbitraire) ; une panne effective du DataLoader reste rouge ; une règle à date précise reste vérifiable."""
    page, pid = app()
    runs = [{'text': 'Au ', 'style': {}}, {'text': OBJ, 'style': {}, 'field': {'value': '2026-08-31', 'format': {'kind': 'date', 'decimals': 0, 'currency': None,
            'pattern': 'dd/mm/yyyy'}, 'bindingId': None, 'fieldId': 'fld-d', 'dateRule': {'kind': 'report', 'reference': '2026-08-31'}}}]
    parts = [{'value': 108.31, 'lien': {'seriesId': 'fixture_fonds|ZZF01 XX|NAV', 'universeId': 'fixture_fonds'}}, {'value': 1.0}, {'value': 2.0}]
    creer(page, pid, table=table_cas(['ok', 'decale', 'panne']), texte={'runs': runs, 'bindings': []}, graphe={'id': 'd0', 'demi': True, 'parts': parts}, reporting=None)
    before = save(page, pid)
    reperage(page, True)
    attendre(page)
    assert [statut(page, f't0|cell|r1|c{i}') for i in (1, 2, 3)] == ['neutral', 'warning', 'error']
    assert statut(page, 't0|global') == 'error' and statut(page, 'd0|global') == 'neutral'
    creux = page.locator('.dm-workspace-slide [data-dm-status-key="t0|cell|r1|c1"]')
    assert creux.evaluate("e=>getComputedStyle(e).backgroundColor") == 'rgb(255, 255, 255)'   # gris CREUX, distinct du gris « en cours »
    pop = ouvrir_pop(page, 't0|cell|r1|c1')
    for t in ('Cellule · Non vérifiable', 'Date du reporting non définie', 'indispensable', 'Aucun résultat n\'est calculé à une date arbitraire'):
        expect(pop).to_contain_text(t)
    page.keyboard.press('Escape')
    pop = ouvrir_pop(page, 't0|cell|r1|c3')
    expect(pop).to_contain_text('Échec de lecture DataLoader')               # panne effective : rouge, pas gris
    page.keyboard.press('Escape')
    pop = ouvrir_pop(page, 'd0|global')
    expect(pop).to_contain_text('Graphique · automatisation non vérifiable')
    page.keyboard.press('Escape')
    champ = page.locator('.dm-workspace-slide [data-dm-element-id=x0] .dm-text-field--auto')
    assert champ.get_attribute('data-dm-field-status') == 'ok'              # référence propre : vérifiable sans reporting
    capture(page, 'P6-21-V2-non-verifiable-gris-creux')
    assert save(page, pid)['slides'] == before['slides']                    # parts, valeurs et liaisons inchangées


def test_p621_navigation_entre_slides_pendant_une_lecture(app):
    page, pid = app()
    page.evaluate("""async id=>{const U=DeckMaker.utils,p=await(await fetch('api/projets/'+id)).json();p.reportingDate='2026-08-31';
      const t=(eid,ticker,v)=>{const e=U.createElement('table');e.elementId=eid;e.layout={x:.05,y:.1,width:.5,height:.2,rotation:0};
        e.content.columns=[{columnKey:'c1',header:'A'}];e.content.rows=[{rowKey:'r1',cells:{c1:{value:v,bindingId:'b-'+eid}}}];
        const proto=Object.values(e.style.columnStyles)[0];e.style.columnStyles={c1:structuredClone(proto)};
        e.bindings=[{bindingId:'b-'+eid,role:'cell',label:ticker,seriesId:`fixture_fonds|${ticker} XX|NAV`,universeId:'fixture_fonds',dateRule:{kind:'report'},observation:{requested:'2026-08-31',observed:'2026-08-31'}}];return e;};
      p.slides[0].elements=[t('t1','ZZLENT',108.31)];const s2=U.createBlankSlide();s2.elements=[t('t2','ZZF02',208.31)];p.slides.push(s2);
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
      if(!r.ok)throw Error(await r.text());}""", pid)
    page.add_init_script("window.TRAME_PARIS_TODAY = '2026-08-31'")       # P10-26 (D3) : horloge de Paris déterministe = date de la fixture
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id=t1]')
    reperage(page, False)
    reperage(page, True)                                                    # lecture lente (1,5 s) de la slide 1
    assert statut(page, 't1|global') == 'pending'
    page.locator('.dm-workspace-thumb').nth(1).click()                      # changement de slide pendant la lecture
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id=t2]')
    attendre(page)
    assert statut(page, 't2|global') == 'ok'
    page.locator('.dm-workspace-thumb').nth(0).click()                      # retour : la lecture de la slide 1 reste la seule valide
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id=t1]')
    attendre(page)
    assert statut(page, 't1|global') == 'ok'
    expect(page.locator('[data-ref=btnUndo]')).to_be_disabled()             # navigation et statuts : aucun historique


def test_p621_scripts_charges_identiques_au_code_teste(app):
    """Contexte navigateur neuf : les scripts servis (version 51, exports PDF et PowerPoint) sont octet pour octet ceux du dépôt testé.
    Un navigateur qui a déjà en cache les URL de la version 50 reçoit de nouvelles URL (?v=51) : jamais l'ancien script."""
    import hashlib
    from pathlib import Path
    from trame_api import VERSION_STATIQUE
    page, _ = app()
    racine = Path(__file__).resolve().parents[2] / 'static' / 'js' / 'atelier'
    base = page.url.split('/projets/')[0]
    for nom in ('automation-status.js', 'workspace.js', 'data-panel.js', 'trame-atelier.js'):
        page.request.get(f'{base}/static/js/atelier/{nom}?v=33')            # URL de l'ancienne version déjà connue du navigateur
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    charges = page.evaluate("()=>performance.getEntriesByType('resource').map(e=>e.name).filter(n=>n.includes('/static/'))")
    assert charges and all(f'v={VERSION_STATIQUE}' in n for n in charges), [n for n in charges if f'v={VERSION_STATIQUE}' not in n]   # version courante (assertion figée à 80 depuis P10 batch 1 : défaut préexistant)
    for nom in ('automation-status.js', 'workspace.js', 'data-panel.js', 'trame-atelier.js', 'chart-data-panel.js'):   # P9-06 : sidebar des graphiques
        src = page.locator(f'script[src*="/{nom}"]').get_attribute('src')
        assert f'v={VERSION_STATIQUE}' in src, src   # « == '80' » figé depuis P10 batch 1 : défaut préexistant (échoue déjà en V92)
        servi = page.request.get(src if src.startswith('http') else base + src[src.index('/static/'):]).body()
        assert hashlib.sha256(servi).hexdigest() == hashlib.sha256((racine / nom).read_bytes()).hexdigest(), nom
