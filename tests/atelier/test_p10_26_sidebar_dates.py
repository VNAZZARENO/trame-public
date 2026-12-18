"""P10-26 — étape Dates des tableaux (POC n°19) dans la vraie application, avec le faux DataLoader de test_phase5_sidebar_donnees (valeurs CALCULABLES :
ZZFnn au jour j = 100 × nn + mois + jour/100, jours ouvrés du 02/01/2025 au 31/08/2026). Horloge de Paris contrôlée = 31/08/2026 (lundi)."""
import json

from playwright.sync_api import expect

from test_phase5_sidebar_donnees import (  # noqa: F401
    trame, ouvrir, sidebar, cellule, ouvrir_sidebar_clic_droit, relier, valeurs_slide, enregistrer_et_lire, tableau)

TODAY = "2026-08-31"


def horloge(page, today=TODAY):
    page.evaluate("t => { window.TRAME_PARIS_TODAY = t; }", today)


def ds(page, k):
    return sidebar(page).locator(f"[data-ds='{k}']")


def resultat(page):
    return sidebar(page).locator("[data-ds=result] .number").inner_text().replace(" ", " ").replace("\xa0", " ")


def attendre_lecture(page):
    page.wait_for_function("() => { const r = document.querySelector('.dm-ds [data-ds=result]'); return r && !/Lecture/.test(r.textContent); }")


def lier_niveau(page, nom_cellule, ticker):
    cellule(page, nom_cellule).click()
    relier(page, ticker)
    attendre_lecture(page)
    if ds(page, "perf").get_attribute("aria-checked") == "true":   # D5 : un nouveau lien démarre en mode Performances (POC) ; ces tests partent du niveau
        ds(page, "perf").click()
        attendre_lecture(page)


def valider(page):
    attendre_lecture(page)
    expect(sidebar(page).locator("[data-act=apply]")).to_be_enabled()
    sidebar(page).locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")


