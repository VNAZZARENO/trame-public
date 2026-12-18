"""T05.22 — nouvelles formes, texte dans une forme, connecteurs, côté serveur.

Validation (mêmes cas que le navigateur : tests/cas_formes_t05_22.py, parité dans tests/contrat_poc2/
test_formes_t05_22_contrat.py), enregistrement réel par l'API (TestClient, dossier temporaire), copie de projet
(connecteurs remappés), import PowerPoint (formes prédéfinies, miroirs, connecteurs reliés) sur des fichiers générés.
"""
import copy
import json
from pathlib import Path

import pytest
from pptx import Presentation
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.util import Emu, Pt

from cas_formes_t05_22 import CAS, FIXTURE, NOUVEAUX_TYPES, base, el, projet
from test_trame import client, reglages  # noqa: F401 — serveur Trame de test sur un dossier temporaire
from trame import conversion, formes, poc2, projets


@pytest.mark.parametrize("nom, mutation, valide", CAS, ids=[c[0] for c in CAS])
def test_validation_serveur(nom, mutation, valide):
    erreurs = projets.erreurs(projet(mutation))
    assert (erreurs == []) is valide, (nom, erreurs)


def test_anciens_projets_inchanges_et_valides():
    assert projets.erreurs(copy.deepcopy(FIXTURE)) == []
    poc1 = json.loads((Path(__file__).parent / "contrat_poc2" / "fixtures" / "poc1_complet.json").read_text(encoding="utf-8"))
    migre, _ = poc2.migrer(poc1)
    assert projets.erreurs(migre) == []
    assert all(set(e["content"]) == {"shapeType"} for s in migre["slides"] for e in s["elements"] if e["kind"] == "shape")


def test_message_situe_pour_une_reference_orpheline():
    p = base()
    el(p, "el-t22-lien")["content"]["connector"]["end"]["elementId"] = "el-inexistant"
    erreurs = projets.erreurs(p)
    assert len(erreurs) == 1 and "sld-p2-03/el-t22-lien" in erreurs[0] and "orpheline" in erreurs[0], erreurs


# -- copie de projet : connecteurs vers les copies, aucune référence orpheline -----------------------------------------

def test_copie_de_projet_garde_les_connexions_vers_les_copies():
    source = base()
    copie = projets.copie(source)
    assert projets.erreurs(copie) == []
    lien = next(e for s in copie["slides"] for e in s["elements"] if e["name"] == "el-t22-lien")
    k = lien["content"]["connector"]
    ids = {e["name"]: e["elementId"] for s in copie["slides"] for e in s["elements"]}
    assert k["start"]["elementId"] == ids["Forme"] and k["end"]["elementId"] == ids["el-t22-rect"]
    assert k["start"]["elementId"] != "el-p2-forme" and (k["start"]["site"], k["end"]["site"]) == ("bottom", "top")


def test_relier_copies_detache_un_objet_absent():
    p = base()
    lien = copy.deepcopy(el(p, "el-t22-lien"))
    poc2.relier_copies([lien], {"el-p2-forme": "el-nouveau"})
    k = lien["content"]["connector"]
    assert k["start"]["elementId"] == "el-nouveau"
    assert k["end"] == {"elementId": None, "site": None, "exit": None, "x": 0.5, "y": 1}


# -- enregistrement réel par l'API -------------------------------------------------------------------------------------

def _creer(client):  # noqa: F811
    projet_id = client.post("/api/projets", json={"nom": "T05.22"}).json()["projectId"]
    return projet_id, {**base(), "projectId": projet_id}


def test_enregistrement_relecture_et_duplication(client):  # noqa: F811
    projet_id, p = _creer(client)
    for g in NOUVEAUX_TYPES[:3]:
        el(p, "el-p2-forme")["content"]["shapeType"] = g
    r = client.put(f"/api/projets/{projet_id}", json={"projet": p, "base": 0})
    assert r.status_code == 200, r.text
    relu = client.get(f"/api/projets/{projet_id}").json()
    for eid in ("el-t22-rect", "el-t22-lien", "el-t22-libre", "el-p2-forme"):
        assert el(relu, eid)["content"] == el(p, eid)["content"] and el(relu, eid)["style"] == el(p, eid)["style"], eid
        assert el(relu, eid)["layout"] == el(p, eid)["layout"], eid
    copie = client.post(f"/api/projets/{projet_id}/dupliquer", json={}).json()
    double = client.get(f"/api/projets/{copie['projectId']}").json()
    lien = next(e for s in double["slides"] for e in s["elements"] if e["name"] == "el-t22-lien")
    ids = {e["elementId"] for s in double["slides"] for e in s["elements"]}
    assert lien["content"]["connector"]["start"]["elementId"] in ids and lien["content"]["connector"]["end"]["elementId"] in ids


@pytest.mark.parametrize("nom, mutation", [(c[0], c[1]) for c in CAS if not c[2]][:12] + [
    (c[0], c[1]) for c in CAS if c[0] in ("référence orpheline", "objet d'une autre slide", "connecteur pivoté", "texte sur une ligne")])
