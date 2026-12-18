"""P10-12 — axe Y : bornes AUTOMATIQUES non figées dans PowerPoint (défaut relevé à la recette Office de P10-11), bornes manuelles conservées,
intervalles, graduations secondaires, format des valeurs (affichage seul : valeurs brutes intactes), axe Y masqué, ancien axe secondaire,
contrat, réimport. Oracle indépendant : XML du graphique + classeur embarqué (openpyxl) + comparaison des valeurs brutes avant / après."""
import copy
import io
import json

import pytest
from pptx import Presentation

from test_p10_11_d3_d5_export import graphe, cache, export_complet, classeur
from test_p10_11_import_echelle import importer  # noqa: F401
from trame import conversion, projets
from trame.export_graphiques import echelle

PTS = [("2026-01-01", 1.0), ("2026-02-01", 2.0), ("2026-03-01", 1.5), ("2026-04-01", 4.0), ("2026-05-01", 3.0)]
YS = [y for _, y in PTS]


def resolue(vals, zero=False, mini=None, maxi=None):
    """P11-30 : échelle RÉSOLUE par TRAME (même fonction que le Workspace), telle qu'écrite dans le XML : (min, max, intervalle)."""
    bas, haut, pas = echelle(vals, zero, mini, maxi)
    return [repr(float(bas))], [repr(float(haut))], [repr(float(pas))]


def y_axe(tmp, axe_y=None, series=None, genre="line", nom="y", axe_x=None, style=None):
    r, m, ch = graphe(tmp, series or [PTS], {"timeScale": "index", "labelFormat": "monthYear", **(axe_x or {})}, genre, nom=nom, style=style)
    ch["style"]["axisY"] = {**ch["style"].get("axisY", {"show": True, "title": None, "min": None, "max": None, "format": {"kind": "number", "decimals": 1, "currency": None}}), **(axe_y or {})}
    return r, m, ch


def valax(xml):
    return xml.xpath(".//c:valAx")[0]


def scaling(xml):
    a = valax(xml)
    g = lambda t: a.xpath(f"c:scaling/c:{t}/@val")  # noqa: E731
    return g("min"), g("max"), a.xpath("c:majorUnit/@val"), a.xpath("c:minorUnit/@val"), a.xpath("c:minorTickMark/@val")


def test_axe_y_automatique_ecrit_l_echelle_resolue_par_trame(tmp_path):
    r, m, _ = y_axe(tmp_path)
    mn, mx, maj, mino, tick = scaling(export_complet(r, m)[0])
    assert (mn, mx, maj) == resolue(YS) and mino == [] and tick == ["none"]              # P11-30 (remplace P10-12) : échelle TRAME écrite, modèle intact


def test_bornes_manuelles_conservees_exactement_et_l_autre_est_la_borne_resolue(tmp_path):
    for axe in ({"min": 0.5}, {"max": 12.25}, {"min": -3.0, "max": 7.5}):
        r, m, _ = y_axe(tmp_path, axe)
        mn, mx, maj, *_ = scaling(export_complet(r, m)[0])
        assert (mn, mx, maj) == resolue(YS, False, axe.get("min"), axe.get("max")), (axe, mn, mx)
        assert (mn == [repr(float(axe["min"]))]) if "min" in axe else (mx == [repr(float(axe["max"]))])   # la borne manuelle est écrite exactement


def test_intervalle_principal_personnalise_et_secondaires_trois_modes(tmp_path):
    cas = [({"majorStep": 1, "minorMode": "none"}, ["1.0"], [], ["none"]),
           ({"majorStep": 1, "minorMode": "auto"}, ["1.0"], ["0.5"], ["out"]),
           ({"majorStep": 1, "minorMode": "custom", "minorStep": 0.25}, ["1.0"], ["0.25"], ["out"]),
           ({"minorMode": "auto"}, None, [], ["out"]),                                  # principal automatique : intervalle RÉSOLU par TRAME (P11-30), marques natives
           ({"majorStep": 1}, ["1.0"], [], ["none"])]                                   # modifier le principal seul n'active pas le secondaire
    for tk, maj_att, min_att, marque in cas:
        r, m, _ = y_axe(tmp_path, {"min": 0, "max": 5, "ticks": tk})
        _, _, maj, mino, tick = scaling(export_complet(r, m)[0])
        assert (maj, mino, tick) == (resolue(YS, False, 0, 5)[2] if maj_att is None else maj_att, min_att, marque), (tk, maj, mino, tick)
        ligne = valax(export_complet(r, m)[0]).xpath("c:spPr/a:ln/a:solidFill")
        assert bool(ligne) == (marque == ["out"]), (tk, "les marques secondaires exigent une ligne d'axe visible")


