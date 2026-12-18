"""P7 — collage spécial des cellules (menu Coller) sur le vrai Workspace TRAME.

Projets et presse-papiers synthétiques ; serveur réel avec le contrat de calcul activé.
Un cas représentatif par mode, références, fusions, cellules vides, historique, recalcul,
sauvegarde + F5, collage externe non fiable et non-régression du collage normal.
"""
import os
import threading
import pytest
from playwright.sync_api import expect
from conftest import ServeurLocal
from test_phase5_sidebar_donnees import _FauxDataLoader
from test_panneau_donnees import _lancer_trame
from test_p5_batch3_clipboard import app, save, tables, values, cell, copy_range, paste_current  # noqa: F401
from test_p6_batch02_fx import fx

MENU = '.dm-workspace-menu:not([aria-hidden=true])'
MODES = {
    'values': 'Valeurs uniquement',
    'formulas': 'Formules uniquement',
    'formats': 'Formats uniquement',
    'source': 'Conserver la mise en forme source',
    'dest': 'Utiliser la mise en forme destination',
    'transpose': 'Transposer les lignes et les colonnes',
}


@pytest.fixture(scope='module')
def trame(tmp_path_factory):
    faux = ServeurLocal(('127.0.0.1', 0), _FauxDataLoader)
    threading.Thread(target=faux.serve_forever, daemon=True).start()
    old = os.environ.get('TRAME_PHASE6_CALCULATIONS')
    os.environ['TRAME_PHASE6_CALCULATIONS'] = '1'
    try:
        server, url = _lancer_trame(tmp_path_factory.mktemp('p7-collage'), f'http://127.0.0.1:{faux.server_address[1]}/api')
    finally:
        if old is None: os.environ.pop('TRAME_PHASE6_CALCULATIONS', None)
        else: os.environ['TRAME_PHASE6_CALCULATIONS'] = old
    yield url
    server.should_exit = True
    faux.shutdown()


def reload(page):
    page.reload(); page.wait_for_selector('[data-dm-element-id=t1]')
    page.evaluate("""()=>{window.__pasteEvents=[];document.addEventListener('paste',e=>__pasteEvents.push({trusted:e.isTrusted,types:[...e.clipboardData.types]}),true);
      window.__copyEvents=[];window.addEventListener('copy',e=>__copyEvents.push({trusted:e.isTrusted,html:e.clipboardData.getData('text/html')}))}""")


PUT = """async([id,code])=>{
  const p=await(await fetch('api/projets/'+id)).json(),t=p.slides[0].elements.find(e=>e.elementId==='t0');
  if(code.merges)t.content.merges=code.merges;if(code.c3)t.style.cellStyles.r1.c3=code.c3;
  const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
  if(!r.ok)throw Error(await r.text());}"""


def formula(page, eid, row, col, expr):
    cell(page, eid, row, col).click()
    fx(page).fill(expr)
    page.locator('.dm-fx__apply').dispatch_event('click')


def special(page, mode):
    page.locator('[aria-label="Options de collage"]').first.click()
    item = page.locator(MENU + ' .dm-workspace-menu__item', has=page.locator('.dm-workspace-menu__label', has_text=MODES[mode]))
    expect(item).to_be_enabled()
    item.click()


def disabled(page, mode, reason):
    """P9-10 : l'option du menu Coller est désactivée, sa raison dans l'infobulle."""
    page.locator('[aria-label="Options de collage"]').first.click()
    item = page.locator(MENU + ' .dm-workspace-menu__item', has=page.locator('.dm-workspace-menu__label', has_text=MODES[mode]))
    expect(item).to_be_disabled()
    assert reason in item.get_attribute('title'), item.get_attribute('title')
    page.keyboard.press('Escape')


def toast(page, text):
    expect(page.locator('.dm-workspace-toast', has_text=text).last).to_be_visible()


def cells(t, r, c):
    return t['content']['rows'][r]['cells'][t['content']['columns'][c]['columnKey']]


def own(t, rk, ck):
    return ((t['style'].get('cellStyles') or {}).get(rk) or {}).get(ck)


SRC_STYLE = {'cellStyles': {'r1': {'c1': {'bold': True, 'background': '#FFFF00', 'format': {'kind': 'percent', 'decimals': 1, 'currency': None}}}}}
DST_STYLE = {'cellStyles': {'r1': {'c1': {'italic': True, 'background': '#00FF00', 'format': {'kind': 'number', 'decimals': 3, 'currency': None}}}}}


