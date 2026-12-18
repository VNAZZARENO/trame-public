"""P5-22: mixed synthetic presentation, atomic reporting refresh and protected manual data."""
import copy
import json
from urllib.parse import parse_qs, urlparse

import pytest
from playwright.sync_api import expect
from test_phase5_sidebar_donnees import (
    ouvrir, trame, sidebar, ouvrir_sidebar_clic_droit, cellule, enregistrer_et_lire, tableau,
)  # noqa: F401


SEED = """async ([pid,ids]) => {
  const U=DeckMaker.utils,p=await (await fetch('api/projets/'+pid)).json();
  const tables=ids.map(id=>p.slides[0].elements.find(e=>e.elementId===id));
  const set=(e,row,col,ticker,rule,value,requested,universe='fixture_fonds',field='NAV')=>{
    const bindingId=e.elementId+'-'+row+'-'+col;
    const b={bindingId,role:'cell',label:row+'/'+col,seriesId:universe+'|'+ticker+'|'+field,universeId:universe};
    if(rule){b.dateRule=rule;b.observation={requested,observed:requested};}
    e.bindings.push(b);e.content.rows.find(r=>r.rowKey===row).cells[col]={value,bindingId};
  };
  set(tables[0],'r1','c1','ZZF01 XX',{kind:'report'},108.31,'2026-08-31');
  set(tables[0],'r1','c2','ZZF04 XX',{kind:'fixed',date:'2026-06-30'},406.3,'2026-06-30');
  set(tables[0],'r2','c1','ZZF05 XX',{kind:'report',reference:'2026-05-29'},505.29,'2026-05-29');
  set(tables[0],'r2','c2','ZZF02 XX',null,777,null);
  set(tables[1],'r1','c1','ZZHOT XX',{kind:'offset',n:1,unit:'months'},202607,'2026-07-31','fixture_hotel','nuitees');
  set(tables[2],'r1','c1','ZZF03 XX',{kind:'report'},308.31,'2026-08-31');
  tables[1].content.rows[1].cells.c2.value='Note manuelle';
  tables[3].content.rows[0].cells.c1.value=999;
  tables[3].content.rows[0].cells.c2.value='MANUEL';
  tables.forEach(e=>{e.style.cellStyles={r1:{c1:{color:'#123456',format:{kind:'currency',decimals:3,currency:'EUR'}}}};});
  const linked=U.createElement('chart'),manual=U.createElement('chart');
  linked.name='Graphique lie sans regle temporelle';manual.name='Graphique manuel';
  linked.layout={x:.05,y:.52,width:.4,height:.4,rotation:0};manual.layout={x:.55,y:.52,width:.4,height:.4,rotation:0};
  linked.bindings[0].seriesId='fixture_fonds|ZZF07 XX|NAV';linked.bindings[0].universeId='fixture_fonds';
  const second=U.createBlankProject().slides[0];second.name='Autre slide';second.elements=[tables[2],tables[3]];
  p.slides[0].elements=[tables[0],tables[1],linked,manual];p.slides.push(second);
  const result=await fetch('api/projets/'+pid,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
  if(!result.ok)throw Error(await result.text());
}"""


def mixed(ouvrir):
    page, pid, ids = ouvrir([{"nom": name, "lignes": 2, "colonnes": 2} for name in ["VL", "AUM", "Indices", "Tableau manuel"]])
    page.evaluate(SEED, [pid, ids])
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids[0]}']")
    before = enregistrer_et_lire(page, pid)
    return page, pid, ids, before


def change_reporting(page, eid, selection="L1C1"):
    ouvrir_sidebar_clic_droit(page, eid)
    cellule(page, selection).click()
    sidebar(page).locator("[data-act=dates]").click()
    date = sidebar(page).locator("[data-input=report-date]")
    date.fill("2026-07-31")
    date.dispatch_event("change")
    expect(sidebar(page).locator("[data-act=apply]")).to_be_enabled()


def expected_refresh(before, ids):
    expected = copy.deepcopy(before)
    expected["reportingDate"] = "2026-07-31"
    for eid, value, requested in [(ids[0], 107.31, "2026-07-31"), (ids[1], 202606, "2026-06-30"), (ids[2], 307.31, "2026-07-31")]:
        e = tableau(expected, eid)
        cell = next(r for r in e["content"]["rows"] if r["rowKey"] == "r1")["cells"]["c1"]
        cell["value"] = value
        next(b for b in e["bindings"] if b["bindingId"] == cell["bindingId"])["observation"] = {"requested": requested, "observed": requested}
    return expected


def same_content(actual, expected):
    assert actual["reportingDate"] == expected["reportingDate"]
    assert actual["slides"] == expected["slides"], "Only the three dependent cells/observations may change; all sources, IDs, styles, structures and charts remain exact."


