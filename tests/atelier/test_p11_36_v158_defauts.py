"""P11-36 — PATCH FINANCIER V158 : les quatre défauts du contre-audit de V156, reproduits puis corrigés (moteur JS, séries 100 % synthétiques).

D1 compatibilité financière (taux 4 % → 5 % = +25 % de « performance »), D2 interruptions des séries FX / comparaison / base,
D3 indépendance des calculs historiques (observation future invalide), D4 révision d'une observation intermédiaire (empreinte).
Ces tests n'utilisent que l'API publique de V156 (compute, calcRecord, statusOf, validateStored) : lancés sur V156, ils ÉCHOUENT sur les défauts ;
lancés sur V158, ils passent. Référence de non-régression : tests/atelier/fixtures/benchmark-engine-v156.js (moteur V156 figé).
"""
from __future__ import annotations

import json
import os
from datetime import date
from fractions import Fraction
from pathlib import Path

import pytest

from test_p11_36_moteur_financier import A, B, C, CALENDRIER, CMP, DONNEES, FXU, PIT, TOL, attendu, cfg, js, moteur, niveaux, verifier  # noqa: F401

TAUX = "u|TAUX|YLD_YTM_MID"        # champ de rendement actuariel : exclu par son champ
OAT = "u|OAT10|PX_LAST"            # PX_LAST : exclu par son libellé (jamais accepté parce que PX_LAST)
SPREAD = "u|SPR|PX_LAST"
TRI = "u|TRI|PX_LAST"              # indice Total Return publié en PX_LAST : toujours accepté
FXSPOT = "u|EURUSD2|PX_LAST"
FICHES = {OAT: {"label": "Taux OAT 10 ans · PX_LAST", "description": "Taux d'emprunt d'État", "ticker": "OAT10", "universeLabels": []},
          SPREAD: {"label": "Spread de crédit Europe · PX_LAST", "description": None, "ticker": "SPR", "universeLabels": []},
          TRI: {"label": "MSCI Europe Net Total Return Index · PX_LAST", "description": "Indice de rendement total", "ticker": "TRI", "universeLabels": ["actions"]},
          FXSPOT: {"label": "Taux de change EUR/USD · PX_LAST", "description": None, "ticker": "EURUSD2", "universeLabels": []}}
FIXE = {"kind": "custom", "start": "2025-03-14", "end": "2025-11-28"}
V156 = (Path(__file__).parent / "fixtures" / "benchmark-engine-v156.js").read_text(encoding="utf-8")


def taux():
    return [(d.isoformat(), Fraction(4) if d < date(2025, 9, 1) else Fraction(5)) for d in CALENDRIER]


def calc_info(page, config, donnees, info=None, pit=PIT):
    niv = {k: js(v) for k, v in donnees.items()}
    return page.evaluate("""([c, n, p, i]) => DeckMaker.benchmark.compute(c, {levels: n, truncated: {}}, {pit: p, info: i ? (id => i[id] || null) : undefined})""", [config, niv, pit, info])


def enregistrement(page, res, config=None):
    return page.evaluate("([r]) => DeckMaker.benchmark.calcRecord(r, '" + PIT + "', null)", [res])


# --- D1 : compatibilité financière ------------------------------------------------------------------------------------
def test_d1_serie_de_taux_refusee_par_son_champ(moteur):
    _, page = moteur
    donnees = {**DONNEES, TAUX: taux()}
    res = calc_info(page, cfg("daily", comps=[(A, "50", "EUR"), (TAUX, "50", "EUR")], fx={}), donnees)
    assert res.get("code") == "incompatible" and res["seriesId"] == TAUX, res.get("perf")   # V156 : « performance » de +12,5 % pour une série qui passe de 4 % à 5 %


@pytest.mark.parametrize("serie", [OAT, SPREAD])
def test_d1_serie_de_taux_ou_spread_refusee_par_son_libelle_meme_en_px_last(moteur, serie):
    _, page = moteur
    donnees = {**DONNEES, serie: taux()}
    res = calc_info(page, cfg("daily", comps=[(A, "50", "EUR"), (serie, "50", "EUR")], fx={}), donnees, FICHES)
    assert res.get("code") == "incompatible" and res["seriesId"] == serie, res.get("perf")


