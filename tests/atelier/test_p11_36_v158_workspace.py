"""P11-36 — PATCH FINANCIER V158 dans le VRAI Workspace (faux DataLoader quotidien synthétique) : exclusion des séries de taux (D1), détection
d'une révision historique par le Contrôle des automatisations (D4, composants, comparaison, change), période fixe sans faux signal,
compatibilité d'un benchmark V156 (sans empreinte), conservation des dernières valeurs en cas d'échec d'actualisation.
Variable TRAME_P1136_PREUVES : dossier de captures (facultatif)."""
from __future__ import annotations

import json
import os
from pathlib import Path

from playwright.sync_api import expect

import faux_dataloader_benchmark as faux
from test_p11_36_benchmark_workspace import (  # noqa: F401  (fixtures et utilitaires partagés)
    ACT1, ACT2, FX, OBL, USA, ajouter, attendre_apercu, choisir_serie, composer, confirmer, dlg, enregistrer, etat_propre, graphique, inserer_rapidement, ouvrir, ouvrir_donnees,
    ouvrir_fenetre, periode_fixe, points, preuve, projet, statuts, trame)


def bm_de(page, pid):
    return graphique(projet(page, pid))["content"]["benchmark"]


def message(statuts_, morceau):
    return [x for x in statuts_ if morceau in x["message"]]


# --- D1 : exclusion des séries de taux dans la fenêtre, confirmation explicite si la nature est non vérifiée ------------
def test_d1_interface_taux_exclus_et_confirmation_explicite(ouvrir):
    page, pid = ouvrir()
    ouvrir_fenetre(page)
    dlg(page).locator("[data-act=add]").click()
    choisir_serie(page, "Taux OAT", "bm_taux|TX10|PX_LAST")
    dialogue = dlg(page)
    expect(dialogue.get_by_role('alert')).to_contain_text('taux')
    expect(dialogue.locator('.dm-bm-foot [data-act=apply]')).to_be_disabled()
    page.keyboard.press('Escape')
    choisir_serie(page, "Total Return", "bm_actions|TRI|PX_LAST")
    dialogue.locator('#dm-bm-effective').select_option("EUR")
    dialogue.locator('#dm-bm-nature').select_option("unknown")
    dialogue.locator('#dm-bm-explicit').check()
    expect(dialogue.locator('.dm-bm-foot [data-act=apply]')).to_be_disabled()
    preuve(page, "v158_01_confirmation_nature_non_verifiee")
    dialogue.locator('#dm-bm-level').check()
    dialogue.locator('#dm-bm-explicit').check()
    expect(dialogue.locator('.dm-bm-foot [data-act=apply]')).to_be_enabled()
    dialogue.locator('.dm-bm-foot [data-act=apply]').click()
    attendre_apercu(page)
    expect(dialogue.locator('[data-zone=warns]')).to_contain_text('non vérifiée automatiquement')
    dialogue.locator('[data-act=pick-compare]').click()
    choisir_serie(page, "Taux OAT", "bm_taux|TX10|PX_LAST")
    expect(dialogue.get_by_role('alert')).to_contain_text('taux')
    expect(dialogue.locator('.dm-bm-foot [data-act=apply]')).to_be_disabled()
    page.keyboard.press('Escape')
    page.keyboard.press('Escape')
    dialogue.locator('.dm-bm-foot [data-act=apply]').click()
    p = enregistrer(page, pid)
    comp = graphique(p)["content"]["benchmark"]["components"][0]
    assert comp["nature"] == "unknown" and comp["levelConfirmed"] is True
    ouvrir_donnees(page)
    expect(page.locator("[data-dm-benchmark-panel]")).to_contain_text("Nature non vérifiée")
    # déclarer la nature supprime la confirmation devenue inutile
    page.locator("[data-dm-benchmark-panel]").get_by_role("button", name="Modifier la composition").click()
    dlg(page).locator('[data-meta="0"]').click()
    expect(dlg(page).locator('#dm-bm-level')).to_be_visible()
    confirmer(page, nature="total")
    attendre_apercu(page)
    dlg(page).locator(".dm-bm-foot [data-act=apply]").click()
    comp2 = graphique(enregistrer(page, pid))["content"]["benchmark"]["components"][0]
    assert comp2["nature"] == "total" and "levelConfirmed" not in comp2


