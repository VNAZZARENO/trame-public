"""P10-26 — arbitrage du 20/11 : formules dépendantes recalculées PENDANT « Visualiser sur la slide », sans écriture (projet, historique) ;
dépendance en erreur = erreur explicite, jamais l'ancien résultat. Vraie application, faux DataLoader (ZZFnn au 26/08/2026 = 100 × nn + 8,26)."""
from playwright.sync_api import expect

from test_phase5_sidebar_donnees import (  # noqa: F401
    trame, ouvrir, sidebar, cellule, ouvrir_sidebar_clic_droit, relier, valeurs_slide, enregistrer_et_lire, tableau, etat_historique, fr)
from test_p10_26_sidebar_dates import horloge, attendre_lecture, valider


def saisir(page, eid, row, col, texte):
    td = page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] td[data-dm-row='{row}'][data-dm-col='{col}']")
    td.dblclick(); page.keyboard.type(texte); page.keyboard.press("Enter")
    page.wait_for_timeout(300)


def test_formules_dependantes_recalculees_dans_l_apercu_sans_ecriture(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T", "lignes": 2, "colonnes": 3}])
    eid = ids[0]
    horloge(page)
    saisir(page, eid, "r1", "c3", "=A1*2")          # simple
    saisir(page, eid, "r1", "c2", "=A1+A2")         # références multiples
    saisir(page, eid, "r2", "c3", "=C1*10")         # dépendance de dépendance
    page.keyboard.press("Escape")
    ouvrir_sidebar_clic_droit(page, eid)
    for nom, t in (("L1C1", "ZZF01 XX"), ("L2C1", "ZZF02 XX")):
        cellule(page, nom).click(); relier(page, t); attendre_lecture(page)
        sidebar(page).locator("[data-ds=perf]").click(); attendre_lecture(page)   # niveau 5J
        valider(page)
    base = valeurs_slide(page, eid)
    assert base["r1|c1"] == fr(108.26) and base["r1|c3"] == fr(216.52) and base["r1|c2"] == fr(316.52) and base["r2|c3"] == fr(2165.2)
    j0 = enregistrer_et_lire(page, projet)
    # aperçu d'un nouveau réglage (1M : 31/07 -> 107,31 et 207,31) : formules recalculées dans la copie d'affichage seulement
    ouvrir_sidebar_clic_droit(page, eid)
    cellule(page, "L1C1").click(); cellule(page, "L2C1").click(modifiers=["Shift"])
    sidebar(page).locator("[data-act=dates]").click(); page.wait_for_selector(".dm-ds [data-ds=perf]"); attendre_lecture(page)
    sidebar(page).locator(".dm-ds [data-ds-preset='1m']").click(); attendre_lecture(page)
    hist = etat_historique(page)
    sidebar(page).locator("[data-act=preview]").click()
    page.wait_for_selector(".dm-workspace-cell--apercu")
    v = valeurs_slide(page, eid)
    assert (v["r1|c1"], v["r2|c1"], v["r1|c3"], v["r1|c2"], v["r2|c3"]) == (fr(107.31), fr(207.31), fr(214.62), fr(314.62), fr(2146.2))
    assert page.locator(f"[data-dm-element-id='{eid}'] td[data-dm-row='r2'][data-dm-col='c3'].dm-workspace-cell--apercu").count() == 1   # cellule recalculée signalée
    assert etat_historique(page) == hist and tableau(enregistrer_et_lire(page, projet), eid) == tableau(j0, eid)                       # aucune écriture
    # dépendance en erreur : A2 sans historique (date fixe 2024) -> A1+A2 et la chaîne en ERREUR explicite, jamais l'ancien résultat
    ouvrir_sidebar_clic_droit(page, eid)
    cellule(page, "L1C1").click(); cellule(page, "L2C1").click(modifiers=["Shift"])
    sidebar(page).locator("[data-act=dates]").click(); page.wait_for_selector(".dm-ds [data-ds=perf]"); attendre_lecture(page)
    d = sidebar(page)
    d.locator("[data-ds=scope]").select_option("r2|c1"); d.locator("[data-ds=fixed]").click(); d.locator("[data-ds-preset='custom']").click()
    d.locator("[data-ds-date='fixedStart']").fill("2024-06-01"); d.locator("[data-ds-date='fixedStart']").press("Tab")
    d.locator("[data-ds=scope]").select_option("all"); attendre_lecture(page)
    d.locator("[data-act=preview]").click(); page.wait_for_selector(".dm-workspace-cell--apercu-erreur")
    v = valeurs_slide(page, eid)
    assert v["r1|c2"] != fr(316.52) and v["r1|c2"].startswith("#")                                    # erreur explicite
    assert page.locator(f"[data-dm-element-id='{eid}'] td[data-dm-row='r1'][data-dm-col='c2'].dm-workspace-cell--apercu-erreur").count() == 1
    d.locator("[data-act=cancel]").click(); page.wait_for_selector(".dm-tdp[data-step=grid]")         # Annuler : état validé exact
    assert valeurs_slide(page, eid) == base and tableau(enregistrer_et_lire(page, projet), eid) == tableau(j0, eid)
    # validation 1M : mêmes valeurs que l'aperçu, persistées ; Undo / Redo ; F5
    ouvrir_sidebar_clic_droit(page, eid)
    cellule(page, "L1C1").click(); cellule(page, "L2C1").click(modifiers=["Shift"])
    sidebar(page).locator("[data-act=dates]").click(); page.wait_for_selector(".dm-ds [data-ds=perf]"); attendre_lecture(page)
    sidebar(page).locator(".dm-ds [data-ds-preset='1m']").click(); valider(page)
    apres = valeurs_slide(page, eid)
    assert (apres["r1|c3"], apres["r1|c2"], apres["r2|c3"]) == (fr(214.62), fr(314.62), fr(2146.2))
    page.locator("[data-ref=btnUndo]").click(); assert valeurs_slide(page, eid) == base
    page.locator("[data-ref=btnRedo]").click(); assert valeurs_slide(page, eid) == apres
    enregistrer_et_lire(page, projet)
    page.reload(); page.wait_for_selector(f"[data-dm-element-id='{eid}'] td")
    assert valeurs_slide(page, eid) == apres
    t = tableau(enregistrer_et_lire(page, projet), eid)
    assert t["content"]["rows"][0]["cells"]["c2"]["formula"]["expr"] == "=A1+A2" and t["content"]["rows"][1]["cells"]["c3"]["formula"]["expr"] == "=C1*10"

