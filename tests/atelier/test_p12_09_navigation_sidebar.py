"""P12-09 : navigation dynamique de la sidebar Données entre cellules. Véritable Workspace, faux DataLoader synthétique."""
import os
import tempfile
from pathlib import Path

from playwright.sync_api import expect

from test_phase5_sidebar_donnees import (  # noqa: F401
    trame, ouvrir, sidebar, cellule, ouvrir_sidebar_clic_droit, relier, enregistrer_et_lire, tableau,
)
from test_p10_26_sidebar_dates import lier_niveau, valider, resultat, attendre_lecture, ds

PREUVES = Path(os.environ.get("P12_09_PREUVES", str(Path(tempfile.gettempdir()) / "trame-p12-09-preuves")))


def td(page, element_id, n):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{element_id}'] td").nth(n)


def etape(page, nom):
    expect(sidebar(page)).to_have_attribute("data-step", nom)


def lu(page, pid, element_id):
    return tableau(enregistrer_et_lire(page, pid), element_id)


def preparer(ouvrir):
    page, pid, ids = ouvrir([{"nom": "A", "lignes": 3, "colonnes": 3}])
    ouvrir_sidebar_clic_droit(page, ids[0])
    lier_niveau(page, "L1C1", "ZZF01 XX")
    valider(page)
    lier_niveau(page, "L1C2", "ZZF02 XX")
    valider(page)
    return page, pid, ids


def ouvrir_dates(page, ids, n, nom):
    """Ouvre les Dates d'une cellule reliée depuis la grille (la navigation dynamique démarre une fois une configuration ouverte)."""
    if sidebar(page).get_attribute("data-step") != "grid":
        sidebar(page).locator("[data-act=cancel]").click()
        etape(page, "grid")
    cellule(page, f"L1C{n + 1}").click()
    sidebar(page).locator("[data-act=dates]").click()
    etape(page, "dates")
    expect(sidebar(page)).to_contain_text(nom)


def test_navigation_automatisee_non_automatisee_sans_ecriture(ouvrir):
    page, pid, ids = preparer(ouvrir)
    avant = lu(page, pid, ids[0])
    ouvrir_sidebar_clic_droit(page, ids[0])
    cellule(page, "L1C1").click()
    sidebar(page).locator("[data-act=dates]").click()
    etape(page, "dates")
    attendre_lecture(page)
    v1 = resultat(page)
    td(page, ids[0], 1).click()              # cellule reliée → ses propres paramètres, Dates direct
    etape(page, "dates")
    expect(sidebar(page)).to_contain_text("ZZF02")
    attendre_lecture(page)
    assert resultat(page) != v1
    td(page, ids[0], 2).click()              # cellule non automatisée → Catalogue direct
    etape(page, "catalog")
    expect(page.locator("[data-input=catalog-search]")).to_be_visible()
    td(page, ids[0], 0).click()              # retour à une automatisée : paramètres de L1C1 intacts
    etape(page, "dates")
    expect(sidebar(page)).to_contain_text("ZZF01")
    attendre_lecture(page)
    assert resultat(page) == v1
    expect(page.locator(".dm-workspace-panel")).to_be_visible()
    PREUVES.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(PREUVES / "01_navigation_automatisee.png"))
    assert lu(page, pid, ids[0]) == avant     # aucun changement de sélection n'écrit quoi que ce soit


def test_changements_rapides_et_reponse_tardive(ouvrir):
    page, pid, ids = ouvrir([{"nom": "A", "lignes": 3, "colonnes": 3}])
    ouvrir_sidebar_clic_droit(page, ids[0])
    lier_niveau(page, "L1C1", "ZZF01 XX")
    valider(page)
    avant = lu(page, pid, ids[0])
    ouvrir_sidebar_clic_droit(page, ids[0])
    cellule(page, "L1C2").click()
    relier(page, "ZZLENT XX")                 # lecture lente (1,5 s) en cours...
    td(page, ids[0], 0).click()               # ... source choisie mais non validée : confirmation explicite
    sidebar(page).locator("[data-act=nav-discard]").click()
    td(page, ids[0], 2).click()
    td(page, ids[0], 0).click()
    etape(page, "dates")
    expect(sidebar(page)).to_contain_text("ZZF01")
    page.wait_for_timeout(2200)               # la réponse tardive de ZZLENT arrive : elle ne doit rien afficher ni appliquer
    etape(page, "dates")
    expect(sidebar(page)).not_to_contain_text("ZZLENT")
    assert lu(page, pid, ids[0]) == avant


def test_brouillon_rester_abandonner_valider(ouvrir):
    page, pid, ids = preparer(ouvrir)
    avant = lu(page, pid, ids[0])
    ouvrir_dates(page, ids, 0, "ZZF01")
    attendre_lecture(page)
    sidebar(page).locator("[data-ds-preset='15d']").click()
    attendre_lecture(page)
    modifie = resultat(page)
    td(page, ids[0], 1).click()               # brouillon non validé → choix explicite
    expect(sidebar(page).locator("[data-nav-confirm]")).to_be_visible()
    etape(page, "dates")
    PREUVES.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(PREUVES / "02_brouillon_confirmation.png"))
    sidebar(page).locator("[data-act=nav-stay]").click()
    expect(sidebar(page).locator("[data-nav-confirm]")).to_have_count(0)
    assert resultat(page) == modifie          # brouillon conservé, sélection de la slide rétablie sur L1C1
    td(page, ids[0], 1).click()
    sidebar(page).locator("[data-act=nav-discard]").click()   # Abandonner → L1C2, rien d'écrit
    etape(page, "dates")
    expect(sidebar(page)).to_contain_text("ZZF02")
    assert lu(page, pid, ids[0]) == avant
    ouvrir_dates(page, ids, 0, "ZZF01")
    attendre_lecture(page)
    sidebar(page).locator("[data-ds-preset='15d']").click()
    attendre_lecture(page)
    td(page, ids[0], 2).click()
    sidebar(page).locator("[data-act=nav-apply]").click()     # Valider → écrit L1C1 seulement, puis Catalogue pour L1C3
    etape(page, "catalog")
    apres = lu(page, pid, ids[0])
    cells = apres["content"]["rows"][0]["cells"]
    assert [b for b in apres["bindings"] if b["bindingId"] == cells["c2"]["bindingId"]] == \
        [b for b in avant["bindings"] if b["bindingId"] == cells["c2"]["bindingId"]]
    assert apres != avant
    page.keyboard.press("Control+z")
    assert lu(page, pid, ids[0]) == avant     # Undo : une seule opération d'historique
    page.keyboard.press("Control+y")
    assert lu(page, pid, ids[0]) == apres
    page.reload()
    assert lu(page, pid, ids[0]) == apres     # F5


def test_modes_niveau_performances_par_cellule(ouvrir):
    page, pid, ids = preparer(ouvrir)
    ouvrir_dates(page, ids, 0, "ZZF01")
    attendre_lecture(page)
    ds(page, "perf").click()                  # L1C1 passe en Performances (brouillon) ...
    attendre_lecture(page)
    td(page, ids[0], 1).click()
    sidebar(page).locator("[data-act=nav-apply]").click()
    etape(page, "dates")
    attendre_lecture(page)
    assert ds(page, "perf").get_attribute("aria-checked") == "false"   # ... L1C2 garde son mode Niveau
    td(page, ids[0], 0).click()
    etape(page, "dates")
    attendre_lecture(page)
    assert ds(page, "perf").get_attribute("aria-checked") == "true"    # ... et L1C1 son mode Performances
