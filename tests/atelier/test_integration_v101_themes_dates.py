"""Intégration Phase 10 V101 (agent 1 P10-16 + agent 2 P10-26) — scénario CROISÉ dans la vraie application (serveur isolé, faux DataLoader) :
un thème de tableau créé et enregistré par le panneau « Mes thèmes » ne touche ni aux données ni à l'historique ; une opération Dates (liaison, aperçu,
validation, Annuler / Rétablir, F5) ne touche pas au catalogue de thèmes ; aucune erreur JavaScript. Aides et fixtures de l'agent 2 réutilisées telles quelles."""
import datetime as dt
import json

from playwright.sync_api import expect

from test_phase5_sidebar_donnees import (  # noqa: F401
    trame, ouvrir, sidebar, ouvrir_sidebar_clic_droit, valeurs_slide, enregistrer_et_lire, tableau, valeur, fr, etat_historique, texte_cellule)
from test_p10_26_sidebar_dates import TODAY, horloge, lier_niveau, valider  # noqa: F401
from test_p6_batch02_textes import capture

DLG = ".dm-theme-dialog"


def catalogue(page):
    return page.evaluate("() => fetch('api/themes').then(r => r.json())")


def ouvrir_themes_depuis_tableau(page, eid):
    page.locator(f"[data-dm-element-id='{eid}'] td").first.click()
    page.locator(".dm-workspace-ribbon").get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Thèmes", exact=True).click()
    page.locator(".dm-themegallery [data-dm-tg=manage]").click()   # P10-21 : éditeur ouvert par « Gérer mes thèmes » de la galerie
    expect(page.locator(f"{DLG} [data-dm-th=grid]")).to_be_visible()
    expect(page.locator(f"{DLG} [data-dm-th=lib-count]")).not_to_have_text("…")
    return page.locator(DLG)


def test_theme_puis_dates_sans_interference_undo_redo_f5(ouvrir):
    erreurs = []
    page, projet, ids = ouvrir([{"nom": "T", "lignes": 2, "colonnes": 3}])
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    eid = ids[0]
    horloge(page)
    j0 = enregistrer_et_lire(page, projet)
    initial, hist0 = valeurs_slide(page, eid), etat_historique(page)
    # 1. thème de tableau créé par le panneau « Mes thèmes » : aucune donnée, aucun historique touchés
    d = ouvrir_themes_depuis_tableau(page, eid)
    d.locator("[data-dm-th=lib-new]").click()
    d.locator("[data-dm-th=name]").fill("Thème intégration V101")
    d.locator("[data-dm-th=grid] td[data-i='0']").click()
    d.locator("[data-dm-th=bold]").click()
    d.locator("[data-dm-th=save]").click()
    expect(d.locator("[data-dm-th=status]")).to_contain_text("enregistré")
    expect(d.locator("[data-dm-th=lib-item][title='Thème intégration V101']")).to_have_count(1)
    capture(page, "v101-01-theme-enregistre-mes-themes")
    d.locator("[data-dm-th=close]").click()
    expect(d).to_have_count(0)
    cat = catalogue(page)
    theme = next(t for t in cat["themes"] if t["name"] == "Thème intégration V101")
    assert theme["cells"][0].get("bold") is True
    assert valeurs_slide(page, eid) == initial and etat_historique(page) == hist0
    j1 = enregistrer_et_lire(page, projet)
    assert json.dumps(tableau(j1, eid), sort_keys=True) == json.dumps(tableau(j0, eid), sort_keys=True)     # tableau réel inchangé par le thème
    # 2. opération Dates (agent 2) : liaison, aperçu non persistant, validation ; catalogue de thèmes intact
    ouvrir_sidebar_clic_droit(page, eid)
    lier_niveau(page, "L1C1", "ZZF03 XX")
    sidebar(page).locator("[data-act=preview]").click()
    page.wait_for_selector(".dm-workspace-cell--apercu")
    texte_cellule(page, eid, "r1", "c1", fr(valeur("ZZF03 XX", dt.date(2026, 8, 26))))
    assert etat_historique(page) == hist0                                                                    # aperçu : aucune écriture
    capture(page, "v101-02-dates-apercu")
    sidebar(page).locator("[data-ds-preset='1m']").click()
    valider(page)
    valide = valeurs_slide(page, eid)
    assert valide["r1|c1"] == fr(valeur("ZZF03 XX", dt.date(2026, 7, 31))) and valide["r2|c1"] == initial["r2|c1"]
    assert catalogue(page) == cat                                                                            # Dates ne touche pas aux thèmes
    capture(page, "v101-03-dates-valide")
    page.locator("[data-ref=btnUndo]").click()
    assert valeurs_slide(page, eid) == initial
    page.locator("[data-ref=btnRedo]").click()
    assert valeurs_slide(page, eid) == valide
    enregistrer_et_lire(page, projet)
    # 3. F5 : données Dates conservées, thème toujours présent et rechargeable dans le panneau
    page.add_init_script(f"window.TRAME_PARIS_TODAY = '{TODAY}'")
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] td")
    assert valeurs_slide(page, eid) == valide
    d = ouvrir_themes_depuis_tableau(page, eid)
    d.locator("[data-dm-th=lib-item][title='Thème intégration V101']").click()
    assert d.locator("[data-dm-th=grid] td[data-i='0']").evaluate("n => getComputedStyle(n).fontWeight") == "700"
    capture(page, "v101-04-apres-F5-theme-recharge")
    d.locator("[data-dm-th=close]").click()
    assert catalogue(page) == cat and valeurs_slide(page, eid) == valide
    assert not erreurs, erreurs
