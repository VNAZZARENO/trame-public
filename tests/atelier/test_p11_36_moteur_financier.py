"""P11-36 — moteur financier du benchmark synthétique : résultats attendus calculés INDÉPENDAMMENT (Fraction, formulation par
poids : w' = w(1+r)/(1+Σ w r) ; le moteur, lui, suit des positions) sur séries entièrement synthétiques. Aucune donnée réelle.

Le moteur (static/js/atelier/benchmark-engine.js) tourne dans Edge via Playwright ; aucun DataLoader, aucune présentation.
"""
from __future__ import annotations

import json
from datetime import date, timedelta
from fractions import Fraction

import pytest

PIT = "2026-06-30"
TOL = 1e-9


# --- jeu synthétique ---------------------------------------------------------------------------------------------
def jours_ouvres(a: date, b: date):
    d = a
    while d <= b:
        if d.weekday() < 5:
            yield d
        d += timedelta(days=1)


FERIES = {date(2025, 4, 18), date(2025, 12, 25), date(2026, 1, 1), date(2026, 4, 3)}   # fermetures de TOUS les marchés (hors calendrier)
CALENDRIER = [d for d in jours_ouvres(date(2025, 1, 2), date(2026, 6, 30)) if d not in FERIES]


def niveaux(graine: int, base: int, manquants=lambda d: False, debut: date | None = None, fin: date | None = None):
    """Niveaux rationnels déterministes (variations de ±1 %) ; `manquants(d)` : jours sans observation pour cette série."""
    out, v = [], Fraction(base)
    for i, d in enumerate(CALENDRIER):
        v = v * (1 + Fraction(((graine * (i + 3) * 7919) % 2001) - 1000, 100000))
        if (debut and d < debut) or (fin and d > fin) or manquants(d):
            continue
        out.append((d.isoformat(), v))
    return out


def change(graine: int, base: str):
    out, v = [], Fraction(base)
    for i, d in enumerate(CALENDRIER):
        v = v * (1 + Fraction(((graine * (i + 5) * 104729) % 601) - 300, 100000))
        out.append((d.isoformat(), v))
    return out


A = "u|ACT|PX"; B = "u|OBL|PX"; C = "u|USA|PX"; D = "u|JAP|PX"; FXU = "fx|EURUSD|PX"; FXJ = "fx|JPYEUR|PX"; CMP = "u|CMP|PX"
DONNEES = {
    A: niveaux(3, 100),
    B: niveaux(5, 100, manquants=lambda d: d.day in (7, 8, 9) and d.month in (2, 5)),                # trous de 1 à 3 dates : fermetures probables / manquantes
    C: niveaux(7, 100),
    D: niveaux(11, 10000),
    FXU: change(13, "1.10"),     # 1 EUR = x USD  (local_per_ref pour un composant en USD)
    FXJ: change(17, "0.0062"),   # 1 JPY = x EUR  (ref_per_local pour un composant en JPY)
    CMP: niveaux(19, 100),
}


def js(niv):
    return [{"date": d, "value": float(v)} for d, v in niv]


def cfg(rebalance="monthly", periode=None, comps=None, compare=None, devise="EUR", fx=None):
    comps = comps or [(A, "33.33", "EUR"), (B, "41.17", "EUR"), (C, "25.5", "USD")]
    return {"contract": "trame-benchmark-1", "name": "Banc", "rebalance": rebalance, "currency": devise,
            "period": periode or {"kind": "custom", "start": "2025-03-14", "end": "2026-05-29"},
            "components": [{"seriesId": s, "weight": float(p), "currency": c, "nature": "total"} for s, p, c in comps],
            "compare": compare, "fx": fx if fx is not None else {"USD/EUR": {"seriesId": FXU, "quote": "local_per_ref"}}, "calc": None}


