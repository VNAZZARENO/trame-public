"""P10-18 correctif D10 dans le VRAI Workspace : classeur Excel SYNTHÉTIQUE à vraies dates importé par l'interface, tri
chronologique croissant / décroissant, Annuler / Rétablir, tri automatique après une actualisation qui change les dates et
l'ordre, F5, affichage JJ/MM/AAAA conservé, codes texte non convertis, export PowerPoint, empreintes du classeur."""
import hashlib
import io
import os
import sys
import tempfile
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient
from pptx import Presentation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/
from test_p10_d10_dates_excel import V1, V2, classeur  # noqa: E402
import test_phase5_sidebar_donnees as t5  # noqa: E402
from test_p10_d3_d4_d5_excel_workspace import actualiser, env, importer, page, tab, trier  # noqa: E402,F401
from config import Settings  # noqa: E402
from trame_api import creer_app  # noqa: E402


def preuve(pg, nom):
    if os.environ.get("TRAME_P10_PREUVES"):
        d = Path(os.environ["TRAME_P10_PREUVES"]) / "captures"
        d.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(d / f"{nom}.png"), animations="disabled")


def libelles(p, eid):
    t = tab(p, eid)
    return [r["cells"]["c1"]["value"] for r in t["content"]["rows"] if r["rowKey"] != t["excelLink"]["keys"]["headerRow"]]


def empreinte(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def test_d10_dates_excel_tri_chronologique_workspace(page, env):  # noqa: F811
    fichier = env["racine"] / "Dates.xlsx"
    classeur(fichier, V1)
    h1 = empreinte(fichier)
    pid, eid = importer(page, env, "Dates.xlsx", "Dates", feuille="Dates", objet="T_Dates")
    p = t5.enregistrer_et_lire(page, pid)
    t = tab(p, eid)
    assert t["style"]["columnStyles"]["c2"]["format"]["kind"] == "date" and t["style"]["columnStyles"]["c3"]["format"]["kind"] == "text"
    kb = next(k for l, k in t["excelLink"]["keys"]["rows"] if l == "B")
    cel = page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] td[data-dm-row='{kb}'][data-dm-col='c2']")
    assert cel.inner_text().strip() == "31/01/2026"                       # affichage JJ/MM/AAAA conservé
    trier(page, eid, kb, "Tri croissant")
    p = t5.enregistrer_et_lire(page, pid)
    assert libelles(p, eid) == ["C", "B", "E", "D", "A", "F"]             # 31/12/2025, 31/01 ×2 (stable), 01/02, 15/03, vide
    preuve(page, "P10-18_D10_1_dates_excel_croissant")
    trier(page, eid, kb, "Tri décroissant")
    p = t5.enregistrer_et_lire(page, pid)
    assert libelles(p, eid) == ["A", "D", "B", "E", "C", "F"]
    page.locator("[data-ref=btnUndo]").click()
    assert libelles(t5.enregistrer_et_lire(page, pid), eid) == ["C", "B", "E", "D", "A", "F"]
    page.locator("[data-ref=btnRedo]").click()
    assert libelles(t5.enregistrer_et_lire(page, pid), eid) == ["A", "D", "B", "E", "C", "F"]
    trier(page, eid, kb, "Croissant", role="menuitemradio")              # tri automatique croissant
    assert libelles(t5.enregistrer_et_lire(page, pid), eid) == ["C", "B", "E", "D", "A", "F"]
    assert empreinte(fichier) == h1                                       # TRAME n'a jamais écrit dans le classeur
    classeur(fichier, V2)                                                 # Excel : dates ET ordre modifiés
    h2 = empreinte(fichier)
    actualiser(page, "valeur")
    p = t5.enregistrer_et_lire(page, pid)
    assert libelles(p, eid) == ["F", "C", "B", "E", "D", "A"]             # 30/06/2024 … 01/01/2027
    preuve(page, "P10-18_D10_2_dates_excel_tri_auto_apres_actualisation")
    page.reload()                                                         # F5
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{eid}'] td[data-dm-col='c2']")
    p = t5.enregistrer_et_lire(page, pid)
    t = tab(p, eid)
    assert libelles(p, eid) == ["F", "C", "B", "E", "D", "A"] and t["style"]["columnStyles"]["c2"]["format"]["kind"] == "date"
    assert [r["cells"]["c3"]["value"] for r in t["content"]["rows"] if r["cells"]["c1"]["value"] in ("A", "B", "D")] == ["15/03/2026", "31/01/2026", "01/02/2026"]
    assert empreinte(fichier) == h2
    from trame import projets
    with tempfile.TemporaryDirectory() as tmp:
        r = Settings(data_dir=Path(tmp) / "data", dataloader_url="http://127.0.0.1:9/api", export_pdf=False, export_pptx=True)
        (r.data_dir / "images").mkdir(parents=True)
        cree = projets.creer(r, p, "Dates D10")
        rep = TestClient(creer_app(r)).post(f"/api/projets/{cree['projectId']}/export.pptx",
                                            json={"revision": cree["trame"]["revision"], "confirmations": ["origine-indisponible"]})
        assert rep.status_code == 200, rep.text
        octets = rep.content
    tb = next(sh for sh in Presentation(io.BytesIO(octets)).slides[0].shapes if sh.has_table).table
    assert [tb.cell(i, 0).text for i in range(len(tb.rows))] == ["Libellé", "F", "C", "B", "E", "D", "A"]
    assert [tb.cell(i, 1).text for i in range(1, 7)] == ["30/06/2024", "31/12/2025", "31/01/2026", "31/01/2026", "01/02/2026", "01/01/2027"]
    xml = b"".join(zipfile.ZipFile(io.BytesIO(octets)).read(n) for n in zipfile.ZipFile(io.BytesIO(octets)).namelist() if n.endswith(".xml"))
    assert b"originalOrder" not in xml and b"Dates.xlsx" not in xml and b"T_Dates" not in xml and b"Recette" not in xml
    if os.environ.get("TRAME_P10_PREUVES"):
        Path(os.environ["TRAME_P10_PREUVES"], "P10-18_D10_dates_excel_triees.pptx").write_bytes(octets)
