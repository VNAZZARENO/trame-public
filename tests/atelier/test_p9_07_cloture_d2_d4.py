"""Phase 9 batch 02 — clôture D2, D3, D4 de la sidebar Données des graphiques (vrai Workspace, Edge, faux DataLoader Phase 5).

D2 : la profondeur d'historique (choix rapide, nombre, unité, YTD, date précise) et la date de FIN restent indépendantes ;
     une fin fixe n'est changée que par le contrôle « À partir de quelle date ? ». Contrôle des dateRule ENREGISTRÉES et des
     dates des points réellement lus.
D3 : mini-grille des séries datées dans l'ordre chronologique (union des dates), correspondance date / valeur conservée ;
     catégories textuelles dans leur ordre d'origine.
D4 : un résultat calculé sur un contexte devenu obsolète (date du reporting annulée, réponse DataLoader tardive, autre graphique)
     n'est jamais validé.
"""
from __future__ import annotations

import pytest

import test_phase5_sidebar_donnees as t5
from test_p9_06_sidebar_graphiques import app, element, ouvrir_donnees, sidebar  # noqa: F401
from test_p9_07_catalogue_dates_graphiques import enregistrer, graphique, liaison, projet, relier, resultats, valider
from test_phase5_sidebar_donnees import trame  # noqa: F401


def regles(page, pid, eid, s1=None, s2=None, reporting=None):
    """Pose les liaisons / périodes des séries s1 et s2 du graphique (projet serveur), puis F5."""
    page.evaluate("""async ([id, eid, s1, s2, rep]) => { const p = await (await fetch('api/projets/' + id)).json();
      if (rep) p.reportingDate = rep;
      const e = p.slides[0].elements.find(x => x.elementId === eid);
      [[0, s1], [1, s2]].forEach(([i, cfg]) => { if (!cfg) return;
        const b = e.bindings.find(x => x.bindingId === e.content.series[i].bindingId);
        Object.assign(b, {seriesId: cfg.seriesId, universeId: 'fixture_fonds'}); if (cfg.dateRule) b.dateRule = cfg.dateRule; else delete b.dateRule; });
      const r = await fetch('api/projets/' + id, {method: 'PUT', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})}); if (!r.ok) throw new Error(await r.text()); }""",
                  [pid, eid, s1, s2, reporting])
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}']")


def ouvrir_dates(page, eid, rang=0):
    ouvrir_donnees(page, eid)
    sidebar(page).locator(".dm-cdp-choice").nth(rang).click()
    sidebar(page).locator("[data-act=dates]").click()
    page.wait_for_selector(".dm-cdp[data-step=dates]")


def changer(page, selecteur, valeur):
    champ = sidebar(page).locator(selecteur)
    champ.fill(valeur)
    champ.dispatch_event("change")


def derniere(page, pid, eid, cle):
    b, s = liaison(graphique(projet(page, pid), eid), cle)
    return b.get("dateRule"), s["cachedPoints"][0]["x"], s["cachedPoints"][-1]["x"], len(s["cachedPoints"])


FIXE = {"seriesId": "fixture_fonds|ZZF04 XX|NAV", "dateRule": {"kind": "offset", "n": 6, "unit": "months", "reference": "2026-06-30"}}
DYN = {"seriesId": "fixture_fonds|ZZF02 XX|NAV", "dateRule": {"kind": "offset", "n": 1, "unit": "years"}}


# ---------------------------------------------------------------- D2 ----------------------------------------------------

