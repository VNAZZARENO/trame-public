"""P10-26 (suite) — aperçu, annulation, Undo/Redo, réponses lentes, panne, fraîcheur, menu Personnalisé, frise, PIT Paris à deux dates, dates fixes."""
import datetime as dt

from playwright.sync_api import expect

from test_phase5_sidebar_donnees import (  # noqa: F401
    trame, ouvrir, sidebar, cellule, ouvrir_sidebar_clic_droit, relier, valeurs_slide, enregistrer_et_lire, tableau, valeur, fr, etat_historique, texte_cellule)
from test_p10_26_sidebar_dates import (  # noqa: F401
    TODAY, horloge, ds, resultat, attendre_lecture, lier_niveau, valider)


def alertes(zone):
    """P10.5-12 (6d6f3b8) : le detail des erreurs est passe du bandeau [data-ds=warn] a l infobulle du lot (.dm-ds-lot-tip)."""
    return zone.locator("[data-ds=warn]").inner_text() + " " + " ".join(zone.locator(".dm-ds-lot-tip").all_text_contents())


def test_apercu_annulation_undo_redo_f5(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T", "lignes": 2, "colonnes": 3}])
    eid = ids[0]
    horloge(page)
    initial, hist = valeurs_slide(page, eid), etat_historique(page)
    ouvrir_sidebar_clic_droit(page, eid)
    lier_niveau(page, "L1C1", "ZZF03 XX")
    sidebar(page).locator("[data-act=preview]").click()                       # aperçu ON : valeur dans le VRAI tableau, rien d'écrit
    page.wait_for_selector(".dm-workspace-cell--apercu")
    texte_cellule(page, eid, "r1", "c1", fr(valeur("ZZF03 XX", dt.date(2026, 8, 26))))
    assert etat_historique(page) == hist
    sidebar(page).locator("[data-ds-preset='1m']").click()                    # changement de date : aperçu actualisé (31/07/2026)
    texte_cellule(page, eid, "r1", "c1", fr(valeur("ZZF03 XX", dt.date(2026, 7, 31))))
    sidebar(page).locator("[data-act=cancel]").click()                         # annulation : aucune trace
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    assert valeurs_slide(page, eid) == initial and etat_historique(page) == hist
    j0 = enregistrer_et_lire(page, projet)
    assert tableau(j0, eid)["bindings"] == []
    ouvrir_sidebar_clic_droit(page, eid)
    lier_niveau(page, "L1C1", "ZZF03 XX")
    sidebar(page).locator("[data-ds-preset='1m']").click()
    valider(page)
    valide = valeurs_slide(page, eid)
    assert valide["r1|c1"] == fr(valeur("ZZF03 XX", dt.date(2026, 7, 31))) and valide["r2|c1"] == initial["r2|c1"]
    page.locator("[data-ref=btnUndo]").click()                                 # une seule opération d'historique
    assert valeurs_slide(page, eid) == initial
    page.locator("[data-ref=btnRedo]").click()
    assert valeurs_slide(page, eid) == valide
    enregistrer_et_lire(page, projet)
    page.add_init_script(f"window.TRAME_PARIS_TODAY = '{TODAY}'")
    page.reload()                                                              # F5
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] td")
    assert valeurs_slide(page, eid) == valide


