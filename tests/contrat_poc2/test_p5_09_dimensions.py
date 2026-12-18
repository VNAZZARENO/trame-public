"""P5-09: insertions grow the table while preserving existing cell geometry."""
from aides_p5_tableaux import project, table, td, tab, button, geometry
import pytest


def test_insertion_ligne_agrandit_sans_comprimer(workspace):
    page = workspace(project(), serveur=True)
    td(page, "r2", "c1").click()
    before, size = table(page), geometry(page)
    tab(page, "Disposition")
    button(page, "Insérer une ligne en dessous").click()
    after, grown = table(page), geometry(page)
    assert after["layout"]["height"] > before["layout"]["height"]
    assert abs(grown["height"] - size["height"] - size["rows"][2]) < 1.5
    assert all(abs(grown["rows"][j] - size["rows"][i]) < 1.5 for i, j in [(0, 0), (1, 1), (2, 3)])
    assert after["bindings"] == before["bindings"]


@pytest.mark.parametrize("axis", ["row","column"])
@pytest.mark.parametrize("position", [0,1,3])
@pytest.mark.parametrize("zoom", [100,150,200])
def test_debut_milieu_fin_dimensions_valeurs_historique(workspace, axis, position, zoom):
    page=workspace(project(x=.3,y=.3,width=.3,height=.18),serveur=True)
    page.locator("select[aria-label='Niveau de zoom de la slide']").select_option(label=f"{zoom} %")
    row="r"+str(min(position+1,3)) if axis=="row" else "r1"
    col="c"+str(min(position+1,3)) if axis=="column" else "c1"
    td(page,row,col).click()
    before,size=table(page),geometry(page)
    tab(page,"Disposition")
    label=("Insérer une ligne en dessous" if position==3 else "Insérer une ligne au-dessus") if axis=="row" else ("Insérer une colonne à droite" if position==3 else "Insérer une colonne à gauche")
    button(page,label).click()
    after,grown=table(page),geometry(page)
    field,measure,dimension=("rows","rows","height") if axis=="row" else ("columns","cols","width")
    assert len(after["content"][field])==4
    assert abs(grown[dimension]-size[dimension]-size[measure][min(position,2)])<1.5
    for i in range(3):
        assert abs(grown[measure][i if i<position else i+1]-size[measure][i])<1.1
    assert after["layout"]["x"]==before["layout"]["x"] and after["layout"]["y"]==before["layout"]["y"]
    assert after["bindings"]==before["bindings"]
    for old in before["content"]["rows"]:
        new=next(r for r in after["content"]["rows"] if r["rowKey"]==old["rowKey"])
        for c,cell in old["cells"].items():
            assert new["cells"][c]==cell
    page.keyboard.press("Control+z")
    assert table(page)==before
    page.keyboard.press("Control+y")
    assert table(page)==after
    page.keyboard.press("Control+s")
    page.wait_for_function("()=>__envois.length===1")
    saved=page.evaluate("()=>__envois[0]")
    page.reload()
    page.evaluate("p=>monter(p,true)",saved)
    assert table(page)==after
    assert all(abs(a-b)<1 for a,b in zip(geometry(page)[measure],grown[measure]))


