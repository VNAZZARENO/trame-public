"""P7-20 — D3 après contre-audit, dans le vrai Workspace (vrai import par l'API, Edge, modèle de calcul actif) : résultat
de formule dans un format déduit (auto) affiché avec ses décimales significatives quel que soit le montant (grands montants
positifs et négatifs, artefacts binaires, limite de 6 décimales) ; saisie, format choisi au ruban, Save/F5, valeur brute
intacte ; mêmes décimales dans le navigateur (displayFormat) et à l'export (format_affiche) ; textes identiques dans le
PowerPoint et le PDF exportés. Données synthétiques."""
import glob
import io
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
from playwright.sync_api import expect
from pptx import Presentation
from pptx.oxml.ns import qn

from test_p7_20_cloture_workspace import calculs_actifs, importe_source, saisir, valeur  # noqa: F401
from test_slides_masquees_import import importer, trame  # noqa: F401
from test_task10_import_dimensions import LIRE, enregistrer, noeud, tableau

from config import Settings
from trame import projets
from trame.export_tableaux import format_affiche
from trame_api import creer_app

ESPACES = {ord(chr(0x202F)): " ", ord(chr(0xA0)): " "}
# saisie de la source C4, affichage attendu du résultat C6 = C4*1 (format déduit, 0 décimale)
SUITE = [("1 000 000 000,25", "1 000 000 000,25"), ("-1 000 000 000,25", "-1 000 000 000,25"),
         ("100 000 000,1234", "100 000 000,1234"), ("100 000,1234", "100 000,1234"), ("9,18", "9,18"),
         ("7", "7"), ("7,1250", "7,125"), ("0,005", "0,005"), ("1 000 000 000,123456", "1 000 000 000,123456"),
         ("10 000 000 000 000,12", "10 000 000 000 000,12"), ("1 000 000 000,25", "1 000 000 000,25")]
# (« 7,125 » saisi seul est un nombre AMBIGU — séparateur suivi de 3 chiffres — gardé en texte : règle antérieure)
PARITE = [9.18, 6.12 * 1.5, 100000.1234, 100000000.1234, 1000000000.25, -1000000000.25, 7, 7.125, 0.005, 0.1 + 0.2,
          0.050000000000000044, 1 / 3, 123.4567891, 1e15 + 0.1, 999999999.999999, 0.000001, 12345678.9,
          1000000000.123456, -1000000000.123456, 10000000000000.12, -10000000000000.12, 123456789.12345679, 1.5e-7]


def texte(td):
    return (td.text_content() or "").translate(ESPACES)


def poppler(outil):
    """pdftotext : PATH, sinon installation WinGet de l'utilisateur ; sortie forcée en UTF-8 (-enc) dans les deux cas."""
    trouve = shutil.which(outil) or next(iter(sorted(glob.glob(os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft",
                                     "WinGet", "Packages", "oschwartz10612.Poppler*", "poppler-*", "Library", "bin", outil + ".exe")))), None)
    return trouve


