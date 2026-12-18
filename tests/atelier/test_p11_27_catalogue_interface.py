"""P11-27 : vrai Workspace local, catalogue exclusivement synthétique intercepté."""
import copy
import json
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from trame import donnees
from test_panneau_donnees import _lancer_trame
from test_phase5_sidebar_donnees import CREER, ouvrir_sidebar_clic_droit, sidebar
from test_p6_batch02_textes import creer_texte, editer, selectionner


PROOFS = Path(os.environ.get("TRAME_P11_27_DIR", Path(__file__).resolve().parents[2] / "docs/verification/p11_27"))


def catalogue():
    labels = [("macro", "Global macro"), ("actions", "Actions détenues hors indice"),
              ("credit", "Crédit euro"), ("options", "Options Europe"), ("acme", "Données Acme AM"),
              ("quant", "Recherche quantitative"), ("bench", "Benchmarks des fonds (ex benchmarks_bbg.xlsx)"),
              ("new", "Univers synthétique non classé"), ("empty", "S&P 500")]
    series = []
    for uid, label in labels[:-1]:
        series.append({"seriesId": uid + "|ZZINDEX Index|PX_LAST", "universeId": uid,
                       "ticker": "ZZINDEX Index", "field": "PX_LAST", "label": "Indice fictif · PX_LAST",
                       "description": "Série synthétique " + uid, "isMock": True, "universeLabels": [],
                       "metadata": {"currency": None, "unit": None, "observationFrequency": "daily",
                                    "updateFrequency": "daily", "coverageStart": "2020-01-01",
                                    "coverageEnd": "2026-11-27", "lastRefreshAt": None,
                                    "source": "Fixture " + uid, "dataStatus": "up_to_date"}, "samplePoints": []})
    total = copy.deepcopy(series[0])
    total.update(seriesId="macro|ZZINDEX Index|TOT_RETURN_INDEX_GROSS_DVDS", field="TOT_RETURN_INDEX_GROSS_DVDS", label="Indice fictif total return")
    series.append(total)
    universes = [{"universeId": uid, "label": label, "description": "Univers synthétique " + uid,
                  "seriesCount": sum(s["universeId"] == uid for s in series), "catalogueStatus": "ready",
                  "coverageStart": "2020-01-01", "coverageEnd": "2026-11-27", "lastUpdateAt": None,
                  "updateStatus": "up_to_date", "isMock": True, "labels": []} for uid, label in labels]
    return {"series": series, "universes": universes, "classification": donnees.classification(),
            "sync": {"status": "ready", "lastSuccessAt": "2026-12-04T12:00:00", "error": None}, "lu_le": "2026-12-04T12:00:00"}


@pytest.fixture(scope="module")
def local(tmp_path_factory):
    server, url = _lancer_trame(tmp_path_factory.mktemp("p11_27"), "http://127.0.0.1:9/api")
    yield url
    server.should_exit = True


@pytest.fixture
def session(navigateur, local):
    context = navigateur.new_context(viewport={"width": 1600, "height": 1000})
    context.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test P11-27')); window.TRAME_PARIS_TODAY='2026-11-27';")
    page = context.new_page()
    state = {"data": catalogue(), "calls": [], "points": [], "pending": [], "hold": False, "outage": False}
    errors, excel = [], []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.on("request", lambda r: excel.append(r.url) if "/api/excel" in r.url else None)

    def respond(route):
        state["calls"].append(route.request.url)
        if state["hold"]:
            state["pending"].append(route)
        elif state["outage"]:
            route.fulfill(status=503, json={"detail": "Panne synthétique"})
        else:
            route.fulfill(json=state["data"])

    page.route("**/api/donnees/catalogue*", respond)

    def points(route):
        state["points"].append(route.request.url)
        route.fulfill(json={"points": [{"date": "2026-11-26", "value": 100.0}, {"date": "2026-11-27", "value": 101.0}]})

    page.route("**/api/donnees/points*", points)
    page.goto(local + "/donnees")
    page.wait_for_selector("[data-cs-universe]")   # V228 : depuis V219 la page Données affiche la vue groupée (plus de lignes .dm-catalog-urow)
    yield page, state, local
    context.close()
    assert not errors, errors
    assert not excel, excel


def snapshot(page):
    return page.evaluate("JSON.stringify(TrameAtelier.courant().getProject())")


def choose_mode(page, mode):
    page.locator("[data-catalog-mode=" + mode + "]").click()


def navigate(page, path):
    page.locator("[data-catalog-path]").evaluate_all("(nodes,p) => nodes.find(n=>n.getAttribute('data-catalog-path')===JSON.stringify(p)).click()", path)


