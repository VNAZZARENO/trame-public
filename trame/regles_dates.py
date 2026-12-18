"""Règles de dates de l'atelier, côté serveur : miroir de table-data.js et date-selection.js.

Calendrier Euronext Paris, ancre d'une présentation (aujourd'hui à Paris, veille ouvrée ou date d'arrêté fixe), date
demandée par une règle de cellule (fixed, offset, ytd, calendar, latest) et bornes d'une période de graphique. Fonctions
pures : aucune lecture de série, aucune date de repli inventée. Une transaction fixe l'ancre une seule fois
(`ancre_transaction`), même si minuit passe pendant l'exécution.
"""
from __future__ import annotations

import contextvars
from contextlib import contextmanager
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo


_PARIS = ZoneInfo("Europe/Paris")


_ANCRE = contextvars.ContextVar("trame_ancre", default=None)


def _aujourd_hui_paris() -> str:
    return datetime.now(_PARIS).date().isoformat()


def _paques(annee: int):
    a, b, c = annee % 19, annee // 100, annee % 100
    d, e, f = b // 4, b % 4, (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mois, jour = divmod(h + l - 7 * m + 114, 31)
    return datetime(annee, mois, jour + 1).date()


def jour_de_bourse(d) -> bool:
    """15/12/2026 : calendrier Euronext Paris (week-ends, 1er janvier, Vendredi saint, lundi de Pâques, 1er mai, 25 et 26 décembre),
    miroir de isMarketDay (table-data.js)."""
    if d.weekday() >= 5 or (d.month, d.day) in ((1, 1), (5, 1), (12, 25), (12, 26)):
        return False
    p = _paques(d.year)
    return d not in (p - timedelta(days=2), p + timedelta(days=1))


def veille_ouvree(jour: str) -> str:
    """Jour de bourse précédent (jours fériés Euronext sautés) : miroir de previousBusinessDay (table-data.js)."""
    d = datetime.strptime(jour, "%Y-%m-%d").date() - timedelta(days=1)
    while not jour_de_bourse(d):
        d -= timedelta(days=1)
    return d.isoformat()


def cloture_semaine_precedente(jour: str) -> str:
    """Dernier jour de bourse de la semaine (lundi → vendredi) qui précède celle de `jour` : le vendredi, ou la veille ouvrée s'il est
    férié. Miroir de previousWeekClose (table-data.js)."""
    d = datetime.strptime(jour, "%Y-%m-%d").date()
    d -= timedelta(days=d.weekday() + 1)
    while not jour_de_bourse(d):
        d -= timedelta(days=1)
    return d.isoformat()


def ancre_projet(projet, jour: str | None = None) -> str:
    """Ancre des règles relatives d'une présentation (08/12/2026) : date du jour à Paris, ou clôture du jour ouvré précédent si
    `pitAnchor` vaut « previous-business-day » (réunion de gestion préparée le matin). Dans une transaction, l'ancre déjà fixée.
    15/12/2026 : `pitAnchor` peut être une date fixe AAAA-MM-JJ (date d'arrêté choisie), jamais postérieure au jour."""
    fixe = _ANCRE.get()
    if fixe and jour is None:
        return fixe
    jour = jour or _aujourd_hui_paris()
    choix = projet.get("pitAnchor") if isinstance(projet, dict) else None
    if choix == "previous-business-day":
        return veille_ouvree(jour)
    if isinstance(choix, str) and _jour(choix) is not None:
        return min(choix, jour)
    return jour


def date_paris() -> str:
    """Aujourd'hui à Paris (P10-26) : ancre des règles variables. Jamais la date lue dans une observation.
    LOT B : dans une transaction, la date de référence fixée À SON DÉBUT (une seule pour toutes ses étapes, le moteur
    et les contrôles), même si minuit passe pendant l'exécution."""
    return _ANCRE.get() or _aujourd_hui_paris()


@contextmanager
def ancre_transaction(jour: str):
    jeton = _ANCRE.set(jour)
    try:
        yield jour
    finally:
        _ANCRE.reset(jeton)


def _jour(texte):
    if not isinstance(texte, str):
        return None
    try:
        return datetime.strptime(texte, "%Y-%m-%d").date()
    except ValueError:
        return None


def _fin_de_mois(jour):
    if jour.month == 12:
        return jour.replace(day=31)
    return jour.replace(month=jour.month + 1, day=1) - timedelta(days=1)


def _cible_calendaire(base, n: int, unite: str, signe: int):
    """Date décalée, ou None si elle sort de datetime ou de 1900-2199. Jamais une autre date de repli."""
    try:
        if unite == "days":
            cible = base + timedelta(days=signe * n)
        elif unite == "weeks":
            cible = base + timedelta(days=signe * n * 7)
        elif unite in ("months", "years"):
            cible = _decaler_mois(base, signe * (12 * n if unite == "years" else n))
        else:
            return None
    except (OverflowError, ValueError):
        return None
    if cible.year < 1900 or cible.year > 2199:
        return None
    return cible


def _decaler_mois(jour, n: int):
    """table-data.js shiftMonths : fin de mois conservée, sinon même quantième borné au mois cible."""
    indice = jour.month - 1 + n
    annee, mois = jour.year + indice // 12, indice % 12 + 1
    dernier = _fin_de_mois(jour.replace(year=annee, month=mois, day=1)).day
    quantieme = dernier if jour.day == _fin_de_mois(jour).day else min(jour.day, dernier)
    return jour.replace(year=annee, month=mois, day=quantieme)


