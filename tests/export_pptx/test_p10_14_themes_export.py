"""P10-14 — compatibilité des styles individuels d'un thème de tableau avec le contrat de tableaux et l'export PPTX natif (fixture synthétique ; l'application
d'un thème aux tableaux réels est P10-21) : les styles de cellule produits par l'éditeur sont acceptés tels quels et exportés (fond, texte, police, taille,
gras, alignement, bordure) sans modifier les valeurs."""
import copy
import io

from pptx import Presentation

from conftest import fixture_projet

CELLULE = {"background": "#1D4274", "color": "#FFFFFF", "bold": True, "fontSizePt": 12, "align": "center", "fontFamily": "Arial",
           "borders": {"top": {"widthPt": 1.5, "dash": "dashed", "color": "#D05B5B"}}}


def test_styles_de_theme_acceptes_et_exportes_en_pptx_natif(client, enregistrer):
    p = fixture_projet()
    e = next(x for s in p["slides"] for x in s["elements"] if x["elementId"] == "el-tableau")
    valeurs = copy.deepcopy(e["content"])
    e["style"]["cellStyles"] = {e["content"]["rows"][0]["rowKey"]: {e["content"]["columns"][0]["columnKey"]: copy.deepcopy(CELLULE)}}
    p = enregistrer(p)                                                                              # le contrat de tableaux accepte le style tel quel
    rep = client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    tables = [sh for sl in Presentation(io.BytesIO(rep.content)).slides for sh in sl.shapes if sh.has_table]
    xml = "\n".join(t._element.xml for t in tables)
    assert "1D4274" in xml and "D05B5B" in xml and 'sz="1200"' in xml and "Arial" in xml and 'algn="ctr"' in xml
    assert next(x for s in p["slides"] for x in s["elements"] if x["elementId"] == "el-tableau")["content"] == valeurs   # valeurs inchangées