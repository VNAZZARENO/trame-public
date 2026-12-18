"""P11-26 — personnalisation graphique dans le ruban, données synthétiques, Workspace réel."""
import pytest
from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, save, trame  # noqa: F401

PREPARER = """async (id) => {
  const U = DeckMaker.utils, O = DeckMaker.workspace.ops07;
  const p = await (await fetch('api/projets/' + id)).json();
  const ligne = U.createElement('chart');
  ligne.elementId = 'ch-ligne'; ligne.name = 'Colonnes';
  ligne.content.chartType = 'column';
  let plus = O.addSeries(ligne, { label: 'Benchmark' });
  if (!plus.ok) throw Error(plus.message);
  const combo = plus.replace;
  combo.elementId = 'ch-ligne'; combo.name = 'Courbes';
  combo.layout = { x: 0.04, y: 0.08, width: 0.42, height: 0.38, rotation: 0 };
  combo.content.series[1].label = 'Benchmark';
  const nuage = U.createElement('chart');
  O.newChart(nuage, 'scatter');
  nuage.elementId = 'ch-nuage'; nuage.name = 'Nuage';
  nuage.layout = { x: 0.54, y: 0.08, width: 0.42, height: 0.38, rotation: 0 };
  const anneau = U.createElement('chart');
  O.newChart(anneau, 'doughnut');
  anneau.elementId = 'ch-anneau'; anneau.name = 'Anneau';
  anneau.layout = { x: 0.28, y: 0.52, width: 0.42, height: 0.4, rotation: 0 };
  const avant = anneau.content.slices.map(s => ({ key: s.sliceKey, label: s.label, value: s.value }));
  p.slides = [p.slides[0]];
  p.slides[0].elements = [combo, nuage, anneau];
  p.slides[0].name = 'P11-26 synthetique';
  const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
  if (!r.ok) throw Error(await r.text());
  return avant;
}"""


def graphique(page):
    return page.locator(".dm-workspace-slide [data-dm-element-id]")


def onglet(page):
    page.get_by_role("tab", name="Création de graphique", exact=True).click()


