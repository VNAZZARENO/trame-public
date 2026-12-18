"""P5-03 (décisions du 28/10) — migration des tableaux sans en-tête : parité contrats.js / poc2.py.

A1 : en-tête affiché → vraie 1re ligne, styles explicites (même rendu) ; A2 : bandes → fonds de ligne explicites ;
A3 : en-tête masqué → intitulés gardés dans columns[].header, non affichés. Données 100 % synthétiques.
"""
from __future__ import annotations

import copy

from conftest import fixture
from trame import poc2, projets


def _projet(*tables, version="poc-2"):
    p = copy.deepcopy(fixture("poc2_complet.json"))
    p["schemaVersion"] = version
    p["slides"] = [{"slideId": "sld-p5", "name": "P5", "background": None, "elements": list(tables)}]
    return p


def _table(eid, style, rows=None, merges=None, row_keys=("r1", "r2", "r3")):
    cols = [{"columnKey": "c1", "header": "Fonds"}, {"columnKey": "c2", "header": "Perf."}, {"columnKey": "c3", "header": ""}]
    rows = rows or [{"rowKey": k, "cells": {"c1": {"value": f"ZZ {k}", "bindingId": None},
                                            "c2": {"value": 1.5 if k != row_keys[0] else 4.2, "bindingId": "bnd-" + eid if k == row_keys[0] else None},
                                            "c3": {"value": None, "bindingId": None}}} for k in row_keys]
    content = {"columns": cols, "rows": rows}
    if merges:
        content["merges"] = merges
    base = {"fontFamily": "Calibri", "fontSizePt": 11, "bodyColor": "#101828", "borderColor": "#DFE4EA",
            "columnStyles": {c["columnKey"]: {"align": "left", "widthRatio": None, "format": {"kind": "text", "decimals": 0, "currency": None}} for c in cols}}
    base.update(style)
    return {"elementId": eid, "kind": "table", "name": eid, "description": None, "locked": False, "groupId": None,
            "layout": {"x": 0.1, "y": 0.1, "width": 0.4, "height": 0.3, "rotation": 0},
            "detection": {"detected": True, "origin": "pptx-import"},
            "bindings": [{"bindingId": "bnd-" + eid, "role": "cell", "label": "ZZ", "seriesId": "fixture_actions|ZZAP XX|PX_LAST", "universeId": "fixture_actions"}],
            "content": content, "style": base}


LEGACY = _table("t-legacy", {"headerBackground": "#0F2340", "headerColor": "#FFFFFF", "headerBold": False, "zebra": True,
                             "showHeader": True, "bodyBandBackground": "#EEF2F6",
                             "rowStyles": {"r2": {"background": "#FFF4CC", "heightPt": 20}},
                             "headerCellStyles": {"c2": {"fontSizePt": 14, "italic": True,
                                                         "borders": {"bottom": {"widthPt": 2, "dash": "solid", "color": "#B42318"}}}}},
                merges=[{"rowKey": "r2", "columnKey": "c3", "rowSpan": 2, "colSpan": 1}])
CACHE = _table("t-cache", {"headerBackground": "#1D4274", "headerColor": "#FFFFFF", "zebra": False, "showHeader": False})
R0_PRIS = _table("t-r0", {"showHeader": True}, row_keys=("r0", "r1"))
MODERNE = _table("t-moderne", {"showHeader": False, "zebra": False, "bodyBackground": "#FFFFFF"})


def _js(page, projet):
    return page.evaluate("p => DeckMaker.utils.migrateProject(p)", projet)


def test_parite_js_python_valeur_et_rapport(contrat):
    for version in ("poc-2", "poc-1"):
        p = _projet(LEGACY, CACHE, R0_PRIS, MODERNE, version=version)
        py, rapport = poc2.migrer(p)
        js = _js(contrat, p)
        assert js["ok"], js
        assert js["value"] == py
        assert js["report"]["changes"] == rapport["changes"]


