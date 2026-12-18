"""Phase 9 batch 02 — clôture D5 : brouillon de dates obsolète (vrai Workspace, Edge, faux DataLoader Phase 5).

Une règle de dates ENREGISTRÉE qui change pendant la page Dates (Ctrl+Y, Ctrl+Z…) ne doit jamais être écrasée par l'ancien
brouillon : l'opération est abandonnée (message), sans opération d'historique ; la règle récente, ses points et ses valeurs sont
conservés. Une modification sans rapport avec les périodes (nom du graphique) n'invalide pas le brouillon.
Scénario : H1 = validation d'une nouvelle règle ; page Dates ouverte sur cette règle (brouillon) ; Ctrl+Z = changement externe
de la règle enregistrée pendant la page (le graphique reste sélectionné ; Ctrl+Y, lui, désélectionne tout et ferme la page).
"""
from __future__ import annotations

import pytest

from test_p9_06_sidebar_graphiques import app, sidebar  # noqa: F401
from test_p9_07_catalogue_dates_graphiques import enregistrer, graphique, liaison, resultats, valider
from test_p9_07_cloture_d2_d4 import changer, ouvrir_dates, regles
from test_phase5_sidebar_donnees import trame  # noqa: F401

ZZF02 = "fixture_fonds|ZZF02 XX|NAV"
SIX = {"seriesId": ZZF02, "dateRule": {"kind": "offset", "n": 6, "unit": "months"}}
SIX_FIXE = {"seriesId": ZZF02, "dateRule": {"kind": "offset", "n": 6, "unit": "months", "reference": "2026-06-30"}}


def preset(page, k):   # P10-25 : même choix rapide dans l'étape du POC n°20
    sidebar(page).locator(f".dm-ds [data-ds-preset='{k}']" if sidebar(page).locator(".dm-ds").count() else f"[data-preset='{k}']").click()


def un_an(page):
    preset(page, "1y")


def fin_au_29_mai(page):
    sidebar(page).locator("[data-input=ref-mode]").select_option("custom")
    changer(page, "[data-input=ref-date]", "2026-05-29")


def fin_au_reporting(page):
    sidebar(page).locator("[data-input=ref-mode]").select_option("report")


def trois_ans(page):
    preset(page, "3y")


CAS = [
    # nom, règle restaurée par Ctrl+Z (la plus récente pour l'utilisateur), modification validée H1, modification NON validée
    # du brouillon avant Ctrl+Z, règle de H1 (= brouillon de la page Dates)
    ("1 an redevenu 6 mois", SIX, un_an, None, {"kind": "offset", "n": 1, "unit": "years"}),
    # P10-25 : « début relatif + fin fixe » n'existe plus dans l'étape du POC n°20 (variable = deux reculs, fixe = deux dates) ; la règle historique reste relue
    pytest.param("fin fixe modifiée", SIX_FIXE, fin_au_29_mai, None, {"kind": "offset", "n": 6, "unit": "months", "reference": "2026-05-29"},
                 marks=pytest.mark.skip(reason="P10-25 : commande « À partir de quelle date ? » (fin fixe d'une durée) remplacée par le POC n°20 ; garde D5 couverte par les autres cas")),
    pytest.param("dynamique redevenue fixe", SIX_FIXE, fin_au_reporting, None, {"kind": "offset", "n": 6, "unit": "months"},
                 marks=pytest.mark.skip(reason="P10-25 : commande « Date du reporting / Autre date de départ » remplacée par le POC n°20 ; garde D5 couverte par les autres cas")),
    ("brouillon modifié puis règle changée", SIX, un_an, trois_ans, {"kind": "offset", "n": 1, "unit": "years"}),
]


def regle(p, eid):
    return liaison(graphique(p, eid), "s2")[0].get("dateRule")


@pytest.mark.parametrize("nom,recente,h1,brouillon,regle_h1", CAS, ids=[c.values[0] if hasattr(c, "values") else c[0] for c in CAS])
def test_d5_regle_changee_pendant_la_page_dates_jamais_ecrasee(app, nom, recente, h1, brouillon, regle_h1):
    page, pid, ids = app()
    eid = ids["Combiné"]
    regles(page, pid, eid, None, recente)
    points_recents = liaison(graphique(enregistrer(page, pid), eid), "s2")[1]["cachedPoints"]
    ouvrir_dates(page, eid, 1)
    h1(page)
    valider(page)                                                    # H1 : une opération d'historique
    assert regle(enregistrer(page, pid), eid) == regle_h1
    ouvrir_dates(page, eid, 1)                                       # brouillon construit sur la règle de H1
    resultats(page)
    if brouillon:
        brouillon(page)                                              # modification non validée du brouillon
        resultats(page)
    page.locator("[data-ref=btnUndo]").click()                      # changement EXTERNE de la règle enregistrée
    page.wait_for_timeout(600)
    assert page.locator(".dm-cdp").count() == 1                      # le graphique reste sélectionné
    if page.locator(".dm-cdp[data-step=dates]").count():             # page encore ouverte : tenter la validation (défaut D5)
        resultats(page)
        bouton = sidebar(page).locator("[data-act=apply]")
        if bouton.is_enabled():
            bouton.click()
            page.wait_for_timeout(600)
    else:                                                            # opération abandonnée, avec un message clair
        assert "ont changé" in sidebar(page).locator(".dm-tdp-notice").inner_text()
    p = enregistrer(page, pid)
    assert regle(p, eid) == recente["dateRule"], nom                  # la règle récente n'est jamais écrasée
    assert liaison(graphique(p, eid), "s2")[1]["cachedPoints"] == points_recents   # ni ses points ni ses valeurs
    page.locator("[data-ref=btnRedo]").click()                      # pile intacte (aucune opération ajoutée) : Ctrl+Y = H1
    assert regle(enregistrer(page, pid), eid) == regle_h1


def test_d5_modification_sans_rapport_n_invalide_pas_le_brouillon(app):
    page, pid, ids = app()
    eid = ids["Combiné"]
    regles(page, pid, eid, None, SIX)
    ouvrir_dates(page, eid, 1)
    un_an(page)
    resultats(page)
    titre = sidebar(page).locator(".dm-tdp-title")                   # nom du graphique : sans rapport avec les périodes
    titre.fill("Combiné renommé")
    titre.press("Tab")
    assert page.locator(".dm-cdp[data-step=dates]").count() == 1
    assert resultats(page) == ["12 pts"]   # P10-25 : même résultat (12 points mensuels du 31/08/2025 au 31/08/2026), affiché « N pts » par le POC n°20
    valider(page)
    p = enregistrer(page, pid)
    assert regle(p, eid) == {"kind": "offset", "n": 1, "unit": "years"}
    assert graphique(p, eid)["name"] == "Combiné renommé"
    s = liaison(graphique(p, eid), "s2")[1]["cachedPoints"]
    assert s[0]["x"] == "2025-09-30" and s[-1] == {"x": "2026-08-31", "y": 208.31}
