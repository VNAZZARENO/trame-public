"""Fixture synthétique P6-24 (aucune donnée réelle) : projet de la sonde P6-23 (construit par les fonctions du navigateur)
+ éléments ajoutés selon le contrat POC-2. Validée par trame.projets.erreurs. Usage : construire_fixture.py <worktree> <sonde.json> <sortie.json>"""
import copy
import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
from trame import projets  # noqa: E402

p = json.loads(Path(sys.argv[2]).read_text(encoding="utf-8"))
p["projectId"] = "prj-export-p624"
p["name"] = "Export P6-24 — fixture synthétique"
p["reportingDate"] = "2026-08-31"
OBJ = "￼"
NUM = {"kind": "number", "decimals": 2, "currency": None}
s1 = p["slides"][0]
texte = copy.deepcopy(next(e for e in s1["elements"] if e["elementId"] == "el-texte"))
texte.update(elementId="el-champs", name="Commentaire automatisé",
             layout={"x": 0.05, "y": 0.62, "width": 0.55, "height": 0.3, "rotation": 0})
paras = [
    {"runs": [{"text": "Au ", "style": {}},
              {"text": OBJ, "style": {"bold": True}, "field": {"value": "2026-08-31", "format": {"kind": "date", "decimals": 0, "currency": None, "pattern": "d mmmm yyyy"},
                                                                  "bindingId": None, "fieldId": "fld-date", "dateRule": {"kind": "report"}}},
              {"text": ", le fonds réalise ", "style": {}},
              {"text": OBJ, "style": {"color": "#1F7A4D"}, "field": {"value": 4.35, "format": {"kind": "percent", "decimals": 2, "currency": None, "plusSign": True},
                                                                     "bindingId": "b-perf", "fieldId": "fld-perf"}},
              {"text": " pour un encours de ", "style": {}},
              {"text": OBJ, "style": {}, "field": {"value": 1234567.891, "format": {"kind": "currency", "decimals": 0, "currency": "EUR"}, "bindingId": "b-enc", "fieldId": "fld-enc"}},
              {"text": ".", "style": {}}], "level": 0, "list": None},
    {"runs": [{"text": "Premier point", "style": {}}], "level": 0, "list": {"type": "number", "format": "arabicPeriod", "start": 1}},
    {"runs": [{"text": "Deuxième point", "style": {"italic": True}}], "level": 0, "list": {"type": "number", "format": "arabicPeriod", "start": 1}},
    {"runs": [{"text": "Sous-puce", "style": {}}], "level": 1, "list": {"type": "bullet"}},
]
texte["content"] = {"paragraphs": paras, "text": "\n".join("".join(r["text"] for r in q["runs"]) for q in paras)}
texte["bindings"] = [
    {"bindingId": "b-perf", "role": "cell", "label": "Perf fictive", "seriesId": "fixture_fonds|ZZF01 XX|NAV", "universeId": "fixture_fonds",
     "dateRule": {"kind": "report"}, "observation": {"requested": "2026-08-31", "observed": "2026-08-31"}},
    {"bindingId": "b-enc", "role": "cell", "label": "Encours fictif", "seriesId": "fixture_fonds|ZZF02 XX|NAV", "universeId": "fixture_fonds",
     "dateRule": {"kind": "report"}},
]
texte["style"]["fontSizePt"] = 12
s1["elements"].append(texte)
forme = next(e for e in s1["elements"] if e["elementId"] == "el-forme")


def forme_simple(eid, genre, layout, style, groupe=None):
    e = copy.deepcopy(forme)
    e.update(elementId=eid, name=f"Forme {genre}", layout=layout, style=style, content={"shapeType": genre})
    e.pop("groupId", None)
    if groupe:
        e["groupId"] = groupe
    return e


s1["elements"] += [
    forme_simple("el-ligne", "line", {"x": 0.62, "y": 0.70, "width": 0.3, "height": 0.02, "rotation": 0},
                 {"stroke": "#B42318", "strokeWidthPt": 2, "strokeDash": "dashed"}),
    forme_simple("el-g1", "hexagon", {"x": 0.65, "y": 0.78, "width": 0.1, "height": 0.15, "rotation": 0},
                 {"fill": "#1BAF7A", "fillOpacity": 0.5, "stroke": "#0E5C40", "strokeWidthPt": 1}, "grp-1"),
    forme_simple("el-g2", "arrowRight", {"x": 0.77, "y": 0.80, "width": 0.12, "height": 0.1, "rotation": 0},
                 {"fill": "#EDA100", "stroke": None, "strokeWidthPt": 0}, "grp-1"),
]
cx = forme_simple("el-connecteur", "connector", {"x": 0.49, "y": 0.38, "width": 0.24, "height": 0.08, "rotation": 0},
                  {"stroke": "#24528F", "strokeWidthPt": 1.5, "arrowEnd": "triangle"})
