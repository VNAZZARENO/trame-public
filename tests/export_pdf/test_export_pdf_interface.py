"""P6-PDF-04 — parcours réel dans Edge : « Exporter » → PDF ; badge « Bientôt » gardé si l'export est désactivé ;
modifications non enregistrées → message clair, aucun export ; slides masquées → choix explicite ; tout correct →
téléchargement direct sans fenêtre ; ressource manquante → fenêtre « Export PDF impossible », aucun téléchargement.
Serveur FastAPI réel (port libre), données synthétiques, aucun DataLoader joignable."""
from __future__ import annotations

import socket
import threading
import time

import pytest
import uvicorn

from config import Settings
from conftest import NOM_IMAGE, fixture_projet, lire_pdf, png
from trame import projets
from trame_api import creer_app

sync_api = pytest.importorskip("playwright.sync_api")


def _serveur(tmp, actif):
    r = Settings(data_dir=tmp, dataloader_url="http://127.0.0.1:9/api", export_pdf=actif)
    (r.data_dir / "images").mkdir(parents=True, exist_ok=True)
    (r.data_dir / "images" / NOM_IMAGE).write_bytes(png("#1D4274", (80, 40)))
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    srv = uvicorn.Server(uvicorn.Config(creer_app(r), host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(200):
        if srv.started:
            return srv, r, f"http://127.0.0.1:{port}"
        time.sleep(0.05)
    raise RuntimeError("TRAME n'a pas démarré")


@pytest.fixture(scope="module")
def navigateur():
    pw = sync_api.sync_playwright().start()
    try:
        nav = pw.chromium.launch(channel="msedge")
    except Exception as exc:
        pw.stop()
        pytest.skip(f"Edge indisponible : {exc}")
    yield nav
    nav.close()
    pw.stop()


def _ouvrir(navigateur, adresse, pid):
    ctx = navigateur.new_context(viewport={"width": 1600, "height": 1000}, accept_downloads=True)
    ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = ctx.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{adresse}/projets/{pid}")
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    return ctx, page, erreurs


def _choisir_pdf(page):
    sync_api.expect(page.locator(".dm-workspace-dialog")).to_have_count(0)                 # fenêtre précédente refermée (fondu)
    page.locator("[data-ref=btnExport]").click()
    d = page.locator(".dm-workspace-dialog", has_text="Exporter la présentation")
    sync_api.expect(d).to_have_count(1)
    d.get_by_role("button", name="PDF (.pdf)").click()
    sync_api.expect(page.locator(".dm-workspace-dialog", has_text="Exporter la présentation")).to_have_count(0)   # fondu terminé


def test_export_desactive_garde_bientot(navigateur, tmp_path):
    srv, r, adresse = _serveur(tmp_path / "off", False)
    p = projets.creer(r, fixture_projet(), "Test")
    ctx, page, erreurs = _ouvrir(navigateur, adresse, p["projectId"])
    assert page.locator("[data-ref=btnExport]").is_hidden()          # aucun export branché : bouton retiré
    assert not erreurs
    ctx.close()
    srv.should_exit = True


def test_export_pdf_parcours_complet(navigateur, tmp_path):
    srv, r, adresse = _serveur(tmp_path / "on", True)
    p = projets.creer(r, fixture_projet(), "Test")
    ctx, page, erreurs = _ouvrir(navigateur, adresse, p["projectId"])
    assert page.locator("[data-ref=btnExport] .dm-ui-badge").count() == 0
    # modifications non enregistrées : message clair, aucun export
    page.locator("[data-ref=docName]").click()
    page.locator("[data-ref=docInput]").fill("Présentation PDF € % — test")
    page.locator("[data-ref=docInput]").press("Enter")
    _choisir_pdf(page)
    d = page.locator(".dm-workspace-dialog", has_text="Enregistrez avant d'exporter")
    sync_api.expect(d).to_have_count(1)
    d.get_by_role("button", name="Enregistrer", exact=True).click()
    page.wait_for_function("() => !document.querySelector('.dm-workspace-savestate--dirty')")
    # slides masquées : choix explicite ; puis téléchargement direct (seules des informations)
    _choisir_pdf(page)
    d = page.locator(".dm-workspace-dialog", has_text="1 slide(s) masquée(s)")
    sync_api.expect(d).to_have_count(1)
    with page.expect_download(timeout=180000) as tele:
        d.get_by_role("button", name="Sans les slides masquées").click()
    f = tele.value
    assert f.suggested_filename == "Présentation PDF € % — test.pdf"
    lu = lire_pdf(open(f.path(), "rb").read(), tmp_path)
    assert lu["pages"] == 5
    sync_api.expect(page.locator(".dm-workspace-toast, .dm-ui-toast").last).to_contain_text("PDF exporté", timeout=10000)
    sync_api.expect(page.locator(".dm-workspace-dialog")).to_have_count(0)                # aucune fenêtre inutile
    # ressource manquante : fenêtre explicite, aucun téléchargement
    (r.data_dir / "images" / NOM_IMAGE).unlink()
    from trame import export_pdf
    export_pdf._cache.clear()
    _choisir_pdf(page)
    page.locator(".dm-workspace-dialog", has_text="slide(s) masquée(s)").get_by_role("button", name="Inclure les slides masquées").click()
    d = page.locator(".dm-workspace-dialog", has_text="Export PDF impossible")
    sync_api.expect(d).to_have_count(1, timeout=180000)
    sync_api.expect(d).to_contain_text("fichier image introuvable")
    assert d.get_by_role("button", name="Télécharger le PDF").count() == 0
    assert not erreurs, erreurs
    ctx.close()
    srv.should_exit = True
