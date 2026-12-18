"""P10-11 — export PDF (même moteur de rendu que le Workspace) : format des libellés de l'axe X, échelle temporelle
proportionnelle et graduations intelligentes ancrées sur la dernière observation ; ancien graphique (clés absentes) inchangé.
Données synthétiques ; lecture indépendante du PDF par Poppler (pdftotext -bbox)."""
import copy
import re
import subprocess

from conftest import fixture_projet, poppler


def exporter(client, enregistrer, tmp_path, axe, nom, points=None):
    p = fixture_projet()
    e = copy.deepcopy(next(x for x in p["slides"][2]["elements"] if x["elementId"] == "el-combo"))
    e["style"]["axisX"] = {**e["style"]["axisX"], **axe}
    if points:
        for s in e["content"]["series"]:                                          # mêmes dates pour toutes les séries (liaisons conservées)
            s["cachedPoints"] = [{"x": x, "y": y} for x, y in points]
    p["slides"] = [{**p["slides"][2], "elements": [e]}]
    p.pop("sections", None); p.pop("layouts", None)
    p = enregistrer(p)
    rep = client.post("/api/projets/" + p["projectId"] + "/export.pdf", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 200, rep.text
    pdf = tmp_path / (nom + ".pdf"); pdf.write_bytes(rep.content)
    html = tmp_path / (nom + ".html")
    subprocess.run([poppler("pdftotext"), "-bbox", str(pdf), str(html)], check=True, capture_output=True)
    mots = re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)"[^>]*>([^<]*)</word>', html.read_text(encoding="utf-8"))
    return {w: (float(x0) + float(x1)) / 2 for x0, _, x1, w in mots}, [w for *_, w in mots]


def test_pdf_libelles_jour_et_graduations_intelligentes_proportionnelles(client, enregistrer, tmp_path):
    centres, mots = exporter(client, enregistrer, tmp_path, {"labelFormat": "day", "timeScale": "time",
                             "ticks": {"mode": "smart", "keepLast": True, "majorStep": 2, "majorUnit": "months"}}, "intelligent")
    dates = [w for w in mots if re.fullmatch(r"\d\d/\d\d/\d{4}", w)]
    assert dates and dates[-1] == "30/09/2026" and "31/07/2026" in dates and "31/05/2026" in dates and "31/08/2026" not in dates, dates
    # échelle proportionnelle : 31/05 → 31/07 et 31/07 → 30/09 couvrent 61 jours chacun, donc des écarts d'abscisse égaux
    a, b, c = centres["31/05/2026"], centres["31/07/2026"], centres["30/09/2026"]
    assert abs((b - a) / (c - b) - 1) < 0.03, (a, b, c)
    # même graphique en classique : on part de la première observation et on s'arrête avant la dernière
    _, classique = exporter(client, enregistrer, tmp_path, {"labelFormat": "day", "timeScale": "time",
                            "ticks": {"mode": "classic", "majorStep": 2, "majorUnit": "months"}}, "classique")
    d2 = [w for w in classique if re.fullmatch(r"\d\d/\d\d/\d{4}", w)]
    assert d2[0] == "30/04/2026" and "30/09/2026" not in d2, d2


def test_pdf_dates_irregulieres_positions_proportionnelles(client, enregistrer, tmp_path):
    pts = [("2026-01-01", 1), ("2026-01-02", 2), ("2026-01-31", 3)]
    centres, mots = exporter(client, enregistrer, tmp_path, {"labelFormat": "day", "timeScale": "time", "format": {"kind": "date", "decimals": 0, "currency": None},
                             "ticks": {"mode": "classic", "majorStep": 1, "majorUnit": "days"}}, "irregulier", pts)
    d = [w for w in mots if re.fullmatch(r"\d\d/\d\d/\d{4}", w)]
    assert "01/01/2026" in d and "31/01/2026" in d, d
    # 29 jours entre le 2 et le 31, 1 jour entre le 1er et le 2 : rapport des écarts de graduation = 29 (axe réellement temporel)
    if "02/01/2026" in centres and "01/01/2026" in centres:
        r = (centres["31/01/2026"] - centres["02/01/2026"]) / max(centres["02/01/2026"] - centres["01/01/2026"], 1e-6)
        assert 20 < r < 40, r


