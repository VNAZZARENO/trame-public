"""Phase 9 batch 02 — clôture D1 : statut du Repérage d'une série de graphique à période enregistrée (dateRule P9-07).

Le Repérage applique les mêmes contraintes que la page Dates (DM.tableData.chartPeriod) : une fin fixe postérieure au reporting,
ou un début postérieur à la fin, n'est jamais vert ; une fin fixe valide est vérifiée à SA date ; une période dynamique suit
le reporting ; sans date du reporting, comportements déjà validés (dynamique : non vérifiable ; fin fixe : vérifiée à sa date).
Faux DataLoader déterministe des tests Phase 5 (ZZF01 XX = 100 + mois + jour / 100, jours ouvrés jusqu'au 31/08/2026).
"""
import datetime as dt

import pytest

import test_phase5_sidebar_donnees as t5
from test_p6_batch03_statuts import app, attendre, creer, reperage, statut, trame  # noqa: F401


def fins_de_mois(debut, fin):
    """Dernière observation réelle de chaque mois de ZZF01 XX dans [debut ; fin] : [[date, valeur]]."""
    out = {}
    for j in t5.JOURS:
        if debut <= j.isoformat() <= fin:
            out[j.isoformat()[:7]] = [j.isoformat(), t5.valeur("ZZF01 XX", j)]
    return [out[k] for k in sorted(out)]


def preparer(page, pid, regle, points, reporting):
    creer(page, pid, graphe={"series": [{"label": "Série A", "ticker": "ZZF01", "points": points}]}, reporting=reporting)
    if regle is not None:
        page.evaluate("""async ([id, regle]) => { const p = await (await fetch('api/projets/' + id)).json();
          p.slides[0].elements.find(e => e.elementId === 'g0').bindings[0].dateRule = regle;
          const r = await fetch('api/projets/' + id, {method: 'PUT', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
          if (!r.ok) throw new Error(await r.text()); }""", [pid, regle])
        page.reload()
        page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='g0']")


def verifier(page):
    reperage(page, True)
    attendre(page)
    return statut(page, "g0|global")


SIX_MOIS = {"kind": "offset", "n": 6, "unit": "months"}
CAS = [
    # nom, règle, points (début, fin), reporting, statut attendu
    ("fin fixe antérieure au reporting", dict(SIX_MOIS, reference="2026-06-30"), ("2026-01-01", "2026-06-30"), "2026-08-31", "ok"),
    ("fin fixe égale au reporting", dict(SIX_MOIS, reference="2026-07-31"), ("2026-02-01", "2026-07-31"), "2026-07-31", "ok"),
    ("fin fixe postérieure au reporting", dict(SIX_MOIS, reference="2026-08-31"), ("2026-03-01", "2026-08-31"), "2026-07-31", "error"),
    ("début postérieur à la fin (date précise après le reporting)", {"kind": "fixed", "date": "2026-08-14"}, ("2026-07-01", "2026-07-31"), "2026-07-31", "error"),
    ("observation postérieure à la fin fixe", dict(SIX_MOIS, reference="2026-06-30"), ("2026-01-01", "2026-07-31"), "2026-08-31", "error"),
    ("dynamique 1 an", {"kind": "offset", "n": 1, "unit": "years"}, ("2025-09-01", "2026-08-31"), "2026-08-31", "ok"),
    ("dynamique YTD", {"kind": "ytd"}, ("2025-12-01", "2026-08-31"), "2026-08-31", "ok"),
    ("historique incomplet (10 ans)", {"kind": "offset", "n": 10, "unit": "years"}, ("2016-08-31", "2026-08-31"), "2026-08-31", "ok"),
    ("dynamique, points au-delà du reporting", {"kind": "offset", "n": 1, "unit": "years"}, ("2025-08-01", "2026-08-31"), "2026-07-31", "error"),
    # P10-26 (D2) : sans date du reporting, une période dynamique est vérifiée à la date du jour à Paris (ici 31/08/2026) : plus « non vérifiable »
    ("sans reporting, dynamique", {"kind": "offset", "n": 1, "unit": "years"}, ("2025-09-01", "2026-08-31"), None, "ok"),
    ("sans reporting, fin fixe", dict(SIX_MOIS, reference="2026-06-30"), ("2026-01-01", "2026-06-30"), None, "ok"),
    ("liaison antérieure sans période", None, ("2026-03-01", "2026-08-31"), "2026-08-31", "ok"),
]


@pytest.mark.parametrize("nom,regle,bornes,reporting,attendu", CAS, ids=[c[0] for c in CAS])
def test_d1_statut_de_la_periode(app, nom, regle, bornes, reporting, attendu):
    page, pid = app()
    preparer(page, pid, regle, fins_de_mois(*bornes), reporting)
    assert verifier(page) == attendu, nom


def test_d1_reporting_deplace_vers_une_date_anterieure(app):
    page, pid = app()
    preparer(page, pid, dict(SIX_MOIS, reference="2026-08-31"), fins_de_mois("2026-03-01", "2026-08-31"), "2026-08-31")
    assert verifier(page) == "ok"
    page.add_init_script("window.TRAME_PARIS_TODAY = '2026-07-31'")   # P10-26 (D2) : la date de Paris remplace la date du reporting comme ancre
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='g0']")
    assert verifier(page) == "error"                      # la fin fixe (31/08) est devenue postérieure à aujourd'hui à Paris (31/07)
    page.locator(".dm-workspace-slide [data-dm-element-id='g0']").click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Données", exact=True).click()
    message = page.locator(".dm-panel-data__status li").first.inner_text()
    assert "postérieure à aujourd’hui (31/07/2026)" in message, message
