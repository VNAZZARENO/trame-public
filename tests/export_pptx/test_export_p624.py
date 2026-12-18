"""P6-24 — premier export PowerPoint : routes (désactivées par défaut, 404/409/422/413), contrôle préalable sans
écriture, fichier .pptx relu (ordre, taille, fonds, masquées, sections, textes et styles, champs figés, listes,
formes natives sans style hérité, ligne, connecteur attaché, groupe, images dont magasin / WebP / SVG, texte
alternatif E5), E4 (conservation ou confirmation explicite), E8 (limites). Données synthétiques."""
from __future__ import annotations

import copy
import hashlib
import io
import zipfile

from lxml import etree
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE
from pptx.oxml.ns import qn
from pptx.util import Emu

from config import Settings
from conftest import fixture_projet, png, sans_genres
from fastapi.testclient import TestClient
from trame_api import creer_app

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def exporter(client, projet, **corps):
    return client.post(f"/api/projets/{projet['projectId']}/export.pptx", json={"revision": projet["trame"]["revision"], **corps})


def rapport(client, projet, **corps):
    return client.post(f"/api/projets/{projet['projectId']}/export/rapport", json={"revision": projet["trame"]["revision"], **corps})


def par_nom(slide):
    out = {}
    for sh in slide.shapes:
        out[sh.name] = sh
        if sh.shape_type == MSO_SHAPE_TYPE.GROUP:
            for s in sh.shapes:
                out[s.name] = s
    return out


def test_routes_desactivees_par_defaut(tmp_path, enregistrer):
    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api")
    assert r.export_pptx is False                                  # désactivé par défaut
    c = TestClient(creer_app(r))
    for route in ("export/rapport", "export.pptx"):
        rep = c.post(f"/api/projets/prj-x/{route}", json={"revision": 0})
        assert rep.status_code == 503 and "attente de validation" in rep.json()["detail"]
    page = c.get("/projets/prj-inconnu")
    assert page.status_code == 404


def test_erreurs_404_409_422(client, enregistrer):
    p = enregistrer(sans_genres(fixture_projet(), "table", "chart"))
    assert client.post("/api/projets/prj-inconnu/export.pptx", json={"revision": 0}).status_code == 404
    assert client.post("/api/projets/..%2Fx/export.pptx", json={"revision": 0}).status_code in (404, 405)
    assert client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": "0"}).status_code == 422
    assert client.post(f"/api/projets/{p['projectId']}/export.pptx", json={}).status_code == 422
    r = client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": 99})
    assert r.status_code == 409 and "Enregistrez" in r.json()["detail"]


def test_controle_prealable_sans_ecriture(client, enregistrer, reglages):
    p = enregistrer(sans_genres(fixture_projet(), "table", "chart"))
    fichier = reglages.projets / f"{p['projectId']}.json"
    avant = hashlib.sha256(fichier.read_bytes()).hexdigest()
    contenu_avant = sorted(str(x.relative_to(reglages.data_dir)) for x in reglages.data_dir.rglob("*"))
    rap = rapport(client, p).json()
    assert rap["exportable"] is True and rap["mode"] == "vierge" and rap["slides"] == 6
    total = sum(len(s["elements"]) for s in p["slides"])
    assert rap["objets"]["total"] == total and rap["objets"]["ecrits"] == total and rap["objets"]["ecartes"] == 0
    codes = {a["code"] for a in rap["avertissements"]}
    assert {"slide-masquee", "donnees-figees", "webp-png", "svg-natif", "connecteur-trace"} <= codes
    assert rap["tailleOctets"] > 10000 and rap["limites"]["slidesMax"] == 500
    assert hashlib.sha256(fichier.read_bytes()).hexdigest() == avant   # projet intact
    assert sorted(str(x.relative_to(reglages.data_dir)) for x in reglages.data_dir.rglob("*")) == contenu_avant   # aucun fichier écrit


def test_tableaux_et_graphiques_signales_jamais_en_image(client, enregistrer):
    """Tant qu'un genre n'a pas d'écrivain natif, il est BLOQUANT (jamais remplacé par une image)."""
    p = enregistrer(fixture_projet())
    rap = rapport(client, p).json()
    from trame import export_service
    genres = export_service.genres(export_service.contexte(Settings(data_dir=__import__("pathlib").Path(".")), {}))
    for g in ("table", "chart"):
        if g not in genres:
            assert any(a["code"] == "genre-non-exporte" and a["niveau"] == "bloquant" for a in rap["avertissements"])
            assert rap["exportable"] is False
            assert exporter(client, p).status_code == 422


