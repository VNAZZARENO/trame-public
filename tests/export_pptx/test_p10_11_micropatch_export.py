"""P10-11 micro-patch final — export : blocage RÉEL des empilements ambigus (PPTX et PDF, parcours HTTP / générateur), doublons hors
fenêtre, dernier point visible (index des étiquettes dans le XML), garde-fous numériques, trois modes de graduations secondaires
et marques natives. Oracle indépendant : XML + classeur embarqué, réponses HTTP réelles, journal d'erreurs du plan."""
import copy
import io
import math

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation

from test_p10_11_d3_d5_export import graphe, cache, export_complet, jour
from trame import export_graphiques as G, export_pdf, projets
from trame_api import creer_app

DOUBLONS_A = [("2026-01-01", 1.0), ("2026-01-01", 9.0), ("2026-01-31", 3.0)]
B = [("2026-01-01", 4.0), ("2026-01-31", 5.0)]


def empile(tmp, series, genre="column", mode="stacked", nom="e", axe=None):
    r, m, ch = graphe(tmp, series, {"timeScale": "time", **(axe or {})}, genre, nom=nom)
    ch["style"]["stacking"] = mode
    return r, m, ch


def post(r, m, fmt="pptx"):
    p = projets.creer(r, m, "export")
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.{fmt}", json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    return rep, p


# ---------------------------------------------------------------- D8-B : blocage réel
def test_d8b_export_pptx_refuse_422_avec_slide_et_graphique(tmp_path):
    for genre, mode in (("column", "stacked"), ("area", "stacked"), ("column", "percent")):
        r, m, ch = empile(tmp_path, [DOUBLONS_A, B], genre, mode, nom=f"b{genre}{mode}")
        rep, _ = post(r, m)
        assert rep.status_code == 422, rep.status_code                                # aucun fichier livré
        assert "application/vnd.openxmlformats" not in rep.headers.get("content-type", "")
        assert "Slide 1" in rep.text and ch["name"] in rep.text and "ambigu" in rep.text, rep.text


def test_d8b_export_pdf_bloque_avant_le_rendu(tmp_path):
    r, m, _ = empile(tmp_path, [DOUBLONS_A, B], "column", "stacked", nom="pdfb")
    p = projets.creer(r, m, "pdf")
    res = export_pdf._generer(r, projets.lire(r, p["projectId"]), True)               # bloqué avant le moteur de rendu : aucun navigateur, aucun octet
    assert res.octets is None and res.bloquant
    assert [a for a in res.avertissements if a["code"] == "empilement-ambigu" and "Slide 1" in a["message"]]


def test_d8b_graphiques_ordinaires_et_non_empiles_exportes(tmp_path):
    r, m, _ = empile(tmp_path, [[("2026-01-01", 1.0), ("2026-01-31", -3.0)], [("2026-01-01", 4.0), ("2026-01-31", None)]], nom="ord")
    rep, _ = post(r, m)
    assert rep.status_code == 200 and len(Presentation(io.BytesIO(rep.content)).slides[0].shapes[0].chart.plots[0].series) == 2
    r, m, _ = graphe(tmp_path, [DOUBLONS_A, B], {"timeScale": "time"}, "column", nom="nonemp")
    assert post(r, m)[0].status_code == 200                                            # doublons sans empilement : exporté (D3)


def test_d8b_plusieurs_graphiques_un_seul_invalide_puis_correction(tmp_path):
    r, m, ch = empile(tmp_path, [DOUBLONS_A, B], nom="invalide")
    bon = copy.deepcopy(ch)
    bon["elementId"], bon["name"] = projets.nouvel_id("el"), "GraphiqueSain"
    bon["style"].pop("stacking")
    for liaison, serie in zip(bon["bindings"], bon["content"]["series"]):
        nouveau = projets.nouvel_id("bnd")
        liaison["bindingId"] = serie["bindingId"] = nouveau
    bon["layout"] = {**ch.get("layout", {}), "xPt": 20, "yPt": 300} if "layout" in ch else ch.get("layout")
    diapo = next(s for s in m["slides"] if ch in s["elements"])
    diapo["elements"].append(bon)
    rep, _ = post(r, m)
    assert rep.status_code == 422 and ch["name"] in rep.text and "GraphiqueSain" not in rep.text      # seul le graphique fautif est nommé
    for s in ch["content"]["series"]:                                                 # correction : observations dupliquées retirées
        vus, propres = set(), []
        for p in s["cachedPoints"]:
            if p["x"] not in vus:
                vus.add(p["x"]), propres.append(p)
        s["cachedPoints"] = propres
    rep, _ = post(r, m)
    assert rep.status_code == 200, rep.text                                            # nouvelle tentative après correction


