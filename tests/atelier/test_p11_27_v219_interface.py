"""V219 : catalogue et insertions réelles, fixtures synthétiques, aucune source de production."""
import copy
import datetime as dt
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
from playwright.sync_api import expect

from test_p11_27_catalogue_interface import catalogue as v217_catalogue, local  # noqa: F401
from test_phase5_sidebar_donnees import CREER, ouvrir_sidebar_clic_droit, sidebar
from test_p6_batch02_textes import creer_texte, editer, selectionner

OUT = Path(os.environ.get("TRAME_P11_27_V219_DIR", Path(__file__).resolve().parents[2] / "docs/verification/p11_27_v219"))
START = dt.date(2020, 1, 1)
END = dt.date(2026, 11, 27)


def data():
    c = v217_catalogue()
    source = c["series"][0]
    c["series"] = []
    for u, field in [("macro", "price"), ("bench", "price"), ("quant", "price"),
                     *[("quant", f) for f in ["EPS", "Pxtobook", "best_eps", "best_pe", "ivol"]],
                     ("actions", "price")]:
        s = copy.deepcopy(source)
        ticker = "ZZOTHER Index" if u == "actions" else "MXEF Index"
        s.update(seriesId=f"{u}|{ticker}|{field}", ticker=ticker, field=field, universeId=u,
                 label="Indice synthétique · " + field, description="Indice synthétique de test")
        s["metadata"].update(coverageStart=START.isoformat(), coverageEnd=END.isoformat(), currency=None,
                             source="Fixture synthétique · " + u, unit=None, lastRefreshAt=None)
        c["series"].append(s)
    for u in c["universes"]:
        u["seriesCount"] = sum(s["universeId"] == u["universeId"] for s in c["series"])
    return c


def value(sid, day):
    return 100 * (1 + [s["seriesId"] for s in data()["series"]].index(sid)) + (day - START).days / 100


@pytest.fixture
def session219(navigateur, local):
    context = navigateur.new_context(viewport={"width": 1600, "height": 1000})
    context.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test V219')); window.TRAME_PARIS_TODAY='2026-11-27';")
    page = context.new_page()
    st = {"data": data(), "calls": [], "points": [], "outage": False, "pending": [], "hold": False}
    errors, excel = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: excel.append(r.url) if "/api/excel" in r.url else None)

    def catalog(route):
        st["calls"].append(route.request.url)
        if st["hold"]:
            st["pending"].append(route)
        elif st["outage"]:
            route.fulfill(status=503, json={"detail": "Panne synthétique V219"})
        else:
            route.fulfill(json=st["data"])

    def history(route):
        sid = parse_qs(urlparse(route.request.url).query)["serie"][0]
        st["points"].append(sid)
        n = next(i for i, s in enumerate(st["data"]["series"]) if s["seriesId"] == sid)
        pts = [{"date": (START + dt.timedelta(days=i)).isoformat(), "value": (n + 1) * 100 + i / 100} for i in range((END - START).days + 1)]
        route.fulfill(json={"points": pts})

    page.route("**/api/donnees/catalogue*", catalog)
    page.route("**/api/donnees/points*", history)
    page.goto(local + "/donnees")
    page.wait_for_selector("[data-cs-universe]")
    yield page, st, local
    context.close()
    assert not errors, errors
    assert not excel, excel


def search(page, q):
    box = page.locator("[data-input=catalog-search], [data-dm-role=search]")
    box.fill(q)
    box.press("Enter")


def expand(page, ticker="MXEF Index"):
    button = page.locator('[data-cs-toggle="' + ticker + '"]')
    if button.get_attribute("aria-expanded") == "false":
        button.click()


def check(page, sid):
    page.locator('[data-cs-series="' + sid + '"]').check()


def live_element(page, eid):
    return page.evaluate("eid => TrameAtelier.courant().getProject().slides.flatMap(s=>s.elements).find(e=>e.elementId===eid)", eid)


