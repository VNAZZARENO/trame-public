"""Barre fx dans FastAPI/Edge réels ; projets et DataLoader synthétiques uniquement."""
import re
import os
import threading
from pathlib import Path

import pytest
from playwright.sync_api import expect
from conftest import ServeurLocal
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_phase5_sidebar_donnees import _FauxDataLoader
from test_panneau_donnees import _lancer_trame


@pytest.fixture(scope='module')
def trame(tmp_path_factory):
    """Calcul d'essai P6-07 (barre fx sans moteur persistant). Depuis la Phase 8 (D1), le moteur est actif par défaut :
    ces tests lancent donc leur serveur en coupure d'urgence explicite, TRAME_PHASE6_CALCULATIONS=0."""
    faux = ServeurLocal(('127.0.0.1', 0), _FauxDataLoader)
    threading.Thread(target=faux.serve_forever, daemon=True).start()
    old = os.environ.get('TRAME_PHASE6_CALCULATIONS'); os.environ['TRAME_PHASE6_CALCULATIONS'] = '0'
    try:
        server, url = _lancer_trame(tmp_path_factory.mktemp('fx-essai'), f'http://127.0.0.1:{faux.server_address[1]}/api')
    finally:
        if old is None: os.environ.pop('TRAME_PHASE6_CALCULATIONS', None)
        else: os.environ['TRAME_PHASE6_CALCULATIONS'] = old
    yield url
    server.should_exit = True; faux.shutdown()


def cell(page, row, col):
    return page.locator(f'.dm-workspace-slide [data-dm-element-id="t0"] td[data-dm-row="r{row}"][data-dm-col="c{col}"]')


def fx(page):   # P11-23 : champ réel de la barre (lisible aussi quand la barre est masquée en Calcul OFF)
    return page.locator('.dm-fx__input')


def project_table(project):
    return project['slides'][0]['elements'][0]


def calcul(page, on):
    b = page.locator('[data-ref=btnCalc]')
    if (b.get_attribute('aria-checked') == 'true') != on:
        b.click()
    expect(b).to_have_attribute('aria-checked', 'true' if on else 'false')


def choisir(page, row, col):
    """P11-23 : sélectionner une autre cellule comme un utilisateur (en Calcul ON, pendant une formule, le clic insérerait
    une référence), puis Calcul ON pour que la barre reste accessible."""
    calcul(page, False); cell(page, row, col).click(); calcul(page, True)


def start(app, values=None, link=False):
    page, pid = app([{'rows': 3, 'cols': 3, 'values': values or [[100, 105, None], [10, 20, 30], ['Texte', None, None]], 'link': link}])
    calcul(page, True)   # P11-23 : Calcul OFF masque la barre hors saisie de formule ; ces tests l'utilisent (Calcul ON)
    cell(page, 1, 1).click()
    expect(fx(page)).to_have_value(str(values[0][0]) if values else '100')
    return page, pid


def test_literal_edit_history_save_reload_and_raw_precision(app):
    page, pid = start(app)
    original = save(page, pid)
    cell(page, 1, 1).click()
    fx(page).fill('123,456789')
    page.locator('.dm-fx__apply').dispatch_event('click')
    updated = save(page, pid)
    assert project_table(updated)['content']['rows'][0]['cells']['c1']['value'] == 123.456789
    assert project_table(updated)['bindings'] == project_table(original)['bindings']
    assert project_table(updated)['style'] == project_table(original)['style']
    page.keyboard.press('Control+z')
    cell(page, 1, 1).click()
    expect(fx(page)).to_have_value('100')
    page.keyboard.press('Control+y')
    cell(page, 1, 1).click()  # l'historique restaure aussi la sélection antérieure, éventuellement vide
    expect(fx(page)).to_have_value('123.456789')
    saved = save(page, pid)
    page.reload(); cell(page, 1, 1).click()
    expect(fx(page)).to_have_value('123.456789')
    assert project_table(saved)['content']['rows'][0]['cells']['c1']['value'] == 123.456789


def test_preview_references_explicit_only_no_project_changes_or_history(app):
    page, pid = start(app)
    baseline = save(page, pid)
    cell(page, 2, 3).click()
    fx(page).fill('=($B$1/A1)-1')
    expect(page.locator('.dm-fx__message')).not_to_contain_text('Aperçu :')
    fx(page).press('Enter')
    expect(page.locator('.dm-fx__message')).not_to_contain_text('Aperçu :')
    page.locator('.dm-fx__calculate').dispatch_event('click')
    expect(page.locator('.dm-fx__message')).to_contain_text('Aperçu : 0,05')
    expect(page.locator('.dm-fx__message')).not_to_contain_text('0000000000044')
    expect(page.locator('.dm-fx__message')).to_contain_text('non enregistré')
    expect(cell(page, 2, 3)).to_have_text(re.compile('30'))
    assert page.locator('[data-ref=btnUndo]').is_disabled()
    current = save(page, pid)
    assert current['slides'] == baseline['slides']
    assert 'formula' not in str(current)
    page.reload(); cell(page, 2, 3).click()
    expect(fx(page)).to_have_value('30')
    expect(page.locator('.dm-fx__message')).to_be_empty()


