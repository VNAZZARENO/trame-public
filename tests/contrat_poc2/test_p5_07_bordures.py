"""P5-07: live border edits, edge scope and unclipped table strokes."""
from aides_p5_tableaux import project, table, td, tab, button, border, pen
import io
import math
import pytest
from PIL import Image


@pytest.mark.parametrize("mode", ["all", "outline", "inner", "innerH", "innerV", "top", "bottom", "left", "right", "topBottom"])
@pytest.mark.parametrize("scope", ["cell", "range", "disjoint", "row", "column", "table", "merged"])
def test_restyle_aretes_uniquement_et_preservation(workspace, mode, scope):
    p = project()
    e = p["slides"][0]["elements"][0]
    e["style"]["rowStyles"] = {"r2": {"background": "#112233"}}
    e["style"]["cellStyles"] = {"r2": {"c1": {"bold": True, "background": "#FFEEDD"}}}
    if scope == "merged":
        e["content"]["merges"] = [{"rowKey": "r2", "columnKey": "c1", "rowSpan": 1, "colSpan": 2}]
    page = workspace(p)
    result = page.evaluate("""([mode,scope])=>{
      const U=DeckMaker.utils,O=DeckMaker.workspace.ops07,e=__ws.getProject().slides[0].elements[0],snap=JSON.stringify(e);
      const ref=(r,c)=>({row:'r'+r,col:'c'+c}),rect=(r0,r1,c0,c1)=>Array.from({length:r1-r0+1},(_,r)=>Array.from({length:c1-c0+1},(_,c)=>ref(r+r0,c+c0))).flat();
      const ranges={cell:[[ref(2,2)]],range:[rect(1,2,1,2)],disjoint:[[ref(1,1)],[ref(3,3)]],row:[rect(2,2,1,3)],column:[rect(1,3,1,1)],table:[rect(1,3,1,3)],merged:[[ref(2,1)]]}[scope];
      let a=U.clone(e); a.style=O.setRangesBorders(a,ranges,mode,{widthPt:1,dash:'solid',color:'#123456'}).value;
      const before=U.clone(a);
      for(const patch of [{widthPt:3},{dash:'dashed'},{color:'#E4007C'}]) a.style=O.restyleRangesBorders(a,ranges,patch,mode).value;
      const changed=[];
      for(const [r,cols] of Object.entries(a.style.cellStyles||{})) for(const [c,cs] of Object.entries(cols)) for(const [s,b] of Object.entries(cs.borders||{})) {
        const old=before.style.cellStyles?.[r]?.[c]?.borders?.[s];
        if(JSON.stringify(old)!==JSON.stringify(b)) changed.push({old,b});
      }
      const strip=x=>{const v=U.clone(x); for(const cols of Object.values(v.style.cellStyles||{})) for(const cs of Object.values(cols)) delete cs.borders; return v};
      return {changed,same:JSON.stringify(e)===snap,unchanged:JSON.stringify(strip(a))===JSON.stringify(strip(before)),guard:O.linkedDataPreserved(e,a)};
    }""", [mode, scope])
    assert result["same"] and result["unchanged"] and result["guard"]["ok"]
    for edge in result["changed"]:
        assert edge["old"]["widthPt"] > 0
        assert edge["b"] == {"widthPt": 3, "dash": "dashed", "color": "#E4007C"}


def test_couleur_style_historique_et_enregistrement(workspace):
    page = workspace(project(), serveur=True)
    td(page, "r1", "c1").click()
    td(page, "r2", "c2").click(modifiers=["Shift"])
    tab(page, "Accueil")
    border(page, "Bordure extérieure")
    before = table(page)
    pen(page, "Épaisseur : 3 pt")
    pen(page, "Tirets")
    # The main square opens the existing TRAME palette too.
    button(page, "Couleur des bordures").click()
    palette = page.locator(".dm-palette")
    palette.get_by_role("button", name="Autres couleurs…", exact=True).click()
    palette.locator(".dm-palette__hex").fill("#E4007C")
    palette.locator(".dm-palette__hex").press("Enter")
    after = table(page)
    b = after["style"]["cellStyles"]["r1"]["c1"]["borders"]
    assert b["top"] == {"widthPt": 3, "dash": "dashed", "color": "#E4007C"}
    assert "bottom" not in b and "right" not in b  # exterior intent survives pen changes
    for _ in range(3):
        page.keyboard.press("Control+z")
    assert table(page) == before
    for _ in range(3):
        page.keyboard.press("Control+y")
    assert table(page) == after
    page.keyboard.press("Control+s")
    page.wait_for_function("()=>__envois.length===1")
    saved = page.evaluate("()=>__envois[0]")
    page.reload()
    page.evaluate("p=>monter(p,true)", saved)
    assert table(page) == after


