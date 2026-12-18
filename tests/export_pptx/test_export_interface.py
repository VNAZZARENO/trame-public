"""P6-24 (E3, E6) — parcours réel dans Edge : bouton « Exporter » (sans « Bientôt » seulement si l'export est activé),
modifications non enregistrées → message clair et aucun export, contrôle préalable dans TRAME, téléchargement d'un
.pptx valide de la version enregistrée. Serveur FastAPI réel, données synthétiques, aucun DataLoader joignable."""
from __future__ import annotations

import io
import socket
import threading
import time

import pytest
import uvicorn
from pptx import Presentation

from config import Settings
from conftest import NOM_IMAGE, fixture_projet, png, sans_genres
from trame import projets
from trame_api import creer_app

sync_api = pytest.importorskip("playwright.sync_api")


def _port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _serveur(tmp, actif: bool):
    r = Settings(data_dir=tmp, dataloader_url="http://127.0.0.1:9/api", export_pptx=actif)
    (r.data_dir / "images").mkdir(parents=True, exist_ok=True)
    (r.data_dir / "images" / NOM_IMAGE).write_bytes(png("#1D4274", (80, 40)))
    port = _port()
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


def test_export_desactive_garde_bientot(navigateur, tmp_path):
    srv, r, adresse = _serveur(tmp_path / "off", False)
    p = projets.creer(r, sans_genres(fixture_projet(), "table", "chart"), "Test")
    ctx, page, erreurs = _ouvrir(navigateur, adresse, p["projectId"])
    assert page.locator("[data-ref=btnExport]").is_hidden()          # aucun export branché : bouton retiré
    assert not erreurs
    ctx.close()
    srv.should_exit = True


def test_export_version_enregistree_controle_et_telechargement(navigateur, tmp_path):
    srv, r, adresse = _serveur(tmp_path / "on", True)
    p = projets.creer(r, sans_genres(fixture_projet(), "table", "chart"), "Test")
    ctx, page, erreurs = _ouvrir(navigateur, adresse, p["projectId"])
    bouton = page.locator("[data-ref=btnExport]")
    assert bouton.locator(".dm-ui-badge").count() == 0 and "version enregistrée" in bouton.get_attribute("title")
    # modification non enregistrée : message clair, aucun export
    page.locator("[data-ref=docName]").click()
    page.locator("[data-ref=docInput]").fill("Export P6-24 modifié")
    page.locator("[data-ref=docInput]").press("Enter")
    bouton.click()
    dialogue = page.locator(".dm-workspace-dialog")
    sync_api.expect(dialogue).to_contain_text("Enregistrez avant d'exporter")
    sync_api.expect(dialogue).to_contain_text("uniquement sur la version enregistrée")
    dialogue.get_by_role("button", name="Enregistrer", exact=True).click()
    sync_api.expect(page.locator(".dm-workspace-dialog")).to_have_count(0)
    page.wait_for_function("() => !document.querySelector('.dm-workspace-savestate--dirty')")
    # contrôle préalable dans TRAME, puis téléchargement
    bouton.click()
    dialogue = page.locator(".dm-workspace-dialog")
    sync_api.expect(dialogue).to_contain_text("Contrôle avant export PowerPoint", timeout=20000)
    for texte in ("Nouveau PowerPoint.", "6 slide(s)", "exporté(s) en objets PowerPoint natifs modifiables", "Automatisations :",
                  "Information — Slide masquée"):
        sync_api.expect(dialogue).to_contain_text(texte)
    with page.expect_download() as tele:
        page.get_by_role("button", name="Télécharger le .pptx").click()
    fichier = tele.value
    # Le toast est transitoire : l'observer avant la lecture disque et l'analyse OOXML,
    # qui peuvent dépasser sa durée d'affichage sur un poste chargé.
    sync_api.expect(page.locator(".dm-workspace-toast, .dm-ui-toast").last).to_contain_text("PowerPoint exporté")
    assert fichier.suggested_filename == "Export P6-24 modifié.pptx"
    prs = Presentation(io.BytesIO(open(fichier.path(), "rb").read()))
    assert len(prs.slides) == 6
    assert not erreurs, erreurs
    ctx.close()
    srv.should_exit = True