@pytest.mark.skip(reason="P10-25 : réglages par ligne (nombre, unité, date précise) de l'ancienne étape remplacés par le POC n°20 ; équivalents : test_p10_25_sidebar_dates_graphiques (bornes fixes et relatives) et tests/p10_25_modele_graphiques.js")
def test_d2_choix_rapides_nombre_unite_date_precise_conservent_les_fins(app):
    page, pid, ids = app()
    eid = ids["Combiné"]
    regles(page, pid, eid, FIXE, DYN)
    ouvrir_dates(page, eid)
    assert sidebar(page).locator("[data-input=ref-mode]").input_value() == "mixed"     # fins différentes conservées
    sidebar(page).locator("[data-preset='3y']").click()
    assert resultats(page) == ["→ 18 points mensuels du 30/06/2023 au 30/06/2026", "→ 20 points mensuels du 31/08/2023 au 31/08/2026"]
    valider(page)
    p = enregistrer(page, pid)
    b1, s1 = liaison(graphique(p, eid), "s1")
    b2, s2 = liaison(graphique(p, eid), "s2")
    assert b1["dateRule"] == {"kind": "offset", "n": 3, "unit": "years", "reference": "2026-06-30"}
    assert b2["dateRule"] == {"kind": "offset", "n": 3, "unit": "years"}
    assert s1["cachedPoints"][-1] == {"x": "2026-06-30", "y": 406.3} and s2["cachedPoints"][-1]["x"] == "2026-08-31"
    # YTD (choix rapide) puis, série 1 seule : Date précise ; série 2 seule : nombre et unité
    ouvrir_dates(page, eid)
    sidebar(page).locator("[data-preset='ytd']").click()
    sidebar(page).locator("[data-row-mode=s1]").select_option("fixed")
    changer(page, "[data-row-date=s1]", "2025-03-31")
    sidebar(page).locator("[data-row-mode=s2]").select_option("offset:months")
    changer(page, "[data-row-n=s2]", "18")
    assert resultats(page) == ["→ 16 points mensuels du 31/03/2025 au 30/06/2026", "→ 19 points mensuels du 28/02/2025 au 31/08/2026"]
    valider(page)
    p = enregistrer(page, pid)
    assert liaison(graphique(p, eid), "s1")[0]["dateRule"] == {"kind": "fixed", "date": "2025-03-31", "reference": "2026-06-30"}
    assert liaison(graphique(p, eid), "s2")[0]["dateRule"] == {"kind": "offset", "n": 18, "unit": "months"}
    # un YTD seul garde aussi la fin : vérification sur la page, puis Annuler
    ouvrir_dates(page, eid)
    sidebar(page).locator("[data-preset='ytd']").click()
    assert resultats(page) == ["→ 7 points mensuels du 31/12/2025 au 30/06/2026", "→ 9 points mensuels du 31/12/2025 au 31/08/2026"]
    sidebar(page).locator("[data-act=cancel]").click()


@pytest.mark.skip(reason="P10-25 : commande « À partir de quelle date ? » (fin fixe) remplacée par le POC n°20 (Fixe = deux dates) ; équivalents : test_plusieurs_series_commun_individuel_fin_relative, test_structure_poc_frequence_sauvegarde_f5_undo")
def test_d2_fin_changee_explicitement_f5_undo_redo_et_actualisation(app):
    page, pid, ids = app()
    eid = ids["Combiné"]
    regles(page, pid, eid, FIXE, DYN)
    # fin commune choisie EXPLICITEMENT : appliquée aux deux séries
    ouvrir_dates(page, eid)
    sidebar(page).locator("[data-input=ref-mode]").select_option("custom")
    changer(page, "[data-input=ref-date]", "2026-05-29")
    valider(page)
    p = enregistrer(page, pid)
    assert liaison(graphique(p, eid), "s1")[0]["dateRule"] == {"kind": "offset", "n": 6, "unit": "months", "reference": "2026-05-29"}
    assert liaison(graphique(p, eid), "s2")[0]["dateRule"] == {"kind": "offset", "n": 1, "unit": "years", "reference": "2026-05-29"}
    # retour explicite au reporting : les deux deviennent dynamiques
    ouvrir_dates(page, eid)
    sidebar(page).locator("[data-input=ref-mode]").select_option("report")
    valider(page)
    p = enregistrer(page, pid)
    assert "reference" not in liaison(graphique(p, eid), "s1")[0]["dateRule"]
    assert "reference" not in liaison(graphique(p, eid), "s2")[0]["dateRule"]
    # Ctrl+Z / Ctrl+Y : une opération par validation
    page.locator("[data-ref=btnUndo]").click()
    p = enregistrer(page, pid)
    assert liaison(graphique(p, eid), "s1")[0]["dateRule"]["reference"] == "2026-05-29"
    page.locator("[data-ref=btnRedo]").click()
    p = enregistrer(page, pid)
    assert "reference" not in liaison(graphique(p, eid), "s1")[0]["dateRule"]
    # F5, puis actualisation à une nouvelle date de Paris (P10-26 D2 : l'ancre n'est plus le reporting) : fin fixe gardée, fin dynamique suit Paris
    page.add_init_script("window.TRAME_PARIS_TODAY = '2026-07-31'")
    regles(page, pid, eid, FIXE, DYN)
    ouvrir_dates(page, eid)
    valider(page)
    enregistrer(page, pid)
    assert derniere(page, pid, eid, "s1") == (FIXE["dateRule"], "2025-12-31", "2026-06-30", 7)   # 6 mois jusqu'au 30/06 (fin de mois)
    assert derniere(page, pid, eid, "s2") == (DYN["dateRule"], "2025-07-31", "2026-07-31", 13)


