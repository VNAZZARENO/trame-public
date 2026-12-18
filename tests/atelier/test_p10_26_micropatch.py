"""P10-26 micro-patch — D1 (performances à deux bornes : création / sauvegarde / relecture / actualisation) et D2 (ancre PIT globale).
Résultats attendus calculés ICI, indépendamment du moteur (arithmétique sur la fixture : valeur(j) = 100 + mois + jour / 100, jours ouvrés)."""
import calendar
import datetime as dt
import json
import os
from pathlib import Path

import pytest

from banc_final_phase4 import final_scene  # noqa: F401
from test_phase5_sidebar_donnees import trame  # noqa: F401  (faux DataLoader : valeurs calculables)
from test_p10_26_modele_dates import charge

A, B = "2026-08-31", "2026-09-14"                       # deux dates de Paris contrôlées (lundis)
DEBUT = dt.date(2019, 1, 1)


def valeur(j):
    return round(100 + j.month + j.day / 100, 2)


def serie(jusqu_a):
    n = (jusqu_a - DEBUT).days
    return [{"date": (DEBUT + dt.timedelta(days=i)).isoformat(), "value": valeur(DEBUT + dt.timedelta(days=i))}
            for i in range(n + 1) if (DEBUT + dt.timedelta(days=i)).weekday() < 5]


POINTS = serie(dt.date(2026, 9, 14))


def moins_mois(j, n):                                  # règle fin de mois de TRAME, écrite indépendamment
    m = j.year * 12 + j.month - 1 - n
    y, mo = divmod(m, 12)
    mo += 1
    dernier = calendar.monthrange(y, mo)[1]
    fin = j.day == calendar.monthrange(j.year, j.month)[1]
    return dt.date(y, mo, dernier if fin else min(j.day, dernier))


def avant_ou_egal(j):                                  # dernière observation <= j (jours ouvrés)
    while j.weekday() > 4:
        j -= dt.timedelta(days=1)
    return j


def perf(d0, d1):
    return valeur(avant_ou_egal(d1)) / valeur(avant_ou_egal(d0)) - 1


def D(s):
    return dt.date.fromisoformat(s)


# nom, spec JS (champs de DM.dateSelection), bornes demandées attendues à A, à B
CAS = [
    ("1M->aujourd'hui", dict(startN=1, startU="m", endN=0, endU="d"), lambda t: (moins_mois(t, 1), t)),
    ("1M->J-3J", dict(startN=1, startU="m", endN=3, endU="d"), lambda t: (moins_mois(t, 1), t - dt.timedelta(days=3))),
    ("5A->1A", dict(startN=5, startU="y", endN=1, endU="y"), lambda t: (moins_mois(t, 60), moins_mois(t, 12))),
    ("YTD->aujourd'hui", dict(startN=0, startU="ytd", endN=0, endU="d"), lambda t: (dt.date(t.year - 1, 12, 31), t)),
    ("5J->aujourd'hui", dict(startN=5, startU="d", endN=0, endU="d"), lambda t: (t - dt.timedelta(days=5), t)),
]

JS_CYCLE = """([patch, points, a, b]) => {
  const DM = window.DeckMaker, DS = DM.dateSelection, PP = DM.periodPerformance;
  window.TRAME_PARIS_TODAY = a;
  const spec = Object.assign(DS.defaultSpec(), { perf: true, kind: 'rolling', preset: 'custom', threshold: 7 }, patch);
  const ev = DS.evaluate(spec, points, { frequency: 'daily' });
  const out = { errors: ev.errors, value: ev.value, performance: ev.performance || null, rules: ev.rules };
  if (ev.value === null) return out;
  const binding = { role: 'cell', seriesId: 's|X|NAV', dateRule: ev.rules.end || { kind: 'report' }, observation: ev.observation, performance: JSON.parse(JSON.stringify(ev.performance)) };
  const back = PP.specOf(binding);
  out.specBack = back ? { startN: back.startN, startU: back.startU, endN: back.endN, endU: back.endU, perf: back.perf, kind: back.kind } : null;
  const r1 = PP.resolve(binding, points, null, { metadata: { observationFrequency: 'daily' } });
  out.resolveA = r1.error ? { error: r1.error } : { value: r1.value, perf: r1.performance };
  window.TRAME_PARIS_TODAY = b;
  const r2 = PP.resolve(binding, points, null, { metadata: { observationFrequency: 'daily' } });
  out.resolveB = r2.error ? { error: r2.error } : { value: r2.value, perf: r2.performance };
  return out;
}"""


