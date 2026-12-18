"""P10-25 — étape Dates des graphiques (POC n°20) dans la vraie application, faux DataLoader des tests Phase 5 (ZZFnn XX = 100 × nn + mois + jour / 100,
jours ouvrés du 02/01/2025 au 31/08/2026), horloge de Paris = 31/08/2026 (fixture `app` de P9-06). Attendus calculés ICI, indépendamment du moteur."""
import datetime as dt

from playwright.sync_api import expect

from test_p9_06_sidebar_graphiques import app, ouvrir_donnees, sidebar  # noqa: F401
from test_phase5_sidebar_donnees import trame  # noqa: F401
from test_p9_07_catalogue_dates_graphiques import projet, graphique, liaison, enregistrer, relier
from test_p9_07_cloture_d2_d4 import regles, ouvrir_dates

JOURS = [dt.date(2025, 1, 2) + dt.timedelta(days=i) for i in range((dt.date(2026, 8, 31) - dt.date(2025, 1, 2)).days + 1)]
JOURS = [j for j in JOURS if j.weekday() < 5]


def val(nn, j):
    return round(100 * nn + j.month + j.day / 100, 2)


def dernier_par(debut, fin, cle):
    out = {}
    for j in JOURS:
        if debut <= j <= fin:
            out[cle(j)] = j
    return [out[k] for k in sorted(out)]


