"""P12-09 contre-audit V266 : confirmation périmée, étape Grille, validation asynchrone, lectures partagées, sélections multiples/protégées."""
from playwright.sync_api import expect

from test_phase5_sidebar_donnees import (  # noqa: F401
    trame, ouvrir, sidebar, cellule, ouvrir_sidebar_clic_droit, relier, enregistrer_et_lire, tableau,
)
from test_p10_26_sidebar_dates import lier_niveau, valider, resultat, attendre_lecture
from test_p12_09_navigation_sidebar import preparer, ouvrir_dates, td, etape, lu

CONFIRM = "[data-nav-confirm]"


def modifier(page):
    attendre_lecture(page)
    sidebar(page).locator("[data-ds-preset='15d']").click()
    attendre_lecture(page)
    return resultat(page)


def test_retour_a_la_cellule_d_origine_annule_la_confirmation(ouvrir):
    page, pid, ids = preparer(ouvrir)
    ouvrir_dates(page, ids, 0, "ZZF01")
    brouillon = modifier(page)
    td(page, ids[0], 1).click()
    expect(sidebar(page).locator(CONFIRM)).to_be_visible()
    td(page, ids[0], 0).click()                      # retour direct sur A : la demande vers B est périmée
    expect(sidebar(page).locator(CONFIRM)).to_have_count(0)
    etape(page, "dates")
    expect(sidebar(page)).to_contain_text("ZZF01")
    assert resultat(page) == brouillon                # brouillon conservé
    td(page, ids[0], 1).click()                       # B de nouveau : nouvelle demande, valable
    expect(sidebar(page).locator(CONFIRM)).to_be_visible()
    td(page, ids[0], 2).click()                       # puis C : la demande suit la dernière destination
    expect(sidebar(page).locator(CONFIRM)).to_contain_text("L1C3")
    sidebar(page).locator("[data-act=nav-discard]").click()
    etape(page, "catalog")


def test_etape_grille_operation_suspendue_pas_de_navigation(ouvrir):
    page, pid, ids = preparer(ouvrir)
    ouvrir_dates(page, ids, 0, "ZZF01")
    modifier(page)
    sidebar(page).locator("[data-act=prev]").click()  # Grille, opération suspendue
    etape(page, "grid")
    td(page, ids[0], 1).click()
    page.wait_for_timeout(400)
    etape(page, "grid")                               # décision documentée : pas de navigation depuis la Grille
    expect(sidebar(page).locator(CONFIRM)).to_have_count(0)
    expect(sidebar(page).locator(".dm-tdp-selbox")).to_contain_text("L1C2")


def retarder_verification(page, ms=1500):
    page.evaluate("""ms => { const CS = DeckMaker.catalogSeries, v = CS.verify;
      CS.verify = (...a) => new Promise(r => setTimeout(() => r(v(...a)), ms)); }""", ms)


def choisir_serie(page, ticker):
    """Choix d'une série quand le Catalogue est déjà ouvert (navigation vers une cellule non reliée)."""
    page.locator("[data-input=catalog-search]").fill(ticker)
    page.locator("[data-input=catalog-search]").press("Enter")
    sidebar(page).locator("[data-cs-action=expand]").first.click()
    sidebar(page).locator(f"[data-cs-series$='|{ticker}|NAV']").first.check()
    sidebar(page).locator(".dm-tdp-foot [data-act=next]").click()
    page.wait_for_selector(".dm-tdp[data-step=dates]")


def lier_c3(page, ids, ticker="ZZF03 XX"):
    cellule(page, "L1C3").click()
    relier(page, ticker)
    attendre_lecture(page)


def test_validation_asynchrone_destination_changee(ouvrir):
    page, pid, ids = preparer(ouvrir)
    avant = lu(page, pid, ids[0])
    ouvrir_sidebar_clic_droit(page, ids[0])
    retarder_verification(page)
    lier_c3(page, ids)
    td(page, ids[0], 0).click()
    expect(sidebar(page).locator(CONFIRM)).to_be_visible()
    sidebar(page).locator("[data-act=nav-apply]").click()   # validation de C3 en cours (1,5 s) ...
    td(page, ids[0], 1).click()                              # ... destination changée vers L1C2
    page.wait_for_timeout(2500)
    etape(page, "dates")
    expect(sidebar(page)).to_contain_text("ZZF02")           # la dernière destination, jamais l'ancienne
    expect(sidebar(page)).not_to_contain_text("ZZF03")
    apres = lu(page, pid, ids[0])
    assert apres["content"]["rows"][0]["cells"]["c1"] == avant["content"]["rows"][0]["cells"]["c1"]
    assert apres["content"]["rows"][0]["cells"]["c2"] == avant["content"]["rows"][0]["cells"]["c2"]
    assert apres["content"]["rows"][0]["cells"]["c3"]["bindingId"]        # c3 validée une seule fois
    assert len(apres["bindings"]) == len(avant["bindings"]) + 1


