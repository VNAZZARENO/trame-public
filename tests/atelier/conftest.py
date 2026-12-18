"""Banc de test navigateur du catalogue (TASK 06) : Playwright + Edge, données synthétiques.

Les fichiers du dépôt sont servis par un petit serveur HTTP local (le Worker des regex ne
démarre pas depuis file://). Sans Playwright ou sans Edge, ces tests sont ignorés.
"""
from __future__ import annotations

import functools
import threading
from datetime import datetime, timedelta
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

RACINE = Path(__file__).resolve().parents[2]
_DEPART = datetime(2026, 1, 15, 9, 0)


class _Silencieux(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


class ServeurLocal(ThreadingHTTPServer):
    # file d'attente par défaut (5) trop courte sous Windows quand la page charge ses fichiers d'un coup :
    # des connexions étaient refusées (ERR_CONNECTION_REFUSED), d'où un test instable
    request_queue_size = 128
    daemon_threads = True


@pytest.fixture(scope="session")
def adresse():
    serveur = ServeurLocal(("127.0.0.1", 0), functools.partial(_Silencieux, directory=str(RACINE)))
    threading.Thread(target=serveur.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{serveur.server_address[1]}"
    serveur.shutdown()


@pytest.fixture(scope="session")
def navigateur():
    pw = sync_api.sync_playwright().start()
    try:
        nav = pw.chromium.launch(channel="msedge")
    except Exception as exc:   # Edge absent : on ne casse pas la suite du tuteur
        pw.stop()
        pytest.skip(f"Edge indisponible pour Playwright : {exc}")
    yield nav
    nav.close()
    pw.stop()


@pytest.fixture
def ouvrir(navigateur, adresse):
    """ouvrir(horloge=False) -> page du banc de test ; échoue si la page lève une erreur JS."""
    pages, erreurs = [], []

    def _ouvrir(horloge: bool = False, largeur: int = 1440, hauteur: int = 900):
        contexte = navigateur.new_context(viewport={"width": largeur, "height": hauteur})
        page = contexte.new_page()
        page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.on("console", lambda m: erreurs.append(m.text) if m.type == "error" else None)
        if horloge:   # horloge figée : seul page.clock.run_for() fait avancer les minuteurs
            page.clock.install(time=_DEPART)
        page.goto(f"{adresse}/tests/atelier/fixtures/catalogue.html")
        if horloge:
            page.clock.pause_at(_DEPART + timedelta(minutes=5))
        pages.append(contexte)
        return page

    yield _ouvrir
    for contexte in pages:
        contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"