def test_bad_formula_empty_cell_percent_points_and_source_protection(app):
    page, pid = start(app, link=True)
    cell(page, 1, 2).click()
    expect(fx(page)).to_have_attribute('readonly', '')
    expect(page.locator('.dm-fx__message')).to_contain_text('Valeur reliée')
    before = save(page, pid)
    cell(page, 2, 3).click()
    for expression, message in [('=1/0', 'Division par zéro'), ('=C1+1', 'Cellule vide'), ('=2^3^2', 'parenthèses'), ('=alert(1)', 'Symbole non autorisé')]:
        fx(page).fill(expression)
        page.locator('.dm-fx__calculate').dispatch_event('click')
        expect(page.locator('.dm-fx__message')).to_contain_text(message)
    assert save(page, pid)['slides'] == before['slides']


def test_cancel_change_context_navigation_and_ctrl_s(app):
    page, pid = start(app)
    fx(page).fill('500')
    fx(page).press('Escape')
    expect(fx(page)).to_have_value('100')
    fx(page).fill('600')
    cell(page, 2, 1).click()
    expect(fx(page)).to_have_value('10')
    assert project_table(save(page, pid))['content']['rows'][0]['cells']['c1']['value'] == 100
    cell(page, 2, 1).click()
    fx(page).fill('11')
    fx(page).press('Tab')
    expect(page.locator('.dm-fx__address')).to_have_text('B2')
    expect(fx(page)).to_have_value('20')
    fx(page).fill('21')
    fx(page).press('Enter')
    expect(page.locator('.dm-fx__address')).to_have_text('B2')   # P8-08 : Entrée valide et garde la même cellule
    cell(page, 2, 1).click()
    fx(page).fill('12')
    with page.expect_response(lambda r: r.request.method == 'PUT' and '/api/projets/' in r.url) as response:
        fx(page).press('Control+s')
    assert response.value.ok
    persisted = page.evaluate("id=>fetch('api/projets/'+id).then(r=>r.json())", pid)
    assert project_table(persisted)['content']['rows'][1]['cells']['c1']['value'] == 12


def test_selection_only_active_locked_and_unrelated_object(app):
    page, pid = start(app)
    cell(page, 1, 1).click()
    cell(page, 2, 2).click(modifiers=['Shift'])
    expect(page.locator('.dm-fx__address')).to_have_text('A1')
    fx(page).fill('999')
    page.locator('.dm-fx__apply').dispatch_event('click')
    project = save(page, pid)
    rows = project_table(project)['content']['rows']
    assert rows[0]['cells']['c1']['value'] == 999
    assert rows[0]['cells']['c2']['value'] == 105 and rows[1]['cells']['c2']['value'] == 20
    page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    # P11-23 : Calcul ON → barre visible en permanence ; hors contexte de cellule, sa zone de saisie reste désactivée.
    expect(page.locator('.dm-fx')).to_be_visible()
    expect(page.locator('.dm-workspace-main')).to_have_class(re.compile(r'\bdm-workspace-main--fx\b'))
    expect(page.locator('.dm-fx .dm-fx__input')).to_be_disabled()
    page.evaluate("""async id => {
      const p=await(await fetch('api/projets/'+id)).json();p.slides[0].elements[0].locked=true;
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,base:p.trame.revision,auteur:'Test'})});
      if(!r.ok)throw Error('Fixture rejected');
    }""", pid)
    page.reload(); cell(page, 1, 1).click()
    expect(fx(page)).to_have_attribute('readonly', '')
    expect(page.locator('.dm-fx__message')).to_contain_text('verrouillé')


