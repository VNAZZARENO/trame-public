"""Batch 2: real TRAME UI, isolated synthetic server and DataLoader only."""
import pytest
from test_phase5_sidebar_donnees import (trame, ouvrir, sidebar, cellule, axe,
    ouvrir_sidebar_clic_droit, tableau, enregistrer_et_lire, relier_et_choisir,
    valider, attendre_resultats, valeurs_slide)  # noqa: F401
from test_panneau_donnees import element


def selection_slide(page, eid):
    return set(element(page,eid).locator("td.dm-workspace-cell--selected").evaluate_all("ns=>ns.map(n=>n.dataset.dmRow+'|'+n.dataset.dmCol)"))


def selection_sidebar(page):
    return set(sidebar(page).locator(".dm-tdp-cell.is-selected").evaluate_all("ns=>ns.map(n=>n.dataset.cell)"))


def cell_slide(page,eid,row,col):
    return element(page,eid).locator(f"td[data-dm-row='{row}'][data-dm-col='{col}']")


@pytest.mark.parametrize("migrated", [False,True])
def test_p508_slide_sidebar_synchronisees_sans_mutation(ouvrir, migrated):
    page,pid,ids=ouvrir([{"nom":"Selection","lignes":3,"colonnes":3,"entete":migrated}])
    eid=ids[0]
    before=page.evaluate("id=>fetch('api/projets/'+id).then(r=>r.json())",pid)
    ouvrir_sidebar_clic_droit(page,eid)
    first="r0" if migrated else "r1"
    cell_slide(page,eid,first,"c1").click()
    cell_slide(page,eid,first,"c3").click(modifiers=["Shift"])
    expected={first+"|c"+str(c) for c in (1,2,3)}
    assert selection_slide(page,eid) == selection_sidebar(page) == expected
    # Dragging in the slide must update the miniature too (previously stale).
    a,b=cell_slide(page,eid,"r2","c1").bounding_box(),cell_slide(page,eid,"r2","c3").bounding_box()
    page.mouse.move(a["x"]+a["width"]/2,a["y"]+a["height"]/2)
    page.mouse.down()
    page.mouse.move(b["x"]+b["width"]/2,b["y"]+b["height"]/2,steps=8)
    page.mouse.up()
    assert selection_slide(page,eid) == selection_sidebar(page) == {"r2|c1","r2|c2","r2|c3"}
    cellule(page,"L1C1").click()
    cellule(page,"L1C3").click(modifiers=["Shift"])
    assert selection_slide(page,eid) == selection_sidebar(page) == expected
    axe(page,"col",1).click()
    assert selection_slide(page,eid) == selection_sidebar(page) == {r["rowKey"]+"|c2" for r in tableau(before,eid)["content"]["rows"]}
    axe(page,"row",0).click()
    assert selection_slide(page,eid) == selection_sidebar(page) == expected
    assert element(page,eid).locator("th").count() == 0
    assert sidebar(page).locator(".dm-tdp-cell--head").count() == 0
    looks=element(page,eid).locator(".dm-workspace-cell--selected").evaluate_all("ns=>ns.map(n=>({text:n.textContent,bg:getComputedStyle(n,'::after').backgroundColor}))")
    assert len(looks)==3 and all(n["bg"]!="rgba(0, 0, 0, 0)" for n in looks)
    after=page.evaluate("id=>fetch('api/projets/'+id).then(r=>r.json())",pid)
    assert after == before


def dimensions(page,eid):
    return element(page,eid).evaluate("""n=>{const scale=n.closest('.dm-workspace-slide').getBoundingClientRect().width/960;
      return {rows:[...n.querySelectorAll('tbody tr')].map(r=>parseFloat(getComputedStyle(r).height)/scale),
        cols:[...n.querySelectorAll('col')].map(c=>parseFloat(getComputedStyle(c).width)/scale)};}""")


def ribbon(page,name):
    return page.locator(".dm-workspace-ribbon").get_by_role("button",name=name,exact=True)


