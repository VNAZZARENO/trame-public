"""P12-26A — espacement régulier à la création, retour au temps, anciens réglages conservés."""
import os
from pathlib import Path

from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_p10_11_menu_axes import MENU, ouvrir_menu
from test_task07_avance import serveur

PTS = [("2026-01-02", 10), ("2026-01-05", 12), ("2026-01-06", 11)]


def dossier(tmp_path):
    return Path(os.environ["TRAME_P12_26A_DIR"]) if os.environ.get("TRAME_P12_26A_DIR") else Path(tmp_path)


def shot(page, dest, name, eid):
    d = Path(dest) / "captures"
    d.mkdir(parents=True, exist_ok=True)
    box = page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']").bounding_box()
    page.screenshot(path=str(d / f"{name}.png"), animations="disabled", clip=box)


def xs(page, eid, kind="path"):
    return page.evaluate("""([eid, kind]) => {
      const root = document.querySelector(`.dm-workspace-slide [data-dm-element-id="${eid}"]`);
      if (kind === 'column') {
        return [...root.querySelectorAll('rect[data-chart-part="series"][data-chart-key="s1"]')]
          .map(r => +r.getAttribute('x') + +r.getAttribute('width') / 2).sort((a, b) => a - b);
      }
      if (kind === 'bar') {
        return [...root.querySelectorAll('rect[data-chart-part="series"][data-chart-key="s1"]')]
          .map(r => +r.getAttribute('y') + +r.getAttribute('height') / 2).sort((a, b) => a - b);
      }
      const p = root.querySelector('path[data-chart-part="series"]');
      return [...(p && p.getAttribute('d') || '').matchAll(/[ML]\\s*(-?[\\d.]+)/g)].map(m => +m[1]).slice(0, 3);
    }""", [eid, kind])


def regulier(page, eid, kind="path"):
    x = xs(page, eid, kind)
    assert len(x) >= 3, (kind, x)
    return abs((x[1] - x[0]) - (x[2] - x[1])) < 1.5


def poser_dates(page, pid, eid, kind="path", plein=False):
    p = serveur(page, pid)
    e = next(el for s in p["slides"] for el in s["elements"] if el["elementId"] == eid)
    e["content"]["series"][0]["cachedPoints"] = [{"x": a, "y": b} for a, b in PTS]
    e["content"]["xKind"] = "date"
    if plein:
        e["layout"] = {"x": 0.05, "y": 0.08, "width": 0.9, "height": 0.84, "rotation": 0}
        e["style"]["background"] = "#FFFFFF"
    r = page.request.put(page.url.split("/projets/")[0] + "/api/projets/" + pid,
                         data={"projet": p, "auteur": "Test", "base": p["trame"]["revision"]})
    assert r.ok, r.text()
    page.reload()
    cible = "rect" if kind in ("column", "bar") else "path"
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] {cible}[data-chart-part='series']")


def inserer(page, label):
    avant = set(page.evaluate("() => [...document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]')].map(n => n.getAttribute('data-dm-element-id'))"))
    page.keyboard.press("Escape")
    page.get_by_role("tab", name="Insertion", exact=True).click()
    page.get_by_role("button", name="Graphique", exact=True).click()
    page.get_by_role("button", name=label, exact=True).click()
    page.wait_for_function("(avant) => [...document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]')].some(n => !avant.includes(n.getAttribute('data-dm-element-id')))", arg=list(avant))
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url):
        page.keyboard.press("Control+s")
    return page.evaluate("(avant) => [...document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]')].map(n => n.getAttribute('data-dm-element-id')).find(id => !avant.includes(id))", list(avant))


def test_courbe_puis_histogramme_isole(ws, tmp_path):  # noqa: F811
    page, pid = ws()
    dest = dossier(tmp_path)
    eid = inserer(page, "Courbes — Courbes")
    assert next(el for s in serveur(page, pid)["slides"] for el in s["elements"] if el["elementId"] == eid)["style"]["axisX"]["timeScale"] == "index"
    poser_dates(page, pid, eid)
    assert regulier(page, eid)
    page.keyboard.press("Escape")
    col = inserer(page, "Histogramme — Groupé")
    poser_dates(page, pid, col, "column", plein=True)
    assert regulier(page, col, "column")
    shot(page, dest, "03-histogramme-index", col)
    ouvrir_menu(page, col)
    page.locator(f"{MENU} [data-dm-ax=x-timeScale]").select_option("time")
    page.keyboard.press("Escape")
    assert not regulier(page, col, "column")
    shot(page, dest, "04-histogramme-proportionnel", col)
    page.keyboard.press("Control+z")
    assert regulier(page, col, "column")


def test_autres_types_anciens_f5_actualisation(ws):  # noqa: F811
    page, pid = ws()
    page.evaluate("""async (id) => {
      const p = await (await fetch('api/projets/' + id)).json();
      const U = DeckMaker.utils;
      [['old-time', 'time'], ['old-index', 'index'], ['old-absent', null]].forEach(([eid, ax], i) => {
        const e = U.createElement('chart', { name: eid });
        e.elementId = eid;
        e.layout = { x: 0.02, y: 0.02 + i * 0.05, width: 0.16, height: 0.12, rotation: 0 };
        if (ax) e.style.axisX.timeScale = ax; else delete e.style.axisX.timeScale;
        p.slides[0].elements.push(e);
      });
      const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
      if (!r.ok) throw Error(await r.text());
    }""", pid)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='old-time']")
    def axes():
        p = serveur(page, pid)
        return {e["elementId"]: e["style"].get("axisX", {}).get("timeScale", None) for s in p["slides"] for e in s["elements"] if e["elementId"].startswith("old-")}
    assert axes() == {"old-time": "time", "old-index": "index", "old-absent": None}
    page.reload()
    assert axes() == {"old-time": "time", "old-index": "index", "old-absent": None}
    for label, kind in (("Barres — Groupées", "bar"), ("Aires — Superposées", "path"), ("Colonnes + courbe, 2 axes", "column")):
        eid = inserer(page, label)
        assert next(el for s in serveur(page, pid)["slides"] for el in s["elements"] if el["elementId"] == eid)["style"]["axisX"]["timeScale"] == "index"
        poser_dates(page, pid, eid, "column" if kind == "column" else kind)
        assert regulier(page, eid, kind)
    page.keyboard.press("Escape")
    page.get_by_role("tab", name="Insertion", exact=True).click()
    page.get_by_role("button", name="Graphique", exact=True).click()
    page.get_by_role("button", name="Courbes — Benchmark synthétique", exact=True).click()
    expect(page.get_by_role("dialog")).to_contain_text("Créer un benchmark synthétique")
    page.locator(".dm-bm-foot [data-act=cancel]").click()
    page.locator("[data-ref='btnRecalculate']").click()
    page.get_by_text("Actualiser les données + recalculer", exact=True).click()
    page.wait_for_timeout(500)
    assert axes() == {"old-time": "time", "old-index": "index", "old-absent": None}