def test_d1_serie_de_comparaison_protegee_aussi(moteur):
    _, page = moteur
    donnees = {**DONNEES, TAUX: taux()}
    c = cfg("daily", comps=[(A, "100", "EUR")], fx={}, compare={"seriesId": TAUX, "currency": "EUR", "nature": "price"})
    assert calc_info(page, c, donnees).get("code") == "incompatible"


def test_d1_indice_total_return_en_px_last_et_taux_de_change_acceptes(moteur):
    _, page = moteur
    donnees = {**DONNEES, TRI: niveaux(23, 1000), FXSPOT: niveaux(29, 1)}
    res = calc_info(page, cfg("daily", comps=[(A, "50", "EUR"), (TRI, "50", "EUR")], fx={}), donnees, FICHES)
    assert res.get("ok") and res["state"] == "ok" and res["nature"] == "total", res
    res2 = calc_info(page, cfg("daily", comps=[(A, "50", "EUR"), (FXSPOT, "50", "EUR")], fx={}), donnees, FICHES)   # « taux de change » n'est pas un taux d'intérêt
    assert res2.get("ok"), res2


def test_d1_nature_non_verifiee_exige_une_confirmation_explicite(moteur):
    calculer, page = moteur
    c = cfg("daily")
    c["components"][0]["nature"] = "unknown"
    refus = calculer(c)
    assert refus.get("code") == "config" and "nature" in refus["error"] and "confirmez" in refus["error"], refus.get("state")   # V156 : acceptée sans demander
    c["components"][0]["levelConfirmed"] = True
    ok = calculer(c)
    assert ok["ok"] and ok["nature"] == "unverified" and any("non vérifiée automatiquement" in n for n in ok["notes"]), ok
    # compatibilité de lecture : un benchmark V156 « non vérifié » sans confirmation reste lisible (le recalcul, lui, demande la confirmation)
    ancien = cfg("daily"); ancien["components"][0]["nature"] = "unknown"
    assert page.evaluate("c => DeckMaker.benchmark.validateStored(c)", ancien).get("ok") is True
    # prix / rendement total déclarés : aucune confirmation supplémentaire
    assert calculer(cfg("daily"))["ok"]


# --- D2 : interruptions des historiques FX, comparaison et base ------------------------------------------------------
def fx_deux_observations():
    return [(d, v) for d, v in DONNEES[FXU] if d in ("2025-03-14", "2025-04-14")]


def test_d2_historique_fx_de_22_dates_avec_deux_observations_jamais_a_jour(moteur):
    calculer, page = moteur
    periode = {"kind": "custom", "start": "2025-03-14", "end": "2025-04-14"}
    donnees = {**DONNEES, FXU: fx_deux_observations()}
    c = cfg("daily", periode=periode)
    res = calculer(c, donnees)
    assert res["ok"] and len(res["dates"]) >= 22
    verifier(res, c, donnees, debut="2025-03-14", fin="2025-04-14")                   # dernier niveau reporté, jamais interpolé ni futur
    assert res["state"] == "partial" and any("change" in w and "jours ouvrés" in w for w in res["warnings"]), res["warnings"]   # V156 : « ok »
    st = page.evaluate("([c, r]) => DeckMaker.benchmark.statusOf(Object.assign({}, c, {calc: DeckMaker.benchmark.calcRecord(r, '" + PIT + "', null)}), '" + PIT + "').key", [c, res])
    assert st == "partielle"


def sans(*jours):
    ens = {d.isoformat() for d in jours}
    return lambda d: d.isoformat() in ens


def serie_cmp(manquants):
    return niveaux(19, 100, manquants=manquants)