def test_enregistrement_invalide_refuse_422_sans_toucher_au_fichier(client, reglages, nom, mutation):  # noqa: F811
    projet_id, p = _creer(client)
    assert client.put(f"/api/projets/{projet_id}", json={"projet": p, "base": 0}).status_code == 200
    fichier = reglages.projets / f"{projet_id}.json"
    avant = fichier.read_bytes()
    mutation(p)
    r = client.put(f"/api/projets/{projet_id}", json={"projet": p, "base": 1})
    assert r.status_code == 422, (nom, r.status_code, r.text[:300])
    assert fichier.read_bytes() == avant


# -- géométrie : même calcul que le navigateur -------------------------------------------------------------------------

def test_sites_d_ancrage_sur_le_contour_et_tournes():
    W, H = 960, 540
    rect = {"kind": "shape", "content": {"shapeType": "rect"}, "layout": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.2, "rotation": 0}}
    (x, y), sortie = formes.ancre(rect, "right", W, H)
    assert (round(x, 6), round(y, 6), sortie) == (288.0, 108.0, "right")
    tri = dict(rect, content={"shapeType": "triangle"})
    (x, y), _ = formes.ancre(tri, "left", W, H)   # côté gauche du triangle, à mi-hauteur
    assert (round(x, 6), round(y, 6)) == (round(96 + 192 / 4, 6), 108.0)
    tourne = dict(rect, layout=dict(rect["layout"], rotation=90))
    (x, y), sortie = formes.ancre(tourne, "top", W, H)   # le haut, tourné de 90°, sort à droite
    assert sortie == "right" and abs(x - (192 + 54)) < 1e-6 and abs(y - 108) < 1e-6


def test_miroirs():
    assert formes.geometrie_retournee("arrowRight", True, False) == ("arrowLeft", 0.0)
    assert formes.geometrie_retournee("arrowUp", False, True) == ("arrowDown", 0.0)
    assert formes.geometrie_retournee("rightTriangle", True, True) == ("rightTriangle", 180.0)
    assert formes.geometrie_retournee("rightTriangle", True, False) == (None, 0.0)
    assert formes.geometrie_retournee("chevron", False, False) == ("chevron", 0.0)


# -- import PowerPoint -------------------------------------------------------------------------------------------------

PRESETS = [(MSO_SHAPE.ISOSCELES_TRIANGLE, "triangle"), (MSO_SHAPE.RIGHT_TRIANGLE, "rightTriangle"), (MSO_SHAPE.DIAMOND, "diamond"),
           (MSO_SHAPE.REGULAR_PENTAGON, "pentagon"), (MSO_SHAPE.HEXAGON, "hexagon"), (MSO_SHAPE.PARALLELOGRAM, "parallelogram"),
           (MSO_SHAPE.TRAPEZOID, "trapezoid"), (MSO_SHAPE.RIGHT_ARROW, "arrowRight"), (MSO_SHAPE.LEFT_ARROW, "arrowLeft"),
           (MSO_SHAPE.UP_ARROW, "arrowUp"), (MSO_SHAPE.DOWN_ARROW, "arrowDown"), (MSO_SHAPE.LEFT_RIGHT_ARROW, "arrowLeftRight"),
           (MSO_SHAPE.UP_DOWN_ARROW, "arrowUpDown"), (MSO_SHAPE.CHEVRON, "chevron"), (MSO_SHAPE.PENTAGON, "homePlate")]


def _importer(reglages, tmp_path, construire):  # noqa: F811
    pres = Presentation()
    pres.slide_width, pres.slide_height = Emu(12192000), Emu(6858000)
    diapo = pres.slides.add_slide(pres.slide_layouts[6])
    construire(diapo)
    chemin = tmp_path / "formes.pptx"
    pres.save(chemin)
    p, bilan = conversion.convertir(reglages, chemin, None, "formes.pptx")
    assert projets.erreurs(p) == [], projets.erreurs(p)[:5]
    return p, bilan, [e for e in p["slides"][0]["elements"]]


def _remplir(forme):
    forme.fill.solid()
    from pptx.dml.color import RGBColor
    forme.fill.fore_color.rgb = RGBColor(0x24, 0x52, 0x8F)
    forme.line.color.rgb = RGBColor(0x10, 0x18, 0x28)


