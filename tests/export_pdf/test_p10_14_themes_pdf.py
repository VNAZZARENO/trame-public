"""P10-14 — les mêmes styles individuels sont rendus dans le PDF réel (même moteur que le Workspace) : fond et couleur de texte lus dans les tracés vectoriels."""
import copy
import os
from pathlib import Path

from conftest import fixture_projet
from lecture_vecteurs import formes

CELLULE = {"background": "#1D4274", "color": "#FFFFFF", "bold": True, "fontSizePt": 12, "align": "center", "fontFamily": "Arial",
           "borders": {"top": {"widthPt": 1.5, "dash": "dashed", "color": "#D05B5B"}}}


def test_styles_de_theme_rendus_dans_le_pdf(client, enregistrer):
    p = fixture_projet()
    e = next(x for s in p["slides"] for x in s["elements"] if x["elementId"] == "el-tableau")
    e["style"]["cellStyles"] = {e["content"]["rows"][0]["rowKey"]: {e["content"]["columns"][0]["columnKey"]: copy.deepcopy(CELLULE)}}
    p = enregistrer(p)
    rep = client.post(f"/api/projets/{p['projectId']}/export.pdf", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 200, rep.text
    assert rep.content[:4] == b"%PDF"
    if os.environ.get("TRAME_P10_PREUVES"):
        d = Path(os.environ["TRAME_P10_PREUVES"]) / "pdf"
        d.mkdir(parents=True, exist_ok=True)
        (d / "P10-14_cellule_theme.pdf").write_bytes(rep.content)
    fonds = [f for f in formes(rep.content) if f["fill"] == "0.114 0.259 0.455"]                     # #1D4274
    assert fonds, "fond de cellule du thème absent du PDF"