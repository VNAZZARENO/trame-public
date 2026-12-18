"""P12-21 — barre de chargement du menu Performances. Données synthétiques, aucun calcul modifié.

La lecture des points est retenue par le navigateur : la barre suit cette attente réelle.
Le verrou partagé C:\\dev\\TRAME-campagne-navigateur.lock est pris ici, ou déjà tenu par le parent.
"""
import json
import os
import re
import time
from pathlib import Path

import psutil
import pytest
from playwright.sync_api import expect

from test_phase5_sidebar_donnees import (  # noqa: F401
    trame, ouvrir, enregistrer_et_lire, tableau)
from test_p10_26_sidebar_dates import horloge, lier_niveau, valider, ouvrir_sidebar_clic_droit

VERROU = Path(r"C:\dev\TRAME-campagne-navigateur.lock")
PREUVES = Path(os.environ.get("P12_21_PREUVES", str(Path(__file__).resolve().parents[2] / "docs" / "verification" / "p12-21")))
NOTE = "Performance relative = fin / début − 1. Variation absolue et points de base : non appliquées."
JOURNAL = {}


def _attendre_ressources():
    debut = time.time()
    proprietaire = f"p12-21 | pid {os.getpid()} | {time.strftime('%H:%M:%S')}"
    parent = os.environ.get("TRAME_VERROU_NAVIGATEUR_PID")
    if parent and parent == str(os.getppid()) and VERROU.exists() and parent in VERROU.read_text(encoding="utf-8"):
        JOURNAL["verrou"] = "delegue"
        JOURNAL["ram_pct"] = psutil.virtual_memory().percent
        return None
    while True:
        ram = psutil.virtual_memory().percent
        if ram <= 80:
            try:
                fd = os.open(str(VERROU), os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, proprietaire.encode("utf-8"))
                os.close(fd)
                JOURNAL["verrou"] = proprietaire
                JOURNAL["ram_pct"] = ram
                return proprietaire
            except FileExistsError:
                if VERROU.exists() and time.time() - VERROU.stat().st_mtime > 7200:
                    raise RuntimeError("verrou navigateur orphelin (> 2 h)")
        if time.time() - debut > 7200:
            raise TimeoutError("RAM ou verrou navigateur indisponible depuis plus de deux heures")
        print(f"P12-21 attente ressources ram={ram}", flush=True)
        time.sleep(120)


@pytest.fixture(scope="module", autouse=True)
def _verrou_navigateur():
    proprietaire = _attendre_ressources()
    yield
    if proprietaire:
        try:
            if VERROU.exists() and VERROU.read_text(encoding="utf-8") == proprietaire:
                VERROU.unlink()
        except OSError:
            pass


def _menu(page):
    return page.locator(".dm-workspace-menu:not(.dm-anim-sortie)")


def _selection(page, element_id):
    page.keyboard.press("Escape")
    page.locator("[data-dm-element-id='%s'] td[data-dm-row='r1'][data-dm-col='c1']" % element_id).click()
    page.locator("[data-dm-element-id='%s'] td[data-dm-row='r2'][data-dm-col='c1']" % element_id).click(modifiers=["Shift"])


def _preparer(page, element_id):
    horloge(page)
    ouvrir_sidebar_clic_droit(page, element_id)
    lier_niveau(page, "L1C1", "ZZF01 XX")
    valider(page)
    lier_niveau(page, "L2C1", "ZZF02 XX")
    valider(page)
    _selection(page, element_id)


def _choisir(page, periode="5J"):
    page.locator(".dm-workspace-perf__caret").click()
    expect(_menu(page).locator(".dm-perf-panel")).to_be_visible()
    _menu(page).locator(".dm-perf-chip", has_text=re.compile(r"^Performances$")).click()
    _menu(page).locator(".dm-perf-chip", has_text=re.compile("^" + periode + "$")).click()


def _tenir(page):
    tenus = []

    def retenir(route):
        if "/donnees/points" in route.request.url:
            tenus.append(route)
            return
        route.continue_()

    page.route("**/donnees/points**", retenir)
    return tenus


def _lacher(page, tenus, echec=False):
    for route in list(tenus):
        if echec:
            route.abort()
        else:
            route.continue_()
    page.unroute("**/donnees/points**")
    tenus.clear()