def periode_cle(d: str, mode: str) -> str:
    return d[:7] if mode == "monthly" else d[:4] + "Q" + str((int(d[5:7]) - 1) // 3) if mode == "quarterly" else d[:4]


def asof(serie, jour):
    best = None
    for d, v in serie:
        if d <= jour:
            best = v
        else:
            break
    return best


def attendu(config, donnees, debut, fin, ref="EUR"):
    """Référence indépendante : poids dérivants, croissance du portefeuille par 1 + Σ w·r (Fraction exactes)."""
    comps = config["components"]
    union = sorted({d for c in comps for d, _ in donnees[c["seriesId"]] if d <= fin})
    base = max(d for d in union if d <= debut)
    dates = [d for d in union if d >= base]

    def niveau(c, d):
        v = asof(donnees[c["seriesId"]], d)
        if c["currency"] == ref:
            return v
        f = config["fx"][f"{c['currency']}/{ref}"]
        x = asof(donnees[f["seriesId"]], d)
        return v * (x if f["quote"] == "ref_per_local" else 1 / x)

    P = [[niveau(c, d) for d in dates] for c in comps]
    cible = [Fraction(str(c["weight"])) / 100 for c in comps]
    w, G, perf = cible[:], Fraction(1), [Fraction(0)]
    for t in range(1, len(dates)):
        mode = config["rebalance"]
        if mode == "daily" or (mode != "none" and periode_cle(dates[t], mode) != periode_cle(dates[t - 1], mode)):
            w = cible[:]
        r = [P[k][t] / P[k][t - 1] - 1 for k in range(len(comps))]
        rp = sum(w[k] * r[k] for k in range(len(comps)))
        G *= 1 + rp
        w = [w[k] * (1 + r[k]) / (1 + rp) for k in range(len(comps))]
        perf.append((G - 1) * 100)
    return dates, [float(x) for x in perf]


# --- banc navigateur ---------------------------------------------------------------------------------------------
@pytest.fixture
def moteur(navigateur, adresse):
    ctx = navigateur.new_context()
    page = ctx.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{adresse}/tests/atelier/fixtures/benchmark_moteur.html")
    page.wait_for_function("window.DeckMaker && DeckMaker.benchmark && DeckMaker.benchmark.compute")

    def calculer(config, donnees=None, pit=PIT, fresh=None, truncated=None):
        niv = {k: js(v) for k, v in (donnees or DONNEES).items()}
        return page.evaluate("""([c, n, p, f, t]) => DeckMaker.benchmark.compute(c, {levels: n, truncated: t || {}}, {pit: p, fresh: f ? (id => f[id]) : undefined})""",
                             [config, niv, pit, fresh, truncated])
    yield calculer, page
    ctx.close()
    assert not erreurs, erreurs


def verifier(res, config, donnees=None, debut="2025-03-14", fin="2026-05-29"):
    assert res.get("ok"), res
    dates, perf = attendu(config, donnees or DONNEES, debut, fin)
    assert res["dates"] == dates
    assert len(res["series"]) == len(perf)
    ecart = max(abs(a - b) for a, b in zip(res["series"], perf))
    assert ecart < TOL, ecart
    assert res["series"][0] == 0
    return dates, perf


# --- 1. cinq modes de rebalancement, pondérations décimales, FX, performances cumulées --------------------------------
@pytest.mark.parametrize("mode", ["daily", "monthly", "quarterly", "yearly", "none"])
def test_rebalancements_ponderations_decimales_et_fx(moteur, mode):
    calculer, _ = moteur
    c = cfg(mode)
    dates, perf = verifier(calculer(c), c)
    assert abs(perf[-1] - float(Fraction(perf[-1]).limit_denominator(10 ** 12))) < 1e-9
    assert dates[0] == "2025-03-14"          # base = dernier niveau ≤ début demandé (vendredi 14 mars 2025 observé)


def test_modes_differents_donnent_des_chemins_differents(moteur):
    calculer, _ = moteur
    finals = {m: calculer(cfg(m))["perf"] for m in ("daily", "monthly", "quarterly", "yearly", "none")}
    assert len({round(v, 6) for v in finals.values()}) == 5, finals   # pas une moyenne de prix : chaque convention a sa dérive propre


def test_jamais_une_moyenne_ponderee_de_prix(moteur):
    calculer, _ = moteur
    c = cfg("none")
    res = calculer(c)
    d0, d1 = res["dates"][0], res["dates"][-1]
    naive = sum(float(p) / 100 * (float(asof(DONNEES[s], d1)) / float(asof(DONNEES[s], d0))) for s, p, _ in [(A, "33.33", "EUR"), (B, "41.17", "EUR"), (C, "25.5", "USD")])
    assert abs(res["perf"] - (naive - 1) * 100) > 1e-6   # la formule naïve (prix locaux, sans change) n'est pas le résultat


def test_conversion_fx_deux_sens_et_comparaison(moteur):
    calculer, _ = moteur
    comps = [(A, "50", "EUR"), (C, "30", "USD"), (D, "20", "JPY")]
    fx = {"USD/EUR": {"seriesId": FXU, "quote": "local_per_ref"}, "JPY/EUR": {"seriesId": FXJ, "quote": "ref_per_local"}}
    c = cfg("quarterly", comps=comps, fx=fx, compare={"seriesId": C, "currency": "USD", "nature": "price"})
    res = calculer(c)
    verifier(res, c)
    # comparaison : niveau converti / niveau converti à la base − 1
    d = res["dates"]
    conv = lambda j: asof(DONNEES[C], j) / asof(DONNEES[FXU], j)
    exp = [float((conv(x) / conv(d[0]) - 1) * 100) for x in d]
    assert max(abs(a - b) for a, b in zip(res["compare"], exp)) < TOL
    assert abs(res["compPerf"] - exp[-1]) < TOL


def test_fx_manquant_ou_sens_absent_refuse_sans_inventer(moteur):
    calculer, _ = moteur
    res = calculer(cfg("daily", fx={}))
    assert res.get("error") and res["fxMissing"] == "USD/EUR"


# --- 2. périodes fixes et variables, base as-of, Max ---------------------------------------------------------------
def test_periodes_variables_suivent_le_pit_et_base_asof(moteur):
    calculer, page = moteur
    for kind, debut in (("ytd", "2025-12-31"), ("1y", "2025-06-30")):
        c = cfg("monthly", periode={"kind": kind})
        res = calculer(c)
        verifier(res, c, debut=debut, fin=PIT)
        assert res["requestedEnd"] == PIT and res["requestedStart"] == debut
    # le début « 2025-12-27 » (samedi) retombe sur le dernier niveau observé avant (26/12)
    c = cfg("daily", periode={"kind": "custom", "start": "2025-12-27", "end": "2026-03-31"})
    res = calculer(c)
    assert res["start"] == "2025-12-26"


def test_periode_fixe_independante_du_pit(moteur):
    calculer, _ = moteur
    c = cfg("monthly")
    a, b = calculer(c, pit="2026-06-30"), calculer(c, pit="2026-07-15")
    assert a["series"] == b["series"] and a["dates"] == b["dates"]


def test_fin_personnalisee_future_refusee(moteur):
    calculer, _ = moteur
    res = calculer(cfg("daily", periode={"kind": "custom", "start": "2026-01-02", "end": "2026-07-31"}))
    assert res.get("error") and "future" in res["error"]


def test_max_historique_commun_et_couverture(moteur):
    calculer, _ = moteur
    donnees = dict(DONNEES)
    donnees[B] = niveaux(5, 100, debut=date(2025, 6, 2))     # B ne démarre que le 2 juin 2025
    c = cfg("monthly", periode={"kind": "custom", "start": "2025-03-03", "end": "2026-05-29"})
    res = calculer(c, donnees)
    assert res["code"] == "coverage" and res["seriesId"] == B and res["commonStart"] == "2025-06-02" and "02/06/2025" in res["error"]
    cm = cfg("monthly", periode={"kind": "max"})
    res = calculer(cm, donnees, truncated={B: True})
    assert res["ok"] and res["start"] == "2025-06-02" and res["notes"]      # Max = historique commun, limite du DataLoader signalée
    verifier(res, cm, donnees, debut="2025-06-02", fin=PIT)


# --- 3. données manquantes, fermetures, fraîcheur ------------------------------------------------------------------
def test_fermetures_probables_et_observations_manquantes(moteur):
    calculer, _ = moteur
    donnees = dict(DONNEES)
    donnees[B] = niveaux(5, 100, manquants=lambda d: (d.month == 3 and 10 <= d.day <= 20))   # ≈ 9 dates consécutives sans observation
    c = cfg("daily")
    res = calculer(c, donnees)
    verifier(res, c, donnees)                                      # niveau reporté, jamais interpolé
    detail = {x["seriesId"]: x for x in res["components"]}
    assert detail[B]["missing"] >= 6 and detail[B]["maxGapBd"] > 5
    assert res["state"] == "partial" and any("manquantes" in w for w in res["warnings"])
    # trous courts (≤ 2 dates) : fermetures probables, pas d'avertissement
    court = dict(DONNEES); court[B] = niveaux(5, 100, manquants=lambda d: d in (date(2025, 8, 12), date(2025, 8, 13)))
    r2 = calculer(c, court)
    assert r2["state"] == "ok" and {x["seriesId"]: x for x in r2["components"]}[B]["closures"] == 2


def test_jamais_a_jour_au_dela_du_seuil_de_fraicheur(moteur):
    calculer, _ = moteur
    donnees = dict(DONNEES)
    donnees[C] = niveaux(7, 100, fin=date(2026, 6, 10))           # C s'arrête 20 jours avant le PIT
    c = cfg("daily", periode={"kind": "ytd"})
    res = calculer(c, donnees)
    assert res["ok"] and res["state"] == "partial" and any("seuil de fraîcheur" in w for w in res["warnings"])
    assert calculer(c, DONNEES)["state"] == "ok"
    # seuil configurable par série
    assert calculer(c, donnees, fresh={C: 30})["state"] == "ok"


def test_series_invalides(moteur):
    calculer, _ = moteur
    donnees = dict(DONNEES)
    donnees[A] = [(d, v if i != 100 else Fraction(-1)) for i, (d, v) in enumerate(DONNEES[A])]   # V158 (D3) : niveau invalide DANS la période utile
    assert calculer(cfg("daily"), donnees)["code"] == "bad-level"
    vide = dict(DONNEES); vide[A] = []
    assert calculer(cfg("daily"), vide)["code"] == "data-missing"


# --- 4. absence de look-ahead ------------------------------------------------------------------------------------------
def test_aucune_observation_future_n_entre_dans_le_resultat(moteur):
    calculer, _ = moteur
    c = cfg("quarterly", periode={"kind": "custom", "start": "2025-03-14", "end": "2025-11-28"})
    res = calculer(c)
    # perturbation brutale de TOUTES les données postérieures à la fin : résultat strictement identique
    perturbe = {s: [(d, v * (1000 if d > "2025-11-28" else 1)) for d, v in niv] for s, niv in DONNEES.items()}
    res2 = calculer(c, perturbe)
    assert res["series"] == res2["series"] and res["dates"] == res2["dates"]
    # et chaque préfixe du résultat long est celui du calcul arrêté plus tôt (aucune valeur ne dépend de dates ultérieures)
    long = calculer(cfg("quarterly", periode={"kind": "custom", "start": "2025-03-14", "end": "2026-05-29"}))
    n = len(res["series"])
    assert max(abs(a - b) for a, b in zip(long["series"][:n], res["series"])) < TOL


# --- 5. validation de la composition (interdits) -----------------------------------------------------------------------
@pytest.mark.parametrize("modif,attendu_msg", [
    (lambda c: c["components"].append(dict(c["components"][0])), "qu’une fois"),
    (lambda c: c["components"][0].update(weight=-1), "entre 0 et 100"),
    (lambda c: c["components"][0].update(weight=101), "entre 0 et 100"),
    (lambda c: c["components"][0].update(weight=40), "100 %"),
    (lambda c: c["components"][0].update(currency=""), "devise"),
    (lambda c: c.update(components=[]), "au moins une série"),
    (lambda c: c.update(rebalance="hebdo"), "rebalancement"),
])
def test_compositions_invalides_refusees(moteur, modif, attendu_msg):
    calculer, _ = moteur
    c = cfg("daily")
    modif(c)
    res = calculer(c)
    assert res.get("error") and attendu_msg.lower() in res["error"].lower(), res


def test_equiponderation_somme_exacte(moteur):
    _, page = moteur
    for n in (1, 3, 7, 11):
        w = page.evaluate("n => DeckMaker.benchmark.equalWeights(n)", n)
        assert abs(sum(w) - 100) < 1e-9 and len(w) == n


def test_configuration_enregistree_stricte(moteur):
    calculer, page = moteur
    c = cfg("monthly")
    res = calculer(c)
    calc = page.evaluate("([c, p]) => { const r = DeckMaker.benchmark.compute(c, {levels: p}, {pit: '" + PIT + "'}); return DeckMaker.benchmark.calcRecord(r, '" + PIT + "', null); }",
                         [c, {k: js(v) for k, v in DONNEES.items()}])
    c["calc"] = calc
    assert page.evaluate("c => DeckMaker.benchmark.validateStored(c)", c) == {"ok": True}
    c["extra"] = 1
    assert "inconnue" in page.evaluate("c => DeckMaker.benchmark.validateStored(c)", c)["error"]
    st = lambda calc_state, pit, cc: page.evaluate("([c, t]) => DeckMaker.benchmark.statusOf(c, t, null).key", [cc, pit])
    c.pop("extra")
    assert st(None, PIT, c) == "fixe"                                   # période personnalisée : fixe
    c["period"] = {"kind": "1y"}
    assert st(None, PIT, c) == "a_jour" and st(None, "2026-07-01", c) == "perimee"
    c["calc"]["state"] = "partial"
    assert st(None, PIT, c) == "partielle"                              # jamais « à jour » si partiel
    c["period"] = {"kind": "custom", "start": "2025-03-14", "end": "2026-05-29"}
    assert st(None, PIT, c) == "partielle"                              # une période fixe ne masque pas un calcul partiel
    assert page.evaluate("([c]) => DeckMaker.benchmark.statusOf(c, '" + PIT + "', {kind: 'error', message: 'x'}).key", [c]) == "erreur"