def test_d8c_doublons_hors_fenetre_bloquent_avec_diagnostic_explicite(tmp_path):
    r, m, _ = empile(tmp_path, [DOUBLONS_A, B], nom="hors", axe={"min": "2026-01-02"})
    rep, _ = post(r, m)
    assert rep.status_code == 422 and "HORS de la période" in rep.text, rep.text
    r, m, _ = empile(tmp_path, [DOUBLONS_A, B], nom="dedans", axe={"min": "2026-01-01"})   # doublons dans la période affichée : message « visible »
    rep, _ = post(r, m)
    assert rep.status_code == 422 and "HORS" not in rep.text
    r, m, _ = empile(tmp_path, [[("2026-01-02", 1.0), ("2026-01-31", 3.0)], [("2026-01-02", 4.0), ("2026-01-31", 5.0)]], nom="sain", axe={"min": "2026-01-02"})
    assert post(r, m)[0].status_code == 200


# ---------------------------------------------------------------- D9-B : dernier point visible
def etiquette_conservee(xml, rang_serie=0):
    """Index de ligne dont l'étiquette n'est PAS supprimée (c:dLbl c:delete) pour la série ; None si toutes supprimées."""
    ser = xml.xpath(".//c:ser")[rang_serie]
    n = int(ser.xpath("c:cat//c:ptCount/@val")[0])
    supprimes = {int(i) for i in ser.xpath("c:dLbls/c:dLbl[c:delete/@val='1']/c:idx/@val")}
    gardes = [i for i in range(n) if i not in supprimes]
    return gardes[0] if len(gardes) == 1 else (None if not gardes else gardes)


def avec_etiquette(tmp, series, axe=None, nom="d9", genre="line"):
    r, m, ch = graphe(tmp, series, {"timeScale": "time", **(axe or {})}, genre, nom=nom)
    ch["style"]["dataLabels"] = {"show": True, "lastPointOnly": True, "position": "above"}
    return export_complet(r, m)


def test_d9b_dernier_point_visible_index_et_valeurs_dans_le_xml_et_le_classeur(tmp_path):
    base = [("2026-01-01", 1.0), ("2026-01-02", 2.0), ("2026-01-31", 3.0)]
    cas = [
        ("chrono", base, {}, "2026-01-31"),
        ("desordre", [base[2], base[0], base[1]], {}, "2026-01-31"),
        ("limite_max", base, {"max": "2026-01-02"}, "2026-01-02"),            # le 31/01 est exclu par la limite : l'étiquette est sur le 02/01
        ("manquante", [("2026-01-01", 1.0), ("2026-01-02", 2.0), ("2026-01-31", None)], {}, "2026-01-02"),
        ("limite_min", base, {"min": "2026-01-02"}, "2026-01-31"),
    ]
    for nom, pts, axe, attendu in cas:
        xml, blob = avec_etiquette(tmp_path, [pts], axe, nom=nom)
        i = etiquette_conservee(xml)
        cats = [int(float(v)) for v in cache(xml, 0, "cat")]
        assert i is not None and cats[i] == jour(attendu), (nom, i, cats)               # la ligne étiquetée porte bien la date attendue
        assert [float(v) if v is not None else None for v in cache(xml, 0, "val")][i] is not None
    # toutes les observations hors limites : aucune étiquette créée artificiellement
    xml, _ = avec_etiquette(tmp_path, [base], {"min": "2027-01-01", "max": "2027-02-01"}, nom="tout_hors")
    assert etiquette_conservee(xml) is None


def test_d9b_plusieurs_series_dates_identiques_et_zero_valide(tmp_path):
    s1 = [("2026-01-01", 1.0), ("2026-01-31", 0.0)]                                   # zéro = valeur valide (dernier point)
    s2 = [("2026-01-01", 5.0), ("2026-01-15", 6.0)]                                   # autre date de fin
    r, m, ch = graphe(tmp_path, [s1, s2], {"timeScale": "time"}, "line", nom="multi")
    ch["style"]["dataLabels"] = {"show": True, "lastPointOnly": True, "position": "above"}
    xml, _ = export_complet(r, m)
    cats = [int(float(v)) for v in cache(xml, 0, "cat")]
    assert cats[etiquette_conservee(xml, 0)] == jour("2026-01-31") and cats[etiquette_conservee(xml, 1)] == jour("2026-01-15")
    ident = [("2026-01-31", 3.0), ("2026-01-31", 7.0), ("2026-01-01", 1.0)]          # même date : dernier enregistré (ordre stable)
    xml, _ = avec_etiquette(tmp_path, [ident], nom="ident")
    i = etiquette_conservee(xml)
    assert float(cache(xml, 0, "val")[i]) == 7.0


