"""P6-PDF-02 / 04 / 05 — routes (désactivées par défaut, 404 / 409 / 422), contrôle préalable sans écriture, PDF relu par
Poppler : pages dans l'ordre, format exact (orientations mixtes comprises), slides masquées selon le choix explicite,
texte sélectionnable (champs figés, formats financiers, accents, symboles, texte long), polices intégrées, image
manquante bloquante (jamais de PDF incomplet), police absente signalée, export répété, révision modifiée pendant
l'export, projet importé PowerPoint (décor du masque). Données synthétiques."""
from __future__ import annotations

import hashlib
import io
import json

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Pt

from config import Settings
from conftest import fixture_projet, lire_pdf
from trame import conversion, export_pdf, projets
from trame_api import creer_app

NNBSP, NBSP = " ", " "


def corps(p, **x):
    return {"revision": p["trame"]["revision"], **x}


def controle(client, p, **x):
    return client.post(f"/api/projets/{p['projectId']}/export-pdf/controle", json=corps(p, **x))


def pdf(client, p, **x):
    return client.post(f"/api/projets/{p['projectId']}/export.pdf", json=corps(p, **x))


def test_routes_desactivees_par_defaut(tmp_path):
    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api")
    assert r.export_pdf is False                                   # désactivé par défaut
    c = TestClient(creer_app(r))
    for route in ("export-pdf/controle", "export.pdf"):
        rep = c.post(f"/api/projets/prj-x/{route}", json={"revision": 0})
        assert rep.status_code == 503 and "attente de validation" in rep.json()["detail"]


def test_erreurs_404_409_422(client, enregistrer):
    p = enregistrer(fixture_projet())
    assert client.post("/api/projets/prj-inconnu/export.pdf", json={"revision": 0}).status_code == 404
    assert client.post(f"/api/projets/{p['projectId']}/export.pdf", json={"revision": "0"}).status_code == 422
    assert pdf(client, p, masquees="toutes").status_code == 422
    r = client.post(f"/api/projets/{p['projectId']}/export.pdf", json={"revision": 7})
    assert r.status_code == 409 and "Enregistrez" in r.json()["detail"]


def test_controle_sans_ecriture_et_pdf_complet(client, enregistrer, reglages, tmp_path):
    p = enregistrer(fixture_projet())
    fichier = reglages.projets / f"{p['projectId']}.json"
    avant = hashlib.sha256(fichier.read_bytes()).hexdigest()
    contenu = sorted(str(x.relative_to(reglages.data_dir)) for x in reglages.data_dir.rglob("*"))
    rap = controle(client, p).json()
    assert rap["exportable"] and rap["pages"] == 5 and rap["masquees"] == 1 and rap["choixMasqueesRequis"] is True
    assert [a["code"] for a in rap["avertissements"]] == ["masquees-exclues"]           # rien d'autre à signaler
    assert hashlib.sha256(fichier.read_bytes()).hexdigest() == avant                     # projet intact
    assert sorted(str(x.relative_to(reglages.data_dir)) for x in reglages.data_dir.rglob("*")) == contenu   # aucun fichier écrit
    rep = pdf(client, p)
    assert rep.status_code == 200 and rep.headers["content-type"] == "application/pdf" and rep.content.startswith(b"%PDF-")
    assert rep.headers["cache-control"] == "no-store" and rep.headers["x-trame-pages"] == "5"
    assert 'filename="Export P6-24 - fixture synthetique.pdf"' in rep.headers["content-disposition"]
    lu = lire_pdf(rep.content, tmp_path)
    assert lu["pages"] == 5 and set(lu["tailles"]) == {"960 x 540"}
    t = lu["texte"]
    for attendu in ("31 août 2026", f"+4,35{NNBSP}%", f"1{NNBSP}234{NNBSP}568{NBSP}€", "Non renseigné", "Total pondéré sur deux colonnes",
                    "Courbe datée (point manquant)", "janv 26", f"45,5{NNBSP}%", f"40{NNBSP}%", "Clôture fictive", "Deuxième point"):
        assert attendu.replace(NNBSP, " ").replace(NBSP, " ") in t.replace(NNBSP, " ").replace(NBSP, " "), attendu   # texte sélectionnable
    assert "Slide masquée (synthétique)" not in t                                         # exclue par le choix « exclure »
    ordre = [i for i, page in enumerate(lu["pages_texte"]) if "Performance" in page] + \
            [i for i, page in enumerate(lu["pages_texte"]) if "Total pondéré" in page] + [i for i, page in enumerate(lu["pages_texte"]) if "Barres" in page]
    assert ordre == [0, 1, 4]                                                              # ordre des slides conservé
    assert "Calibri" in lu["polices"] and " yes yes yes " in lu["polices"]                # polices intégrées, texte Unicode
    for marque in ("Repérage", "Bientôt", "Ruban", "Slides ("):                           # aucune interface d'édition
        assert marque not in t


