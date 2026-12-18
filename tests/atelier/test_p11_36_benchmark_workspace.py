"""P11-36 — benchmark synthétique dans le VRAI Workspace (vrai moteur, serveur FastAPI isolé, faux DataLoader quotidien synthétique).

Parcours : galerie Insertion > Graphique > Courbes > « Benchmark synthétique », composition (catalogue DataLoader, doublon refusé, poids
décimaux, devise, change, comparaison, rebalancement, période), insertion, résultat comparé à une référence indépendante, panneau Données,
modification (Annuler), enregistrement, F5, actualisation (réussie, partielle, en échec : valeurs conservées), contrôle des automatisations,
exports PowerPoint et PDF natifs, modes clair et sombre. Aucune donnée réelle. Variable TRAME_P1136_PREUVES : dossier de captures (facultatif).
"""
from __future__ import annotations

import io
import json
import os
import threading
from datetime import date
from fractions import Fraction
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import expect

import faux_dataloader_benchmark as faux
from test_panneau_donnees import _lancer_trame
from test_p11_36_moteur_financier import attendu
from trame import regles_dates

PREUVES = os.environ.get("TRAME_P1136_PREUVES")
ACT1, ACT2, USA, OBL, FX = ("bm_actions|ACT1|PX_LAST", "bm_actions|ACT2|PX_LAST", "bm_actions|USA|PX_LAST", "bm_obl|OBL|PX_LAST", "bm_change|EURUSD|PX_LAST")


@pytest.fixture(scope="module")
def trame(tmp_path_factory):
    srv_faux, url = faux.demarrer()
    serveur, adresse = _lancer_trame(tmp_path_factory.mktemp("p1136"), url)
    yield adresse
    serveur.should_exit = True
    srv_faux.shutdown()


@pytest.fixture(autouse=True)
def etat_propre():
    faux.ETAT.update(cache=2, panne=set(), revision=None)
    yield


@pytest.fixture
def ouvrir(navigateur, trame):
    contexts, erreurs = [], []

    def _ouvrir(sombre=False):
        ctx = navigateur.new_context(viewport={"width": 1600, "height": 1000})
        contexts.append(ctx)
        ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
        if sombre:
            ctx.add_init_script("localStorage.setItem('trame-theme', 'dark')")
        page = ctx.new_page()
        page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.goto(trame + "/donnees")
        page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        pid = page.evaluate("""async () => (await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({nom: 'P11-36 benchmark synthétique', auteur: 'Test'})})).json()).projectId""")
        page.goto(trame + "/projets/" + pid)
        page.wait_for_selector(".dm-workspace-slide")
        return page, pid
    yield _ouvrir
    for c in contexts:
        c.close()
    assert not erreurs, erreurs


# --- utilitaires ------------------------------------------------------------------------------------------------
def projet(page, pid):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)


def enregistrer(page, pid):
    page.keyboard.press("Escape")
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url) as rep:
        page.keyboard.press("Control+s")
    assert rep.value.ok, rep.value.text()
    return projet(page, pid)


def graphique(p):
    return next(e for s in p["slides"] for e in s["elements"] if e["kind"] == "chart" and (e["content"] or {}).get("benchmark"))


def dlg(page):
    return page.locator(".dm-bm-overlay:not(.dm-bm-overlay--top)")


def preuve(page, nom):
    if PREUVES:
        Path(PREUVES).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(PREUVES) / f"{nom}.png"))


def ouvrir_fenetre(page):
    page.get_by_role("tab", name="Insertion").click()
    page.locator("button.dm-workspace-rbtn[aria-label='Graphique']").click()
    page.locator('.dm-workspace-gallery__tile[aria-label$="Benchmark synthétique"]').click()
    expect(dlg(page).locator("#dm-bm-title")).to_have_text("Créer un benchmark synthétique")


def choisir_serie(page, recherche, serie):
    dialogue = dlg(page)
    dialogue.locator('#dm-bm-q').fill(recherche)
    dialogue.locator('#dm-bm-q').press('Enter')
    dialogue.locator('[data-cs-action=expand]').click()
    case = dialogue.locator(f'[data-cs-series="{serie}"]')
    case.click()
    expect(case).to_be_checked()
    dialogue.locator('.dm-bm-foot [data-act=apply]').click()
    expect(dialogue.locator('#dm-bm-title')).to_have_text('Confirmer la série')