def date_demandee(regle: dict, ancre: str | None = None) -> dict:
    """Date demandée par une règle de cellule (table-data.js requestedDate). {date, reference} ou {error}.

    L'ancre est aujourd'hui à Paris, pas `observation.requested` renvoyé par le navigateur. Aucune date postérieure
    à l'ancre (fixed) ; offset et ytd reculent. Ne sélectionne pas les points d'une série."""
    if not isinstance(regle, dict) or regle.get("kind") not in ("report", "latest", "ytd", "fixed", "offset", "calendar"):
        return {"error": "règle de date inconnue"}
    ref = ancre or date_paris()
    if _jour(ref) is None:
        return {"error": "date de référence invalide"}
    if regle["kind"] == "fixed":
        if _jour(regle.get("date")) is None:
            return {"error": "date précise invalide"}
        if regle["date"] > ref:
            return {"error": "date précise postérieure à aujourd'hui"}
        return {"date": regle["date"], "reference": ref}
    if regle["kind"] == "calendar":
        direction = regle.get("direction")
        if direction not in ("past", "present", "future"):
            return {"error": "direction inconnue"}
        if direction == "present":
            return {"date": ref, "reference": ref}
        n, unite = regle.get("n"), regle.get("unit")
        if isinstance(n, bool) or not isinstance(n, (int, float)) or not float(n).is_integer() or n < 1 or n > 10000 or unite not in ("days", "weeks", "months", "years"):
            return {"error": "décalage calendaire invalide"}
        n = int(n)
        cible = _cible_calendaire(_jour(ref), n, unite, -1 if direction == "past" else 1)
        if cible is None:
            return {"error": "date demandée hors limites (1900-2199)"}
        return {"date": cible.isoformat(), "reference": ref}
    if regle["kind"] in ("report", "latest"):
        return {"date": ref, "reference": ref}
    if regle["kind"] == "ytd":
        return {"date": f"{_jour(ref).year - 1}-12-31", "reference": ref}
    n, unite = regle.get("n"), regle.get("unit")
    if isinstance(n, bool) or not isinstance(n, (int, float)) or not float(n).is_integer() or n < 0 or unite not in ("days", "months", "years"):
        return {"error": "décalage invalide"}
    n = int(n)
    cible = _cible_calendaire(_jour(ref), n, unite, -1)
    if cible is None:
        return {"error": "date demandée hors limites (1900-2199)"}
    return {"date": cible.isoformat(), "reference": ref}


PERIODE_GRAPHIQUE_DEFAUT = {"kind": "offset", "n": 5, "unit": "years"}   # date-selection.js defaultChartSpec (5 ans)


FREQUENCES_GRAPHIQUE = ("source", "daily", "weekly", "monthly", "quarterly", "yearly")   # table-data.js SAMPLINGS


def _jour_valide(texte) -> bool:
    """table-data.js parseDay : AAAA-MM-JJ réel, années 1900 à 2199."""
    j = _jour(texte)
    return j is not None and 1900 <= j.year <= 2199


def _erreur_periode_graphique(r) -> str | None:
    """table-data.js periodError (durée, YTD ou date précise ; fin fixe `reference` ou fin relative `end`)."""
    if not isinstance(r, dict):
        return "Période non définie."
    if r.get("kind") not in ("offset", "ytd", "fixed"):
        return "Période inconnue : durée, YTD ou date de début précise."
    if "reference" in r and not _jour_valide(r["reference"]):
        return "Date de fin invalide."
    if r["kind"] == "fixed":
        return None if _jour_valide(r.get("date")) else "Date de début invalide ou vide."
    if "end" in r:
        e = r["end"]
        if r.get("reference") is not None:
            return "Fin relative incompatible avec une date fixe."
        if not (isinstance(e, dict) and e.get("kind") == "offset" and isinstance(e.get("n"), int) and not isinstance(e.get("n"), bool)
                and 1 <= e["n"] <= 10000 and e.get("unit") in ("days", "months", "years")):
            return "Fin relative invalide."
    if r["kind"] == "offset":
        n = r.get("n")
        if not (isinstance(n, int) and not isinstance(n, bool) and 1 <= n <= 10000 and r.get("unit") in ("days", "months", "years")):
            return "Durée invalide : nombre entier de 1 à 10 000 jours, mois ou ans."
    return None


def periode_graphique(regle: dict, ancre: str | None = None) -> dict:
    """Bornes d'une période de graphique enregistrée avec une fréquence (table-data.js chartPeriod, ytdJan1) : fin = date
    fixe, fin relative ou aujourd'hui à Paris (ancre de la transaction) ; YTD = depuis le 1er janvier de l'année de fin.
    → {debut, fin} | {error}."""
    e = _erreur_periode_graphique(regle)
    if e:
        return {"error": e}
    today = ancre or date_paris()
    if isinstance(regle.get("reference"), str):
        fin = regle["reference"]
    elif "end" in regle:
        fin = date_demandee(regle["end"], today).get("date")
    else:
        fin = today
    if not _jour_valide(fin):
        return {"error": "Date de fin invalide."}
    if isinstance(regle.get("reference"), str) and regle["reference"] > today:
        return {"error": f"Date de fin postérieure à aujourd'hui ({_date_fr(today)})."}
    if regle["kind"] == "fixed":
        debut = regle["date"]
    elif regle["kind"] == "ytd":
        debut = fin[:4] + "-01-01"
    else:
        debut = date_demandee({"kind": "offset", "n": regle["n"], "unit": regle["unit"]}, today if "end" in regle else fin).get("date")
    if not debut:
        return {"error": "Date de début incalculable."}
    if debut > fin:
        return {"error": f"Date de début ({_date_fr(debut)}) postérieure à la date de fin ({_date_fr(fin)})."}
    return {"debut": debut, "fin": fin}


def _date_fr(jour: str) -> str:
    return f"{jour[8:10]}/{jour[5:7]}/{jour[0:4]}" if isinstance(jour, str) and len(jour) >= 10 else str(jour)
