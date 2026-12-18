"""Banc de test du contrat poc-2 (étape 3) : contrats.js chargé seul dans une page vierge, ou Workspace monté
sans serveur Trame. Playwright + Edge SANS fenêtre (headless) ; fichiers du dépôt servis par un serveur HTTP local.
Fixtures communes : tests/contrat_poc2/fixtures/ (copie identique de C:\\dev\\TRAME-poc2-contract\\fixtures\\).
Données 100 % synthétiques ; les projets réels ne sont lus que si TRAME_PROJETS_REELS désigne un dossier de COPIES.
À lancer dans SA PROPRE commande pytest (pytest tests/contrat_poc2) : deux bancs Playwright synchrones
(celui-ci et tests/atelier/conftest.py) ne peuvent pas démarrer dans le même processus.
"""
from __future__ import annotations

import functools
import json
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sync_api = pytest.importorskip("playwright.sync_api")

RACINE = Path(__file__).resolve().parents[2]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def fixture(nom):
    return json.loads((FIXTURES / nom).read_text(encoding="utf-8"))


class _Silencieux(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


class ServeurLocal(ThreadingHTTPServer):
    request_queue_size = 128   # file par défaut trop courte sous Windows (cf. tests/atelier/conftest.py)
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
        nav = pw.chromium.launch(channel="msedge", headless=True)
    except Exception as exc:
        pw.stop()
        pytest.skip(f"Edge indisponible pour Playwright : {exc}")
    yield nav
    nav.close()
    pw.stop()


@pytest.fixture(scope="module")
def contrat(navigateur, adresse):
    """Page vierge avec contrats.js seul ; échoue si elle lève une erreur JS."""
    contexte = navigateur.new_context()
    contexte.add_init_script("window.TRAME_LEGACY_REPORTING_CLOCK = true")   # P10-26 : anciennes suites de calcul pur (date de reporting = aujourd'hui)
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{adresse}/tests/contrat_poc2/page_contrat.html")
    page.wait_for_function("() => window.DeckMaker && window.DeckMaker.utils")
    yield page
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


@pytest.fixture
def workspace(navigateur, adresse):
    """workspace(projet) -> page avec le Workspace monté sur ce projet (aucun serveur, aucun enregistrement)."""
    contextes, erreurs = [], []

    def _monter(projet, largeur=1440, hauteur=900, serveur=False):
        contexte = navigateur.new_context(viewport={"width": largeur, "height": hauteur})
        page = contexte.new_page()
        page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.goto(f"{adresse}/tests/contrat_poc2/page_workspace.html")
        page.wait_for_function("() => window.DeckMaker && window.DeckMaker.workspace && window.monter")
        page.evaluate("a => monter(a[0], a[1])", [projet, serveur])
        contextes.append(contexte)
        return page

    yield _monter
    for c in contextes:
        c.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"
