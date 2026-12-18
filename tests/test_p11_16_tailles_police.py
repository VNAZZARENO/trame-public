"""P11-16 — tailles de police de 1 à 4 000 pt (contrat JavaScript/Python, import, export PPTX). Données synthétiques.

Cycle TRAME → PPTX → TRAME pour 12,5 / 100 / 700 / 4 000 pt (zone de texte, forme avec texte) : la taille exacte est écrite
dans le XML (centièmes de pt) puis relue telle quelle. Tableau : mêmes tailles tant qu'elles tiennent dans le cadre ; une
taille qui ne tient pas est ADAPTÉE À L'AFFICHAGE ET À L'EXPORT (P8-10, comportement existant, signalé dans le Workspace),
la taille saisie restant dans le modèle. Refus explicite des valeurs hors bornes par le serveur.
"""
import copy

import pytest
from fastapi.testclient import TestClient

from trame import export_tableaux, projets
from trame_api import creer_app
from test_p8_10_d4_import_2pt import source, reglages, importer, elements, exporter, xml_tailles, tailles_modele


@pytest.mark.parametrize("taille", [12.5, 100, 700, 4000])
def test_cycle_zone_texte_et_forme_taille_exacte_dans_le_xml(tmp_path, taille):
    r = reglages(tmp_path)
    src = tmp_path / "source.pptx"
    source(src, 11)
    modele = importer(r, src)
    for e in elements(modele):
        if e["kind"] == "text":
            e["style"]["fontSizePt"] = taille
    _, autres = xml_tailles(exporter(r, copy.deepcopy(modele)))
    assert int(round(taille * 100)) in autres, (taille, autres)              # XML : taille exacte, jamais plafonnée
    (tmp_path / "export.pptx").write_bytes(exporter(r, copy.deepcopy(modele)))
    _, textes = tailles_modele(importer(r, tmp_path / "export.pptx"))
    assert taille in textes, (taille, textes)                                  # relue telle quelle


@pytest.mark.parametrize("taille", [12.5, 100])
def test_cycle_tableau_taille_exacte_quand_elle_tient(tmp_path, taille):
    r = reglages(tmp_path)
    src = tmp_path / "source.pptx"
    source(src, 11)
    modele = importer(r, src)
    t = next(e for e in elements(modele) if e["kind"] == "table")
    t["style"]["fontSizePt"] = taille
    t["style"].pop("rowStyles", None)
    t["layout"].update({"x": 0.02, "y": 0.02, "width": 0.96, "height": 0.9})
    tab, _ = xml_tailles(exporter(r, copy.deepcopy(modele)))
    assert tab == {int(round(taille * 100))}, (taille, tab)


def test_valeurs_hors_bornes_refusees_explicitement(tmp_path):
    r = reglages(tmp_path)
    src = tmp_path / "source.pptx"
    source(src, 11)
    modele = importer(r, src)
    cree = projets.lire(r, projets.creer(r, modele, "P11-16 synthetique")["projectId"])
    client = TestClient(creer_app(r))
    zone = next(e for e in cree["slides"][0]["elements"] if e["kind"] == "text")
    for valeur, accepte in ((1, True), (4000, True), (0.5, False), (4001, False), (0, False), (-5, False), ("12", False)):
        p = copy.deepcopy(cree)
        z = next(e for e in p["slides"][0]["elements"] if e["elementId"] == zone["elementId"])
        z["style"]["fontSizePt"] = valeur
        rep = client.put(f"/api/projets/{p['projectId']}", json={"projet": p, "auteur": "Test", "base": cree["trame"]["revision"]})
        if accepte:
            assert rep.status_code == 200, (valeur, rep.text)
            cree = projets.lire(r, p["projectId"])
        else:
            assert rep.status_code >= 400, (valeur, rep.status_code)
            assert "4 000" in rep.text.replace(" ", " ").replace(" ", " ") or "taille" in rep.text.lower(), rep.text[:200]   # message explicite

@pytest.mark.parametrize("taille", [3600, 4000])
def test_import_taille_superieure_ou_egale_a_3600_jamais_plafonnee(tmp_path, taille):
    """Réunification V210 (C) : PowerPoint accepte jusqu'à 4 000 pt ; l'import ne plafonne plus rien en silence."""
    src = tmp_path / "source.pptx"
    source(src, taille)
    t, textes = tailles_modele(importer(reglages(tmp_path), src))
    assert t == taille and set(textes) == {taille}, (taille, t, textes)
