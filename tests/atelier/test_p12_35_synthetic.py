"""Recette du catalogue interne dans le vrai Workspace et un serveur isolé."""
import os
import re
from pathlib import Path
from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import ouvrir_donnees, remplacer, trame  # noqa: F401
from test_task07_avance import serveur

CHART = """[Object.assign(U.createElement('chart'), {elementId:'p35-chart'})]"""


def shot(page, tmp_path, name):
    root = Path(os.environ.get("TRAME_P35_PROUVES", tmp_path))
    page.screenshot(path=str(root / (name + ".png")))


def catalogue(page):
    ouvrir_donnees(page, "p35-chart")
    remplacer(page)
    page.locator('[data-universe=trame-synthetic]').click()


def save(page):
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url) as reply:
        page.keyboard.press("Control+s")
    assert reply.value.ok, reply.value.text()


def graph(page, pid):
    return serveur(page, pid)["slides"][0]["elements"][0]


def test_catalogue_projet(ws, tmp_path):
    page, pid = ws([], ajouts=CHART)
    catalogue(page)
    page.locator('[data-act=syn-new]').click()
    page.locator('[data-input=syn-name]').fill("Objectif 4")
    page.locator('[data-input=syn-method]').select_option('compound')
    expect(page.locator('[data-syn-result]')).to_contain_text("12,4864")
    shot(page, tmp_path, "01-modele")
    page.locator('[data-act=syn-save]').click()
    expect(page.locator('[data-act=syn-replace]')).to_have_count(1)
    page.locator('[data-act=syn-replace]').click()
    expect(page.locator('.dm-cdp[data-step=dates]')).to_be_visible()
    expect(page.locator('.dm-cdp [data-act=apply]')).to_be_enabled()
    shot(page, tmp_path, "02-dates")
    page.locator('.dm-cdp [data-act=apply]').click()
    expect(page.locator('[data-act=syn-edit-chart]')).to_be_visible()
    save(page)
    series = graph(page, pid)["content"]["series"][0]
    assert series["synthetic"]["rate"] == 4 and series["cachedPoints"][0]["y"] == 0
    assert "synthétique" in series["label"]
    page.reload()
    ouvrir_donnees(page, "p35-chart")
    page.locator('[data-act=syn-edit-chart]').click()
    page.locator('[data-input=syn-rate]').fill("10")
    page.locator('[data-act=syn-save]').click()
    page.locator('.dm-cdp [data-act=apply]').click()
    page.keyboard.press("Control+z")
    save(page)
    assert graph(page, pid)["content"]["series"][0]["synthetic"]["rate"] == 4
    page.keyboard.press("Control+y")
    save(page)
    assert graph(page, pid)["content"]["series"][0]["synthetic"]["rate"] == 10
    second, pid2 = ws([], ajouts=CHART)
    catalogue(second)
    second.locator('[data-act=syn-edit]').click()
    second.locator('[data-input=syn-rate]').fill("5")
    second.locator('[data-act=syn-save]').click()
    expect(second.locator('.dm-cdp')).to_contain_text("5 % par an")
    second.locator('[data-act=syn-replace]').click()
    second.locator('.dm-cdp [data-act=apply]').click()
    save(second)
    assert graph(second, pid2)["content"]["series"][0]["synthetic"]["rate"] == 5
    assert graph(page, pid)["content"]["series"][0]["synthetic"]["rate"] == 10
    assert second.request.get(second.url.split("/projets/")[0]+"/api/series-synthetiques").json()["models"][0]["rate"] == 5
    root=second.locator(".dm-workspace-slide [data-dm-element-id=p35-chart]")
    coords=root.locator('path[data-chart-part=series]').first.evaluate("""node=>{
      const square=node.getPointAtLength(0);
      const screen=new DOMPoint(square.x,square.y).matrixTransform(node.getScreenCTM());
      return [screen.x,screen.y];
    }""")
    second.mouse.move(*coords)
    tip=second.locator('.dm-chart-observation')
    expect(tip).to_contain_text('synthétique')
    expect(tip).to_contain_text('0,00')
    assert not second.locator('.dm-workspace-thumbs .dm-chart-observation').count()
    shot(second, tmp_path, "03-graphique")
    second.mouse.move(2, 2)
    second.locator(".dm-workspace-slide [data-dm-element-id=p35-chart]").click()
    second.keyboard.press("Control+c")
    second.keyboard.press("Control+v")
    expect(second.locator(".dm-workspace-slide svg.dm-workspace-chart")).to_have_count(2)
    save(second)
    copied=serveur(second,pid2)["slides"][0]["elements"]
    assert len({el["elementId"] for el in copied})==2
    assert len({el["content"]["series"][0]["bindingId"] for el in copied})==2
    assert copied[0]["content"]["series"][0]["synthetic"]==copied[1]["content"]["series"][0]["synthetic"]
    second.locator("[data-ref=btnRecalculate]").click()
    second.get_by_text("Actualiser les données + recalculer",exact=True).click()
    expect(second.locator("[data-ref=btnRecalculate]")).to_have_attribute("title", re.compile("à jour|Sources relues|observations validées",re.I))




