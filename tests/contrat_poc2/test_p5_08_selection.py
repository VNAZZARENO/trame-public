"""P5-08: every selected cell, including the active anchor, has a visible overlay."""
from aides_p5_tableaux import project, table, td
import pytest


@pytest.mark.parametrize("background", ["#FFFFFF", "#E4007C", "#112233"])
def test_trois_cellules_y_compris_active_ont_un_voile(workspace, background):
    p = project(x=.3,y=.3,width=.3,height=.2)
    p["slides"][0]["elements"][0]["style"]["bodyBackground"] = background
    page = workspace(p)
    before = table(page)
    td(page, "r2", "c1").click()
    td(page, "r2", "c3").click(modifiers=["Shift"])
    selected = page.locator(".dm-workspace-slide .dm-workspace-cell--selected")
    assert selected.count() == 3
    looks = selected.evaluate_all("ns=>ns.map(n=>({active:n.classList.contains('dm-workspace-cell--active'),bg:getComputedStyle(n,'::after').backgroundColor}))")
    assert sum(x["active"] for x in looks) == 1
    assert all(x["bg"] != "rgba(0, 0, 0, 0)" for x in looks), looks
    assert table(page) == before

    def selected():
        return set(page.locator(".dm-workspace-slide .dm-workspace-cell--selected").evaluate_all("ns=>ns.map(n=>n.dataset.dmRow+'|'+n.dataset.dmCol)"))

    td(page, "r1", "c1").click()
    assert selected() == {"r1|c1"}
    td(page, "r3", "c3").click(modifiers=["Control"])
    assert selected() == {"r1|c1", "r3|c3"}
    td(page, "r1", "c1").click()
    a,b=td(page,"r1","c1").bounding_box(),td(page,"r1","c3").bounding_box()
    page.mouse.move(a["x"]+a["width"]/2,a["y"]+a["height"]/2)
    page.mouse.down()
    page.mouse.move(b["x"]+b["width"]/2,b["y"]+b["height"]/2,steps=6)
    page.mouse.up()
    assert selected() == {"r1|c1", "r1|c2", "r1|c3"}
    page.keyboard.press("ArrowDown")
    assert selected() == {"r2|c1"}
    page.keyboard.press("Shift+ArrowRight")
    assert selected() == {"r2|c1", "r2|c2"}
    page.keyboard.press("Tab")
    assert selected() == {"r2|c2"}
    for zoom in (150,200,100):
        page.locator("select[aria-label='Niveau de zoom de la slide']").select_option(label=f"{zoom} %")
        assert selected() == {"r2|c2"}
        assert td(page,"r2","c2").evaluate("n=>getComputedStyle(n,'::after').backgroundColor") != "rgba(0, 0, 0, 0)"
    assert table(page) == before
    assert page.locator(".dm-workspace-slide th").count() == 0


def test_fusion_selection_origine_et_navigation_sans_mutation(workspace):
    p = project()
    p["slides"][0]["elements"][0]["content"]["merges"] = [{"rowKey":"r2","columnKey":"c1","rowSpan":1,"colSpan":2}]
    page = workspace(p)
    before = page.evaluate("()=>__ws.getProject()")
    td(page,"r2","c1").click()
    assert page.locator(".dm-workspace-cell--selected").count() == 1
    assert td(page,"r2","c1").get_attribute("colspan") == "2"
    page.keyboard.press("ArrowRight")
    assert "dm-workspace-cell--selected" in td(page,"r2","c3").get_attribute("class")
    page.keyboard.press("Control+a")
    assert page.locator(".dm-workspace-slide .dm-workspace-cell--selected").count() == 8
    assert page.evaluate("()=>__ws.getProject()") == before
