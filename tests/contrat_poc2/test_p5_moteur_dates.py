"""Phase 5 (TASK 17, 21, 22) — moteur des dates des cellules (static/js/atelier/table-data.js), dans Edge.

Calcul pur : dates demandées, observation réellement trouvée, fallback borné, répartition. Points synthétiques.
"""
from __future__ import annotations

import pytest


@pytest.fixture(scope="module")
def moteur(contrat):
    contrat.add_script_tag(url="/static/js/atelier/table-data.js")
    contrat.wait_for_function("() => window.DeckMaker && DeckMaker.tableData")
    return contrat


def demandee(page, regle, reporting="2026-08-31"):
    return page.evaluate("([r, d]) => DeckMaker.tableData.requestedDate(r, d)", [regle, reporting])


def off(n, unite, **k):
    return {"kind": "offset", "n": n, "unit": unite, **k}


@pytest.mark.parametrize("regle,reporting,attendu", [
    (off(5, "days"), "2026-08-31", "2026-08-26"),            # 5 jours CALENDAIRES, week-end compris
    (off(1, "days"), "2026-08-31", "2026-08-30"),
    (off(7, "days"), "2026-03-03", "2026-02-24"),
    (off(15, "days"), "2026-08-31", "2026-08-16"),
    (off(0, "days"), "2026-08-31", "2026-08-31"),
    (off(1, "months"), "2026-08-15", "2026-07-15"),
    (off(1, "months"), "2026-03-31", "2026-02-28"),           # fin de mois
    (off(1, "months"), "2024-03-31", "2024-02-29"),           # bissextile
    (off(1, "months"), "2026-03-30", "2026-02-28"),           # borné au mois
    (off(1, "months"), "2026-09-30", "2026-08-31"),           # règle fin de mois
    (off(2, "months"), "2026-09-30", "2026-07-31"),
    (off(3, "months"), "2026-08-31", "2026-05-31"),
    (off(6, "months"), "2026-08-31", "2026-02-28"),
    (off(12, "months"), "2026-01-31", "2025-01-31"),
    (off(1, "years"), "2024-02-29", "2023-02-28"),
    (off(1, "years"), "2025-02-28", "2024-02-29"),           # fin de mois → fin de mois
    (off(1, "years"), "2026-08-15", "2025-08-15"),
    ({"kind": "ytd"}, "2026-08-31", "2025-12-31"),
    ({"kind": "ytd"}, "2026-01-02", "2025-12-31"),
    ({"kind": "report"}, "2026-08-31", "2026-08-31"),
    ({"kind": "latest"}, "2026-08-31", "2026-08-31"),
    ({"kind": "fixed", "date": "2026-06-30"}, "2026-08-31", "2026-06-30"),
    # P10-26 (D2, arbitrage du 19/11) : une ancienne `reference` ne fige plus la date de calcul d'une règle variable ; l'ancre est « aujourd'hui » (ici posée par le drapeau de test)
    (off(3, "months", reference="2026-06-30"), "2026-08-31", "2026-05-31"),
    ({"kind": "report", "reference": "2026-06-30"}, "2026-08-31", "2026-08-31"),
    ({"kind": "ytd", "reference": "2025-03-15"}, "2026-08-31", "2025-12-31"),
])
def test_date_demandee(moteur, regle, reporting, attendu):
    assert demandee(moteur, regle, reporting) == {"date": attendu, "reference": reporting}


@pytest.mark.parametrize("regle,reporting,message", [
    (off("", "days"), "2026-08-31", "Nombre manquant"),        # champ vide ≠ 0 jour (anomalie du POC)
    (off(None, "days"), "2026-08-31", "Nombre manquant"),
    (off(-1, "days"), "2026-08-31", "négatif"),
    (off(1.5, "months"), "2026-08-31", "entier"),
    (off("5", "days"), "2026-08-31", "entier"),
    (off(10001, "days"), "2026-08-31", "trop grand"),
    (off(5, "sessions"), "2026-08-31", "Unité"),
    ({"kind": "fixed", "date": ""}, "2026-08-31", "invalide"),
    ({"kind": "fixed", "date": "2026-09-01"}, "2026-08-31", "postérieure"),   # date future = look-ahead
    # P10-26 : « reporting non définie » / « invalide » supprimés — l'ancre est la date du jour à Paris, un paramètre reporting absent ou invalide n'a plus d'effet
    # (couvert par test_p10_26_modele_dates : jamais la date de la machine, jamais la dernière observation).
    ({"kind": "monthend"}, "2026-08-31", "inconnue"),
])
def test_saisie_invalide(moteur, regle, reporting, message):
    r = demandee(moteur, regle, reporting)
    assert "error" in r and message in r["error"], r


def test_lecture_du_nombre(moteur):
    assert moteur.evaluate("() => ['', ' ', '5', '05', '-1', '1,5', 'abc'].map(DeckMaker.tableData.parseCount)") == \
        ["", "", 5, 5, "-1", "1,5", "abc"]


# Série quotidienne synthétique : jours ouvrés d'août 2026 (week-ends absents), valeur = jour du mois.
JOURS = [f"2026-08-{d:02d}" for d in range(1, 32) if d not in (1, 2, 8, 9, 15, 16, 22, 23, 29, 30)]
QUOTIDIENNE = [{"date": j, "value": float(int(j[-2:]))} for j in JOURS]
MENSUELLE = [{"date": d, "value": v} for d, v in (("2026-05-31", 5.0), ("2026-06-30", 6.0), ("2026-07-31", 7.0), ("2026-08-31", 8.0))]


def resoudre(page, regle, points, reporting="2026-08-31", frequence="daily"):
    return page.evaluate("([r, p, d, f]) => DeckMaker.tableData.resolve(r, p, {reportingDate: d, frequency: f})",
                         [regle, points, reporting, frequence])