def save_reload(page, eid):
    page.keyboard.press("Escape")
    page.keyboard.press("Control+s")
    page.wait_for_function("/Enregistré/.test(document.querySelector('.dm-workspace-savestate').textContent)")
    page.reload()
    page.wait_for_function("window.TrameAtelier && TrameAtelier.courant()")
    return live_element(page, eid)


def open_table(page, st, url, rows=1, cols=2, targets=2):
    pid, ids = page.evaluate(CREER, [[{"nom": "Tableau synthétique V219", "lignes": rows, "colonnes": cols}], END.isoformat()])
    st["hold"] = True
    page.goto(url + "/projets/" + pid, wait_until="domcontentloaded")
    page.wait_for_function("window.TrameAtelier && TrameAtelier.courant()", timeout=2000)
    assert st["pending"]  # synchronisation non bloquante conservée
    st["hold"] = False
    for r in st["pending"]:
        r.fulfill(json=st["data"])
    st["pending"].clear()
    page.evaluate("TrameAtelier.chargerCatalogue()")
    ouvrir_sidebar_clic_droit(page, ids[0])
    cells = sidebar(page).locator(".dm-tdp-cell")
    cells.first.click()
    for i in range(1, targets):
        cells.nth(i).click(modifiers=["Control"])
    sidebar(page).locator("[data-act=link]").click()
    page.wait_for_selector("[data-input=catalog-search]")
    return pid, ids[0]


def next_dates(page):
    page.locator(".dm-tdp-foot [data-act=next]").click()
    page.wait_for_selector("[data-ds=scope]")
    expect(page.locator("[data-act=apply]")).to_be_enabled(timeout=10000)


def test_groupes_mxef_selection_recherches_modes_et_panne(session219):
    page, st, _ = session219
    calls = len(st["calls"])
    search(page, "MXEF")
    expect(page.locator(".dm-cs-group")).to_have_count(1)
    expect(page.locator("[data-cs-toggle]")).to_have_attribute("aria-expanded", "false")
    expand(page)
    expect(page.locator("[data-cs-series]")).to_have_count(8)
    sids = [s["seriesId"] for s in st["data"]["series"]]
    check(page, sids[0]); check(page, sids[1])
    expect(page.locator(".dm-cs-tray")).to_contain_text("2 série(s)")
    tray = page.locator(".dm-cs-tray").bounding_box()
    assert tray and tray["y"] + tray["height"] <= 1000  # compteur visible sans atteindre le bas des résultats
    page.screenshot(path=str(OUT / "mxef-clair-8-sources.png"))
    page.locator("[data-dm-role=broad]").uncheck()
    search(page, "best_eps")
    expect(page.locator("[data-cs-series]")).to_have_count(1)
    check(page, sids[5])
    page.locator("[data-catalog-mode=categories]").click()
    expect(page.locator(".dm-cs-tray")).to_contain_text("3 série(s)")
    search(page, "ZZOTHER")
    expand(page, "ZZOTHER Index"); check(page, sids[-1])
    search(page, "MXEF"); expand(page)
    expect(page.locator("[data-cs-series]:checked")).to_have_count(3)
    page.locator("[data-cs-action=tray]").click()
    expect(page.locator(".dm-cs-tray-list > div")).to_have_count(4)
    page.locator("[data-cs-remove]").first.click()
    expect(page.locator(".dm-cs-tray")).to_contain_text("3 série(s)")
    page.evaluate("document.documentElement.setAttribute('data-theme','dark')")
    page.screenshot(path=str(OUT / "panier-sombre-multi-recherches.png"))
    assert len(st["calls"]) == calls and not st["points"]
    st["outage"] = True
    page.locator("#actualiser").click()
    expect(page.locator(".dm-cnav-status")).to_contain_text("Catalogue en cache")
    search(page, "MXEF"); expand(page)
    expect(page.locator("[data-cs-series]")).to_have_count(8)
    expect(page.locator(".dm-cs-tray")).to_contain_text("3 série(s)")
    assert not st["points"]