@pytest.mark.parametrize("migrated",[False,True])
def test_p509_geometrie_liaison_suppression_sidebar_et_f5(ouvrir,migrated):
    page,pid,ids=ouvrir([{"nom":"Dimensions","lignes":3,"colonnes":3,"entete":migrated}])
    eid=ids[0]
    ouvrir_sidebar_clic_droit(page,eid)
    cellule(page,"L1C2").click()
    relier_et_choisir(page,"ZZF01 XX")
    if migrated:
        sidebar(page).locator("[data-input=confirm-text]").check()
    valider(page)
    before=tableau(enregistrer_et_lire(page,pid),eid)
    ouvrir_sidebar_clic_droit(page,eid)
    cell_slide(page,eid,"r2","c1").click()
    size=dimensions(page,eid)
    page.locator(".dm-workspace-ribbon").get_by_role("tab",name="Disposition",exact=True).click()
    ribbon(page,"Insérer une ligne en dessous").click()
    ribbon(page,"Insérer une colonne à droite").click()
    assert sidebar(page).locator(".dm-tdp-axis[data-axis=row]").count()==len(before["content"]["rows"])+1
    assert sidebar(page).locator(".dm-tdp-axis[data-axis=col]").count()==4
    assert selection_slide(page,eid)==selection_sidebar(page)
    grown=tableau(enregistrer_et_lire(page,pid),eid)
    assert grown["bindings"]==before["bindings"]
    shown=dimensions(page,eid)
    for axis,key,field in [("rows","rowKey","rows"),("cols","columnKey","columns")]:
        keys=[x[key] for x in grown["content"][field]]
        for i,item in enumerate(before["content"][field]):
            assert abs(size[axis][i]-shown[axis][keys.index(item[key])])<1.2
    newrow=next(r["rowKey"] for r in grown["content"]["rows"] if r["rowKey"] not in {x["rowKey"] for x in before["content"]["rows"]})
    cell_slide(page,eid,newrow,"c1").click()
    page.locator(".dm-workspace-ribbon").get_by_role("tab",name="Disposition",exact=True).click()
    ribbon(page,"Supprimer la ligne").click()
    deleted=tableau(enregistrer_et_lire(page,pid),eid)
    assert deleted["bindings"]==before["bindings"]
    for old in before["content"]["rows"]:
        new=next(r for r in deleted["content"]["rows"] if r["rowKey"]==old["rowKey"])
        for col,cell in old["cells"].items():
            assert new["cells"][col]==cell
    for _ in range(3):
        page.locator("[data-ref=btnUndo]").click()
    restored=tableau(enregistrer_et_lire(page,pid),eid)
    assert restored==before
    for _ in range(3):
        page.locator("[data-ref=btnRedo]").click()
    assert tableau(enregistrer_et_lire(page,pid),eid)==deleted
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] td")
    assert tableau(enregistrer_et_lire(page,pid),eid)==deleted


def test_cohabitation_batch2_bordures_selection_dimensions_liaison_dates(ouvrir):
    page,pid,ids=ouvrir([{"nom":"Cohabitation","lignes":3,"colonnes":3}])
    eid=ids[0]
    base=tableau(page.evaluate("id=>fetch('api/projets/'+id).then(r=>r.json())",pid),eid)
    assert base["style"]["showHeader"] is False
    assert base["style"]["borderColor"]=="#000000" and base["style"]["bodyBackground"]=="#FFFFFF"
    cell_slide(page,eid,"r1","c1").click()
    cell_slide(page,eid,"r1","c3").click(modifiers=["Shift"])
    page.locator(".dm-workspace-ribbon").get_by_role("tab",name="Accueil",exact=True).click()
    ribbon(page,"Bordures").click()
    page.get_by_role("menuitem",name="Toutes les bordures",exact=True).click()
    ribbon(page,"Style des bordures").click()
    page.get_by_role("menuitem",name="Épaisseur : 3 pt",exact=True).click()
    assert selection_slide(page,eid)=={"r1|c1","r1|c2","r1|c3"}
    assert all(c!="rgba(0, 0, 0, 0)" for c in element(page,eid).locator(".dm-workspace-cell--selected").evaluate_all("ns=>ns.map(n=>getComputedStyle(n,'::after').backgroundColor)"))
    page.locator(".dm-workspace-ribbon").get_by_role("tab",name="Disposition",exact=True).click()
    ribbon(page,"Insérer une ligne en dessous").click()
    ribbon(page,"Insérer une colonne à droite").click()
    ouvrir_sidebar_clic_droit(page,eid)
    assert sidebar(page).locator(".dm-tdp-axis[data-axis=row]").count()==4
    assert sidebar(page).locator(".dm-tdp-axis[data-axis=col]").count()==4
    assert selection_slide(page,eid)==selection_sidebar(page)
    cellule(page,"L1C1").click()
    before=tableau(enregistrer_et_lire(page,pid),eid)
    ouvrir_sidebar_clic_droit(page,eid)
    cellule(page,"L1C1").click()
    relier_et_choisir(page,"ZZF02 XX")
    attendre_resultats(page)
    initial=valeurs_slide(page,eid)
    sidebar(page).locator("[data-act=preview]").click()
    page.wait_for_selector(".dm-workspace-cell--apercu")
    sidebar(page).locator("[data-preset='1m']").click()
    attendre_resultats(page)
    sidebar(page).locator("[data-act=preview]").click()
    page.wait_for_function("()=>!document.querySelector('.dm-workspace-cell--apercu')")
    assert valeurs_slide(page,eid)==initial
    valider(page)
    after=tableau(enregistrer_et_lire(page,pid),eid)
    binding=next(b for b in after["bindings"] if b["bindingId"]==after["content"]["rows"][0]["cells"]["c1"]["bindingId"])
    assert binding["dateRule"]=={"kind":"offset","n":1,"unit":"months"}
    assert binding["observation"]=={"requested":"2026-07-31","observed":"2026-07-31"}
    assert after["content"]["rows"][0]["cells"]["c1"]["value"]==207.31
    assert after["style"]==before["style"] and after["layout"]==before["layout"]
    page.locator("[data-ref=btnUndo]").click()
    assert tableau(enregistrer_et_lire(page,pid),eid)==before
    page.locator("[data-ref=btnRedo]").click()
    assert tableau(enregistrer_et_lire(page,pid),eid)==after
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] td")
    assert tableau(enregistrer_et_lire(page,pid),eid)==after
    ouvrir_sidebar_clic_droit(page,eid)
    assert sidebar(page).locator(".dm-tdp-cell.is-linked").count()==1