@pytest.mark.parametrize("nom,patch,bornes", CAS, ids=[c[0] for c in CAS])
def test_d1_cycle_deux_bornes_creation_relecture_actualisation(final_scene, nom, patch, bornes):  # noqa: F811
    p = charge(final_scene)
    r = p.evaluate(JS_CYCLE, [patch, POINTS, A, B])
    assert r["errors"] == [], (nom, r["errors"])
    d0, d1 = bornes(D(A))
    assert abs(r["value"] - perf(d0, d1)) < 1e-12                                                          # création
    assert r["performance"]["version"] == "level-return-2" and r["performance"]["anchor"] == A
    assert r["performance"]["start"]["requested"] == d0.isoformat() and r["performance"]["end"]["requested"] == d1.isoformat()
    assert r["specBack"] == {"startN": patch["startN"], "startU": patch["startU"], "endN": patch["endN"], "endU": patch["endU"], "perf": True, "kind": "rolling"}   # relecture : aucune borne variable devenue fixe
    assert "error" not in r["resolveA"] and abs(r["resolveA"]["value"] - r["value"]) < 1e-12                # recalcul identique
    e0, e1 = bornes(D(B))                                                                                  # actualisation à une seconde date Paris : mêmes bornes RELATIVES
    assert "error" not in r["resolveB"], r["resolveB"]
    assert abs(r["resolveB"]["value"] - perf(e0, e1)) < 1e-12
    assert r["resolveB"]["perf"]["startRule"] == r["performance"]["startRule"] and r["resolveB"]["perf"]["anchor"] == B


def test_d1_dates_fixes_horizon_historique_et_refus(final_scene):  # noqa: F811
    p = charge(final_scene)
    js = """([points, a]) => {
      const DM = window.DeckMaker, DS = DM.dateSelection, PP = DM.periodPerformance;
      window.TRAME_PARIS_TODAY = a; const md = { metadata: { observationFrequency: 'daily' } }, out = {};
      const src = { kind: 'price_level', currency: 'UNKNOWN', distributions: 'unknown', sameSeries: true };
      const leg = (period, end, s, e) => ({ role: 'cell', seriesId: 's', dateRule: end, performance: { version: 'level-return-1', period, source: src, maxAgeDays: 7,
          start: { requested: s, observed: s, value: 1 }, end: { requested: e, observed: e, value: 1 } } });
      let r = PP.resolve(leg('1M', { kind: 'report' }, '2026-07-31', a), points, null, md); out.v1Report = r.error ? r : { value: r.value, v: r.performance.version, rule: r.performance.startRule };
      r = PP.resolve(leg('1M', { kind: 'fixed', date: '2026-08-14' }, '2026-07-14', '2026-08-14'), points, null, md); out.v1Fixed = r.error ? r : { value: r.value, req: r.performance.start.requested };
      r = PP.resolve(leg('1M', { kind: 'offset', n: 3, unit: 'days' }, '2026-07-28', '2026-08-28'), points, null, md); out.v1Offset = r.error || null;
      const fx = DS.evaluate(Object.assign(DS.defaultSpec(), { kind: 'fixed', preset: 'custom', fixedStart: '2026-02-02', fixedEnd: '2026-02-27' }), points, {}); out.fixed = fx.value;
      const bd = DS.evaluate(Object.assign(DS.defaultSpec(), { kind: 'rolling', preset: 'custom', startN: 3, startU: 'd', endN: 10, endU: 'd' }), points, {}); out.inverted = bd.errors;
      const fu = DS.evaluate(Object.assign(DS.defaultSpec(), { kind: 'fixed', preset: 'custom', fixedStart: '2026-02-02', fixedEnd: '2026-09-30' }), points, {}); out.future = fu.errors;
      const zero = points.map(x => x.date === '2026-07-31' ? { date: x.date, value: 0 } : x);
      const zr = DS.evaluate(Object.assign(DS.defaultSpec(), { kind: 'rolling', preset: '1m', startN: 1, startU: 'm', endN: 0, endU: 'd' }), zero, {}); out.zero = zr.errors;
      return out; }"""
    r = p.evaluate(js, [POINTS, A])
    assert r["v1Report"]["v"] == "level-return-2" and r["v1Report"]["rule"] == {"kind": "offset", "n": 1, "unit": "months"}      # ancien horizon : relu, même signification, réécrit en v2
    assert abs(r["v1Report"]["value"] - perf(D("2026-07-31"), D(A))) < 1e-12
    assert r["v1Fixed"]["req"] == "2026-07-14" and abs(r["v1Fixed"]["value"] - perf(D("2026-07-14"), D("2026-08-14"))) < 1e-12   # fin fixe : début = recul depuis cette date fixe
    assert "non prise en charge" in r["v1Offset"]                                                    # v1 + fin décalée : refus explicite, jamais réinterprété
    assert abs(r["fixed"] - perf(D("2026-02-02"), D("2026-02-27"))) < 1e-12
    assert r["inverted"] and r["future"] and r["zero"] and "nulle" in r["zero"][0]