# ---------------------------------------------------------------- D3 ----------------------------------------------------

def mini_grille(page):
    sidebar(page).locator("[data-act=fold]").click()
    entetes = sidebar(page).locator(".dm-cdp-values thead th").all_inner_texts()[1:]
    lignes = [r.locator("td").all_inner_texts()[1:] for r in sidebar(page).locator(".dm-cdp-values tbody tr").all()]
    return entetes, lignes


def test_d3_mini_grille_chronologique_et_correspondance(app):
    page, pid, ids = app()
    eid = ids["Combiné"]
    # série 1 : juillet, août ; série 2 : mai, juillet (juin manquant) ; dates différentes du même mois (30/06 vs 31/07 …)
    page.evaluate("""async ([id, eid]) => { const p = await (await fetch('api/projets/' + id)).json();
      const e = p.slides[0].elements.find(x => x.elementId === eid);
      e.content.series[0].cachedPoints = [{x: '2026-07-31', y: 1.5}, {x: '2026-08-31', y: 2.5}];
      e.content.series[1].cachedPoints = [{x: '2026-05-29', y: 10}, {x: '2026-07-31', y: 30}];
      const b = e.bindings.find(x => x.bindingId === e.content.series[1].bindingId); b.seriesId = null; b.universeId = null;
      const r = await fetch('api/projets/' + id, {method: 'PUT', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})}); if (!r.ok) throw new Error(await r.text()); }""", [pid, eid])
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}']")
    attendu = page.evaluate("""() => { const f = new Intl.DateTimeFormat('fr-FR', {month: 'short', year: '2-digit', timeZone: 'UTC'});
      return ['2026-05-29', '2026-07-31', '2026-08-31'].map(d => f.format(new Date(d + 'T12:00:00Z'))); }""")
    for _ in range(2):   # puis après F5 : même ordre, même correspondance
        ouvrir_donnees(page, eid)
        entetes, lignes = mini_grille(page)
        assert entetes == attendu                                   # mai → juillet → août (ordre d'apparition : juil., août, mai)
        assert lignes == [["—", "1,5", "2,5"], ["10", "30", "—"]]   # chaque valeur sous SA date, dates manquantes vides
        page.reload()
        page.wait_for_selector(f"[data-dm-element-id='{eid}']")
    # catégories textuelles : ordre d'origine conservé (C, A, B — jamais trié)
    page.evaluate("""async ([id, eid]) => { const p = await (await fetch('api/projets/' + id)).json();
      const e = p.slides[0].elements.find(x => x.elementId === eid);
      e.content.series[0].cachedPoints = [{x: 'Catégorie C', y: 3}, {x: 'Catégorie A', y: 1}, {x: 'Catégorie B', y: 2}];
      const r = await fetch('api/projets/' + id, {method: 'PUT', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})}); if (!r.ok) throw new Error(await r.text()); }""", [pid, ids["Barres"]])
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['Barres']}']")
    ouvrir_donnees(page, ids["Barres"])
    entetes, lignes = mini_grille(page)
    assert entetes == ["Catégorie C", "Catégorie A", "Catégorie B"] and lignes == [["3", "1", "2"]]


# ---------------------------------------------------------------- D4 ----------------------------------------------------

@pytest.mark.skip(reason="P10-26 (D2/D3) : le scénario annule un changement de « date du reporting » fait dans l'étape Dates du tableau ; ce champ et cette opération "
                         "n'existent plus (ancre Paris). Risque de résultat obsolète après Ctrl+Z : couvert par test_d4_annulation_d_une_liaison_pendant_la_page_dates")