# --- D4 : révision historique détectée par le Contrôle des automatisations -------------------------------------------------
def test_d4_controle_revision_intermediaire_composant_comparaison_et_change(ouvrir):
    page, pid = ouvrir()
    ouvrir_fenetre(page)
    composer(page)
    attendre_apercu(page)
    dlg(page).locator(".dm-bm-foot [data-act=apply]").click()
    p = enregistrer(page, pid)
    bm = graphique(p)["content"]["benchmark"]
    assert {x["status"] for x in statuts(page, pid)} == {"ok"}
    suivies = {r["seriesId"]: r for r in bm["calc"]["components"] + bm["calc"]["others"]}
    assert set(suivies) == {ACT1, USA, OBL, FX} and all(r["fp"] for r in suivies.values())
    milieu = points(graphique(p))[len(points(graphique(p))) // 2]["x"]
    # une observation INTERMÉDIAIRE est révisée : dernière observation et dernière valeur inchangées, le Contrôle doit passer au rouge
    for ticker, morceau in (("ACT1", "· ACT1"), ("USA", "· USA"), ("OBL", "· OBL"), ("EURUSD", "· EURUSD")):
        faux.ETAT["revision"] = (ticker, milieu, 1.05)
        assert faux.niveaux(ticker)[-1][1] == next(r["lastValue"] for r in suivies.values() if r["seriesId"].split("|")[1] == ticker)
        st = statuts(page, pid)
        rouges = [x for x in st if x["status"] == "error" and x["label"].endswith(morceau)]
        assert rouges and "révisé" in rouges[0]["message"], (ticker, st)
        assert not [x for x in st if x["status"] == "ok" and x["label"].endswith(morceau)]
    preuve(page, "v158_02_revision_detectee")
    # avant la base : aucun effet (observation inutilisée)
    faux.ETAT["revision"] = ("ACT1", "2025-06-02", 1.05)
    assert {x["status"] for x in statuts(page, pid)} == {"ok"}
    # le recalcul intègre la donnée révisée : l'empreinte est renouvelée, le Contrôle repasse au vert
    faux.ETAT["revision"] = ("ACT1", milieu, 1.05)
    ouvrir_donnees(page)
    page.locator("[data-dm-benchmark-panel]").get_by_role("button", name="Recalculer le benchmark").click()
    page.wait_for_timeout(500)   # le recalcul démarre (bouton désactivé), puis se termine (bouton réactivé)
    page.wait_for_function("() => { const b = document.querySelector('[data-dm-benchmark-panel] [data-act=refresh]'); return !!b && !b.disabled; }", timeout=15000)
    p2 = enregistrer(page, pid)
    nouvelle = {r["seriesId"]: r for r in graphique(p2)["content"]["benchmark"]["calc"]["components"]}[ACT1]
    assert nouvelle["fp"] != suivies[ACT1]["fp"]
    assert {x["status"] for x in statuts(page, pid)} == {"ok"}


def inserer_fixe(page, pid):
    ouvrir_fenetre(page)
    ajouter(page, "Alpha", ACT1)
    periode_fixe(page, "2025-06-02", "2025-12-31")
    attendre_apercu(page)
    dlg(page).locator(".dm-bm-foot [data-act=apply]").click()
    return enregistrer(page, pid)


def test_d4_periode_fixe_aucune_observation_posterieure_ne_declenche_de_peremption(ouvrir):
    page, pid = ouvrir()
    inserer_fixe(page, pid)
    assert {x["status"] for x in statuts(page, pid)} == {"ok"}
    faux.ETAT["revision"] = ("ACT1", "2026-03-02", 1.5)                              # postérieure à la fin fixe : sans effet
    assert {x["status"] for x in statuts(page, pid)} == {"ok"}
    faux.ETAT["revision"] = ("ACT1", "2025-03-03", 1.5)                              # antérieure à la base : sans effet
    assert {x["status"] for x in statuts(page, pid)} == {"ok"}
    faux.ETAT["revision"] = ("ACT1", "2025-09-01", 1.5)                              # dans la période : détectée
    st = statuts(page, pid)
    assert {x["status"] for x in st} == {"error"} and "révisé" in st[0]["message"]
    faux.ETAT["revision"] = None
    faux.ETAT["panne"] = {"ACT1"}                                                    # une période fixe ne masque jamais une erreur de lecture
    assert {x["status"] for x in statuts(page, pid)} == {"error"}


# --- compatibilité V156 : rechargement, valeurs conservées, recalcul demandé ----------------------------------------------------
def test_ancien_benchmark_v156_recharge_valeurs_conservees_recalcul_demande(ouvrir):
    page, pid = ouvrir()
    p = inserer_rapidement(page, pid)
    avant = points(graphique(p))
    # même projet, mais dans l'état exact de V156 : aucune empreinte dans la trace du calcul
    ancien = json.loads(json.dumps(p))
    for r in graphique(ancien)["content"]["benchmark"]["calc"]["components"] + graphique(ancien)["content"]["benchmark"]["calc"].get("others", []):
        for cle in ("from", "to", "n", "fp"):
            r.pop(cle, None)
    rep = page.evaluate("""async ([id, projet, base]) => { const r = await fetch('api/projets/' + id, {method: 'PUT', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({projet, auteur: 'Test', base})}); return [r.status, await r.text()]; }""", [pid, ancien, p["trame"]["revision"]])
    assert rep[0] == 200, rep[1][:300]
    page.reload()                                                                   # F5 : rechargement du projet V156
    page.wait_for_selector(".dm-workspace-slide")
    p2 = projet(page, pid)
    assert points(graphique(p2)) == avant                                           # valeurs enregistrées conservées
    st = statuts(page, pid)
    assert {x["status"] for x in st} == {"warning"} and "Calcul ancien" in st[0]["message"]    # jamais vert sans empreinte, pas non plus rouge
    ouvrir_donnees(page)
    panneau = page.locator("[data-dm-benchmark-panel]")
    expect(panneau.locator("[data-bm-status]")).to_have_attribute("data-bm-status", "perimee")
    expect(panneau).to_contain_text("Intégrité historique non certifiée")
    preuve(page, "v158_03_benchmark_v156_a_recalculer")
    panneau.get_by_role("button", name="Recalculer le benchmark").click()
    page.wait_for_function("() => document.querySelector('[data-dm-benchmark-panel] [data-bm-status]').getAttribute('data-bm-status') === 'a_jour'", timeout=15000)
    p3 = enregistrer(page, pid)
    assert all(r.get("fp") for r in graphique(p3)["content"]["benchmark"]["calc"]["components"])
    assert {x["status"] for x in statuts(page, pid)} == {"ok"}


# --- échec d'actualisation : dernières valeurs valides conservées (non-régression V156) -----------------------------------------
def test_echec_d_actualisation_conserve_les_dernieres_valeurs_valides(ouvrir):
    page, pid = ouvrir()
    p = inserer_rapidement(page, pid)
    avant, bm = points(graphique(p)), graphique(p)["content"]["benchmark"]
    faux.ETAT["cache"] = 0
    faux.ETAT["panne"] = {"ACT2"}
    ouvrir_donnees(page)
    panneau = page.locator("[data-dm-benchmark-panel]")
    panneau.get_by_role("button", name="Recalculer le benchmark").click()
    expect(panneau.locator("[data-bm-status]")).to_have_attribute("data-bm-status", "erreur", timeout=15000)
    expect(panneau.locator("[data-bm-status]")).to_contain_text("Dernières valeurs validées conservées")
    p2 = enregistrer(page, pid)
    assert points(graphique(p2)) == avant and graphique(p2)["content"]["benchmark"] == bm