def test_slides_masquees_incluses_sur_demande(client, enregistrer, tmp_path):
    p = enregistrer(fixture_projet())
    rap = controle(client, p, masquees="inclure").json()
    assert rap["pages"] == 6 and any(a["code"] == "masquees-incluses" for a in rap["avertissements"])
    lu = lire_pdf(pdf(client, p, masquees="inclure").content, tmp_path)
    assert lu["pages"] == 6 and "Slide masquée (synthétique)" in lu["pages_texte"][4]


def test_orientations_mixtes_une_page_par_format(client, enregistrer, tmp_path):
    projet = fixture_projet()
    portrait = {"slideId": "sld-portrait", "name": "Portrait", "background": "#FFFFFF", "orientation": "portrait",
                "elements": [dict(projet["slides"][4]["elements"][0], elementId="el-portrait")]}
    projet["slides"].insert(1, portrait)
    p = enregistrer(projet)
    lu = lire_pdf(pdf(client, p).content, tmp_path)
    assert lu["tailles"][:3] == ["960 x 540", "540 x 960", "960 x 540"]


def test_image_manquante_bloque_tout_pdf_incomplet(client, enregistrer, reglages):
    p = enregistrer(fixture_projet())
    (reglages.data_dir / "images" / "0123456789abcdef01234567.png").unlink()            # ressource du magasin disparue
    rap = controle(client, p).json()
    assert rap["exportable"] is False and rap["tailleOctets"] is None
    assert any(a["code"] == "image-manquante" and a["niveau"] == "bloquant" and a["elementId"] == "el-magasin" for a in rap["avertissements"])
    rep = pdf(client, p)
    assert rep.status_code == 422 and "Export PDF refusé" in rep.json()["detail"]        # jamais de téléchargement incomplet


def test_police_absente_texte_long_accents_et_symboles(client, enregistrer, tmp_path):
    projet = fixture_projet()
    texte = projet["slides"][4]["elements"][0]
    long = "Très long texte accentué : élève, cœur, ça, À l'œil — " + "valeur 1 234 567,89 £ ¥ ₣ % ‰ " * 12
    texte["content"] = {"paragraphs": [{"runs": [{"text": long, "style": {"fontFamily": "Police Inexistante TRAME"}}], "level": 0, "list": None}],
                        "text": long}
    projet["slides"][4]["hidden"] = False
    p = enregistrer(projet)
    rap = controle(client, p).json()
    assert rap["exportable"] and any(a["code"] == "police-indisponible" and "Police Inexistante TRAME" in a["message"] for a in rap["avertissements"])
    lu = lire_pdf(pdf(client, p).content, tmp_path)
    page = lu["pages_texte"][4].replace("\n", " ")
    for morceau in ("élève, cœur, ça, À l'œil", "1 234 567,89 £ ¥ ₣ % ‰"):
        assert morceau in " ".join(page.split()), morceau