def setup(app, src=None, dst=None, extra=None):
    specs = [{'rows': 2, 'cols': 3, 'values': src or [[100, 110, None], [200, 230, None]], 'style': SRC_STYLE},
             {'rows': 4, 'cols': 4, 'values': dst or [[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16]], 'style': DST_STYLE,
              'layout': {'x': .5, 'y': .1, 'width': .4, 'height': .4, 'rotation': 0}}] + (extra or [])
    page, pid = app(specs)
    return page, pid


def test_menu_lists_six_modes_disabled_without_destination_cell(app):
    page, pid = setup(app)
    copy_range(page, 't0', 'r1', 'c1', 'r1', 'c2')   # P9-10 : le menu Coller s'adapte au contenu ; presse-papiers vide = tout désactivé
    page.locator('.dm-workspace-canvas').click(position={"x": 5, "y": 5})
    page.locator('[aria-label="Options de collage"]').first.click()
    for label in MODES.values():
        item = page.locator(MENU + ' .dm-workspace-menu__item', has=page.locator('.dm-workspace-menu__label', has_text=label))
        expect(item).to_have_count(1)
        expect(item).to_be_disabled()
        assert 'cellule' in item.get_attribute('title')
    page.keyboard.press('Escape')
    cell(page, 't1', 'r1', 'c1').click()
    page.locator('[aria-label="Options de collage"]').first.click()
    for label in MODES.values():
        item = page.locator(MENU + ' .dm-workspace-menu__item', has=page.locator('.dm-workspace-menu__label', has_text=label))
        expect(item).to_be_enabled()
        assert item.get_attribute('title')   # infobulle explicative
    page.keyboard.press('Escape')


def test_values_then_formulas_then_formats_history_and_recalc(app):
    page, pid = setup(app)
    formula(page, 't0', 'r1', 'c3', '=B1/A1-1')
    formula(page, 't0', 'r2', 'c3', '=B2/A2-1')
    formula(page, 't1', 'r4', 'c4', '=A1*10')            # dépendance de la destination
    before = tables(save(page, pid))
    copy_range(page, 't0', 'r1', 'c1', 'r2', 'c3')
    # 1. Valeurs uniquement : résultats statiques, styles de destination intacts, dépendance recalculée.
    cell(page, 't1', 'r1', 'c1').click()
    special(page, 'values')
    toast(page, 'Valeurs collées')
    after_values = tables(save(page, pid))
    t1 = after_values[1]
    assert values(t1)[0][:3] == [100, 110, pytest.approx(.1)] and values(t1)[1][:3] == [200, 230, pytest.approx(.15)]
    assert all('formula' not in cells(t1, r, c) for r in range(2) for c in range(3))
    assert own(t1, 'r1', 'c1') == own(before[1], 'r1', 'c1')
    assert cells(t1, 3, 3)['value'] == 1000 and cells(t1, 3, 3)['formula']['expr'] == '=A1*10'
    assert after_values[0] == before[0]
    page.keyboard.press('Control+z'); assert tables(save(page, pid)) == before
    page.keyboard.press('Control+y'); assert tables(save(page, pid)) == after_values
    # 2. Formules uniquement : formules décalées et recalculées, constantes collées, styles de destination intacts.
    cell(page, 't1', 'r3', 'c1').click()
    special(page, 'formulas')
    toast(page, 'Formules collées')
    after_formulas = tables(save(page, pid))
    t1 = after_formulas[1]
    assert cells(t1, 2, 2)['formula']['expr'] == '=B3/A3-1' and cells(t1, 3, 2)['formula']['expr'] == '=B4/A4-1'
    assert cells(t1, 2, 2)['value'] == pytest.approx(.1) and cells(t1, 2, 0)['value'] == 100
    assert t1['style'] == after_values[1]['style']
    # 3. Formats uniquement : style et format source, contenu de destination intact.
    cell(page, 't1', 'r1', 'c1').click()
    special(page, 'formats')
    toast(page, 'Formats collés')
    after_formats = tables(save(page, pid))
    t1 = after_formats[1]
    assert values(t1) == values(after_formulas[1])
    st = own(t1, 'r1', 'c1')
    assert st['bold'] is True and st['background'] == '#FFFF00' and st['format']['kind'] == 'percent' and not st.get('italic')
    page.keyboard.press('Control+z'); assert tables(save(page, pid)) == after_formulas
    reload(page)
    assert tables(save(page, pid)) == after_formulas