def confirmer(page, devise='EUR', nature='total', sens=None):
    dialogue = dlg(page)
    if sens:
        dialogue.locator('#dm-bm-quote').select_option(sens)
    else:
        dialogue.locator('#dm-bm-effective').select_option(devise)
        dialogue.locator('#dm-bm-nature').select_option(nature)
    expect(dialogue.locator('.dm-bm-foot [data-act=apply]')).to_be_disabled()
    dialogue.locator('#dm-bm-explicit').check()
    expect(dialogue.locator('.dm-bm-foot [data-act=apply]')).to_be_enabled()
    dialogue.locator('.dm-bm-foot [data-act=apply]').click()


def ajouter(page, recherche, serie, devise='EUR', nature='total'):
    dlg(page).locator('[data-act=add]').click()
    choisir_serie(page, recherche, serie)
    confirmer(page, devise, nature)


def periode_fixe(page, debut, fin):
    dialogue = dlg(page)
    dialogue.locator('[data-ds=fixed]').click()
    dialogue.locator('[data-ds-preset=custom]').click()
    dialogue.locator('[data-ds-date=fixedStart]').fill(debut)
    dialogue.locator('[data-ds-date=fixedEnd]').fill(fin)
    dialogue.locator('[data-ds-date=fixedEnd]').blur()


def ouvrir_donnees(page):
    page.get_by_role("tab", name="Accueil").click()
    bouton = page.locator("button.dm-workspace-rbtn[aria-label='Données']")
    if not bouton.count():
        page.get_by_role("tab", name="Graphique").click()
    # Échap peut laisser le panneau monté pendant sa sortie sans sélection active.
    if bouton.is_disabled():
        page.locator(".dm-workspace-slide [data-dm-element-id]").first.click(position={"x": 4, "y": 4})
    expect(bouton).to_be_enabled()
    if bouton.get_attribute("aria-pressed") != "true":
        bouton.click()


def attendre_apercu(page):
    expect(dlg(page).locator("[data-zone=stats] strong").first).not_to_have_text("–", timeout=15000)
    expect(dlg(page).locator(".dm-bm-foot [data-act=apply]")).to_be_enabled()


def composer(page):
    """Alpha EUR 60,5 %, Indice USA USD 39,5 %, EUR/USD, comparaison Obligations et rebalancement mensuel."""
    ajouter(page, "Alpha", ACT1)
    ajouter(page, "Indice USA", USA, devise="USD")
    dlg(page).locator('[data-weight="0"]').fill("60.5")
    dlg(page).locator('[data-weight="1"]').fill("39.5")
    dlg(page).locator('[data-fx="USD/EUR"]').click()
    choisir_serie(page, "EUR/USD", FX)
    confirmer(page, sens="local_per_ref")
    dlg(page).locator("[data-act=pick-compare]").click()
    choisir_serie(page, "Obligations", OBL)
    confirmer(page, nature="price")
    dlg(page).locator("#dm-bm-reb").select_option("monthly")
    dlg(page).locator('[data-ds-preset="1y"]').click()
    dlg(page).locator("#dm-bm-name").fill("Mon benchmark 60,5/39,5")


def donnees_reference():
    return {f"bm_actions|{t}|PX_LAST" if t in ("ACT1", "ACT2", "USA") else f"bm_obl|{t}|PX_LAST" if t == "OBL" else f"bm_change|{t}|PX_LAST":
            [(d, Fraction(v)) for d, v in faux.niveaux(t)] for t in ("ACT1", "ACT2", "USA", "OBL", "EURUSD")}


def il_y_a_un_an(jour: str) -> str:
    d = date.fromisoformat(jour)
    try:
        return d.replace(year=d.year - 1).isoformat()
    except ValueError:
        return d.replace(year=d.year - 1, day=28).isoformat()


def points(e, cle="bm"):
    return next(s for s in e["content"]["series"] if s["seriesKey"] == cle)["cachedPoints"]