def test_export_repete_et_revision_modifiee(client, enregistrer, reglages, monkeypatch):
    p = enregistrer(fixture_projet())
    a, b = pdf(client, p), pdf(client, p)
    assert a.status_code == b.status_code == 200 and a.content == b.content            # même révision : même fichier (un seul rendu)
    copie = projets.lire(reglages, p["projectId"])
    copie["name"] = "Renommée pendant l'export"
    enregistree = projets.enregistrer(reglages, p["projectId"], copie, "Test", copie["trame"]["revision"])
    assert pdf(client, p).status_code == 409                                              # l'ancienne révision n'est plus exportable
    nouveau = pdf(client, enregistree)
    assert nouveau.status_code == 200 and "Renomm" in nouveau.headers["content-disposition"]
    vrai = export_pdf.generer

    def enregistrement_pendant(r, projet, inclure):                                       # une autre fenêtre enregistre pendant le rendu
        res = vrai(r, projet, inclure)
        c2 = projets.lire(reglages, projet["projectId"])
        projets.enregistrer(reglages, projet["projectId"], c2, "Autre", c2["trame"]["revision"])
        return res
    monkeypatch.setattr(export_pdf, "generer", enregistrement_pendant)
    rep = pdf(client, enregistree)
    assert rep.status_code == 409 and "pendant l'export" in rep.json()["detail"]


def test_projet_importe_powerpoint_decor_du_masque(client, reglages, tmp_path):
    """Projet issu de la VRAIE conversion d'import ; le décor du masque est, comme après le rendu LibreOffice d'un import
    réel, une image découpée (ici une image rouge synthétique) : elle est imprimée à sa place, sous le contenu."""
    import base64
    import subprocess
    from PIL import Image
    from conftest import png, poppler
    prs = Presentation()
    disp = next(l for l in prs.slide_layouts if l.name == "Title Only")
    for titre in ("Synthèse importée (fictive)", "Détail importé (fictif)"):   # même construction que le test de conservation PPTX
        s = prs.slides.add_slide(disp)
        s.shapes.title.text = titre
        s.shapes.add_textbox(Pt(60), Pt(200), Pt(400), Pt(60)).text_frame.text = "Contenu importé"
    brouillon = prs.slides.add_slide(prs.slide_layouts[6])
    logo = brouillon.shapes.add_shape(MSO_SHAPE.RECTANGLE, Pt(600), Pt(20), Pt(90), Pt(40))
    logo.name = "Logo maître"
    prs.slide_master.shapes._spTree.append(logo._element)
    sld = prs.slides._sldIdLst[-1]
    prs.part.drop_rel(sld.get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"))
    prs.slides._sldIdLst.remove(sld)
    b = io.BytesIO()
    prs.save(b)
    source = tmp_path / "origine.pptx"
    source.write_bytes(b.getvalue())
    projet, _ = conversion.convertir(reglages, source, None, "origine.pptx")
    rouge = "data:image/png;base64," + base64.b64encode(png("#B42318", (120, 40))).decode()
    for s in projet["slides"]:
        decor = [e for e in s["elements"] if e.get("decor")]
        assert projet["sourceKind"] == "import" and len(decor) == 1 and decor[0]["kind"] == "image"
        decor[0]["content"]["src"] = rouge
    for d in projet["layouts"]:
        for e in d.get("decor") or []:
            e["content"]["src"] = rouge
    p = projets.creer(reglages, projet, "Test")
    octets = pdf(client, p).content
    lu = lire_pdf(octets, tmp_path)
    assert lu["pages"] == 2 and "Synthèse importée (fictive)" in lu["pages_texte"][0] and "Détail importé (fictif)" in lu["pages_texte"][1]
    (tmp_path / "imp.pdf").write_bytes(octets)
    subprocess.run([poppler("pdftoppm"), "-r", "72", "-png", "-singlefile", "-f", "1", "-l", "1", str(tmp_path / "imp.pdf"), str(tmp_path / "imp")], check=True)
    rendu = Image.open(tmp_path / "imp.png").convert("RGB")
    px = rendu.size[0] / p["slideSize"]["widthPt"]
    assert rendu.getpixel((int(645 * px), int(40 * px))) == (0xB4, 0x23, 0x18)            # décor du masque imprimé à sa place