def test_source_equals_normal_paste_and_dest_keeps_destination_style(app):
    page, pid = setup(app)
    formula(page, 't0', 'r1', 'c3', '=B1/A1-1')
    before = tables(save(page, pid))
    copy_range(page, 't0', 'r1', 'c1', 'r2', 'c3')
    cell(page, 't1', 'r1', 'c1').click()
    paste_current(page)                                   # collage normal inchangé
    toast(page, 'Plage collée : 2 × 3.')
    normal = tables(save(page, pid))
    page.keyboard.press('Control+z'); assert tables(save(page, pid)) == before
    cell(page, 't1', 'r1', 'c1').click()
    special(page, 'source')
    toast(page, 'Plage collée avec la mise en forme source')   # D3 : fin de l'opération (lecture asynchrone) avant save()
    assert tables(save(page, pid)) == normal
    page.keyboard.press('Control+z')
    cell(page, 't1', 'r1', 'c1').click()
    special(page, 'dest')
    toast(page, 'mise en forme de destination')
    dest = tables(save(page, pid))[1]
    assert values(dest)[:2] == values(normal[1])[:2]
    assert cells(dest, 0, 2)['formula']['expr'] == '=B1/A1-1'
    st = own(dest, 'r1', 'c1')
    assert st['italic'] is True and st['background'] == '#00FF00' and not st.get('bold')
    assert st['format']['kind'] == 'percent'               # le sens de la valeur suit la source
    reload(page)
    assert tables(save(page, pid))[1] == dest


def test_same_expression_formula_paste_is_recalculated_not_frozen(app):
    # Garde du moteur : une formule collée identique à celle de la destination ne doit pas devenir une valeur figée.
    page, pid = setup(app, src=[[5, 0, None], [0, 0, 0]])
    formula(page, 't0', 'r1', 'c3', '=A1*2')
    formula(page, 't1', 'r1', 'c3', '=A1*2')
    copy_range(page, 't0', 'r1', 'c3', 'r1', 'c3')
    cell(page, 't1', 'r1', 'c3').click()
    paste_current(page)
    t1 = tables(save(page, pid))[1]
    assert cells(t1, 0, 2)['formula']['expr'] == '=A1*2' and cells(t1, 0, 2)['value'] == 2


def test_transpose_references_merges_borders_and_mixed_refusal(app):
    merge = {'rowKey': 'r1', 'columnKey': 'c1', 'rowSpan': 1, 'colSpan': 2}
    page, pid = setup(app, src=[['M', '', 5], [1, 2, None]], dst=[[0] * 4 for _ in range(4)])
    # fusion + bordure source posées dans le projet (fixture synthétique), puis F5
    page.evaluate(PUT, [pid, {'merges': [merge], 'c3': {'borders': {'top': {'widthPt': 2, 'dash': 'solid', 'color': '#FF0000'}}}}])
    reload(page)
    formula(page, 't1', 'r1', 'c3', '10')
    formula(page, 't0', 'r2', 'c3', '=A2+B2+$C$1')
    before = tables(save(page, pid))
    copy_range(page, 't0', 'r1', 'c1', 'r2', 'c3')
    cell(page, 't1', 'r1', 'c1').click()
    special(page, 'transpose')
    toast(page, 'transposée')
    t1 = tables(save(page, pid))[1]
    v = values(t1)
    assert [v[r][0] for r in range(3)] == ['M', '', 5]
    assert [v[r][1] for r in range(2)] == [1, 2]
    f = cells(t1, 2, 1)['formula']
    assert f['expr'] == '=B1+B2+$C$1' and cells(t1, 2, 1)['value'] == 13   # $C$1 garde sa cible (10)
    assert t1['content']['merges'] == [{'rowKey': 'r1', 'columnKey': 'c1', 'rowSpan': 2, 'colSpan': 1}]
    assert own(t1, 'r3', 'c1')['borders']['left']['widthPt'] == 2          # haut → gauche
    page.keyboard.press('Control+z'); assert tables(save(page, pid)) == before
    # Référence mixte : transposition ambiguë → refus explicite, rien modifié.
    formula(page, 't0', 'r2', 'c3', '=$A2*2')
    before = tables(save(page, pid))
    copy_range(page, 't0', 'r1', 'c1', 'r2', 'c3')
    cell(page, 't1', 'r1', 'c1').click()
    special(page, 'transpose')
    toast(page, 'référence mixte')
    assert tables(save(page, pid)) == before