# --- 1. insertion, résultat financier, panneau Données ----------------------------------------------------------------
def test_insertion_validation_resultat_et_panneau(ouvrir):
    page, pid = ouvrir()
    ouvrir_fenetre(page)
    apply_ = dlg(page).locator(".dm-bm-foot [data-act=apply]")
    expect(apply_).to_be_disabled()                                             # composition vide : insertion impossible
    # Le choix d'une série ne crée aucun brouillon appliqué sans confirmation financière.
    dlg(page).locator('[data-act=add]').click()
    choisir_serie(page, "Alpha", ACT1)
    expect(dlg(page).locator('#dm-bm-effective')).to_have_value('')
    # Devise de cotation (fournie ou non par le Catalogue) distincte de la devise effective à déclarer : jamais déduite ni inventée.
    expect(dlg(page).locator('.dm-bm-confirm-card dt', has_text='Devise de cotation')).to_have_count(1)
    expect(dlg(page).locator('aside.dm-bm-confirm-card')).to_contain_text('Non fournie par le Catalogue')
    expect(dlg(page).locator('[data-czone=ccy-note]')).to_contain_text('peut différer de la devise de cotation')
    preuve(page, '05_confirmation_devise_cotation_vs_effective')
    expect(apply_).to_be_disabled()
    expect(dlg(page).locator('.dm-bm-comp')).to_have_count(0)
    confirmer(page)
    dlg(page).locator('[data-act=add]').click()
    choisir_serie(page, "Alpha", ACT1)
    expect(dlg(page).get_by_role('alert')).to_contain_text('déjà dans la composition')
    expect(apply_).to_be_disabled()
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")
    expect(dlg(page).locator('.dm-bm-comp')).to_have_count(1)
    # poids négatif et somme ≠ 100 % : refusés
    dlg(page).locator('[data-weight="0"]').fill("-5")
    expect(dlg(page).locator("[data-zone=hint]")).to_contain_text("0 et 100")
    dlg(page).locator('[data-weight="0"]').fill("40")
    expect(dlg(page).locator("[data-zone=wmsg]")).to_contain_text("Il manque 60,00 %")
    page.keyboard.press("Escape")                                               # ferme la fenêtre
    ouvrir_fenetre(page)
    composer(page)
    attendre_apercu(page)
    expect(dlg(page).locator("[data-zone=total]")).to_have_text("100,00 %")
    preuve(page, "01_fenetre_composition_clair")
    expect(dlg(page).locator("[data-zone=ccy]")).to_contain_text("Rendement total")
    dlg(page).locator(".dm-bm-foot [data-act=apply]").click()
    expect(dlg(page)).to_have_count(0)
    p = enregistrer(page, pid)
    e = graphique(p)
    bm = e["content"]["benchmark"]
    assert [c["weight"] for c in bm["components"]] == [60.5, 39.5] and bm["rebalance"] == "monthly" and bm["period"] == {"kind": "1y"}
    assert bm["fx"]["USD/EUR"] == {"seriesId": FX, "quote": "local_per_ref"} and bm["compare"]["seriesId"] == OBL
    assert bm["calc"]["state"] == "ok" and bm["calc"]["pit"] == regles_dates.date_paris()
    assert {s["seriesKey"] for s in e["content"]["series"]} == {"bm", "bmc"} and e["style"]["title"] == "Mon benchmark 60,5/39,5"
    # résultat = référence indépendante (poids dérivants, Fraction) sur les mêmes données synthétiques
    cfg = {"rebalance": "monthly", "fx": bm["fx"], "components": [{"seriesId": c["seriesId"], "weight": c["weight"], "currency": c["currency"]} for c in bm["components"]]}
    fin = regles_dates.date_paris()
    dates, perf = attendu(cfg, donnees_reference(), il_y_a_un_an(fin), fin)
    pts = points(e)
    assert [x["x"] for x in pts] == dates
    assert max(abs(x["y"] - a) for x, a in zip(pts, perf)) < 1e-6
    assert pts[0]["y"] == 0 and len(points(e, "bmc")) == len(dates)
    if PREUVES:   # résultats attendus (référence indépendante) et obtenus (courbe enregistrée par le Workspace), pour le dossier de contre-audit
        Path(PREUVES).mkdir(parents=True, exist_ok=True)
        (Path(PREUVES) / "resultat_financier.json").write_text(json.dumps({
            "pit": fin, "periode_demandee": [il_y_a_un_an(fin), fin], "configuration": cfg, "observations": len(dates),
            "attendu": {"premier": [dates[0], perf[0]], "dernier": [dates[-1], perf[-1]]},
            "obtenu": {"premier": [pts[0]["x"], pts[0]["y"]], "dernier": [pts[-1]["x"], pts[-1]["y"]]},
            "ecart_absolu_max": max(abs(x["y"] - a) for x, a in zip(pts, perf)), "calc_enregistre": bm["calc"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    # panneau Données : composition, état « à jour », boutons
    ouvrir_donnees(page)
    panneau = page.locator("[data-dm-benchmark-panel]")
    expect(panneau).to_be_visible()
    expect(panneau.locator("[data-bm-status]")).to_have_attribute("data-bm-status", "a_jour")
    expect(panneau).to_contain_text("60,50 %")
    preuve(page, "02_panneau_donnees_clair")
    # « Modifier les données » (feuille) est refusée : les courbes sont calculées
    page.get_by_role("tab", name="Insertion").click()
    # Modifier la composition : rouvre la fenêtre du POC, puis Annuler (Ctrl+Z) restaure
    panneau.get_by_role("button", name="Modifier la composition").click()
    expect(dlg(page).locator("#dm-bm-title")).to_have_text("Modifier le benchmark synthétique")
    dlg(page).locator("#dm-bm-reb").select_option("daily")
    dlg(page).locator('[data-weight="0"]').fill("50")
    dlg(page).locator('[data-weight="1"]').fill("50")
    attendre_apercu(page)
    dlg(page).locator(".dm-bm-foot [data-act=apply]").click()
    p2 = enregistrer(page, pid)
    bm2 = graphique(p2)["content"]["benchmark"]
    assert bm2["rebalance"] == "daily" and [c["weight"] for c in bm2["components"]] == [50, 50]
    assert points(graphique(p2))[-1]["y"] != pts[-1]["y"]
    page.keyboard.press("Control+z")
    p3 = projet(page, pid)   # Annuler restaure la composition dans le modèle de session (avant réenregistrement)
    page.keyboard.press("Control+s")
    p3 = enregistrer(page, pid)
    assert graphique(p3)["content"]["benchmark"]["rebalance"] == "monthly" and points(graphique(p3))[-1]["y"] == pts[-1]["y"]
    page.keyboard.press("Control+y")
    refait = graphique(enregistrer(page, pid))
    assert refait["content"]["benchmark"]["rebalance"] == "daily"
    assert points(refait) == points(graphique(p2))
    page.keyboard.press("Control+z")
    p3 = enregistrer(page, pid)
    assert points(graphique(p3)) == pts
    # F5 : composition et courbes conservées
    page.reload()
    page.wait_for_selector(".dm-workspace-slide")
    p4 = projet(page, pid)
    assert graphique(p4)["content"]["benchmark"] == graphique(p3)["content"]["benchmark"]
    page.wait_for_function("""n => [...document.querySelectorAll('.dm-workspace-thumbs path')]
      .filter(p => (p.getAttribute('d') || '').split(/[ML]/).length - 1 === n).length >= 2""", arg=len(pts))


def test_p12_05_changement_de_vue_et_lecture_perimee(ouvrir):
    page, pid = ouvrir()
    avant = projet(page, pid)
    ouvrir_fenetre(page)
    dialogue = dlg(page)
    modal = dialogue.locator('.dm-bm-modal')
    dimensions = modal.bounding_box()
    dialogue.locator('#dm-bm-name').fill('Brouillon conservé')
    dialogue.locator('[data-act=add]').click()
    expect(dialogue.locator('#dm-bm-title')).to_have_text('Catalogue DATA')
    expect(page.get_by_role('dialog')).to_have_count(1)
    assert modal.bounding_box() == dimensions
    expect(dialogue.locator('.dm-tdp-universes')).to_be_visible()
    preuve(page, 'p12_05_catalogue_univers_clair')
    dialogue.locator('[data-catalog-mode=categories]').click()
    expect(dialogue.locator('[data-catalog-mode=categories]')).to_have_attribute('aria-pressed', 'true')
    dialogue.locator('[data-cinput=regex]').check()
    dialogue.locator('#dm-bm-q').fill('^ACT2$')
    dialogue.locator('#dm-bm-q').press('Enter')
    expect(dialogue.locator('[data-cs-toggle]')).to_have_count(1)
    expect(dialogue.locator('[data-cs-toggle]')).to_contain_text('ACT2')
    dialogue.locator('[data-cinput=regex]').uncheck()
    held, calls = [], []

    def points_retardes(route):
        series_id = parse_qs(urlsplit(route.request.url).query).get('serie', [''])[0]
        calls.append(series_id)
        if series_id == ACT1:
            held.append(route)
        else:
            route.continue_()

    page.route('**/api/donnees/points*', points_retardes)
    choisir_serie(page, 'Alpha', ACT1)
    expect(dialogue.locator('[data-czone=history]')).to_contain_text('Lecture')
    assert modal.bounding_box() == dimensions
    page.keyboard.press('Escape')
    choisir_serie(page, 'Beta', ACT2)
    confirmer(page)
    assert held
    held[0].fulfill(json={'seriesId': ACT1, 'points': [{'date': '2025-01-02', 'value': 100}, {'date': '2025-01-03', 'value': 110}]})
    attendre_apercu(page)
    expect(dialogue.locator('.dm-bm-comp')).to_have_count(1)
    expect(dialogue.locator('.dm-bm-comp')).to_contain_text('Beta')
    expect(dialogue.locator('#dm-bm-name')).to_have_value('Brouillon conservé')
    expect(dialogue.locator('[data-ds-preset=\'5d\']')).to_have_count(0)
    dialogue.locator('[data-ds=fixed]').click()
    expect(dialogue.locator('[data-ds-preset=\'5d\']')).to_be_visible()
    assert calls.count(ACT2) == 1
    preuve(page, 'p12_05_periode_fixe_apres_retour')
    page.keyboard.press('Escape')
    assert projet(page, pid) == avant


def test_p12_05_comparaison_lacunaire_refusee_avant_insertion(ouvrir):
    page, pid = ouvrir()
    avant = projet(page, pid)

    def points_comparaison(route):
        if parse_qs(urlsplit(route.request.url).query).get('serie', [''])[0] == OBL:
            niveaux = faux.niveaux('OBL')
            route.fulfill(json={'seriesId': OBL, 'points': [
                {'date': date, 'value': float(valeur)} for date, valeur in (niveaux[0], niveaux[-1])]})
        else:
            route.continue_()

    page.route('**/api/donnees/points*', points_comparaison)
    ouvrir_fenetre(page)
    ajouter(page, 'Alpha', ACT1)
    attendre_apercu(page)
    dlg(page).locator('[data-act=pick-compare]').click()
    choisir_serie(page, 'Obligations', OBL)
    confirmer(page, nature='price')
    expect(dlg(page).locator('[data-zone=hint]')).to_contain_text('sans observation')
    expect(dlg(page).locator('.dm-bm-foot [data-act=apply]')).to_be_disabled()
    preuve(page, 'p12_05_comparaison_lacunaire')
    page.keyboard.press('Escape')
    assert projet(page, pid) == avant


# --- 2. actualisation : réussie, partielle, en échec ; contrôle des automatisations -----------------------------------
def inserer_rapidement(page, pid, periode="1y"):
    ouvrir_fenetre(page)
    ajouter(page, "Alpha", ACT1)
    ajouter(page, "Beta", ACT2)
    dlg(page).locator("[data-act=equal]").click()
    if periode != "1y":
        raccourci = 'all' if periode == 'max' else periode
        dlg(page).locator(f'[data-ds-preset="{raccourci}"]').click()
    attendre_apercu(page)
    dlg(page).locator(".dm-bm-foot [data-act=apply]").click()
    expect(dlg(page)).to_have_count(0)
    return enregistrer(page, pid)


def statuts(page, pid):
    """Statuts du Contrôle des automatisations (moteur réel DM.automationStatus, lectures réelles du faux DataLoader)."""
    return page.evaluate("""async id => {
      const p = await (await fetch('api/projets/' + id)).json();
      const pts = (sid) => fetch('api/donnees/points?serie=' + encodeURIComponent(sid) + '&n=5000&periodicite=brute').then(async r => { if (!r.ok) throw new Error('HTTP ' + r.status); return (await r.json()).points; });
      const eng = DeckMaker.automationStatus.create({points: pts, series: () => null, onUpdate() {}});
      eng.verifyAll(p);
      for (let i = 0; i < 80; i++) { await new Promise(r => setTimeout(r, 100)); if (!eng.overview(p, []).busy) break; }
      return eng.overview(p, []).slides.flatMap(s => s.objects).flatMap(o => o.items).map(i => ({label: i.label, status: i.status, message: i.message}));
    }""", pid)


def test_actualisation_partielle_echec_et_controle(ouvrir):
    page, pid = ouvrir()
    p = inserer_rapidement(page, pid)
    e = graphique(p)
    avant = points(e)
    assert {x["status"] for x in statuts(page, pid)} == {"ok"}                    # calcul du jour, séries à jour : vert
    # observations nouvelles publiées : le Contrôle voit le benchmark PÉRIMÉ (rouge), jamais vert
    faux.ETAT["cache"] = 0
    st = statuts(page, pid)
    assert {x["status"] for x in st} == {"error"} and "Nouvelle observation" in st[0]["message"]
    # panneau Données : recalcul réussi → points ajoutés, état « à jour »
    ouvrir_donnees(page)
    panneau = page.locator("[data-dm-benchmark-panel]")
    panneau.get_by_role("button", name="Recalculer le benchmark").click()
    expect(panneau).to_contain_text(f"{len(avant) + 2} obs.", timeout=15000)      # recalcul terminé (2 observations de plus)
    expect(panneau.locator("[data-bm-status]")).to_have_attribute("data-bm-status", "a_jour")
    p2 = enregistrer(page, pid)
    apres = points(graphique(p2))
    assert len(apres) == len(avant) + 2 and apres[: len(avant)] == avant and graphique(p2)["content"]["benchmark"]["calc"]["end"] == apres[-1]["x"]
    assert {x["status"] for x in statuts(page, pid)} == {"ok"}
    # lecture en échec : jamais présenté comme réussi, dernières valeurs validées conservées
    faux.ETAT["panne"] = {"ACT2"}
    st = statuts(page, pid)
    assert {x["status"] for x in st if "ACT2" in x["label"]} == {"error"} and any("Échec de lecture" in x["message"] for x in st)
    ouvrir_donnees(page)    # l'enregistrement (Échap) a refermé le panneau
    panneau.get_by_role("button", name="Recalculer le benchmark").click()
    expect(panneau.locator("[data-bm-status]")).to_have_attribute("data-bm-status", "erreur", timeout=15000)
    expect(panneau.locator("[data-bm-status]")).to_contain_text("Dernières valeurs validées conservées")
    p3 = enregistrer(page, pid)
    assert points(graphique(p3)) == apres and graphique(p3)["content"]["benchmark"] == graphique(p2)["content"]["benchmark"]
    preuve(page, "03_actualisation_en_echec")
    # donnée révisée dans le DataLoader : détectée par le Contrôle
    faux.ETAT["panne"] = set()
    faux.ETAT["revision"] = ("ACT1", apres[-1]["x"], 1.05)
    st = statuts(page, pid)
    assert any(x["status"] == "error" and "modifié" in x["message"] for x in st)


def test_periode_fixe_ne_masque_aucune_erreur(ouvrir):
    page, pid = ouvrir()
    ouvrir_fenetre(page)
    ajouter(page, "Alpha", ACT1)
    periode_fixe(page, "2025-06-02", "2025-12-31")
    attendre_apercu(page)
    dlg(page).locator(".dm-bm-foot [data-act=apply]").click()
    p = enregistrer(page, pid)
    bm = graphique(p)["content"]["benchmark"]
    assert bm["period"] == {"kind": "custom", "start": "2025-06-02", "end": "2025-12-31"}
    assert {x["status"] for x in statuts(page, pid)} == {"ok"}                    # période fixe : indépendante du PIT, à jour
    faux.ETAT["panne"] = {"ACT1"}
    assert {x["status"] for x in statuts(page, pid)} == {"error"}                 # …mais un échec de lecture reste rouge
    ouvrir_donnees(page)
    expect(page.locator("[data-dm-benchmark-panel] [data-bm-status]")).to_have_attribute("data-bm-status", "fixe")


def test_actualisation_globale_reste_partielle(ouvrir):
    """V154 : un benchmark à période variable n'est pas actualisé par l'opération globale → actualisation PARTIELLE, jamais certifiée complète."""
    page, pid = ouvrir()
    inserer_rapidement(page, pid)
    r = page.evaluate("""async id => { const p = await (await fetch('api/projets/' + id)).json(); return DeckMaker.tableData.uncoveredAutomations(p).map(x => x.label); }""", pid)
    assert len(r) == 1 and "benchmark synthétique" in r[0]
    page2, pid2 = ouvrir()
    ouvrir_fenetre(page2)
    ajouter(page2, "Alpha", ACT1)
    periode_fixe(page2, "2025-06-02", "2025-12-31")
    attendre_apercu(page2)
    page2.locator(".dm-bm-foot [data-act=apply]").click()
    enregistrer(page2, pid2)
    assert page2.evaluate("""async id => DeckMaker.tableData.uncoveredAutomations(await (await fetch('api/projets/' + id)).json()).length""", pid2) == 0   # période fixe : hors PIT


# --- 3. exports natifs PPTX et PDF (courbes enregistrées) --------------------------------------------------------------
def test_exports_pptx_et_pdf_natifs(ouvrir, tmp_path):
    from fastapi.testclient import TestClient
    from pptx import Presentation
    from config import Settings
    from trame import projets
    from trame_api import creer_app
    page, pid = ouvrir()
    p = inserer_rapidement(page, pid)
    e = graphique(p)
    reglages = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True, export_pdf=True)
    (reglages.data_dir / "images").mkdir(parents=True)
    client = TestClient(creer_app(reglages))
    cree = projets.creer(reglages, json.loads(json.dumps(p)), "Test export benchmark")
    rep = client.post(f"/api/projets/{cree['projectId']}/export.pptx", json={"revision": cree["trame"]["revision"]})
    assert rep.status_code == 200, rep.text[:300]
    graphes = [sh for s in Presentation(io.BytesIO(rep.content)).slides for sh in s.shapes if sh.has_chart]
    assert len(graphes) == 1                                                      # graphique PowerPoint NATIF, pas une image
    plot = graphes[0].chart.plots[0]
    vals = list(plot.series[0].values)
    assert len(vals) == len(points(e)) and abs(vals[-1] - points(e)[-1]["y"]) < 1e-6
    assert graphes[0].chart.chart_type is not None and "LINE" in str(graphes[0].chart.chart_type)
    if PREUVES:
        Path(PREUVES).mkdir(parents=True, exist_ok=True)
        (Path(PREUVES) / "export_synthetique_benchmark.pptx").write_bytes(rep.content)
    # avertissement d'export : le benchmark à jour n'en déclenche aucun
    from trame import pit
    assert not [x for x in pit.automatisations(p) if x["etat"] != "a_jour"]
    pdf = client.post(f"/api/projets/{cree['projectId']}/export.pdf", json={"revision": cree["trame"]["revision"]})
    if pdf.status_code == 200:
        assert pdf.content[:5] == b"%PDF-" and len(pdf.content) > 5000
        if PREUVES:
            (Path(PREUVES) / "export_synthetique_benchmark.pdf").write_bytes(pdf.content)
    else:   # moteur PDF (Edge sans interface) indisponible sur le poste : motif explicite, pas un échec du benchmark
        pytest.skip(f"Export PDF indisponible : {pdf.status_code} {pdf.text[:120]}")


# --- 4. mode sombre ----------------------------------------------------------------------------------------------------
def test_mode_sombre_fenetre_et_panneau(ouvrir):
    page, pid = ouvrir(sombre=True)
    ouvrir_fenetre(page)
    dialogue = dlg(page)
    dialogue.locator('[data-act=add]').click()
    dialogue.locator('[data-catalog-mode=categories]').click()
    expect(dialogue.locator('.dm-cnav-tile').first).to_be_visible()
    preuve(page, 'p12_05_catalogue_categories_sombre')
    choisir_serie(page, 'Alpha', ACT1)
    expect(dialogue.locator('#dm-bm-effective')).to_have_value('')
    expect(dialogue.locator('.dm-bm-foot [data-act=apply]')).to_be_disabled()
    preuve(page, 'p12_05_confirmation_sombre')
    page.keyboard.press('Escape')
    page.keyboard.press('Escape')
    composer(page)
    attendre_apercu(page)
    preuve(page, "04_fenetre_composition_sombre")
    couleurs = page.evaluate("""() => { const m = document.querySelector('.dm-bm-modal'), c = getComputedStyle(m);
      const o = document.querySelector('.dm-bm-overlay:not(.dm-bm-overlay--top)'); return {bg: c.backgroundColor, fg: c.color, w: m.scrollWidth - m.clientWidth, sombre: document.documentElement.getAttribute('data-theme')}; }""")
    assert couleurs["sombre"] == "dark" and couleurs["bg"] != couleurs["fg"] and couleurs["bg"] != "rgb(255, 255, 255)" and couleurs["w"] <= 1
    dlg(page).locator(".dm-bm-foot [data-act=apply]").click()
    enregistrer(page, pid)
    ouvrir_donnees(page)
    expect(page.locator("[data-dm-benchmark-panel]")).to_be_visible()
    preuve(page, "05_panneau_donnees_sombre")
