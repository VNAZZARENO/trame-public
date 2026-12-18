"""Phase 9 (P9-07) — pages Catalogue et Dates de la sidebar Données des graphiques, dans la vraie application TRAME (Edge).

Référence : docs/9 - PHASE 9.md, BUG FEATURES N°9 (même interface et même ergonomie que les tableaux) ; arbitrage du
12/11 (Q1) : période ENREGISTRÉE sur la liaison de la série (dateRule = début de l'historique, reference = fin fixe, absente =
date du reporting), conservée après sauvegarde, F5 et actualisation ; points mensuels ; jamais de donnée inventée.
Faux DataLoader des tests Phase 5 : ZZFnn XX = 100 × nn + mois + jour / 100 aux jours ouvrés du 02/01/2025 au 31/08/2026 ;
ZZPANNE XX répond en erreur 500. Dossier de données temporaire.
"""
from __future__ import annotations

import pytest

from test_p9_06_sidebar_graphiques import app, compteurs, element, ouvrir_donnees, references, sidebar  # noqa: F401
from test_phase5_sidebar_donnees import trame  # noqa: F401


def projet(page, pid):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)


def graphique(p, eid):
    return next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == eid)


def liaison(e, cle):
    s = next(x for x in (e["content"].get("series") or []) + (e["content"].get("slices") or []) if x.get("seriesKey", x.get("sliceKey")) == cle)
    return next(b for b in e["bindings"] if b["bindingId"] == s["bindingId"]), s


def enregistrer(page, pid):
    page.keyboard.press("Escape")
    page.locator(".dm-workspace-slide").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+s")
    page.wait_for_function("() => /Enregistré/.test(document.querySelector('.dm-workspace-savestate')?.textContent || '')")
    return projet(page, pid)


def relier(page, rang, recherche, series_id):
    sidebar(page).locator(".dm-cdp-choice").nth(rang).click()
    sidebar(page).locator("[data-act=link]").click()
    page.wait_for_selector(".dm-cdp[data-step=catalog] [data-input=catalog-search]")
    champ = sidebar(page).locator("[data-input=catalog-search]")
    champ.fill(recherche)
    champ.press("Enter")
    # P11-27 : résultats groupés par ticker (repliés) + sélection par case ; « Choisir les dates (n) » ensuite
    sidebar(page).locator("[data-cs-action=expand]").click()
    sidebar(page).locator(f"[data-cs-series='{series_id}']").check()
    sidebar(page).locator(".dm-tdp-foot [data-act=next]").click()
    page.wait_for_selector(".dm-cdp[data-step=dates]")


def resultats(page):
    # P10-25 : étape Dates des graphiques à séries = POC n°20 (« N pts » par série) ; camemberts et nuages : page historique
    page.wait_for_function("""() => { const n = document.querySelector('.dm-cdp .dm-ds [data-ds=result]');
      if (n) return n.textContent && !/Lecture/.test(n.textContent);
      const r = [...document.querySelectorAll('.dm-cdp .dm-tdp-date__res')]; return r.length && r.every(x => x.textContent && !x.textContent.startsWith('Lecture')); }""")
    if sidebar(page).locator(".dm-ds [data-ds=result]").count():
        return [t.replace("\u202f", " ").replace("\xa0", " ") for t in sidebar(page).locator(".dm-ds .resultline .rvalue").all_inner_texts()]
    return sidebar(page).locator(".dm-tdp-date__res").all_inner_texts()


def valider(page):
    resultats(page)
    sidebar(page).locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")


