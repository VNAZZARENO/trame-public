"""P10-09 — contrôle d'export ciblé : graphique repositionné / redimensionné et placé à l'arrière-plan : natif, géométrie et ordre conservés,
classeur embarqué intact. Données synthétiques."""
import io
import os
import zipfile
from pathlib import Path

from openpyxl import load_workbook

from test_p10_01_composants_graphiques import NS, par_nom, exporter, graphes_xml
from test_p10_06_d4_reimport import modele


def test_export_graphique_repositionne_ordre_et_classeur(tmp_path):
    r, m = modele(tmp_path)
    els = m["slides"][0]["elements"]
    col = par_nom(m)["COL"]
    col["layout"].update(x=0.1, y=0.2, width=0.5, height=0.4)
    els.remove(col)
    els.insert(0, col)                                                                  # arrière-plan
    contenu = exporter(r, m)
    z = zipfile.ZipFile(io.BytesIO(contenu))
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")]
    slide, g = graphes_xml(z)
    assert "COL" in g
    noms = [c.get("name") for c in slide.iter("{%s}cNvPr" % NS["p"]) if c.get("name") in par_nom(m)]
    assert noms[0] == "COL"                                                             # premier dans l'arbre = au fond
    off = next(f for f in slide.iter("{%s}graphicFrame" % NS["p"]) if f.find(".//p:cNvPr", NS).get("name") == "COL").find(".//a:off", NS)
    assert abs(int(off.get("x")) / 12700 - 0.1 * 720) < 1 and abs(int(off.get("y")) / 12700 - 0.2 * 540) < 1   # diapositive de la fixture : 720 x 540 pt
    wb = [load_workbook(io.BytesIO(z.read(n))) for n in z.namelist() if n.startswith("ppt/embeddings/")]
    lignes = {tuple(c.value for c in row) for w in wb for row in w.active.iter_rows()}
    assert ("T1", 1.5, 1.0) in lignes
    dest = os.environ.get("TRAME_P6_AUDIT_DIR")
    if dest:
        Path(dest, "p10_09_graphique_repositionne.pptx").write_bytes(contenu)
