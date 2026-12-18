"""P5-03..06: synthetic legacy tables, real API, history and reload."""
import copy

from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import CREER, elements_de_test, el_serveur, td
from test_personnalisation import annuler
from test_tableaux_dimensions_bordures import enregistrer


def test_migration_visible_cachee_styles_fusion_historique_f5(navigateur, trame):
    context = navigateur.new_context(viewport={"width": 1440, "height": 950})
    context.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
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
        hidden = copy.deepcopy(visible)
        hidden["elementId"] = "el-hidden"
        hidden["layout"]["x"] = .55
        hidden["style"]["showHeader"] = False
        for b in hidden["bindings"]:
            b["bindingId"] += "-hidden"
        for r in hidden["content"]["rows"]:
            for c in r["cells"].values():
                if c["bindingId"]:
                    c["bindingId"] += "-hidden"
        pid = page.evaluate(CREER, [visible, hidden])
        page.goto(trame + "/projets/" + pid)
        td(page, "r0", "c1").wait_for()
        before = el_serveur(page, pid, "el-tab")
        concealed = el_serveur(page, pid, "el-hidden")
        assert before["bindings"] == visible["bindings"]
        assert before["content"]["rows"][1:] == visible["content"]["rows"]
        assert before["content"]["merges"] == visible["content"]["merges"]
        assert page.locator(".dm-workspace-slide thead").count() == 0
        assert page.locator("[data-dm-element-id='el-hidden'] td[data-dm-row='r0']").count() == 0
        assert concealed["content"] == hidden["content"]
        assert td(page, "r2", "c1").evaluate("n=>getComputedStyle(n).backgroundColor") == "rgb(255, 204, 0)"
        td(page, "r0", "c1").dblclick()
        page.keyboard.press("Control+a")
        page.keyboard.type("Titre normal")
        page.keyboard.press("Enter")
        enregistrer(page)
        after = el_serveur(page, pid, "el-tab")
        expected = copy.deepcopy(before)
        expected["content"]["rows"][0]["cells"]["c1"]["value"] = "Titre normal"
        assert after == expected
        annuler(page)
        enregistrer(page)
        assert el_serveur(page, pid, "el-tab") == before
        annuler(page, "Control+y")
        enregistrer(page)
        page.reload()
        td(page, "r0", "c1").wait_for()
        assert td(page, "r0", "c1").inner_text() == "Titre normal"
        assert el_serveur(page, pid, "el-tab") == after
        assert el_serveur(page, pid, "el-hidden") == concealed
    finally:
        context.close()
    assert not errors