@pytest.mark.skip(reason="P10-25 : libellés et commandes de l'ancienne étape (résumé, 10 choix rapides, date du reporting) remplacés par le POC n°20 ; équivalent : test_p10_25_sidebar_dates_graphiques::test_structure_poc_frequence_sauvegarde_f5_undo")
def test_navigation_catalogue_dates_periode_enregistree_undo_redo_f5(app):
    page, pid, ids = app()
    ouvrir_donnees(page, ids["Combiné"])
    # étapes : Catalogue et Dates inaccessibles sans opération ; Relier → Catalogue (même page que les tableaux)
    assert sidebar(page).locator(".dm-tdp-step[data-step=catalog]").is_disabled()
    relier(page, 0, "ZZF04", "fixture_fonds|ZZF04 XX|NAV")
    assert sidebar(page).locator(".dm-tdp-summary").inner_text() == "Série 1 · Source : Fonds fictif 04 · NAV"
    labels = sidebar(page).locator(".dm-tdp-presets .dm-tdp-chip").all_inner_texts()
    assert labels == ["1 mois", "3 mois", "6 mois", "1 an", "2 ans", "3 ans", "5 ans", "10 ans", "YTD", "Date précise"]
    assert sidebar(page).locator("[data-report-fixed]").inner_text() == "31/08/2026"
    # retour au Catalogue puis aux Dates : la source choisie est conservée
    sidebar(page).locator(".dm-tdp-step[data-step=catalog]").click()
    assert sidebar(page).locator("tr.is-chosen").get_attribute("data-series") == "fixture_fonds|ZZF04 XX|NAV"
    sidebar(page).locator(".dm-tdp-foot [data-act=next]").click()
    sidebar(page).locator("[data-preset='3y']").click()
    # 3 ans avant le 31/08/2026 : historique disponible depuis janvier 2025 → 20 fins de mois, jamais au-delà du reporting
    assert resultats(page) == ["→ 20 points mensuels du 31/08/2023 au 31/08/2026"]
    valider(page)
    assert compteurs(page) == ("2 reliées", "0 non reliée")
    assert "série validée" in sidebar(page).locator(".dm-tdp-notice").inner_text()
    p = enregistrer(page, pid)
    b, s = liaison(graphique(p, ids["Combiné"]), "s1")
    assert b["seriesId"] == "fixture_fonds|ZZF04 XX|NAV" and b["dateRule"] == {"kind": "offset", "n": 3, "unit": "years"}
    assert len(s["cachedPoints"]) == 20 and s["cachedPoints"][0] == {"x": "2025-01-31", "y": 401.31}
    assert s["cachedPoints"][-1] == {"x": "2026-08-31", "y": 408.31}
    b2, s2 = liaison(graphique(p, ids["Combiné"]), "s2")
    assert b2["seriesId"] == "fixture_fonds|ZZF02 XX|NAV" and "dateRule" not in b2      # l'autre série reliée est conservée
    # Ctrl+Z / Ctrl+Y : une seule opération
    page.keyboard.press("Control+z")
    ouvrir_donnees(page, ids["Combiné"])
    assert compteurs(page) == ("1 reliée", "1 non reliée")
    page.locator(".dm-workspace-slide").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+y")
    # F5 : la période est relue depuis la liaison, pas déduite
    p = enregistrer(page, pid)
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['Combiné']}']")
    ouvrir_donnees(page, ids["Combiné"])
    sidebar(page).locator(".dm-cdp-choice").nth(0).click()
    sidebar(page).locator("[data-act=dates]").click()
    page.wait_for_selector(".dm-cdp[data-step=dates]")
    assert sidebar(page).locator("[data-row-n=s1]").input_value() == "3"
    assert sidebar(page).locator("[data-row-mode=s1]").input_value() == "offset:years"
    textes = resultats(page)
    assert textes[0] == "→ 20 points mensuels du 31/08/2023 au 31/08/2026"
    assert "période déduite des points actuels" in textes[1]                   # série 2 : liaison antérieure à P9-07, signalée