def test_p11_26_series_reglages_axes_et_donnees(app):
    page, pid = app()
    parts = page.evaluate(PREPARER, pid)
    page.reload()
    page.wait_for_selector("[data-dm-element-id=ch-ligne]")
    expect(page.locator(".dm-workspace-ribbon").get_by_role("button", name="Personnaliser", exact=True)).to_have_count(0)
    page.locator("[data-dm-element-id=ch-ligne]").click()
    onglet(page)
    page.get_by_role("button", name="Modifier les séries", exact=True).click()
    menu = page.locator(".dm-workspace-menu--series")
    expect(menu).to_be_visible()
    menu.locator("#dm-series-pick").select_option("s2")
    expect(menu.locator("#dm-series-pick")).to_have_value("s2")
    menu.locator("#dm-series-type").select_option("line")
    menu.locator("#dm-series-axis").select_option("secondary")
    menu.locator("#dm-series-width").fill("4")
    menu.locator("#dm-series-width").dispatch_event("change")
    menu.locator("#dm-series-markers").check()
    menu.locator("#dm-series-done").click()
    page.keyboard.press("Control+s")
    page.wait_for_timeout(300)
    proj = page.evaluate("id => fetch('api/projets/'+id).then(r => r.json())", pid)
    st = proj["slides"][0]["elements"][0]["style"]
    assert st["seriesStyles"]["s2"]["chartType"] == "line"
    assert st["seriesStyles"]["s2"]["axis"] == "secondary"
    assert st["seriesStyles"]["s2"]["lineWidthPt"] == 4
    assert st["seriesStyles"]["s2"]["showMarkers"] is True
    assert st["axisY2"]["show"] is True
    assert st["seriesStyles"]["s1"].get("axis") != "secondary"
    page.locator("[data-dm-element-id=ch-ligne]").click()
    onglet(page)
    page.get_by_role("button", name="Axes", exact=True).click()
    y2 = page.locator("[data-dm-ax-tab=y2]")
    expect(y2).to_be_enabled()
    y2.click()
    page.locator("#dm-ax-y2-title").fill("Taux")
    page.locator("#dm-ax-y2-title").dispatch_event("change")
    expect(page.locator("[data-dm-ax-tab=y]")).to_be_visible()
    page.keyboard.press("Escape")
    page.locator("[data-dm-element-id=ch-nuage]").click()
    onglet(page)
    page.get_by_role("button", name="Modifier les séries", exact=True).click()
    nu = page.locator(".dm-workspace-menu--series")
    nu.locator("#dm-series-join").check()
    nu.locator("#dm-series-done").click()
    page.locator("[data-dm-element-id=ch-anneau]").click()
    onglet(page)
    expect(page.get_by_role("button", name="Modifier les séries", exact=True)).to_be_disabled()
    page.get_by_role("button", name="Réglages", exact=True).click()
    reg = page.locator(".dm-workspace-menu--series")
    reg.locator("#dm-pie-angle").fill("40")
    reg.locator("#dm-pie-angle").dispatch_event("change")
    reg.locator("#dm-pie-hole").fill("60")
    reg.locator("#dm-pie-hole").dispatch_event("change")
    reg.locator("#dm-pie-sort").select_option("desc")
    reg.locator("#dm-pie-done").click()
    page.keyboard.press("Control+z")
    page.keyboard.press("Control+y")
    page.keyboard.press("Control+s")
    page.wait_for_timeout(400)
    apres = page.evaluate("id => fetch('api/projets/'+id).then(r => r.json())", pid)
    els = {e["elementId"]: e for e in apres["slides"][0]["elements"]}
    assert els["ch-nuage"]["style"]["seriesStyles"]["s1"]["showLine"] is True
    assert els["ch-nuage"]["content"]["series"][0]["seriesKey"] == "s1"
    anneau = els["ch-anneau"]
    assert anneau["style"]["pie"]["startAngleDeg"] == 40
    assert abs(anneau["style"]["pie"]["holeRatio"] - 0.6) < 1e-6
    assert anneau["style"]["pie"]["sort"] == "desc"
    assert [(s["sliceKey"], s["label"], s["value"]) for s in anneau["content"]["slices"]] == [(x["key"], x["label"], x["value"]) for x in parts]
    assert els["ch-ligne"]["style"]["axisY2"]["title"] == "Taux"
    assert els["ch-ligne"]["style"]["axisY"].get("title") != "Taux"
    page.reload()
    page.wait_for_selector("[data-dm-element-id=ch-anneau]")
    relu = page.evaluate("id => fetch('api/projets/'+id).then(r => r.json())", pid)
    assert relu["slides"][0]["elements"][2]["style"]["pie"]["sort"] == "desc"
    page.locator("[data-dm-element-id=ch-ligne]").click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Données", exact=True).click()
    expect(page.locator(".dm-workspace-panel")).to_be_visible()
    expect(page.locator("#dm-workspace-ptab-customize")).to_be_hidden()
    expect(page.locator(".dm-panel-customize")).to_have_count(0)
    import os
    from pathlib import Path
    dossier = Path(os.environ.get("TRAME_V155_DIR", "docs/verification/_v155"))
    dossier.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(dossier / "donnees-conservee.png"), animations="disabled")
    page.keyboard.press("Escape")
    def menus(suffixe):
        page.locator("[data-dm-element-id=ch-ligne]").click()
        onglet(page)
        page.get_by_role("button", name="Modifier les séries", exact=True).click()
        page.screenshot(path=str(dossier / f"series-{suffixe}.png"), animations="disabled")
        page.keyboard.press("Escape")
        page.get_by_role("button", name="Axes", exact=True).click()
        page.locator("[data-dm-ax-tab=y2]").click()
        page.screenshot(path=str(dossier / f"axes-{suffixe}.png"), animations="disabled")
        page.keyboard.press("Escape")
        page.locator("[data-dm-element-id=ch-anneau]").click()
        onglet(page)
        page.get_by_role("button", name="Réglages", exact=True).click()
        page.screenshot(path=str(dossier / f"reglages-{suffixe}.png"), animations="disabled")
        page.keyboard.press("Escape")
    menus("clair")
    page.locator("[data-ref=btnTheme]").click()
    menus("sombre")
    projet = page.evaluate("id => fetch('api/projets/'+id).then(r => r.json())", pid)
    (dossier / "projet-synthetique.json").write_text(__import__("json").dumps(projet, ensure_ascii=False), encoding="utf-8")