def test_refusals_formats_merge_values_error_and_dataloader_link(app):
    page, pid = setup(app, src=[['M', '', 1], [0, 0, None]])
    page.evaluate(PUT, [pid, {'merges': [{'rowKey': 'r1', 'columnKey': 'c1', 'rowSpan': 1, 'colSpan': 2}]}])
    reload(page)
    before = tables(save(page, pid))
    copy_range(page, 't0', 'r1', 'c1', 'r1', 'c3')
    cell(page, 't1', 'r1', 'c1').click()
    special(page, 'formats')                               # B1 de la destination n'est pas vide
    toast(page, 'non vide')
    assert tables(save(page, pid)) == before
    cell(page, 't1', 'r2', 'c1').click()
    special(page, 'values')                                # pas de fusion collée en mode valeurs
    toast(page, 'Valeurs collées')                         # D3 : fin de l'opération avant save()
    after = tables(save(page, pid))[1]
    assert values(after)[1][:2] == ['M', ''] and not after['content'].get('merges')
    page.keyboard.press('Control+z')
    formula(page, 't0', 'r2', 'c3', '=1/0')
    before = tables(save(page, pid))
    copy_range(page, 't0', 'r2', 'c3', 'r2', 'c3')
    cell(page, 't1', 'r1', 'c1').click()
    special(page, 'values')
    toast(page, 'Collage des valeurs refusé')
    assert tables(save(page, pid)) == before


def test_linked_destination_is_protected(app):
    page, pid = app([{'rows': 2, 'cols': 3}, {'rows': 2, 'cols': 3, 'link': True, 'layout': {'x': .5, 'y': .1, 'width': .4, 'height': .3, 'rotation': 0}}])
    before = tables(save(page, pid))
    copy_range(page, 't0', 'r1', 'c1', 'r1', 'c3')
    cell(page, 't1', 'r1', 'c1').click()
    special(page, 'values')
    toast(page, 'liée aux données')
    assert tables(save(page, pid)) == before


GRID = [[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16]]


@pytest.mark.parametrize('sel, mode, start', [
    ('inversee', None, (0, 0)),        # B2 puis Maj+A1 : plage A1:B2, cellule active B2 (défaut historique)
    ('inversee', 'values', (0, 0)),
    ('normale', None, (0, 0)),
    ('unique', None, (1, 1)),          # cellule unique : départ = cellule active (inchangé)
])
def test_range_selection_pastes_at_top_left_never_outside(app, sel, mode, start):
    page, pid = setup(app)
    before = tables(save(page, pid))
    copy_range(page, 't0', 'r1', 'c1', 'r2', 'c2')
    if sel == 'inversee':
        cell(page, 't1', 'r2', 'c2').click(); cell(page, 't1', 'r1', 'c1').click(modifiers=['Shift'])
    elif sel == 'normale':
        cell(page, 't1', 'r1', 'c1').click(); cell(page, 't1', 'r2', 'c2').click(modifiers=['Shift'])
    else:
        cell(page, 't1', 'r2', 'c2').click()
    if mode: special(page, mode)
    else: paste_current(page)
    toast(page, '2 × 2')
    expected = [row[:] for row in GRID]
    for r, line in enumerate([[100, 110], [200, 230]]):
        for c, v in enumerate(line): expected[start[0] + r][start[1] + c] = v
    after = tables(save(page, pid))
    assert values(after[1]) == expected                    # aucune cellule hors de la zone attendue
    assert after[0] == before[0]
    page.keyboard.press('Control+z'); assert tables(save(page, pid)) == before
    page.keyboard.press('Control+y'); assert tables(save(page, pid)) == after


FREE = """async([id])=>{
  const p=await(await fetch('api/projets/'+id)).json(),s=p.slides[0].elements,t0=s.find(e=>e.elementId==='t0'),t1=s.find(e=>e.elementId==='t1');
  t0.content.merges=[{rowKey:'r1',columnKey:'c1',rowSpan:1,colSpan:2}];
  t1.content.rows[0].cells.c2={value:'',bindingId:'free-1'};
  t1.bindings.push({bindingId:'free-1',role:'cell',label:'Libre',seriesId:null,universeId:null});
  const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
  if(!r.ok)throw Error(await r.text());}"""