def test_d2_interruption_excessive_de_la_comparaison(moteur):
    calculer, _ = moteur
    comp = {"seriesId": CMP, "currency": "EUR", "nature": "price"}
    periode = {"kind": "custom", "start": "2025-03-14", "end": "2025-05-29"}
    base = calculer(cfg("daily", periode=periode, compare=comp, fx={"USD/EUR": {"seriesId": FXU, "quote": "local_per_ref"}}))
    assert base["state"] == "ok"
    # 5 jours ouvrés manquants (7 au 11 avril) : toléré ; 6 (jusqu'au 14) : avertissement explicite
    cinq = [d for d in CALENDRIER if date(2025, 4, 7) <= d <= date(2025, 4, 11)]
    six = [d for d in CALENDRIER if date(2025, 4, 7) <= d <= date(2025, 4, 14)]
    ok5 = calculer(cfg("daily", periode=periode, compare=comp), {**DONNEES, CMP: serie_cmp(sans(*cinq))})
    assert ok5["state"] == "ok", ok5["warnings"]
    ko6 = calculer(cfg("daily", periode=periode, compare=comp), {**DONNEES, CMP: serie_cmp(sans(*six))})
    assert ko6["ok"] and ko6["state"] == "partial" and any("comparaison" in w and "6 jours ouvrés" in w for w in ko6["warnings"]), ko6["warnings"]
    long = calculer(cfg("daily", periode=periode, compare=comp), {**DONNEES, CMP: serie_cmp(sans(*[d for d in CALENDRIER if date(2025, 4, 7) <= d <= date(2025, 4, 25)]))})
    assert long["state"] == "partial" and long["compare"] is not None            # valeurs reportées (jamais interpolées), mais jamais certifiées


def test_d2_observation_utilisee_a_la_date_de_base_trop_ancienne(moteur):
    calculer, _ = moteur
    comp = {"seriesId": CMP, "currency": "EUR", "nature": "price"}
    periode = {"kind": "custom", "start": "2025-03-14", "end": "2025-05-29"}
    vieux = [d for d in CALENDRIER if date(2025, 2, 21) <= d <= date(2025, 3, 31)]     # dernière observation avant la base : le 20 février
    res = calculer(cfg("daily", periode=periode, compare=comp), {**DONNEES, CMP: serie_cmp(sans(*vieux))})
    assert res["ok"] and res["state"] == "partial" and any("date de base" in w and "comparaison" in w for w in res["warnings"]), res["warnings"]


# --- D3 : indépendance des calculs historiques ---------------------------------------------------------------------------
def variantes_futures():
    fin = FIXE["end"]
    zero = {s: [(d, Fraction(0) if d > fin else v) for d, v in niv] for s, niv in DONNEES.items()}
    negatif = {s: [(d, Fraction(-5) if d > fin else v) for d, v in niv] for s, niv in DONNEES.items()}
    supprime = {s: [(d, v) for d, v in niv if d <= fin] for s, niv in DONNEES.items()}
    modifie = {s: [(d, v * 1000 if d > fin else v) for d, v in niv] for s, niv in DONNEES.items()}
    ajoute = {s: niv + [("2026-07-01", Fraction(0)), ("2026-07-02", Fraction(-1))] for s, niv in DONNEES.items()}
    return {"zero": zero, "negatif": negatif, "supprime": supprime, "modifie": modifie, "ajoute": ajoute}


@pytest.mark.parametrize("nom", ["zero", "negatif", "supprime", "modifie", "ajoute"])
def test_d3_observations_futures_sans_effet_sur_performance_ni_statut(moteur, nom):
    calculer, _ = moteur
    c = cfg("quarterly", periode=FIXE)
    ref = calculer(c)
    assert ref["ok"] and ref["state"] == "ok"
    res = calculer(c, variantes_futures()[nom])
    assert res == ref, (nom, res.get("error"))                                         # V156 : « bad-level » pour 0 ou négatif


def test_d3_observation_future_invalide_pour_une_periode_relative(moteur):
    calculer, _ = moteur
    c = cfg("daily", periode={"kind": "custom", "start": "2025-03-14", "end": "2025-06-30"})
    ref = calculer(c)
    avec = {s: niv + [("2026-06-29", Fraction(0))] for s, niv in DONNEES.items()}
    assert calculer(c, avec) == ref


