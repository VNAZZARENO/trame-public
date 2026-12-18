"""07/12/2026 : à la connexion, tant que le nom n'est pas confirmé dans ce navigateur (localStorage
'trame-nom-confirme'), une modale obligatoire le demande : ni « Annuler », ni croix, ni Échap, nom vide refusé ;
le nom déjà connu est prérempli. Un navigateur piloté (navigator.webdriver) n'est jamais interrompu.
Navigateur du conftest (Edge, Chrome sous Linux)."""
import threading
import time

import pytest

pytest.importorskip("playwright.sync_api")
import uvicorn  # noqa: E402

import trame_api  # noqa: E402
from config import Settings  # noqa: E402

HUMAIN = "Object.defineProperty(Navigator.prototype, 'webdriver', {get: () => false});"
VISIBLE = ".modal-overlay:not([hidden])"
MODALE = ".modal-overlay:not([hidden]) .modal[role=dialog]"
CONFIRME = "localStorage.setItem('trame-nom-confirme', JSON.stringify('2026-12-07'))"


def port_libre() -> int:
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def nom(valeur):
    return f"localStorage.setItem('trame-nom', JSON.stringify({valeur!r}))"


@pytest.fixture(scope="module")
def trame_url(tmp_path_factory):
    port = port_libre()
    r = Settings(data_dir=tmp_path_factory.mktemp("trame") / "data", port=port,
                 dataloader_url="http://127.0.0.1:9/api", excel_racines={})
    r.data_dir.mkdir(parents=True)
    serveur = uvicorn.Server(uvicorn.Config(trame_api.creer_app(r), host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=serveur.run, daemon=True).start()
    while not serveur.started:
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    serveur.should_exit = True


def ouvrir(navigateur, trame_url, *scripts):
    ctx = navigateur.new_context(viewport={"width": 1280, "height": 800})
    for s in scripts:
        ctx.add_init_script(s)
    page = ctx.new_page()
    page.goto(trame_url + "/", wait_until="load")
    return ctx, page


def sans_modale(page):
    page.wait_for_timeout(400)
    return page.locator(VISIBLE).count() == 0


def test_premiere_visite_nom_obligatoire_puis_garde(navigateur, trame_url):
    ctx, page = ouvrir(navigateur, trame_url, HUMAIN)
    page.wait_for_selector(MODALE + ":has-text('Votre nom')")
    assert page.locator(MODALE + " [data-annuler]").count() == 0
    assert page.locator(MODALE + " .modal-close").count() == 0
    # Échap, clic sur le fond et nom vide ne ferment pas
    page.keyboard.press("Escape")
    page.mouse.click(5, 5)
    page.click(MODALE + " [data-valider]")
    page.wait_for_selector(".qui-erreur:not([hidden])")
    assert page.locator(VISIBLE).count() == 1
    page.fill(MODALE + " input.champ-nom", "  Prénom   Nom ")
    page.press(MODALE + " input.champ-nom", "Enter")
    page.wait_for_selector(VISIBLE, state="detached")
    assert page.evaluate("JSON.parse(localStorage.getItem('trame-nom'))") == "Prénom Nom"
    assert page.evaluate("JSON.parse(localStorage.getItem('trame-nom-confirme'))") == "2026-12-07"
    assert page.locator("#qui .nav-label").inner_text() == "Prénom Nom"
    page.reload(wait_until="load")
    assert sans_modale(page)
    ctx.close()


def test_nom_existant_non_confirme_est_redemande_prerempli(navigateur, trame_url):
    ctx, page = ouvrir(navigateur, trame_url, HUMAIN, nom("Ancien Nom"))
    page.wait_for_selector(MODALE + ":has-text('Confirmez votre nom')")
    assert page.input_value(MODALE + " input.champ-nom") == "Ancien Nom"
    page.click(MODALE + " [data-valider]")
    page.wait_for_selector(VISIBLE, state="detached")
    assert page.evaluate("JSON.parse(localStorage.getItem('trame-nom-confirme'))") == "2026-12-07"
    page.reload(wait_until="load")
    assert sans_modale(page)
    # le lien du pied de barre latérale garde la modale simple (annulable)
    page.click("#qui")
    page.wait_for_selector(MODALE + ":has-text('Votre nom') [data-annuler]")
    ctx.close()


def test_nom_confirme_ou_navigateur_pilote_sans_modale(navigateur, trame_url):
    for scripts in ((HUMAIN, nom("Test"), CONFIRME), (), (nom("Test"),)):
        ctx, page = ouvrir(navigateur, trame_url, *scripts)
        assert sans_modale(page), scripts
        ctx.close()
