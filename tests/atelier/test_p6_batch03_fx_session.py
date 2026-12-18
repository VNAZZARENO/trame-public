"""Essais fx explicites : aucune formule persistante, aucun calcul de texte externe."""
import os
from pathlib import Path
import re

from playwright.sync_api import expect
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p6_batch02_fx import cell, choisir, fx, start, project_table, trame  # noqa: F401 — serveur en coupure d'urgence (Phase 8 D1)


def retain(page, row, col, expression):
    choisir(page,row,col);fx(page).fill(expression)
    page.locator('.dm-fx__keep').dispatch_event('click')
    expect(page.locator('.dm-fx__message')).to_contain_text('Aperçu :')


def test_dependency_session_recalculates_and_cycles_are_rejected_without_save(app):
    page,pid=start(app,values=[[100,110,None],[10,20,30],['Texte',None,None]])
    before=save(page,pid)
    retain(page,1,3,'=B1/A1-1')
    expect(page.locator('.dm-fx__message')).to_contain_text('Aperçu : 0,1')
    page.locator('.dm-fx__format').evaluate("s=>{s.value='fraction';s.dispatchEvent(new Event('change'))}")
    expect(page.locator('.dm-fx__message')).to_have_text(re.compile(r'Aperçu : \+10,00\s%.*non enregistré'))
    retain(page,2,3,'=C1*2')
    expect(page.locator('.dm-fx__message')).to_contain_text('+20,00')
    choisir(page,1,2);fx(page).fill('120');page.locator('.dm-fx__apply').dispatch_event('click')
    choisir(page,2,3)
    expect(fx(page)).to_have_value('=C1*2')
    expect(page.locator('.dm-fx__message')).to_contain_text('+40,00')
    choisir(page,1,3);fx(page).fill('=C2+1');page.locator('.dm-fx__keep').dispatch_event('click')
    expect(page.locator('.dm-fx__message')).to_contain_text('Cycle')
    choisir(page,2,3);choisir(page,1,3)
    expect(fx(page)).to_have_value('=B1/A1-1')  # essai précédent préservé
    after=save(page,pid);original=project_table(before);current=project_table(after)
    original['content']['rows'][0]['cells']['c2']['value']=120
    assert current==original
    if os.environ.get('TRAME_B03_AUDIT_DIR'):
        folder=Path(os.environ['TRAME_B03_AUDIT_DIR'])/'captures';folder.mkdir(exist_ok=True)
        page.screenshot(path=str(folder/'fx-session-synthetique.png'))
    page.reload();cell(page,1,3).click()
    expect(fx(page)).to_have_value('')
    expect(page.locator('.dm-fx__session')).to_be_hidden()
    assert project_table(save(page,pid))==current


def test_mouse_reference_and_range_keep_the_formula_target(app):
    page,pid=start(app);before=save(page,pid)
    cell(page,1,3).click();fx(page).fill('=')
    page.locator('.dm-fx__pick').dispatch_event('click');cell(page,1,2).click()
    expect(fx(page)).to_have_value('=B1')
    expect(page.locator('.dm-fx__address')).to_have_text('C1')
    fx(page).fill('=B1/');page.locator('.dm-fx__pick').dispatch_event('click');cell(page,1,1).click()
    expect(fx(page)).to_have_value('=B1/A1')
    page.locator('.dm-fx__calculate').dispatch_event('click')
    expect(page.locator('.dm-fx__message')).to_contain_text('Aperçu : 1,05')
    fx(page).fill('=');page.locator('.dm-fx__range').dispatch_event('click')
    cell(page,1,1).click();cell(page,2,2).click()
    expect(fx(page)).to_have_value('=A1:B2')
    expect(page.locator('.dm-fx__address')).to_have_text('C1')
    page.locator('.dm-fx__calculate').dispatch_event('click')
    expect(page.locator('.dm-fx__message')).to_have_class(re.compile('dm-fx__message--error'))
    assert save(page,pid)['slides']==before['slides']


def test_direct_cycle_forget_and_external_literal_are_explicit(app):
    page,pid=start(app)
    cell(page,1,3).click();fx(page).fill('=C1+1');page.locator('.dm-fx__calculate').dispatch_event('click')
    expect(page.locator('.dm-fx__message')).to_contain_text('Cycle')
    retain(page,1,3,'=A1+1');page.locator('.dm-fx__forget').dispatch_event('click')
    expect(fx(page)).to_have_value('');expect(page.locator('.dm-fx__session')).to_be_hidden()
    cell(page,3,1).click();fx(page).fill('=1+1');page.locator('.dm-fx__apply').dispatch_event('click')
    save(page,pid)
    page.reload();cell(page,3,1).click()
    expect(fx(page)).to_have_value('=1+1')
    expect(page.locator('.dm-fx__message')).not_to_contain_text('Aperçu :')
    choisir(page,1,3);fx(page).fill('=A3+1');page.locator('.dm-fx__calculate').dispatch_event('click')
    expect(page.locator('.dm-fx__message')).to_have_class(re.compile('dm-fx__message--error'))
    assert project_table(save(page,pid))['content']['rows'][2]['cells']['c1']['value']=='=1+1'


def test_source_shape_change_invalidates_session_and_linked_target_stays_protected(app):
    page,pid=start(app,link=True)
    retain(page,1,3,'=B1/A1-1')
    choisir(page,1,2)
    expect(fx(page)).to_have_attribute('readonly','')
    expect(page.locator('.dm-fx__keep')).to_be_hidden()
    cell(page,1,3).click();expect(fx(page)).to_have_value('=B1/A1-1')
    # Perdre le tableau actif invalide les essais plutôt que les appliquer à un autre objet.
    page.locator('.dm-workspace-canvas').click(position={'x':5,'y':5})
    cell(page,1,3).click();expect(fx(page)).to_have_value('')
    expect(page.locator('.dm-fx__session')).to_be_hidden()