def test_d9b_mode_index_inchange(tmp_path):
    r, m, ch = graphe(tmp_path, [[("2026-01-31", 3.0), ("2026-01-01", 1.0), ("2026-01-02", 2.0)]], {"timeScale": "index", "labelFormat": "day"}, "line", nom="idx")
    ch["style"]["dataLabels"] = {"show": True, "lastPointOnly": True, "position": "above"}
    xml, _ = export_complet(r, m)
    assert etiquette_conservee(xml) == 2                                              # dernier enregistré (comportement historique)


# ---------------------------------------------------------------- D10-B : valeurs extrêmes
@pytest.mark.parametrize("donnees,mini,maxi", [([1, 5], 1e16, None), ([1, 5], None, -1e16), ([1e16, 2e16], 1e16, None), ([1e-300], None, None),
                                               ([5, 5], None, None), ([1e15], 1e15, None), ([-1e16], None, -1e16), ([3], 1e16 + 2, None)])
def test_d10b_echelle_extreme_toujours_distincte_et_finie(donnees, mini, maxi):
    bas, haut, pas = G.echelle(donnees, False, mini, maxi)
    assert math.isfinite(bas) and math.isfinite(haut) and haut > bas and pas > 0
    if mini is not None:
        assert bas == mini
    if maxi is not None:
        assert haut == maxi


def test_d10b_echelle_non_representable_erreur_explicite_et_export_bloque(tmp_path):
    with pytest.raises(G.EchelleImpossible):
        G.echelle([1], False, 1.797e308, None)
    r, m, _ = graphe(tmp_path, [[(1, 2.0), (5, 3.0)]], {"min": 1.797e308}, "scatter", nom="infini", kind="number")
    rep, _ = post(r, m)
    assert rep.status_code == 422 and "non représentable" in rep.text                 # diagnostic explicite, pas d'exception 500


# ---------------------------------------------------------------- D11-B / D11-C : trois modes + marques natives
def test_d11b_trois_modes_export_et_marques_natives(tmp_path):
    pts = [(7, 1.0), (13, 3.0)]
    cas = [({"majorStep": 2, "minorMode": "none"}, None), ({"majorStep": 2, "minorMode": "auto"}, "1.0"),
           ({"majorStep": 2, "minorMode": "custom", "minorStep": 0.5}, "0.5"), ({"majorStep": 2}, "1.0"),             # V83 implicite : auto
           ({"majorStep": 2, "minorStep": 0.5}, "0.5")]                                                              # ancien personnalisé conservé
    for tk, attendu in cas:
        r, m, _ = graphe(tmp_path, [pts], {"min": 7, "max": 13, "ticks": tk}, "scatter", nom="m", kind="number")
        ax = export_complet(r, m)[0].xpath(".//c:valAx")[0]
        assert ax.xpath("c:minorUnit/@val") == ([attendu] if attendu else []), tk
        assert ax.xpath("c:minorTickMark/@val") == (["out"] if attendu else ["none"]), tk   # D11-C : marques réellement visibles / masquées
        assert ax.xpath("c:majorUnit/@val") == ["2.0"]
    r, m, _ = graphe(tmp_path, [pts], {"min": 7, "max": 13}, "scatter", nom="sans", kind="number")
    ax = export_complet(r, m)[0].xpath(".//c:valAx")[0]
    assert not ax.xpath("c:minorUnit") and ax.xpath("c:minorTickMark/@val") == ["none"]       # ancien graphique sans ticks : aucune secondaire
    assert not export_complet(r, m)[0].xpath(".//c:valAx/c:minorGridlines")                    # jamais de quadrillage secondaire (P10-13)


def test_d11b_contrat_minormode_valide_python(tmp_path):
    for tk in ({"minorMode": "custom"}, {"minorMode": "custom", "minorStep": 0}, {"minorMode": "souvent"}):
        r, m, _ = graphe(tmp_path, [[(7, 1.0), (13, 3.0)]], {"min": 7, "max": 13, "ticks": tk}, "scatter", nom="cv", kind="number")
        with pytest.raises(projets.ProjetInvalide, match="minorMode"):
            projets.creer(r, m, "cv")
    r, m, _ = graphe(tmp_path, [[(7, 1.0), (13, 3.0)]], {"min": 7, "max": 13, "ticks": {"minorMode": "none"}}, "scatter", nom="cok", kind="number")
    projets.creer(r, m, "ok")
