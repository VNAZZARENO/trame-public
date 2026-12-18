"""P7-14 A-ALIGN dans le vrai Workspace : BETA à 4 arguments (dates) et à 2 arguments (position),
avertissements FX visibles, recalcul, Undo, sauvegarde et F5. Données synthétiques."""
import sys
from pathlib import Path
from playwright.sync_api import expect
sys.path.append(str(Path(__file__).resolve().parents[1]/"contrat_poc2"))
from p7_14_calendars import CASES,statistic,joined  # noqa: E402
from test_p7_batch10a_workspace import trame,app,save,enter,value,project,cell,fx,calc  # noqa: F401,E402
from p7_14_oracles import close  # noqa: E402

C=CASES[1]  # « shifted » : calendriers décalés d'un jour
DATES='=BETA(A1:A4;B1:B4;C1:C4;D1:D4)'
POSITION='=BETA(A1:A4;B1:B4)'
OTHERS=['=CORRELATION(A1:A4;B1:B4;C1:C4;D1:D4)','=COVARIANCE(A1:A4;B1:B4;C1:C4;D1:D4)']


def message(page):return page.locator('.dm-fx__message')


def test_beta_dates_and_position_notices_recalc_undo_f5(app):
    rows=[[C['a'][i],C['b'][i],C['ad'][i],C['bd'][i],None] for i in range(4)]
    page,pid=app([{'rows':4,'cols':5,'values':rows,'layout':{'x':.04,'y':.1,'width':.9,'height':.5,'rotation':0}}])
    calc(page,True)
    enter(page,1,5,DATES);enter(page,2,5,POSITION);enter(page,3,5,OTHERS[0]);enter(page,4,5,OTHERS[1]);before=save(page,pid)
    common,_=joined(C);close(value(before,1,5)['value'],statistic('BETA',*common))
    close(value(before,2,5)['value'],statistic('BETA',C['a'],C['b']))
    assert value(before,1,5)['value']>0>value(before,2,5)['value'],'Le décalage inversait le signe'
    cell(page,1,5).click();expect(message(page)).to_contain_text('Échantillon faible : 3 observations communes');expect(message(page)).to_be_visible()
    cell(page,2,5).click();expect(message(page)).to_contain_text('Appariement par position : correspondance des dates non vérifiée.')
    enter(page,3,1,'0,05');after=save(page,pid)  # A3 = 03/01, date commune
    a=C['a'][:];a[2]=.05;c2=dict(C,a=a);common2,_=joined(c2);close(value(after,1,5)['value'],statistic('BETA',*common2))
    assert value(after,1,5)['value']!=value(before,1,5)['value']
    for row,f in ((3,'CORRELATION'),(4,'COVARIANCE')):  # clôture : recalcul des 3 fonctions par date
        close(value(before,row,5)['value'],statistic(f,*common));close(value(after,row,5)['value'],statistic(f,*common2))
        assert value(after,row,5)['value']!=value(before,row,5)['value']
    page.locator('[data-ref=btnUndo]').click();assert save(page,pid)['slides']==before['slides']
    page.locator('[data-ref=btnRedo]').click();assert save(page,pid)['slides']==after['slides']
    page.reload();page.wait_for_selector('.dm-workspace-slide');assert project(page,pid)['slides']==after['slides']
    cell(page,1,5).click();expect(fx(page)).to_have_value(DATES)
    expect(message(page)).to_contain_text('Échantillon faible : 3 observations communes')