def test_d3_niveau_invalide_avant_la_base_sans_effet_mais_utilise_refuse(moteur):
    calculer, _ = moteur
    c = cfg("daily", periode=FIXE)
    ref = calculer(c)
    ancien = dict(DONNEES); ancien[A] = [(d, Fraction(-1) if i == 0 else v) for i, (d, v) in enumerate(DONNEES[A])]   # 02/01/2025, avant la base du 14/03
    assert calculer(c, ancien) == ref
    utilise = dict(DONNEES); utilise[A] = [(d, Fraction(0) if d == "2025-06-02" else v) for d, v in DONNEES[A]]
    err = calculer(c, utilise)
    assert err["code"] == "bad-level" and "02/06/2025" in err["error"] and "utilisé dans le calcul" in err["error"] and err["seriesId"] == A, err
    fx_nul = dict(DONNEES); fx_nul[FXU] = [(d, Fraction(0) if d == "2025-06-02" else v) for d, v in DONNEES[FXU]]
    assert calculer(c, fx_nul)["code"] == "bad-level"                                  # le change utilisé est contrôlé comme les composants


# --- D4 : empreinte des observations utilisées ---------------------------------------------------------------------------
def config_complete():
    return cfg("monthly", periode=FIXE, compare={"seriesId": CMP, "currency": "EUR", "nature": "price"})


def par_serie(rec):
    return {r["seriesId"]: r for r in rec["components"] + rec["others"]}


def test_d4_empreintes_pour_composants_comparaison_et_change(moteur):
    calculer, page = moteur
    res = calculer(config_complete())
    rec = enregistrement(page, res)
    suivies = par_serie(rec)
    assert set(suivies) == {A, B, C, CMP, FXU}
    for r in suivies.values():                                                         # V156 : aucune empreinte
        assert isinstance(r["fp"], str) and len(r["fp"]) == 14 and r["n"] >= 2 and r["from"] <= r["to"] <= FIXE["end"]
    assert par_serie(enregistrement(page, calculer(config_complete())))[A]["fp"] == suivies[A]["fp"]   # déterministe


@pytest.mark.parametrize("serie", [B, FXU, CMP])
def test_d4_revision_intermediaire_detectee_derniere_valeur_inchangee(moteur, serie):
    calculer, page = moteur
    avant = par_serie(enregistrement(page, calculer(config_complete())))
    revise = {**DONNEES, serie: [(d, v * Fraction(103, 100) if d == "2025-06-03" else v) for d, v in DONNEES[serie]]}
    apres = par_serie(enregistrement(page, calculer(config_complete(), revise)))
    assert apres[serie]["lastValue"] == avant[serie]["lastValue"]                      # la dernière valeur ne change pas : V156 ne voit rien
    assert apres[serie]["fp"] != avant[serie]["fp"]
    assert all(apres[s]["fp"] == avant[s]["fp"] for s in avant if s != serie)


def test_d4_ajout_et_suppression_historiques_detectes(moteur):
    calculer, page = moteur
    avant = par_serie(enregistrement(page, calculer(config_complete())))
    retire = {**DONNEES, B: [(d, v) for d, v in DONNEES[B] if d != "2025-07-15"]}
    r1 = par_serie(enregistrement(page, calculer(config_complete(), retire)))[B]
    assert r1["n"] == avant[B]["n"] - 1 and r1["fp"] != avant[B]["fp"]
    ajoute = {**DONNEES, CMP: [(d, v) for d, v in DONNEES[CMP] if d != "2025-07-15"]}
    r2 = par_serie(enregistrement(page, calculer(config_complete(), ajoute)))[CMP]
    r3 = par_serie(enregistrement(page, calculer(config_complete(), DONNEES)))[CMP]
    assert r2["fp"] != r3["fp"] and r3["n"] == r2["n"] + 1