POINTS = """async (id) => {
  const U = DeckMaker.utils, O = DeckMaker.workspace.ops07, p = await (await fetch('api/projets/'+id)).json();
  const dates = ['2026-01-31','2026-02-28','2026-03-31','2026-04-30'];
  const col = U.createElement('chart');
  col.content.chartType = 'column'; col.elementId = 'ch-combo'; col.name = 'Combiné';
  col.layout = { x: 0.04, y: 0.08, width: 0.9, height: 0.4, rotation: 0 };
  let plus = O.addSeries(col, { label: 'Fonds' });
  if (!plus.ok) throw Error(plus.message);
  const combo = plus.replace;
  combo.elementId = 'ch-combo'; combo.name = 'Combiné'; combo.layout = col.layout;
  combo.content.series[0].label = 'Fonds';
  combo.content.series[1].label = 'Fonds';
  combo.content.series.forEach((s, i) => { s.cachedPoints = dates.map((d, j) => ({ x: d, y: i ? [120, 180, 90, 210][j] : [10, 14, 11, 16][j] })); });
  const ring = U.createElement('chart');
  O.newChart(ring, 'doughnut');
  ring.elementId = 'ch-parts'; ring.name = 'Parts';
  ring.layout = { x: 0.05, y: 0.52, width: 0.4, height: 0.42, rotation: 0 };
  [[25,'#112233'],[40,'#445566'],[35,'#778899']].forEach((v, i) => { ring.content.slices[i].value = v[0]; ring.style.sliceStyles[ring.content.slices[i].sliceKey].color = v[1]; });
  const half = U.createElement('chart');
  O.newChart(half, 'halfDoughnut');
  half.elementId = 'ch-demi'; half.name = 'Demi';
  half.layout = { x: 0.52, y: 0.52, width: 0.42, height: 0.42, rotation: 0 };
  const line = U.createElement('chart');
  line.elementId = 'ch-trait'; line.name = 'Trait'; line.content.chartType = 'line';
  line.layout = { x: 0.04, y: 0.08, width: 0.4, height: 0.36, rotation: 0 };
  p.slides[0].elements = [combo, ring, half, line];
  const r = await fetch('api/projets/'+id, {method:'PUT', headers:{'Content-Type':'application/json'}, body: JSON.stringify({projet:p, auteur:'Test', base:p.trame.revision})});
  if (!r.ok) throw Error(await r.text());
}"""