cx["content"]["connector"] = {"route": "elbow",
                              "start": {"elementId": "el-ellipse", "site": "right", "exit": "right", "x": 0, "y": 1},
                              "end": {"elementId": "el-forme", "site": "left", "exit": "left", "x": 1, "y": 0}}
s1["elements"].append(cx)
img = next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == "el-png")
fichier = copy.deepcopy(img)
fichier.update(elementId="el-magasin", name="Image du magasin", layout={"x": 0.05, "y": 0.62, "width": 0.25, "height": 0.25, "rotation": 0})
fichier["content"] = {"src": "api/images/0123456789abcdef01234567.png", "alt": "Logo fictif", "fileName": "logo.png"}
fichier["style"] = {"objectFit": "cover"}
p["slides"][3]["elements"].append(fichier)
# P6-25 : second tableau couvrant les règles de table-render.js (largeurs mixtes, hauteur imposée, bordures propres,
# fond de ligne, date, absent, police par cellule, alignement vertical, cellule reliée)
t1 = p["slides"][1]["elements"][0]
t2 = copy.deepcopy(t1)
t2.update(elementId="el-tableau2", name="Tableau détaillé", layout={"x": 0.1, "y": 0.64, "width": 0.8, "height": 0.3, "rotation": 0})
t2["content"] = {"columns": [{"columnKey": k, "header": k} for k in ("d", "v", "n")],
                 "rows": [{"rowKey": "h", "cells": {"d": {"value": "Date", "bindingId": None}, "v": {"value": "VL", "bindingId": None},
                                                    "n": {"value": "Note", "bindingId": None}}},
                          {"rowKey": "a", "cells": {"d": {"value": "2026-08-31", "bindingId": None}, "v": {"value": 108.31, "bindingId": "b-vl"},
                                                    "n": {"value": "Clôture fictive", "bindingId": None}}},
                          {"rowKey": "b", "cells": {"d": {"value": "31/07/2026", "bindingId": None}, "v": {"value": None, "bindingId": None},
                                                    "n": {"value": "", "bindingId": None}}}]}
t2["bindings"] = [{"bindingId": "b-vl", "role": "cell", "label": "VL fictive", "seriesId": "fixture_fonds|ZZF01 XX|NAV", "universeId": "fixture_fonds",
                   "dateRule": {"kind": "report"}, "observation": {"requested": "2026-08-31", "observed": "2026-08-31"}}]
t2["style"] = {"fontFamily": "Calibri", "fontSizePt": 10, "bodyBackground": "#FFFFFF", "bodyColor": "#101828", "borderColor": "#24528F",
               "border": {"widthPt": 0.5, "dash": "solid", "inner": "horizontal", "outer": True}, "zebra": False, "showHeader": False,
               "columnStyles": {"d": {"align": "center", "widthRatio": 0.2, "format": {"kind": "date", "decimals": 0, "currency": None}},
                                "v": {"align": "right", "widthRatio": None, "format": {"kind": "number", "decimals": 2, "currency": None}},
                                "n": {"align": "left", "widthRatio": None, "format": {"kind": "text", "decimals": 0, "currency": None}}},
               "rowStyles": {"h": {"background": "#EEF2F6", "bold": True, "heightPt": 24}},
               "cellStyles": {"h": {"d": {"format": {"kind": "text", "decimals": 0, "currency": None}},
                                    "v": {"format": {"kind": "text", "decimals": 0, "currency": None}}},
                              "a": {"v": {"borders": {"bottom": {"widthPt": 2, "dash": "dashed", "color": "#B42318"}}, "fontFamily": "Georgia",
                                          "italic": True, "verticalAlign": "bottom"}}}}
