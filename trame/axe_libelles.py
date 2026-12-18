"""P12-30 : disposition des libellés d'un axe X de dates. PORT EXACT de static/js/atelier/axis-x.js (layoutDates) : même cadence,
même angle, même taille, mêmes libellés que le rendu TRAME, pour les transmettre explicitement à PowerPoint. Fonctions pures :
seuls les libellés sont choisis, aucune date, valeur ni position d'observation n'est modifiée. Toute évolution se fait des DEUX
côtés (tests/export_pptx/test_p12_30_parite.py compare les deux moteurs)."""
from __future__ import annotations

import datetime as dt
import math

_EM = {" ": 226, ".": 252, "/": 386, "-": 306, "a": 479, "b": 525, "c": 423, "d": 525, "e": 498, "f": 305, "g": 471, "h": 525, "i": 230,
       "j": 239, "k": 455, "l": 230, "m": 799, "n": 525, "o": 527, "p": 525, "q": 525, "r": 349, "s": 391, "t": 335, "u": 525, "v": 452,
       "w": 715, "x": 433, "y": 453, "z": 395, "é": 498, "û": 525, "à": 479}
_FAMILLES = {"arial": 1.11, "segoe ui": 1.08, "verdana": 1.29, "georgia": 1.13, "times new roman": 1.02, "consolas": 1.35, "cambria": 1.08}
MIN_FONT = 7
_ECARTS = {"auto": 4, "dense": 2, "sparse": 7}
_PAS_MOIS = (1, 2, 3, 4, 6, 12, 24, 36, 48, 60, 120, 240, 600, 1200)
_EPOQUE = dt.date(1970, 1, 1).toordinal()


def mesure(texte, fs, famille=None, gras=False) -> float:
    s = sum(507 if "0" <= c <= "9" else _EM.get(c, 550) for c in str(texte))
    return s / 1000 * fs * _FAMILLES.get(str(famille or "").lower(), 1) * (1.04 if gras else 1)


def options(axe) -> dict:
    """Réglages style.axisX.labelLayout normalisés (absents = automatique)."""
    lay = (axe or {}).get("labelLayout")
    lay = lay if isinstance(lay, dict) else {}
    nombre = lambda v: isinstance(v, (int, float)) and not isinstance(v, bool)
    return {"density": lay.get("density") if lay.get("density") in ("sparse", "dense") else "auto",
            "angle": lay.get("angle") if nombre(lay.get("angle")) and lay.get("angle") in (0, 30, 45, 60) else "auto",
            "fontSizePt": lay.get("fontSizePt") if nombre(lay.get("fontSizePt")) and lay["fontSizePt"] > 0 else None,
            "minFontPt": lay.get("minFontPt") if nombre(lay.get("minFontPt")) and lay["minFontPt"] >= 6 else MIN_FONT}


def jour(d: dt.date) -> int:
    """Numéro de jour UTC, comme axis-x.js dayNumber (0 = 01/01/1970)."""
    return d.toordinal() - _EPOQUE


def _date(n: int) -> dt.date:
    return dt.date.fromordinal(n + _EPOQUE)


def _fin_de_mois(a, m):   # m : 0 à 11
    return jour(dt.date(a + (m == 11), (m + 1) % 12 + 1, 1)) - 1


def decaler(n, pas, unite):
    """axis-x.js shift : jours, mois ou années, en conservant le « jour de fin de mois »."""
    if unite == "days":
        return n + pas
    d = _date(n)
    total = d.year * 12 + d.month - 1 + (pas * 12 if unite == "years" else pas)
    a, m = total // 12, total % 12
    fin = _fin_de_mois(a, m)
    if n == _fin_de_mois(d.year, d.month - 1):
        return fin
    return min(jour(dt.date(a, m + 1, 1)) + d.day - 1, fin)


def _grille_manuelle(jours, ticks):
    """axis-x.js selectTicks (axe de dates, intervalle principal manuel, sans filtre de capacité)."""
    n, pas, unite = len(jours), ticks.get("majorStep"), ticks.get("majorUnit") or "months"
    fin = ticks.get("mode") == "smart" and ticks.get("keepLast") is not False
    ancre, vus, sortie = jours[n - 1 if fin else 0], set(), []
    pas = int(pas) if float(pas).is_integer() else pas
    for k in range(10000):
        try:
            cible = decaler(ancre, int((-k if fin else k) * pas), unite)
        except (ValueError, OverflowError):
            break
        if (cible < jours[0]) if fin else (cible > jours[-1]):
            break
        j = -1
        for q in range(n):
            if jours[q] <= cible and (j == -1 or jours[q] >= jours[j]):
                j = q
        if j >= 0 and j not in vus:
            vus.add(j)
            sortie.append(j)
    return sorted(sortie)


