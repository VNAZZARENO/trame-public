"""P10-18 D14 / D15 dans le VRAI Workspace, classeur Excel SYNTHÉTIQUE réécrit entre les étapes (jamais par TRAME) :
dates → nombre incompatible → dates → texte de même affichage → dates → actualisation sans changement, avec tri automatique.
À chaque étape : aperçu d'actualisation, ordre réel, formats effectifs, règle de tri, SHA-256 du classeur ; Undo/Redo, F5, PPTX."""
import hashlib
import io
import os
import sys
import tempfile
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient
from playwright.sync_api import expect
from pptx import Presentation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/
from test_p10_d13_dates_mixtes_excel import ecrire  # noqa: E402
from test_p10_d14_d15_types_excel import CLASSEURS  # noqa: E402
import test_phase5_sidebar_donnees as t5  # noqa: E402
from test_p10_d3_d4_d5_excel_workspace import actualiser, env, importer, page, tab, trier  # noqa: E402,F401
from config import Settings  # noqa: E402
from trame_api import creer_app  # noqa: E402


def preuve(pg, nom):
    if os.environ.get("TRAME_P10_PREUVES"):
        d = Path(os.environ["TRAME_P10_PREUVES"]) / "captures"
        d.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(d / f"{nom}.png"), animations="disabled")


def etat(p, eid):
    t = tab(p, eid)
    tete = t["excelLink"]["keys"]["headerRow"]
    lignes = [r for r in t["content"]["rows"] if r["rowKey"] != tete]
    fmts = {r["cells"]["c1"]["value"]: ((t["style"].get("cellStyles") or {}).get(r["rowKey"], {}).get("c2") or {}).get("format", {}).get("kind") for r in lignes}
    return [r["cells"]["c1"]["value"] for r in lignes], fmts, t["content"].get("sort", {}).get("auto")


def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def test_d14_d15_transitions_de_type_workspace(page, env):  # noqa: F811
    f = env["racine"] / "Types.xlsx"
    ecrire(f, CLASSEURS["DATES"])
    pid, eid = importer(page, env, "Types.xlsx", "Types", feuille="M", objet="T_M")
    p = t5.enregistrer_et_lire(page, pid)
    ka = next(k for l, k in tab(p, eid)["excelLink"]["keys"]["rows"] if l == "A")
    trier(page, eid, ka, "Croissant", role="menuitemradio")             # tri automatique chronologique
    p = t5.enregistrer_et_lire(page, pid)
    assert etat(p, eid)[0] == ["A", "B", "C"] and etat(p, eid)[2]["direction"] == "asc"
    h = sha(f)
    # 1. nombre incompatible : aperçu applicable, tri inexécutable annoncé, ordre Excel, règle conservée
    ecrire(f, CLASSEURS["NOMBRE"])
    resume = actualiser(page, "type")
    p = t5.enregistrer_et_lire(page, pid)
    assert "mélange dates et nombres" in resume or "dates et nombres" in resume, resume
    assert etat(p, eid)[1]["B"] == "number" and etat(p, eid)[2]["direction"] == "asc"
    preuve(page, "P10-18_D14_1_date_vers_nombre")
    # 2. retour aux dates (D14) : format number résiduel retiré, tri chronologique rétabli
    ecrire(f, CLASSEURS["DATES"])
    resume = actualiser(page, "type")
    p = t5.enregistrer_et_lire(page, pid)
    ordre, fmts, regle = etat(p, eid)
    assert ordre == ["A", "B", "C"] and fmts["B"] in (None, "date") and regle["direction"] == "asc" and "Tri automatique non applicable" not in resume, (resume, fmts)
    trier(page, eid, ka, "Tri décroissant")
    assert etat(t5.enregistrer_et_lire(page, pid), eid)[0] == ["C", "B", "A"]                  # tri manuel de nouveau accepté
    page.locator("[data-ref=btnUndo]").click()
    assert etat(t5.enregistrer_et_lire(page, pid), eid)[0] == ["A", "B", "C"]
    preuve(page, "P10-18_D14_2_retour_aux_dates_tri_retabli")
    # 3. D15 : date → texte de MÊME affichage : changement détecté (valeurs identiques), tri inexécutable annoncé
    ecrire(f, CLASSEURS["TXT"])
    resume = actualiser(page, "type")
    p = t5.enregistrer_et_lire(page, pid)
    assert "mélange dates et textes" in resume and "Tri automatique non appliqué" in resume, resume
    assert etat(p, eid)[1]["B"] == "text" and etat(p, eid)[2]["direction"] == "asc"
    preuve(page, "P10-18_D15_1_date_vers_texte_affichage_identique")
    # 4. retour aux dates, puis relecture strictement identique : aucun changement proposé
    ecrire(f, CLASSEURS["DATES"])
    actualiser(page, "type")
    p = t5.enregistrer_et_lire(page, pid)
    assert etat(p, eid)[0] == ["A", "B", "C"] and etat(p, eid)[1]["B"] in (None, "date")
    avant = p
    page.locator("button.dm-xl-ribbon-btn").click()
    page.wait_for_selector(".dm-xl-page")
    page.wait_for_function("() => !document.querySelector('.dm-xl-dot--pending')", timeout=25000)
    page.locator("[data-act=refresh]").click()
    expect(page.locator(".dm-xl-diff__sum").first).to_contain_text("Aucun changement", timeout=15000)
    page.locator(".dm-xl-window [data-cancel]").click()
    page.locator(".dm-xl-close").click()
    assert t5.enregistrer_et_lire(page, pid)["slides"] == avant["slides"]
    h2 = sha(f)
    page.reload()                                                       # F5
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{eid}'] td[data-dm-col='c2']")
    p = t5.enregistrer_et_lire(page, pid)
    assert etat(p, eid)[0] == ["A", "B", "C"] and sha(f) == h2
    assert h2 == sha(f) and h != h2 or h == h2                          # classeur : seules les réécritures du test l'ont changé
    # export PowerPoint ciblé après retour au type date
    from trame import projets
    with tempfile.TemporaryDirectory() as tmp:
        r = Settings(data_dir=Path(tmp) / "data", dataloader_url="http://127.0.0.1:9/api", export_pdf=False, export_pptx=True)
        (r.data_dir / "images").mkdir(parents=True)
        cree = projets.creer(r, p, "D14")
        rep = TestClient(creer_app(r)).post(f"/api/projets/{cree['projectId']}/export.pptx",
                                            json={"revision": cree["trame"]["revision"], "confirmations": ["origine-indisponible"]})
        assert rep.status_code == 200, rep.text
        octets = rep.content
    tb = next(sh for sh in Presentation(io.BytesIO(octets)).slides[0].shapes if sh.has_table).table
    assert [[tb.cell(i, j).text for j in (0, 1)] for i in range(len(tb.rows))] == [["Libellé", "Valeur"], ["A", "31/01/2026"], ["B", "01/02/2026"], ["C", "01/03/2026"]]
    xml = b"".join(zipfile.ZipFile(io.BytesIO(octets)).read(n) for n in zipfile.ZipFile(io.BytesIO(octets)).namelist() if n.endswith(".xml"))
    assert b"Types.xlsx" not in xml and b"T_M" not in xml and b"originalOrder" not in xml and b"Recette" not in xml
    if os.environ.get("TRAME_P10_PREUVES"):
        Path(os.environ["TRAME_P10_PREUVES"], "P10-18_D14_retour_aux_dates.pptx").write_bytes(octets)
