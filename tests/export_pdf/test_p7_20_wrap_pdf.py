"""P7-20 final — export PDF (même moteur de rendu que le Workspace) : toute cellule revient à la ligne, texte intégral,
sauts de ligne saisis gardés ; l'ancienne clé CellStyle.wrap (true ou false) est historique et ne change rien. Données
synthétiques, lecture indépendante du PDF par Poppler (pdftotext -bbox)."""
import copy
import re
import subprocess

from conftest import fixture_projet, poppler

MOTS = ["Commentaire", "trimestriel", "Deuxieme", "ligne", "saisie"] + ["longue"] * 10 + ["finale"]
TEXTE = "Commentaire trimestriel\nDeuxieme ligne saisie " + " ".join(["longue"] * 10) + " finale"


def exporter(client, enregistrer, tmp_path, wrap, nom):
    p = fixture_projet()
    e = copy.deepcopy(p["slides"][1]["elements"][0])
    r, c = e["content"]["rows"][1], e["content"]["columns"][1]
    r["cells"][c["columnKey"]] = {"value": TEXTE, "bindingId": None}
    if wrap is not None:   # clé historique
        e["style"].setdefault("cellStyles", {}).setdefault(r["rowKey"], {}).setdefault(c["columnKey"], {})["wrap"] = wrap
    e["layout"]["height"] = 0.8                       # cadre assez haut pour toutes les lignes (pas de compactage)
    if e["layout"]["y"] + 0.8 > 1:
        e["layout"]["y"] = 0.1
    p["slides"] = [{**p["slides"][1], "elements": [e]}]
    p.pop("sections", None); p.pop("layouts", None)
    p = enregistrer(p)
    rep = client.post("/api/projets/" + p["projectId"] + "/export.pdf", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 200, rep.text
    pdf = tmp_path / (nom + ".pdf"); pdf.write_bytes(rep.content)
    html = tmp_path / (nom + ".html")
    subprocess.run([poppler("pdftotext"), "-bbox", str(pdf), str(html)], check=True, capture_output=True)
    mots = re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)"[^>]*>([^<]*)</word>', html.read_text(encoding="utf-8"))
    return [(float(x), float(y), w) for x, y, w in mots]


def lignes_de(mots):
    return sorted({round(y) for _, y, w in mots if w in MOTS})


def test_toute_cellule_renvoyee_sur_plusieurs_lignes_dans_le_pdf(client, enregistrer, tmp_path):
    rendus = {w: exporter(client, enregistrer, tmp_path, w, "wrap-" + str(w)) for w in (None, True, False)}
    for mots in rendus.values():
        assert [w for _, _, w in mots if w in MOTS] == MOTS                     # texte intégral, dans l'ordre
        y = {w: yy for _, yy, w in mots if w in ("Commentaire", "Deuxieme", "finale")}
        assert y["Deuxieme"] > y["Commentaire"] and y["finale"] > y["Deuxieme"]   # saut saisi, puis renvoi automatique
        assert len(lignes_de(mots)) >= 3
    assert lignes_de(rendus[None]) == lignes_de(rendus[True]) == lignes_de(rendus[False])   # clé historique sans effet