def test_rendu_attendu_a1_a2_a3():
    sortie = {e["elementId"]: e for e in poc2.migrer(_projet(LEGACY, CACHE, R0_PRIS, MODERNE))[0]["slides"][0]["elements"]}
    t = sortie["t-legacy"]
    assert [r["rowKey"] for r in t["content"]["rows"]] == ["r0", "r1", "r2", "r3"]
    assert t["content"]["rows"][0]["cells"] == {"c1": {"value": "Fonds", "bindingId": None}, "c2": {"value": "Perf.", "bindingId": None},
                                                "c3": {"value": "", "bindingId": None}}
    rs, cs = t["style"]["rowStyles"], t["style"]["cellStyles"]
    assert rs["r0"] == {"background": "#0F2340", "color": "#FFFFFF", "bold": False, "heightPt": 21.55}   # 14 pt × 1,2 + 4,75
    assert cs["r0"]["c2"]["italic"] is True and cs["r0"]["c2"]["borders"]["bottom"]["color"] == "#B42318"
    assert all(cs["r0"][k]["format"]["kind"] == "text" for k in ("c1", "c2", "c3"))
    assert rs["r2"] == {"background": "#FFF4CC", "heightPt": 20}   # A2 : fond manuel de ligne conservé, jamais remplacé
    assert "r1" not in rs and "r3" not in rs                       # indices pairs du corps d'origine : sans bande
    assert t["content"]["merges"] == LEGACY["content"]["merges"] and t["bindings"] == LEGACY["bindings"]
    assert not {"headerBackground", "headerColor", "headerBold", "headerCellStyles", "bodyBandBackground"} & set(t["style"])
    assert t["style"]["showHeader"] is False and t["style"]["zebra"] is False
    c = sortie["t-cache"]                                           # A3 : rien d'affiché en plus, intitulés gardés
    assert [r["rowKey"] for r in c["content"]["rows"]] == ["r1", "r2", "r3"] and c["content"]["columns"][0]["header"] == "Fonds"
    assert [r["rowKey"] for r in sortie["t-r0"]["content"]["rows"]] == ["rh1", "r0", "r1"]
    assert sortie["t-moderne"] == MODERNE                           # déjà à jour : identique


def test_idempotente_et_valide(contrat):
    p = _projet(LEGACY, CACHE, R0_PRIS, MODERNE)
    une, _ = poc2.migrer(p)
    deux, rapport = poc2.migrer(une)
    assert deux == une and rapport["changes"] == []
    assert _js(contrat, une)["report"]["changes"] == []
    assert contrat.evaluate("p => DeckMaker.utils.validateProject(p)", une) == {"ok": True, "errors": []}
    assert projets.erreurs(une) == []


def test_ids_valeurs_liaisons_conserves():
    p = _projet(LEGACY, CACHE, R0_PRIS)
    avant = {e["elementId"]: e for e in p["slides"][0]["elements"]}
    for e in poc2.migrer(p)[0]["slides"][0]["elements"]:
        a = avant[e["elementId"]]
        assert e["bindings"] == a["bindings"] and e["layout"] == a["layout"] and e["content"]["columns"] == a["content"]["columns"]
        ajoutees = [r for r in e["content"]["rows"] if r not in a["content"]["rows"]]
        assert len(ajoutees) == (0 if a["style"].get("showHeader") is False else 1)
        assert all(c["bindingId"] is None for r in ajoutees for c in r["cells"].values())


def test_element_isole_presse_papiers(contrat):
    r = contrat.evaluate("e => DeckMaker.utils.migrateElement(e, 'poc-2')", LEGACY)
    attendu = poc2.migrer(_projet(LEGACY))[0]["slides"][0]["elements"][0]
    assert r["ok"] and r["value"] == attendu


def test_migration_preserve_regles_temporelles_et_observations(contrat):
    table = copy.deepcopy(LEGACY)
    table["bindings"][0].update(dateRule={"kind": "offset", "n": 1, "unit": "months"},
                                observation={"requested": "2026-07-31", "observed": "2026-07-31"})
    project = _projet(table)
    project["reportingDate"] = "2026-08-31"
    py, _ = poc2.migrer(project)
    js = _js(contrat, project)
    assert js["ok"] and js["value"] == py
    assert py["slides"][0]["elements"][0]["bindings"] == table["bindings"]
    assert py["reportingDate"] == project["reportingDate"]
    assert projets.erreurs(py) == []
    assert contrat.evaluate("p=>DeckMaker.utils.validateProject(p).ok", py)