def test_structure_poc_niveau_off_puis_performance_on(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T", "lignes": 4, "colonnes": 3}])
    horloge(page)
    ouvrir_sidebar_clic_droit(page, ids[0])
    lier_niveau(page, "L1C1", "ZZF01 XX")
    # structure du POC : Mode Performances en haut, Appliquer à, Mode Variable / Fixe, 16 raccourcis (OFF : sans rien d'ajouté), frise, bornes, résultat, pied
    d = sidebar(page)
    assert d.locator("[data-ds=perf]").get_attribute("aria-checked") == "false"
    assert d.locator(".modecard .mode strong").inner_text() == "Mode Performances"
    assert ds(page, "modeHint").inner_text() == "Afficher le niveau à une date"
    assert [b.inner_text() for b in d.locator(".seg button").all()] == ["Variable", "Fixe"]
    assert d.locator("[data-ds=presets] button").evaluate_all("l => l.map(b => b.textContent)") == [
        "Aujourd’hui", "1J", "5J", "7J", "15J", "1M", "3M", "6M", "1A", "2A", "3A", "5A", "10A", "YTD", "Dernière dispo.", "Personnalisé"]
    assert d.locator("input[type=checkbox]").count() == 0, "aucune case de confirmation d'homogénéité"
    assert "homogène" not in d.inner_text().lower()
    assert "Marché fermé" not in d.inner_text() and d.locator(".legend span").count() == 3
    assert d.locator("[data-ds=chart] [data-handle]").count() == 1                                   # OFF : une seule poignée
    # OFF + 5J : niveau à J-5 = 26/08/2026 = 108,26
    d.locator("[data-ds-preset='5d']").click()
    assert resultat(page) == "108,26"
    assert "26/08/2026" in d.locator("[data-ds=bounds]").inner_text()
    # ON + 5J : performance entre J-5 et aujourd'hui = 108,31 / 108,26 - 1 = +0,0462 % -> « +0,05 % »
    d.locator("[data-ds=perf]").click()
    assert d.locator("[data-ds=perf]").get_attribute("aria-checked") == "true"
    assert ds(page, "modeHint").inner_text() == "Calculer la variation sur une période"
    assert d.locator("[data-ds=chart] [data-handle]").count() == 2
    assert resultat(page) == "+0,05 %"
    assert "today" not in [b.get_attribute("data-ds-preset") for b in d.locator("[data-ds=presets] button").all()]    # raccourcis de niveau seulement en OFF
    valider(page)
    assert valeurs_slide(page, ids[0])["r1|c1"].replace("\xa0", " ").replace(" ", " ") in ("0,05 %", "0,05%", "+0,05 %")
    projet_json = enregistrer_et_lire(page, projet)
    b = tableau(projet_json, ids[0])["bindings"][0]
    assert b["dateRule"] == {"kind": "report"} and "reference" not in b["dateRule"]
    p = b["performance"]
    assert p["version"] == "level-return-2" and p["startRule"] == {"kind": "offset", "n": 5, "unit": "days"} and p["anchor"] == TODAY
    assert p["start"] == {"requested": "2026-08-26", "observed": "2026-08-26", "value": 108.26} and p["end"] == {"requested": TODAY, "observed": TODAY, "value": 108.31}
    assert abs(tableau(projet_json, ids[0])["content"]["rows"][0]["cells"]["c1"]["value"] - (108.31 / 108.26 - 1)) < 1e-12
    # F5 : le réglage est relu (ON, 5J) depuis le contrat enregistré
    page.add_init_script(f"window.TRAME_PARIS_TODAY = '{TODAY}'")
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids[0]}']")
    ouvrir_sidebar_clic_droit(page, ids[0])
    cellule(page, "L1C1").click()
    sidebar(page).locator("[data-act=dates]").click()
    page.wait_for_selector(".dm-ds [data-ds=perf]")
    attendre_lecture(page)
    assert ds(page, "perf").get_attribute("aria-checked") == "true" and sidebar(page).locator("[data-ds-preset='5d']").get_attribute("aria-pressed") == "true"
    assert resultat(page) == "+0,05 %"


def lier_trois(page, ids):
    ouvrir_sidebar_clic_droit(page, ids[0])
    for nom, t in (("L1C1", "ZZF01 XX"), ("L2C1", "ZZF02 XX"), ("L3C1", "ZZF03 XX")):
        lier_niveau(page, nom, t)
        valider(page)
    cellule(page, "L1C1").click()
    cellule(page, "L3C1").click(modifiers=["Shift"])
    sidebar(page).locator("[data-act=dates]").click()
    page.wait_for_selector(".dm-ds [data-ds=perf]")
    attendre_lecture(page)


def ligne(page, cle):
    return sidebar(page).locator(f"[data-ds-edit='{cle}'] .rvalue").inner_text().replace(" ", " ").replace("\xa0", " ")