def _fige(doc):
    """Le Ctrl+S avance la révision même si les liaisons n'ont pas changé."""
    doc = json.loads(json.dumps(doc))
    doc.pop("updatedAt", None)
    if isinstance(doc.get("trame"), dict):
        doc["trame"].pop("revision", None)
    return doc


def _shot(page, nom):
    PREUVES.mkdir(parents=True, exist_ok=True)
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").screenshot(path=str(PREUVES / nom))


def test_chargement_perf_lent_erreur_contexte_annulation_themes(ouvrir):
    page, projet, ids = ouvrir([{"nom": "Indices", "lignes": 4, "colonnes": 3}], reporting="1999-01-01")
    _preparer(page, ids[0])
    avant = enregistrer_et_lire(page, projet)
    _selection(page, ids[0])

    tenus = _tenir(page)
    _choisir(page)
    expect(_menu(page).locator(".dm-perf-panel > .dm-perf-note")).to_have_text(NOTE)
    t0 = time.perf_counter()
    _menu(page).locator(".dm-perf-go").click()
    expect(_menu(page).locator(".dm-perf-loading")).to_be_visible()
    JOURNAL["delai_affichage_ms"] = round((time.perf_counter() - t0) * 1000, 1)
    expect(_menu(page).locator(".dm-perf-loading")).to_contain_text("Calcul des performances en cours...")
    expect(_menu(page).locator(".dm-perf-panel > .dm-perf-note")).to_have_count(0)
    barre = _menu(page).locator(".dm-perf-loading [role=progressbar]")
    expect(barre).to_have_attribute("aria-label", "Calcul des performances en cours")
    assert barre.get_attribute("aria-valuenow") is None
    expect(_menu(page).locator(".dm-perf-go")).to_be_disabled()
    _shot(page, "chargement-clair.png")
    page.evaluate("document.documentElement.setAttribute('data-theme','dark')")
    _shot(page, "chargement-sombre.png")
    page.evaluate("document.documentElement.setAttribute('data-theme','light')")
    time.sleep(1.2)
    expect(_menu(page).locator(".dm-perf-loading")).to_be_visible()
    n = len(tenus)
    assert n >= 1
    _menu(page).locator(".dm-perf-go").click(force=True)
    page.wait_for_timeout(250)
    assert len(tenus) == n
    JOURNAL["lectures_retenues"] = n
    _lacher(page, tenus, echec=True)
    expect(page.locator(".dm-workspace-toast--error").last).to_contain_text("rien n’a été modifié")
    expect(_menu(page).locator(".dm-perf-loading")).to_have_count(0)
    expect(_menu(page).locator(".dm-perf-panel > .dm-perf-note")).to_have_text(NOTE)
    expect(_menu(page).locator(".dm-perf-go")).to_be_enabled()
    assert _fige(enregistrer_et_lire(page, projet)) == _fige(avant)
    _selection(page, ids[0])

    tenus = _tenir(page)
    _choisir(page)
    _menu(page).locator(".dm-perf-go").click()
    expect(_menu(page).locator(".dm-perf-loading")).to_be_visible()
    page.locator("[data-dm-element-id='%s'] td[data-dm-row='r3'][data-dm-col='c1']" % ids[0]).click()
    expect(page.locator(".dm-workspace-menu:not(.dm-anim-sortie)")).to_have_count(0)
    _lacher(page, tenus)
    expect(page.locator(".dm-workspace-toast", has_text="Calcul annulé")).to_be_visible()
    expect(page.locator(".dm-perf-loading")).to_have_count(0)
    assert _fige(enregistrer_et_lire(page, projet)) == _fige(avant)
    _selection(page, ids[0])
    tenus = _tenir(page)
    _choisir(page)
    _menu(page).locator(".dm-perf-go").click()
    expect(_menu(page).locator(".dm-perf-loading")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator(".dm-workspace-menu:not(.dm-anim-sortie)")).to_have_count(0)
    expect(page.locator(".dm-workspace-perf__main")).to_be_disabled()
    _lacher(page, tenus)
    expect(page.locator(".dm-workspace-toast").last).to_contain_text("rien n’a été modifié")
    expect(page.locator(".dm-perf-loading")).to_have_count(0)
    expect(page.locator(".dm-workspace-perf.is-on")).to_have_count(0)
    assert _fige(enregistrer_et_lire(page, projet)) == _fige(avant)
    _selection(page, ids[0])
    page.locator(".dm-workspace-perf__caret").click()
    expect(_menu(page).locator(".dm-perf-panel > .dm-perf-note")).to_have_text(NOTE)
    expect(_menu(page).locator(".dm-perf-go")).to_be_enabled()
    _shot(page, "menu-restaure-clair.png")
    PREUVES.mkdir(parents=True, exist_ok=True)
    (PREUVES / "journal.json").write_text(json.dumps(JOURNAL, ensure_ascii=False, indent=2), encoding="utf-8")