def test_validation_asynchrone_retour_origine_pas_de_navigation(ouvrir):
    page, pid, ids = preparer(ouvrir)
    ouvrir_sidebar_clic_droit(page, ids[0])
    retarder_verification(page)
    lier_c3(page, ids)
    td(page, ids[0], 0).click()
    sidebar(page).locator("[data-act=nav-apply]").click()
    td(page, ids[0], 2).click()                              # retour sur la cellule validée
    page.wait_for_timeout(2500)
    etape(page, "grid")                                      # validée, aucune navigation vers L1C1
    expect(sidebar(page).locator(CONFIRM)).to_have_count(0)
    assert len(lu(page, pid, ids[0])["bindings"]) == 3


def test_refus_de_validation_aucune_navigation_residuelle(ouvrir):
    page, pid, ids = preparer(ouvrir)
    ouvrir_sidebar_clic_droit(page, ids[0])
    lier_c3(page, ids, "ZZPANNE XX")                         # source en panne : validation refusée
    td(page, ids[0], 0).click()
    sidebar(page).locator("[data-act=nav-apply]").click()
    page.wait_for_timeout(800)
    expect(sidebar(page).locator(CONFIRM)).to_have_count(0)
    assert sidebar(page).get_attribute("data-step") in ("dates", "catalog")
    expect(sidebar(page)).not_to_contain_text("ZZF01")       # on n'a pas navigué vers L1C1
    sidebar(page).locator("[data-act=cancel]").click()       # annulation : plus aucune navigation en attente
    etape(page, "grid")
    assert len(lu(page, pid, ids[0])["bindings"]) == 2


def test_lecture_en_cours_non_reutilisee_comme_fraiche(ouvrir):
    page, pid, ids = preparer(ouvrir)
    ouvrir_sidebar_clic_droit(page, ids[0])
    page.evaluate("""() => { window.__lectures = 0; const f = window.fetch.bind(window);
      window.fetch = (u, ...a) => { const url = String(u && u.url || u);
        if (url.includes('/donnees/points') && url.includes('ZZF04')) { window.__lectures++;
          return new Promise(r => setTimeout(() => r(f(u, ...a)), 8000)); }
        return f(u, ...a); }; }""")
    cellule(page, "L1C3").click()
    relier(page, "ZZF04 XX")                                  # lecture ZZF04 lancée (8 s), non terminée
    td(page, ids[0], 0).click()
    sidebar(page).locator("[data-act=nav-discard]").click()   # on passe à L1C1 sans attendre
    etape(page, "dates")
    td(page, ids[0], 2).click()
    etape(page, "catalog")
    choisir_serie(page, "ZZF04 XX")                           # nouvelle opération : sa 1re lecture doit être FRAÎCHE
    assert page.evaluate("window.__lectures") == 2            # une lecture en cours n'est pas un historique déjà frais


def test_selections_multiples_et_mixtes(ouvrir):
    page, pid, ids = preparer(ouvrir)
    ouvrir_dates(page, ids, 0, "ZZF01")
    td(page, ids[0], 0).click()
    td(page, ids[0], 1).click(modifiers=["Shift"])           # deux cellules reliées : Dates, 2 cellules
    etape(page, "dates")
    expect(sidebar(page)).to_contain_text("(2)")
    td(page, ids[0], 2).click(modifiers=["Shift"])           # mixte (reliées + non reliée) : Catalogue
    etape(page, "catalog")


def test_tableau_protege_aucune_configuration_ouverte(ouvrir):
    page, pid, ids = preparer(ouvrir)
    avant = lu(page, pid, ids[0])
    ouvrir_dates(page, ids, 0, "ZZF01")
    td(page, ids[0], 0).click()                                # même cellule : pas de navigation, mais le tableau est sélectionné
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Organiser").click()   # protégé pendant la configuration
    page.locator(".dm-workspace-menu:not([aria-hidden=true]) .dm-workspace-menu__label").filter(has_text="Verrouiller la position").click()
    td(page, ids[0], 2).click()                              # non reliée, protégée : pas de Catalogue
    etape(page, "grid")
    expect(sidebar(page)).to_contain_text("Destination protégée")
    expect(page.locator("[data-input=catalog-search]")).to_have_count(0)
    assert tableau(enregistrer_et_lire(page, pid), ids[0])["content"] == avant["content"]