def test_p11_26_d1_a_d4(app):
    page, pid = app()
    page.evaluate(POINTS, pid)
    page.reload()
    page.wait_for_selector("[data-dm-element-id=ch-trait]")
    page.locator("[data-dm-element-id=ch-trait]").click()
    onglet(page)
    page.get_by_role("button", name="Modifier les séries", exact=True).click()
    champ = page.locator("#dm-series-width")
    champ.click()
    page.keyboard.press("Control+A")
    page.keyboard.type("4")
    page.locator("#dm-series-done").click()
    expect(page.locator(".dm-workspace-menu--series")).to_have_count(0)
    page.keyboard.press("Control+z")
    page.keyboard.press("Control+s")
    page.wait_for_timeout(300)
    trait = page.evaluate("id => fetch('api/projets/'+id).then(r=>r.json())", pid)
    assert trait["slides"][0]["elements"][3]["style"]["seriesStyles"]["s1"]["lineWidthPt"] == 2
    page.keyboard.press("Control+y")
    onglet(page)
    page.get_by_role("button", name="Axes", exact=True).click()
    page.locator("#dm-ax-x-title").fill("Mois")
    page.locator("#dm-ax-x-title").dispatch_event("change")
    page.keyboard.press("Escape")
    page.get_by_role("button", name="Modifier les séries", exact=True).click()
    page.locator("#dm-series-reset").click()
    page.locator("#dm-series-done").click()
    page.keyboard.press("Control+s")
    page.wait_for_timeout(300)
    apres = page.evaluate("id => fetch('api/projets/'+id).then(r=>r.json())", pid)["slides"][0]["elements"]
    assert apres[3]["style"]["seriesStyles"]["s1"]["lineWidthPt"] == 2
    assert apres[3]["style"]["axisX"]["title"] == "Mois"
    page.locator("[data-dm-element-id=ch-combo]").click()
    onglet(page)
    page.get_by_role("button", name="Modifier les séries", exact=True).click()
    menu = page.locator(".dm-workspace-menu--series")
    assert menu.locator("#dm-series-pick option").nth(1).inner_text() == "Fonds"
    menu.locator("#dm-series-pick").select_option("s2")
    menu.locator("#dm-series-type").select_option("line")
    menu.locator("#dm-series-axis").select_option("secondary")
    menu.locator("#dm-series-width").fill("3")
    menu.locator("#dm-series-width").press("Tab")
    menu.locator("#dm-series-markers").check()
    expect(menu.locator("#dm-series-msize")).to_be_visible()
    menu.locator("#dm-series-msize").fill("8")
    menu.locator("#dm-series-msize").press("Tab")
    menu.locator("#dm-series-done").click()
    page.get_by_role("button", name="Axes", exact=True).click()
    page.locator("[data-dm-ax-tab=y2]").click()
    page.locator("#dm-ax-y2-min-auto").click()
    page.locator("#dm-ax-y2-min").fill("50")
    page.locator("#dm-ax-y2-min").press("Tab")
    page.keyboard.press("Escape")
    page.locator("[data-dm-element-id=ch-parts]").click()
    onglet(page)
    page.get_by_role("button", name="Réglages", exact=True).click()
    page.locator("#dm-pie-sort").select_option("desc")
    page.locator("#dm-pie-done").click()
    ordre = page.locator("[data-dm-element-id=ch-parts] [data-chart-part=slice]").evaluate_all("ns => ns.map(n => n.getAttribute('data-chart-key'))")
    assert ordre[:3] == ["p2", "p3", "p1"]
    page.locator("[data-dm-element-id=ch-demi]").click()
    onglet(page)
    page.get_by_role("button", name="Réglages", exact=True).click()
    page.locator("#dm-pie-hole").fill("30")
    page.locator("#dm-pie-hole").press("Tab")
    page.locator("#dm-pie-done").click()
    page.keyboard.press("Control+s")
    page.wait_for_timeout(400)
    page.reload()
    page.wait_for_selector("[data-dm-element-id=ch-combo]")
    final = page.evaluate("id => fetch('api/projets/'+id).then(r=>r.json())", pid)
    els = {e["elementId"]: e for e in final["slides"][0]["elements"]}
    s2 = els["ch-combo"]["style"]["seriesStyles"]["s2"]
    assert s2["chartType"] == "line" and s2["axis"] == "secondary" and s2["lineWidthPt"] == 3 and s2["markerSizePt"] == 8
    assert [p["y"] for p in els["ch-combo"]["content"]["series"][0]["cachedPoints"]] == [10, 14, 11, 16]
    assert [p["y"] for p in els["ch-combo"]["content"]["series"][1]["cachedPoints"]] == [120, 180, 90, 210]
    assert els["ch-combo"]["content"]["series"][0]["seriesKey"] == "s1"
    assert els["ch-combo"]["style"]["axisY2"]["min"] == 50
    parts = els["ch-parts"]["content"]["slices"]
    assert [(s["sliceKey"], s["value"], s["label"]) for s in parts] == [("p1", 25, "Part A"), ("p2", 40, "Part B"), ("p3", 35, "Part C")]
    assert [els["ch-parts"]["style"]["sliceStyles"][k]["color"].upper() for k in ("p1", "p2", "p3")] == ["#112233", "#445566", "#778899"]
    assert abs(els["ch-demi"]["style"]["pie"]["holeRatio"] - 0.7) < 1e-6
    import json
    from pathlib import Path
    dossier = Path("docs/verification/_v157")
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "projet-d2-d3.json").write_text(json.dumps(final, ensure_ascii=False), encoding="utf-8")


V159 = """async (id) => {
  const U = DeckMaker.utils, O = DeckMaker.workspace.ops07, p = await (await fetch('api/projets/'+id)).json();
  const line = U.createElement('chart');
  line.elementId = 'ch-d4'; line.name = 'Trait'; line.content.chartType = 'line';
  line.layout = { x: 0.05, y: 0.08, width: 0.4, height: 0.35, rotation: 0 };
  const axe = U.createElement('chart');
  axe.content.chartType = 'column'; axe.elementId = 'ch-y2'; axe.name = 'Axes';
  axe.layout = { x: 0.5, y: 0.08, width: 0.45, height: 0.35, rotation: 0 };
  let plus = O.addSeries(axe, { label: 'Secondaire' });
  if (!plus.ok) throw Error(plus.message);
  const both = plus.replace;
  both.elementId = 'ch-y2'; both.name = 'Axes'; both.layout = axe.layout;
  both.style.axisY.title = 'Gauche';
  both.style.seriesStyles.s2.axis = 'secondary';
  both.style.axisY2 = { show: true, title: 'Droite', min: null, max: null, format: { kind: 'number', decimals: 1, currency: null } };
  const nuage = U.createElement('chart');
  O.newChart(nuage, 'scatter');
  nuage.elementId = 'ch-xy'; nuage.name = 'Nuage';
  nuage.layout = { x: 0.2, y: 0.5, width: 0.5, height: 0.4, rotation: 0 };
  p.slides[0].elements = [line, both, nuage];
  const r = await fetch('api/projets/'+id, {method:'PUT', headers:{'Content-Type':'application/json'}, body: JSON.stringify({projet:p, auteur:'Test', base:p.trame.revision})});
  if (!r.ok) throw Error(await r.text());
}"""


