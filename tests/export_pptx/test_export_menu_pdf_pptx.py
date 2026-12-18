"""Intégration finale Phase 6 — le bouton « Exporter » propose PDF ET PowerPoint quand les deux exports sont activés,
et chacun télécharge un fichier valide de la version enregistrée. Serveur FastAPI réel, données synthétiques,
aucun DataLoader joignable. (Les cas « un seul export activé » et « aucun » restent couverts par les suites sources.)"""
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


def _serveur(tmp):
    r = Settings(data_dir=tmp, dataloader_url="http://127.0.0.1:9/api", export_pdf=True, export_pptx=True)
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


def _choisir(page, nom):
    sync_api.expect(page.locator(".dm-workspace-dialog")).to_have_count(0)
    page.locator("[data-ref=btnExport]").click()
    d = page.locator(".dm-workspace-dialog", has_text="Exporter la présentation")
    sync_api.expect(d).to_have_count(1)
    sync_api.expect(d).to_contain_text("tableaux et graphiques modifiables")
    assert "bientôt disponible" not in d.inner_text()
    d.get_by_role("button", name=nom).click()
    sync_api.expect(page.locator(".dm-workspace-dialog", has_text="Exporter la présentation")).to_have_count(0)


def test_exporter_propose_pdf_et_powerpoint(navigateur, tmp_path):
    srv, r, adresse = _serveur(tmp_path / "deux")
    p = projets.creer(r, sans_genres(fixture_projet(), "table", "chart"), "Test")
    ctx = navigateur.new_context(viewport={"width": 1600, "height": 1000}, accept_downloads=True)
    ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = ctx.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{adresse}/projets/{p['projectId']}")
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    bouton = page.locator("[data-ref=btnExport]")
    assert bouton.locator(".dm-ui-badge").count() == 0
    assert "PDF ou PowerPoint" in bouton.get_attribute("title")
    assert page.evaluate("() => [window.TRAME_EXPORT_PDF, window.TRAME_EXPORT_PPTX]") == [True, True]
    # PowerPoint : contrôle préalable puis téléchargement
    _choisir(page, "PowerPoint (.pptx)")
    d = page.locator(".dm-workspace-dialog")
    sync_api.expect(d).to_contain_text("Contrôle avant export PowerPoint", timeout=20000)
    with page.expect_download() as tele:
        page.get_by_role("button", name="Télécharger le .pptx").click()
    # Observer le toast transitoire avant lecture du fichier et parsing, comme dans test_export_interface.
    sync_api.expect(page.locator(".dm-workspace-toast, .dm-ui-toast").last).to_contain_text("PowerPoint exporté")
    prs = Presentation(io.BytesIO(open(tele.value.path(), "rb").read()))
    assert len(prs.slides) == 6
    # PDF : choix des slides masquées puis téléchargement
    _choisir(page, "PDF (.pdf)")
    d = page.locator(".dm-workspace-dialog", has_text="slide(s) masquée(s)")
    sync_api.expect(d).to_have_count(1, timeout=60000)
    with page.expect_download(timeout=180000) as tele:
        d.get_by_role("button", name="Sans les slides masquées").click()
    contenu = open(tele.value.path(), "rb").read()
    assert contenu[:5] == b"%PDF-" and tele.value.suggested_filename.endswith(".pdf")
    assert not erreurs, erreurs
    ctx.close()
    srv.should_exit = True
