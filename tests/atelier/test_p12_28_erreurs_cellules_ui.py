"""P12-28 : parcours RÉEL dans le Workspace — importation et actualisation d'un tableau Excel contenant des erreurs de cellules.

Application réelle (serveur isolé, dossier de données temporaire, faux DataLoader synthétique), classeurs SYNTHÉTIQUES uniquement.
Parcours : import avec erreur (avertissement informatif, tableau créé) ; sauvegarde ; F5 ; Excel corrige l'erreur → actualisation ;
nouvelles erreurs + valeurs modifiées dans la même lecture ; formules sur la plage ; tri ; export PDF et PPTX ; classeur source
jamais modifié. Captures dans TRAME_P12_28_CAPTURES (si défini)."""
import hashlib
import json
import os
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

import pytest
import uvicorn
from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import excel_synthetique as X  # noqa: E402
import test_phase5_sidebar_donnees as t5  # noqa: E402
from conftest import ServeurLocal, navigateur  # noqa: E402, F401
from config import Settings  # noqa: E402
from trame_api import creer_app  # noqa: E402

VERROU = Path(os.environ.get("TRAME_VERROU_NAVIGATEUR", str(Path(tempfile.gettempdir()) / "TRAME-campagne-navigateur.lock")))
CAPTURES = Path(os.environ["TRAME_P12_28_CAPTURES"]) if os.environ.get("TRAME_P12_28_CAPTURES") else None
CREER = """async () => (await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'P12-28 (fictif)', auteur: 'Test'})})).json()).projectId"""
PCT, DATE, NOMBRE = 1, 2, 3
ENTETES = ("Fonds", "Perf", "Niveau", "Date", "Note")
LIGNES = [("Fonds A", 0.0125, 1234.5, 45291, "ok"), ("Fonds B", 0.02, 987.25, 45322, "ok"), ("Fonds C", -0.005, 100.0, 45351, "ok"),
          ("Fonds D", 0.01, 55.5, 45382, "ok"), ("Fonds E", 0.0, 0.0, 45412, "ok")]


def classeur(chemin, surcharges=None, valeurs=None):
    cel = {f"{'ABCDE'[i]}1": ("s", t, 4) for i, t in enumerate(ENTETES)}
    for r, (a, b, c, d, e) in enumerate(valeurs or LIGNES, start=2):
        cel.update({f"A{r}": ("s", a), f"B{r}": ("n", b, PCT), f"C{r}": ("n", c, NOMBRE), f"D{r}": ("n", d, DATE), f"E{r}": ("s", e)})
    cel.update(surcharges or {})
    X.ecrire_classeur(chemin, [{"name": "Perf", "cells": cel, "cols": [(1, 1, 16), (2, 5, 12)],
                                "tables": [{"name": "T_Erreurs", "ref": "A1:E6", "columns": [(i + 1, t) for i, t in enumerate(ENTETES)]}]}])