def test_tableau_multiple_parametres_individuels_undo_redo_f5(session219):
    page, st, url = session219
    _, eid = open_table(page, st, url)
    before = live_element(page, eid)
    search(page, "MXEF"); expand(page)
    ids = [s["seriesId"] for s in st["data"]["series"][:2]]
    check(page, ids[1]); check(page, ids[0])  # ordre de sélection volontairement inverse
    expect(page.locator("[data-cs-tray-slot] .dm-cs-tray")).to_be_visible()
    box = page.locator("[data-cs-tray-slot]").bounding_box()
    assert box and box["y"] + box["height"] < 1000
    calls = len(st["calls"])
    assert not st["points"]
    next_dates(page)
    scope = page.locator("[data-ds=scope]")
    expect(scope).to_have_value("r1|c1")
    page.locator("[data-ds=fixed]").click()
    page.locator("[data-ds-preset=custom]").click()
    page.locator('[data-ds-date="fixedStart"]').fill("2026-10-30")
    page.locator('[data-ds-date="fixedStart"]').dispatch_event("change")
    scope.select_option("r1|c2")
    expect(page.locator("[data-ds=perf]")).to_have_attribute("aria-checked", "false")
    page.locator("[data-ds=perf]").click()
    page.locator("[data-ds=fixed]").click()
    page.locator("[data-ds-preset=custom]").click()
    for part, day in [("fixedStart", "2026-10-01"), ("fixedEnd", "2026-11-20")]:
        page.locator('[data-ds-date="' + part + '"]').fill(day)
        page.locator('[data-ds-date="' + part + '"]').dispatch_event("change")
    expect(page.locator("[data-act=apply]")).to_be_enabled(timeout=10000)
    page.screenshot(path=str(OUT / "tableau-dates-individuelles.png"))
    page.locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    after = live_element(page, eid)
    cells = after["content"]["rows"][0]["cells"]
    by_id = {b["bindingId"]: b for b in after["bindings"]}
    b1, b2 = [by_id[cells[c]["bindingId"]] for c in ["c1", "c2"]]
    assert [b1["seriesId"], b2["seriesId"]] == [ids[1], ids[0]]
    assert "performance" not in b1 and b2["performance"]["version"] == "level-return-2"
    assert cells["c1"]["value"] == pytest.approx(value(ids[1], dt.date(2026, 10, 30)))
    expected = value(ids[0], dt.date(2026, 11, 20)) / value(ids[0], dt.date(2026, 10, 1)) - 1
    assert cells["c2"]["value"] == pytest.approx(expected)
    assert len(st["calls"]) == calls and st["points"] == [ids[1], ids[0]]
    page.locator('[data-ref="btnUndo"]').click()
    assert live_element(page, eid) == before
    page.locator('[data-ref="btnRedo"]').click()
    assert live_element(page, eid) == after
    assert save_reload(page, eid) == after
    (OUT / "tableau-resultats.json").write_text(json.dumps({"ordered_ids": [b1["seriesId"], b2["seriesId"]], "values": [cells["c1"]["value"], cells["c2"]["value"]], "one_undo": True, "redo_and_f5": True}, indent=2), encoding="utf-8")