def test_formats_merge_never_drops_a_free_binding(app):
    page, pid = setup(app, src=[['M', '', 1], [0, 0, None]], dst=[[1, '', 3, 4], [5, '', 7, 8], [9, 10, 11, 12], [13, 14, 15, 16]])
    page.evaluate(FREE, [pid])
    reload(page)
    initial = tables(save(page, pid))
    formula(page, 't1', 'r4', 'c4', '=A1*10')              # une entrée d'historique avant le refus
    before = tables(save(page, pid))
    copy_range(page, 't0', 'r1', 'c1', 'r1', 'c3')
    # Fusion A1:B1 sur une cellule vide portant une liaison libre : refus atomique, liaison conservée.
    cell(page, 't1', 'r1', 'c1').click()
    special(page, 'formats')
    toast(page, 'supprimerait la liaison')
    assert tables(save(page, pid)) == before
    t1 = before[1]
    assert cells(t1, 0, 1)['bindingId'] == 'free-1' and any(b['bindingId'] == 'free-1' for b in t1['bindings'])
    page.keyboard.press('Control+z'); assert tables(save(page, pid)) == initial   # le refus n'a créé aucune entrée
    page.keyboard.press('Control+y'); assert tables(save(page, pid)) == before
    # Fusion valide sur des cellules vides et libres : autorisée, liaison libre intacte.
    cell(page, 't1', 'r2', 'c1').click()
    special(page, 'formats')
    toast(page, 'Formats collés')
    after = tables(save(page, pid))
    assert {'rowKey': 'r2', 'columnKey': 'c1', 'rowSpan': 1, 'colSpan': 2} in after[1]['content']['merges']
    assert cells(after[1], 0, 1)['bindingId'] == 'free-1' and after[1]['bindings'] == before[1]['bindings']
    page.keyboard.press('Control+z'); assert tables(save(page, pid)) == before
    page.keyboard.press('Control+y'); assert tables(save(page, pid)) == after


EXCEL = '''<html xmlns:x="urn:schemas-microsoft-com:office:excel"><body><table>
<tr><td x:num="2" x:fmla="=1+1">2</td><td style="font-weight:700;background:#FF0000">x<script>window.__pwned=1</script></td></tr>
<tr><td x:str>=A1</td><td>4,5 %</td></tr></table><img src="http://example.invalid/x.png" onerror="window.__pwned=2"></body></html>'''


def test_external_untrusted_content_values_only_never_formulas(app):
    page, pid = setup(app)
    before = tables(save(page, pid))
    page.evaluate("""async(html)=>{await navigator.clipboard.write([new ClipboardItem({'text/html':new Blob([html],{type:'text/html'}),'text/plain':new Blob(['2\\tx\\r\\n=A1\\t4,5 %'],{type:'text/plain'})})]);}""", EXCEL)
    cell(page, 't1', 'r1', 'c1').click()
    disabled(page, 'formulas', 'jamais')   # P9-10 : option incompatible désactivée (raison en infobulle), plus de refus après clic
    assert tables(save(page, pid)) == before
    cell(page, 't1', 'r1', 'c1').click()
    special(page, 'values')
    toast(page, 'non exécutée')
    t1 = tables(save(page, pid))[1]
    assert values(t1)[0][:2] == [2, 'x'] and values(t1)[1][:2] == ['=A1', 4.5]
    assert all('formula' not in cells(t1, r, c) for r in range(2) for c in range(2))
    assert own(t1, 'r1', 'c1') == own(before[1], 'r1', 'c1')
    assert page.evaluate('()=>window.__pwned') is None
    # Paquet TRAME d'une autre session (non authentifié) : formules non reprises → mode Formules refusé.
    formula(page, 't0', 'r1', 'c3', '=B1/A1-1')
    copy_range(page, 't0', 'r1', 'c1', 'r1', 'c3')
    reload(page)
    snapshot = tables(save(page, pid))
    cell(page, 't1', 'r1', 'c1').click()
    disabled(page, 'formulas', 'autre session')   # P9-10
    assert tables(save(page, pid)) == snapshot
