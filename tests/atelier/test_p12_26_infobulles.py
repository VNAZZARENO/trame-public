"""P12-26. Survol réel dans le Workspace isolé, sans source externe."""
import os
from pathlib import Path

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur

CHARTS = """['line','column','bar','area','pie','doughnut','scatter','combo'].map((type,i)=>{
 const e=DeckMaker.workspace.ops07.newChart(U.createElement('chart'),type);
 e.elementId='chart-'+type;
 e.layout={x:.01+i%4*.25,y:.04+Math.floor(i/4)*.48,width:.23,height:.42,rotation:0};
 e.style.title=type;
 if(i<4){
   e.content.chartType=type;
   e.content.series[0].cachedPoints=[50,53,51].map((y,j)=>({x:'2026-01-0'+(j+1),y}));
   if(i===0){
     e.style.rebase=true;
     Object.assign(e.bindings[0],{seriesId:'fixture_taux|ZZTX10 XX|YIELD',universeId:'fixture_taux'});
   }
   if(i===3){
     e.style.axisY.format={kind:'percent',currency:null,decimals:2,percentBasis:'fraction'};
     e.content.series[0].label='Performance';
     e.content.series[0].cachedPoints=[0.02,0.0642,0.04].map((y,j)=>({x:'2026-01-0'+(j+1),y}));
   }
   if(i===1){
     e.style.axisY.format={kind:'currency',currency:'EUR',decimals:2};
     e.content.series[0].cachedPoints[0].y=-12.503;
   }
 }
 if(type==='combo')e.style.axisY2.format={kind:'percent',currency:null,decimals:2};
 return e;
})"""

POSITION = """([id,selector,index])=>{
 const root=document.querySelector('.dm-workspace-slide [data-dm-element-id="chart-'+id+'"] svg.dm-workspace-chart');
 const node=root.querySelector(selector);
 const m=root.getScreenCTM();
 if(node.tagName==='path' && node.dataset.chartPart==='slice'){
   const b=node.getBBox();
   for(let x=b.x+10;x<b.x+b.width;x+=5)for(let y=b.y+10;y<b.y+b.height;y+=5){
     const p=new DOMPoint(x,y);
     if(node.isPointInFill(p)&&node.isPointInFill(new DOMPoint(x+4,y+4))){
       const t=p.matrixTransform(m);return [t.x,t.y];
     }
   }
 }
 if(node.tagName==='path'){
   const pair=node.getAttribute('d').match(/[ML][^MLZ]+/g)[index].slice(1).trim().split(' ').map(Number);
   const p=new DOMPoint(...pair).matrixTransform(m);return [p.x,p.y];
 }
 const r=node.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2];
}"""


def shot(page, tmp_path, name):
    folder = Path(os.environ.get("TRAME_P12_26A_DIR", tmp_path)) / "captures"
    folder.mkdir(exist_ok=True)
    page.screenshot(path=str(folder / (name + ".png")))


def test_observations(ws, tmp_path):
    page, pid = ws([])
    page.evaluate("""async id=>{
      const U=DeckMaker.utils;
      const url='api/projets/'+id;
      const p=await (await fetch(url)).json();
      p.calculationContract='trame-calc-1';
      p.slides[0].elements=""" + CHARTS + """;
      const r=await fetch(url,{method:'PUT',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({projet:p,auteur:'Test',calculationContract:'trame-calc-1',base:p.trame.revision})});
      if(!r.ok)throw Error(await r.text());
    }""",pid)
    page.reload()
    page.wait_for_selector(".dm-workspace-slide svg.dm-workspace-chart")
    before = serveur(page, pid)
    page.set_default_timeout(4000)
    tip = page.locator(".dm-chart-observation")
    for kind, selector, expected in [
        ("line", "path[data-chart-part=series]", "Base 100  106"),
        ("column", "rect[data-chart-part=series]", "-12,503"),
        ("bar", "rect[data-chart-part=series]", "50,0"),
        ("area", "path[data-chart-part=series]", "6,42"),
        ("pie", "path[data-chart-part=slice]", "40,00"),
        ("doughnut", "path[data-chart-part=slice]", "40,00"),
        ("scatter", "circle[data-chart-part=series]", "Y  2,1"),
        ("combo", "circle[data-chart-key=s2]", "2,00"),
    ]:
        pos = page.evaluate(POSITION, [kind, selector, 1])
        page.mouse.move(*pos)
        actual = tip.all_text_contents()
        print(kind, pos, actual, page.evaluate("p=>document.elementFromPoint(...p).outerHTML.slice(0,120)", pos))
        if not actual:
            shot(page, tmp_path, 'diagnostic-' + kind)
        assert actual and expected in actual[0], kind
        assert page.locator("body > .dm-chart-observation").count() == 1
        if kind == "area":
            assert "Performance" in actual[0] and "%" in actual[0]
        if kind == "scatter":
            assert "X  8,2" in actual[0]
        if kind == "combo":
            assert "secondaire" in actual[0] and "%" in actual[0]
        if kind == "line":
            assert '02/01/2026' in actual[0] and '%' not in actual[0]
        if kind == "column":
            assert "€" in actual[0]
        if kind in ("pie", "doughnut"):
            assert "Part A" in actual[0] and "%" in actual[0]
        if kind in ("line", "combo"):
            page.mouse.click(*pos)
            page.mouse.move(10, 10)
            assert tip.all_text_contents() == actual
            shot(page, tmp_path, kind)
            if kind == "line":
                page.keyboard.press("Escape")
                page.evaluate("document.documentElement.dataset.theme='dark'")
            else:
                page.mouse.click(5, 400)
            assert tip.count() == 0
    assert page.locator('[data-ref="btnUndo"]').is_disabled()
    assert page.locator('[data-ref="btnRedo"]').is_disabled()
    assert not page.locator(".dm-workspace-thumbs .dm-chart-observation").count()
    assert serveur(page, pid) == before


def test_long(ws, tmp_path):
    page, pid = ws([], ajouts="""[(()=>{
      const e=U.createElement('chart');e.elementId='chart-long';
      e.layout={x:.05,y:.1,width:.9,height:.8,rotation:0};
      e.style.seriesStyles.s1.showMarkers=false;
      e.content.series[0].cachedPoints=Array.from({length:5000},(_,i)=>({
        x:new Date(Date.UTC(2010,0,i+1)).toISOString().slice(0,10),y:i===2500?106:100}));
      return e;
    })()]""")
    page.wait_for_selector(".dm-workspace-slide path[data-chart-part=series]")
    for width in (1600, 1250):
        page.set_viewport_size({"width":width,"height":900})
        page.locator("select:has(option[value=fit])").select_option("0.5" if width == 1600 else "fit")
        page.wait_for_timeout(250)
        pos = page.evaluate(POSITION, ["long", "path[data-chart-part=series]", 2500])
        page.mouse.move(*pos)
        assert "106" in page.locator(".dm-chart-observation").inner_text(timeout=1500)
    shot(page, tmp_path, "5000")
    page.mouse.move(pos[0], pos[1]+35)
    assert page.locator(".dm-chart-observation").count() == 0