def test_d2_pit_global_reference_historique_ignoree_graphique_fin_fixe_conservee(final_scene):  # noqa: F811
    p = charge(final_scene)
    js = """([a, b]) => {
      const TD = window.DeckMaker.tableData, out = {};
      window.TRAME_PARIS_TODAY = a;
      out.ancienne = TD.requestedDate({ kind: 'offset', n: 3, unit: 'months', reference: '2026-06-30' }, '2026-06-30');   // ancienne liaison variable avec reference
      out.report = TD.requestedDate({ kind: 'report', reference: '2026-06-30' }, '2025-01-01');
      out.ytd = TD.requestedDate({ kind: 'ytd', reference: '2025-03-15' }, null);
      out.nouvelle = TD.requestedDate({ kind: 'offset', n: 5, unit: 'days' }, '2024-02-02');                                // reportingDate du projet sans effet
      out.fixe = TD.requestedDate({ kind: 'fixed', date: '2026-02-02' }, '2024-02-02');
      out.futur = TD.requestedDate({ kind: 'fixed', date: '2026-09-30' }, null);
      out.graphVariable = TD.chartPeriod({ kind: 'offset', n: 1, unit: 'years' }, '2025-01-01');                           // fin variable : Paris, pas le reporting
      out.graphFixe = TD.chartPeriod({ kind: 'offset', n: 1, unit: 'years', reference: '2026-03-31' }, '2025-01-01');      // fin FIXE explicite (P9-07) conservée
      window.TRAME_PARIS_TODAY = b;
      out.nouvelleB = TD.requestedDate({ kind: 'offset', n: 5, unit: 'days' }, null);
      out.fixeB = TD.requestedDate({ kind: 'fixed', date: '2026-02-02' }, null);
      out.ancienneB = TD.requestedDate({ kind: 'offset', n: 3, unit: 'months', reference: '2026-06-30' }, null);
      out.graphFixeB = TD.chartPeriod({ kind: 'offset', n: 1, unit: 'years', reference: '2026-03-31' }, null);
      out.depend = TD.dependsOnReporting({ role: 'cell', seriesId: 's', dateRule: { kind: 'offset', n: 1, unit: 'days', reference: '2026-06-30' } });
      return out; }"""
    r = p.evaluate(js, [A, B])
    assert r["ancienne"]["date"] == "2026-05-31" and r["ancienne"]["reference"] == A                      # 3 mois avant le 31/08, non avant le 30/06
    assert r["report"]["date"] == A and r["ytd"]["date"] == "2025-12-31"
    assert r["nouvelle"]["date"] == "2026-08-26" and r["fixe"]["date"] == "2026-02-02" and "postérieure" in r["futur"]["error"]
    assert r["graphVariable"] == {"start": "2025-08-31", "end": A}
    assert r["graphFixe"] == {"start": "2025-03-31", "end": "2026-03-31"} == r["graphFixeB"]              # graphique historique : date de fin fixe inchangée
    assert r["nouvelleB"]["date"] == "2026-09-09" and r["fixeB"]["date"] == "2026-02-02" and r["ancienneB"]["date"] == "2026-06-14"
    assert r["depend"] is True                                                                          # une ancienne reference n'exclut plus l'actualisation


# ---------------------------------------------------------------------------------------------- D5 + D1 dans la vraie sidebar
from test_phase5_sidebar_donnees import (ouvrir, sidebar, cellule, ouvrir_sidebar_clic_droit, relier, enregistrer_et_lire, tableau)  # noqa: E402,F401
from test_p10_26_sidebar_dates import horloge, ds, attendre_lecture, resultat, valider, lier_niveau  # noqa: E402