@pytest.mark.skip(reason="P10-25 : période fixe de l'ancienne étape (fin = autre date de départ, début = date précise) remplacée par Fixe = deux dates (POC n°20) ; équivalents : dates fixes de tests/p10_25_modele_graphiques.js et test_apercu_annulation_fenetre_deplacee_et_serie_indisponible")
def test_periode_fixe_six_mois_erreurs_et_sources_conservees(app):
    page, pid, ids = app()
    ouvrir_donnees(page, ids["Combiné"])
    sidebar(page).locator(".dm-cdp-choice").nth(1).click()
    sidebar(page).locator("[data-act=dates]").click()                            # « Modifier uniquement les dates »
    page.wait_for_selector(".dm-cdp[data-step=dates]")
    assert sidebar(page).locator(".dm-tdp-summary").inner_text() == "Série 2 · Sources existantes conservées"
    sidebar(page).locator("[data-preset='6m']").click()
    assert resultats(page) == ["→ 6 points mensuels du 28/02/2026 au 31/08/2026"]   # 28/02 : samedi, mars → août
    # période fixe : fin = autre date de départ, début = date précise
    sidebar(page).locator("[data-input=ref-mode]").select_option("custom")
    sidebar(page).locator("[data-input=ref-date]").fill("2025-12-31")
    sidebar(page).locator("[data-input=ref-date]").dispatch_event("change")
    sidebar(page).locator("[data-preset='fixed']").click()
    assert resultats(page)[0].startswith("⚠ Date de début invalide ou vide")
    assert sidebar(page).locator("[data-act=apply]").is_disabled()
    sidebar(page).locator("[data-row-date=s2]").fill("2026-01-31")                 # début après la fin : refusé
    sidebar(page).locator("[data-row-date=s2]").dispatch_event("change")
    assert "postérieure à la date de fin" in resultats(page)[0]
    sidebar(page).locator("[data-row-date=s2]").fill("2025-06-30")
    sidebar(page).locator("[data-row-date=s2]").dispatch_event("change")
    assert resultats(page) == ["→ 7 points mensuels du 30/06/2025 au 31/12/2025"]
    # fin postérieure à aujourd'hui (Paris) : refusée (jamais de donnée future) — P10-26 D2 : le libellé cite l'ancre Paris, plus le reporting
    sidebar(page).locator("[data-input=ref-date]").fill("2026-09-30")
    sidebar(page).locator("[data-input=ref-date]").dispatch_event("change")
    assert "postérieure à aujourd’hui (31/08/2026)" in resultats(page)[0]
    sidebar(page).locator("[data-input=ref-date]").fill("2025-12-31")
    sidebar(page).locator("[data-input=ref-date]").dispatch_event("change")
    valider(page)
    e = graphique(enregistrer(page, pid), ids["Combiné"])
    b2, s2 = liaison(e, "s2")
    assert b2["dateRule"] == {"kind": "fixed", "date": "2025-06-30", "reference": "2025-12-31"}
    assert [p["x"] for p in s2["cachedPoints"]] == ["2025-06-30", "2025-07-31", "2025-08-29", "2025-09-30", "2025-10-31", "2025-11-28", "2025-12-31"]
    assert b2["seriesId"] == "fixture_fonds|ZZF02 XX|NAV"
    b1, s1 = liaison(e, "s1")
    assert not b1["seriesId"] and len(s1["cachedPoints"]) == 6                    # série manuelle intacte


def test_dataloader_en_panne_et_annulation_sans_trace(app):
    page, pid, ids = app()
    avant = graphique(projet(page, pid), ids["Combiné"])
    ouvrir_donnees(page, ids["Combiné"])
    relier(page, 0, "ZZPANNE", "fixture_fonds|ZZPANNE XX|NAV")
    assert resultats(page)[0] == "Indisponible" and "DataLoader" in (sidebar(page).locator(".dm-ds [data-ds=warn]").inner_text() + " ".join(sidebar(page).locator(".dm-ds-lot-tip").all_text_contents()))   # P10.5-12 : détail dans l'infobulle du lot   # P10-25 : libellés du POC n°20
    assert sidebar(page).locator("[data-act=apply]").is_disabled()
    sidebar(page).locator("[data-act=cancel]").click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")
    assert graphique(enregistrer(page, pid), ids["Combiné"]) == avant