def _periodes(jours, unite, pas, fin, temps):
    n, ancre = len(jours), jours[-1 if fin else 0]
    a = _date(ancre)
    am = a.year * 12 + a.month

    def cle(j):
        if unite == "days":
            return (j - ancre) // pas
        if unite == "weeks":
            return (j - ancre) // (7 * pas) if temps else ((j + 3) // 7 - (ancre + 3) // 7) // pas
        d = _date(j)
        if unite == "years" and not temps:
            return (d.year - a.year) // pas
        return (d.year * 12 + d.month - am) // (12 * pas if unite == "years" else pas)

    ordre = range(n - 1, -1, -1) if fin else range(n)
    if unite == "obs":
        return sorted(ordre[::pas])
    sortie, derniere = [], None
    for i in ordre:
        k = cle(jours[i])
        if k != derniere:
            sortie.append(i)
            derniere = k
    return sorted(sortie)


def _candidats(o):
    t = o.get("ticks") if isinstance(o.get("ticks"), dict) else {}
    fin = t.get("mode") == "smart" and t.get("keepLast") is not False
    if t.get("majorStep"):
        grille = _grille_manuelle(o["days"], t)
        for k in range(1, max(1, len(grille)) + 1):
            yield t.get("majorUnit") or "months", k * t["majorStep"], sorted(grille[::-1][::k] if fin else grille[::k]), grille
        return
    liste = []
    if o["fmt"] == "year":
        liste = [("years", s) for s in (1, 2, 3, 4, 5, 10, 20, 25, 50, 100)]
    else:
        if o["fmt"] == "day":
            liste = [("days", 1), ("days", 2), ("weeks", 1), ("weeks", 2)] if o["time"] else [("obs", 1), ("weeks", 1), ("weeks", 2)]
        liste += [("months", s) for s in _PAS_MOIS if not (o["density"] == "sparse" and s < 2)]
    for unite, pas in liste:
        yield unite, pas, _periodes(o["days"], unite, pas, fin, o["time"]), None


def _tient(o, indices, libelles, font, angle, ecart):
    a = math.radians(angle)
    cos, sin, n, extra = math.cos(a), math.sin(a), len(indices), 0.0
    largeurs = [mesure(t, font, o["family"], o["bold"]) for t in libelles]
    xs = None
    for _ in range(3):
        xs = o["xs"](extra)
        trop = 0.0
        if angle:
            for i in range(n):
                trop = max(trop, o["edge"] - (xs[indices[i]] - largeurs[i] * cos - font * sin * 0.3))
        if trop <= 0.01:
            break
        extra += trop
        if extra > o["maxExtra"]:
            return None
    gauches = []
    for i in range(n):
        x, w = xs[indices[i]], largeurs[i]
        gauches.append(max(x, o["minX"]) if x - w / 2 < o["minX"] else min(x, o["maxX"]) - w if x + w / 2 > o["maxX"] else x - w / 2)
    for i in range(n):
        for j in range(i + 1, min(n, i + 4)):
            dx = xs[indices[j]] - xs[indices[i]]
            if angle:
                if dx * sin < font * 1.05 + ecart / 4 and dx * cos < largeurs[j] + ecart:
                    return None
            elif gauches[j] - (gauches[i] + largeurs[i]) < ecart:
                return None
    return extra, max(largeurs) if n else 0


