"""V211 : D9 (règles d'identité interdites sur tableau Excel en mode position) et D5 (confirmation de toute dimension) dans le VRAI Workspace.
Classeurs et données exclusivement synthétiques (mêmes fixtures que test_p11_37_automatisations_ui)."""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_p11_37_automatisations_ui import (  # noqa: E402,F401
    _base, _classeur, actualiser_dialogue, attendre_statuts, classeur, colonne, empreinte, env, fermer_excel, importer_position,
    lignes, navigateur, page, t5, tab, valider,
)

CF = ".dm-cfmenu"


def _position(page, env, nom):
    fichier = env["racine"] / nom
    _classeur(str(fichier), _base())
    pid = importer_position(page, env, nom)
    boite = page.locator(".dm-xl-identity")
    expect(boite).to_be_visible(timeout=15000)
    boite.locator("[data-identity-position]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    attendre_statuts(page)
    fermer_excel(page)
    p = t5.enregistrer_et_lire(page, pid)
    eid = next(e["elementId"] for e in p["slides"][0]["elements"] if e.get("excelLink"))
    assert tab(p, eid)["excelLink"]["identity"] == "position"
    return fichier, pid, eid, p


def _menu(page, eid, rk, ck):
    page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] td[data-dm-row='{rk}'][data-dm-col='{ck}']").click()
    page.get_by_role("button", name="Mise en forme conditionnelle", exact=True).click()
    expect(page.locator(CF)).to_be_visible()
    return page.locator(CF)


def test_d9_regle_identite_refusee_en_mode_position(page, env):
    fichier, pid, eid, p = _position(page, env, "D9v211.xlsx")
    rk = lignes(p, eid)[1]["rowKey"]
    # 1. règle de mise en évidence permanente d'une LIGNE (identité) : refusée, rien n'est créé, message explicite
    m = _menu(page, eid, rk, "c1")
    m.locator("[data-dm-cf-type=permanent]").click()
    expect(m).to_have_attribute("data-dm-cf-mode", "editor")
    m.locator("[data-dm-cf-action=apply]").click()
    toast = page.locator(".dm-workspace-toast").last
    expect(toast).to_contain_text("par position", timeout=5000)
    assert "refusé" in toast.inner_text() and "identité" in toast.inner_text(), toast.inner_text()
    p = t5.enregistrer_et_lire(page, pid)
    assert not tab(p, eid)["style"].get("conditionalRules"), tab(p, eid)["style"].get("conditionalRules")
    page.keyboard.press("Escape")
    # 2. règle ordinaire (seuil) sur la même table en mode position : acceptée
    m = _menu(page, eid, rk, "c2")
    m.locator("[data-dm-cf-type=threshold]").click()
    expect(m).to_have_attribute("data-dm-cf-mode", "editor")
    m.locator("[data-dm-cf-action=apply]").click()
    expect(m).to_have_attribute("data-dm-cf-mode", "manage")
    p = t5.enregistrer_et_lire(page, pid)
    regles = tab(p, eid)["style"]["conditionalRules"]
    assert [x["type"] for x in regles] == ["threshold"], regles
    assert tab(p, eid)["excelLink"]["identity"] == "position"


def test_d5_colonne_modifiee_confirmation_obligatoire(page, env):
    fichier, pid, eid, p = _position(page, env, "D5v211.xlsx")
    _classeur(str(fichier), [(n, v, pf, 7) for n, v, pf in _base()], colonnes=("Fonds", "VL", "Performance", "Encours"))   # colonne ajoutée
    ligne = actualiser_dialogue(page)
    expect(ligne.locator("input[type=checkbox]")).not_to_be_checked()
    expect(page.locator("[data-validate]")).to_be_disabled()
    avert = ligne.locator(".dm-xl-diff__warn").inner_text()
    assert "colonnes : 3 → 4" in avert and "ne peut pas savoir où" in avert, avert
    ligne.locator("input[type=checkbox]").check()
    expect(page.locator("[data-validate]")).to_be_enabled()
    valider(page)
    p = t5.enregistrer_et_lire(page, pid)
    assert len(tab(p, eid)["content"]["columns"]) == 4