def test_refus_dimension_et_destination_protegee_atomique(session219):
    page, st, url = session219
    _, eid = open_table(page, st, url, targets=1)
    before = live_element(page, eid)
    search(page, "MXEF"); expand(page)
    ids = [s["seriesId"] for s in st["data"]["series"][:2]]
    for sid in ids:
        check(page, sid)
    page.locator(".dm-tdp-foot [data-act=next]").click()
    expect(page.get_by_role("alert")).to_contain_text("Sélection incompatible")
    assert live_element(page, eid) == before and not st["points"]
    result = page.evaluate("""eid=>{
      const ws=TrameAtelier.courant(), p=ws.getProject(), e=p.slides[0].elements.find(e=>e.elementId===eid);
      return ws.applyTableAutomation({slideId:p.slides[0].slideId,elementId:eid,catalogueBatch:true,catalogueBase:JSON.stringify(e),cells:[
        {row:'r1',col:'c1',seriesId:'macro|MXEF Index|price',universeId:'macro',dateRule:{kind:'fixed',date:'2026-11-27'},observation:{requested:'2026-11-27',observed:'2026-11-27'},value:10},
        {row:'absente',col:'c2',seriesId:'bench|MXEF Index|price',universeId:'bench',dateRule:{kind:'fixed',date:'2026-11-27'},observation:{requested:'2026-11-27',observed:'2026-11-27'},value:20}]});
    }""", eid)
    assert result["ok"] is False and live_element(page, eid) == before
    expect(page.locator('[data-ref="btnUndo"]')).to_be_disabled()
    # Une liaison préexistante protège la seconde destination ; la première reste intacte.
    protected = page.evaluate("""eid=>{
      const ws=TrameAtelier.courant(), p=ws.getProject();
      return ws.applyTableAutomation({slideId:p.slides[0].slideId,elementId:eid,cells:[{row:'r1',col:'c2',seriesId:'bench|MXEF Index|price',universeId:'bench',dateRule:{kind:'fixed',date:'2026-11-27'},observation:{requested:'2026-11-27',observed:'2026-11-27'},value:123.45}]});
    }""", eid)
    assert protected["ok"] is True
    protected_before = live_element(page, eid)
    refused = page.evaluate("""eid=>{
      const ws=TrameAtelier.courant(), p=ws.getProject(), e=p.slides[0].elements.find(e=>e.elementId===eid);
      const cells=['c1','c2'].map((col,i)=>({row:'r1',col,seriesId:['macro|MXEF Index|price','quant|MXEF Index|price'][i],universeId:['macro','quant'][i],dateRule:{kind:'fixed',date:'2026-11-27'},observation:{requested:'2026-11-27',observed:'2026-11-27'},value:100+i}));
      return ws.applyTableAutomation({slideId:p.slides[0].slideId,elementId:eid,catalogueBatch:true,catalogueBase:JSON.stringify(e),cells});
    }""", eid)
    assert refused["ok"] is False and live_element(page, eid) == protected_before
    page.locator('[data-ref="btnUndo"]').click()
    assert live_element(page, eid) == before  # le refus n'a créé aucune entrée d'historique


