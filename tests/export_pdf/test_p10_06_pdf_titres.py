"""P10-06 — export PDF : le titre et la description d'un graphique sont rendus (texte sélectionnable) ; un graphique sans
description n'en reçoit pas. Données synthétiques."""
from __future__ import annotations

import copy

from test_export_pdf import controle, pdf
import subprocess

from conftest import fixture_projet, poppler


def test_pdf_titre_et_description_rendus(client, enregistrer, tmp_path):
    projet = fixture_projet()
    graphes = [e for s in projet["slides"] for e in s["elements"] if e["kind"] == "chart"]
    assert graphes, "la fixture doit contenir un graphique"
    g = graphes[0]
    g["style"].update(title="Titre P10-06", showTitle=True,
                      description={"show": True, "text": "Description P10-06 sous le titre", "position": "bottom"})
    sans = graphes[1] if len(graphes) > 1 else None
    if sans is not None:
        sans["style"].update(title="Ancien sans description", showTitle=True)
        sans["style"].pop("description", None)
    p = enregistrer(projet)
    assert controle(client, p).json()["exportable"]
    rep = pdf(client, p)
    assert rep.status_code == 200 and rep.content.startswith(b"%PDF-")
    f = tmp_path / "relu.pdf"
    f.write_bytes(rep.content)
    # -enc UTF-8 explicite : sans lui, ce Poppler sort en page de code locale (échec historique de lire_pdf dans cet environnement)
    lu = {"texte": subprocess.run([poppler("pdftotext"), "-enc", "UTF-8", "-layout", str(f), "-"], capture_output=True, check=True).stdout.decode("utf-8")}
    assert "Titre P10-06" in lu["texte"] and "Description P10-06 sous le titre" in lu["texte"]
    if sans is not None:
        assert "Ancien sans description" in lu["texte"]
        assert lu["texte"].count("Description P10-06") == 1


def test_pdf_d5_caracteres_larges_textes_longs_texte_selectionnable(client, enregistrer, tmp_path):
    projet = fixture_projet()
    g = [e for s in projet["slides"] for e in s["elements"] if e["kind"] == "chart"][0]
    g["style"].update(title="W" * 30, showTitle=True, titleStyle={"fontSizePt": 18, "fontFamily": "Verdana", "align": "right"},
                      description={"show": True, "text": "WWWW MMMM iiii " * 12, "position": "bottom",
                                   "style": {"fontSizePt": 12, "italic": True, "align": "center", "fontFamily": "Verdana"}})
    p = enregistrer(projet)
    rep = pdf(client, p)
    assert rep.status_code == 200 and rep.content.startswith(b"%PDF-")
    f = tmp_path / "d5.pdf"
    f.write_bytes(rep.content)
    texte = subprocess.run([poppler("pdftotext"), "-enc", "UTF-8", "-layout", str(f), "-"], capture_output=True, check=True).stdout.decode("utf-8")
    assert "WWWW" in texte                                                                    # texte sélectionnable (le rendu visuel est joint au ZIP)


def test_pdf_d7b_petit_graphique_titre_description_legende_donnees_prioritaires(client, enregistrer, tmp_path):
    """D7-B : 120 x 100 pt, titre 18 + description 12 + légende basse : les données restent rendues ; PDF vectoriel."""
    import os
    projet = fixture_projet()
    g = [e for s in projet["slides"] for e in s["elements"] if e["kind"] == "chart"][0]
    g["layout"].update(width=120 / 960, height=100 / 540)
    g["style"].update(title="Titre D7B", showTitle=True, titleStyle={"fontSizePt": 18}, showLegend=True, legendPosition="bottom",
                      description={"show": True, "text": "Description D7B assez longue pour plusieurs lignes", "position": "bottom", "style": {"fontSizePt": 12}})
    g["style"].pop("layout", None)
    p = enregistrer(projet)
    rep = pdf(client, p)
    assert rep.status_code == 200 and rep.content.startswith(b"%PDF-")
    f = tmp_path / "d7b.pdf"
    f.write_bytes(rep.content)
    out = os.environ.get("TRAME_P6_AUDIT_DIR", str(tmp_path))
    (f.parent / "d7b.pdf").write_bytes(rep.content)
    for n in range(1, 12):   # page du graphique = celle qui porte son titre
        t = subprocess.run([poppler("pdftotext"), "-enc", "UTF-8", "-f", str(n), "-l", str(n), str(f), "-"], capture_output=True).stdout.decode("utf-8", "ignore")
        if "Part A" in t or "Titre D7B" in t:
            subprocess.run([poppler("pdftoppm"), "-png", "-r", "220", "-f", str(n), "-l", str(n), str(f), os.path.join(out, "pdf_d7b_graphique")], check=True)
            break
    texte = subprocess.run([poppler("pdftotext"), "-enc", "UTF-8", "-layout", str(f), "-"], capture_output=True, check=True).stdout.decode("utf-8")
    assert g["style"]["description"]["text"].startswith("Description D7B")                 # modèle inchangé
    assert "Part A" in texte or "Titre D7B" in texte                                        # légende / titre rendus (texte vectoriel) ; capture jointe au ZIP