def test_workspace_non_bloquant_deux_vues_recherche_selection_et_cache(session):
    page, st, url = session
    pid, ids = page.evaluate(CREER, [[{"nom": "Tableau synthétique P11-27", "lignes": 2, "colonnes": 2}], "2026-11-27"])
    # Ancienne liaison : sa valeur et son identité doivent survivre à toute navigation.
    page.evaluate("""async([pid,eid])=>{
      const p=await(await fetch('api/projets/'+pid)).json(), e=p.slides[0].elements.find(e=>e.elementId===eid);
      e.bindings=[{bindingId:'ancienne',role:'cell',label:'Ancienne liaison',seriesId:'macro|ZZINDEX Index|PX_LAST',universeId:'macro',dateRule:{kind:'fixed',date:'2026-11-27'}}];
      e.content.rows[1].cells.c2={value:123.45,bindingId:'ancienne'};
      const r=await fetch('api/projets/'+pid,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
      if(!r.ok)throw Error(await r.text());
    }""", [pid, ids[0]])
    st["hold"] = True
    page.goto(url + "/projets/" + pid, wait_until="domcontentloaded")
    page.wait_for_selector(".dm-workspace-slide", timeout=2000)
    page.wait_for_function("window.TrameAtelier && TrameAtelier.courant()", timeout=2000)
    assert st["pending"], "Le Workspace doit être monté avant la réponse du catalogue."
    assert not st["points"]
    st["hold"] = False
    for route in st["pending"]:
        route.fulfill(json=st["data"])
    st["pending"].clear()
    page.evaluate("TrameAtelier.chargerCatalogue()")
    before = snapshot(page)
    calls = len(st["calls"])
    ouvrir_sidebar_clic_droit(page, ids[0])
    sidebar(page).locator(".dm-tdp-cell").first.click()
    sidebar(page).locator("[data-act=link]").click()
    page.wait_for_selector(".dm-tdp[data-step=catalog] [data-universe=macro]")
    expect(page.locator("[data-catalog-mode=universes]")).to_have_attribute("aria-pressed", "true")
    assert page.locator("[data-universe=empty]").count() == 0
    expect(page.locator("[data-universe=macro]")).to_contain_text("Univers synthétique macro")
    page.screenshot(path=str(PROOFS / "workspace-univers-clair.png"))
    choose_mode(page, "categories")
    expect(page.locator(".dm-cnav-tile")).to_have_count(7)
    navigate(page, ["macro"])
    navigate(page, ["macro", "eco"])
    navigate(page, ["macro", "eco", "macro"])
    expect(page.locator(".dm-tdp-results [data-series]")).to_have_count(2)
    search = page.locator("[data-input=catalog-search]")
    search.fill("ZZINDEX")
    search.press("Enter")
    expect(page.locator(".dm-tdp-results [data-series]")).to_have_count(9)
    result_ids = page.locator(".dm-tdp-results [data-series]").evaluate_all("ns=>ns.map(n=>n.dataset.series)")
    page.locator(".dm-tdp-results [data-series]").first.click()
    chosen = page.locator(".dm-tdp-results .is-chosen").get_attribute("data-series")
    choose_mode(page, "universes")
    expect(search).to_have_value("ZZINDEX")
    expect(page.locator(".dm-tdp-results .is-chosen")).to_have_attribute("data-series", chosen)
    assert page.locator(".dm-tdp-results [data-series]").evaluate_all("ns=>ns.map(n=>n.dataset.series)") == result_ids
    search.fill("^ZZINDEX")
    page.locator("[data-input=catalog-regex]").check()
    expect(page.locator(".dm-tdp-results [data-series]")).to_have_count(9)
    choose_mode(page, "categories")
    expect(search).to_have_value("^ZZINDEX")
    expect(page.locator(".dm-tdp-results .is-chosen")).to_have_attribute("data-series", chosen)
    search.fill("^Global macro$")
    search.press("Enter")
    expect(page.locator(".dm-tdp-results [data-series]")).to_have_count(2)
    page.locator("[data-input=catalog-regex]").uncheck()
    search.fill("")
    search.press("Enter")
    navigate(page, [])
    page.evaluate("document.documentElement.setAttribute('data-theme','dark')")
    page.screenshot(path=str(PROOFS / "workspace-categories-sombre.png"))
    choose_mode(page, "universes")
    page.screenshot(path=str(PROOFS / "workspace-univers-sombre.png"))
    choose_mode(page, "categories")
    assert len(st["calls"]) == calls and not st["points"]
    assert snapshot(page) == before
    expect(page.locator('[data-ref="btnUndo"]')).to_be_disabled()
    # Fermeture/réouverture : préférence conservée et pas de resynchronisation.
    sidebar(page).locator("[data-act=close]").click()
    ouvrir_sidebar_clic_droit(page, ids[0])
    sidebar(page).locator(".dm-tdp-cell").first.click()
    sidebar(page).locator("[data-act=link]").click()
    expect(page.locator("[data-catalog-mode=categories]")).to_have_attribute("aria-pressed", "true")
    expect(page.locator(".dm-cnav-tile")).to_have_count(7)
    assert len(st["calls"]) == calls
    assert snapshot(page) == before
    metrics = {"catalogue_requests": calls, "requests_after_toggles_and_reopen": len(st["calls"]), "history_requests": len(st["points"]), "global_result_ids": result_ids, "selected_id": chosen, "project_unchanged": True}
    (PROOFS / "mesures-workspace.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")