@pytest.mark.parametrize("axis",["row","column"])
def test_insertions_repetees_fusion_styles_et_redimensionnement_manuel(workspace,axis):
    p=project(x=.05,y=.05,width=.45,height=.35)
    t=p["slides"][0]["elements"][0]
    t["content"]["merges"]=[{"rowKey":"r2","columnKey":"c1","rowSpan":2,"colSpan":2}]
    for r,c in [(1,"c2"),(2,"c1"),(2,"c2")]:
        t["content"]["rows"][r]["cells"][c]={"value":"","bindingId":None}
    t["style"]["rowStyles"]={"r1":{"heightPt":60,"background":"#112233"}}
    t["style"]["columnStyles"]["c1"]["widthRatio"]=.2
    t["style"]["columnStyles"]["c2"]["widthRatio"]=.3
    t["style"]["columnStyles"]["c3"]["widthRatio"]=.5
    t["style"]["cellStyles"]={"r2":{"c1":{"bold":True,"background":"#FFEEDD","borders":{"bottom":{"widthPt":3,"dash":"dashed","color":"#E4007C"}}}}}
    page=workspace(p,serveur=True)
    start=table(page)
    td(page,"r2","c1").click()
    tab(page,"Disposition")
    for _ in range(2):
        old,size=table(page),geometry(page)
        button(page,"Insérer une ligne en dessous" if axis=="row" else "Insérer une colonne à droite").click()
        new,grown=table(page),geometry(page)
        oldkeys=[r["rowKey"] for r in old["content"]["rows"]] if axis=="row" else [c["columnKey"] for c in old["content"]["columns"]]
        newkeys=[r["rowKey"] for r in new["content"]["rows"]] if axis=="row" else [c["columnKey"] for c in new["content"]["columns"]]
        measure="rows" if axis=="row" else "cols"
        for i,key in enumerate(oldkeys):
            assert abs(size[measure][i]-grown[measure][newkeys.index(key)])<1.2
        assert new["style"]["cellStyles"]["r2"]["c1"]==start["style"]["cellStyles"]["r2"]["c1"]
        assert new["bindings"]==start["bindings"]
        validation=page.evaluate("()=>DeckMaker.utils.validateProject(__ws.getProject())")
        assert validation["ok"],validation
    merge=table(page)["content"]["merges"][0]
    assert merge["rowSpan" if axis=="row" else "colSpan"]==4
    for _ in range(2):
        page.keyboard.press("Control+z")
    assert table(page)==start


@pytest.mark.parametrize("axis,layout",[("row",{"y":.7,"height":.3}),("column",{"x":.6,"width":.4}), ("row",{"x":.3,"y":.5,"width":.5,"height":.3,"rotation":45})])
def test_limite_slide_refus_explicite_non_destructif(workspace,axis,layout):
    page=workspace(project(**layout))
    before=table(page)
    result=page.evaluate("axis=>{const e=__ws.getProject().slides[0].elements[0];return DeckMaker.workspace.tableStructure.insert(e,axis,1)}",axis)
    assert not result["ok"] and "limites de la slide" in result["message"]
    assert table(page)==before
    td(page,"r1","c1").click()
    tab(page,"Disposition")
    action=button(page,"Insérer une ligne en dessous" if axis=="row" else "Insérer une colonne à droite")
    assert action.is_disabled()
    assert "limites de la slide" in action.get_attribute("title")
    assert table(page)==before


@pytest.mark.parametrize("axis",["row","column"])
def test_format_portrait_et_rotation_dimensions_en_points(workspace,axis):
    p=project(x=.3,y=.2,width=.25,height=.2,rotation=20)
    p["slideSize"]={"aspectRatio":None,"widthPt":540,"heightPt":960}
    page=workspace(p,serveur=True)
    td(page,"r1","c1").click()
    before=table(page)
    metric="height" if axis=="row" else "width"
    query="tbody tr" if axis=="row" else "col"
    def sizes():
        return page.locator(".dm-workspace-slide [data-dm-element-id='batch2-table']").evaluate("""(n,[query,metric])=>{const scale=n.closest('.dm-workspace-slide').getBoundingClientRect().width/540;return [...n.querySelectorAll(query)].map(x=>parseFloat(getComputedStyle(x)[metric])/scale)}""",[query,metric])
    old=sizes()
    tab(page,"Disposition")
    button(page,"Insérer une ligne en dessous" if axis=="row" else "Insérer une colonne à droite").click()
    after=table(page)
    assert after["layout"]["rotation"]==20
    assert abs((after["layout"][metric]-before["layout"][metric])*(960 if axis=="row" else 540)-old[1])<.1
    assert all(abs(sizes()[j]-old[i])<1 for i,j in [(0,0),(1,2),(2,3)])
    assert after["bindings"]==before["bindings"]