def test_p11_26_v159_clic_et_assertions(app):
    page, pid = app()
    page.evaluate(V159, pid)
    page.reload()
    page.wait_for_selector("[data-dm-element-id=ch-d4]")
    page.locator("[data-dm-element-id=ch-d4]").click()
    onglet(page)
    def tenir(ms):
        page.get_by_role("button", name="Modifier les séries", exact=True).click()
        champ = page.locator("#dm-series-width")
        champ.click()
        page.keyboard.press("Control+A")
        page.keyboard.type("5")
        page.locator("#dm-series-done").click(delay=ms)
        expect(page.locator(".dm-workspace-menu--series")).to_have_count(0)
    tenir(0)
    page.keyboard.press("Control+z")
    tenir(100)
    page.keyboard.press("Control+z")
    tenir(300)
    page.keyboard.press("Control+z")
    page.keyboard.press("Control+s")
    page.wait_for_timeout(300)
    largeur = page.evaluate("id => fetch('api/projets/'+id).then(r=>r.json())", pid)
    assert largeur["slides"][0]["elements"][0]["style"]["seriesStyles"]["s1"]["lineWidthPt"] == 2
    page.keyboard.press("Control+y")
    page.keyboard.press("Control+s")
    page.wait_for_timeout(200)
    refait = page.evaluate("id => fetch('api/projets/'+id).then(r=>r.json())", pid)
    assert refait["slides"][0]["elements"][0]["style"]["seriesStyles"]["s1"]["lineWidthPt"] == 5
    page.locator("[data-dm-element-id=ch-d4]").click()
    onglet(page)
    page.get_by_role("button", name="Modifier les séries", exact=True).click()
    page.locator("#dm-series-width").fill("99")
    page.locator("#dm-series-done").click(delay=100)
    page.keyboard.press("Escape")
    page.keyboard.press("Control+s")
    page.wait_for_timeout(200)
    refuse = page.evaluate("id => fetch('api/projets/'+id).then(r=>r.json())", pid)
    assert refuse["slides"][0]["elements"][0]["style"]["seriesStyles"]["s1"]["lineWidthPt"] == 5
    page.locator("[data-dm-element-id=ch-y2]").click()
    onglet(page)
    page.get_by_role("button", name="Axes", exact=True).click()
    page.locator("[data-dm-ax-tab=y]").click()
    page.locator("#dm-ax-y-title").fill("Principal modifié")
    page.locator("#dm-ax-y-title").dispatch_event("change")
    page.locator("[data-dm-ax-tab=y2]").click()
    page.locator("#dm-ax-y2-title").fill("Secondaire modifié")
    page.locator("#dm-ax-y2-title").dispatch_event("change")
    page.locator("#dm-ax-y2-reset").click()
    page.keyboard.press("Escape")
    page.keyboard.press("Control+s")
    page.wait_for_timeout(200)
    axes = page.evaluate("id => fetch('api/projets/'+id).then(r=>r.json())", pid)["slides"][0]["elements"][1]["style"]
    assert axes["axisY"]["title"] == "Principal modifié"
    assert axes["axisY2"]["title"] == "Droite"
    page.locator("[data-dm-element-id=ch-xy]").click()
    onglet(page)
    page.get_by_role("button", name="Modifier les séries", exact=True).click()
    nu = page.locator(".dm-workspace-menu--series")
    nu.locator("#dm-series-join").check()
    expect(nu.locator("#dm-series-points")).to_be_enabled()
    nu.locator("#dm-series-points").uncheck()
    nu.locator("#dm-series-psize").fill("9")
    nu.locator("#dm-series-psize").press("Tab")
    nu.locator("#dm-series-done").click(delay=100)
    page.keyboard.press("Control+s")
    page.wait_for_timeout(300)
    xy = page.evaluate("id => fetch('api/projets/'+id).then(r=>r.json())", pid)["slides"][0]["elements"][2]["style"]["seriesStyles"]["s1"]
    assert xy["showLine"] is True and xy["showMarkers"] is False and xy["markerSizePt"] == 9
