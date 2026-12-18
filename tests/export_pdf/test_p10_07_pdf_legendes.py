"""P10-07 — export PDF : libellés renommés, quatre positions de la légende, légende masquée, noms longs, petit graphique, styles du texte de
la légende ; PDF vectoriel (texte sélectionnable) ; captures pour le contrôle visuel. Données synthétiques."""
from __future__ import annotations

import os
import re
import subprocess

from test_export_pdf import pdf
from conftest import fixture_projet, poppler


def _bbox_exe():
    """pdftotext capable de -bbox (le Poppler de Git ne l'est pas) : Poppler WinGet, sinon celui de conftest."""
    import glob
    c = glob.glob(os.path.expanduser("~/AppData/Local/Microsoft/WinGet/Packages/*oppler*/poppler-*/Library/bin/pdftotext.exe"))
    return c[0] if c else poppler("pdftotext")


def lire(client, enregistrer, tmp_path, nom, modif):
    projet = fixture_projet()
    g = [e for s in projet["slides"] for e in s["elements"] if e["kind"] == "chart"][0]
    g["layout"].update(width=0.45, height=0.42)
    g["style"].update(showLegend=True, showTitle=False, title=None)
    g["style"].pop("layout", None)
    g["style"].pop("description", None)
    modif(g)
    p = enregistrer(projet)
    rep = pdf(client, p)
    assert rep.status_code == 200 and rep.content.startswith(b"%PDF-")
    f = tmp_path / f"{nom}.pdf"
    f.write_bytes(rep.content)
    def texte_page(n):
        return subprocess.run([poppler("pdftotext"), "-enc", "UTF-8", "-f", str(n), "-l", str(n), str(f), "-"], capture_output=True).stdout.decode("utf-8", "ignore")
    # page du graphique : celle de son libellé ; légende masquée / coupée : celle des autres graphiques de la fixture (même page)
    page = next((n for n in range(1, 12) if "Zorglub" in texte_page(n)), None) or next(n for n in range(1, 12) if "Nouveau graphique" in texte_page(n))
    sortie = os.environ.get("TRAME_P6_AUDIT_DIR", str(tmp_path))
    (__import__("pathlib").Path(sortie) / "pdf").mkdir(exist_ok=True)
    (__import__("pathlib").Path(sortie) / "pdf" / f"{nom}.pdf").write_bytes(rep.content)   # PDF joint au ZIP
    subprocess.run([poppler("pdftoppm"), "-png", "-r", "120", "-f", str(page), "-l", str(page), str(f), os.path.join(sortie, f"pdf_p10_07_{nom}")], check=True)
    sortie_html = tmp_path / f"{nom}.html"
    subprocess.run([_bbox_exe(), "-bbox", "-f", str(page), "-l", str(page), str(f), str(sortie_html)], check=True)
    bbox = sortie_html.read_text(encoding="utf-8", errors="ignore")
    mots = [(m.group(5), float(m.group(1)), float(m.group(2)), float(m.group(3)), float(m.group(4))) for m in
            re.finditer(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)</word>', bbox)]
    return g, mots, rep.content


def position(mots, mot="Zorglub"):
    return next((x, y) for t, x, y, x2, y2 in mots if t.startswith(mot))


def test_pdf_quatre_positions_renomme_et_vectoriel(client, enregistrer, tmp_path):
    coords = {}
    ref = pdf(client, enregistrer(fixture_projet())).content   # PDF de référence : la fixture non modifiée
    images_ref = ref.count(b"/Subtype /Image")
    for pos in ("top", "bottom", "left", "right"):
        def m(g, pos=pos):
            g["style"]["legendPosition"] = pos
            g["content"]["series"][0]["label"] = "Zorglub français"
        g, mots, contenu = lire(client, enregistrer, tmp_path, pos, m)
        coords[pos] = position(mots)
        assert contenu.count(b"/Subtype /Image") == images_ref, (pos, contenu.count(b"/Subtype /Image"), images_ref)   # aucun raster ajouté par la légende (graphique = texte vectoriel)
    assert coords["top"][1] < coords["bottom"][1] and coords["left"][0] < coords["right"][0], coords   # la légende suit sa position dans le PDF
    assert coords["top"][1] < coords["left"][1] + 200 and abs(coords["top"][0] - coords["bottom"][0]) < 80


def test_pdf_legende_masquee_noms_longs_style_et_petit_graphique(client, enregistrer, tmp_path):
    def off(g):
        g["style"]["showLegend"] = False
        g["content"]["series"][0]["label"] = "Zorglub masqué"
    projet = fixture_projet()
    g0 = [e for sl in projet["slides"] for e in sl["elements"] if e["kind"] == "chart"][0]
    off(g0)
    rep = pdf(client, enregistrer(projet))
    f = tmp_path / "off.pdf"
    f.write_bytes(rep.content)
    texte = subprocess.run([poppler("pdftotext"), "-enc", "UTF-8", str(f), "-"], capture_output=True, check=True).stdout.decode("utf-8")
    assert "Zorglub masqu" not in texte                                                                 # légende OFF : libellé absent du PDF

    def longs(g):
        g["style"]["legendPosition"] = "right"
        g["content"]["series"][0]["label"] = "Zorglub français " + "très longues et détaillées " * 5
        g["style"]["legendStyle"] = {"bold": True, "italic": True, "color": "#CC0000", "fontSizePt": 9, "highlightColor": "#FFFF00"}
    g, mots, _c = lire(client, enregistrer, tmp_path, "longs", longs)
    assert any(t.startswith("Zorglub") for t, *_ in mots)                                              # libellé présent (coupé par « … » si besoin)
    assert g["content"]["series"][0]["label"].endswith("détaillées ")                                  # modèle : nom complet intact

    def petit(g):
        g["layout"].update(width=120 / 960, height=100 / 540)
        g["style"]["legendPosition"] = "bottom"
        g["content"]["series"][0]["label"] = "Zorglub français"
    g, mots, _c = lire(client, enregistrer, tmp_path, "petit", petit)
    assert any(t.startswith("Zorglub") for t, *_ in mots)


def test_pdf_d1_grande_legende_les_donnees_restent_dessinees(client, enregistrer, tmp_path):
    """D1 : légende en 40 pt dans un graphique de 240 x 160 pt (et 30 pt dans 120 x 100) : les colonnes sont réellement dessinées dans le PDF
    (pixels de la couleur de série dans la zone du graphique), le texte de la légende éventuellement coupé ou masqué ; modèle intact."""
    from PIL import Image
    for nom, (w, h, taille) in {"grande": (240, 160, 40), "petite": (120, 100, 30)}.items():
        def m(g, w=w, h=h, taille=taille):
            g["layout"].update(x=0.02, y=0.02, width=w / 960, height=h / 540)
            g["style"]["legendPosition"] = "bottom"
            g["style"]["legendStyle"] = {"fontSizePt": taille}
        g, _mots, _c = lire(client, enregistrer, tmp_path, "d1_" + nom, m)
        assert g["style"]["legendStyle"] == {"fontSizePt": taille}
        sortie = os.environ.get("TRAME_P6_AUDIT_DIR", str(tmp_path))
        png = next(f for f in os.listdir(sortie) if f.startswith(f"pdf_p10_07_d1_{nom}"))
        im = Image.open(os.path.join(sortie, png)).convert("RGB")
        W, H = im.size
        zone = im.crop((0, 0, int(W * (w / 960 + 0.06)), int(H * (h / 540 + 0.06))))
        bleus = sum(1 for r, gg, b in zone.getdata() if b > 150 and r < 90 and gg < 150)           # colonnes de la série bleue
        assert bleus > 300, (nom, bleus)


def test_pdf_d3b_police_generale_heritee_par_la_legende(client, enregistrer, tmp_path):
    """D3-B : police générale du graphique Arial, légende sans police propre (héritée) : le PDF embarque Arial pour ce graphique ; la fixture
    non modifiée n'en contient pas (contrôle discriminant via pdffonts)."""
    import glob

    def polices(contenu, nom):
        f = tmp_path / f"{nom}.pdf"
        f.write_bytes(contenu)
        exe = glob.glob(os.path.expanduser("~/AppData/Local/Microsoft/WinGet/Packages/*oppler*/poppler-*/Library/bin/pdffonts.exe"))
        return subprocess.run([exe[0] if exe else poppler("pdffonts"), str(f)], capture_output=True, check=True).stdout.decode("utf-8", "ignore")

    ref = polices(pdf(client, enregistrer(fixture_projet())).content, "ref")

    def m(g):
        g["style"].update(fontFamily="Arial", legendPosition="right")
        g["style"].pop("legendStyle", None)
        g["content"]["series"][0]["label"] = "Zorglub hérité"
    g, mots, contenu = lire(client, enregistrer, tmp_path, "d3b_arial", m)
    apres = polices(contenu, "d3b")
    sortie = os.environ.get("TRAME_P6_AUDIT_DIR", str(tmp_path))
    open(os.path.join(sortie, "pdf_d3b_pdffonts.txt"), "w", encoding="utf-8").write("REFERENCE\n" + ref + "\nAPRES (graphique en Arial, legende heritee)\n" + apres)
    assert "Arial" not in ref and "Arial" in apres, (ref, apres)
    assert any(t.startswith("Zorglub") for t, *_ in mots) and "legendStyle" not in g["style"]