def test_echap_seul_pendant_lecture_retenue(ouvrir):
    """Échap seul, sans clic sur Perf : après la réponse, aucune écriture."""
    page, projet, ids = ouvrir([{"nom": "Indices", "lignes": 4, "colonnes": 3}], reporting="1999-01-01")
    _preparer(page, ids[0])
    avant = enregistrer_et_lire(page, projet)
    _selection(page, ids[0])
    tenus = _tenir(page)
    _choisir(page, "5J")
    _menu(page).locator(".dm-perf-go").click()
    expect(_menu(page).locator(".dm-perf-loading")).to_be_visible()
    page.wait_for_timeout(300)
    assert tenus
    page.keyboard.press("Escape")
    expect(page.locator(".dm-workspace-menu:not(.dm-anim-sortie)")).to_have_count(0)
    expect(page.locator(".dm-workspace-perf__main")).to_be_disabled()
    _lacher(page, tenus)
    expect(page.locator(".dm-workspace-toast", has_text="Calcul annulé")).to_be_visible()
    expect(page.locator(".dm-perf-loading")).to_have_count(0)
    expect(page.locator(".dm-workspace-perf.is-on")).to_have_count(0)
    assert _fige(enregistrer_et_lire(page, projet)) == _fige(avant)


def test_verrou_bouton_principal_sans_fermeture(ouvrir):
    """Le clic du bouton Perf ne part pas et ne ferme pas le menu : la lecture en cours se termine."""
    page, projet, ids = ouvrir([{"nom": "Indices", "lignes": 4, "colonnes": 3}], reporting="1999-01-01")
    _preparer(page, ids[0])
    _choisir(page, "5J")
    _menu(page).locator(".dm-perf-go").click()
    expect(page.locator(".dm-workspace-perf.is-on")).to_be_visible()
    avant = enregistrer_et_lire(page, projet)
    _selection(page, ids[0])
    tenus = _tenir(page)
    _choisir(page, "1J")
    _menu(page).locator(".dm-perf-go").click()
    expect(_menu(page).locator(".dm-perf-loading")).to_be_visible()
    page.wait_for_timeout(300)
    n = len(tenus)
    assert n >= 1
    expect(page.locator(".dm-workspace-perf__main")).to_be_disabled()
    page.locator(".dm-workspace-perf__main").dispatch_event("click")
    page.wait_for_timeout(300)
    assert len(tenus) == n
    expect(_menu(page).locator(".dm-perf-loading")).to_be_visible()
    for route in list(tenus):
        route.continue_()
    expect(page.locator(".dm-perf-loading")).to_have_count(0)
    page.unroute("**/donnees/points**")
    expect(page.locator(".dm-workspace-toast", has_text="Calcul annulé")).to_have_count(0)
    expect(page.locator(".dm-workspace-perf.is-on")).to_be_visible()
    lu = enregistrer_et_lire(page, projet)
    def bornes(doc):
        return sorted((b.get("performance") or {}).get("startRule", {}).get("n") for b in tableau(doc, ids[0])["bindings"] if b.get("seriesId"))
    assert bornes(avant) == [5, 5]
    assert bornes(lu) == [1, 1]


def test_non_regression_p12_08_ruban(ouvrir):
    from test_p12_08_perf_ruban import test_ruban_perf_trois_acces_et_selection_perimee
    test_ruban_perf_trois_acces_et_selection_perimee(ouvrir)