def test_pdf_ancien_graphique_inchange(client, enregistrer, tmp_path):
    _, mots = exporter(client, enregistrer, tmp_path, {}, "ancien")
    assert not [w for w in mots if re.fullmatch(r"\d\d/\d\d/\d{4}", w)]           # libellés « mois année » historiques, pas de jour
    assert any(w.startswith("avr") or w.startswith("mai") for w in mots), mots


# -- D2 / D4 / D6 : géométrie réelle du PDF (tracés vectoriels relus indépendamment) --------------------------------------
def exporter_pdf(client, enregistrer, axe, points, genre="line", series_max=1, y=None, style=None):
    p = fixture_projet()
    e = copy.deepcopy(next(x for x in p["slides"][2]["elements"] if x["elementId"] == "el-combo"))
    e["style"]["axisX"] = {**e["style"]["axisX"], **axe}
    e["content"]["chartType"] = genre
    e["content"]["series"] = e["content"]["series"][:series_max]
    e["bindings"] = [b for b in e["bindings"] if b["bindingId"] in {s["bindingId"] for s in e["content"]["series"]}]
    cles = {s["seriesKey"] for s in e["content"]["series"]}
    e["style"]["seriesStyles"] = {k: v for k, v in e["style"]["seriesStyles"].items() if k in cles}
    for s in e["content"]["series"]:
        s["cachedPoints"] = [{"x": x, "y": v} for x, v in points]
        e["style"]["seriesStyles"].setdefault(s["seriesKey"], {}).pop("chartType", None)
        e["style"]["seriesStyles"][s["seriesKey"]].pop("axis", None)
    e["style"].pop("axisY2", None)
    e["style"]["showLegend"], e["style"]["legendPosition"] = False, "none"
    e["style"].update(style or {})
    if y:
        e["style"]["axisY"] = {**e["style"].get("axisY", {}), **y}
    p["slides"] = [{**p["slides"][2], "elements": [e]}]
    p.pop("sections", None); p.pop("layouts", None)
    p = enregistrer(p)
    rep = client.post("/api/projets/" + p["projectId"] + "/export.pdf", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 200, rep.text
    return rep.content


def test_pdf_d2_trace_chronologique_dates_desordonnees(client, enregistrer, tmp_path):
    from lecture_vecteurs import formes
    pdf = exporter_pdf(client, enregistrer, {"timeScale": "time"}, [("2026-01-31", 3), ("2026-01-01", 1), ("2026-01-02", 2)])
    (tmp_path / "d2.pdf").write_bytes(pdf)
    traces = [f for f in formes(pdf) if f["type"] == "polyline" and len(f["pts"]) == 3 and f["stroke"]]
    assert traces, "aucun tracé de série à 3 sommets relu dans le PDF"
    for f in traces:
        xs = [x for x, _ in f["pts"]]
        assert xs == sorted(xs), f["pts"]                                            # le tracé parcourt le temps dans l'ordre
        ys = [y for _, y in f["pts"]]
        assert ys == sorted(ys) or ys == sorted(ys, reverse=True), f["pts"]          # valeurs 1, 2, 3 associées à leurs dates
    assert abs((traces[0]["pts"][2][0] - traces[0]["pts"][1][0]) / (traces[0]["pts"][1][0] - traces[0]["pts"][0][0]) - 29) < 0.5   # 29 j / 1 j


def test_pdf_d4_colonnes_dix_ans_sans_chevauchement(client, enregistrer, tmp_path):
    from lecture_vecteurs import formes
    pts = [("2016-01-01", 1), ("2026-01-01", 2), ("2026-01-02", 3)]
    pdf = exporter_pdf(client, enregistrer, {"timeScale": "time"}, pts, genre="column")
    (tmp_path / "d4.pdf").write_bytes(pdf)
    # colonnes = polygones remplis de la couleur de la série (légende masquée dans ce test)
    colonnes = sorted((min(x for x, _ in f["pts"]), max(x for x, _ in f["pts"])) for f in formes(pdf)
                      if f["type"] == "polyline" and f["fill"] == "0.165 0.471 0.839" and len(f["pts"]) >= 4)
    assert len(colonnes) == 3, colonnes
    assert all(c[1] - c[0] > 0 for c in colonnes)
    assert all(colonnes[i][1] <= colonnes[i + 1][0] + 1e-3 for i in range(2)), colonnes   # aucun chevauchement entre dates distinctes


def test_pdf_d6_nuage_observations_hors_limites_non_tracees(client, enregistrer, tmp_path):
    from lecture_vecteurs import formes
    p = fixture_projet()
    e = copy.deepcopy(next(x for x in p["slides"][2]["elements"] if x["elementId"] == "el-combo"))
    e["content"]["chartType"], e["content"]["xKind"] = "scatter", "number"
    e["content"]["series"] = e["content"]["series"][:1]
    e["bindings"] = [b for b in e["bindings"] if b["bindingId"] == e["content"]["series"][0]["bindingId"]]
    e["content"]["series"][0]["cachedPoints"] = [{"x": 1, "y": 2}, {"x": 5, "y": 3}, {"x": 10, "y": 4}]
    e["style"]["seriesStyles"] = {e["content"]["series"][0]["seriesKey"]: {"color": "#1F77B4", "showMarkers": True}}
    e["style"]["axisX"] = {"show": True, "title": None, "format": {"kind": "number", "decimals": 0, "currency": None}, "min": 4, "max": 6}
    e["style"].pop("axisY2", None)
    e["style"]["showLegend"], e["style"]["legendPosition"] = False, "none"
    p["slides"] = [{**p["slides"][2], "elements": [e]}]
    p.pop("sections", None); p.pop("layouts", None)
    p = enregistrer(p)
    rep = client.post("/api/projets/" + p["projectId"] + "/export.pdf", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 200, rep.text
    (tmp_path / "d6.pdf").write_bytes(rep.content)
    marqueurs = [f for f in formes(rep.content) if f["type"] == "polyline" and f["fill"] == "0.122 0.467 0.706" and len(f["pts"]) == 1]
    assert len(marqueurs) == 1, len(marqueurs)                                   # seule l'observation x = 5 est tracée (1 sur 3)


def test_pdf_d8b_empilement_ambigu_bloque_la_livraison(client, enregistrer, tmp_path):
    from lecture_vecteurs import formes
    dup = [("2026-01-01", 1), ("2026-01-01", 9), ("2026-01-31", 3)]
    p = fixture_projet()
    e = copy.deepcopy(next(x for x in p["slides"][2]["elements"] if x["elementId"] == "el-combo"))
    e["style"]["axisX"] = {**e["style"]["axisX"], "timeScale": "time"}
    e["content"]["chartType"] = "column"
    e["style"]["seriesStyles"] = {k: {kk: vv for kk, vv in v.items() if kk not in ("chartType", "axis")} for k, v in e["style"]["seriesStyles"].items()}
    e["style"].pop("axisY2", None)
    e["style"]["stacking"] = "stacked"
    for s in e["content"]["series"]:
        s["cachedPoints"] = [{"x": x, "y": v} for x, v in dup]
    p["slides"] = [{**p["slides"][2], "elements": [e]}]
    p.pop("sections", None); p.pop("layouts", None)
    p["projectId"] = "prj-d8b-bloque"                                                  # le résultat PDF est mis en cache par (projet, révision) : identifiant distinct
    p = enregistrer(p)
    rep = client.post("/api/projets/" + p["projectId"] + "/export.pdf", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 422 and "Slide 1" in rep.text and "ambigu" in rep.text, (rep.status_code, rep.text)   # aucun PDF livré
    assert "application/pdf" not in rep.headers.get("content-type", "")
    ordinaire = exporter_pdf(client, enregistrer, {"timeScale": "time"}, [("2026-01-01", 1), ("2026-01-31", 3)], genre="column", series_max=2, style={"stacking": "stacked"})
    assert [f for f in formes(ordinaire) if f["fill"] and len(f["pts"]) >= 2 and f["fill"] != "1.000 1.000 1.000" and abs(f["pts"][-1][0] - f["pts"][0][0]) < 200]   # ordinaire inchangé


def _traits(pdf):
    from lecture_vecteurs import formes
    return sum(1 for f in formes(pdf) if f["type"] == "polyline" and len(f["pts"]) == 2 and f["stroke"])


def test_pdf_d11b_graduations_secondaires_selon_le_mode(client, enregistrer, tmp_path):
    def nuage(ticks):
        p = fixture_projet()
        e = copy.deepcopy(next(x for x in p["slides"][2]["elements"] if x["elementId"] == "el-combo"))
        e["content"]["chartType"], e["content"]["xKind"] = "scatter", "number"
        e["content"]["series"] = e["content"]["series"][:1]
        e["bindings"] = [b for b in e["bindings"] if b["bindingId"] == e["content"]["series"][0]["bindingId"]]
        e["content"]["series"][0]["cachedPoints"] = [{"x": 7, "y": 2}, {"x": 13, "y": 4}]
        e["style"]["seriesStyles"] = {e["content"]["series"][0]["seriesKey"]: {"color": "#1F77B4", "showMarkers": True}}
        e["style"]["axisX"] = {"show": True, "title": None, "format": {"kind": "number", "decimals": 0, "currency": None}, "min": 7, "max": 13, "ticks": ticks}
        e["style"].pop("axisY2", None)
        e["style"]["showLegend"], e["style"]["legendPosition"] = False, "none"
        p["slides"] = [{**p["slides"][2], "elements": [e]}]
        p.pop("sections", None); p.pop("layouts", None)
        p = enregistrer(p)
        rep = client.post("/api/projets/" + p["projectId"] + "/export.pdf", json={"revision": p["trame"]["revision"]})
        assert rep.status_code == 200, rep.text
        return _traits(rep.content)
    aucune = nuage({"majorStep": 2, "minorMode": "none"})
    auto = nuage({"majorStep": 2, "minorMode": "auto"})
    perso = nuage({"majorStep": 2, "minorMode": "custom", "minorStep": 0.5})
    assert auto - aucune == 3 and perso - aucune == 13, (aucune, auto, perso)           # 8, 10, 12 / 13 graduations de 0,5 réellement tracées


def test_pdf_d10_nuage_borne_unilaterale_sans_valeur_non_finie(client, enregistrer, tmp_path):
    from lecture_vecteurs import _flux
    p = fixture_projet()
    e = copy.deepcopy(next(x for x in p["slides"][2]["elements"] if x["elementId"] == "el-combo"))
    e["content"]["chartType"], e["content"]["xKind"] = "scatter", "number"
    e["content"]["series"] = e["content"]["series"][:1]
    e["bindings"] = [b for b in e["bindings"] if b["bindingId"] == e["content"]["series"][0]["bindingId"]]
    e["content"]["series"][0]["cachedPoints"] = [{"x": 1, "y": 2}, {"x": 5, "y": 3}, {"x": 10, "y": 4}]
    e["style"]["seriesStyles"] = {e["content"]["series"][0]["seriesKey"]: {"color": "#1F77B4", "showMarkers": True}}
    e["style"]["axisX"] = {"show": True, "title": None, "format": {"kind": "number", "decimals": 0, "currency": None}, "min": 20}
    e["style"].pop("axisY2", None)
    p["slides"] = [{**p["slides"][2], "elements": [e]}]
    p.pop("sections", None); p.pop("layouts", None)
    p = enregistrer(p)
    rep = client.post("/api/projets/" + p["projectId"] + "/export.pdf", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 200, rep.text
    contenu = b"".join(_flux(rep.content)).decode("latin-1").lower()
    assert " nan" not in contenu and "inf " not in contenu and "infinity" not in contenu
