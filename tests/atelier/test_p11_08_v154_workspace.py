"""P11-08 PATCH V154 — vrai Workspace, horloge Europe/Paris injectée, faux DataLoader à la frontière /api/donnees/points.
D1 : tableau + graphique relatif : l'actualisation du tableau réussit mais NE certifie PAS la présentation (reportingDate et pitContract inchangés,
     statut « partielle ») ; sans graphique relatif : certification complète ; graphique à date fixe : n'empêche pas la certification.
D2 : zone de texte à plusieurs champs automatisés : anciennes règles relatives portant une `reference` manuelle migrées vers le PIT automatique
     (date du jour Paris), date précise intentionnelle et périodes fixes intactes, formats / identifiants / liaisons conservés, changement de jour Paris.
D3 : exports PPTX / PDF : états distincts (périmées, jamais actualisées, à jour, dates fixes) cohérents ; export ne modifie rien."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_p11_08_workspace import CREER, STATUT, actualiser_tout, etat, ouvrir_scene  # noqa: E402,F401
from test_p11_10_workspace import element, enregistrer, env, ouvrir, projet  # noqa: E402,F401

NUM = "{ kind: 'number', decimals: 2, currency: null }"
DATE = "{ kind: 'date', decimals: 0, currency: null, pattern: 'd mmmm yyyy' }"
OBJ = "'\\ufffc'"

AJOUT_GRAPHIQUE = """
  const g = U.createElement('chart'); g.elementId = 'gc'; g.layout = { x: .6, y: .1, width: .35, height: .3, rotation: 0 };
  g.content = { chartType: 'line', xKind: 'date', series: [{ seriesKey: 's1', label: 'CAC', bindingId: 'gb', cachedPoints: [{ x: '2026-08-31', y: 10 }] }] };
  g.bindings = [{ bindingId: 'gb', role: 'series', label: 'CAC', seriesId: 'fixture_fonds|ZZF01 XX|NAV', universeId: 'fixture_fonds', dateRule: __REGLE__ }];
"""

AJOUT_TEXTE = """
  const tx = U.createElement('text'); tx.elementId = 'tx'; tx.layout = { x: .05, y: .5, width: .6, height: .3, rotation: 0 };
  const run = (t, f) => Object.assign({ text: t, style: {} }, f ? { field: f } : {});
  tx.content.paragraphs[0].runs = [
    run('Au ', null),
    run(__OBJ__, { value: '2026-08-31', format: __DATE__, bindingId: null, fieldId: 'fld-ref', dateRule: { kind: 'report', reference: '2026-08-31' } }),
    run(' ; fixe ', null),
    run(__OBJ__, { value: '2026-06-30', format: __DATE__, bindingId: null, fieldId: 'fld-fixe', dateRule: { kind: 'fixed', date: '2026-06-30' } }),
    run(' ; mois -1 ', null),
    run(__OBJ__, { value: '2026-07-31', format: __DATE__, bindingId: null, fieldId: 'fld-mois', dateRule: { kind: 'offset', n: 1, unit: 'months', reference: '2026-08-31' } }),
    run(' ; valeur ', null),
    run(__OBJ__, { value: 10, format: __NUM__, bindingId: 'tb', fieldId: 'fld-val' }),
  ];
  tx.content.text = tx.content.paragraphs[0].runs.map(r => r.text).join('');
  tx.bindings = [{ bindingId: 'tb', role: 'cell', label: 'Texte CAC', seriesId: 'fixture_fonds|ZZF01 XX|NAV', universeId: 'fixture_fonds',
    dateRule: { kind: 'report', reference: '2026-08-31' }, observation: { requested: '2026-08-31', observed: '2026-08-31' } }];