def test_import_des_formes_predefinies_en_formes_modifiables(reglages, tmp_path):  # noqa: F811
    def construire(d):
        for i, (preset, _) in enumerate(PRESETS):
            f = d.shapes.add_shape(preset, Emu(400000 + (i % 5) * 2200000), Emu(400000 + (i // 5) * 2000000), Emu(1800000), Emu(1200000))
            _remplir(f)
            f.rotation = 15 if i == 0 else 0
    p, bilan, els = _importer(reglages, tmp_path, construire)
    types = [e["content"]["shapeType"] for e in els if e["kind"] == "shape"]
    assert types == [t for _, t in PRESETS] and bilan["en_image"] == 0 and bilan["perdus"] == 0
    assert els[0]["layout"]["rotation"] == 15 and all(e["style"]["fill"] for e in els)


def test_import_miroirs_et_ajustements(reglages, tmp_path):  # noqa: F811
    def construire(d):
        for preset, h, v in ((MSO_SHAPE.RIGHT_ARROW, True, False), (MSO_SHAPE.UP_ARROW, False, True),
                             (MSO_SHAPE.RIGHT_TRIANGLE, True, True), (MSO_SHAPE.RIGHT_TRIANGLE, True, False)):
            f = d.shapes.add_shape(preset, Emu(500000), Emu(500000), Emu(1500000), Emu(1000000))
            _remplir(f)
            xfrm = f._element.spPr.xfrm
            if h:
                xfrm.set("flipH", "1")
            if v:
                xfrm.set("flipV", "1")
        f = d.shapes.add_shape(MSO_SHAPE.CHEVRON, Emu(500000), Emu(3000000), Emu(1500000), Emu(1000000))
        _remplir(f)
        f.adjustments[0] = 0.2
    p, bilan, els = _importer(reglages, tmp_path, construire)
    assert [e["content"].get("shapeType") if e["kind"] == "shape" else e["kind"] for e in els] == \
        ["arrowLeft", "arrowDown", "rightTriangle", "image", "chevron"]
    assert els[2]["layout"]["rotation"] == -180 or els[2]["layout"]["rotation"] == 180
    assert "proportions" in (els[4]["description"] or "") and bilan["perdus"] == 1   # sans rendu : découpe signalée perdue


def test_import_forme_sans_remplissage_uni_ni_contour_reste_une_decoupe(reglages, tmp_path):  # noqa: F811
    """Remplissage de groupe, dégradé… sans contour : l'atelier ne sait pas le dessiner ; la découpe du rendu (comme avant
    T05.22) le montre fidèlement. Constaté sur des fichiers réels (grpFill)."""
    def construire(d):
        f = d.shapes.add_shape(MSO_SHAPE.TRAPEZOID, Emu(500000), Emu(500000), Emu(1500000), Emu(1000000))
        f.line.fill.background()
        from lxml import etree
        sppr = f._element.spPr
        etree.SubElement(sppr, "{http://schemas.openxmlformats.org/drawingml/2006/main}grpFill")
        sppr.insert(2, sppr[-1])   # après a:prstGeom, avant a:ln (ordre du schéma)
    _, bilan, els = _importer(reglages, tmp_path, construire)
    assert [e["kind"] for e in els] == ["image"] and els[0]["content"]["alt"].startswith("Forme")


def test_import_connecteurs_relies_coudes_courbes_et_fleches(reglages, tmp_path):  # noqa: F811
    def construire(d):
        # connecteur lu AVANT les formes qu'il relie (ordre de pile) : il les attend
        c1 = d.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Emu(0), Emu(0), Emu(100), Emu(100))
        a = d.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(1000000), Emu(1000000), Emu(2000000), Emu(1000000))
        b = d.shapes.add_shape(MSO_SHAPE.OVAL, Emu(6000000), Emu(3000000), Emu(2000000), Emu(1000000))
        for f in (a, b):
            _remplir(f)
        c1.begin_connect(a, 3)   # côté droit du rectangle
        c1.end_connect(b, 1)     # PowerPoint : site 1 de l'ellipse (gauche)
        c2 = d.shapes.add_connector(MSO_CONNECTOR.ELBOW, Emu(0), Emu(0), Emu(100), Emu(100))
        c2.begin_connect(a, 2)
        c2.end_connect(b, 0)
        c3 = d.shapes.add_connector(MSO_CONNECTOR.CURVE, Emu(2000000), Emu(5000000), Emu(5000000), Emu(6000000))
        ln = c3.line._get_or_add_ln()
        from lxml import etree
        etree.SubElement(ln, "{http://schemas.openxmlformats.org/drawingml/2006/main}tailEnd").set("type", "triangle")
        d.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Emu(500000), Emu(6000000), Emu(3000000), Emu(6000000))   # trait simple
    p, _, els = _importer(reglages, tmp_path, construire)
    par_nom = {e["kind"] + ":" + (e["content"].get("shapeType") or ""): e for e in els}
    lies = [e for e in els if e["kind"] == "shape" and e["content"]["shapeType"] == "connector"]
    assert len(lies) == 3 and "shape:line" in par_nom   # le trait simple reste une ligne (comme avant T05.22)
    rect = next(e for e in els if e["content"].get("shapeType") == "rect")
    ovale = next(e for e in els if e["content"].get("shapeType") == "ellipse")
    k1, k2, k3 = (c["content"]["connector"] for c in lies)
    assert (k1["route"], k1["start"]["elementId"], k1["start"]["site"]) == ("straight", rect["elementId"], "right")
    assert (k1["end"]["elementId"], k1["end"]["site"]) == (ovale["elementId"], "left")
    assert k2["route"] == "elbow" and k2["start"]["elementId"] == rect["elementId"] and k2["start"]["site"] == "bottom"
    assert k2["end"]["elementId"] == ovale["elementId"] and k2["end"]["site"] == "top"
    assert k3["route"] == "curved" and k3["start"]["elementId"] is None and lies[2]["style"]["arrowEnd"] == "triangle"
