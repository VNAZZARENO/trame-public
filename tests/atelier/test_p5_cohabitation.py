"""Local Phase 5 integration: migrated rows, temporal bindings, sidebar, history and persistence."""
import copy
import re
from trame_api import VERSION_STATIQUE

from playwright.sync_api import expect
from test_phase5_sidebar_donnees import (
    trame, sidebar, ouvrir_sidebar_clic_droit, cellule, relier, valider,
    enregistrer_et_lire, tableau,
)  # noqa: F401
from test_task07_avance import CREER, elements_de_test
from banc_final_phase4 import final_scene  # noqa: F401


def test_tableaux_migres_neutre_sidebar_dates_historique_f5(navigateur, trame):
    context = navigateur.new_context(viewport={"width": 1440, "height": 1000})
    context.add_init_script("localStorage.setItem('trame-nom',JSON.stringify('Test'))")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.goto(trame + "/donnees")
        page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        visible = elements_de_test()[0]
        visible["style"].update(zebra=True, cellStyles={"r2": {"c1": {"background": "#FFCC00"}}})
        visible["content"]["merges"] = [{"rowKey": "r3", "columnKey": "c1", "rowSpan": 1, "colSpan": 2}]
        drop = visible["content"]["rows"][2]["cells"]["c2"]["bindingId"]
        visible["bindings"] = [b for b in visible["bindings"] if b["bindingId"] != drop]
        visible["content"]["rows"][2]["cells"]["c2"]["bindingId"] = None
        linked = next(b for b in visible["bindings"] if b["bindingId"] == "b-r1-c2")
        linked.update(seriesId="fixture_fonds|ZZF01 XX|NAV", universeId="fixture_fonds", dateRule={"kind": "report"}, observation={"requested": "2026-08-31", "observed": "2026-08-31"})
        visible["content"]["rows"][0]["cells"]["c2"]["value"] = 108.31
        hidden = copy.deepcopy(visible)
        hidden["elementId"] = "el-hidden"
        hidden["layout"]["x"] = .55
        hidden["style"]["showHeader"] = False
        for b in hidden["bindings"]:
            b["bindingId"] += "-hidden"
            if b["seriesId"]:
                b["seriesId"] = "fixture_fonds|ZZF03 XX|NAV"
        for r in hidden["content"]["rows"]:
            for c in r["cells"].values():
                if c["bindingId"]:
                    c["bindingId"] += "-hidden"
        hidden["content"]["rows"][0]["cells"]["c2"]["value"] = 308.31
        create = CREER.replace("p.slides[0].elements = elements;", "p.reportingDate='2026-08-31'; p.slides[0].elements = elements; const t=DeckMaker.utils.createElement('table');t.elementId='neutral';t.layout={x:.05,y:.55,width:.4,height:.3,rotation:0};p.slides[0].elements.push(t);")
        pid = page.evaluate(create, [visible, hidden])
        page.goto(trame + "/projets/" + pid)
        page.wait_for_selector("[data-dm-element-id='el-tab'] td[data-dm-row='r0']")
        assert f'v={VERSION_STATIQUE}' in page.content()
        before = enregistrer_et_lire(page, pid)
        a, h, n = (tableau(before, eid) for eid in ("el-tab", "el-hidden", "neutral"))
        assert a["bindings"] == visible["bindings"] and h["bindings"] == hidden["bindings"]
        assert a["content"]["rows"][1:] == visible["content"]["rows"]
        assert h["content"] == hidden["content"]
        assert n["style"]["bodyBackground"] == "#FFFFFF" and n["style"]["bodyColor"] == n["style"]["borderColor"] == "#000000"
        for eid, count in [("neutral", 9), ("el-tab", 11), ("el-hidden", 8)]:
            ouvrir_sidebar_clic_droit(page, eid)
            keys = sidebar(page).locator("[data-cell]").evaluate_all("ns=>ns.map(n=>n.dataset.cell).sort()")
            rendered = page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] td").evaluate_all("ns=>ns.map(n=>n.dataset.dmRow+'|'+n.dataset.dmCol).sort()")
            assert len(keys) == count and keys == rendered
        assert "r0|c1" not in keys, "Historical hidden title stays hidden."
        ouvrir_sidebar_clic_droit(page, "el-tab")
        cellule(page, "L1C1").click()
        expect(page.locator(".dm-workspace-slide [data-dm-element-id='el-tab'] td[data-dm-row='r0'][data-dm-col='c1']")).to_have_class(re.compile('.*dm-workspace-cell--selected.*'))
        relier(page, "ZZF02 XX")
        expect(sidebar(page).locator("[data-act=apply]")).to_be_enabled()
        sidebar(page).locator("[data-input=confirm-text]").check()
        sidebar(page).locator("[data-act=preview]").click()
        target = page.locator(".dm-workspace-slide [data-dm-element-id='el-tab'] td[data-dm-row='r0'][data-dm-col='c1']")
        expect(target).not_to_have_text("Fonds")
        sidebar(page).locator("[data-act=preview]").click()
        expect(target).to_have_text("Fonds")
        valider(page)
        linked_project = enregistrer_et_lire(page, pid)
        assert tableau(linked_project, "el-tab")["content"]["rows"][0]["cells"]["c1"]["value"] == 208.31
        assert tableau(linked_project, "el-tab")["style"] == a["style"]
        page.locator("[data-ref=btnUndo]").click()
        assert enregistrer_et_lire(page, pid)["slides"] == before["slides"]
        page.locator("[data-ref=btnRedo]").click()
        assert enregistrer_et_lire(page, pid)["slides"] == linked_project["slides"]
        page.reload()
        page.wait_for_selector("[data-dm-element-id='el-tab']")
        assert enregistrer_et_lire(page, pid)["slides"] == linked_project["slides"]
        ouvrir_sidebar_clic_droit(page, "el-tab")
        cellule(page, "L2C2").click()
        sidebar(page).locator("[data-act=dates]").click()
        date = sidebar(page).locator("[data-input=report-date]")
        date.fill("2026-07-31")
        date.dispatch_event("change")
        expect(sidebar(page).locator("[data-act=apply]")).to_be_enabled()
        valider(page)
        after = enregistrer_et_lire(page, pid)
        assert after["reportingDate"] == "2026-07-31"
        assert tableau(after, "el-tab")["content"]["rows"][0]["cells"]["c1"]["value"] == 207.31
        assert tableau(after, "el-tab")["content"]["rows"][1]["cells"]["c2"]["value"] == 107.31
        assert tableau(after, "el-hidden")["content"]["rows"][0]["cells"]["c2"]["value"] == 307.31
        assert tableau(after, "neutral") == n
        assert tableau(after, "el-tab")["style"] == a["style"]
        assert tableau(after, "el-hidden")["style"] == h["style"]
        page.locator("[data-ref=btnUndo]").click()
        undone = enregistrer_et_lire(page, pid)
        assert undone["reportingDate"] == linked_project["reportingDate"] and undone["slides"] == linked_project["slides"]
        page.locator("[data-ref=btnRedo]").click()
        enregistrer_et_lire(page, pid)
        page.reload()
        page.wait_for_selector("[data-dm-element-id='el-tab']")
        assert enregistrer_et_lire(page, pid)["slides"] == after["slides"]
    finally:
        context.close()
    assert not errors


