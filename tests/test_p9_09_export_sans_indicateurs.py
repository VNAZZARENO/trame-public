"""P9-08 / P9-09 — preuve d'export : un export PowerPoint réel (projet Excel synthétique, moteur d'export existant) ne contient
aucun indicateur d'interface (pastilles sous les graphiques, fenêtre de contrôle) : ils n'existent que dans le DOM de l'atelier."""
import io
import json
import zipfile

from pptx import Presentation

from config import Settings
from trame import export_service

from test_p9_12_excel_modele import RACINE, _lancer, fixtures  # noqa: F401


def test_export_reel_sans_pastilles_ni_fenetre_de_controle(fixtures):  # noqa: F811
    d, chemin = fixtures
    projet_json = d / "projet_p909.json"
    code, sortie = _lancer(RACINE / "tests" / "p9_12_excel_projet_export.js", RACINE, chemin, projet_json)
    assert code == 0, sortie
    projet = json.loads(projet_json.read_text(encoding="utf-8"))
    plan, octets, _ = export_service.preparer(Settings(data_dir=d / "data_p909"), projet)
    assert not plan.bloquant and octets
    prs = Presentation(io.BytesIO(octets))
    attendus = sum(len(s["elements"]) for s in projet["slides"])
    assert sum(len(list(s.shapes)) for s in prs.slides) == attendus, "aucune forme ajoutée : ni pastille ni légende d'interface"
    z = zipfile.ZipFile(io.BytesIO(octets))
    xml = b"".join(z.read(n) for n in z.namelist() if n.endswith((".xml", ".rels")))
    for marque in (b"dm-status", b"dm-ui-only", b"dm-ac-", b"data-dm", b"Contr\xc3\xb4le des automatisations"):
        assert marque not in xml, marque