p["slides"][1]["elements"].append(t2)
# P6-26 : slide de graphiques complémentaires (courbe datée, aires empilées, barres, camembert, anneau complet)
combo = next(e for e in p["slides"][2]["elements"] if e["elementId"] == "el-combo")
demi = next(e for e in p["slides"][2]["elements"] if e["elementId"] == "el-demi")
gs = copy.deepcopy(p["slides"][4])
gs.update(slideId="sld-graphiques-2", name="Graphiques complémentaires", elements=[])
gs.pop("hidden", None)


def graphe(eid, x, y, genre, series, **style):
    g = copy.deepcopy(combo)
    g.update(elementId=eid, name=f"Graphique {genre}", layout={"x": x, "y": y, "width": 0.32, "height": 0.46, "rotation": 0})
    g["content"] = {"chartType": genre, "xKind": "date" if genre != "bar" else "category", "series": []}
    g["bindings"], g["style"]["seriesStyles"] = [], {}
    g["style"].pop("axisY2", None)
    for i, (label, pts, ss) in enumerate(series):
        k, b = f"s{i + 1}", f"b-{eid}-{i}"
        g["bindings"].append({"bindingId": b, "role": "series", "label": label, "seriesId": None, "universeId": None})
        g["content"]["series"].append({"seriesKey": k, "label": label, "bindingId": b, "cachedPoints": [{"x": a, "y": v} for a, v in pts]})
        g["style"]["seriesStyles"][k] = {"color": ["#2A78D6", "#1BAF7A", "#EDA100"][i], "lineWidthPt": 2, "showMarkers": False, **ss}
    g["style"].update(title=style.pop("titre"), **style)
    return g


M = ["2026-01-31", "2026-02-28", "2026-03-31", "2026-04-30", "2026-05-31", "2026-06-30"]
gs["elements"] = [
    graphe("el-courbe", 0.01, 0.02, "line", [("Fonds", list(zip(M, [100, 101.5, 99.8, 103.2, 104.1, 106.0])), {"showMarkers": True, "lineWidthPt": 2.5}),
                                             ("Indice", [(M[0], 100), (M[1], 100.8), (M[3], 101.9), (M[4], 102.2), (M[5], 103.4)], {})],
          titre="Courbe datée (point manquant)", dataLabels={"show": True, "position": "above", "content": "value", "format": None,
                                                              "fontSizePt": None, "color": None, "lastPointOnly": True}),
    graphe("el-aires", 0.34, 0.02, "area", [("Actions", list(zip(M, [40, 42, 45, 44, 47, 50])), {}), ("Obligations", list(zip(M, [30, 31, 29, 33, 32, 31])), {})],
          titre="Aires empilées", stacking="stacked"),
    graphe("el-barres", 0.67, 0.02, "bar", [("Poids", [("Europe", 45.5), ("Amérique", 30.2), ("Asie", 24.3)], {})],
          titre="Barres", showLegend=False, axisX={"show": True, "title": "Zone", "format": {"kind": "text", "decimals": 0, "currency": None}},
          axisY={"show": True, "title": None, "min": None, "max": None, "format": {"kind": "percent", "decimals": 1, "currency": None}},
          dataLabels={"show": True, "position": "auto", "content": "value", "format": None, "fontSizePt": None, "color": None, "lastPointOnly": False}),
]
for eid, x, genre, trou, contenu_etiq in (("el-camembert", 0.17, "pie", 0, "percent"), ("el-anneau", 0.51, "doughnut", 0.6, "categoryPercent")):
    g = copy.deepcopy(demi)
    g.update(elementId=eid, name=f"Graphique {genre}", layout={"x": x, "y": 0.52, "width": 0.32, "height": 0.46, "rotation": 0})
    g["content"]["chartType"] = genre
    for b in g["bindings"]:
        b["bindingId"] = f"{eid}-{b['bindingId']}"
    for s in g["content"]["slices"]:
        s["bindingId"] = f"{eid}-{s['bindingId']}"
    g["style"]["pie"] = {"startAngleDeg": 30, "holeRatio": trou, "sort": "none", "arc": "full"}
    g["style"]["title"] = "Camembert (%)" if genre == "pie" else "Anneau complet"
    g["style"]["dataLabels"]["content"] = contenu_etiq
    gs["elements"].append(g)
p["slides"].append(gs)
err = projets.erreurs(p)
print("erreurs :", err)
assert not err
Path(sys.argv[3]).write_text(json.dumps(p, ensure_ascii=False, indent=1), encoding="utf-8")
print("ok", sys.argv[3])
