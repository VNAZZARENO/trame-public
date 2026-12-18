"""Recette Workspace P12-13 sur serveur de test isolé."""
import os
from pathlib import Path

from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur


SCENE = """[(() => {
    const e = U.createElement('chart');
    e.elementId = 'p12-13-chart';
    const binding = {...e.bindings[0], bindingId: U.createId('binding'), label:'Série 2'};
    e.bindings.push(binding);
    e.content.series.push({...e.content.series[0], seriesKey:'s2', label:'Série 2', bindingId:binding.bindingId});
    e.style.seriesStyles.s2 = {...e.style.seriesStyles.s1, color:'#028282'};
    e.content.series.forEach((s, i) => {
      s.cachedPoints = (i ? [4, -4, 0, 3] : [-4, 4, 10, -5]).map((y, j) => ({x: '2026-01-0' + (j + 2), y}));
    });
    e.style.seriesStyles.s1.lineOpacity = .21;
    e.style.axisX.timeScale = 'time';
    return e;
})()]"""


def test_zones_ruban_edition_historique_reload(ws):
    page, pid = ws([], ajouts=SCENE)
    graph = page.locator(".dm-workspace-slide [data-dm-element-id='p12-13-chart']")
    shape = graph.locator("svg.dm-workspace-chart")
    bouton = page.locator('button.dm-workspace-rbtn[aria-label="Remplissage"]')
    menu = page.get_by_role("dialog", name="Zones de remplissage")
    zones = shape.locator("[data-dm-fill-zone]")

    def lecture():
        return next(e for e in serveur(page, pid)["slides"][0]["elements"] if e["elementId"] == "p12-13-chart")

    avant = lecture()
    graph.click(position={"x": 4, "y": 4})
    bouton.click()
    expect(menu).to_be_visible()
    page.wait_for_function("""() => {
        const button = document.querySelector('[aria-label="Remplissage"][aria-expanded="true"]');
        const menu = document.querySelector('.dm-workspace-menu--fill-zones:not([inert])');
        return button && menu && Math.abs(menu.getBoundingClientRect().top - button.getBoundingClientRect().bottom - 4) <= 2;
    }""")
    menu.get_by_role("button", name="Ajouter").click()
    expect(zones).to_have_count(1)
    menu.get_by_role("button", name="Ajouter").click()
    menu.get_by_label("Type de remplissage").select_option("between")
    expect(zones).to_have_count(2)
    if os.environ.get("TRAME_P12_13_PREUVES"):
        preuves = Path(os.environ["TRAME_P12_13_PREUVES"])
        for theme in ("light", "dark"):
            page.evaluate("theme => document.documentElement.dataset.theme = theme", theme)
            page.screenshot(path=str(preuves / f"workspace-{theme}.png"), animations="disabled")
        page.evaluate("document.documentElement.dataset.theme = 'light'")
    menu.get_by_role("button", name="Couleur", exact=True).click()
    palette = page.get_by_role("dialog", name="Couleur de la zone")
    palette.get_by_role("button", name="Autres couleurs…").click()
    palette.get_by_label("Couleur de la zone : code HEX").fill("#A000FF")
    palette.get_by_role("button", name="Appliquer").click()
    expect(zones.nth(1)).to_have_attribute("fill", "#A000FF")
    champ = menu.get_by_role("spinbutton", name="Opacité en pourcentage")
    champ.fill("74")
    expect(menu.get_by_role("slider", name="Opacité")).to_have_value("74")
    champ.press("Tab")
    expect(zones.nth(1)).to_have_attribute("fill-opacity", "0.74")
    expect(shape.locator('path[data-chart-key="s1"][stroke-opacity]')).to_have_attribute("stroke-opacity", "0.21")
    if not menu.is_visible():
        bouton.click()
        expect(menu).to_be_visible()
    menu.get_by_role("button", name="Désactiver la zone 2").click()
    expect(zones).to_have_count(1)
    page.keyboard.press("Escape")
    page.locator("[data-ref=btnUndo]").click()
    expect(zones).to_have_count(2)
    page.locator("[data-ref=btnRedo]").click()
    expect(zones).to_have_count(1)
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url) as reply:
        page.keyboard.press("Control+s")
    assert reply.value.ok, reply.value.text()
    apres = lecture()
    assert apres["content"] == avant["content"]
    assert apres["bindings"] == avant["bindings"]
    assert len(apres["style"]["fillZones"]) == 2
    assert apres["style"]["fillZones"][1]["enabled"] is False
    page.reload()
    expect(zones).to_have_count(1)
