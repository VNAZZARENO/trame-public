"""P10-06 D7-B / D7-C — moteur Python : (C) `disposition_automatique` accepte un titre / une description temporairement omis (plus de KeyError) ;
(B) le repli borné tient compte de la légende et des axes : la zone de tracé finale reste exploitable ; parcours réel d'import PowerPoint.
Données synthétiques."""
import io
import json
import zipfile

import pytest
from lxml import etree
from openpyxl import load_workbook

from trame import export_graphiques as eg
from test_p10_01_composants_graphiques import NS, par_nom, exporter, graphes_xml
from test_p10_06_d4_reimport import modele, reimporter

DESC = {"show": True, "text": "Description de test assez longue pour plusieurs lignes", "position": "bottom", "style": {"fontSizePt": 12}}


def el(w, h, **style):
    pts = lambda vs: [{"x": f"T{i + 1}", "y": v} for i, v in enumerate(vs)]
    return {"style": dict({"showLegend": True, "legendPosition": "bottom"}, **style),
            "content": {"chartType": "column", "series": [{"seriesKey": "s1", "label": "Fonds A", "cachedPoints": pts([10, 14, 12, 16])},
                                                           {"seriesKey": "s2", "label": "Fonds B", "cachedPoints": pts([6, 8, 11, 9])}]}}, w, h


def test_d7c_disposition_automatique_sans_keyerror_titre_omis():
    e, w, h = el(120, 100, title="Titre", showTitle=True, titleStyle={"fontSizePt": 30})
    out = eg.disposition_automatique(e, w, h)   # KeyError: 'title' sur 2e8c2a7
    assert "title" not in out and "legend" in out
    assert e["style"]["title"] == "Titre" and e["style"]["titleStyle"] == {"fontSizePt": 30}   # modèle intact


@pytest.mark.parametrize("w,h,style,attendu", [
    (240, 200, dict(title="T", showTitle=True, titleStyle={"fontSizePt": 18}), True),                  # titre présent
    (120, 100, dict(title="T", showTitle=True, titleStyle={"fontSizePt": 30}), False),                 # titre omis
    (240, 200, dict(description=DESC), None),                                                           # description seule présente
    (120, 100, dict(description=dict(DESC, style={"fontSizePt": 40})), None),                           # description omise
    (120, 100, dict(title="T", showTitle=True, titleStyle={"fontSizePt": 30}, description=dict(DESC, style={"fontSizePt": 40})), False),   # les deux omis
    (240, 200, {}, None),                                                                               # ancien graphique sans texte
    (120, 100, dict(title="T", showTitle=True, titleStyle={"fontSizePt": 18}, layout={"title": {"x": 0.1, "y": 0.1}}), True),   # titre manuel conservé
])
def test_d7c_composants_presents_ou_absents(w, h, style, attendu):
    e, w, h = el(w, h, **style)
    out = eg.disposition_automatique(e, w, h)
    if attendu is not None:
        assert ("title" in out) == attendu or style.get("layout"), out
    for v in out.values():
        assert all(0 <= x <= 1.0001 for x in v), out


def test_d7b_niveau_repli_exact_contre_audit_et_legende_positions():
    for pos in ("bottom", "top", "left", "right"):
        e, w, h = el(120, 100, legendPosition=pos, title="Titre", showTitle=True, titleStyle={"fontSizePt": 18}, description=DESC)
        niv = eg.niveau_repli(e["style"], e["content"], w, h)
        zw, zh = eg._zone_estimee(dict(e["style"]), "column", ["Fonds A", "Fonds B"], e["content"], w, h, niv)
        assert (niv >= 1 or pos in ("left", "right")) and zw >= 0.2 * w and zh >= 0.2 * h, (pos, niv, zw, zh)
    e, w, h = el(400, 300, title="Titre", showTitle=True, titleStyle={"fontSizePt": 18}, description=DESC)
    assert eg.niveau_repli(e["style"], e["content"], w, h) == 0                                         # grand graphique : rien à replier
    e, w, h = el(120, 100, title="T", showTitle=True, layout={"plot": {"x": .1, "y": .1, "w": .8, "h": .6}}, description=DESC)
    assert eg.niveau_repli(e["style"], e["content"], w, h) == 0                                         # Plot Area manuelle : jamais modifiée


# --- Parcours réel d'import PowerPoint (D7-B / D7-C), adapté à la protection P10-10 D4-D (arbitrage produit du 20/11/2026) ---------------------------------------
# L'ancien scénario exportait un graphique de 120 x 100 pt avec titre de 30 pt, légende et description et attendait HTTP 200. Depuis P10-10 (D4-D), la zone de tracé
# exportée d'un tel graphique est NULLE dans PowerPoint : l'export est refusé (`zone-tracage-inexploitable`, HTTP 422) au lieu de livrer un graphique illisible.
# L'assertion « HTTP 200 » est donc devenue incorrecte (elle contredisait une protection voulue) : elle est remplacée par deux tests complémentaires.
# Dimensions du test B choisies par mesure (tests/…/mesure_d7bc.py, résultats dans le dossier de preuves) : 120 x 100 refusé (zone-tracage-inexploitable), 150 x 125 refusé
# (legende-donnees-illisibles), dès 180 x 150 autorisé ; retenu : 240 x 200 pt (même taille que LIG), sans modifier aucun seuil d'export.
TEXTES = dict(title="Titre de test", showTitle=True, titleStyle={"fontSizePt": 30}, showLegend=True, legendPosition="bottom", description=DESC)
PETIT, AGRANDI = (120, 100), (240, 200)