COMPARAISON = """[(() => {
  const e = U.createElement('chart'), s = e.content.series[0], b = e.bindings.find(x => x.bindingId === s.bindingId);
  const s2 = U.clone(s), b2 = U.clone(b);
  s2.seriesKey = 'p35-s2'; s2.bindingId = b2.bindingId = 'p35-b2';
  s.label = b.label = 'Fonds fictif'; s2.label = b2.label = 'Indice fictif';
  s.cachedPoints = [['2023-03-31', 0], ['2024-03-29', 5], ['2025-03-31', 7], ['2026-03-31', 15]].map(([x, y]) => ({x, y}));
  s2.cachedPoints = [['2023-06-30', 0], ['2024-03-29', 2], ['2025-03-31', 6], ['2026-03-31', 9]].map(([x, y]) => ({x, y}));
  e.elementId = 'p35-chart'; e.content.series = [s, s2]; e.bindings = [b, b2];
  e.style.seriesStyles = {[s.seriesKey]: e.style.seriesStyles[s.seriesKey], 'p35-s2': {...U.clone(e.style.seriesStyles[s.seriesKey]), color: '#F5A623'}};
  e.style.axisY.format = {kind: 'percent', decimals: 2, currency: null};
  return e;
})()]"""


def test_comparaison_deux_series(ws, tmp_path):
    """Deux séries à historiques différents : départ à la première date commune, séries existantes intactes.
    Axe en points de pourcentage : 4 % vaut 4, sans seconde conversion."""
    page, pid = ws([], ajouts=COMPARAISON)
    avant = graph(page, pid)["content"]["series"]
    catalogue(page)
    page.locator('[data-act=syn-new]').click()
    page.locator('[data-input=syn-name]').fill("Objectif comparé")
    page.locator('[data-act=syn-save]').click()
    page.locator('.dm-cdp .dm-tdp-field', has_text="Objectif comparé").locator('[data-act=syn-pick]').click()
    expect(page.locator('.dm-cdp [data-act=apply]')).to_be_disabled()          # C1 : nature des pourcentages jamais supposée
    expect(page.locator('.dm-cdp')).to_contain_text("performance cumulée")
    for k in range(2):
        page.locator('.dm-cdp [data-input=syn-nature]').nth(k).select_option("cumulative")
    expect(page.locator('.dm-cdp [data-act=apply]')).to_be_enabled()
    page.locator('.dm-cdp [data-act=apply]').click()
    save(page)
    series = graph(page, pid)["content"]["series"]
    assert [s["cachedPoints"] for s in series[:2]] == [s["cachedPoints"] for s in avant] and len(series) == 3
    assert [s["percentNature"] for s in series[:2]] == ["cumulative", "cumulative"]
    points = series[2]["cachedPoints"]
    assert [p["x"] for p in points] == ["2024-03-29", "2025-03-31", "2026-03-31"]
    assert points[0]["y"] == 0 and abs(points[-1]["y"] - 4 * (2 + 2 / 365)) < 1e-12
    vue = page.evaluate("""id => fetch('api/projets/' + id).then(r => r.json()).then(p => { const e = p.slides[0].elements[0];
      return DeckMaker.workspace.charts.rebased(e.content, e.style).content.series.map(s => s.cachedPoints); })""", pid)
    for s in vue:
        assert s[0] == {"x": "2024-03-29", "y": 0}                              # origine commune : 0 % pour les trois séries
    assert abs(vue[0][-1]["y"] - 100 * (1.15 / 1.05 - 1)) < 1e-9 and abs(vue[1][-1]["y"] - 100 * (1.09 / 1.02 - 1)) < 1e-9
    labels = page.locator(".dm-workspace-slide [data-dm-element-id=p35-chart] .dm-workspace-chart__label").all_inner_texts()
    assert "juin 23" not in labels                                               # C2 : rien avant l'origine, aucune date en fin d'axe
    shot(page, tmp_path, "04-comparaison")
    page.keyboard.press("Control+z")
    save(page)
    assert graph(page, pid)["content"]["series"] == avant