def disposer(o) -> dict:
    """Voir axis-x.js layoutDates : mêmes clés d'entrée (days, fmt, ticks, time, xs, minX, maxX, edge, maxExtra, maxHeight, font,
    fixed, minFont, angle, density, family, bold, label) et de sortie (indices, angle, font, height, extraLeft, unit, step, fit)."""
    ecart = _ECARTS.get(o["density"], _ECARTS["auto"])
    angles = [0, 30, 45, 60] if o["angle"] in ("auto", None) else [o["angle"]]
    mini = min(o["minFont"] or MIN_FONT, o["font"])
    fonts = [o["font"]]
    if not o["fixed"]:
        f = o["font"] - 0.5
        while f >= mini - 1e-9:
            fonts.append(math.floor(f * 100 + 0.5) / 100)
            f -= 0.5
    largeur = o["maxX"] - o["minX"]

    def hauteur(font, angle, plus_large):
        if not angle:
            return o["font"] * 1.7
        a = math.radians(angle)
        return plus_large * math.sin(a) + font * math.cos(a) + o["font"] * 0.7

    for unite, pas, ind, grille in _candidats(o):
        if not ind or (len(ind) - 1) * mini > largeur + o["font"]:
            continue
        libelles = [o["label"](i) for i in ind]
        mieux = None
        for font in fonts:
            for angle in angles:
                q = (100 if angle == 0 and font >= max(mini, o["font"] - 1) else 0) + font * 3 - angle / 30 * 1.1
                if mieux and q <= mieux["q"]:
                    continue
                r = _tient(o, ind, libelles, font, angle, ecart)
                if r is None:
                    continue
                h = hauteur(font, angle, r[1])
                if h > o["maxHeight"] + 0.01:
                    continue
                mieux = {"q": q, "indices": ind, "angle": angle, "font": font, "height": h, "extraLeft": r[0], "unit": unite, "step": pas,
                         "grid": grille, "fit": True}
        if mieux:
            return mieux
    # C1 : orientation ou taille choisies = jamais modifiées ; seule la densité s'adapte, avec plus de hauteur si le graphique le permet
    angle_voulu = None if o["angle"] in ("auto", None) else o["angle"]
    manuel = o["fixed"] or angle_voulu is not None
    if manuel and (o.get("hardHeight") or 0) > o["maxHeight"]:
        return disposer(dict(o, maxHeight=o["hardHeight"], hardHeight=0))
    t = o.get("ticks") if isinstance(o.get("ticks"), dict) else {}
    seul = len(o["days"]) - 1 if t.get("mode") == "smart" and t.get("keepLast") is not False else 0
    # C1 : réglages demandés conservés, un seul repère, limitation signalée (fit False), hauteur bornée à la place disponible
    angle_fin, font_fin = angle_voulu or 0, o["font"] if o["fixed"] else mini
    haut = min(hauteur(font_fin, angle_fin, mesure(o["label"](seul), font_fin, o["family"], o["bold"])), o["maxHeight"]) if manuel else o["font"] * 1.7
    return {"indices": [seul], "angle": angle_fin, "font": font_fin, "height": haut, "extraLeft": 0, "unit": None, "step": 0, "grid": None, "fit": False}


def disposer_noms(o):
    """Voir axis-x.js layoutNames : None si les noms de catégories tiennent à l'horizontale ; sinon 45°, saut régulier, noms complets
    (police automatique réduite jusqu'à minFont avant toute abréviation)."""
    n, f = len(o["labels"]), o["font"]
    if not n:
        return None
    pas_h = max(1, math.ceil(n / max(1, math.floor((o["right"] - o["left"]) / (f * 3.6)))))
    bande = (o["right"] - o["left"]) / n
    car = max(3, math.floor(bande * pas_h / (f * 0.55)))
    if all(mesure(t, f, o["family"], o["bold"]) <= bande * pas_h * 0.95 and len(t) <= car for t in o["labels"]):
        return None
    mini, taille = min(o.get("minFont") or f, f), f
    while True:
        res = _inclines(o, taille)
        if not res["cut"] or taille <= mini:
            return res
        taille = max(mini, taille - 0.5)


def _inclines(o, f):
    n, k, marge = len(o["labels"]), math.sqrt(0.5), 1.06   # PowerPoint compose un peu plus large que la mesure
    large_de = lambda t: mesure(t, f, o["family"], o["bold"]) * marge
    w = [large_de(t) for t in o["labels"]]
    maxi, extra, step = max(f * 4, (o["maxHeight"] - f * (k + 0.7)) / k), 0, 1
    for _ in range(2):
        bande = (o["right"] - o["left"] - extra) / n
        step = max(1, math.ceil(f * 1.3 / max(0.01, bande * k)))
        besoin = max([0] + [(min(w[i], maxi) * k + 2 - (o["left"] + (o["right"] - o["left"]) * ((i + 0.5) / n) - o["minX"])) / max(0.1, 1 - (i + 0.5) / n)
                            for i in range(0, n, step)])   # la marge ajoutée réduit aussi la bande : résolution exacte
        extra = min(o["maxExtra"], max(0, besoin))
    bande = (o["right"] - o["left"] - extra) / n
    indices, textes, large, abrege = list(range(0, n, step)), [], 0, False
    for i in indices:
        t, lim = o["labels"][i], min(maxi, (o["left"] + extra + bande * (i + 0.5) - o["minX"] - 2) / k)
        if w[i] > lim + 0.01:
            c = list(t)
            while len(c) > 1 and large_de("".join(c).rstrip() + "…") > lim:
                c.pop()
            t, abrege = "".join(c).rstrip() + "…", True
        textes.append(t)
        large = max(large, large_de(t))
    return {"angle": 45, "font": f, "step": step, "indices": indices, "texts": textes, "cut": abrege, "extraLeft": extra,
            "height": large * k + f * (k + 0.7)}
