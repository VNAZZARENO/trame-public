"""Tests sans LibreOffice ni réseau : le rendu est simulé, le DataLoader remplacé par un faux."""
import base64
import copy
import io
import json
import re
import subprocess
from pathlib import Path
from urllib.parse import urlparse
from urllib.request import url2pathname

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Emu, Pt

from config import Settings
from trame import conversion, donnees, lecture, magasin, projets
from trame_api import creer_app

PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c6360000002000001e221bc330000000049454e44ae426082")


def _pptx(masquer_la_deuxieme=False, format_43=False) -> bytes:
    pres = Presentation()
    if not format_43:
        pres.slide_width, pres.slide_height = Emu(12192000), Emu(6858000)
    largeur, hauteur = pres.slide_width, pres.slide_height
    d1 = pres.slides.add_slide(pres.slide_layouts[5])
    d1.shapes.title.text = "Performance  du fonds"
    donnees_graphe = CategoryChartData()
    donnees_graphe.categories = ["2024", "2025"]
    donnees_graphe.add_series("Fonds", (1.0, 2.0))
    donnees_graphe.add_series("Indice", (1.5, 1.8))
    d1.shapes.add_chart(XL_CHART_TYPE.LINE, largeur // 4, hauteur // 4, largeur // 2, hauteur // 2, donnees_graphe)
    zone = d1.shapes.add_textbox(0, 0, largeur // 5, hauteur // 10)
    zone.text_frame.text = "Commentaire"
    zone.text_frame.paragraphs[0].runs[0].font.size = Pt(20)
    zone.text_frame.paragraphs[0].runs[0].font.bold = True
    forme = d1.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, hauteur - hauteur // 10, largeur // 10, hauteur // 10)
    forme.fill.solid()
    forme.fill.fore_color.rgb = RGBColor(0x3B, 0x20, 0x99)
    d1.shapes.add_shape(MSO_SHAPE.STAR_5_POINT, largeur - largeur // 10, 0, largeur // 10, hauteur // 10)
    d2 = pres.slides.add_slide(pres.slide_layouts[6])
    tableau = d2.shapes.add_table(3, 2, 0, 0, largeur // 2, hauteur // 2).table
    for i, (a, b) in enumerate([("Fonds", "Perf"), ("FUND_A", "1,5 %"), ("FUND_B", "abc")]):
        tableau.cell(i, 0).text, tableau.cell(i, 1).text = a, b
    d2.shapes.add_picture(io.BytesIO(PNG), largeur // 2, hauteur // 2, largeur // 4, hauteur // 4)
    groupe = d2.shapes.add_group_shape()
    groupe.shapes.add_picture(io.BytesIO(PNG), Emu(1000), Emu(2000), Emu(3000), Emu(4000))
    if masquer_la_deuxieme:
        d2._element.set("show", "0")
    tampon = io.BytesIO()
    pres.save(tampon)
    return tampon.getvalue()


def _faux_rendu(chemin, dossier, resolution=110, delai=600):
    visibles = [d for d in lecture.inventaire(chemin)["diapositives"] if not d["masquee"]]
    dossier.mkdir(parents=True, exist_ok=True)
    for rang in range(1, len(visibles) + 1):
        Image.new("RGB", (160, 90), (200, 30, 30)).save(dossier / f"{rang:03d}.png")
    return len(visibles)


UNIVERS = [{"universe": "sx5e", "label": "Euro Stoxx 50", "name": "Euro Stoxx 50", "description": "Composition de l'Euro Stoxx 50.",
             "labels": ["actions", "indices"], "in_store": True, "data_age_bd": 1,
            "last_run": {"status": "ok", "finished_at": "2026-10-14T08:00:00+00:00"}},
           {"universe": "spx", "label": "spx", "in_store": False}]
MEMBRES = [{"ticker": "OR FP", "name": "L'OREAL", "description": "", "status": "active", "first_valid": "2013-01-01", "last_valid": "2026-09-21"},
           {"ticker": "SAP GY", "name": "SAP", "description": "Logiciels", "status": "active", "first_valid": "2015-01-01", "last_valid": "2026-09-21"},
           {"ticker": "OLD FP", "name": "Ancien", "description": "", "status": "deprecated", "first_valid": None, "last_valid": None}]
QUALITE = [{"field": "price", "first_date": "2013-01-01", "last_date": "2026-09-21", "frequency": "quotidienne",
            "update_frequency": "quotidienne", "missing_active": []},
           {"field": "EPS", "first_date": "2014-01-01", "last_date": "2026-09-21", "frequency": "quotidienne",
            "update_frequency": "trimestrielle", "missing_active": ["SAP GY"]}]


def faux_dataloader(chemin):
    if chemin == "/universes":
        return UNIVERS
    if chemin.endswith("/members"):
        return MEMBRES
    if "/quality" in chemin:
        return QUALITE
    if chemin == "/labels":
        return [{"id": "actions", "libelle": "Actions"}, {"id": "indices", "libelle": "Indices"}]
    if "/series?" in chemin:
        dates = ["2026-07-30", "2026-07-31", "2026-08-31", "2026-09-01", "2026-09-21"]
        return {"dates": dates, "OR FP": [1.0, 2.0, 3.0, None, 5.0], "tickers": ["OR FP"]}
    raise AssertionError(chemin)


@pytest.fixture
def reglages(tmp_path):
    return Settings(data_dir=tmp_path)


@pytest.fixture
def client(reglages, monkeypatch):
    monkeypatch.setattr(lecture, "rendre", _faux_rendu)
    donnees.vider_cache()
    app = creer_app(reglages)
    app.state.lancer = lambda depot_id: magasin.traiter_depot(reglages, depot_id)
    app.state.dataloader = faux_dataloader
    return TestClient(app)


def _deposer(client, contenu=None, nom="Fonds FUND_A.pptx", auteur="Alice"):
    return client.post("/api/depots", files={"fichier": (nom, contenu or _pptx(), "application/octet-stream")}, data={"auteur": auteur})


# -- lecture ------------------------------------------------------------------------------

def test_inventaire_positions_et_genres(tmp_path):
    chemin = tmp_path / "p.pptx"
    chemin.write_bytes(_pptx())
    inv = lecture.inventaire(chemin)
    d1, d2 = inv["diapositives"]
    assert d1["titre"] == "Performance du fonds" and [o["genre"] for o in d1["objets"]] == ["graphe"]
    graphe = d1["objets"][0]
    assert (graphe["x"], graphe["y"], graphe["l"], graphe["h"]) == (0.25, 0.25, 0.5, 0.5)
    assert graphe["detail"] == "line, 2 séries"
    assert [o["genre"] for o in d2["objets"]] == ["tableau", "image", "image"]


def test_inventaire_refuse_un_fichier_illisible(tmp_path):
    chemin = tmp_path / "p.pptx"
    chemin.write_bytes(b"PK pas un zip")
    with pytest.raises(lecture.ErreurLecture):
        lecture.inventaire(chemin)


def test_rendu_passe_un_profil_libreoffice_en_url_valide(tmp_path, monkeypatch):
    # sous Windows, "file://C:\..." n'est pas une URL : soffice reste bloqué au lieu de convertir
    appels = []

    def faux_run(commande, **_):
        appels.append(commande)
        if commande[0] == "soffice":
            Path(commande[commande.index("--outdir") + 1], "p.pdf").write_bytes(b"%PDF")
        else:
            Path(commande[-1] + "-1.png").write_bytes(PNG)
        return subprocess.CompletedProcess(commande, 0, b"", b"")

    monkeypatch.setattr(lecture.shutil, "which", lambda nom: nom)
    monkeypatch.setattr(lecture.subprocess, "run", faux_run)
    assert lecture.rendre(tmp_path / "p.pptx", tmp_path / "images") == 1
    profil = next(a for a in appels[0] if a.startswith("-env:UserInstallation="))
    url = profil.split("=", 1)[1]
    assert url.startswith("file:///") and "\\" not in url and " " not in url
    assert Path(url2pathname(urlparse(url).path)).name == "profil"


# -- conversion .pptx -> projet -------------------------------------------------------------

def _convertir(reglages, tmp_path, **options):
    tmp_path.mkdir(parents=True, exist_ok=True)
    chemin = tmp_path / "p.pptx"
    chemin.write_bytes(_pptx(**options))
    rendus = tmp_path / "rendus"
    (tmp_path / "copie").mkdir(exist_ok=True)
    _faux_rendu(lecture.copie_rendable(chemin, tmp_path / "copie"), rendus)   # comme magasin : masquées comprises
    projet, bilan = conversion.convertir(reglages, chemin, rendus, "Fonds FUND_A.pptx")
    assert projets.erreurs(projet) == []
    return projet, bilan


def _par_genre(diapo, genre):
    return [e for e in diapo["elements"] if e["kind"] == genre]


def test_conversion_graphe_texte_forme(reglages, tmp_path):
    projet, bilan = _convertir(reglages, tmp_path)
    assert projet["sourceKind"] == "import" and projet["name"] == "Fonds FUND_A" and len(projet["slides"]) == 2
    d1 = projet["slides"][0]
    assert d1["name"] == "Performance du fonds"
    graphe, = _par_genre(d1, "chart")
    assert graphe["layout"]["x"] == pytest.approx(0.25) and graphe["layout"]["width"] == pytest.approx(0.5)
    assert graphe["content"]["chartType"] == "line" and graphe["content"]["xKind"] == "category"
    assert [s["label"] for s in graphe["content"]["series"]] == ["Fonds", "Indice"]
    assert graphe["content"]["series"][0]["cachedPoints"] == [{"x": "2024", "y": 1.0}, {"x": "2025", "y": 2.0}]
    assert [b["seriesId"] for b in graphe["bindings"]] == [None, None] and graphe["detection"] == {"detected": True, "origin": "pptx-import"}
    textes = {e["content"]["text"]: e for e in _par_genre(d1, "text")}
    assert textes["Commentaire"]["style"]["fontSizePt"] == 20 and textes["Commentaire"]["style"]["bold"]
    assert "Performance  du fonds" in textes   # le titre, texte intégral
    rectangle = next(e for e in _par_genre(d1, "shape") if e["content"]["shapeType"] == "rect")
    assert rectangle["style"]["fill"] == "#3B2099"
    # l'étoile n'a pas d'équivalent dans l'atelier : reprise en image découpée dans le rendu
    etoile = next(e for e in _par_genre(d1, "image") if "Forme" in (e["description"] or ""))
    assert etoile["content"]["src"].startswith("api/images/") and bilan["en_image"] >= 1 and bilan["perdus"] == 0


def test_conversion_tableau_et_images(reglages, tmp_path):
    projet, _ = _convertir(reglages, tmp_path)
    d2 = projet["slides"][1]
    tableau, = _par_genre(d2, "table")
    assert [c["header"] for c in tableau["content"]["columns"]] == ["Fonds", "Perf"]
    assert tableau["content"]["rows"][0]["rowKey"] == "r0" and tableau["style"]["showHeader"] is False   # P7-20 : en-tête = 1re ligne dès l'import
    cellules = [r["cells"] for r in tableau["content"]["rows"][1:]]
    assert cellules[0]["c2"]["value"] == 1.5 and cellules[0]["c2"]["bindingId"]   # « 1,5 % » lu comme nombre, reliable
    assert cellules[1]["c2"] == {"value": "abc", "bindingId": None}
    assert [b["label"] for b in tableau["bindings"]] == ["Ligne 1 — Perf"]
    images = _par_genre(d2, "image")
    assert len(images) == 2 and all(i["content"]["src"].startswith("api/images/") for i in images)
    assert images[0]["content"]["src"] == images[1]["content"]["src"]   # même image : une seule copie sur disque
    assert len(list(reglages.images.iterdir())) >= 2


def test_conversion_garde_le_format_et_la_diapo_masquee(reglages, tmp_path):
    # T05.28 : la diapositive masquée n'est plus perdue ; elle est reprise ENTIÈREMENT, marquée hidden
    visible, _ = _convertir(reglages, tmp_path / "v", format_43=True)
    projet, bilan = _convertir(reglages, tmp_path / "m", format_43=True, masquer_la_deuxieme=True)
    assert projet["slideSize"] == {"aspectRatio": "4:3", "widthPt": 720.0, "heightPt": 540.0}
    assert len(projet["slides"]) == 2 and "hidden" not in projet["slides"][0] and projet["slides"][1]["hidden"] is True
    graphe, = _par_genre(projet["slides"][0], "chart")
    assert graphe["layout"]["x"] == pytest.approx(0.25) and graphe["layout"]["width"] == pytest.approx(0.5)

    def sans_ids(diapo):
        texte = json.dumps(diapo, sort_keys=True)
        for i in set(re.findall(r'"((?:sld|el|bnd|lay)-[0-9a-f]{12})"', texte)):
            texte = texte.replace(i, "ID")
        return json.loads(texte)

    masquee = sans_ids(projet["slides"][1])
    assert masquee.pop("hidden") is True
    assert masquee == sans_ids(visible["slides"][1]), "même contenu, positions et styles que la diapositive visible"
    assert _par_genre(projet["slides"][1], "table") and len(_par_genre(projet["slides"][1], "image")) == 2
    assert bilan["masquees"] == 1 and bilan["masquees_sans_rendu"] == [] and projets.erreurs(projet) == []


def test_conversion_forme_pivotee_hors_cadre(reglages, tmp_path):
    # bandeau vertical au bord gauche : zone horizontale pivotée de 270°, dont le cadre déborde à gauche
    pres = Presentation()
    largeur, hauteur = pres.slide_width, pres.slide_height
    diapo = pres.slides.add_slide(pres.slide_layouts[6])
    bandeau = diapo.shapes.add_textbox(-largeur // 4, hauteur // 2, largeur // 2, hauteur // 20)
    bandeau.text_frame.text = "CRÉATEURS D'INVESTISSEMENTS"
    bandeau.rotation = 270
    diapo.shapes.add_textbox(-largeur, 0, largeur // 2, hauteur // 2).text_frame.text = "hors cadre"
    chemin = tmp_path / "p.pptx"
    pres.save(chemin)
    projet, _ = conversion.convertir(reglages, chemin, None, "p.pptx")
    zone, dehors = _par_genre(projet["slides"][0], "text")   # P12-17 : la zone entièrement hors cadre est conservée (comme PowerPoint)
    # position d'origine conservée (pas rognée) : le centre, donc le bandeau pivoté, reste au bord
    assert zone["layout"]["x"] == pytest.approx(-0.25) and zone["layout"]["width"] == pytest.approx(0.5)
    assert zone["layout"]["rotation"] == -90 and projets.erreurs(projet) == []
    assert dehors["layout"]["x"] == pytest.approx(-1) and dehors["layout"]["width"] == pytest.approx(0.5)   # jamais recadrée


# -- import par l'API --------------------------------------------------------------------

def test_import_cree_un_projet(client, reglages):
    assert _deposer(client, nom="notes.pdf").status_code == 400
    assert _deposer(client, contenu=b"pas un zip").status_code == 400
    depot = _deposer(client).json()
    manifeste = client.get(f"/api/depots/{depot['id']}").json()
    assert manifeste["etat"] == "pret" and manifeste["projet_id"].startswith("prj-") and manifeste["avertissement"] is None
    projet = client.get(f"/api/projets/{manifeste['projet_id']}").json()
    assert projet["createdBy"]["displayName"] == "Alice" and projet["trame"]["depot_id"] == depot["id"]
    apercu = client.get(f"/api/projets/{manifeste['projet_id']}/apercu").json()
    assert apercu["slide"]["slideId"] == projet["slides"][0]["slideId"] and apercu["slideSize"] == projet["slideSize"]
    resume, = client.get("/api/projets").json()
    assert resume["n_liaisons"] == 3 and resume["n_reliees"] == 0 and resume["slideCount"] == 2
    image = next(e for d in projet["slides"] for e in d["elements"] if e["kind"] == "image")
    reponse = client.get("/" + image["content"]["src"])
    assert reponse.status_code == 200 and "default-src 'none'" in reponse.headers["content-security-policy"]
    assert client.get("/api/images/../../config.py").status_code == 404
    # P9-11 (décision Q4) : supprimer met la présentation à la corbeille ; le dépôt d'import et son PowerPoint d'origine
    # restent sur le disque, et la restauration rend la même présentation avec ses ressources
    pid, dossier = projet["projectId"], reglages.depots / depot["id"]
    source, depots, image_avant = (dossier / "source.pptx").read_bytes(), client.get("/api/depots").json(), reponse.content
    assert [d["id"] for d in depots] == [depot["id"]]
    assert client.delete(f"/api/projets/{pid}").status_code == 200
    assert client.get("/api/projets").json() == [] and client.get(f"/api/projets/{pid}").status_code == 404
    assert [p["projectId"] for p in client.get("/api/corbeille").json()] == [pid]
    assert client.get("/api/depots").json() == depots and (dossier / "source.pptx").read_bytes() == source
    assert client.post(f"/api/corbeille/{pid}/restaurer").status_code == 200
    apres = client.get(f"/api/projets/{pid}").json()
    assert apres["projectId"] == pid and apres["slides"] == projet["slides"] and apres["trame"]["depot_id"] == depot["id"]
    assert [r["projectId"] for r in client.get("/api/projets").json()] == [pid] and client.get("/api/corbeille").json() == []
    assert client.get("/" + image["content"]["src"]).content == image_avant
    assert client.get("/api/depots").json() == depots and (dossier / "source.pptx").read_bytes() == source


def test_import_sans_rendu_reste_possible(client, monkeypatch):
    def sans_libreoffice(*args, **kwargs):
        raise lecture.ErreurLecture("Rendu impossible : LibreOffice (soffice) ou pdftoppm manque sur le serveur.")
    monkeypatch.setattr(lecture, "rendre", sans_libreoffice)
    manifeste = client.get(f"/api/depots/{_deposer(client).json()['id']}").json()
    assert manifeste["etat"] == "pret" and "LibreOffice" in manifeste["avertissement"]
    projet = client.get(f"/api/projets/{manifeste['projet_id']}").json()
    etoile = next(e for e in projet["slides"][0]["elements"] if e["kind"] == "image")
    assert etoile["content"]["src"] is None and manifeste["bilan"]["perdus"] >= 1


# -- projets -------------------------------------------------------------------------------

def test_projet_vierge_enregistrement_et_conflit(client):
    cree = client.post("/api/projets", json={"nom": "Revue", "auteur": "Alice"}).json()
    projet = client.get(f"/api/projets/{cree['projectId']}").json()
    assert projet["sourceKind"] == "blank" and len(projet["slides"]) == 1
    base = projet["trame"]["revision"]
    image = "data:image/png;base64," + base64.b64encode(PNG).decode()
    projet["slides"][0]["elements"].append({
        "elementId": "el-1", "kind": "image", "name": None, "description": None,
        "layout": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.2, "rotation": 0}, "locked": False,
        "detection": {"detected": False, "origin": "user-inserted"}, "bindings": [],
        "content": {"src": image, "alt": "", "fileName": "logo.png"}, "style": {"objectFit": "contain"}})
    projet["createdBy"] = {"userId": None, "displayName": "Pirate"}   # champ du serveur : ignoré
    reponse = client.put(f"/api/projets/{projet['projectId']}", json={"projet": projet, "auteur": "Bruno", "base": base})
    assert reponse.status_code == 200
    enregistre = reponse.json()
    assert enregistre["slides"][0]["elements"][0]["content"]["src"].startswith("api/images/")
    assert enregistre["createdBy"]["displayName"] == "Alice" and enregistre["trame"]["modifie_par"] == "Bruno"
    # une seconde fenêtre ouverte sur l'ancienne version ne l'écrase pas
    conflit = client.put(f"/api/projets/{projet['projectId']}", json={"projet": projet, "auteur": "Alice", "base": base})
    assert conflit.status_code == 409 and "Bruno" in conflit.json()["detail"]
    projet["slides"][0]["elements"][0]["layout"]["x"] = 1e9   # P12-17 : hors slide permis ; valeur aberrante toujours refusée
    invalide = client.put(f"/api/projets/{projet['projectId']}", json={"projet": projet, "base": enregistre["trame"]["revision"]})
    assert invalide.status_code == 422 and "layout" in invalide.json()["detail"]
    assert client.get("/api/projets/prj-inconnu").status_code == 404
    assert client.get("/api/projets/..%2F..%2Fconfig").status_code == 404


def test_projet_illisible_repond_422(client, monkeypatch):
    cree = client.post("/api/projets", json={"nom": "Abîmée", "auteur": "Alice"}).json()

    def illisible(reglages, projet_id):
        raise projets.ProjetInvalide(f"Projet {projet_id} illisible.")

    monkeypatch.setattr(projets, "lire", illisible)
    for adresse in (f"/api/projets/{cree['projectId']}", f"/api/projets/{cree['projectId']}/apercu"):
        reponse = client.get(adresse)
        assert reponse.status_code == 422 and "illisible" in reponse.json()["detail"]


def test_duplication_registre_et_modeles(client):
    projet_id = client.get(f"/api/depots/{_deposer(client).json()['id']}").json()["projet_id"]
    original = client.get(f"/api/projets/{projet_id}").json()
    copie = client.post(f"/api/projets/{projet_id}/dupliquer", json={"auteur": "Bruno"}).json()
    assert copie["name"] == "Fonds FUND_A (copie)" and copie["createdBy"]["displayName"] == "Bruno"
    complet = client.get(f"/api/projets/{copie['projectId']}").json()
    ids = lambda p: {e["elementId"] for d in p["slides"] for e in d["elements"]}
    assert not ids(original) & ids(complet) and projets.erreurs(complet) == []

    resume = client.put(f"/api/projets/{projet_id}/registre", json={"mainteneur": " Alice ", "suppleant": "Bruno"}).json()
    assert (resume["mainteneur"], resume["suppleant"]) == ("Alice", "Bruno")

    modele = client.post("/api/modeles", json={"projet": original, "nom": "Revue type", "auteur": "Alice"}).json()
    assert client.get("/api/modeles").json()[0]["name"] == "Revue type"
    depuis = client.post("/api/projets", json={"modele_id": modele["templateId"], "auteur": "Bruno"}).json()
    assert depuis["sourceKind"] == "template" and depuis["name"] == "Revue type"
    assert client.delete(f"/api/modeles/{modele['templateId']}").status_code == 200
    assert client.post("/api/projets", json={"modele_id": modele["templateId"]}).status_code == 404


def test_nombre_non_fini_refuse_sans_toucher_au_fichier(client, reglages):
    """NaN passe `json.loads` : enregistré, il rendrait le projet illisible pour le navigateur (JSON.parse)."""
    projet_id = client.post("/api/projets", json={"nom": "Revue"}).json()["projectId"]
    avant = (reglages.projets / f"{projet_id}.json").read_bytes()
    projet = client.get(f"/api/projets/{projet_id}").json()
    projet["slides"][0]["elements"].append({
        "elementId": "el-1", "kind": "shape", "layout": {"x": 0.1, "y": 0.1, "width": 0.2, "height": 0.2, "rotation": 0},
        "bindings": [], "content": {"shapeType": "rect"}, "style": {"fill": "#FFFFFF", "fillOpacity": 0.5}})
    corps = json.dumps({"projet": projet, "base": 0}).replace('"fillOpacity": 0.5', '"fillOpacity": NaN')
    reponse = client.put(f"/api/projets/{projet_id}", content=corps, headers={"Content-Type": "application/json"})
    assert reponse.status_code == 422 and "nombre non fini" in reponse.json()["detail"]
    assert (reglages.projets / f"{projet_id}.json").read_bytes() == avant


@pytest.mark.parametrize("abime, attendu", [
    (lambda el: el["bindings"].append("bnd-x"), "liaison invalide"),
    (lambda el: el.update(content=None), "content et style"),
    (lambda el: el["content"].update(series={"s1": {}}), "series doit être un tableau"),
    (lambda el: el["content"].update(series=["s1"]), "seriesStyles ne correspond pas"),
])
def test_structures_malformees_refusees_avec_un_message(abime, attendu):
    el = {"elementId": "el-1", "kind": "chart", "layout": {"x": 0, "y": 0, "width": 0.5, "height": 0.5},
          "bindings": [], "content": {"chartType": "line", "xKind": "date", "series": []}, "style": {"seriesStyles": {}}}
    projet = {**projets.vierge("Revue"), "slides": [{"slideId": "sld-1", "elements": [el]}]}
    assert projets.erreurs(projet) == []
    abime(el)
    assert any(attendu in m for m in projets.erreurs(projet))


def test_tableau_malforme_refuse_avec_un_message():
    el = {"elementId": "el-1", "kind": "table", "layout": {"x": 0, "y": 0, "width": 0.5, "height": 0.5}, "bindings": [],
          "content": {"columns": [{"columnKey": "c1"}], "rows": ["r1", {"rowKey": "r2", "cells": []}]}, "style": {}}
    projet = {**projets.vierge("Revue"), "slides": [{"slideId": "sld-1", "elements": [el]}]}
    assert projets.erreurs(projet) == ["sld-1/el-1 : ligne de tableau invalide (cells objet attendu)."] * 2
    el["content"]["rows"] = "r1"
    assert projets.erreurs(projet) == ["sld-1/el-1 : rows doit être un tableau."]


# -- données -----------------------------------------------------------------------------

def test_catalogue_des_series(client):
    catalogue = client.get("/api/donnees/catalogue").json()
    ids = [s["seriesId"] for s in catalogue["series"]]
    # membres actifs × champs, sauf SAP GY sans EPS ; le ticker retiré n'apparaît pas
    assert ids == ["sx5e|OR FP|price", "sx5e|SAP GY|price", "sx5e|OR FP|EPS"]
    sap = catalogue["series"][1]
    assert sap["metadata"]["coverageStart"] == "2015-01-01" and sap["metadata"]["updateFrequency"] == "daily"
    assert catalogue["series"][2]["metadata"]["updateFrequency"] == "quarterly"
    assert catalogue["series"][0]["metadata"]["dataStatus"] == "up_to_date"
    spx = next(u for u in catalogue["universes"] if u["universeId"] == "spx")
    assert spx["seriesCount"] == 0 and spx["updateStatus"] == "unknown"


def test_catalogue_porte_description_et_etiquettes(client):
    catalogue = client.get("/api/donnees/catalogue").json()
    sx5e = next(u for u in catalogue["universes"] if u["universeId"] == "sx5e")
    assert sx5e["label"] == "Euro Stoxx 50" and sx5e["description"] == "Composition de l'Euro Stoxx 50."
    assert sx5e["labels"] == [{"id": "actions", "libelle": "Actions"}, {"id": "indices", "libelle": "Indices"}]
    assert catalogue["series"][0]["universeLabels"] == ["actions", "indices"]
    spx = next(u for u in catalogue["universes"] if u["universeId"] == "spx")
    assert spx["labels"] == [] and spx["description"] is None


def test_catalogue_sans_vocabulaire_garde_l_id(client):
    def ancien(chemin):
        if chemin == "/labels":
            raise RuntimeError("404")
        return faux_dataloader(chemin)
    client.app.state.dataloader = ancien
    donnees.vider_cache()
    sx5e = next(u for u in client.get("/api/donnees/catalogue").json()["universes"] if u["universeId"] == "sx5e")
    assert sx5e["labels"][0] == {"id": "actions", "libelle": "actions"}


def test_points_mensuels(client):
    reponse = client.get("/api/donnees/points", params={"serie": "sx5e|OR FP|price", "n": 24})
    assert reponse.json()["points"] == [{"date": "2026-07-31", "value": 2.0}, {"date": "2026-08-31", "value": 3.0},
                                        {"date": "2026-09-21", "value": 5.0}]
    brut = client.get("/api/donnees/points", params={"serie": "sx5e|OR FP|price", "n": 2, "periodicite": "brute"}).json()
    assert [p["value"] for p in brut["points"]] == [3.0, 5.0]
    assert client.get("/api/donnees/points", params={"serie": "pas-un-id"}).status_code == 422
    assert client.get("/api/donnees/points", params={"serie": "sx5e|SAP GY|price"}).status_code == 404


# -- pages -------------------------------------------------------------------------------

def test_pages_et_prefixe_du_proxy(client):
    depot = _deposer(client).json()
    projet_id = client.get(f"/api/depots/{depot['id']}").json()["projet_id"]
    for chemin in ("/", "/donnees", "/configuration", f"/projets/{projet_id}"):
        page = client.get(chemin, headers={"X-Proxy-Prefix": "/Trame"})
        assert page.status_code == 200 and '/Trame/static/css/main.css' in page.text, chemin
    atelier = client.get(f"/projets/{projet_id}", headers={"X-Proxy-Prefix": "/Trame"}).text
    assert '<base href="/Trame/">' in atelier and "data-replier" in atelier and "/Trame/static/js/atelier/workspace.js" in atelier
    assert 'nav-item active" title="Données"' in client.get("/donnees").text
    assert client.get("/projets/prj-inconnu").status_code == 404
    # anciennes adresses du visualiseur et du magasin
    ancienne = client.get(f"/depots/{depot['id']}", headers={"X-Proxy-Prefix": "/Trame"}, follow_redirects=False)
    assert ancienne.status_code == 301 and ancienne.headers["location"] == f"/Trame/projets/{projet_id}"
    assert client.get("/presentations", follow_redirects=False).headers["location"] == "/"


def test_reprise_des_depots_anterieurs(client, reglages):
    import json
    # état d'avant l'atelier : dépôt prêt sans projet, mainteneur dans l'ancien registre
    depot = _deposer(client).json()
    assert magasin.dossier_depot(reglages, depot["id"] + "\n") is None   # identifiant contrôlé en entier
    manifeste_chemin = reglages.depots / depot["id"] / "manifeste.json"
    manifeste = json.loads(manifeste_chemin.read_text())
    projets.supprimer(reglages, manifeste.pop("projet_id"))
    manifeste_chemin.write_text(json.dumps(manifeste))
    (reglages.data_dir / "presentations.json").write_text(json.dumps([{"id": depot["id"], "mainteneur": "Alice", "suppleant": ""}]))
    repris, = magasin.reprendre_anciens(reglages)
    assert client.get(f"/api/projets/{repris}").json()["trame"]["mainteneur"] == "Alice"
    assert magasin.reprendre_anciens(reglages) == []   # une seule fois


def test_conversion_photo_dans_un_rectangle_et_translucidite(reglages, tmp_path):
    from lxml import etree
    pres = Presentation()
    diapo = pres.slides.add_slide(pres.slide_layouts[6])
    image = diapo.shapes.add_picture(io.BytesIO(PNG), 0, 0, 100, 100)   # porte la relation vers l'image
    rid = image._element.blipFill.blip.rEmbed
    cadre = diapo.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(914400), Emu(914400), Emu(914400), Emu(914400))
    sp_pr = cadre._element.spPr
    for ancien in sp_pr.findall("{http://schemas.openxmlformats.org/drawingml/2006/main}solidFill"):
        sp_pr.remove(ancien)
    remplissage = etree.SubElement(sp_pr, "{http://schemas.openxmlformats.org/drawingml/2006/main}blipFill")
    blip = etree.SubElement(remplissage, "{http://schemas.openxmlformats.org/drawingml/2006/main}blip")
    blip.set("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed", rid)
    sp_pr.insert(1, sp_pr[-1])   # a:blipFill juste après a:xfrm, comme PowerPoint
    voile = diapo.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, Emu(2000000), Emu(914400), Emu(914400))
    voile.fill.solid()
    voile.fill.fore_color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    etree.SubElement(voile._element.spPr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}solidFill")[0],
                     "{http://schemas.openxmlformats.org/drawingml/2006/main}alpha").set("val", "20000")
    chemin = tmp_path / "p.pptx"
    pres.save(chemin)
    projet, _ = conversion.convertir(reglages, chemin, None, "p.pptx")
    elements = projet["slides"][0]["elements"]
    photo = next(e for e in elements if e["name"] == cadre.name)
    assert photo["kind"] == "image" and photo["content"]["src"].startswith("api/images/")
    blanc = next(e for e in elements if e["name"] == voile.name)
    assert blanc["kind"] == "shape" and blanc["style"]["fill"] == "#FFFFFF" and blanc["style"]["fillOpacity"] == 0.2


def test_numero_de_diapositive_et_style_dominant(reglages, tmp_path):
    from lxml import etree
    pres = Presentation()
    for _ in range(3):
        diapo = pres.slides.add_slide(pres.slide_layouts[6])
    zone = diapo.shapes.add_textbox(0, 0, Emu(3000000), Emu(500000))
    p = zone.text_frame.paragraphs[0]
    etiquette = p.add_run()
    etiquette.text, etiquette.font.bold = "Note : ", True
    p.add_run().text = "un commentaire nettement plus long que l'étiquette, "
    champ = etree.SubElement(p._p, "{http://schemas.openxmlformats.org/drawingml/2006/main}fld", id="{1}", type="slidenum")
    etree.SubElement(champ, "{http://schemas.openxmlformats.org/drawingml/2006/main}t").text = "‹N°›"
    chemin = tmp_path / "p.pptx"
    pres.save(chemin)
    projet, _ = conversion.convertir(reglages, chemin, None, "p.pptx")
    texte, = _par_genre(projet["slides"][2], "text")
    assert texte["content"]["text"].endswith("l'étiquette, 3")   # champ résolu avec le numéro de la diapositive
    assert texte["style"]["bold"] is False                        # le passage le plus long fixe le style


# -- poc-2 : import, migration à la lecture, enregistrement (contrat commun v1.1) -------------------------

FIXTURES_POC2 = Path(__file__).parent / "contrat_poc2" / "fixtures"


def _fixture(nom):
    return json.loads((FIXTURES_POC2 / nom).read_text(encoding="utf-8"))


def _elements(projet):
    return {e["elementId"]: e for d in projet["slides"] for e in d["elements"]}


def test_import_produit_du_poc2_avec_sauts_de_ligne(reglages, tmp_path):
    """Import minimal (§ 10.4) : un paragraphe par a:p, a:br gardé en « \\n » dans le passage, bords vides retirés."""
    pres = Presentation()
    diapo = pres.slides.add_slide(pres.slide_layouts[6])
    diapo.shapes.add_textbox(0, 0, Emu(3000000), Emu(900000)).text_frame.text = "\n\vTitre\nLigne 1\vsuite\n\n"
    diapo.shapes.add_textbox(0, Emu(1000000), Emu(3000000), Emu(500000)).text_frame.text = "Seul"
    chemin = tmp_path / "p.pptx"
    pres.save(chemin)
    projet, _ = conversion.convertir(reglages, chemin, None, "p.pptx")
    assert projet["schemaVersion"] == "poc-2" and projets.erreurs(projet) == []
    zone, seul = _par_genre(projet["slides"][0], "text")
    assert zone["content"]["text"] == "Titre\nLigne 1\nsuite"   # projection identique au texte de poc-1
    assert [p["runs"] for p in zone["content"]["paragraphs"]] == [[{"text": "Titre", "style": {}}],
                                                                  [{"text": "Ligne 1\nsuite", "style": {}}]]
    assert all(p["level"] == 0 and p["list"] is None and set(p) == {"runs", "level", "list"} for p in zone["content"]["paragraphs"])
    assert seul["content"] == {"text": "Seul", "paragraphs": [{"runs": [{"text": "Seul", "style": {}}], "level": 0, "list": None}]}


def test_projet_poc1_migre_a_la_lecture_puis_reecrit_a_l_enregistrement(client, reglages, caplog):
    fichier = reglages.projets / "prj-fixture-poc1.json"
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_bytes((FIXTURES_POC2 / "poc1_complet.json").read_bytes())
    avant = fichier.read_bytes()
    with caplog.at_level("WARNING", logger="trame.projets"):
        lu = client.get("/api/projets/prj-fixture-poc1").json()
    assert lu == _fixture("poc1_complet.migre.json")
    assert fichier.read_bytes() == avant                        # rien n'est écrit à la lecture
    journal = [r.getMessage() for r in caplog.records]
    assert len(journal) == 6 and any("'javascript:alert(1)' -> None" in m for m in journal)   # 1 normalisé, 5 remplacés
    assert client.get("/api/projets").json()[0]["projectId"] == "prj-fixture-poc1"

    reponse = client.put("/api/projets/prj-fixture-poc1", json={"projet": lu, "auteur": "Bruno", "base": 0})
    assert reponse.status_code == 200
    disque = json.loads(fichier.read_text(encoding="utf-8"))
    assert disque["schemaVersion"] == "poc-2" and disque["slides"] == lu["slides"]
    assert disque["trame"] == {**lu["trame"], "modifie_par": "Bruno", "revision": 1}
    reliees = [b for e in _elements(disque).values() for b in e["bindings"] if b["seriesId"]]
    assert [b["bindingId"] for b in reliees] == ["bnd-p1-cell", "bnd-p1-s1"]


def test_registre_ne_migre_pas_en_cachette(client, reglages):
    fichier = reglages.projets / "prj-fixture-poc1.json"
    fichier.parent.mkdir(parents=True, exist_ok=True)
    fichier.write_bytes((FIXTURES_POC2 / "poc1_complet.json").read_bytes())
    assert client.put("/api/projets/prj-fixture-poc1/registre", json={"suppleant": "Alice"}).status_code == 200
    disque = json.loads(fichier.read_text(encoding="utf-8"))
    assert disque["schemaVersion"] == "poc-1" and disque["trame"]["suppleant"] == "Alice"
    assert disque["slides"] == _fixture("poc1_complet.json")["slides"]


def test_enregistrement_poc2_complet_sans_perte(client):
    projet_id = client.post("/api/projets", json={"nom": "Revue"}).json()["projectId"]
    envoye = {**_fixture("poc2_complet.json"), "projectId": projet_id}
    reponse = client.put(f"/api/projets/{projet_id}", json={"projet": envoye, "base": 0})
    assert reponse.status_code == 200, reponse.text
    relu = client.get(f"/api/projets/{projet_id}").json()
    attendu = copy.deepcopy(envoye["slides"])
    image = _elements({"slides": attendu})["el-p2-img-donnees"]
    image["content"]["src"] = _elements(relu)["el-p2-img-donnees"]["content"]["src"]
    assert image["content"]["src"].startswith("api/images/")   # seule transformation : la donnée intégrée est rangée
    assert relu["slides"] == attendu and relu["name"] == envoye["name"]
    # second cycle lecture -> enregistrement -> relecture : identique
    assert client.put(f"/api/projets/{projet_id}", json={"projet": relu, "base": 1}).status_code == 200
    assert client.get(f"/api/projets/{projet_id}").json()["slides"] == attendu


def test_enregistrement_refuse_un_ancien_atelier_ou_une_projection_modifiee(client, reglages):
    projet_id = client.post("/api/projets", json={"nom": "Revue"}).json()["projectId"]
    fichier = reglages.projets / f"{projet_id}.json"
    projet = {**_fixture("poc2_complet.json"), "projectId": projet_id}
    assert client.put(f"/api/projets/{projet_id}", json={"projet": projet, "base": 0}).status_code == 200
    avant = fichier.read_bytes()
    ancien = client.put(f"/api/projets/{projet_id}", json={"projet": {**projet, "schemaVersion": "poc-1"}, "base": 1})
    assert ancien.status_code == 422 and "poc-2 attendu" in ancien.json()["detail"]
    _elements(projet)["el-p2-simple"]["content"]["text"] = "Saisie hors paragraphes"
    modifie = client.put(f"/api/projets/{projet_id}", json={"projet": projet, "base": 1})
    assert modifie.status_code == 422 and "ne correspond pas aux paragraphes" in modifie.json()["detail"]
    assert fichier.read_bytes() == avant


def test_modele_poc1_migre_a_la_creation_d_un_projet(client, reglages):
    poc1 = _fixture("poc1_complet.json")
    reglages.modeles.parent.mkdir(parents=True, exist_ok=True)
    reglages.modeles.write_text(json.dumps([{"templateId": "tpl-fixture", "name": "Modèle ancien", "savedAt": "2026-10-01T00:00:00Z",
                                             "auteur": "", "sourceProjectId": poc1["projectId"], "snapshot": poc1}]), encoding="utf-8")
    avant = reglages.modeles.read_bytes()
    cree = client.post("/api/projets", json={"modele_id": "tpl-fixture", "auteur": "Bruno"}).json()
    projet = client.get(f"/api/projets/{cree['projectId']}").json()
    assert projet["schemaVersion"] == "poc-2" and projets.erreurs(projet) == []
    migre = _fixture("poc1_complet.migre.json")
    for avant_el, apres_el in zip(_elements(migre).values(), _elements(projet).values()):
        assert [b["seriesId"] for b in avant_el["bindings"]] == [b["seriesId"] for b in apres_el["bindings"]]
        assert avant_el["style"] == apres_el["style"] and avant_el["kind"] == apres_el["kind"]
    assert reglages.modeles.read_bytes() == avant


# -- identifiants contrôlés en entier (fullmatch) : un « \n » final ou un caractère de plus est refusé ----------

@pytest.mark.parametrize("motif, valides, invalides", [
    (projets.ID_PROJET, ["prj-0123456789ab", "prj-a", "prj-A_b-9", "prj-" + "x" * 64],
     ["prj-0123456789ab\n", "prj-abc\r\n", " prj-abc", "prj-abc ", "prj-abc/..", "prj-abc.json", "prj-", "prj-" + "x" * 65, "tpl-abc", "PRJ-abc"]),
    (projets.ID_MODELE, ["tpl-0123456789ab", "tpl-Z_9-z"],
     ["tpl-0123456789ab\n", "tpl-abc!", "xtpl-abc", "tpl-", "prj-abc"]),
    (projets.NOM_IMAGE, ["0123456789abcdef01234567.png", "0123456789abcdef01234567.svg", "ffffffffffffffffffffffff.webp"],
     ["0123456789abcdef01234567.png\n", "0123456789abcdef01234567.png.exe", "0123456789ABCDEF01234567.png",
      "0123456789abcdef0123456.png", "0123456789abcdef01234567.bmp", "../0123456789abcdef01234567.png"]),
    (magasin._ID, ["0123456789ab", "ffffffffffff"],
     ["0123456789ab\n", "0123456789abc", "0123456789a", "0123456789AB", "../0123456789", "0123456789ab/"]),
])
def test_identifiants_valides_entierement(motif, valides, invalides):
    assert all(motif.fullmatch(v) for v in valides)
    assert not any(motif.fullmatch(v) for v in invalides)


def test_projet_modele_et_image_refuses_avec_un_retour_a_la_ligne_final(client, reglages):
    projet = projets.creer(reglages, projets.vierge("Identifiants"), "Test")
    pid = projet["projectId"]
    assert projets.lire(reglages, pid) is not None
    assert projets.lire(reglages, pid + "\n") is None and projets.supprimer(reglages, pid + "\n") is False
    assert client.get(f"/api/projets/{pid}").status_code == 200
    assert client.get(f"/api/projets/{pid}%0A").status_code == 404
    abime = copy.deepcopy(projet)
    abime["projectId"] = pid + "\n"
    assert "projectId manquant ou invalide." in projets.erreurs(abime)
    modele = projets.enregistrer_modele(reglages, projet, "Modèle", "Test")
    assert projets.supprimer_modele(reglages, modele["templateId"] + "\n") is False
    assert projets.supprimer_modele(reglages, modele["templateId"]) is True
    adresse = projets.sauver_image(reglages, PNG, "png")
    nom = adresse.rsplit("/", 1)[1]
    assert projets.chemin_image(reglages, nom) is not None and projets.chemin_image(reglages, nom + "\n") is None
    assert client.get(f"/api/images/{nom}").status_code == 200
    assert client.get(f"/api/images/{nom}%0A").status_code == 404