def test_selection_multiple_commun_individuel_reinitialisation(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T", "lignes": 4, "colonnes": 3}])
    horloge(page)
    lier_trois(page, ids)
    d = sidebar(page)
    assert d.locator("[data-ds=scope] option").first.inner_text() == "Toutes les cellules (3)"
    assert [ligne(page, k) for k in ("r1|c1", "r2|c1", "r3|c1")] == ["108,26", "208,26", "308,26"]          # OFF 5J : niveaux au 26/08
    d.locator("[data-ds=perf]").click()                                                                        # réglage commun : performance 5J
    exp = lambda n, a, b: "+" + f"{(b / a - 1) * 100:.2f}".replace(".", ",") + " %"
    assert [ligne(page, f"r{i}|c1") for i in (1, 2, 3)] == [exp(0, 100 * i + 8.26, 100 * i + 8.31) for i in (1, 2, 3)]
    d.locator("[data-ds=scope]").select_option("r2|c1")                                                         # réglage individuel : le DAX seul à 1 mois
    d.locator("[data-ds-preset='1m']").click()
    assert resultat(page) == exp(0, 207.31, 208.31) == "+0,48 %"                                         # 31/08 -> 31/07 (fin de mois conservée), niveau 207,31
    d.locator("[data-ds=scope]").select_option("all")
    assert d.locator("[data-ds=scope] option").first.inner_text() == "Réglage commun (2/3)"
    assert d.locator("[data-ds-edit='r2|c1'] .rtype").inner_text() == "Perso."
    d.locator("[data-ds-preset='15d']").click()                                                                 # le commun change : r2 conserve 1 mois
    assert ligne(page, "r2|c1") == "+0,48 %"
    assert ligne(page, "r1|c1") == exp(0, 108.14, 108.31) and ligne(page, "r3|c1") == exp(0, 308.14, 308.31)   # 16/08 = dimanche -> vendredi 14/08
    d.locator("[data-ds-edit='r2|c1']").click()                                                                 # retour au réglage individuel puis réinitialisation
    d.locator("[data-ds=inherit]").click()
    d.locator("[data-ds=scope]").select_option("all")
    assert ligne(page, "r2|c1") == exp(0, 208.14, 208.31) and d.locator("[data-ds-edit='r2|c1'] .rtype").inner_text() == "Commun"
    # personnalise à nouveau r2 à 1M puis valide : chaque cellule garde SA source et SES bornes
    d.locator("[data-ds=scope]").select_option("r2|c1"); d.locator("[data-ds-preset='1m']").click(); d.locator("[data-ds=scope]").select_option("all")
    valider(page)
    j = enregistrer_et_lire(page, projet)
    bs = {b["seriesId"].split("|")[1]: b for b in tableau(j, ids[0])["bindings"] if b.get("performance")}
    assert sorted(bs) == ["ZZF01 XX", "ZZF02 XX", "ZZF03 XX"]
    assert bs["ZZF02 XX"]["performance"]["startRule"] == {"kind": "offset", "n": 1, "unit": "months"}
    assert bs["ZZF01 XX"]["performance"]["startRule"] == {"kind": "offset", "n": 15, "unit": "days"} == bs["ZZF03 XX"]["performance"]["startRule"]
    assert bs["ZZF02 XX"]["performance"]["start"]["observed"] == "2026-07-31"


def test_validation_atomique_lot_invalide_aucune_modification(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T", "lignes": 4, "colonnes": 3}])
    horloge(page)
    lier_trois(page, ids)
    avant = valeurs_slide(page, ids[0])
    d = sidebar(page)
    d.locator("[data-ds=perf]").click()
    d.locator("[data-ds=scope]").select_option("r3|c1")                                                         # C : historique insuffisant (début 01/06/2024 < 02/01/2025)
    d.locator("[data-ds=fixed]").click(); d.locator("[data-ds-preset='custom']").click()
    d.locator("[data-ds-date='fixedStart']").fill("2024-06-01"); d.locator("[data-ds-date='fixedStart']").press("Tab")
    d.locator("[data-ds=scope]").select_option("all")
    assert "Indisponible" == ligne(page, "r3|c1") and ligne(page, "r1|c1") != "Indisponible" and ligne(page, "r2|c1") != "Indisponible"
    assert "À corriger : L3C1" in d.locator("[data-ds=batchStatus]").inner_text()
    assert "Aucune liaison ne sera enregistrée" in d.locator("[data-ds=batchStatus]").inner_text()
    assert "Aucune observation" in d.locator("[data-ds-edit='r3|c1']").get_attribute("title")
    expect(d.locator("[data-act=apply]")).to_be_disabled()
    d.locator("[data-act=cancel]").click()                                                                      # annulation : rien n'est modifié
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    assert valeurs_slide(page, ids[0]) == avant
    j = enregistrer_et_lire(page, projet)
    assert all("performance" not in b for b in tableau(j, ids[0])["bindings"])