def test_graphique_ajout_multiple_preserve_ancien_undo_redo_f5(session219):
    page, st, url = session219
    pid, ids = page.evaluate(CREER, [[{"graphique": True}], END.isoformat()])
    eid = ids[0]
    page.evaluate("""async([pid,eid])=>{
      const p=await(await fetch('api/projets/'+pid)).json(), e=p.slides[0].elements.find(e=>e.elementId===eid);
      e.content.series=e.content.series.slice(0,1);const s=e.content.series[0], b=e.bindings.find(b=>b.bindingId===s.bindingId);
      e.bindings=[b];b.seriesId='ancien|ZZOLD Index|price';b.universeId='ancien';b.dateRule={kind:'offset',n:1,unit:'years'};
      s.cachedPoints=[{x:'2026-10-30',y:123.45},{x:'2026-11-27',y:127.89}];e.content.xKind='date';
      const r=await fetch('api/projets/'+pid,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});if(!r.ok)throw Error(await r.text());
    }""", [pid, eid])
    page.goto(url + "/projets/" + pid)
    page.wait_for_function("window.TrameAtelier && TrameAtelier.courant()")
    before = live_element(page, eid)
    page.locator('.dm-workspace-slide [data-dm-element-id="' + eid + '"]').click(button="right")
    page.locator('.dm-workspace-menu__label').filter(has_text="Ouvrir Données").click()
    page.wait_for_selector(".dm-cdp")
    page.locator(".dm-cdp [data-act=link]").click()
    search(page, "MXEF"); expand(page)
    page.locator("[data-cs-all]").check()
    page.locator(".dm-tdp-foot [data-act=next]").click()
    expect(page.get_by_role("alert")).to_contain_text("Limite atteinte")
    assert live_element(page, eid) == before and not st["points"]
    page.locator("[data-cs-all]").uncheck()
    sids = [s["seriesId"] for s in st["data"]["series"][:2]]
    for sid in sids:
        check(page, sid)
    next_dates(page)
    scope = page.locator("[data-ds=scope]")
    keys = scope.locator("option").evaluate_all("ns=>ns.map(n=>n.value).filter(v=>v!=='all')")
    assert len(keys) == 2 and scope.input_value() == keys[0]
    page.locator("[data-ds-preset=custom]").click()
    # Les bornes individuelles sont paramétrées dans les contrôles existants du graphique.
    for key, preset in zip(keys, ["1m", "3m"]):
        scope.select_option(key)
        page.locator('[data-ds-preset="' + preset + '"]').click()
    expect(page.locator("[data-act=apply]")).to_be_enabled(timeout=10000)
    page.screenshot(path=str(OUT / "graphique-dates-multiples.png"))
    page.locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")
    after = live_element(page, eid)
    assert len(after["content"]["series"]) == 3
    assert after["content"]["series"][0] == before["content"]["series"][0]
    old_binding = before["bindings"][0]
    assert next(b for b in after["bindings"] if b["bindingId"] == old_binding["bindingId"]) == old_binding
    new = [b for b in after["bindings"] if b["bindingId"] != old_binding["bindingId"]]
    assert [b["seriesId"] for b in new] == sids
    assert new[0]["dateRule"] != new[1]["dateRule"]
    assert st["points"] == sids
    page.locator('[data-ref="btnUndo"]').click()
    assert live_element(page, eid) == before
    page.locator('[data-ref="btnRedo"]').click()
    assert live_element(page, eid) == after
    assert save_reload(page, eid) == after
    (OUT / "graphique-resultats.json").write_text(json.dumps({"new_ids": sids, "rules": [b["dateRule"] for b in new], "old_series_preserved": True, "old_binding_preserved": True, "one_undo_redo_f5": True}, indent=2), encoding="utf-8")


def test_texte_individuel_date_interne_et_double_affichage(session219):
    page, st, url = session219
    pid, _ = page.evaluate(CREER, [[], END.isoformat()])
    page.goto(url + "/projets/" + pid)
    page.wait_for_function("window.TrameAtelier && TrameAtelier.courant()")
    creer_texte(page, pid)
    editer(page); selectionner(page, 3, 13)
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Données', exact=True).click()
    page.wait_for_selector('.dm-tdp[data-context=text][data-step=catalog]')
    search(page, "MXEF"); expand(page)
    ids = [s["seriesId"] for s in st["data"]["series"][:2]]
    for sid in ids:
        check(page, sid)
    expect(page.locator('[data-cs-series]:checked')).to_have_count(1)
    expect(page.locator('.dm-cs-tray')).to_contain_text('1 série(s)')
    page.locator('[data-input=catalog-search]').fill('')
    page.locator('[data-input=catalog-search]').press('Enter')
    for mode in ['categories', 'universes']:
        page.locator('[data-catalog-mode=' + mode + ']').click()
        expect(page.locator('[data-universe="@trame-date"]')).to_be_visible()
    page.locator('[data-universe="@trame-date"]').click()
    page.locator('.dm-tdp-foot [data-act=next]').click()
    page.wait_for_selector('.dm-tdp[data-step=dates]')
    assert not st['points']