def test_layout_sidebar_dark_small_screen_and_long_content(app):
    page, pid = start(app)
    fx(page).fill('Texte long ' * 60)
    page.locator('.dm-fx__apply').dispatch_event('click')
    for width in [1600, 1050, 800]:
        page.set_viewport_size({'width': width, 'height': 950})
        if not page.locator('.dm-workspace-panel').is_visible():
            page.get_by_role('button', name='Données', exact=True).click()
        page.evaluate("document.documentElement.setAttribute('data-theme','dark')")
        boxes = page.evaluate("""() => {
          const box=s=>{const r=document.querySelector(s).getBoundingClientRect();return {left:r.left,right:r.right,top:r.top,bottom:r.bottom,width:r.width}};
          return {bar:box('.dm-fx'),canvas:box('.dm-workspace-canvas'),thumbs:box('.dm-workspace-thumbs'),panel:box('.dm-workspace-panel'),
            background:getComputedStyle(document.querySelector('.dm-fx')).backgroundColor};
        }""")
        assert abs(boxes['bar']['left'] - boxes['canvas']['left']) < 1
        assert abs(boxes['bar']['right'] - boxes['canvas']['right']) < 1
        assert boxes['bar']['bottom'] <= boxes['canvas']['top'] + 1
        assert boxes['thumbs']['right'] <= boxes['bar']['left'] + 1
        assert boxes['bar']['width'] > 100
        assert boxes['bar']['right'] <= boxes['panel']['left'] + 1
        for control in page.locator('.dm-fx__row > *:visible').all():   # barre compacte : contrôles visibles
            bounds = control.bounding_box()
            assert bounds['x'] >= boxes['bar']['left'] - 1
            assert bounds['x'] + bounds['width'] <= boxes['bar']['right'] + 1
        if os.environ.get('TRAME_FX_TEST_SCREENSHOTS'):
            folder = Path(os.environ['TRAME_FX_TEST_SCREENSHOTS']); folder.mkdir(parents=True, exist_ok=True)
            page.screenshot(path=str(folder/f'fx-synthetique-sombre-{width}.png'))
    saved = save(page, pid)
    assert project_table(saved)['content']['rows'][0]['cells']['c1']['value'] == 'Texte long ' * 59 + 'Texte long'


def test_external_clipboard_formula_not_executed_and_literal_can_be_saved(app):
    page, pid = start(app, values=[['Ancien texte', 105, None], [10, 20, 30], [None, None, None]])
    text = '=window.__fx_attack=1'
    page.evaluate('window.__fx_attack=0')
    page.evaluate('text=>navigator.clipboard.writeText(text)', text)
    fx(page).click(); fx(page).press('Control+a'); fx(page).press('Control+v')
    expect(fx(page)).to_have_value(text)
    assert page.evaluate('window.__fx_attack') == 0
    expect(page.locator('.dm-fx__message')).not_to_contain_text('Aperçu :')
    page.locator('.dm-fx__calculate').dispatch_event('click')
    expect(page.locator('.dm-fx__message')).to_have_class(re.compile('dm-fx__message--error'))
    assert page.evaluate('window.__fx_attack') == 0
    page.locator('.dm-fx__apply').dispatch_event('click')
    saved = save(page, pid)
    assert project_table(saved)['content']['rows'][0]['cells']['c1'] == {'value': text, 'bindingId': None}
    page.reload(); cell(page, 1, 1).click()
    expect(fx(page)).to_have_value(text)
    expect(page.locator('.dm-fx__message')).not_to_contain_text('Aperçu :')


def test_percent_points_preserved_and_formula_text_not_saved_in_numeric_format(app):
    page, pid = start(app)
    save(page, pid)
    page.evaluate("""async id=>{
      const p=await(await fetch('api/projets/'+id)).json(), t=p.slides[0].elements[0];
      t.content.rows[0].cells.c1.value=4.35;
      t.style.cellStyles={r1:{c1:{format:{kind:'percent',decimals:2,currency:null}}}};
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,base:p.trame.revision,auteur:'Test'})});
      if(!r.ok)throw Error('Fixture rejected');
    }""", pid)
    page.reload(); choisir(page, 2, 3)   # F5 : Calcul revient à OFF
    fx(page).fill('=A1/100')
    page.locator('.dm-fx__calculate').dispatch_event('click')
    expect(page.locator('.dm-fx__message')).to_contain_text('pourcentages sont lus en points')
    choisir(page, 1, 1)   # P11-23 : en Calcul ON, un clic pendant la formule insérerait une référence
    expect(fx(page)).to_have_value('4.35')
    fx(page).fill('=1+1')
    expect(page.locator('.dm-fx__apply')).to_be_disabled()
    page.locator('.dm-fx__cancel').dispatch_event('click')
    fx(page).fill('5 %')
    page.locator('.dm-fx__apply').dispatch_event('click')
    saved = save(page, pid)
    assert project_table(saved)['content']['rows'][0]['cells']['c1']['value'] == 5
    assert project_table(saved)['style']['cellStyles']['r1']['c1']['format']['kind'] == 'percent'