def test_reporting_qui_change_garde_la_profondeur(app):
    page, pid, ids = app()
    ouvrir_donnees(page, ids["Combiné"])
    relier(page, 0, "ZZF04", "fixture_fonds|ZZF04 XX|NAV")
    sidebar(page).locator(".dm-ds [data-ds-preset='1y']").click()   # P10-25 : étape du POC n°20
    valider(page)
    enregistrer(page, pid)
    # P10-26 (D2) : l'ancre n'est plus la date du reporting mais la date du jour à Paris ; même scénario avec une autre date de Paris (31/07/2026), puis F5
    page.add_init_script("window.TRAME_PARIS_TODAY = '2026-07-31'")
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['Combiné']}']")
    ouvrir_donnees(page, ids["Combiné"])
    sidebar(page).locator(".dm-cdp-choice").nth(0).click()
    sidebar(page).locator("[data-act=dates]").click()                            # actualisation : relecture à neuf
    page.wait_for_selector(".dm-cdp[data-step=dates]")
    import datetime as dt   # P12-16 : défaut = fréquence source ; attendu calculé ICI (jours ouvrés du faux DataLoader du 31/07/2025 au 31/07/2026 inclus)
    jours = [dt.date(2025, 7, 31) + dt.timedelta(days=i) for i in range(366)]
    attendus = len([j for j in jours if j.weekday() < 5])
    assert resultats(page)[0] == f"{attendus} pts" and attendus == 262   # toujours 1 an, jusqu'à la nouvelle date de Paris (P10-25 : 13 points mensuels avant P12-16)
    valider(page)
    b, s = liaison(graphique(enregistrer(page, pid), ids["Combiné"]), "s1")
    assert b["dateRule"] == {"kind": "offset", "n": 1, "unit": "years"}
    assert s["cachedPoints"][-1] == {"x": "2026-07-31", "y": 407.31} and s["cachedPoints"][0]["x"] == "2025-07-31"


def test_part_reliee_date_comme_une_cellule_et_visualiser(app):
    page, pid, ids = app()
    avant = graphique(projet(page, pid), ids["Secteurs"])
    ouvrir_donnees(page, ids["Secteurs"])
    relier(page, 1, "ZZF05", "fixture_fonds|ZZF05 XX|NAV")
    assert sidebar(page).locator(".dm-tdp-presets .dm-tdp-chip").count() == 12           # choix rapides des tableaux
    sidebar(page).locator("[data-preset='1m']").click()
    assert resultats(page) == ["→ 31/07/2026 · 507,31"]
    # Visualiser : la vraie part change sur la slide, le projet non ; OFF : état validé
    sidebar(page).locator("[data-act=preview]").click()
    assert element(page, ids["Secteurs"]).get_attribute("class").count("dm-workspace-el--apercu") == 1
    assert graphique(projet(page, pid), ids["Secteurs"]) == avant
    sidebar(page).locator("[data-act=preview]").click()
    assert "dm-workspace-el--apercu" not in element(page, ids["Secteurs"]).get_attribute("class")
    valider(page)
    assert compteurs(page) == ("2 reliées", "1 non reliée")
    page.wait_for_function("() => document.querySelectorAll('.dm-cdp [data-refs] span').length === 2")
    assert references(page) == ["Fonds fictif 03 · NAV", "Fonds fictif 05 · NAV"]
    e = graphique(enregistrer(page, pid), ids["Secteurs"])
    b, part = liaison(e, e["content"]["slices"][1]["sliceKey"])
    assert part["value"] == 507.31 and b["dateRule"] == {"kind": "offset", "n": 1, "unit": "months"}
    assert b["observation"] == {"requested": "2026-07-31", "observed": "2026-07-31"}