def test_texte_date_interne_accessible_dans_les_deux_vues(session):
    page, st, url = session
    pid, _ = page.evaluate(CREER, [[], "2026-11-27"])
    page.goto(url + "/projets/" + pid)
    page.wait_for_function("window.TrameAtelier && TrameAtelier.courant()")
    creer_texte(page, pid)
    before = snapshot(page)
    editer(page)
    selectionner(page, 3, 13)
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Données', exact=True).click()
    page.wait_for_selector('.dm-tdp[data-context=text][data-step=catalog]')
    date = page.locator('[data-universe="@trame-date"]')
    expect(date).to_be_visible()
    calls = len(st["calls"])
    choose_mode(page, "categories")
    expect(date).to_be_visible()
    choose_mode(page, "universes")
    expect(date).to_be_visible()
    assert len(st["calls"]) == calls
    assert snapshot(page) == before


def test_consultation_actualisation_panne_reapparition_et_preference(session):
    page, st, _ = session
    choose_mode(page, "categories")
    expect(page.locator(".dm-cnav-tile")).to_have_count(7)
    navigate(page, ["macro"])
    page.evaluate("document.documentElement.setAttribute('data-theme','light')")
    page.screenshot(path=str(PROOFS / "consultation-categories-clair.png"))
    # Une série auparavant absente arrive : réapparition après actualisation explicite seulement.
    st["data"]["series"].append({**copy.deepcopy(st["data"]["series"][0]), "seriesId": "empty|ZZNEW Index|PX_LAST", "universeId": "empty", "ticker": "ZZNEW Index"})
    st["data"]["universes"][-1]["seriesCount"] = 1
    page.locator("#actualiser").click()
    choose_mode(page, "universes")
    expect(page.locator("[data-dm-universe-id=empty]").first).to_be_visible()
    st["outage"] = True
    before_ids = page.evaluate("TrameAtelier.chargerCatalogue().then(c=>c.series.map(s=>s.seriesId))")
    page.locator("#actualiser").click()
    expect(page.locator(".dm-cnav-status")).to_contain_text("Catalogue en cache")
    assert page.evaluate("TrameAtelier.chargerCatalogue().then(c=>c.series.map(s=>s.seriesId))") == before_ids
    page.screenshot(path=str(PROOFS / "consultation-panne-cache.png"))
    calls = len(st["calls"])
    choose_mode(page, "categories")
    expect(page.locator(".dm-cnav-tile")).to_have_count(7)
    choose_mode(page, "universes")
    assert len(st["calls"]) == calls
    st["outage"] = False
    page.locator("#actualiser").click()
    expect(page.locator(".dm-cnav-status")).to_contain_text("Catalogue chargé")
    choose_mode(page, "categories")
    page.reload()
    expect(page.locator("[data-catalog-mode=categories]")).to_have_attribute("aria-pressed", "true")


def test_panne_partielle_et_selection_graphique_avec_deux_vues(session):
    page, st, url = session
    # L'univers sans série connue en erreur reste visible dans les deux modes.
    st["data"]["universes"][-1].update(catalogueStatus="error", updateStatus="error")
    st["data"]["sync"].update(status="partial", error="Univers synthétique indisponible")
    page.locator("#actualiser").click()
    expect(page.locator("[data-dm-universe-id=empty]").first).to_be_visible()
    choose_mode(page, "categories")
    navigate(page, ["actions"])
    navigate(page, ["actions", "us"])
    expect(page.locator(".dm-cnav-tile")).to_contain_text("Indisponible")
    # Vrai composant graphique, même catalogue et moteur de sélection.
    pid, ids = page.evaluate(CREER, [[{"graphique": True}], "2026-11-27"])
    page.goto(url + "/projets/" + pid)
    page.wait_for_function("window.TrameAtelier && TrameAtelier.courant()")
    page.locator('.dm-workspace-slide [data-dm-element-id="' + ids[0] + '"]').click(button="right")
    page.locator('.dm-workspace-menu__label').filter(has_text="Ouvrir Données").click()
    page.wait_for_selector(".dm-cdp")
    page.locator(".dm-cdp [data-act=link]").click()
    page.wait_for_selector("[data-input=catalog-search]")
    page.locator("[data-input=catalog-search]").fill("ZZINDEX")
    page.locator("[data-input=catalog-search]").press("Enter")
    expect(page.locator(".dm-tdp-results [data-series]")).to_have_count(9)
    page.locator(".dm-tdp-results [data-series]").first.click()
    sid = page.locator(".is-chosen[data-series]").get_attribute("data-series")
    calls = len(st["calls"])
    choose_mode(page, "universes")
    expect(page.locator(".is-chosen[data-series]")).to_have_attribute("data-series", sid)
    assert len(st["calls"]) == calls