def test_retrait_theme_et_taille_facultative_styles_manuels(final_scene):
    scene, page = final_scene, final_scene.page
    e = elements_de_test()[0]
    e["style"]["cellStyles"] = {"r1": {"c1": {"background": "#FFCC00", "fontSizePt": 16, "fontFamily": "Georgia"}}}
    # P6-21 : la liaison de la fixture (fixture_taux|ZZTX10) n'existe pas dans le faux DataLoader de ce module ; le
    # vérificateur de statuts (Repérage ON) la lirait et le banc strict échouerait sur le 502. Même alignement que l. 30-32.
    linked = next(b for b in e["bindings"] if b["bindingId"] == "b-r1-c2")
    linked.update(seriesId="fixture_fonds|ZZF01 XX|NAV", universeId="fixture_fonds", dateRule={"kind": "report"}, observation={"requested": "2026-08-31", "observed": "2026-08-31"})
    e["content"]["rows"][0]["cells"]["c2"]["value"] = 108.31
    pid = scene.create([e])
    before = scene.element(pid)
    for label, bg, color in [("Marine", "#1D4274", "#FFFFFF"), ("Ardoise", "#344054", "#FFFFFF"), ("Aucun thème", "#FFFFFF", "#000000")]:
        page.locator(".dm-workspace-slide [data-dm-element-id='el-tab'] td[data-dm-row='r1'][data-dm-col='c1']").click()
        page.get_by_role("tab", name="Accueil", exact=True).click()
        page.locator(".dm-workspace-ribbon").get_by_role("button", name="Thèmes", exact=True).click()
        page.locator(f".dm-themegallery [data-dm-tg-base][title='{label}']").click()   # P10-21 : le bouton Thèmes ouvre la galerie ; thème de base = puce
        scene.save()
        after = scene.element(pid)
        expected = copy.deepcopy(before)
        expected["style"].update(bodyBackground=bg, bodyColor=color)
        assert after == expected
    # Optional theme size: exercise the same public operation used by the dialog.
    sized = page.evaluate("e=>DeckMaker.panels.customizeOps.applyTableTheme(e,{bodyBackground:'#FFFFFF',bodyColor:'#000000',fontSizePt:14})", after)
    assert sized["ok"]
    assert sized["value"]["fontSizePt"] == 14
    assert sized["value"]["cellStyles"] == after["style"]["cellStyles"]
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab']")
    assert scene.element(pid) == after