def test_changement_de_graphique_pendant_les_dates_et_tableau_inchange(app):
    page, pid, ids = app()
    avant = projet(page, pid)
    ouvrir_donnees(page, ids["Combiné"])
    relier(page, 0, "ZZF04", "fixture_fonds|ZZF04 XX|NAV")
    sidebar(page).locator("[data-act=preview]").click()
    resultats(page)
    ouvrir_donnees(page, ids["Courbes"])                                         # autre graphique : opération abandonnée
    assert sidebar(page).locator(".dm-tdp-title").input_value() == "Courbes"
    assert page.locator(".dm-workspace-el--apercu").count() == 0
    ouvrir_donnees(page, ids["Combiné"])
    assert compteurs(page) == ("1 reliée", "1 non reliée")
    assert enregistrer(page, pid)["slides"] == avant["slides"]
    # tableau : ses pages Catalogue et Dates restent celles des TABLEAUX (P10-26 : étape du POC n°19, 16 raccourcis en mode niveau, cellule ciblée)
    page.locator(f".dm-workspace-slide [data-dm-element-id='{ids['Tableau']}']").click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Données", exact=True).click()
    page.wait_for_selector(".dm-tdp[data-context=table][data-step=grid]")
    page.locator(".dm-tdp .dm-tdp-cell.is-linked").click()
    page.locator(".dm-tdp [data-act=dates]").click()
    page.wait_for_selector(".dm-tdp[data-context=table][data-step=dates]")
    page.wait_for_selector(".dm-tdp .dm-ds [data-ds=presets] button")
    assert page.locator(".dm-tdp .dm-ds [data-ds=presets] button").count() == (14 if page.locator(".dm-tdp .dm-ds [data-ds=perf]").get_attribute("aria-checked") == "true" else 16)
    assert [t.split(" · ")[0] for t in page.locator(".dm-tdp .dm-ds [data-ds=scope] option").all_inner_texts()[1:]] == ["L1C2"]


@pytest.mark.skip(reason="P10-25 : YTD au 31/12 N−1 de l'ancienne étape ; arbitrage du 23/11 : YTD P10-25 au 1er janvier, YTD historique conservé tant qu'il n'est pas modifié ; équivalents : test_ytd_historique_conserve_puis_ytd_p10_25_au_1er_janvier et tests/p10_25_modele_graphiques.js (historique partiel, aucun point inventé)")
def test_ytd_historique_incomplet_et_fins_de_mois(app):
    page, pid, ids = app()
    ouvrir_donnees(page, ids["Combiné"])
    sidebar(page).locator(".dm-cdp-choice").nth(1).click()
    sidebar(page).locator("[data-act=dates]").click()
    page.wait_for_selector(".dm-cdp[data-step=dates]")
    sidebar(page).locator("[data-preset='ytd']").click()                           # YTD : depuis le 31/12 N−1
    assert resultats(page) == ["→ 9 points mensuels du 31/12/2025 au 31/08/2026"]
    sidebar(page).locator("[data-preset='10y']").click()                           # historique disponible depuis 01/2025 seulement
    assert resultats(page) == ["→ 20 points mensuels du 31/08/2016 au 31/08/2026"]   # aucun point inventé avant
    valider(page)
    b, s = liaison(graphique(enregistrer(page, pid), ids["Combiné"]), "s2")
    assert b["dateRule"] == {"kind": "offset", "n": 10, "unit": "years"}
    # fins de mois = dernière observation réelle de chaque mois (jours ouvrés du faux DataLoader), jamais une date décalée
    import test_phase5_sidebar_donnees as t5
    attendu = {}
    for j in t5.JOURS:
        attendu[j.isoformat()[:7]] = {"x": j.isoformat(), "y": t5.valeur("ZZF02 XX", j)}
    assert s["cachedPoints"] == [attendu[k] for k in sorted(attendu)]