def test_empilement_a_100_pour_cent_garde_sa_convention_fixe(tmp_path):
    r, m, ch = graphe(tmp_path, [[("2026-01-01", 1.0), ("2026-01-31", 3.0)], [("2026-01-01", 4.0), ("2026-01-31", 5.0)]], {"timeScale": "time"}, "column", nom="p100")
    ch["style"]["stacking"] = "percent"
    mn, mx, maj, *_ = scaling(export_complet(r, m)[0])
    assert mn == ["0.0"] and mx == ["1.0"] and maj == ["0.25"]                           # convention existante : 0 à 100 %


def test_format_des_valeurs_affichage_seul_valeurs_brutes_intactes(tmp_path):
    attendu = {("number", 0, None): '#,##0', ("number", 2, None): '#,##0.00', ("percent", 1, None): '#,##0.0" %"', ("percent", 3, None): '#,##0.000" %"'}
    pts = [("2026-01-01", 0.125), ("2026-02-01", 12.5), ("2026-03-01", -3.0), ("2026-04-01", 0.0), ("2026-05-01", 1e-9)]
    for (kind, dec, cur), code in attendu.items():
        r, m, ch = y_axe(tmp_path, {"format": {"kind": kind, "decimals": dec, "currency": cur}}, [pts])
        avant = json.dumps(ch["content"], sort_keys=True)
        xml, blob = export_complet(r, m)
        assert valax(xml).xpath("c:numFmt/@formatCode") == [code], (kind, dec, valax(xml).xpath("c:numFmt/@formatCode"))
        assert json.dumps(ch["content"], sort_keys=True) == avant                       # modèle intact
        assert [float(v) for v in cache(xml, 0, "val")] == [y for _, y in pts]          # cache = valeurs brutes (aucun ×100)
        assert [float(l[1]) for l in classeur(blob)[1:]] == [y for _, y in pts]         # classeur embarqué = valeurs brutes


def test_devise_symbole_sans_conversion(tmp_path):
    pts = [("2026-01-01", 100.0), ("2026-02-01", 250.5)]
    codes = {}
    for cur in ("EUR", "USD", "GBP"):
        r, m, ch = y_axe(tmp_path, {"format": {"kind": "currency", "decimals": 2, "currency": cur}}, [pts])
        xml, blob = export_complet(r, m)
        codes[cur] = valax(xml).xpath("c:numFmt/@formatCode")[0]
        assert [float(v) for v in cache(xml, 0, "val")] == [100.0, 250.5]               # changer € en $ ne convertit rien
        assert [float(l[1]) for l in classeur(blob)[1:]] == [100.0, 250.5]
    assert len(set(codes.values())) == 3 and "€" in codes["EUR"] and "$" in codes["USD"] and "£" in codes["GBP"], codes


def test_axe_y_masque_conserve_series_et_reglages(tmp_path):
    r, m, ch = y_axe(tmp_path, {"show": False, "min": 0, "max": 5, "title": "Valeur", "ticks": {"majorStep": 1, "minorMode": "auto"}})
    xml, _ = export_complet(r, m)
    assert valax(xml).xpath("c:delete/@val") == ["1"] and len(xml.xpath(".//c:ser")) == 1       # axe masqué, série conservée
    assert ch["style"]["axisY"]["title"] == "Valeur" and ch["style"]["axisY"]["ticks"]["majorStep"] == 1   # réglages conservés dans le modèle


