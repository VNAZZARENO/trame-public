"""P11-31 — format « Points de base » dans le menu Axes (Y et Y secondaire), données synthétiques, Workspace réel."""
from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, save, trame  # noqa: F401
from test_p11_26_ruban_series import V159, onglet

LIRE = "id => fetch('api/projets/'+id).then(r=>r.json())"


def graphique_axes(proj):
    return proj["slides"][0]["elements"][1]


def valeurs(g):
    return [[p["y"] for p in s["cachedPoints"]] for s in g["content"]["series"]]


def test_p11_31_bps_axes_y_et_y2(app):
    page, pid = app()
    page.evaluate(V159, pid)
    page.reload()
    page.wait_for_selector("[data-dm-element-id=ch-y2]")
    avant = graphique_axes(page.evaluate(LIRE, pid))
    page.locator("[data-dm-element-id=ch-y2]").click()
    onglet(page)
    page.get_by_role("button", name="Axes", exact=True).click()
    page.locator("[data-dm-ax-tab=y]").click()
    options = page.locator("#dm-ax-y-format-kind option").all_text_contents()
    assert options == ["Nombre", "Pourcentage", "Points de base", "Devise"]
    page.locator("#dm-ax-y-format-kind").select_option("bps")
    page.locator("#dm-ax-y-format-decimals").select_option("0")
    page.locator("[data-dm-ax-tab=y2]").click()
    assert page.locator("#dm-ax-y2-format-kind option").all_text_contents() == options
    page.locator("#dm-ax-y2-format-kind").select_option("bps")
    expect(page.locator("[data-dm-element-id=ch-y2]")).to_contain_text("pb")
    page.screenshot(path="docs/verification/_v161/axes-bps.png")
    page.keyboard.press("Escape")
    page.keyboard.press("Control+s")
    page.wait_for_timeout(300)
    g = graphique_axes(page.evaluate(LIRE, pid))
    assert g["style"]["axisY"]["format"]["kind"] == "bps" and g["style"]["axisY"]["format"]["decimals"] == 0
    assert g["style"]["axisY2"]["format"]["kind"] == "bps"
    assert valeurs(g) == valeurs(avant) and g["content"]["series"] == avant["content"]["series"]   # valeurs brutes et liaisons intactes
    # Undo / Redo (Y2 puis Y)
    page.locator("[data-dm-element-id=ch-y2]").click()
    page.keyboard.press("Control+z")
    page.keyboard.press("Control+s")
    page.wait_for_timeout(300)
    assert graphique_axes(page.evaluate(LIRE, pid))["style"]["axisY2"]["format"]["kind"] != "bps"
    page.keyboard.press("Control+y")
    page.keyboard.press("Control+s")
    page.wait_for_timeout(300)
    # F5
    page.reload()
    page.wait_for_selector("[data-dm-element-id=ch-y2]")
    expect(page.locator("[data-dm-element-id=ch-y2]")).to_contain_text("pb")
    g = graphique_axes(page.evaluate(LIRE, pid))
    assert g["style"]["axisY"]["format"]["kind"] == "bps" and g["style"]["axisY2"]["format"]["kind"] == "bps"
    assert valeurs(g) == valeurs(avant)
