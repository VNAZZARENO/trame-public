"""P9-01 — Repérage OFF à l'ouverture du Workspace (9 - PHASE 9.md, BUG FEATURES N°4).

Vrai serveur Trame (banc_phase4.ws), données synthétiques (tableau relié + graphiques de elements_de_test).
Vérifie : OFF à l'ouverture, activation manuelle par le ruban (Affichage) et par l'interrupteur de l'en-tête, les deux
commandes synchronisées, F5 et changement de présentation sans réactivation, aucun enregistrement provoqué.
"""
import os
from pathlib import Path

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur

INTERRUPTEUR = "[data-ref=btnDetect]"
RUBAN = ".dm-workspace-ribbon [aria-label='Repérage'][aria-pressed]"


def capture(page, nom):
    dossier = os.environ.get("TRAME_P9_PREUVES")
    if dossier:
        chemin = Path(dossier) / "captures"
        chemin.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(chemin / f"{nom}.png"), animations="disabled")


def etat(page):
    """(interrupteur de l'en-tête, bouton du ruban Affichage, classe racine) : les trois doivent concorder."""
    page.get_by_role("tab", name="Affichage", exact=True).click()
    ruban = page.locator(RUBAN).first.get_attribute("aria-pressed")
    racine = page.evaluate("() => document.querySelector('.dm-workspace-root').classList.contains('dm-workspace-root--detection')")
    return page.locator(INTERRUPTEUR).get_attribute("aria-checked"), ruban, str(racine).lower()


def recharger(page):
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")


def test_reperage_off_a_l_ouverture_activation_manuelle_f5_et_autre_presentation(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    avant = serveur(page, pid)
    puts = lambda: [h for h in page.http if h[0] == "PUT" and "/api/projets/" in h[1]]
    n0 = len(puts())                                                  # PUT de création du projet par le banc
    assert etat(page) == ("false", "false", "false")                 # ouverture : OFF partout
    assert page.locator(".dm-workspace-slide [data-dm-status]").count() == 0   # aucune pastille de statut
    capture(page, "P9-01-ouverture-reperage-off")

    page.locator(RUBAN).first.click()                                 # activation par le ruban
    assert etat(page) == ("true", "true", "true")
    capture(page, "P9-01-reperage-active-manuellement")
    page.locator(INTERRUPTEUR).click()                                # désactivation par l'en-tête
    assert etat(page) == ("false", "false", "false")
    page.locator(INTERRUPTEUR).click()                                # réactivation par l'en-tête
    assert etat(page) == ("true", "true", "true")

    recharger(page)                                                   # F5 : jamais réactivé (ni conservé)
    assert etat(page) == ("false", "false", "false")

    # Changement de présentation : une autre présentation s'ouvre aussi en Repérage OFF
    page.locator(RUBAN).first.click()
    assert etat(page) == ("true", "true", "true")
    page2, pid2 = ws()
    page2.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    n0 = len(puts())                                                  # + PUT de création de la seconde présentation
    assert pid2 != pid and etat(page2) == ("false", "false", "false")
    page.goto(page.url.replace(pid, pid2)); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    assert etat(page) == ("false", "false", "false")                  # même onglet, autre présentation
    page.goto(page.url.replace(pid2, pid)); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    assert etat(page) == ("false", "false", "false")

    # Aucune donnée ni statut d'automatisation modifié, aucun enregistrement provoqué par le Repérage
    assert serveur(page, pid)["slides"] == avant["slides"]
    assert len(puts()) == n0