def _modele_d7bc(tmp_path, dim_col):
    r, m = modele(tmp_path)
    els = par_nom(m)
    for nom, (w, h) in {"COL": dim_col, "LIG": (240, 200)}.items():
        els[nom]["layout"].update(width=w / 960, height=h / 540)
        els[nom]["style"].update(TEXTES)
        els[nom]["style"].pop("layout", None)
    return r, m, els


def test_d7bc_a_petit_graphique_export_refuse_sans_pptx_ni_modification(tmp_path):
    from fastapi.testclient import TestClient
    from trame import projets
    from trame_api import creer_app
    r, m, els = _modele_d7bc(tmp_path, PETIT)                                          # 120 x 100 pt, titre 30 pt, légende, description : caractéristiques conservées
    p = projets.lire(r, projets.creer(r, m, "D7BC petit")["projectId"])
    avant = json.dumps(p, sort_keys=True)
    client = TestClient(creer_app(r))
    corps = {"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]}
    rapport = client.post(f"/api/projets/{p['projectId']}/export/rapport", json=corps).json()
    assert rapport["exportable"] is False
    blocage = [a for a in rapport["avertissements"] if a["code"] == "zone-tracage-inexploitable"]
    assert len(blocage) == 1 and blocage[0]["niveau"] == "bloquant" and "COL" in blocage[0]["message"] and "espace disponible" in blocage[0]["message"]
    rep = client.post(f"/api/projets/{p['projectId']}/export.pptx", json=corps)
    assert rep.status_code == 422, rep.status_code                                   # refus explicite
    assert rep.headers["content-type"].startswith("application/json") and not rep.content.startswith(b"PK")   # aucun PPTX (ni rasterisé) livré
    assert "espace disponible" in rep.json()["detail"] and "COL" in rep.json()["detail"]
    assert json.dumps(projets.lire(r, p["projectId"]), sort_keys=True) == avant     # projet source strictement inchangé


def test_d7bc_b_graphique_agrandi_export_natif_et_reimport(tmp_path):
    r, m, els = _modele_d7bc(tmp_path, AGRANDI)                                      # mêmes séries, données, titre, description, légende, styles : seules les dimensions changent
    avant = {n: (dict(els[n]["style"]["description"]), els[n]["style"]["title"], dict(els[n]["style"]["titleStyle"]), els[n]["style"]["legendPosition"]) for n in ("COL", "LIG")}
    donnees = {n: json.dumps([els[n]["content"], els[n]["bindings"]], sort_keys=True) for n in ("COL", "LIG")}   # valeurs et propriétés financières
    pptx = exporter(r, m)                                                            # HTTP 200 vérifié par l'aide
    z = zipfile.ZipFile(io.BytesIO(pptx))
    _, graphes = graphes_xml(z)
    assert {"COL", "LIG"} <= set(graphes) and all(len(list(g.iter("{%s}ser" % NS["c"]))) >= 1 for g in graphes.values())   # graphiques natifs
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")]              # jamais rasterisé
    embarques = [n for n in z.namelist() if n.startswith("ppt/embeddings/")]
    assert len(embarques) >= 2 and all(zipfile.ZipFile(io.BytesIO(z.read(n))).testzip() is None for n in embarques)   # classeurs embarqués intègres
    valeurs = sorted(json.dumps([c.value for c in row]) for n in embarques for row in load_workbook(io.BytesIO(z.read(n))).active.iter_rows())
    attendu = {y for s in els["COL"]["content"]["series"] for y in (pt["y"] for pt in s["cachedPoints"])}
    assert attendu <= {v for l in valeurs for v in json.loads(l) if isinstance(v, (int, float))}   # valeurs du graphique présentes dans le classeur
    assert graphes["COL"].find(".//c:legend", NS) is not None                        # légende conservée
    retour = par_nom(reimporter(r, pptx, tmp_path))                                  # passe par _positions_graphe → disposition_automatique
    assert {"COL", "LIG"} <= set(retour)
    for n in ("COL", "LIG"):
        src = {s["seriesKey"]: [pt["y"] for pt in s["cachedPoints"]] for s in els[n]["content"]["series"]}
        got = {s["seriesKey"]: [pt["y"] for pt in s["cachedPoints"]] for s in retour[n]["content"]["series"]}
        assert got == src, n                                                         # valeurs réimportées identiques
    assert {n: (els[n]["style"]["description"], els[n]["style"]["title"], els[n]["style"]["titleStyle"], els[n]["style"]["legendPosition"]) for n in ("COL", "LIG")} == avant   # modèle source intact : titre, description, légende, styles
    assert {n: json.dumps([els[n]["content"], els[n]["bindings"]], sort_keys=True) for n in ("COL", "LIG")} == donnees   # données et propriétés financières inchangées