def test_nuage_x_et_y_aux_dates_communes_sans_decalage(app):
    import test_phase5_sidebar_donnees as t5
    page, pid, ids = app()
    ouvrir_donnees(page, ids["Nuage"])
    relier(page, 0, "ZZF01", "fixture_fonds|ZZF01 XX|NAV")                       # Y seule : points du nuage conservés
    assert resultats(page) == ["Reliez aussi la série X : points du nuage conservés."]
    valider(page)
    relier(page, 1, "ZZHOT", "fixture_hotel|ZZHOT XX|nuitees")                   # X : série MENSUELLE (fins de mois calendaires)
    sidebar(page).locator("[data-preset='2y']").click()
    texte = resultats(page)[0]
    # P10.5 D2 : X mensuelle s'arrête au 31/07/2026 -> dernière date COMMUNE 31/07, Y (quotidienne, seuil 7 j) vieille de 31 j : confirmation explicite
    sidebar(page).locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-partial-dialog")
    popup = page.locator(".dm-partial-dialog").inner_text()
    assert "31/07/2026" in popup and "31/08/2026" in popup, popup
    page.locator(".dm-partial-dialog [data-partial=yes]").click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")
    e = graphique(enregistrer(page, pid), ids["Nuage"])
    by, s = liaison(e, "s1")
    bx = next(b for b in e["bindings"] if b["bindingId"] == s["xSource"]["bindingId"])
    assert by["dateRule"] == bx["dateRule"] == {"kind": "offset", "n": 2, "unit": "years"}
    # attendu : dernière observation de chaque mois de chaque série dans [31/08/2024 ; 31/08/2026], appariées à la MÊME date
    def mensuel(jours, ticker):
        out = {}
        for j in jours:
            if "2024-08-31" <= j.isoformat() <= "2026-08-31":
                out[j.isoformat()[:7]] = (j.isoformat(), t5.valeur(ticker, j))
        return dict(out.values())
    y, x = mensuel(t5.JOURS, "ZZF01 XX"), mensuel(t5.MENSUEL, "ZZHOT XX")
    attendu = [{"x": x[d], "y": y[d], "date": d} for d in sorted(set(x) & set(y))]
    assert attendu and s["cachedPoints"] == attendu                               # aucune paire inventée ni décalée
    assert len(attendu) < len(y)                                                   # fins de mois non ouvrées : sans paire
    assert texte.startswith(f"→ {len(attendu)} points mensuels du 31/08/2024 au 31/08/2026")