def test_fichier_pptx_natif_et_fidele(client, enregistrer):
    projet = sans_genres(fixture_projet(), "table", "chart")
    p = enregistrer(projet)
    rep = exporter(client, p)
    assert rep.status_code == 200, rep.text
    assert rep.headers["content-type"] == "application/vnd.openxmlformats-officedocument.presentationml.presentation"
    assert rep.headers["cache-control"] == "no-store" and rep.headers["x-trame-export-mode"] == "vierge"
    assert 'filename="Export P6-24 - fixture synthetique.pptx"' in rep.headers["content-disposition"]
    assert "filename*=UTF-8''Export%20P6-24%20%E2%80%94%20fixture%20synth%C3%A9tique.pptx" in rep.headers["content-disposition"]
    prs = Presentation(io.BytesIO(rep.content))
    assert (prs.slide_width, prs.slide_height) == (Emu(960 * 12700), Emu(540 * 12700))
    slides = list(prs.slides)
    assert len(slides) == 6 and slides[4]._element.get("show") == "0" and slides[0]._element.get("show") is None
    # sections p14
    secs = prs.part._element.findall(".//{http://schemas.microsoft.com/office/powerpoint/2010/main}section")
    assert [s.get("name") for s in secs] == [x["name"] for x in p["sections"]]
    # ordre de superposition = ordre du modèle ; aucun style hérité (p:style) ; noms
    s1 = slides[0]
    attendus = [e["name"] for e in p["slides"][0]["elements"] if not e.get("groupId")]
    noms = [sh.name for sh in s1.shapes if sh.shape_type != MSO_SHAPE_TYPE.GROUP]
    assert [n for n in noms] == [n for n in attendus]
    xml = etree.tostring(s1._element).decode()
    assert "<p:style" not in xml
    objets = par_nom(s1)
    # texte riche : passages, styles explicites, champs figés (formateur serveur), listes numérotées
    champs = objets["Commentaire automatisé"]
    runs = [r for p_ in champs.text_frame.paragraphs for r in p_.runs]
    textes = "".join(r.text for r in runs)
    assert "Au 31 août 2026, le fonds réalise +4,35 % pour un encours de 1 234 568 €." in textes
    gras = next(r for r in runs if r.text == "31 août 2026")
    assert gras.font.bold is True and gras.font.size.pt == 12 and gras.font.name == "Calibri"
    assert next(r for r in runs if r.text.startswith("+4,35")).font.color.rgb == __import__("pptx.dml.color", fromlist=["RGBColor"]).RGBColor.from_string("1F7A4D")
    paras = champs.text_frame.paragraphs
    autonum = [p_._p.pPr.find(qn("a:buAutoNum")) for p_ in paras[1:3]]
    assert all(a is not None and a.get("type") == "arabicPeriod" and a.get("startAt") == "1" for a in autonum)
    assert paras[3]._p.pPr.find(qn("a:buChar")).get("char") == "–" and paras[3]._p.pPr.get("lvl") == "1"
    assert paras[0]._p.pPr.find(qn("a:buNone")) is not None
    # E5 : texte alternatif sans fraîcheur inventée
    descr = champs._element.find(".//" + qn("p:cNvPr")).get("descr")
    assert "Données TRAME figées" in descr and "31/08/2026" in descr and "non enregistrée" in descr
    # marges du Workspace et aucun ajustement automatique
    bp = champs.text_frame._txBody.find(qn("a:bodyPr"))
    assert (bp.get("lIns"), bp.get("tIns"), bp.get("wrap")) == (str(6 * 12700), str(4 * 12700), "square")
    assert bp.find(qn("a:noAutofit")) is not None
    # formes natives : tirets, transparence, rotation, texte ; ligne ; groupe ; connecteur attaché
    formes = list(s1.shapes)   # ordre du modèle : texte, vertical, forme, ellipse, champs, ligne, groupe, connecteur
    forme = formes[2]
    assert forme.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE and round(forme.rotation) == 30
    assert forme._element.spPr.find(qn("a:ln")).find(qn("a:prstDash")).get("val") == "dash"
    hexa = objets["Forme hexagon"]
    assert hexa._element.spPr.find(qn("a:solidFill")).find(qn("a:srgbClr")).find(qn("a:alpha")).get("val") == "50000"
    groupe = next(sh for sh in s1.shapes if sh.shape_type == MSO_SHAPE_TYPE.GROUP)
    assert sorted(s.name for s in groupe.shapes) == ["Forme arrowRight", "Forme hexagon"]
    ligne = objets["Forme line"]
    assert ligne._element.tag == qn("p:cxnSp") and ligne._element.spPr.find(qn("a:ln")).find(qn("a:prstDash")).get("val") == "dash"
    cx = objets["Forme connector"]
    nv = cx._element.find(qn("p:nvCxnSpPr")).find(qn("p:cNvCxnSpPr"))
    ell = formes[3]
    assert nv.find(qn("a:stCxn")).get("id") == str(ell.shape_id) and nv.find(qn("a:stCxn")).get("idx") == "6"
    assert nv.find(qn("a:endCxn")).get("idx") == "1"
    assert cx._element.spPr.find(qn("a:ln")).find(qn("a:tailEnd")).get("type") == "triangle"
    # extrémités attachées placées comme le Workspace (workspace-render.js › anchor) : bord droit de l'ellipse
    le = next(e for e in p["slides"][0]["elements"] if e["elementId"] == "el-ellipse")["layout"]
    droite = ((le["x"] + le["width"]) * 960 * 12700, (le["y"] + le["height"] / 2) * 540 * 12700)
    assert abs(cx.begin_x - droite[0]) <= 12700 and abs(cx.begin_y - droite[1]) <= 12700
    # images : magasin (cover), WebP → PNG, SVG natif (svgBlip + partie SVG), rognage
    s4 = par_nom(slides[3])
    assert all(sh.shape_type == MSO_SHAPE_TYPE.PICTURE for sh in s4.values())
    z = zipfile.ZipFile(io.BytesIO(rep.content))
    svgs = [n for n in z.namelist() if n.endswith(".svg")]
    assert len(svgs) == 1 and b"<svg" in z.read(svgs[0])
    assert "image/svg+xml" in z.read("[Content_Types].xml").decode()
    assert b"svgBlip" in z.read("ppt/slides/slide4.xml")
    assert not [n for n in z.namelist() if n.endswith(".webp")]
    img = s4["Image"] if "Image" in s4 else None
    assert img is not None
    # Repérage (P6-21/P6-22) : rien de l'interface dans le fichier
    tout = b"".join(z.read(n) for n in z.namelist() if n.endswith(".xml"))
    assert b"data-dm" not in tout and b"dm-status" not in tout