def test_observation_exacte_et_fallback_week_end(moteur):
    r = resoudre(moteur, off(5, "days"), QUOTIDIENNE)                    # 26/08 : mercredi
    assert (r["value"], r["observed"], r["requested"], r["gapDays"]) == (26.0, "2026-08-26", "2026-08-26", 0)
    r = resoudre(moteur, off(1, "days"), QUOTIDIENNE)                    # 30/08 : dimanche → vendredi 28
    assert (r["value"], r["observed"], r["requested"], r["gapDays"]) == (28.0, "2026-08-28", "2026-08-30", 2)


def test_aucune_observation_posterieure(moteur):
    r = resoudre(moteur, {"kind": "report"}, QUOTIDIENNE, reporting="2026-08-16")   # dimanche ; 17/08 existe
    assert r["observed"] == "2026-08-14" and r["value"] == 14.0


def test_observation_trop_ancienne_et_derniere_disponible(moteur):
    r = resoudre(moteur, {"kind": "report"}, QUOTIDIENNE, reporting="2026-09-30")
    assert "trop ancienne" in r["error"] and "31/08/2026" in r["error"] and r["lastAvailable"] == "2026-08-31"
    r = resoudre(moteur, {"kind": "latest"}, QUOTIDIENNE, reporting="2026-09-30")    # non bornée, signalée
    assert (r["value"], r["observed"], r["gapDays"]) == (31.0, "2026-08-31", 30) and "ancienne" in r["warning"]


def test_serie_mensuelle(moteur):
    r = resoudre(moteur, off(1, "months"), MENSUELLE, reporting="2026-09-30", frequence="monthly")
    assert (r["value"], r["observed"]) == (8.0, "2026-08-31")             # fin de mois : août, pas juillet
    r = resoudre(moteur, {"kind": "report"}, MENSUELLE, reporting="2026-10-28", frequence="monthly")
    assert "trop ancienne" in r["error"]                                  # 58 j > 45 j


def test_absences(moteur):
    assert "Aucune observation pour cette série" in resoudre(moteur, {"kind": "report"}, [])["error"]
    r = resoudre(moteur, {"kind": "ytd"}, QUOTIDIENNE)
    assert "Aucune observation au 31/12/2025" in r["error"] and "03/08/2026" in r["error"]
    trou = [{"date": "2026-08-27", "value": 1.0}, {"date": "2026-08-28", "value": None}]
    assert "Valeur absente" in resoudre(moteur, off(3, "days"), trou)["error"]   # jamais de valeur inventée


def test_historique_tronque(moteur):
    pts = moteur.evaluate("() => Array.from({length: 5000}, (_, i) => ({date: new Date(Date.UTC(2010, 0, 1 + i)).toISOString().slice(0, 10), value: i}))")
    r = resoudre(moteur, {"kind": "fixed", "date": "2005-01-03"}, pts, reporting="2026-08-31")
    assert "Historique chargé insuffisant" in r["error"]


def cellules(lignes, colonnes):
    return [{"id": f"{r}-{c}", "row": r, "col": c} for r in range(lignes) for c in range(colonnes)]


def repartir(page, cells, base, **opts):
    return page.evaluate("([c, b, o]) => DeckMaker.tableData.distribute(c, b, o)", [cells, base, opts])


def test_repartition_10_fonds_12_mois(moteur):
    r = repartir(moteur, cellules(10, 12), {"kind": "report"}, mode="cols", step=1, unit="months")["rules"]
    assert len(r) == 120
    assert r["0-0"] == {"kind": "report"} and r["9-0"] == {"kind": "report"}
    assert r["0-1"] == r["9-1"] == {"kind": "offset", "n": 1, "unit": "months"}
    assert r["4-11"] == {"kind": "offset", "n": 11, "unit": "months"}
    dates = [demandee(moteur, r[f"0-{c}"], "2026-08-31")["date"] for c in range(3)]
    assert dates == ["2026-08-31", "2026-07-31", "2026-06-30"]           # août, juillet, juin


def test_repartition_verticale_ordre_croissant_et_reference(moteur):
    r = repartir(moteur, cellules(3, 1), off(1, "months", reference="2026-06-30"), mode="rows", step=2, unit="months", order="asc")["rules"]
    assert [r[f"{i}-0"]["n"] for i in range(3)] == [5, 3, 1]
    assert all(x["reference"] == "2026-06-30" for x in r.values())


def test_repartition_plages_non_contigues_et_date_precise(moteur):
    cells = [{"id": "a", "row": 0, "col": 0}, {"id": "b", "row": 0, "col": 4}, {"id": "c", "row": 5, "col": 9}]
    r = repartir(moteur, cells, {"kind": "fixed", "date": "2026-08-31"}, mode="cols", step=1, unit="months")["rules"]
    assert [r[k]["date"] for k in "abc"] == ["2026-08-31", "2026-07-31", "2026-06-30"]
    r = repartir(moteur, cells, {"kind": "report"}, mode="sequence", step=7, unit="days")["rules"]
    assert [r[k].get("n", 0) for k in "abc"] == [0, 7, 14]


def test_repartition_refusee(moteur):
    assert "error" in repartir(moteur, cellules(1, 3), {"kind": "latest"}, mode="cols", step=1, unit="months")
    assert "error" in repartir(moteur, cellules(1, 3), {"kind": "report"}, mode="cols", step="", unit="months")
    assert "même unité" in repartir(moteur, cellules(1, 3), off(1, "years"), mode="cols", step=1, unit="months")["error"]
    same = repartir(moteur, cellules(2, 2), off(3, "months"), mode="same")["rules"]
    assert all(v == {"kind": "offset", "n": 3, "unit": "months"} for v in same.values())