def test_d4_observations_hors_periode_utile_ignorees(moteur):
    calculer, page = moteur
    ref = par_serie(enregistrement(page, calculer(config_complete())))
    for variante in (variantes_futures()["modifie"], variantes_futures()["zero"]):                           # après la fin
        assert {s: r["fp"] for s, r in par_serie(enregistrement(page, calculer(config_complete(), variante))).items()} == {s: r["fp"] for s, r in ref.items()}
    ancien = {**DONNEES, A: [(d, v * 2 if d < "2025-03-01" else v) for d, v in DONNEES[A]]}                 # avant la base as-of
    assert par_serie(enregistrement(page, calculer(config_complete(), ancien)))[A]["fp"] == ref[A]["fp"]


# --- compatibilité V156 : sauvegarde, rechargement, recalcul demandé ----------------------------------------------------
def test_ancien_benchmark_v156_lisible_valeurs_conservees_recalcul_demande(moteur):
    calculer, page = moteur
    c = config_complete()
    rec = enregistrement(page, calculer(c))
    ancien = {k: v for k, v in rec.items()}
    ancien["components"] = [{k: v for k, v in r.items() if k not in ("from", "to", "n", "fp")} for r in rec["components"]]
    ancien["others"] = [{k: v for k, v in r.items() if k not in ("from", "to", "n", "fp")} for r in rec["others"]]
    stocke = {**c, "calc": ancien}
    assert page.evaluate("c => DeckMaker.benchmark.validateStored(c)", stocke).get("ok") is True              # chargement / enregistrement compatibles
    etat = page.evaluate("([c, t]) => { const s = DeckMaker.benchmark.statusOf(c, t); return [s.key, s.message]; }", [{**stocke, "period": {"kind": "1y"}}, PIT])
    assert etat[0] == "perimee" and "recalculez" in etat[1]                                                    # jamais vert sans empreinte (V156 : « à jour »)
    complet = page.evaluate("([c, t]) => DeckMaker.benchmark.statusOf(c, t).key", [{**c, "calc": rec, "period": {"kind": "1y"}}, PIT])
    assert complet == "a_jour"


# --- non-régression : aucune modification injustifiée des performances sur historiques valides ------------------------------
CAS = [("daily", FIXE, None), ("monthly", FIXE, None), ("quarterly", {"kind": "ytd"}, None), ("yearly", {"kind": "1y"}, None), ("none", {"kind": "max"}, None),
       ("monthly", {"kind": "custom", "start": "2025-03-14", "end": "2026-05-29"}, {"seriesId": CMP, "currency": "EUR", "nature": "price"})]


@pytest.mark.parametrize("mode,periode,comparaison", CAS)
def test_performances_identiques_v156_v158_sur_historiques_valides(moteur, mode, periode, comparaison):
    calculer, page = moteur
    c = cfg(mode, periode=periode, compare=comparaison)
    nouveau = calculer(c)
    niv = {k: js(v) for k, v in DONNEES.items()}
    ancien = page.evaluate("""([src, c, n, p]) => { const w = {DeckMaker: {}}; new Function('window', src)(w);
        return w.DeckMaker.benchmark.compute(c, {levels: n, truncated: {}}, {pit: p}); }""", [V156, c, niv, PIT])
    assert nouveau["ok"] and ancien["ok"]
    for cle in ("dates", "series", "compare", "perf", "compPerf", "start", "end", "observations", "state", "warnings"):
        assert nouveau[cle] == ancien[cle], cle
    dossier = os.environ.get("TRAME_P1136_PREUVES")
    if dossier:   # table de comparaison V156 / V158 pour le dossier de contre-audit
        Path(dossier).mkdir(parents=True, exist_ok=True)
        with (Path(dossier) / "comparaison_v156_v158.jsonl").open("a", encoding="utf-8") as f:
            f.write(json.dumps({"rebalancement": mode, "periode": periode, "comparaison": bool(comparaison), "observations": nouveau["observations"],
                                "perf_v156": ancien["perf"], "perf_v158": nouveau["perf"], "ecart": nouveau["perf"] - ancien["perf"],
                                "perf_comparaison_v156": ancien["compPerf"], "perf_comparaison_v158": nouveau["compPerf"], "etat_v156": ancien["state"], "etat_v158": nouveau["state"]}, ensure_ascii=False) + "\n")
