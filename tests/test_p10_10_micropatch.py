"""P10-10 dernier micro-patch — D2-B (encombrement effectif des titres / descriptions / titres d'axes manuels), D4-B (titre et description automatiques
suivent les marges effectives dans le PPTX), D4-C (barres horizontales natives), D4-D (zone de tracé inexploitable = export refusé, 422). Données synthétiques."""
import io
import json
import os
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from trame import export_graphiques as eg, projets
from trame_api import creer_app
from test_p10_01_composants_graphiques import NS, par_nom, exporter, graphes_xml
from test_p10_06_d4_reimport import modele, reimporter
from test_p10_10_marges_export import zone_xml, export_complet, NSP

PREUVES = os.environ.get("TRAME_P6_AUDIT_DIR")
W, H = 320.0, 220.0
M = lambda v, **k: dict({"mode": "custom", "top": v, "right": v, "bottom": v, "left": v}, **k)


def tentative(r, m, nom="T"):
    p = projets.lire(r, projets.creer(r, m, nom)["projectId"])
    c = TestClient(creer_app(r))
    corps = {"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]}
    rapport = c.post(f"/api/projets/{p['projectId']}/export/rapport", json=corps).json()
    rep = c.post(f"/api/projets/{p['projectId']}/export.pptx", json=corps)
    return rep, rapport, p, projets.lire(r, p["projectId"])


# --- D2-B ---------------------------------------------------------------------------------------------------------------------------------------
def test_d2b_encombrement_effectif_des_composants_manuels():
    base = {"fontSizePt": 11, "showTitle": True, "title": "Titre très long qui dépasse largement à droite du graphique", "chartMargins": M(30),
            "axisX": {"show": True, "title": "Un titre d'axe horizontal assez long", "format": {"kind": "text", "decimals": 0}}, "axisY": {"show": True, "title": "Valeur"}}
    # coin compatible (x = 40 >= 30) mais texte qui dépasse la limite droite (320 - 30)
    st = dict(base, layout={"title": {"x": 40 / W, "y": 0.2}})
    assert "title" in eg.conflits_marges(st, W, H)
    # titre court, entièrement compatible
    assert eg.conflits_marges(dict(base, title="Court", layout={"title": {"x": 40 / W, "y": 0.2}}), W, H) == []
    # dépassement inférieur
    assert "title" in eg.conflits_marges(dict(base, title="Court", layout={"title": {"x": 40 / W, "y": (H - 30 - 2) / H}}), W, H)
    # description manuelle incompatible (rectangle dépassant à droite) puis compatible
    d = dict(base, title=None, showTitle=False, description={"show": True, "text": "Description de test"})
    assert "description" in eg.conflits_marges(dict(d, layout={"description": {"x": 0.5, "y": 0.5, "w": 0.45, "h": 0.1}}), W, H)
    assert eg.conflits_marges(dict(d, layout={"description": {"x": 0.15, "y": 0.4, "w": 0.5, "h": 0.1}}), W, H) == []
    # titre d'axe manuel dont le texte déborde
    assert "axisTitleX" in eg.conflits_marges(dict(base, title=None, showTitle=False, layout={"axisTitleX": {"x": 200 / W, "y": 0.5}}), W, H)
    assert eg.conflits_marges(dict(base, title=None, showTitle=False, layout={"axisTitleX": {"x": 40 / W, "y": 0.5}}), W, H) == []


def test_d2b_export_diagnostic_et_positions_intactes(tmp_path):
    r, mod = modele(tmp_path)
    col = par_nom(mod)["COL"]
    col["style"].update(title="Titre très long qui dépasse largement à droite du graphique", showTitle=True, chartMargins=M(30), layout={"title": {"x": 40 / W, "y": 0.1}})
    avant = json.dumps(col["style"]["layout"], sort_keys=True)
    _c, codes = export_complet(r, mod, tmp_path)
    assert ("avertissement", "marges-positions-manuelles", col["elementId"]) in codes
    assert json.dumps(col["style"]["layout"], sort_keys=True) == avant


# --- D4-B ---------------------------------------------------------------------------------------------------------------------------------------
def x_titre_pt(g, W_):
    ml = g.find("c:chart/c:title/c:layout/c:manualLayout", NSP)
    return None if ml is None else float(ml.find("c:x", NSP).get("val")) * W_


def test_d4b_titre_et_description_suivent_les_marges(tmp_path):
    r, mod = modele(tmp_path)
    els = par_nom(mod)
    cas = {"COL": None, "LIG": M(28), "AIR": M(6), "BAR": M(0, left=50)}
    for n, m in cas.items():
        els[n]["style"].update(title="T " + n, showTitle=True, showLegend=True, legendPosition="bottom", description={"show": True, "text": "Desc " + n})
        els[n]["style"].pop("layout", None)
        if m:
            els[n]["style"]["chartMargins"] = m
    contenu, _c = export_complet(r, mod, tmp_path)
    z = zipfile.ZipFile(io.BytesIO(contenu))
    _, g = graphes_xml(z)
    x = {n: x_titre_pt(g[n], W) for n in cas}
    assert abs(x["LIG"] - 28) < 0.6 and abs(x["AIR"] - 6) < 0.6 and abs(x["BAR"] - 50) < 0.6, x      # titre à la marge gauche effective
    assert x["COL"] is not None and abs(x["COL"] - 9.0016) < 0.01                                   # historique : valeur mesurée sur 029fe6f (inchangée)
    # titre manuel : coordonnées conservées, marges non réappliquées
    els["LIG"]["style"]["layout"] = {"title": {"x": 0.3, "y": 0.2}}
    c2, _c = export_complet(r, mod, tmp_path, "M2")
    g2 = graphes_xml(zipfile.ZipFile(io.BytesIO(c2)))[1]
    assert abs(x_titre_pt(g2["LIG"], W) - 0.3 * W) < 0.6
    if PREUVES:
        Path(PREUVES, "p10_10_titres_marges.pptx").write_bytes(contenu)
        Path(PREUVES, "p10_10_titres_positions_x_pt.json").write_text(json.dumps(x, indent=1), encoding="utf-8")


# --- D4-C ---------------------------------------------------------------------------------------------------------------------------------------
def test_d4c_barres_natives_toutes_marges_et_reimport(tmp_path):
    r, mod = modele(tmp_path)
    bar = par_nom(mod)["BAR"]
    bar["content"]["series"][0]["cachedPoints"][1]["x"] = "Catégorie au nom particulièrement long"
    for p, y in zip(bar["content"]["series"][0]["cachedPoints"], (2.0, -3.5, 0.0, 4.0)):
        p["y"] = y
    bar["style"].update(title="Barres", showTitle=True, showLegend=True, legendPosition="bottom")
    bar["style"].pop("layout", None)
    zones = {}
    for nom, m in (("auto", None), ("compactes", M(6)), ("larges", M(28)), ("asym", {"mode": "custom", "top": 40, "right": 8, "bottom": 10, "left": 50})):
        bar["style"].pop("chartMargins", None)
        if m:
            bar["style"]["chartMargins"] = m
        contenu, codes = export_complet(r, mod, tmp_path, nom)
        zones[nom] = zone_xml(graphes_xml(zipfile.ZipFile(io.BytesIO(contenu)))[1]["BAR"])
        assert not [c for c in codes if c[1] in ("marges-interieures-non-exportees", "zone-tracage-inexploitable")]
    assert zones["auto"] is None                                                                     # historique inchangé
    c, l, a = zones["compactes"], zones["larges"], zones["asym"]
    assert l[2] < c[2] and l[3] < c[3] and a[0] > c[0] and a[1] > c[1] and all(v[2] > 0 and v[3] > 0 for v in (c, l, a))
    m2 = reimporter(r, contenu, tmp_path, "b.pptx")
    assert [p["y"] for p in par_nom(m2)["BAR"]["content"]["series"][0]["cachedPoints"]] == [2.0, -3.5, 0.0, 4.0]
    assert "chartMargins" not in par_nom(m2)["BAR"]["style"]
    bar["style"]["layout"] = {"plot": {"x": 0.3, "y": 0.2, "w": 0.5, "h": 0.5}}                       # zone manuelle prioritaire
    c3, _ = export_complet(r, mod, tmp_path, "man")
    assert zone_xml(graphes_xml(zipfile.ZipFile(io.BytesIO(c3)))[1]["BAR"])[:4] == (0.3, 0.2, 0.5, 0.5)


# --- D4-D ---------------------------------------------------------------------------------------------------------------------------------------
def petit(el, w=120, h=100, marges=None, titre=True, legende=True):
    el["style"].update(title="Titre " + el["name"], showTitle=titre, showLegend=legende, legendPosition="bottom")
    el["style"].pop("layout", None)
    el["style"].pop("chartMargins", None)
    if marges:
        el["style"]["chartMargins"] = marges
    el["layout"].update(width=w / 720, height=h / 540)


def test_d4d_refus_export_cause_et_correction(tmp_path):
    r, mod = modele(tmp_path)
    els = par_nom(mod)
    petit(els["AIR"], marges=M(60))                                                                  # A : marges excessives
    petit(els["COL"])                                                                                # B : même graphique, sans marges
    petit(els["LIG"], w=320, h=220, marges=M(28))                                                    # grand graphique, marges importantes : exportable
    petit(els["BAR"], titre=False, legende=False)                                                    # petit mais lisible : exportable
    avant = json.dumps(mod, sort_keys=True)
    rep, rapport, p, apres = tentative(r, mod)
    assert rep.status_code == 422 and "presentationml" not in (rep.headers.get("content-type") or "")
    bloq = {(a["code"], a["elementId"]) for a in rapport["avertissements"] if a["niveau"] == "bloquant"}
    assert ("zone-tracage-inexploitable", els["AIR"]["elementId"]) in bloq and ("zone-tracage-inexploitable", els["COL"]["elementId"]) in bloq   # défaut préexistant aux marges
    assert not any(e in (els["LIG"]["elementId"], els["BAR"]["elementId"]) for _c, e in bloq)        # seuls les cas critiques
    detail = rep.json()["detail"]
    assert "Slide 1" in detail and els["AIR"]["name"] in detail and "l'espace disponible ne permet pas" in detail
    assert json.dumps(mod, sort_keys=True) == avant and apres["slides"] == p["slides"]              # modèle intact après refus
    # C : correction volontaire (agrandi) -> export possible, graphiques natifs, rapport exportable
    for n in ("AIR", "COL"):
        els[n]["layout"].update(width=320 / 720, height=220 / 540)
    els["AIR"]["style"]["chartMargins"] = M(10)                                                      # marges réduites volontairement
    rep, rapport, _p, _a = tentative(r, mod, "T2")
    assert rep.status_code == 200 and rapport["exportable"] is True and rep.content[:2] == b"PK"
    if PREUVES:
        Path(PREUVES, "p10_10_apres_correction.pptx").write_bytes(rep.content)
    # P10-07 toujours actif : légende géante dans un petit graphique
    petit(els["AIR"], marges=None)
    els["AIR"]["style"]["legendStyle"] = {"fontSizePt": 30}
    rep, rapport, _p, _a = tentative(r, mod, "T3")
    assert rep.status_code == 422 and ("legende-donnees-illisibles", els["AIR"]["elementId"]) in {(a["code"], a["elementId"]) for a in rapport["avertissements"] if a["niveau"] == "bloquant"}