def test_reponse_lente_pendant_remontage_et_panne_dataloader(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T", "lignes": 3, "colonnes": 3}])
    horloge(page)
    ouvrir_sidebar_clic_droit(page, ids[0])
    cellule(page, "L1C1").click()
    relier(page, "ZZLENT XX")                                                  # réponse DataLoader à +1,5 s
    expect(sidebar(page).locator("[data-act=apply]")).to_be_disabled()         # lecture en cours : validation impossible
    for _ in range(2):                                                         # remontages rapides pendant la lecture
        sidebar(page).locator("[data-act=preview]").click()
    attendre_lecture(page)
    assert resultat(page) == "+0,05 %"                                      # ZZLENT = rang 1, D5 : mode initial Performances, 108,31 / 108,26 - 1
    sidebar(page).locator("[data-act=cancel]").click()
    cellule(page, "L2C1").click()
    relier(page, "ZZPANNE XX")                                                 # DataLoader en panne : aucune valeur inventée
    attendre_lecture(page)
    assert resultat(page) == "Non disponible" and "DataLoader" in alertes(sidebar(page))
    expect(sidebar(page).locator("[data-act=apply]")).to_be_disabled()


def test_fraicheur_serie_mensuelle_et_options_avancees(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T", "lignes": 2, "colonnes": 2}])
    horloge(page)
    ouvrir_sidebar_clic_droit(page, ids[0])
    lier_niveau(page, "L1C1", "ZZHOT XX")
    d = sidebar(page)
    d.locator("[data-ds-preset='5d']").click()
    assert resultat(page).replace(" ", "") == "202607,00"                       # 26/08 -> observation du 31/07 (mensuelle), seuil de fraîcheur propre à la fréquence
    assert "31/07/2026" in d.locator("[data-ds=bounds]").inner_text() and "Écart" in d.locator("[data-ds=bounds]").inner_text()
    assert "antérieure" in d.locator("[data-ds=warn]").inner_text()
    assert d.locator("[data-ds=chart] rect[fill='#f5a623']").count() == 0       # série mensuelle : jours intermédiaires non « manquants »
    d.locator("[data-ds=gear]").click()
    d.locator("[data-ds=threshold]").select_option("7")                         # P10.5-13 : seuil dépassé, observation réelle conservée, confirmation possible
    assert resultat(page).replace(" ", "") == "202607,00"
    assert "seuil" in (d.locator("[data-ds=lotwarn]").get_attribute("aria-label") or "")
    expect(d.locator("[data-act=apply]")).to_be_enabled()
    assert d.locator("[data-ds=chart] rect[fill='#f5a623']").count() > 0        # la frise montre alors l'indisponibilité réelle
    d.locator("[data-ds=threshold]").select_option("0")
    assert resultat(page).replace(" ", "") == "202607,00"
    expect(d.locator("[data-act=apply]")).to_be_enabled()


def test_menu_personnalise_dates_fixes_bornes_invalides_et_frise(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T", "lignes": 2, "colonnes": 2}])
    horloge(page)
    ouvrir_sidebar_clic_droit(page, ids[0])
    lier_niveau(page, "L1C1", "ZZF01 XX")
    d = sidebar(page)
    d.locator("[data-ds=perf]").click()
    d.locator("[data-ds-preset='custom']").click()
    d.locator("[data-ds-u='start']").select_option("w")                         # 3 semaines = 21 jours -> 10/08/2026
    d.locator("[data-ds-n='start']").fill("3"); d.locator("[data-ds-n='start']").press("Tab")
    assert "10/08/2026" in d.locator("[data-ds=bounds]").inner_text()
    assert resultat(page) == "+" + f"{(108.31 / 108.10 - 1) * 100:.2f}".replace(".", ",") + " %"
    d.locator("[data-ds-u='start']").select_option("ytd")                       # YTD : 31/12/2025 (observation du 31/12 : 100 + 12 + 0,31)
    assert "31/12/2025" in d.locator("[data-ds=bounds]").inner_text() and resultat(page) == f"{(108.31 / 112.31 - 1) * 100:.2f}".replace(".", ",") + " %"
    d.locator("[data-ds=fixed]").click()                                         # fixe : 02/02/2026 -> 27/02/2026
    d.locator("[data-ds-date='fixedStart']").fill("2026-02-02"); d.locator("[data-ds-date='fixedStart']").press("Tab")
    d.locator("[data-ds-date='fixedEnd']").fill("2026-02-27"); d.locator("[data-ds-date='fixedEnd']").press("Tab")
    assert resultat(page) == "+" + f"{(102.27 / 102.02 - 1) * 100:.2f}".replace(".", ",") + " %"
    d.locator("[data-ds-date='fixedEnd']").fill("2026-01-05"); d.locator("[data-ds-date='fixedEnd']").press("Tab")   # bornes inversées
    assert resultat(page) == "Non disponible" and "invalides" in alertes(d)
    d.locator("[data-ds-date='fixedEnd']").fill("2026-09-30"); d.locator("[data-ds-date='fixedEnd']").press("Tab")   # date future
    assert resultat(page) == "Non disponible"
    d.locator("[data-ds-date='fixedEnd']").fill("2026-02-27"); d.locator("[data-ds-date='fixedEnd']").press("Tab")
    # frise : disponibilité réelle ; poignées au clavier = brouillon seulement
    assert "hide" in (d.locator("[data-ds=empty]").get_attribute("class") or "") and d.locator("[data-ds=chart] rect").count() > 1   # P10.5-12 : frise sans rect[data-info], message « Aucune observation » masqué
    hist = etat_historique(page)
    d.locator("[data-ds=chart] [data-handle='end']").focus()
    page.keyboard.press("ArrowLeft")
    assert "26/02/2026" in d.locator("[data-ds=bounds]").inner_text()
    assert etat_historique(page) == hist
    # P10.5-12 : zoom / résolution supprimés (ne doivent pas réapparaître) ; ALL = tout l'historique disponible, brouillon seulement
    assert d.locator("[data-ds=zoomout], [data-ds=zoomin], [data-ds=resolution]").count() == 0
    avant_all = d.locator("[data-ds=bounds]").inner_text()
    d.locator("[data-ds=rolling]").click(); d.locator("[data-ds-preset='all']").click(); attendre_lecture(page)
    assert d.locator("[data-ds-preset='all']").get_attribute("aria-pressed") == "true"
    assert d.locator("[data-ds=bounds]").inner_text() != avant_all and resultat(page) != "Non disponible"
    assert "hide" in (d.locator("[data-ds=empty]").get_attribute("class") or "")      # frise : observations réelles présentes
    assert etat_historique(page) == hist                                              # aucune écriture avant Valider


def test_pit_paris_deux_dates_et_date_fixe_conservee(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T", "lignes": 3, "colonnes": 2}])
    horloge(page, "2026-08-31")
    ouvrir_sidebar_clic_droit(page, ids[0])
    lier_niveau(page, "L1C1", "ZZF01 XX"); valider(page)                        # variable : 5J
    lier_niveau(page, "L2C1", "ZZF01 XX")                                       # fixe : 20/08/2026
    d = sidebar(page)
    d.locator("[data-ds=fixed]").click(); d.locator("[data-ds-preset='custom']").click(); d.locator("[data-ds-date='fixedStart']").fill("2026-08-20"); d.locator("[data-ds-date='fixedStart']").press("Tab")
    valider(page)
    v1 = valeurs_slide(page, ids[0])
    assert v1["r1|c1"] == fr(108.26) and v1["r2|c1"] == fr(108.20)
    horloge(page, "2026-08-28")                                                 # un autre jour à Paris : réactualisation (ré-ouverture + validation)
    cellule(page, "L1C1").click(); cellule(page, "L2C1").click(modifiers=["Control"])
    sidebar(page).locator("[data-act=dates]").click()
    page.wait_for_selector(".dm-ds [data-ds=perf]"); attendre_lecture(page)
    assert sidebar(page).locator("[data-ds-edit='r1|c1'] .rvalue").inner_text().replace("\xa0", " ").replace(" ", " ") == fr(108.21)   # 23/08 (dim.) -> vendredi 21/08
    assert sidebar(page).locator("[data-ds-edit='r2|c1'] .rvalue").inner_text().replace("\xa0", " ").replace(" ", " ") == fr(108.20)   # date fixe inchangée
    valider(page)
    j = enregistrer_et_lire(page, projet)
    regles = {b["dateRule"]["kind"] for b in tableau(j, ids[0])["bindings"]}
    assert regles == {"offset", "fixed"} and all("reference" not in b["dateRule"] for b in tableau(j, ids[0])["bindings"])
