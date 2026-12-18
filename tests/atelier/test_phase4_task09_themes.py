"""TASK 09 : un scénario ciblé sur API réelle et comparaison exacte des données/styles protégés."""
import copy

from banc_final_phase4 import final_scene  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, td
from test_tableaux_excel import onglet
from test_personnalisation import annuler
from test_bordures_visibles_task07 import zoom
from trame import projets


def test_theme_corps_styles_manuels_et_persistance(final_scene):
    scene, page = final_scene, final_scene.page
    e = elements_de_test()[0]
    e["layout"].update(x=.04, y=.1, width=.7, height=.35)
    e["style"].update(rowStyles={"r3": {"background": "#DDEEAA"}},
        headerCellStyles={"c1": {"background": "#CC9017"}},
        cellStyles={"r1": {"c1": {"background": "#EEEEEE", "borders": {"left": {"widthPt": 2, "dash": "dashed", "color": "#96174B"}}}},
                    "r2": {"c2": {"format": {"kind": "percent", "decimals": 1, "currency": None}}}})
    e["content"]["merges"] = [{"rowKey": "r3", "columnKey": "c2", "rowSpan": 1, "colSpan": 2}]
    bid = e["content"]["rows"][2]["cells"]["c3"]["bindingId"]
    e["bindings"] = [b for b in e["bindings"] if b["bindingId"] != bid]
    e["content"]["rows"][2]["cells"]["c3"]["bindingId"] = None
    pid = scene.create([e]); before = scene.element(pid)

    def theme(name):
        td(page, "r1", "c1").click()
        onglet(page, "Accueil")
        page.locator(".dm-workspace-ribbon").get_by_role("button", name="Thèmes", exact=True).click()
        page.locator(f".dm-themegallery [data-dm-tg-base][title='{name}']").click()   # P10-21 : le bouton Thèmes ouvre la galerie ; thème de base = puce
        scene.save()
        return scene.element(pid)

    marine = theme("Marine")
    after = theme("Ardoise")
    assert after["content"] == before["content"] and after["bindings"] == before["bindings"]
    expected = copy.deepcopy(before["style"])
    expected.update(bodyBackground="#344054", bodyColor="#FFFFFF", showHeader=False, zebra=False)
    assert after["style"] == expected
    assert td(page, "r1", "c1").evaluate("n=>getComputedStyle(n).backgroundColor") == "rgb(238, 238, 238)"
    assert td(page, "r2", "c3").evaluate("n=>getComputedStyle(n).backgroundColor") == "rgb(52, 64, 84)"
    assert td(page, "r3", "c2").evaluate("n=>getComputedStyle(n).backgroundColor") == "rgb(221, 238, 170)"
    assert "1,1" in td(page, "r2", "c2").inner_text()
    scene.capture("task09_theme_corps")
    annuler(page); scene.save(); assert scene.element(pid) == marine
    annuler(page, "Control+y"); scene.save(); assert scene.element(pid) == after
    for scale in [.75, 1.5]:
        zoom(page, scale); scene.capture("task09_zoom_" + str(scale))
    page.keyboard.press("Control+s"); page.keyboard.press("Control+s")
    page.reload(); td(page, "r1", "c1").wait_for(); assert scene.element(pid) == after
    # Parité des nouveaux champs facultatifs, sans toucher aux fixtures communes.
    p = scene.project(pid)
    for value in [None, "#FFFFFF", {}, 12, "red"]:
        candidate = copy.deepcopy(p)
        candidate["slides"][0]["elements"][0]["style"]["bodyBackground"] = value
        js = page.evaluate("p=>DeckMaker.utils.validateProject(p).ok", candidate)
        py = not projets.erreurs(candidate)
        assert js == py == (value is None or value == "#FFFFFF")
