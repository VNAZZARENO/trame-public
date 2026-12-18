"""P12-16 — étape « DataLoader → historique brut » : aucune observation perdue entre la source et le modèle graphique (données synthétiques, sans navigateur).

Le Workspace lit l'historique d'une série avec periodicite=brute (n = 5 000 = TD.POINTS_LIMIT) ; la périodicité « mensuelle » (aperçus du catalogue
et chemin de l'Assistant IA) est une réduction EXPLICITE, jamais appliquée à l'historique brut.
"""
import datetime as dt

from trame import donnees


def faux_dataloader(n):
    jours = []
    d = dt.date(2000, 1, 3)
    while len(jours) < n:
        if d.weekday() < 5:
            jours.append(d)
        d += dt.timedelta(days=1)
    dates = [j.isoformat() for j in jours]
    valeurs = [1000 + (i * 7) % 97 for i in range(n)]
    valeurs[n // 2] = None                                    # valeur manquante : ignorée, jamais remplacée
    return lambda chemin: {"tickers": ["ZZ XX"], "dates": dates, "ZZ XX": valeurs}, dates, valeurs


def test_brute_conserve_toutes_les_observations_valides_dates_et_valeurs_exactes():
    for n in (250, 750, 2500, 5000):
        appel, dates, valeurs = faux_dataloader(n)
        pts = donnees.points(appel, "u|ZZ XX|PX", 5000, "brute")
        attendu = [(d, v) for d, v in zip(dates, valeurs) if v is not None]
        assert [(p["date"], p["value"]) for p in pts] == attendu, n
        assert len(pts) == n - 1


def test_brute_plafonnee_a_5000_dernieres_observations_pas_davantage():
    appel, dates, valeurs = faux_dataloader(6000)
    pts = donnees.points(appel, "u|ZZ XX|PX", 5000, "brute")
    assert len(pts) == 5000 and pts[-1]["date"] == dates[-1]


def test_mensuelle_reste_une_reduction_explicite_derniere_valeur_de_chaque_mois():
    appel, dates, valeurs = faux_dataloader(750)
    pts = donnees.points(appel, "u|ZZ XX|PX", 5000, "mensuelle")
    par_mois = {}
    for d, v in zip(dates, valeurs):
        if v is not None:
            par_mois[d[:7]] = (d, v)
    assert [(p["date"], p["value"]) for p in pts] == list(par_mois.values()) and len(pts) < 40