@pytest.mark.skip(reason="P10-25 : proposition de fin fixe sans date du reporting (ancienne étape) sans objet : ancre = date du jour à Paris (P10-26 D2) ; règle dynamique conservée : test_ytd_historique_conserve… et test_plusieurs_series… (réglages non modifiés relus tels quels)")
def test_sans_date_du_reporting_proposition_explicite_et_regle_dynamique_conservee(app):
    page, pid, ids = app()
    retirer = """async ([id, regle]) => { const p = await (await fetch('api/projets/' + id)).json(); p.reportingDate = null;
      if (regle) { const e = p.slides[0].elements[0]; e.bindings.find(b => b.bindingId === e.content.series[0].bindingId).dateRule = regle; }
      const r = await fetch('api/projets/' + id, {method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
      if (!r.ok) throw new Error(await r.text()); }"""
    page.evaluate(retirer, [pid, None])
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['Combiné']}']")
    ouvrir_donnees(page, ids["Combiné"])
    relier(page, 0, "ZZF04", "fixture_fonds|ZZF04 XX|NAV")
    resultats(page)
    # proposition EXPLICITE : dernière observation lue, présentée comme date de départ fixe
    assert sidebar(page).locator("[data-input=ref-mode]").input_value() == "custom"
    assert sidebar(page).locator("[data-input=ref-date]").input_value() == "2026-08-31"
    assert "enregistrée comme date fixe" in sidebar(page).locator("[data-auto-ref]").inner_text()
    sidebar(page).locator("[data-preset='1y']").click()
    # début 31/08/2025 = dimanche : la dernière observation d'août 2025 (29/08) précède le début → août 2025 exclu, rien d'inventé
    assert resultats(page) == ["→ 12 points mensuels du 31/08/2025 au 31/08/2026"]
    valider(page)
    b, s = liaison(graphique(enregistrer(page, pid), ids["Combiné"]), "s1")
    assert s["cachedPoints"][0] == {"x": "2025-09-30", "y": 409.3} and len(s["cachedPoints"]) == 12
    assert b["dateRule"] == {"kind": "offset", "n": 1, "unit": "years", "reference": "2026-08-31"}
    # règle DYNAMIQUE déjà enregistrée, toujours sans date du reporting : jamais convertie en règle fixe
    page.evaluate(retirer, [pid, {"kind": "offset", "n": 1, "unit": "years"}])
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['Combiné']}']")
    ouvrir_donnees(page, ids["Combiné"])
    sidebar(page).locator(".dm-cdp-choice").nth(0).click()
    sidebar(page).locator("[data-act=dates]").click()
    page.wait_for_selector(".dm-cdp[data-step=dates]")
    assert sidebar(page).locator("[data-input=ref-mode]").input_value() == "report"
    assert sidebar(page).locator("[data-auto-ref]").count() == 0
    # P10-26 (D2) : sans date du reporting, la règle dynamique s'ancre sur Paris (31/08/2026) : calculée, jamais convertie en règle fixe
    assert not any("Date du reporting non définie" in t for t in resultats(page))
    assert resultats(page)[0] == "→ 12 points mensuels du 31/08/2025 au 31/08/2026"
    sidebar(page).locator("[data-act=cancel]").click()
    b, _ = liaison(graphique(projet(page, pid), ids["Combiné"]), "s1")
    assert b["dateRule"] == {"kind": "offset", "n": 1, "unit": "years"}


def test_graphique_insere_ouvre_le_catalogue_de_la_sidebar_jamais_l_ancien(app):
    """Chemin d'actualisation de l'insertion : la première série d'un graphique inséré est reliée par Catalogue → Dates
    (période enregistrée), plus jamais par l'ancien catalogue ancré (qui ignorait la période)."""
    page, pid, ids = app()
    page.get_by_role("tab", name="Insertion").click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Graphique").click()
    page.get_by_role("dialog", name="Insérer un graphique").get_by_role("button", name="Colonnes + courbe, 2 axes", exact=True).click()
    page.wait_for_selector(".dm-cdp[data-step=catalog] [data-input=catalog-search]")
    assert page.locator(".atelier-choix:not([hidden])").count() == 0
    champ = sidebar(page).locator("[data-input=catalog-search]")
    champ.fill("ZZF06")
    champ.press("Enter")
    sidebar(page).locator(".dm-tdp-results tr[data-series='fixture_fonds|ZZF06 XX|NAV']").click()
    sidebar(page).locator(".dm-tdp-foot [data-act=next]").click()
    sidebar(page).locator(".dm-ds [data-ds-preset='6m']").click()   # P10-25 : étape du POC n°20
    assert resultats(page) == ["6 pts"]   # 6 points mensuels du 28/02/2026 au 31/08/2026
    valider(page)
    p = enregistrer(page, pid)
    e = next(x for x in p["slides"][0]["elements"] if x["elementId"] not in ids.values() and x["kind"] == "chart")
    b, s = liaison(e, e["content"]["series"][0]["seriesKey"])
    assert b["seriesId"] == "fixture_fonds|ZZF06 XX|NAV" and b["dateRule"] == {"kind": "offset", "n": 6, "unit": "months"}
    assert s["cachedPoints"][-1] == {"x": "2026-08-31", "y": 608.31} and len(s["cachedPoints"]) == 6