def test_trait_partiel_face_fusionnee_et_bordure_effacee(workspace):
    p = project()
    e = p["slides"][0]["elements"][0]
    e["content"]["merges"] = [{"rowKey": "r2", "columnKey": "c1", "rowSpan": 1, "colSpan": 2}]
    e["style"]["cellStyles"] = {"r2": {"c1": {"borders": {"bottom": {"widthPt": 3,"dash": "solid", "color": "#123456"}}}}}
    page = workspace(p)
    result = page.evaluate("""()=>{
      const O=DeckMaker.workspace.ops07,T=DeckMaker.workspace.tables,e=__ws.getProject().slides[0].elements[0];
      e.style=O.setCellBorders(e,[{row:'r3',col:'c1'}],'top',{widthPt:.5,dash:'dotted',color:'#E4007C'}).value;
      const edges=T.borderCells(e), at=(r,c)=>edges.find(x=>x.ref.row===r&&x.ref.col===c).borders;
      const partial={merged:at('r2','c1').bottom,changed:at('r3','c1').top,kept:at('r3','c2').top};
      e.style=O.setCellBorders(e,[{row:'r1',col:'c1'}],'none',null).value;
      e.style=O.restyleRangesBorders(e,[[{row:'r1',col:'c1'}]],{widthPt:3},'all').value;
      return {partial,erased:e.style.cellStyles.r1.c1.borders};
    }""")
    assert result["partial"]["merged"]["css"] == "none"
    assert result["partial"]["changed"]["stroke"]["color"] == "#E4007C"
    assert result["partial"]["kept"]["stroke"]["color"] == "#123456"
    assert all(b["widthPt"] == 0 for b in result["erased"].values())


def test_epaisseur_actualisee_sans_reappliquer_preset(workspace):
    page = workspace(project(), serveur=True)
    td(page, "r1", "c1").click()
    td(page, "r2", "c2").click(modifiers=["Shift"])
    tab(page, "Accueil")
    border(page, "Toutes les bordures")
    before = table(page)
    assert before["style"]["cellStyles"]["r1"]["c1"]["borders"]["top"]["widthPt"] == 1
    pen(page, "Épaisseur : 3 pt")
    after = table(page)
    assert after["style"]["cellStyles"]["r1"]["c1"]["borders"]["top"]["widthPt"] == 3
    assert after["content"] == before["content"] and after["bindings"] == before["bindings"]


@pytest.mark.parametrize("zoom", [1, 1.5, 2])
def test_traits_epais_entiers_sur_quatre_bords(workspace, zoom):
    p = project(x=.3, y=.3, width=.3, height=.2)
    t = p["slides"][0]["elements"][0]
    t["style"]["borderColor"] = "#E4007C"
    t["style"]["border"]["widthPt"] = 3
    page = workspace(p)
    page.locator("select[aria-label='Niveau de zoom de la slide']").select_option(label=f"{int(zoom * 100)} %")
    node = page.locator(".dm-workspace-slide [data-dm-element-id='batch2-table']")
    metrics = node.evaluate("""n=>{const b=x=>{const r=x.getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height}};return {frame:b(n),host:b(n.querySelector('.dm-workspace-el__body')),table:b(n.querySelector('table'))}}""")
    box = metrics["table"]
    img = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
    widths = {}
    for side in ("top", "right", "bottom", "left"):
        best = 0
        for k in range(2, 9):
            x = box["x"] + box["width"] * k / 10 if side in ("top", "bottom") else box["x"] + (box["width"] if side == "right" else 0)
            y = box["y"] + box["height"] * k / 10 if side in ("left", "right") else box["y"] + (box["height"] if side == "bottom" else 0)
            pixels = [(round(x), round(y) + d) if side in ("top", "bottom") else (round(x) + d, round(y)) for d in range(-12, 13)]
            best = max(best, sum(1 for x, y in pixels if 0 <= x < img.width and 0 <= y < img.height and sum(abs(a-b) for a, b in zip(img.getpixel((x, y)), (228, 0, 124))) < 60))
        widths[side] = best
    assert all(w >= math.floor(3 * zoom) for w in widths.values()), (widths, metrics)