def test_formats_mixtes_refuses(client, enregistrer):
    projet = sans_genres(fixture_projet(), "table", "chart")
    projet["slides"][1]["orientation"] = "portrait"
    p = enregistrer(projet)
    rap = rapport(client, p).json()
    assert rap["exportable"] is False and any(a["code"] == "formats-mixtes" for a in rap["avertissements"])
    assert exporter(client, p).status_code == 422


def test_limites_configurables(tmp_path, enregistrer, reglages):
    reglages.export_slides_max = 2
    c = TestClient(creer_app(reglages))
    p = enregistrer(sans_genres(fixture_projet(), "table", "chart"))
    rap = rapport(c, p).json()
    assert rap["exportable"] is False and any(a["code"] == "limite-slides" for a in rap["avertissements"])
    assert exporter(c, p).status_code == 413
    reglages.export_slides_max, reglages.export_taille_max = 500, 20000
    c = TestClient(creer_app(reglages))
    r = exporter(c, p)
    assert r.status_code == 413 and "trop lourd" in r.json()["detail"]


def test_svg_dangereux_refuse_et_image_absente_signalee(client, enregistrer):
    projet = sans_genres(fixture_projet(), "table", "chart")
    imgs = projet["slides"][3]["elements"]
    svg = next(e for e in imgs if e["elementId"] == "el-svg")
    import base64
    svg["content"]["src"] = "data:image/svg+xml;base64," + base64.b64encode(
        b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><script>alert(1)</script><rect width="10" height="10"/></svg>').decode()
    vide = copy.deepcopy(svg)
    vide.update(elementId="el-vide", name="Cadre vide")
    vide["content"] = {"src": None, "alt": "", "fileName": None}
    imgs.append(vide)
    p = enregistrer(projet)
    rap = rapport(client, p).json()
    codes = {a["code"]: a["niveau"] for a in rap["avertissements"]}
    assert codes.get("svg-refuse") == "avertissement" and codes.get("image-absente") == "avertissement"
    assert rap["objets"]["ecartes"] == 2 and rap["exportable"] is True
    z = zipfile.ZipFile(io.BytesIO(exporter(client, p).content))
    assert not [n for n in z.namelist() if n.endswith(".svg")]


def test_origine_indisponible_confirmation_explicite(client, enregistrer):
    projet = sans_genres(fixture_projet(), "table", "chart")
    projet["sourceKind"], projet["importedFileName"] = "import", "origine.pptx"
    projet["trame"] = {"depot_id": "abcdef012345"}   # dépôt absent
    p = enregistrer(projet)
    rap = rapport(client, p).json()
    assert rap["mode"] == "vierge" and rap["confirmationsRequises"] == ["origine-indisponible"]
    assert any(a["code"] == "origine-indisponible" and a["niveau"] == "avertissement" for a in rap["avertissements"])
    r = exporter(client, p)
    assert r.status_code == 422 and "Confirmation requise" in r.json()["detail"]
    r = exporter(client, p, confirmations=["origine-indisponible"])
    assert r.status_code == 200 and r.headers["x-trame-export-mode"] == "vierge"