MOIS = lambda j: (j.year, j.month)  # noqa: E731
SEMAINE = lambda j: j - dt.timedelta(days=j.weekday())  # noqa: E731  lundi de la semaine ISO
TRIM = lambda j: (j.year, (j.month - 1) // 3)  # noqa: E731
D = dt.date.fromisoformat


def ds(page, k):
    return sidebar(page).locator(f".dm-ds [data-ds='{k}']")


def attendre(page):
    page.wait_for_function("() => { const r = document.querySelector('.dm-cdp .dm-ds [data-ds=result]'); return r && r.textContent && !/Lecture/.test(r.textContent); }")


def lignes(page):
    return [t.replace(" ", " ").replace("\xa0", " ") for t in sidebar(page).locator(".dm-ds .resultline .rvalue").all_inner_texts()]


def valider(page):
    attendre(page)
    expect(sidebar(page).locator("[data-act=apply]")).to_be_enabled()
    sidebar(page).locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")


def test_structure_poc_frequence_sauvegarde_f5_undo(app):
    page, pid, ids = app()
    eid = ids["Combiné"]
    ouvrir_donnees(page, eid)
    relier(page, 0, "ZZF04", "fixture_fonds|ZZF04 XX|NAV")
    page.wait_for_selector(".dm-cdp .dm-ds--chart [data-ds=presets] button"); attendre(page)
    d = sidebar(page)
    assert d.locator("[data-ds=perf]").count() == 0 and d.locator("[data-ds=gear]").count() == 0          # POC n°20 : ni mode Performances ni options avancées
    assert ds(page, "scope").locator("option").first.inner_text() == "Toutes les séries (1)"
    assert ds(page, "periodLabel").inner_text() == "Période du graphique"
    assert d.locator("[data-ds=presets] button").evaluate_all("l => l.map(b => b.textContent)") == ["1J", "5J", "7J", "15J", "1M", "3M", "6M", "1A", "2A", "3A", "5A", "ALL", "YTD", "Personnalisé"]   # P11 : « ALL » remplace « 10A » (liste de la base V242)

    assert d.locator("[data-ds-preset='5y']").get_attribute("aria-pressed") == "true" and ds(page, "frequency").input_value() == "source"   # P12-16 : défaut d'une série neuve = 5A, fréquence SOURCE (toutes les observations)
    assert ds(page, "frequency").locator("option").all_inner_texts() == ["Fréquence source", "Quotidienne", "Hebdomadaire", "Mensuelle", "Trimestrielle", "Annuelle"]
    assert d.locator(".dm-ds .legend span").all_inner_texts() == ["Disponible", "Manquant", "Hors historique"]                    # arbitrage : pas de « Marché fermé »
    assert lignes(page) == [f"{len(JOURS)} pts"]                                                                                      # P12-16 : toutes les observations (jours ouvrés du faux DataLoader)
    ds(page, "frequency").select_option("monthly"); attendre(page)                                                                    # mensuelle CHOISIE : fins de mois
    assert lignes(page) == [f"{len(dernier_par(D('2021-08-31'), D('2026-08-31'), MOIS))} pts"] == ["20 pts"]
    assert "historique partiel" in ds(page, "warn").inner_text()                                                                   # 5 ans demandés, 20 mois disponibles
    ds(page, "frequency").select_option("weekly"); attendre(page)
    attendu = dernier_par(D("2021-08-31"), D("2026-08-31"), SEMAINE)
    assert lignes(page) == [f"{len(attendu)} pts"]
    valider(page)
    b, s = liaison(graphique(enregistrer(page, pid), eid), "s1")
    assert b["dateRule"] == {"kind": "offset", "n": 5, "unit": "years"} and b["frequency"] == "weekly"
    assert [p["x"] for p in s["cachedPoints"]] == [j.isoformat() for j in attendu] and s["cachedPoints"][-1]["y"] == val(4, attendu[-1])
    avant = graphique(projet(page, pid), eid)
    page.locator("[data-ref=btnUndo]").click()                                                                                 # une opération d'historique
    assert "frequency" not in liaison(graphique(enregistrer(page, pid), eid), "s1")[0]
    page.locator("[data-ref=btnRedo]").click()
    assert graphique(enregistrer(page, pid), eid) == avant
    page.reload(); page.wait_for_selector(f"[data-dm-element-id='{eid}']")                                                       # F5 + réouverture
    ouvrir_dates(page, eid); page.wait_for_selector(".dm-cdp .dm-ds--chart [data-ds=presets] button"); attendre(page)
    assert ds(page, "frequency").input_value() == "weekly" and sidebar(page).locator("[data-ds-preset='5y']").get_attribute("aria-pressed") == "true"
    sidebar(page).locator("[data-act=cancel]").click(); page.wait_for_selector(".dm-cdp[data-step=grid]")
    assert graphique(projet(page, pid), eid) == avant                                                                          # réouverture + Annuler : rien de modifié


def test_plusieurs_series_commun_individuel_fin_relative(app):
    page, pid, ids = app()
    eid = ids["Combiné"]
    un_an = {"kind": "offset", "n": 1, "unit": "years"}
    regles(page, pid, eid, {"seriesId": "fixture_fonds|ZZF04 XX|NAV", "dateRule": un_an}, {"seriesId": "fixture_fonds|ZZF02 XX|NAV", "dateRule": un_an})
    ouvrir_dates(page, eid); page.wait_for_selector(".dm-cdp .dm-ds--chart [data-ds=presets] button"); attendre(page)
    d = sidebar(page)
    assert lignes(page) == ["12 pts", "12 pts"]                                                                                 # anciennes périodes, non modifiées : conventions P9-07
    assert d.locator(".dm-ds .resultline .rtype").all_inner_texts() == ["Commun · Mensuelle", "Commun · Mensuelle"]
    # réglage commun : début 1 an, fin 3 mois avant (fin relative indépendante)
    d.locator("[data-ds-preset='custom']").click()
    d.locator("[data-ds-n='end']").fill("3"); d.locator("[data-ds-u='end']").select_option("m"); d.locator("[data-ds-n='end']").press("Tab"); attendre(page)
    commun = len(dernier_par(D("2025-08-31"), D("2026-05-31"), MOIS))
    assert lignes(page) == [f"{commun} pts", f"{commun} pts"] and commun == 9
    # réglage individuel de la 2e série : 3 mois, trimestrielle
    ds(page, "scope").select_option(index=2)
    d.locator("[data-ds-preset='3m']").click(); ds(page, "frequency").select_option("quarterly"); attendre(page)
    ds(page, "scope").select_option("all"); attendre(page)
    indiv = len(dernier_par(D("2026-05-31"), D("2026-08-31"), TRIM))
    assert lignes(page) == [f"{commun} pts", f"{indiv} pts"] and indiv == 2
    assert d.locator(".dm-ds .resultline .rtype").all_inner_texts() == ["Commun · Mensuelle", "Perso. · Trimestrielle"]
    # le commun change : la série personnalisée garde ses réglages
    d.locator("[data-ds-preset='2y']").click(); attendre(page)
    assert lignes(page)[1] == f"{indiv} pts"
    d.locator("[data-ds-preset='custom']").click()
    d.locator("[data-ds-n='start']").fill("1"); d.locator("[data-ds-u='start']").select_option("y"); d.locator("[data-ds-n='start']").press("Tab")
    d.locator("[data-ds-n='end']").fill("3"); d.locator("[data-ds-u='end']").select_option("m"); d.locator("[data-ds-n='end']").press("Tab"); attendre(page)
    valider(page)
    g = graphique(enregistrer(page, pid), eid)
    b1, s1 = liaison(g, "s1")
    b2, s2 = liaison(g, "s2")
    assert b1["dateRule"] == {"kind": "offset", "n": 1, "unit": "years", "end": {"kind": "offset", "n": 3, "unit": "months"}} and b1["frequency"] == "monthly"
    assert b2["dateRule"] == {"kind": "offset", "n": 3, "unit": "months"} and b2["frequency"] == "quarterly"
    assert len(s1["cachedPoints"]) == commun and [p["x"] for p in s2["cachedPoints"]] == [j.isoformat() for j in dernier_par(D("2026-05-31"), D("2026-08-31"), TRIM)]
    assert b1["seriesId"].endswith("ZZF04 XX|NAV") and b2["seriesId"].endswith("ZZF02 XX|NAV")                                 # sources conservées
    page.locator("[data-ref=btnUndo]").click()
    g0 = graphique(enregistrer(page, pid), eid)
    assert liaison(g0, "s1")[0]["dateRule"] == un_an and "frequency" not in liaison(g0, "s1")[0]
    page.locator("[data-ref=btnRedo]").click()
    assert graphique(enregistrer(page, pid), eid) == g


def test_ytd_historique_conserve_puis_ytd_p10_25_au_1er_janvier(app):
    page, pid, ids = app()
    eid = ids["Combiné"]
    regles(page, pid, eid, {"seriesId": "fixture_fonds|ZZF04 XX|NAV", "dateRule": {"kind": "ytd"}})
    ouvrir_dates(page, eid); page.wait_for_selector(".dm-cdp .dm-ds--chart [data-ds=presets] button"); attendre(page)
    valider(page)                                                                                                              # aucune modification : règle et convention historiques
    b, s = liaison(graphique(enregistrer(page, pid), eid), "s1")
    assert b["dateRule"] == {"kind": "ytd"} and "frequency" not in b and s["cachedPoints"][0]["x"] == "2025-12-31"
    ouvrir_dates(page, eid); page.wait_for_selector(".dm-cdp .dm-ds--chart [data-ds=presets] button"); attendre(page)
    ds(page, "frequency").select_option("source"); attendre(page)                                                              # modification explicite : convention P10-25
    valider(page)
    b, s = liaison(graphique(enregistrer(page, pid), eid), "s1")
    attendu = [j for j in JOURS if D("2026-01-01") <= j <= D("2026-08-31")]
    assert b["dateRule"] == {"kind": "ytd"} and b["frequency"] == "source" and [p["x"] for p in s["cachedPoints"]] == [j.isoformat() for j in attendu]


def test_apercu_annulation_fenetre_deplacee_et_serie_indisponible(app):
    page, pid, ids = app()
    eid = ids["Combiné"]
    regles(page, pid, eid, {"seriesId": "fixture_fonds|ZZF04 XX|NAV", "dateRule": {"kind": "offset", "n": 1, "unit": "years"}})
    avant = graphique(projet(page, pid), eid)
    ouvrir_dates(page, eid); page.wait_for_selector(".dm-cdp .dm-ds--chart [data-ds=presets] button"); attendre(page)
    sidebar(page).locator("[data-ds-preset='3m']").click(); attendre(page)
    hist = page.evaluate("() => [document.querySelector('[data-ref=btnUndo]').disabled, document.querySelector('.dm-workspace-savestate').textContent]")
    sidebar(page).locator("[data-act=preview]").click()
    expect(sidebar(page).locator("[data-act=preview]")).to_have_attribute("aria-checked", "true")
    assert page.evaluate("() => [document.querySelector('[data-ref=btnUndo]').disabled, document.querySelector('.dm-workspace-savestate').textContent]") == hist   # aperçu : ni historique ni modification
    # fenêtre entière déplacée à la souris : durée conservée
    duree = ds(page, "duration").inner_text()
    box = page.locator(".dm-cdp [data-ds=chart] [data-handle=move]").bounding_box()
    page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2); page.mouse.down()
    page.mouse.move(box["x"] + box["width"] / 2 - 60, box["y"] + box["height"] / 2, steps=5); page.mouse.up()
    assert ds(page, "duration").inner_text() == duree and ds(page, "selectedDates").inner_text() != "31/05/2026 → 31/08/2026"
    sidebar(page).locator("[data-act=cancel]").click(); page.wait_for_selector(".dm-cdp[data-step=grid]")
    assert graphique(projet(page, pid), eid) == avant                                                                          # annulation : rien de modifié
    # série sans observation dans la période : indisponible, validation impossible
    ouvrir_dates(page, eid); page.wait_for_selector(".dm-cdp .dm-ds--chart [data-ds=presets] button"); attendre(page)
    ds(page, "fixed").click(); sidebar(page).locator("[data-ds-preset='custom']").click()
    sidebar(page).locator("[data-ds-date='fixedStart']").fill("2020-01-01"); sidebar(page).locator("[data-ds-date='fixedStart']").press("Tab")
    sidebar(page).locator("[data-ds-date='fixedEnd']").fill("2020-12-31"); sidebar(page).locator("[data-ds-date='fixedEnd']").press("Tab"); attendre(page)
    assert lignes(page)[0] == "Indisponible" and "Aucune observation" in ds(page, "warn").inner_text()   # 2e série (ancienne, sans période) : réglage propre, non affecté
    expect(sidebar(page).locator("[data-act=apply]")).to_be_disabled()
    assert "Aucune modification enregistrée" in ds(page, "batchStatus").inner_text()


