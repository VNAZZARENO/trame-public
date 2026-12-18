"""P12-26 C1/C2 — vrais événements Edge, contrôle du SVG rendu."""
import re
import pytest
from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_p12_26_infobulles import shot, serveur

SCENE = """['c1','fraction','points'].map((type,i)=>{
 const e=DeckMaker.workspace.ops07.newChart(U.createElement('chart'),'combo');
 e.elementId=type;
 e.layout={x:i===0?.27:i===1?.02:.51,y:i===0?.02:.52,width:.46,height:.45,rotation:0};
 e.style.title=['Cours et rendement','Fraction à gauche','Fraction à droite'][i];
 e.style.showLegend=false;
 e.style.seriesStyles.s2.markerSizePt=5;
 e.content.series.forEach((s,j)=>{
   const frac=i===j+1;
   const a=j?e.style.axisY2:e.style.axisY;
   a.min=i?(sign>0?(frac?-.02:-2):(frac?-.08:-8)):0;
   a.max=i?(sign>0?(frac?.08:8):(frac?.02:2)):(j?4:150);
   if(i)a.format={kind:'percent',decimals:1,currency:null,...(frac?{percentBasis:'fraction'}:{})};
   const values=i?(frac?[-.02,0,.0642,.08,null]:[-2,0,6.42,8,null]):(j?[2,2,2]:[100,110,10]);
   s.cachedPoints=values.map((y,k)=>({x:'2026-01-0'+(k+1),y:i && y!==null ? sign*y : y}));
 });
 return e;
})"""


def scene(ws, sign=1):
    page, pid = ws([])
    page.evaluate("""async id=>{
      const sign=""" + str(sign) + """;
      const U=DeckMaker.utils;
      const url='api/projets/'+id;
      const p=await (await fetch(url)).json();
      p.calculationContract='trame-calc-1';
      p.slides[0].elements=""" + SCENE + """;
      const r=await fetch(url,{method:'PUT',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({projet:p,auteur:'Test',calculationContract:'trame-calc-1',base:p.trame.revision})});
      if(!r.ok)throw Error(await r.text());
    }""",pid)
    page.reload()
    page.wait_for_selector(".dm-workspace-slide svg.dm-workspace-chart")
    return page, pid


def test_c1(ws, tmp_path):
    page, pid = scene(ws)
    before = serveur(page, pid)
    tip = page.locator('.dm-chart-observation')
    errors = []
    for zoom in ('0.5', '1', '1.25'):
        menu = page.locator('select:has(option[value=fit])')
        if not menu.locator(f'option[value="{zoom}"]').count():
            assert zoom == '1.25'
            zoom = 'fit'
        menu.select_option(zoom)
        page.wait_for_timeout(200)
        marks = page.locator('[data-dm-element-id=c1] circle[data-chart-key=s2]')
        for n, offset, expected in [(0, 6, '100,0'), (0, 0, '2,0'), (2, 6, '2,0')]:
            b = marks.nth(n).bounding_box()
            x, y = round(b['x'] + b['width']/2), round(b['y'] + b['height']/2) + offset
            tag, key = page.evaluate("""([x,y])=>{const t=document.elementFromPoint(x,y);
              return [t.tagName,t.dataset.chartKey]}""", [x,y])
            page.mouse.move(x, y)
            actual = tip.all_text_contents()
            print(zoom, n, offset, tag, key, actual)
            if n == 0 and offset:
                assert (tag, key) == ('rect', 's1')
                shot(page, tmp_path, 'C1-'+zoom)
            if not actual or expected not in actual[0] or ('Série 1' if expected=='100,0' else 'Série 2') not in actual[0]:
                errors.append((zoom, tag, key, actual))
            if n == 0 and offset:
                page.mouse.click(x,y)
                page.mouse.move(10,10)
                assert tip.all_text_contents() == actual
                page.keyboard.press('Escape')
                assert tip.count() == 0
    assert serveur(page,pid) == before
    assert not errors, errors


@pytest.mark.parametrize("sign", [1,-1])
def test_c2(ws, tmp_path, sign):
    page, pid = scene(ws, sign)
    before = serveur(page,pid)
    page.locator('select:has(option[value=fit])').select_option('fit')
    page.wait_for_timeout(300)
    shot(page,tmp_path,'C2-'+str(sign))
    failures = []
    for root in ('.dm-workspace-slide', '.dm-workspace-thumbs'):
        charts = page.locator(root+' svg.dm-workspace-chart')
        assert charts.count() == 3
        for i in [1,2]:
            for sel in ('[text-anchor=end]', '.dm-workspace-chart__label--y2'):
                labels = charts.nth(i).locator('text.dm-workspace-chart__label'+sel).all_text_contents()
                values = [re.sub(r'\s','',v) for v in labels if '%' in v]
                print(root,i,sel,values)
                if sorted(values) != sorted(f'{sign*k},0%' for k in (-2,0,2,4,6,8)):
                    failures.append((root,i,sel,values))
    for n,expected in enumerate(('-2,0','0,0','6,42','8,0') if sign==1 else ('2,0','0,0','-6,42','-8,0')):
        mark=page.locator('[data-dm-element-id=points] circle[data-chart-key=s2]').nth(n)
        box=mark.bounding_box()
        page.mouse.move(box['x']+box['width']/2,box['y']+box['height']/2)
        text=page.locator('.dm-chart-observation').inner_text(timeout=1200)
        print(n,text)
        assert re.sub(r'\s','',text.splitlines()[-1]) == expected+'%' and 'secondaire' in text
        if n==2:
            shot(page,tmp_path,'C2-performance-'+str(sign))
    assert page.locator('[data-dm-element-id=points] circle[data-chart-key=s2]').count()==4
    assert serveur(page,pid)==before
    assert not failures, failures
