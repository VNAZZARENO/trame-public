"""Patch « Exporter » (accueil et Workspace) : PDF actif (export_pdf=True), PowerPoint « Bientôt disponible » et
inactif (export_pptx=False), route PPTX toujours protégée côté serveur. Présentation synthétique : une seule slide
contenant un tableau. Serveur FastAPI réel, Edge, aucun DataLoader joignable ; le PDF est relu par Poppler."""
from __future__ import annotations

import socket
import threading
import time

import httpx
import pytest
import uvicorn

from config import Settings
from conftest import NOM_IMAGE, fixture_projet, lire_pdf, png
from trame import projets
from trame_api import creer_app

sync_api = pytest.importorskip("playwright.sync_api")


def _port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _serveur(tmp):
    r = Settings(data_dir=tmp, dataloader_url="http://127.0.0.1:9/api", export_pdf=True, export_pptx=False)
    (r.data_dir / "images").mkdir(parents=True, exist_ok=True)
    (r.data_dir / "images" / NOM_IMAGE).write_bytes(png())
    port = _port()
    srv = uvicorn.Server(uvicorn.Config(creer_app(r), host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(200):
        if srv.started:
            return srv, r, f"http://127.0.0.1:{port}"
        time.sleep(0.05)
    raise RuntimeError("TRAME n'a pas démarré")


def _une_slide_tableau() -> dict:
    p = fixture_projet()
    slide = next(s for s in p["slides"] if any(e["kind"] == "table" for e in s["elements"]))
    slide["elements"] = [next(e for e in slide["elements"] if e["kind"] == "table")]
    slide.pop("hidden", None)
    p["slides"] = [slide]
    p.pop("sections", None)
    return p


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


@pytest.fixture
def banc(navigateur, tmp_path):
    from trame import export_pdf
    export_pdf._cache.clear()
    srv, r, adresse = _serveur(tmp_path / "donnees")
    p = projets.creer(r, _une_slide_tableau(), "Test")
    assert not projets.erreurs(projets.lire(r, p["projectId"]))
    ctx = navigateur.new_context(viewport={"width": 1600, "height": 1000}, accept_downloads=True)
    ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = ctx.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    yield page, p, adresse, erreurs
    ctx.close()
    srv.should_exit = True


def _verifier_pdf(telechargement, nom, tmp_path):
    assert telechargement.suggested_filename == f"{nom}.pdf"
    lu = lire_pdf(open(telechargement.path(), "rb").read(), tmp_path)
    assert lu["pages"] == 1                                              # une slide → une page
    for texte in ("Fonds", "Encours", "ZZ Actions", "ZZ Cr"):            # le tableau et ses valeurs sont dans le PDF
        assert texte in lu["texte"], (texte, lu["texte"][:400])


def test_accueil_exporter_pdf_actif_pptx_bientot(banc, tmp_path):
    page, p, adresse, erreurs = banc
    page.goto(f"{adresse}/")
    ligne = page.locator(f"#recentes [data-id='{p['projectId']}']")
    ligne.wait_for()
    assert ligne.get_by_text("Télécharger PPTX", exact=True).count() == 0      # remplacé par « Exporter »
    ligne.get_by_text("Exporter", exact=True).click()
    fenetre = page.locator("#modale-export")
    sync_api.expect(fenetre).to_be_visible()
    pdf, pptx = fenetre.locator("[data-export-pdf]"), fenetre.locator("[data-export-pptx]")
    assert pdf.is_enabled() and pdf.inner_text() == "PDF (.pdf)"
    assert pptx.is_hidden()                                              # export PowerPoint coupé : bouton masqué
    with page.expect_download(timeout=180000) as tele:
        pdf.click()
    _verifier_pdf(tele.value, p["name"], tmp_path)
    sync_api.expect(fenetre).to_be_hidden()
    sync_api.expect(page.locator("#toast")).to_contain_text("PDF exporté")
    assert not erreurs, erreurs


def test_workspace_exporter_pdf_actif_pptx_bientot(banc, tmp_path):
    page, p, adresse, erreurs = banc
    page.goto(f"{adresse}/projets/{p['projectId']}")
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    bouton = page.locator("[data-ref=btnExport]")
    assert bouton.locator(".dm-ui-badge").count() == 0 and bouton.get_attribute("title").endswith("(PDF)")
    assert page.evaluate("() => [window.TRAME_EXPORT_PDF, window.TRAME_EXPORT_PPTX]") == [True, False]
    bouton.click()
    d = page.locator(".dm-workspace-dialog", has_text="Exporter la présentation")
    sync_api.expect(d).to_have_count(1)
    assert d.get_by_role("button", name="PowerPoint (.pptx)").count() == 0   # export PowerPoint coupé : aucun bouton
    with page.expect_download(timeout=180000) as tele:
        d.get_by_role("button", name="PDF (.pdf)").click()
    _verifier_pdf(tele.value, p["name"], tmp_path)
    sync_api.expect(page.locator(".dm-workspace-toast, .dm-ui-toast").last).to_contain_text("PDF exporté", timeout=10000)
    assert not erreurs, erreurs


def test_routes_pptx_toujours_protegees(banc):
    _, p, adresse, _ = banc
    rev = {"revision": (projets_lus := httpx.get(f"{adresse}/api/projets/{p['projectId']}").json())["trame"]["revision"]}
    assert projets_lus["projectId"] == p["projectId"]
    for route in ("export/rapport", "export.pptx"):
        r = httpx.post(f"{adresse}/api/projets/{p['projectId']}/{route}", json=rev, timeout=30)
        assert r.status_code == 503 and "PowerPoint" in r.json()["detail"]
    r = httpx.post(f"{adresse}/api/projets/{p['projectId']}/export-pdf/controle", json={**rev, "masquees": "exclure"}, timeout=180)
    assert r.status_code == 200 and r.json()["exportable"] is True and r.json()["pages"] == 1
