"""P12-10, Workspace et moteur de statuts réels, jeux synthétiques."""
import json
import os
import re
import subprocess
from pathlib import Path

from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame  # noqa: F401
from test_p6_batch02_textes import OBJ
from test_p6_batch03_statuts import attendre, creer, lien, reperage

BASE = "7de5b5cab9f501a1801df7dceed2e68ba2ce27a8"
END = "2026-08-31"


def test_p1210_diagnostics_cache_et_dates(app):
    page, _ = app()
    result = page.evaluate("""async () => {
      const {automationStatus, periodPerformance} = DeckMaker;
      const date = '2026-08-31';
      const points = (days, values) => days.map((date, i) => ({date, value: values[i]}));
      const data = {
        daily: points(['2026-08-21', date], [10, 12]),
        weekly: points(['2026-08-21'], [10]),
        monthly: points(['2026-08-02'], [10]),
        absent: [],
        broken: points([date], [0])
      };
      const frequency = {weekly:'weekly', monthly:'monthly'};
      const read = [], waits = [];
      let held = false;
      const engine = automationStatus.create({
        maxAge: 10000,
        points: sid => {
          read.push(sid);
          return held ? new Promise(resolve => waits.push(resolve)) : data[sid];
        },
        series: sid => ({ticker:sid, metadata:{observationFrequency:frequency[sid] || 'daily'}})
      });
      const fixed = date => ({kind:'fixed', date});
      const performance = {
        version:'level-return-2', startRule:fixed('2026-08-23'), maxAgeDays:12,
        source:{kind:'nav_level', currency:'EUR', distributions:'excluded', sameSeries:true},
        start:{requested:'2026-08-23', observed:'2026-08-21', value:10},
        end:{requested:date, observed:date, value:12}
      };
      const cases = [
        ['daily', .2, fixed(date), performance], ['daily', .8, fixed(date), performance],
        ['daily', 10, fixed('2026-08-23')], ['weekly', 10, fixed(date)],
        ['monthly', 10, fixed(date)], ['daily', 11, fixed(date)], ['absent', 10, fixed(date)],
        ['broken', 0, fixed(date), performance], ['daily', 12, {kind:'report'}],
        ['daily', 10, fixed(date), {...performance, startRule:fixed('2026-08-12')}],
        ['weekly', 10, fixed(date), {...performance, startRule:fixed('2026-08-20')}],
        ...['2026-08-28', '2026-08-29'].map(day => ['daily', .2, fixed(date), {
          ...performance, startRule:fixed(day), start:{...performance.start, requested:day}
        }])
      ];
      const table = {elementId:'table', kind:'table', bindings:[], content:{columns:[], rows:[{rowKey:'r',cells:{}}]}};
      cases.forEach(([seriesId, value, dateRule, performance], idx) => {
        const key = 'c'+idx;
        table.bindings.push({bindingId:key, seriesId, dateRule, performance});
        table.content.columns.push({columnKey:key});
        table.content.rows[0].cells[key] = {value, bindingId:key};
      });
      const slide = {slideId:'slide', elements:[table]};
      const project = {slides:[slide]};
      const item = index => engine.overview(project, []).slides[0].objects[0].items[index];
      const tick = () => new Promise(resolve => setTimeout(resolve, 0));
      const mod = JSON.stringify(project);
      engine.sync(project, slide);
      engine.verifyAll(project);
      const pending = item(0).status;
      await tick();
      const items = cases.map((_, idx) => item(idx));
      const reperage = engine.targetsOf('table').map(({status, message}) => [status, message]);
      const calls = read.length;
      engine.verifyAll(project); engine.sync(project, slide);
      await tick();
      const reused = read.length === calls;
      const realNow = Date.now;
      const instant = realNow() + 10001;
      Date.now = () => instant;
      const expired = item(0).status;
      Date.now = realNow;
      held = true;
      engine.invalidateSource('daily');
      engine.verifyAll(project);
      await tick();
      engine.invalidateSource('daily');
      engine.verifyAll(project);
      await tick();
      waits[1](points([date], [42]));
      await tick();
      waits[0](data.daily);
      await tick();
      const newest = item(8).status, afterOtherSource = item(3).status;
      const beforePit = item(8).bounds[0].requested;
      window.TRAME_PARIS_TODAY = '2026-09-01';
      const afterPit = item(8).status, requestedAfterPit = item(8).bounds[0].requested;
      window.TRAME_PARIS_TODAY = date;
      return {pending, items, reperage, calls, reused, expired, newest, afterOtherSource, beforePit, afterPit, requestedAfterPit,
        unchanged: JSON.stringify(project) === mod, sameEngine: typeof periodPerformance.resolve === 'function'};
    }""")
    assert result["pending"] == "pending" and result["calls"] == 5 and result["reused"]
    assert result["expired"] == "neutral" and result["newest"] == "error"
    assert result["afterOtherSource"] == "warning"
    assert (result["beforePit"], result["afterPit"], result["requestedAfterPit"]) == (END, "neutral", "2026-09-01")
    assert result["unchanged"] and result["sameEngine"]
    items = result["items"]
    assert [it["status"] for it in items] == [
        "warning", "error", "ok", "warning", "warning", "error", "error", "error", "ok", "error", "error",
        "warning", "error"
    ]
    assert result["reperage"] == [[it["status"], it["message"]] for it in items]
    assert [(b["requested"], b["observed"], b["gapDays"]) for b in items[0]["bounds"]] == [
        ("2026-08-23", "2026-08-21", 2), (END, END, 0)
    ]
    assert "autre variation" in items[1]["message"]
    assert items[4]["bounds"][0]["gapDays"] == 29
    assert items[5]["bounds"][0]["gapDays"] == 0 and "Valeur affichée" in items[5]["message"]
    assert "Début" in items[7]["message"] and "Fin" not in items[7]["message"]
    assert items[9]["bounds"][1]["observed"] == END and items[9]["bounds"][0]["observed"] is None
    assert items[10]["bounds"][1]["gapDays"] == 10 and items[10]["status"] == "error"
    assert [it["bounds"][0]["gapDays"] for it in items[11:]] == [7, 8]
    assert "Retard supérieur à une semaine" in items[12]["message"]