@pytest.mark.skip(reason="P10-26 (D2/D3) : scénario piloté par le champ « date du reporting » (data-input=report-date) de l’ancienne étape Dates, supprimé par l’ancre PIT Paris ; garantie moteur d’actualisation atomique couverte par test_p5_reporting_commit (API) ; voir rapport micro-patch § D3")
@pytest.mark.parametrize("selection", ["L1C1", "L1C2", "L2C2"])
def test_reporting_mixte_atomique_sources_fixes_manuels_historique_f5(ouvrir, selection):
    page, pid, ids, before = mixed(ouvrir)
    # P6-22 : en Repérage ON, le vérificateur de statuts relit (lecture seule) les séries des graphiques. Ce test porte sur
    # le recalcul collectif du reporting : Repérage OFF pour que toute lecture observée vienne de ce recalcul.
    if page.locator("[data-ref=btnDetect]").get_attribute("aria-checked") == "true":
        page.locator("[data-ref=btnDetect]").click()
    reads = []
    page.on("request", lambda r: reads.append(parse_qs(urlparse(r.url).query).get("serie", [""])[0]) if "/donnees/points?" in r.url and "periodicite=brute" in r.url else None)
    change_reporting(page, ids[0], selection)
    # Start-of-operation reads of selected fixed/legacy cells precede the date edit.
    sidebar(page).locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    after = enregistrer_et_lire(page, pid)
    same_content(after, expected_refresh(before, ids))
    assert "fixture_fonds|ZZF07 XX|NAV" not in reads, "No temporal support invented for linked charts."
    page.locator("[data-ref=btnUndo]").click()
    same_content(enregistrer_et_lire(page, pid), before)
    page.locator("[data-ref=btnRedo]").click()
    same_content(enregistrer_et_lire(page, pid), after)
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids[0]}']")
    same_content(enregistrer_et_lire(page, pid), after)


@pytest.mark.skip(reason="P10-26 (D2/D3) : scénario piloté par le champ « date du reporting » (data-input=report-date) de l’ancienne étape Dates, supprimé par l’ancre PIT Paris ; garantie moteur d’actualisation atomique couverte par test_p5_reporting_commit (API) ; voir rapport micro-patch § D3")
@pytest.mark.parametrize("failure", ["missing_second", "stale_second", "stale_latest", "outage_third"])
def test_reporting_echec_aucune_application_partielle(ouvrir, failure):
    page, pid, ids, before = mixed(ouvrir)
    if failure == "stale_latest":
        candidate = copy.deepcopy(before)
        binding = tableau(candidate, ids[1])["bindings"][0]
        binding["dateRule"] = {"kind": "latest"}
        binding["observation"]["requested"] = "2026-08-31"
        result = page.request.put(page.url.split("/projets/")[0] + "/api/projets/" + pid,
                                  data={"projet": candidate, "auteur": "Test", "base": candidate["trame"]["revision"]})
        assert result.ok
        page.reload()
        page.wait_for_selector(f"[data-dm-element-id='{ids[0]}']")
        before = enregistrer_et_lire(page, pid)
    ticker = "ZZF03 XX" if failure == "outage_third" else "ZZHOT XX"

    def fail(route):
        series = parse_qs(urlparse(route.request.url).query).get("serie", [""])[0]
        if ticker not in series:
            return route.continue_()
        if failure == "outage_third":
            return route.fulfill(status=503, content_type="application/json", body=json.dumps({"detail": "Panne synthetique"}))
        point = {"date": "2020-01-01", "value": 123} if failure.startswith("stale") else {"date": "2026-06-30", "value": None}
        route.fulfill(status=200, content_type="application/json", body=json.dumps({"points": [point]}))

    page.route("**/api/donnees/points?*", fail)
    change_reporting(page, ids[0])
    expect(sidebar(page).locator("[data-extra]")).to_contain_text("Validation impossible")
    expect(sidebar(page).locator("[data-extra]")).to_contain_text("Indices" if failure == "outage_third" else "AUM")
    expect(sidebar(page).locator("[data-extra]")).to_contain_text("L1C1")
    sidebar(page).locator("[data-act=preview]").click()
    sidebar(page).locator("[data-act=apply]").click()
    assert sidebar(page).get_attribute("data-step") == "dates"
    same_content(enregistrer_et_lire(page, pid), before)
    expect(page.locator("[data-ref=btnUndo]")).to_be_disabled()
    page.keyboard.press("Control+z")
    same_content(enregistrer_et_lire(page, pid), before)
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids[0]}']")
    same_content(enregistrer_et_lire(page, pid), before)


def test_catalogue_reessayer_apres_panne(ouvrir):
    page, _, ids = ouvrir([{"nom": "Manuel", "lignes": 2, "colonnes": 2}])
    down = [True]
    page.route("**/api/donnees/catalogue*", lambda r: r.fulfill(status=503, content_type="application/json", body='{"detail":"Panne catalogue synthetique"}') if down[0] else r.continue_())
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids[0]}']")
    ouvrir_sidebar_clic_droit(page, ids[0])
    cellule(page, "L1C1").click()
    sidebar(page).locator("[data-act=link]").click()
    expect(sidebar(page).locator("[data-act=retry]")).to_be_visible()
    down[0] = False
    sidebar(page).locator("[data-act=retry]").click()
    expect(sidebar(page).locator("[data-input=catalog-search]")).to_be_visible()
    sidebar(page).locator("[data-input=catalog-search]").fill("ZZF01 XX")
    sidebar(page).locator("[data-input=catalog-search]").press("Enter")
    expect(sidebar(page).locator(".dm-tdp-results tr[data-series]").first).to_be_visible()
    assert sidebar(page).locator("[data-act=retry]").count() == 0