def test_remplacement_source_conserve_periode_frequence_et_undo_sans_faux_conflit(app):
    """Défauts P10-25 : remplacer la source d'une série déjà liée ne remet pas la période à 5 ans ni la fréquence à mensuelle ;
    après Undo, rouvrir Dates relit le contexte courant et n'affiche pas « Le contexte a changé »."""
    page, pid, ids = app()
    eid = ids["Combiné"]
    regle = {"kind": "offset", "n": 1, "unit": "years", "end": {"kind": "offset", "n": 3, "unit": "months"}}
    regles(page, pid, eid, {"seriesId": "fixture_fonds|ZZF04 XX|NAV", "dateRule": regle})
    page.evaluate("""async ([id, eid]) => { const p = await (await fetch('api/projets/' + id)).json();
      const e = p.slides[0].elements.find(x => x.elementId === eid);
      e.bindings.find(b => b.bindingId === e.content.series[0].bindingId).frequency = 'weekly';
      const r = await fetch('api/projets/' + id, {method: 'PUT', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})}); if (!r.ok) throw new Error(await r.text()); }""",
                  [pid, eid])
    page.reload(); page.wait_for_selector(f"[data-dm-element-id='{eid}']")
    autre = liaison(graphique(projet(page, pid), eid), "s2")
    ouvrir_donnees(page, eid)
    relier(page, 0, "ZZF05", "fixture_fonds|ZZF05 XX|NAV")
    page.wait_for_selector(".dm-cdp .dm-ds--chart [data-ds=presets] button"); attendre(page)
    assert "contexte a changé" not in sidebar(page).inner_text()
    assert ds(page, "frequency").input_value() == "weekly"
    assert "Hebdomadaire" in sidebar(page).locator(".dm-ds .rtype").inner_text()
    attendu = dernier_par(D("2025-08-31"), D("2026-05-31"), SEMAINE)
    assert lignes(page) == [f"{len(attendu)} pts"]
    sidebar(page).locator("[data-input=confirm-replace]").check()
    valider(page)
    g = graphique(enregistrer(page, pid), eid)
    b, s = liaison(g, "s1")
    assert b["seriesId"] == "fixture_fonds|ZZF05 XX|NAV" and b["dateRule"] == regle and b["frequency"] == "weekly"
    assert [p["x"] for p in s["cachedPoints"]] == [j.isoformat() for j in attendu]
    assert [p["y"] for p in s["cachedPoints"]] == [val(5, j) for j in attendu]                                          # observations réelles de ZZF05, dates non déplacées
    assert liaison(g, "s2") == autre                                                                                     # l'autre série n'est pas réécrite
    page.locator("[data-ref=btnUndo]").click()
    b, _s = liaison(graphique(enregistrer(page, pid), eid), "s1")
    assert b["seriesId"] == "fixture_fonds|ZZF04 XX|NAV" and b["dateRule"] == regle and b["frequency"] == "weekly"       # Undo : source, période et fréquence d'avant le remplacement
    ouvrir_dates(page, eid); page.wait_for_selector(".dm-cdp .dm-ds--chart [data-ds=presets] button"); attendre(page)
    assert sidebar(page).locator("[data-ds-error]").count() == 0
    assert "contexte a changé" not in sidebar(page).inner_text()
    assert ds(page, "frequency").input_value() == "weekly" and lignes(page)[0] == f"{len(attendu)} pts"
    fin = attendu[-1]
    bornes = ds(page, "bounds").inner_text().replace("\u202f", "").replace("\xa0", "")
    assert f"{val(4, fin):.2f}".replace(".", ",") in bornes                                          # source restaurée ZZF04, pas les valeurs ZZF05
    assert f"{val(5, fin):.2f}".replace(".", ",") not in bornes
    sidebar(page).locator("[data-act=cancel]").click(); page.wait_for_selector(".dm-cdp[data-step=grid]")
    assert liaison(graphique(projet(page, pid), eid), "s1")[0] == b                                                      # réouverture + Annuler : rien d'enregistré