def test_p1210_workspace_filtres_et_lecture_seule(app):
    page, pid = app()
    perf = lien("perf", "ZZF01", {"kind": "fixed", "date": END}, (END, END))
    perf["performance"] = {
        "version": "level-return-2", "startRule": {"kind": "fixed", "date": "2026-08-23"},
        "maxAgeDays": 10, "anchor": END,
        "source": {"kind": "nav_level", "currency": "EUR", "distributions": "unknown", "sameSeries": True},
        "start": {"requested": "2026-08-23", "observed": "2026-08-21", "value": 108.21},
        "end": {"requested": END, "observed": END, "value": 108.31},
    }
    def setup_contract(route):
        body = route.request.post_data_json
        body["projet"]["calculationContract"] = "trame-calc-1"
        body["calculationContract"] = "trame-calc-1"
        route.continue_(post_data=json.dumps(body))

    pattern = f"**/api/projets/{pid}"
    page.route(pattern, lambda route: setup_contract(route) if route.request.method == "PUT" else route.continue_())
    creer(page, pid, table=[
        ["Performance", 108.31 / 108.21 - 1, perf],
        ["Niveau périmé", 999, lien("obsolete", "ZZF01", {"kind": "report"})],
        ["Niveau", 208.31, lien("niveau", "ZZF02", {"kind": "report"})],
    ], graphe={"series": [{"label": "Série synthétique", "ticker": "ZZF01",
                           "points": [["2026-08-21", 108.21], [END, 108.31]]}]},
          texte={"runs": [{"text": OBJ, "style": {}, "field": {
              "format": {"kind": "date", "decimals": 0, "currency": None, "pattern": "dd/mm/yyyy"},
              "bindingId": None, "fieldId": "fld-date", "dateRule": {"kind": "report"}, "value": END,
          }}], "bindings": []})
    page.unroute(pattern)
    folder_name = os.environ.get("TRAME_P12_10_DIR")
    folder = Path(folder_name) if folder_name else None
    if folder:
        folder.mkdir(parents=True, exist_ok=True)
    open_btn = page.locator(".dm-ac-ribbon-btn")
    box = page.locator(".dm-ac-dialog")

    def open_control():
        page.get_by_role("tab", name="Accueil", exact=True).click()
        open_btn.click()
        expect(box.locator("[data-busy]")).to_have_count(0)
        box.locator(".dm-ac-card [data-act=detail]").first.click()

    def capture(phase, theme):
        page.evaluate("theme => document.documentElement.setAttribute('data-theme', theme)", theme)
        page.screenshot(path=str(folder / f"{phase}-{theme}.png"), animations="disabled")

    if folder:
        patterns = []
        for file in ("automation-control.css", "automation-control.js", "automation-status.js",
                     "period-performance.js", "trame-atelier.js", "workspace.js"):
            directory = "static/css/atelier" if file.endswith("css") else "static/js/atelier"
            body = subprocess.check_output(["git", "show", f"{BASE}:{directory}/{file}"])
            pattern = f"**/{file}*"
            patterns.append(pattern)
            mime = "text/css" if file.endswith("css") else "application/javascript"
            page.route(pattern, lambda route, *, body=body, mime=mime: route.fulfill(body=body, content_type=mime))
        page.reload()
        open_control()
        for theme in ("light", "dark"):
            capture("avant", theme)
        for pattern in patterns:
            page.unroute(pattern)
        page.reload()

    page.evaluate("TrameAtelier.chargerCatalogue(false).then(() => null)")
    before = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    reads, writes = [], []
    page.on("request", lambda r: reads.append(r.url) if "/donnees/points?" in r.url else
            writes.append(r.url) if r.method in ("PUT", "PATCH", "POST", "DELETE") or "/api/excel" in r.url else None)
    reperage(page, True)
    attendre(page)
    starting = len(reads)
    assert starting > 0
    open_control()
    assert len(reads) == starting
    panel = box.locator(".dm-ac-detail-win")
    counts = panel.locator("header [data-count]").all_inner_texts()
    table_toggle = panel.get_by_role("button", name="Détails de Indicateurs")
    table_toggle.click()
    expect(panel.locator(".dm-ac-table").first).to_contain_text("23/08/2026")
    expect(panel.locator(".dm-ac-table").first).to_contain_text("21/08/2026")
    expect(panel.locator(".dm-ac-table").first).to_contain_text("31/08/2026")
    expect(panel.locator(".dm-ac-table").first).to_contain_text("ZZF01 XX")
    panel.locator(".dm-ac-object:has(.dm-ac-row[data-element=g0]) [data-act=object]").click()
    expect(panel.locator(".dm-ac-table").nth(1)).to_contain_text("Série synthétique")
    red = panel.locator("header [data-key=error]")
    red.click()
    expect(red).to_have_attribute("aria-pressed", "true")
    expect(panel.locator("tbody tr[data-status]")).to_have_count(1)
    assert panel.locator("header [data-count]").all_inner_texts() == counts
    panel.get_by_role("button", name="Cellule L1C2").click()
    expect(panel.locator(".dm-ac-diagnostic")).to_contain_text(re.compile("Valeur affichée.*plus à jour"))
    red.click()
    expect(red).to_have_attribute("aria-pressed", "false")
    expect(panel.locator("tbody tr[data-status]")).to_have_count(4)
    if folder:
        panel.get_by_role("button", name="Cellule L1C2").click()
        panel.get_by_role("button", name="Détails de Zone de texte").click()
        expect(panel.get_by_role("button", name="Champ 1")).to_be_visible()
        expect(page.get_by_text("Repérage des éléments activé", exact=False)).to_be_hidden()
        body = box.locator(".dm-ac-body")
        body.evaluate("e => e.scrollTop = e.scrollHeight")
        for theme in ("light", "dark"):
            capture("apres", theme)
        page.set_viewport_size({"width": 860, "height": 760})
        body.evaluate("e => e.scrollTop = e.scrollHeight")
        capture("apres-compact", "dark")
        page.set_viewport_size({"width": 1600, "height": 1000})
    else:
        panel.get_by_role("button", name="Cellule L1C2").click()
    panel.get_by_role("button", name="Voir dans le Workspace").click()
    expect(box).to_have_count(0)
    expect(page.locator(".dm-workspace-slide [data-dm-element-id=t0]")).to_have_class(re.compile("selected"))
    reperage(page, False)
    open_control()
    assert len(reads) == starting
    page.evaluate("document.dispatchEvent(new CustomEvent('trame:verification-sources', {detail:'fixture_fonds|ZZF01 XX|NAV'}))")
    expect(box.locator("[data-busy]")).to_have_count(0)
    assert len(reads) == starting + 1 and "ZZF01" in reads[-1]
    assert page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid) == before
    assert not writes
    expect(page.locator('[data-ref="btnUndo"]')).to_be_disabled()
