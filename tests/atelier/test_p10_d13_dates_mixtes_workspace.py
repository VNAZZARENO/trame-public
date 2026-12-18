"""P10-18 correctif D13 dans le VRAI Workspace : colonne Excel mixte (deux vraies dates + « N/A ») importée par l'interface :
tri refusé explicitement, sans modification ni entrée d'historique ; le classeur redevient entièrement daté : actualisation,
tri chronologique, Annuler / Rétablir, F5 ; le classeur n'est jamais écrit par TRAME (empreintes)."""
import hashlib
import os
import sys
from pathlib import Path

from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/
from test_p10_d13_dates_mixtes_excel import CLASSEURS, ecrire  # noqa: E402
import test_phase5_sidebar_donnees as t5  # noqa: E402
from test_p10_d3_d4_d5_excel_workspace import actualiser, env, importer, page, tab, trier  # noqa: E402,F401


def preuve(pg, nom):
    if os.environ.get("TRAME_P10_PREUVES"):
        d = Path(os.environ["TRAME_P10_PREUVES"]) / "captures"
        d.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(d / f"{nom}.png"), animations="disabled")


def libelles(p, eid):
    t = tab(p, eid)
    return [r["cells"]["c1"]["value"] for r in t["content"]["rows"] if r["rowKey"] != t["excelLink"]["keys"]["headerRow"]]


def exporter(p):
    """Export PowerPoint natif (moteur inchangé) : dates affichées JJ/MM/AAAA, texte tel quel, aucune métadonnée."""
    import io
    import tempfile
    import zipfile
    from fastapi.testclient import TestClient
    from pptx import Presentation
    from config import Settings
    from trame import projets
    from trame_api import creer_app
    with tempfile.TemporaryDirectory() as tmp:
        r = Settings(data_dir=Path(tmp) / "data", dataloader_url="http://127.0.0.1:9/api", export_pdf=False, export_pptx=True)
        (r.data_dir / "images").mkdir(parents=True)
        cree = projets.creer(r, p, "D13")
        rep = TestClient(creer_app(r)).post(f"/api/projets/{cree['projectId']}/export.pptx",
                                            json={"revision": cree["trame"]["revision"], "confirmations": ["origine-indisponible"]})
        assert rep.status_code == 200, rep.text
        octets = rep.content
    tb = next(sh for sh in Presentation(io.BytesIO(octets)).slides[0].shapes if sh.has_table).table
    assert [[tb.cell(i, j).text for j in (0, 1)] for i in range(len(tb.rows))] == [["Libellé", "Valeur"], ["A", "31/01/2026"], ["B", "01/02/2026"], ["C", "N/A"]]
    xml = b"".join(zipfile.ZipFile(io.BytesIO(octets)).read(n) for n in zipfile.ZipFile(io.BytesIO(octets)).namelist() if n.endswith(".xml"))
    assert b"Mixte.xlsx" not in xml and b"T_M" not in xml and b"Recette" not in xml
    if os.environ.get("TRAME_P10_PREUVES"):
        Path(os.environ["TRAME_P10_PREUVES"], "P10-18_D13_colonne_mixte.pptx").write_bytes(octets)


def test_d13_colonne_mixte_refus_puis_dates_workspace(page, env):  # noqa: F811
    fichier = env["racine"] / "Mixte.xlsx"
    ecrire(fichier, CLASSEURS["AUDIT"])                                  # 31/01/2026, 01/02/2026, N/A
    h = hashlib.sha256(fichier.read_bytes()).hexdigest()
    pid, eid = importer(page, env, "Mixte.xlsx", "Mixte", feuille="M", objet="T_M")
    p0 = t5.enregistrer_et_lire(page, pid)
    t = tab(p0, eid)
    ka = next(k for l, k in t["excelLink"]["keys"]["rows"] if l == "A")
    assert t["style"]["cellStyles"][ka]["c2"]["format"]["kind"] == "date"   # vraie date typée au niveau de la cellule
    trier(page, eid, ka, "Tri croissant")
    expect(page.locator(".dm-workspace-toast").last).to_contain_text("mélange dates et textes")
    preuve(page, "P10-18_D13_1_colonne_mixte_tri_refuse")
    p1 = t5.enregistrer_et_lire(page, pid)
    assert p1["slides"] == p0["slides"] and libelles(p1, eid) == ["A", "B", "C"]   # rien modifié
    exporter(p1)
    page.locator("[data-ref=btnUndo]").click()                          # aucune entrée de tri : Annuler retire l'import
    expect(page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']")).to_have_count(0)
    page.locator("[data-ref=btnRedo]").click()
    assert t5.enregistrer_et_lire(page, pid)["slides"] == p0["slides"]
    assert hashlib.sha256(fichier.read_bytes()).hexdigest() == h
    ecrire(fichier, CLASSEURS["T3"])                                     # Excel : la colonne redevient entièrement datée
    h3 = hashlib.sha256(fichier.read_bytes()).hexdigest()
    actualiser(page, "valeur")
    trier(page, eid, ka, "Tri croissant")
    p = t5.enregistrer_et_lire(page, pid)
    assert libelles(p, eid) == ["A", "C", "B"]                           # 30/06/2024, 01/01/2025, 31/01/2026
    t = tab(p, eid)
    kc = next(k for l, k in t["excelLink"]["keys"]["rows"] if l == "C")             # ancienne cellule « N/A », désormais une date
    assert t["style"]["columnStyles"]["c2"]["format"]["kind"] == "date"
    assert "format" not in (((t["style"].get("cellStyles") or {}).get(kc) or {}).get("c2") or {})   # aucun format « texte » périmé
    preuve(page, "P10-18_D13_2_dates_redevenues_tri_chronologique")
    page.locator("[data-ref=btnUndo]").click()
    assert libelles(t5.enregistrer_et_lire(page, pid), eid) == ["A", "B", "C"]
    page.locator("[data-ref=btnRedo]").click()
    assert libelles(t5.enregistrer_et_lire(page, pid), eid) == ["A", "C", "B"]
    page.reload()                                                        # F5
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{eid}'] td[data-dm-col='c2']")
    p = t5.enregistrer_et_lire(page, pid)
    assert libelles(p, eid) == ["A", "C", "B"] and tab(p, eid)["style"]["columnStyles"]["c2"]["format"]["kind"] == "date"
    assert hashlib.sha256(fichier.read_bytes()).hexdigest() == h3