def test_d4_reporting_annule_pendant_la_page_dates_jamais_de_resultat_obsolete(app):
    """Ctrl+Z du changement de reporting (fait dans la sidebar du TABLEAU) : l'annulation resélectionne le tableau, la page Dates du
    graphique est quittée et son opération abandonnée ; rien d'obsolète ne peut être validé (risque écarté pour ce chemin)."""
    page, pid, ids = app()
    eid = ids["Combiné"]
    regles(page, pid, eid, None, DYN)
    page.locator(f".dm-workspace-slide [data-dm-element-id='{ids['Tableau']}']").click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Données", exact=True).click()
    page.wait_for_selector(".dm-tdp[data-context=table][data-step=grid]")
    page.locator(".dm-tdp .dm-tdp-cell.is-linked").click()
    page.locator(".dm-tdp [data-act=dates]").click()
    page.locator(".dm-tdp [data-input=report-date]").fill("2026-07-31")
    page.locator(".dm-tdp [data-input=report-date]").dispatch_event("change")
    page.wait_for_function("() => { const r = [...document.querySelectorAll('.dm-tdp .dm-tdp-date__res')]; return r.length && r.every(x => x.textContent && !x.textContent.startsWith('Lecture')); }")
    page.locator(".dm-tdp [data-act=apply]").click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    avant = graphique(enregistrer(page, pid), eid)
    ouvrir_dates(page, eid, 1)
    assert resultats(page) == ["→ 13 points mensuels du 31/07/2025 au 31/07/2026"]
    page.locator("[data-ref=btnUndo]").click()                       # le reporting revient au 31/08, le tableau est resélectionné
    page.wait_for_function("() => !document.querySelector('.dm-cdp[data-step=dates]')")
    ouvrir_donnees(page, eid)                                        # retour au graphique : opération abandonnée, page Grille
    p = enregistrer(page, pid)
    assert p["reportingDate"] == "2026-08-31" and graphique(p, eid) == avant


def test_d4_annulation_d_une_liaison_pendant_la_page_dates(app):
    """Ctrl+Z d'un remplacement de source pendant la page Dates du MÊME graphique : les résultats lus sur l'ancienne source ne
    doivent jamais être écrits sur la source restaurée."""
    page, pid, ids = app()
    eid = ids["Combiné"]
    regles(page, pid, eid, None, DYN)                                 # série 2 : ZZF02, 1 an
    ouvrir_donnees(page, eid)
    relier(page, 1, "ZZF05", "fixture_fonds|ZZF05 XX|NAV")
    resultats(page)
    sidebar(page).locator("[data-input=confirm-replace]").check()      # remplacement d'une source : confirmation explicite
    valider(page)                                                     # série 2 → ZZF05 (une opération)
    ouvrir_dates(page, eid, 1)
    assert resultats(page) == ["12 pts"]   # P10-25 : 12 points mensuels du 31/08/2025 au 31/08/2026, affichés « N pts »
    page.locator("[data-ref=btnUndo]").click()                       # série 2 → ZZF02, le graphique reste sélectionné
    page.wait_for_selector(".dm-cdp[data-step=dates]")
    resultats(page)
    valider(page)
    b, s = liaison(graphique(enregistrer(page, pid), eid), "s2")
    assert b["seriesId"] == "fixture_fonds|ZZF02 XX|NAV"
    assert s["cachedPoints"][-1] == {"x": "2026-08-31", "y": 208.31}    # valeurs de ZZF02, jamais celles de ZZF05 (508,31)


def test_d4_reponse_tardive_ignoree_et_changement_de_graphique(app):
    page, pid, ids = app()
    eid = ids["Combiné"]
    # ZZLENT XX répond après 1,5 s : on change de source avant la réponse
    ouvrir_donnees(page, eid)
    relier(page, 0, "ZZLENT", "fixture_fonds|ZZLENT XX|NAV")
    sidebar(page).locator(".dm-tdp-step[data-step=catalog]").click()
    champ = sidebar(page).locator("[data-input=catalog-search]")
    champ.fill("ZZF03")
    champ.press("Enter")
    sidebar(page).locator(".dm-tdp-results tr[data-series='fixture_fonds|ZZF03 XX|NAV']").click()
    sidebar(page).locator(".dm-tdp-foot [data-act=next]").click()
    texte = resultats(page)
    page.wait_for_timeout(2000)                                         # la réponse de ZZLENT arrive pendant ce délai
    assert resultats(page) == texte
    valider(page)
    b, s = liaison(graphique(enregistrer(page, pid), eid), "s1")
    assert b["seriesId"] == "fixture_fonds|ZZF03 XX|NAV"
    assert s["cachedPoints"][-1] == {"x": "2026-08-31", "y": t5.valeur("ZZF03 XX", t5.JOURS[-1])}
    # autre graphique avant la fin d'une lecture lente : rien n'est appliqué nulle part
    avant = graphique(projet(page, pid), eid)
    ouvrir_donnees(page, eid)
    relier(page, 0, "ZZLENT", "fixture_fonds|ZZLENT XX|NAV")
    ouvrir_donnees(page, ids["Courbes"])
    page.wait_for_timeout(2000)
    p = enregistrer(page, pid)
    assert graphique(p, eid) == avant
    assert page.locator(".dm-workspace-el--apercu").count() == 0