def test_d3_grands_montants_formule_saisie_ruban_exports(importe_source):
    page, pid, e, _ = importe_source
    eid = e["elementId"]
    td = lambda rk: noeud(page, eid).locator(f"td[data-dm-row='{rk}'][data-dm-col='c3']")   # noqa: E731
    assert page.evaluate("() => !!(window.DeckMaker.calculationModel && window.DeckMaker.calculationModel.enabled())")
    saisir(page, td("r5"), "=C4*1")                       # C6 (ligne r5) = C4 (ligne r3) ; en-tête = ligne 1
    saisir(page, td("r1"), "=0,1+0,2")                    # artefact binaire 0.30000000000000004
    saisir(page, td("r2"), "=1/3")                        # limite du contrat : 6 décimales
    saisir(page, td("r4"), "=10000000000000,12")          # précision machine au-delà de 15 chiffres significatifs
    expect(td("r1")).to_have_text("0,3")
    expect(td("r2")).to_have_text("0,333333")
    expect(td("r4")).to_have_text("10 000 000 000 000,12".replace(" ", chr(0x202F)))
    for saisie, attendu in SUITE:                          # résultat qui change : décimales significatives, jamais tronquées
        saisir(page, td("r3"), saisie)
        expect(td("r5")).to_have_text(attendu.replace(" ", chr(0x202F)))
        assert texte(td("r3")) == saisie                   # saisie : décimales tapées (zéros finaux compris)
    saisir(page, td("r3"), "-12,50")
    expect(td("r3")).to_have_text("-12,50")                # précision saisie conservée
    expect(td("r5")).to_have_text("-12,5")                 # résultat : décimales significatives (format déduit)
    saisir(page, td("r3"), "1 000 000 000,25")
    enregistrer(page); page.reload(); noeud(page, eid).wait_for()          # Save / F5
    expect(td("r5")).to_have_text("1 000 000 000,25".replace(" ", chr(0x202F)))
    assert valeur(page, pid, "r3", "c3") == 1000000000.25 and valeur(page, pid, "r5", "c3") == 1000000000.25   # brutes
    assert valeur(page, pid, "r1", "c3") == 0.1 + 0.2 and valeur(page, pid, "r2", "c3") == 1 / 3
    # parité : mêmes décimales dans le navigateur (table-render.js › displayFormat) et à l'export (format_affiche)
    auto = {"kind": "number", "decimals": 0, "currency": None, "auto": True}
    js = page.evaluate("""([vs, f]) => vs.map(v => window.DeckMaker.workspace.tables.displayFormat({ value: v, formula: { expr: '=x' } }, f).decimals)""",
                       [PARITE, auto])
    assert js == [format_affiche({"value": v, "formula": {"expr": "=x"}}, auto)["decimals"] for v in PARITE], js
    # exports réels du projet enregistré (dossier temporaire) : mêmes textes dans le PowerPoint et le PDF
    projet = page.evaluate(LIRE, pid)
    with tempfile.TemporaryDirectory() as tmp:
        r = Settings(data_dir=Path(tmp) / "data", dataloader_url="http://127.0.0.1:9/api", export_pdf=True, export_pptx=True)
        (r.data_dir / "images").mkdir(parents=True)
        p = projets.creer(r, projet, "Grands montants")
        client = TestClient(creer_app(r))
        corps = {"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]}
        pptx = client.post(f"/api/projets/{p['projectId']}/export.pptx", json=corps)
        assert pptx.status_code == 200, pptx.text
        t = next(sh for sh in Presentation(io.BytesIO(pptx.content)).slides[0].shapes if sh.has_table).table
        cel = lambda i: "".join(x.text or "" for x in t.cell(i, 2)._tc.iter(qn("a:t"))).translate(ESPACES)   # noqa: E731
        assert [cel(5), cel(3), cel(1), cel(2), cel(4)] == ["1 000 000 000,25", "1 000 000 000,25", "0,3", "0,333333",
                                                            "10 000 000 000 000,12"]
        pdf = client.post(f"/api/projets/{p['projectId']}/export.pdf", json=corps)
        assert pdf.status_code == 200, pdf.text[:300]
        if os.environ.get("TRAME_CAPTURES"):                 # preuves de recette (PowerPoint réel, contre-audit)
            d = Path(os.environ["TRAME_CAPTURES"])
            (d / "d3_grands_montants_export.pptx").write_bytes(pptx.content)
            (d / "d3_grands_montants_export.pdf").write_bytes(pdf.content)
            (d / "d3_grands_montants_workspace.json").write_text(json.dumps(
                {rk: texte(td(rk)) for rk in ("r1", "r2", "r3", "r4", "r5")}, ensure_ascii=False, indent=1), encoding="utf-8")
            page.locator(".dm-workspace-slide").screenshot(path=str(d / "d3_grands_montants_workspace.png"))
        outil = poppler("pdftotext")
        if outil:
            f = Path(tmp) / "export.pdf"
            f.write_bytes(pdf.content)
            lu = subprocess.run([outil, "-enc", "UTF-8", "-layout", str(f), "-"], capture_output=True, check=True).stdout
            lu = "".join(lu.decode("utf-8").split())   # colonne de 72 pt : le montant revient à la ligne (renvoi P7-20)
            assert lu.count("1000000000,25") == 2 and "0,333333" in lu and "0,3" in lu and "10000000000000,12" in lu, lu
    # format CHOISI au ruban : respecté (arrondi d'affichage), valeur brute inchangée
    td("r5").click()
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Ajouter une décimale", exact=True).click()
    expect(td("r5")).to_have_text("1 000 000 000,3".replace(" ", chr(0x202F)))
    enregistrer(page)
    assert valeur(page, pid, "r5", "c3") == 1000000000.25
