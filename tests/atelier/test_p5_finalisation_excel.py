"""Excel-like precision imports on real TRAME; no Excel automation or human recipe replay."""
from trame import projets
from trame_api import VERSION_STATIQUE
from test_p5_batch3_clipboard import app, trame, paste, tables, values, save, copy_range, paste_current, cell  # noqa: F401


EXPECTED = [
    [1.123456, 1.1234567, 1.12345678],
    [4.123456, 4.1234567, 4.12345678],
    [1.123456, 1.1234567, 1.12345678],
    ['2026-10-30', '2026-08-31', '00123'],
]
TSV = '1,123456\t1,1234567\t1,12345678\r\n4,123456 %\t4,1234567 %\t4,12345678 %\r\n1,123456 €\t1,1234567 €\t1,12345678 €\r\n30/10/2026\t31/08/2026\t00123\r\n'


def check_model(page, p):
    assert projets.erreurs(p) == []
    assert page.evaluate('p=>DeckMaker.utils.validateProject(p)', p) == {'ok': True, 'errors': []}
    t = tables(p)[-1]
    assert values(t) == EXPECTED
    for r, kind in [('r1', 'number'), ('r2', 'percent'), ('r3', 'currency')]:
        for c in ('c1', 'c2', 'c3'):
            fmt = t['style']['cellStyles'][r][c]['format']
            assert fmt == {'kind': kind, 'decimals': 6, 'currency': 'EUR' if kind == 'currency' else None}


def test_excel_six_seven_eight_decimals_raw_contract_history_f5(app):
    page, pid = app()
    assert f'v={VERSION_STATIQUE}' in page.locator('script[src*="table-clipboard.js"]').get_attribute('src')
    before = save(page, pid)
    parsed = page.evaluate('text=>DeckMaker.workspace.tableClipboard.parse({text})', TSV)
    parsed_decimals = [c['style'].get('format', {}).get('decimals') for c in parsed['table']['rows'][0]]
    paste(page, TSV)
    assert page.locator('.dm-workspace-slide .dm-workspace-el--table').count() == 1, parsed_decimals
    after = save(page, pid)
    check_model(page, after)
    assert tables(after)[0]['style']['showHeader'] is False
    page.keyboard.press('Control+z')
    assert save(page, pid)['slides'] == before['slides']
    page.keyboard.press('Control+y')
    assert save(page, pid)['slides'] == after['slides']
    page.reload()
    page.wait_for_selector('.dm-workspace-slide .dm-workspace-el--table')
    persisted = save(page, pid)
    check_model(page, persisted)
    assert persisted['slides'] == after['slides']


def test_excel_html_raw_number_currency_and_percentage_points(app):
    page, pid = app()
    html = '''<table><tr>
      <td x:num="1.12345678" style='mso-number-format:"0.00000000"'>1,12345678</td>
      <td x:num="0.0412345678" style='mso-number-format:"0.00000000%"'>4,12345678 %</td>
      <td x:num="1.12345678">1,12345678 €</td><td>30/10/2026</td>
    </tr></table>'''
    paste(page, 'FAUX\tFAUX', html)
    after = save(page, pid)
    assert projets.erreurs(after) == []
    assert page.evaluate('p=>DeckMaker.utils.validateProject(p).ok', after)
    t = tables(after)[0]
    assert values(t) == [[1.12345678, float('0.0412345678')*100, 1.12345678, '2026-10-30']]
    assert [t['style']['cellStyles']['r1'][c]['format']['decimals'] for c in ('c1','c2','c3')] == [6,6,6]
    assert t['style']['cellStyles']['r1']['c2']['format']['kind'] == 'percent'
    assert t['style']['cellStyles']['r1']['c3']['format']['currency'] == 'EUR'
    page.reload()
    page.wait_for_selector('.dm-workspace-slide .dm-workspace-el--table')
    assert save(page, pid)['slides'] == after['slides']


def test_final_precision_paste_bound_neighbour_formats_revisions_f5(app):
    page,pid=app([
        {'rows':2,'cols':2,'link':True,'layout':{'x':.03,'y':.62,'width':.35,'height':.28,'rotation':0}},
        {'rows':2,'cols':2,'layout':{'x':.55,'y':.62,'width':.35,'height':.28,'rotation':0}},
    ])
    before=save(page,pid)
    paste(page,'1,12345678\t4,12345678 %\t1,12345678 €')
    imported=save(page,pid)
    source=tables(imported)[-1]
    assert values(source)==[[1.12345678,4.12345678,1.12345678]]
    assert projets.erreurs(imported)==[]
    copy_range(page,source['elementId'],'r1','c1','r1','c1')
    cell(page,'t1','r2','c1').click();paste_current(page)
    copied=save(page,pid)
    assert tables(copied)[0]==tables(before)[0]
    assert values(tables(copied)[1])[1][0]==1.12345678
    cell(page,'t1','r2','c1').click()
    percent=page.get_by_role('button',name='Format pourcentage',exact=True)
    percent.click();percent.click()
    assert save(page,pid)['slides']==copied['slides']
    page.keyboard.press('Control+z')
    page.keyboard.press('Control+y')
    current=save(page,pid)
    assert current['slides']==copied['slides']
    url=page.url.split('/projets/')[0]+'/api/projets/'+pid
    stale=page.request.put(url,data={'projet':before,'base':before['trame']['revision'],'auteur':'Test'})
    assert stale.status==409
    malformed=page.request.put(url,data={'projet':before,'base':str(current['trame']['revision']),'auteur':'Test'})
    assert malformed.status==422
    assert page.request.get(url).json()==current
    page.reload();page.wait_for_selector('.dm-workspace-slide .dm-workspace-el--table')
    persisted=save(page,pid)
    assert persisted['slides']==copied['slides']
    assert projets.erreurs(persisted)==[]
    assert page.evaluate('p=>DeckMaker.utils.validateProject(p).ok',persisted)