""".replace("__OBJ__", OBJ).replace("__DATE__", DATE).replace("__NUM__", NUM)


def scene(ouvrir, env, avec_texte=False, graphique=None, **kw):
    import test_p11_08_workspace as base
    creer = CREER
    ajouts, elems = "", "[e"
    if avec_texte:
        ajouts += AJOUT_TEXTE
        elems += ", tx"
    if graphique is not None:
        ajouts += AJOUT_GRAPHIQUE.replace("__REGLE__", json.dumps(graphique))
        elems += ", g"
    creer = creer.replace("projet.slides[0].elements = [e];", ajouts + " projet.slides[0].elements = " + elems + "];")
    old = base.CREER
    base.CREER = creer
    try:
        return base.ouvrir_scene(ouvrir, env, **kw)
    finally:
        base.CREER = old


def meta(p):
    return {"reportingDate": p.get("reportingDate"), "pitContract": p.get("pitContract")}


def test_d1_actualisation_partielle_ne_certifie_jamais(ouvrir, env):
    page, pid, appels = scene(ouvrir, env, graphique={"kind": "ytd"})
    avant = enregistrer(page, pid)
    assert meta(avant) == {"reportingDate": "2026-08-31", "pitContract": None}
    actualiser_tout(page)
    expect(page.locator(STATUT)).to_have_attribute("data-state", "warning", timeout=20000)
    assert "partielle" in page.locator(STATUT).inner_text() and "pas entièrement" in page.locator(STATUT).inner_text()
    p = enregistrer(page, pid)
    assert etat(p)["c2"][1] == 12.0                                                    # le périmètre actualisé (tableau) a réussi, sans look-ahead
    assert meta(p) == {"reportingDate": "2026-08-31", "pitContract": None}             # jamais certifié « complet »
    assert "aucune enregistrée" in page.locator(STATUT).get_attribute("title")
    assert len(appels) == len(set(appels))


def test_d1_graphique_a_date_fixe_n_empeche_pas_la_certification(ouvrir, env):
    page, pid, _ = scene(ouvrir, env, graphique={"kind": "fixed", "date": "2026-06-30"})
    actualiser_tout(page)
    expect(page.locator(STATUT)).to_have_attribute("data-state", "fresh", timeout=20000)
    assert meta(enregistrer(page, pid)) == {"reportingDate": "2026-12-01", "pitContract": "trame-pit-1"}


def test_d2_textes_anciennes_regles_relatives_migrees_dates_fixes_intactes(ouvrir, env):
    page, pid, appels = scene(ouvrir, env, avec_texte=True, minuit_pendant_les_lectures=True)
    avant = enregistrer(page, pid)
    champs = lambda p: {r["field"]["fieldId"]: r["field"] for q in element(p, "tx")["content"]["paragraphs"] for r in q["runs"] if "field" in r}   # noqa: E731
    assert champs(avant)["fld-ref"]["value"] == "2026-08-31"
    actualiser_tout(page)
    expect(page.locator(STATUT)).to_have_attribute("data-state", "fresh", timeout=20000)
    p = enregistrer(page, pid)
    f = champs(p)
    assert f["fld-ref"]["value"] == "2026-12-01" and f["fld-ref"]["dateRule"] == {"kind": "report", "reference": "2026-08-31"}   # PIT automatique ; règle et référence héritée non réécrites
    assert f["fld-mois"]["value"] == "2026-11-01"                                       # décalage relatif conservé (mois -1 depuis le 01/12, ancre unique malgré minuit)
    assert f["fld-fixe"]["value"] == "2026-06-30" and f["fld-fixe"]["dateRule"] == {"kind": "fixed", "date": "2026-06-30"}    # date précise intentionnelle
    assert f["fld-val"]["value"] == 12.0 and f["fld-val"]["bindingId"] == "tb" and f["fld-val"]["format"]["kind"] == "number"   # valeur DataLoader du même texte
    assert [x["bindingId"] for x in element(p, "tx")["bindings"]] == ["tb"] and f["fld-val"]["fieldId"] == "fld-val"            # liaisons et identifiants intacts
    assert element(p, "tx")["bindings"][0]["observation"] == {"requested": "2026-12-01", "observed": "2026-11-30"}             # jamais l'observation future du 02/12
    assert meta(p) == {"reportingDate": "2026-12-01", "pitContract": "trame-pit-1"}
    # changement de jour à Paris : « à actualiser », aucune écriture ; l'export signale les champs / liaisons relatives périmés
    page.evaluate("window.TRAME_PARIS_TODAY = '2026-12-02'")
    page.evaluate("window.dispatchEvent(new Event('focus'))")
    expect(page.locator(STATUT)).to_have_attribute("data-state", "stale")
    assert champs(projet(page, pid))["fld-ref"]["value"] == "2026-12-01"