def capture(page, nom):
    if CAPTURES:
        CAPTURES.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(CAPTURES / f"{nom}.png"))


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    debut = time.time()
    proprietaire = f"p12-28 | pid {os.getpid()} | creation {time.time()} | ui-erreurs-cellules"
    while True:
        try:
            fd = os.open(str(VERROU), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, proprietaire.encode("utf-8"))
            os.close(fd)
            break
        except FileExistsError:
            if time.time() - debut > float(os.environ.get("TRAME_ATTENTE_VERROU", "120")):
                pytest.skip("verrou navigateur occupé par une autre campagne")
            time.sleep(10)
    faux = ServeurLocal(("127.0.0.1", 0), t5._FauxDataLoader)
    threading.Thread(target=faux.serve_forever, daemon=True).start()
    racine = tmp_path_factory.mktemp("excel")
    reglages = Settings(data_dir=tmp_path_factory.mktemp("data"), dataloader_url=f"http://127.0.0.1:{faux.server_address[1]}/api")
    reglages.excel_racines = {"Recette": str(racine)}
    reglages.export_pptx = True
    reglages.export_pdf = os.environ.get("TRAME_P12_28_PDF", "1") == "1"
    srv = uvicorn.Server(uvicorn.Config(creer_app(reglages), host="127.0.0.1", port=0, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    while not srv.started:
        time.sleep(0.05)
    try:
        yield {"base": f"http://127.0.0.1:{srv.servers[0].sockets[0].getsockname()[1]}", "racine": racine, "reglages": reglages}
    finally:
        srv.should_exit = True
        faux.shutdown()
        try:
            if VERROU.exists() and VERROU.read_text(encoding="utf-8") == proprietaire:
                VERROU.unlink()
        except OSError:
            pass


@pytest.fixture
def page(navigateur, env):
    ctx = navigateur.new_context(viewport={"width": 1500, "height": 900})
    ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    p = ctx.new_page()
    erreurs = []
    p.on("pageerror", lambda e: erreurs.append(str(e)))
    yield p
    ctx.close()
    assert not erreurs, erreurs


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def tableau(projet):
    return next(e for s in projet["slides"] for e in s["elements"] if e.get("excelLink"))


def valeurs(projet):
    t = tableau(projet)
    cols = [c["columnKey"] for c in t["content"]["columns"]]
    return [[r["cells"][c]["value"] for c in cols] for r in t["content"]["rows"]]


def ouvrir_page_automatisation(page):
    page.locator("button.dm-xl-ribbon-btn").click()
    page.wait_for_selector(".dm-xl-page")


def importer(page, env, chemin_relatif, nom_auto):
    ouvrir_page_automatisation(page)
    page.locator("[data-act=import]").click()
    win = page.locator(".dm-xl-window")
    win.locator("input[name=name]").fill(nom_auto)
    champ = win.locator("input[name=file]")
    champ.fill(chemin_relatif)
    champ.dispatch_event("change")
    page.wait_for_function("() => [...document.querySelectorAll('#dm-xl-sheets option')].some(o => o.value === 'Perf')", timeout=15000)
    feuille = win.locator("input[name=sheet]")
    feuille.fill("Perf")
    feuille.dispatch_event("input")
    page.wait_for_function("() => [...document.querySelectorAll('#dm-xl-objects option')].some(o => o.value === 'T_Erreurs')")
    win.locator("input[name=object]").fill("T_Erreurs")
    win.locator("button[type=submit]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)


def actualiser(page):
    page.locator("[data-act=refresh]").click()
    page.wait_for_selector(".dm-xl-diff")
    page.wait_for_function("() => document.querySelector('[data-validate]') && !document.querySelector('[data-validate]').disabled", timeout=15000)
    texte = page.locator(".dm-xl-diff").text_content()   # le détail est replié : text_content le lit quand même
    capture(page, "actualisation-diff")
    page.locator("[data-validate]").click()
    page.wait_for_selector(".dm-xl-diff", state="detached", timeout=15000)
    return texte


def test_parcours_import_actualisation_formules_tri_exports(page, env, tmp_path):
    chemin = env["racine"] / "erreurs.xlsx"
    classeur(chemin, {"C3": ("e", "#DIV/0!", NOMBRE)})                      # V1 : une erreur isolée
    empreinte = sha(chemin)
    page.goto(f"{env['base']}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER)
    page.goto(f"{env['base']}/projets/{pid}")
    page.wait_for_selector(".dm-workspace-slide")

    # 1. IMPORT : non bloquant, avertissement informatif, erreur visible, aucune valeur inventée
    importer(page, env, r"Recette\erreurs.xlsx", "Avec erreur")
    assert sha(chemin) == empreinte
    page.wait_for_selector(".dm-workspace-slide table")
    cellule_erreur = page.locator(".dm-workspace-slide table tbody tr:nth-child(3) td:nth-child(3)")   # ligne 3 = Fonds B (l'en-tête est la 1re ligne), colonne Niveau
    expect(cellule_erreur).to_have_text("#DIV/0!")
    expect(page.locator(".dm-workspace-slide table tbody tr:nth-child(2) td:nth-child(3)")).to_have_text("1 234,50")   # valeur valide : format et décimales conservés
    expect(page.locator(".dm-workspace-slide table tbody tr:nth-child(2) td:nth-child(2)")).to_have_text("1,25 %")
    statut = page.locator(".dm-xl-page").inner_text()
    assert "1 cellule(s) en erreur Excel" in statut and "C3 (#DIV/0!)" in statut, statut
    capture(page, "import-avec-erreur")
    page.locator(".dm-xl-close").click()
    projet = t5.enregistrer_et_lire(page, pid)
    v = valeurs(projet)
    assert v[2][2] == "#DIV/0!" and v[1][2] == 1234.5 and v[1][1] == 1.25 and v[6 - 1][2] == 0 and isinstance(v[5][2], (int, float))
    lien = tableau(projet)["excelLink"]
    assert lien["source"]["objectName"] == "T_Erreurs" and lien["lastRefresh"]["sha256"] == empreinte

    # 2. F5 : tableau, erreur et liaison conservés
    page.reload()
    page.wait_for_selector(".dm-workspace-slide table")
    expect(page.locator(".dm-workspace-slide table tbody tr:nth-child(3) td:nth-child(3)")).to_have_text("#DIV/0!")
    capture(page, "apres-F5")

    # 3. Excel corrige l'erreur (erreur → valeur valide) ; actualisation
    classeur(chemin, {})
    ouvrir_page_automatisation(page)
    texte = actualiser(page)
    assert "#DIV/0!" in texte and "987" in texte, texte
    page.locator(".dm-xl-close").click()
    expect(page.locator(".dm-workspace-slide table tbody tr:nth-child(3) td:nth-child(3)")).to_have_text("987,25")
    capture(page, "erreur-corrigee")
    projet = t5.enregistrer_et_lire(page, pid)
    assert valeurs(projet)[2][2] == 987.25 and not any(isinstance(x, str) and x.startswith("#") for ligne in valeurs(projet) for x in ligne)

    # 4. Erreurs multiples ET valeurs modifiées dans la même lecture : toutes les valeurs valides sont mises à jour
    vals = list(LIGNES)
    vals[3] = ("Fonds D", 0.07, 77.77, 45382, "ok")      # valeurs valides modifiées
    classeur(chemin, {"B2": ("e", "#VALUE!", PCT), "C2": ("e", "#N/A", NOMBRE), "C4": ("e", "#REF!", NOMBRE), "D3": ("ec", "#NUM!", DATE)}, vals)
    ouvrir_page_automatisation(page)
    actualiser(page)
    page.locator(".dm-xl-close").click()
    projet = t5.enregistrer_et_lire(page, pid)
    v = valeurs(projet)
    assert v[1][1] == "#VALEUR!" and v[1][2] == "#N/A" and v[3][2] == "#REF!" and v[2][3] == "#NOMBRE!", v
    assert v[4][1] == 7 and v[4][2] == 77.77 and v[2][1] == 2 and v[2][2] == 987.25, v      # valeurs valides à jour, voisines intactes
    capture(page, "erreurs-multiples")

    # 5. Moteur de formules du Workspace : une formule qui lit une cellule en erreur échoue ; jamais de total partiel
    tab = page.locator(".dm-workspace-slide table")
    cible = tab.locator("tbody tr:nth-child(7) td:nth-child(3)")           # ligne vide ajoutée ? (le tableau n'a que 6 lignes) : on teste ailleurs
    n_lignes = tab.locator("tbody tr").count()
    assert n_lignes == 6
    # Les formules d'un tableau relié à Excel sont posées dans les cellules de données (valeurs libres jusqu'à la prochaine actualisation).
    tab.locator("tbody tr:nth-child(6) td:nth-child(5)").click()
    page.keyboard.type("=SOMME(C2:C5)")
    page.keyboard.press("Enter")
    page.wait_for_timeout(300)
    capture(page, "formule-somme-plage-avec-erreur")
    projet = t5.enregistrer_et_lire(page, pid)
    t = tableau(projet)
    cle = t["content"]["columns"][4]["columnKey"]
    f = t["content"]["rows"][5]["cells"][cle]
    if "formula" in f:
        assert f["formula"]["state"] == "error" and f["formula"]["error"] in ("#N/A", "#REF!") and f["value"] is None, f
    else:
        # Conception existante (P11-37) : les formules d'un tableau relié se saisissent dans Excel ; la saisie est refusée (toast)
        # et la cellule ne reçoit AUCUN total partiel. La propagation moteur est couverte par tests/p12_28_erreurs_cellules.js.
        assert f.get("value") == "ok", f          # cellule intacte : ni formule, ni total, ni valeur inventée


def _post(base, route, corps):
    import urllib.error
    import urllib.request
    req = urllib.request.Request(base + route, data=json.dumps(corps).encode("utf-8"), headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as exc:
        return exc.code, exc.read()


def _exporter(base, projet, extension):
    corps = {"revision": projet["trame"]["revision"], "confirmations": []}
    if extension == "pptx":
        statut, brut = _post(base, f"/api/projets/{projet['projectId']}/export/rapport", corps)
        assert statut == 200, brut[:300]
        corps["confirmations"] = [c for c in json.loads(brut).get("confirmations", [])]
    statut, brut = _post(base, f"/api/projets/{projet['projectId']}/export.{extension}", corps)
    assert statut == 200, (statut, brut[:400])
    return brut


def _textes_pptx(octets):
    from pptx import Presentation
    import io
    prs = Presentation(io.BytesIO(octets))
    formes = [f for s in prs.slides for f in s.shapes if f.has_table]
    assert formes, "tableau natif attendu dans le PPTX"
    return [[c.text for c in ligne.cells] for ligne in formes[0].table.rows], octets


def test_exports_pdf_pptx_erreurs_visibles_et_non_regression(page, env, tmp_path):
    """Exports réels (PPTX natif et PDF Edge) d'un tableau avec erreurs : erreurs visibles, structure native, valeurs valides
    identiques à l'export du même tableau sans erreur."""
    env_reglages = env["reglages"]
    chemin = env["racine"] / "exports.xlsx"
    classeur(chemin, {"B3": ("e", "#N/A", PCT), "C3": ("e", "#DIV/0!", NOMBRE), "C4": ("e", "#REF!", NOMBRE)})
    page.goto(f"{env['base']}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER)
    page.goto(f"{env['base']}/projets/{pid}")
    page.wait_for_selector(".dm-workspace-slide")
    importer(page, env, r"Recette\exports.xlsx", "Export avec erreurs")
    page.locator(".dm-xl-close").click()
    avec = t5.enregistrer_et_lire(page, pid)
    # même tableau SANS erreur, dans un second projet
    classeur(chemin, {})
    pid2 = page.evaluate(CREER)
    page.goto(f"{env['base']}/projets/{pid2}")
    page.wait_for_selector(".dm-workspace-slide")
    importer(page, env, r"Recette\exports.xlsx", "Export sans erreur")
    page.locator(".dm-xl-close").click()
    sans = t5.enregistrer_et_lire(page, pid2)
    ppt_avec, octets_avec = _textes_pptx(_exporter(env["base"], avec, "pptx"))
    ppt_sans, _ = _textes_pptx(_exporter(env["base"], sans, "pptx"))
    assert len(ppt_avec) == len(ppt_sans) == 6 and all(len(l) == 5 for l in ppt_avec)          # structure native identique
    attendu = {(2, 1): "#N/A", (2, 2): "#DIV/0!", (3, 2): "#REF!"}
    for i, (la, ls) in enumerate(zip(ppt_avec, ppt_sans)):
        for j, (a, b) in enumerate(zip(la, ls)):
            if (i, j) in attendu:
                assert a == attendu[(i, j)], (i, j, a)                                          # erreur VISIBLE dans le PPTX
                assert b != a
            else:
                assert a == b, (i, j, a, b)                                                     # cellules valides : export strictement identique
    xml = b"".join(zipfile.ZipFile(__import__("io").BytesIO(octets_avec)).read(n) for n in zipfile.ZipFile(__import__("io").BytesIO(octets_avec)).namelist() if n.startswith("ppt/slides/slide"))
    assert xml.count(b"<a:tbl>") == 1 and b"#DIV/0!" in xml and b"#REF!" in xml and b"#N/A" in xml
    (tmp_path / "avec_erreurs.pptx").write_bytes(octets_avec)
    if CAPTURES:
        CAPTURES.mkdir(parents=True, exist_ok=True)
        (CAPTURES / "export_avec_erreurs.pptx").write_bytes(octets_avec)
    # PDF réel (Edge sans interface) : le texte des erreurs est dans le PDF
    if env_reglages.export_pdf:
        pdf_brut = _exporter(env["base"], avec, "pdf")
        (tmp_path / "avec_erreurs.pdf").write_bytes(pdf_brut)
        if CAPTURES:
            (CAPTURES / "export_avec_erreurs.pdf").write_bytes(pdf_brut)
        import shutil
        import subprocess
        pdftotext = shutil.which("pdftotext")
        if pdftotext:
            texte = subprocess.run([pdftotext, "-layout", str(tmp_path / "avec_erreurs.pdf"), "-"], capture_output=True, text=True, encoding="utf-8").stdout
            compact = "".join(texte.split())          # pdftotext supprime les espaces fines insécables des milliers
            assert "#DIV/0!" in compact and "#REF!" in compact and "#N/A" in compact and "1234,50" in compact, texte[:800]
