"""P12-06 : le formulaire relit le classeur au moment de lier, même si le chemin n'a pas changé.

Le classeur est synthétique. On l'inspecte, on le réécrit (Ctrl+S simulé), puis on importe
le nouvel objet sans retoucher le chemin : V232 gardait l'ancienne inspection et disait
« introuvable ». TRAME ne modifie pas le fichier.
"""
import hashlib
import json
import os
import sys
import threading
import time
import tempfile
from pathlib import Path

import pytest
import uvicorn

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import excel_synthetique as X  # noqa: E402
import test_phase5_sidebar_donnees as t5  # noqa: E402
from conftest import ServeurLocal, navigateur  # noqa: E402, F401
from config import Settings  # noqa: E402
from trame_api import creer_app  # noqa: E402

VERROU = Path(os.environ.get("TRAME_VERROU_NAVIGATEUR", str(Path(tempfile.gettempdir()) / "TRAME-campagne-navigateur.lock")))
CREER = """async () => (await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'P12-06 (fictif)', auteur: 'Test'})})).json()).projectId"""


def _classeur(chemin, nom):
    X.ecrire_classeur(chemin, [{"name": "FEUILLET", "cells": {
        "A1": ("s", "Lib"), "B1": ("s", "Val"), "A2": ("s", "A"), "B2": ("n", 1), "A3": ("s", "B"), "B3": ("n", 2),
    }, "tables": [{"name": nom, "ref": "A1:B3", "columns": [(1, "Lib"), (2, "Val")]}]}])


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    debut = time.time()
    proprietaire = f"p12-06 | pid {os.getpid()} | {time.strftime('%H:%M:%S')}"
    delegue = False
    parent = os.environ.get("TRAME_VERROU_NAVIGATEUR_PID")
    if parent == str(os.getppid()):
        try:
            delegue = str(json.loads(VERROU.read_text(encoding="utf-8")).get("pid")) == parent
        except (OSError, ValueError):
            pass
    while not delegue:
        try:
            fd = os.open(str(VERROU), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            os.write(fd, proprietaire.encode("utf-8"))
            os.close(fd)
            break
        except FileExistsError:
            if time.time() - debut > 120:
                pytest.skip("verrou navigateur occupé par une autre campagne")
            time.sleep(5)
    faux = ServeurLocal(("127.0.0.1", 0), t5._FauxDataLoader)
    threading.Thread(target=faux.serve_forever, daemon=True).start()
    racine = tmp_path_factory.mktemp("excel")
    reglages = Settings(data_dir=tmp_path_factory.mktemp("data"), dataloader_url=f"http://127.0.0.1:{faux.server_address[1]}/api")
    reglages.excel_racines = {"Recette": str(racine)}
    srv = uvicorn.Server(uvicorn.Config(creer_app(reglages), host="127.0.0.1", port=0, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    while not srv.started:
        time.sleep(0.05)
    try:
        yield {"base": f"http://127.0.0.1:{srv.servers[0].sockets[0].getsockname()[1]}", "racine": racine}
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
    ctx = navigateur.new_context(viewport={"width": 1400, "height": 900})
    ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    p = ctx.new_page()
    erreurs = []
    p.on("pageerror", lambda e: erreurs.append(str(e)))
    yield p
    ctx.close()
    assert not erreurs, erreurs


def test_import_apres_enregistrement_sans_changer_le_chemin(page, env):
    chemin = env["racine"] / "synthese.xlsx"
    _classeur(chemin, "ANCIEN")
    page.goto(f"{env['base']}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER)
    page.goto(f"{env['base']}/projets/{pid}")
    page.wait_for_selector(".dm-workspace-slide")
    page.locator("button.dm-xl-ribbon-btn").click()
    page.wait_for_selector(".dm-xl-page")
    page.locator("[data-act=import]").click()
    win = page.locator(".dm-xl-window")
    win.locator("input[name=name]").fill("Apres enregistrement")
    champ = win.locator("input[name=file]")
    champ.fill(r"Recette\synthese.xlsx")
    champ.dispatch_event("change")
    page.wait_for_function("() => [...document.querySelectorAll('#dm-xl-sheets option')].some(o => o.value === 'FEUILLET')", timeout=15000)
    feuille = win.locator("input[name=sheet]")
    feuille.fill("FEUILLET")
    feuille.dispatch_event("input")
    page.wait_for_function("() => [...document.querySelectorAll('#dm-xl-objects option')].some(o => o.value === 'ANCIEN')")
    # Le classeur est réécrit pendant que le formulaire est ouvert : V232 ne relisait pas.
    _classeur(chemin, "NOUVEAU")
    empreinte = hashlib.sha256(chemin.read_bytes()).hexdigest()
    win.locator("input[name=object]").fill("NOUVEAU")
    win.locator("button[type=submit]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    assert hashlib.sha256(chemin.read_bytes()).hexdigest() == empreinte
    page.locator(".dm-xl-close").click()
    projet = t5.enregistrer_et_lire(page, pid)
    lien = next(e["excelLink"] for e in projet["slides"][0]["elements"] if e.get("excelLink"))
    assert lien["source"]["objectName"] == "NOUVEAU"
    # Objet supprimé dans le fichier : l'actualisation échoue explicitement, les données TRAME restent.
    _classeur(chemin, "AUTRE")
    page.locator("button.dm-xl-ribbon-btn").click()
    page.wait_for_selector(".dm-xl-page")
    page.locator("[data-act=refresh]").click()
    page.wait_for_selector(".dm-xl-diff")
    page.wait_for_function("() => (document.querySelector('.dm-xl-diff') || {}).innerText && /introuvable/i.test(document.querySelector('.dm-xl-diff').innerText)")
    assert page.locator("[data-validate]").is_disabled()
    page.locator(".dm-xl-window [data-cancel]").click()
    page.locator(".dm-xl-close").click()
    encore = t5.enregistrer_et_lire(page, pid)
    lien2 = next(e["excelLink"] for e in encore["slides"][0]["elements"] if e.get("excelLink"))
    assert lien2["source"]["objectName"] == "NOUVEAU"
    assert encore["slides"][0]["elements"][0]["content"]["rows"]