def test_ancien_graphique_a_deux_axes_conserve_affectations_et_valeurs(tmp_path):
    s1 = [("2026-01-01", 1.0), ("2026-02-01", 2.0)]
    s2 = [("2026-01-01", 1000.0), ("2026-02-01", 2500.0)]
    r, m, ch = y_axe(tmp_path, {}, [s1, s2], "line", nom="deux_axes")
    ch["style"]["axisY2"] = {"show": True, "title": "Droit", "min": None, "max": 3000.0, "format": {"kind": "number", "decimals": 0, "currency": None}}
    ch["style"]["seriesStyles"]["s2"]["axis"] = "secondary"
    avant = json.dumps({"c": ch["content"], "s": ch["style"]["seriesStyles"]}, sort_keys=True)
    xml, blob = export_complet(r, m)
    axes = xml.xpath(".//c:valAx")
    assert len(axes) == 2                                                                # les deux axes verticaux sont conservés
    mn, mx = axes[1].xpath("c:scaling/c:min/@val"), axes[1].xpath("c:scaling/c:max/@val")
    assert (mn, mx) == resolue([1000.0, 2500.0], False, None, 3000.0)[:2] and mx == ["3000.0"]   # axe droit : borne manuelle conservée, minimum = échelle résolue
    assert [float(v) for v in cache(xml, 1, "val")] == [1000.0, 2500.0] and [float(v) for v in cache(xml, 0, "val")] == [1.0, 2.0]
    assert json.dumps({"c": ch["content"], "s": ch["style"]["seriesStyles"]}, sort_keys=True) == avant   # affectation et unités intactes


def test_contrat_axe_y_validation_python(tmp_path):
    for axe in ({"min": 5, "max": 5}, {"min": 9, "max": 1}, {"ticks": {"minorMode": "custom"}}, {"ticks": {"majorStep": -1}}, {"ticks": {"majorStep": 0}},
                {"ticks": {"minorMode": "souvent"}}, {"ticks": {"grille": True}}):
        r, m, _ = y_axe(tmp_path, axe)
        with pytest.raises(projets.ProjetInvalide):
            projets.creer(r, m, "invalide")
    for axe in ({"min": 1, "max": 2}, {"ticks": {"majorStep": 2, "minorMode": "custom", "minorStep": 0.5}}, {"ticks": {"minorMode": "none"}}):
        r, m, _ = y_axe(tmp_path, axe)
        projets.creer(r, m, "valide")


def test_reimport_bornes_automatiques_figees_et_manuelles_manuelles(tmp_path):
    r, m, _ = y_axe(tmp_path)                                                           # axe Y automatique → export → réimport
    rep_xml, _ = export_complet(r, m)
    # P11-30 : l'échelle résolue est écrite ; réimportée, elle devient un réglage MANUEL (PowerPoint ne distingue pas « figé » de « manuel ») : compromis documenté
    for manuel, attendu in (({}, tuple(float(v[0]) for v in resolue(YS)[:2])), ({"min": 0.5, "max": 12.0}, (0.5, 12.0)),
                            ({"max": 12.0}, (float(resolue(YS, False, None, 12.0)[0][0]), 12.0))):
        r, m, _ = y_axe(tmp_path, manuel, nom="ri")
        p = projets.creer(r, m, "ri")
        from fastapi.testclient import TestClient
        from trame_api import creer_app
        rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
        src = tmp_path / "ri.pptx"
        src.write_bytes(rep.content)
        m2, _ = conversion.convertir(r, src, None, src.name)
        ch2 = next(e for s in m2["slides"] for e in s["elements"] if e["kind"] == "chart")
        assert (ch2["style"]["axisY"]["min"], ch2["style"]["axisY"]["max"]) == attendu, manuel
        assert [p["y"] for p in ch2["content"]["series"][0]["cachedPoints"]] == [y for _, y in PTS]


def test_reimport_intervalles_et_marques_secondaires_relus_dans_le_fichier(tmp_path):
    r, m, _ = y_axe(tmp_path, {"min": 0, "max": 5, "ticks": {"majorStep": 1, "minorMode": "custom", "minorStep": 0.25}})
    p = projets.creer(r, m, "ri2")
    from fastapi.testclient import TestClient
    from trame_api import creer_app
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    src = tmp_path / "ri2.pptx"
    src.write_bytes(rep.content)
    m2, _ = conversion.convertir(r, src, None, src.name)
    ch2 = next(e for s in m2["slides"] for e in s["elements"] if e["kind"] == "chart")
    assert ch2["style"]["axisY"]["ticks"] == {"majorStep": 1.0, "minorMode": "custom", "minorStep": 0.25}, ch2["style"]["axisY"]
    projets.creer(r, m2, "valide-apres-import")                                         # le contrat accepte l'import