def test_d5_mode_initial_performances_et_modes_enregistres_conserves(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T", "lignes": 3, "colonnes": 3}])
    horloge(page, A)
    ouvrir_sidebar_clic_droit(page, ids[0])
    cellule(page, "L1C1").click(); relier(page, "ZZF01 XX"); attendre_lecture(page)             # nouveau lien : mode du POC = Performances ON
    assert ds(page, "perf").get_attribute("aria-checked") == "true" and resultat(page) == "+0,05 %"
    valider(page)
    cellule(page, "L2C1").click(); relier(page, "ZZF02 XX"); attendre_lecture(page)             # nouveau lien, passage immédiat sur OFF
    assert ds(page, "perf").get_attribute("aria-checked") == "true"
    ds(page, "perf").click(); attendre_lecture(page)
    assert resultat(page) == "208,26"
    valider(page)
    for nom, attendu in (("L1C1", "true"), ("L2C1", "false")):                                  # réouverture : le mode ENREGISTRÉ est conservé (jamais le défaut)
        cellule(page, nom).click()
        sidebar(page).locator("[data-act=dates]").click()
        page.wait_for_selector(".dm-ds [data-ds=perf]"); attendre_lecture(page)
        assert ds(page, "perf").get_attribute("aria-checked") == attendu, nom
        sidebar(page).locator("[data-act=cancel]").click(); page.wait_for_selector(".dm-tdp[data-step=grid]")
    j = enregistrer_et_lire(page, projet)
    par = {b["seriesId"].split("|")[1]: b for b in tableau(j, ids[0])["bindings"]}
    assert "performance" in par["ZZF01 XX"] and "performance" not in par["ZZF02 XX"] and par["ZZF02 XX"]["dateRule"] == {"kind": "offset", "n": 5, "unit": "days"}
    page.add_init_script(f"window.TRAME_PARIS_TODAY = '{A}'")                                  # F5 : modes conservés
    page.reload(); page.wait_for_selector(f"[data-dm-element-id='{ids[0]}']")
    ouvrir_sidebar_clic_droit(page, ids[0])
    cellule(page, "L2C1").click(); sidebar(page).locator("[data-act=dates]").click()
    page.wait_for_selector(".dm-ds [data-ds=perf]"); attendre_lecture(page)
    assert ds(page, "perf").get_attribute("aria-checked") == "false" and resultat(page) == "208,26"


def test_d1_ui_deux_bornes_relatives_sauvegarde_f5_actualisation(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T", "lignes": 2, "colonnes": 2}])
    horloge(page, A)
    ouvrir_sidebar_clic_droit(page, ids[0])
    cellule(page, "L1C1").click(); relier(page, "ZZF01 XX"); attendre_lecture(page)
    d = sidebar(page)
    d.locator("[data-ds-preset='custom']").click()                                              # début J-1M, fin J-3J
    d.locator("[data-ds-u='start']").select_option("m"); d.locator("[data-ds-n='start']").fill("1"); d.locator("[data-ds-n='start']").press("Tab")
    d.locator("[data-ds-n='end']").fill("3"); d.locator("[data-ds-n='end']").press("Tab")
    attendre_lecture(page)
    attendu = perf(D("2026-07-31"), D("2026-08-28"))
    assert resultat(page) == f"+{attendu * 100:.2f}".replace(".", ",") + " %"
    valider(page)
    j = tableau(enregistrer_et_lire(page, projet), ids[0])
    b = j["bindings"][0]
    assert b["dateRule"] == {"kind": "offset", "n": 3, "unit": "days"} and b["performance"]["startRule"] == {"kind": "offset", "n": 1, "unit": "months"}
    assert abs(j["content"]["rows"][0]["cells"]["c1"]["value"] - attendu) < 1e-12
    page.add_init_script(f"window.TRAME_PARIS_TODAY = '{A}'")                                  # F5 : la performance se relit (plus de « fin non prise en charge »)
    page.reload(); page.wait_for_selector(f"[data-dm-element-id='{ids[0]}']")
    ouvrir_sidebar_clic_droit(page, ids[0])
    cellule(page, "L1C1").click(); sidebar(page).locator("[data-act=dates]").click()
    page.wait_for_selector(".dm-ds [data-ds=perf]"); attendre_lecture(page)
    assert ds(page, "perf").get_attribute("aria-checked") == "true" and "Date de fin non prise en charge" not in sidebar(page).inner_text()
    assert d.locator("[data-ds-n='start']").input_value() == "1" and d.locator("[data-ds-n='end']").input_value() == "3"
    horloge(page, "2026-08-28")                                                                 # actualisation à une seconde date Paris : mêmes bornes relatives
    sidebar(page).locator("[data-act=cancel]").click(); page.wait_for_selector(".dm-tdp[data-step=grid]")
    cellule(page, "L1C1").click(); sidebar(page).locator("[data-act=dates]").click()
    page.wait_for_selector(".dm-ds [data-ds=perf]"); attendre_lecture(page)
    valider(page)
    j2 = tableau(enregistrer_et_lire(page, projet), ids[0])
    assert abs(j2["content"]["rows"][0]["cells"]["c1"]["value"] - perf(D("2026-07-28"), D("2026-08-25"))) < 1e-12
    assert j2["bindings"][0]["performance"]["startRule"] == {"kind": "offset", "n": 1, "unit": "months"} and j2["bindings"][0]["performance"]["anchor"] == "2026-08-28"
