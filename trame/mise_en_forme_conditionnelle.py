"""P11-10 : mise en forme conditionnelle des tableaux — port Python STRICT de static/js/atelier/conditional-format.js.

Utilisé par la validation serveur (poc2.py) et l'export PowerPoint (export_tableaux.py). Mêmes conventions que le
moteur JavaScript (vecteurs communs dans tests/atelier/test_p11_10_mise_en_forme_conditionnelle.py) :
valeurs réelles (jamais le texte affiché), pourcentages en points, priorité PAR PROPRIÉTÉ, règles stockées à part
(element.style.conditionalRules), styles d'origine jamais modifiés.
"""
from __future__ import annotations

import math
import re
from decimal import Decimal

TYPES = ("sign", "bars", "permanent", "threshold", "rank", "heat")
OPS = ("gt", "gte", "lt", "lte", "eq", "neq", "between")
MAX_REGLES, MAX_N, MAX_TEXTE, MAX_POSITION = 50, 1000, 500, 100000   # P12-19 : MAX_POSITION comme conditional-format.js
HEX = re.compile(r"#[0-9A-Fa-f]{6}")
ID_REGLE = re.compile(r"[A-Za-z0-9_-]{1,64}")
SIG = 15   # V144 : chiffres significatifs garantis par un double IEEE 754 (DBL_DIG), comme conditional-format.js
CLES = {
    "sign": ("columnKey", "positive", "negative", "bold"),
    "bars": ("columnKey", "positive", "negative"),
    "permanent": ("match", "rowKey", "seriesId", "text", "refColumnKey", "position", "scope", "columnKey", "style"),
    "threshold": ("columnKey", "op", "a", "b", "unit", "scope", "style"),
    "rank": ("columnKey", "dir", "n", "ties", "scope", "style"),
    "heat": ("columnKey", "three", "low", "mid", "high"),
}


def _obj(x):
    return x if isinstance(x, dict) else {}


def _fini(v) -> bool:
    try:
        return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)
    except OverflowError:   # V144 (D4) : entier JSON géant : refusé, jamais d'erreur interne
        return False


def _cle(v) -> bool:
    return isinstance(v, str) and 0 < len(v) <= 200   # caractères (points de code), comme conditional-format.js › chars


def _cle_ou_nul(v) -> bool:
    return v is None or _cle(v)


def _couleur(v) -> bool:
    return isinstance(v, str) and HEX.fullmatch(v) is not None


# --- valeurs -------------------------------------------------------------------------------------------------
def format_cellule(el: dict, rk, ck) -> dict:
    st = _obj(el.get("style"))
    propre = _obj(_obj(_obj(st.get("cellStyles")).get(rk)).get(ck)) if rk is not None else {}
    col = _obj(_obj(st.get("columnStyles")).get(ck))
    if isinstance(propre.get("format"), dict):
        return propre["format"]
    return col["format"] if isinstance(col.get("format"), dict) else {"kind": "text"}


def normaliser(v, decalage: int = 0) -> float:
    """V144 (D1/D2), conditional-format.js › normalize : écriture décimale la plus courte du double (repr, identique à
    toExponential), décalage EXACT de la virgule (fraction ×100 : +2 ; bps ÷100 : -2), mantisse bornée à 15 chiffres
    significatifs (DBL_DIG, arrondi au plus proche, demi vers l'extérieur). Aucune tolérance relative."""
    v = float(v)
    if v == 0:
        return 0.0
    signe, chiffres, exp = Decimal(repr(v)).as_tuple()
    tout = "".join(map(str, chiffres)).lstrip("0")
    d = tout.rstrip("0")
    e = exp + decalage + (len(tout) - len(d))
    exact = float(("-" if signe else "") + d + "e" + str(e))   # V146 (D6) : valeur convertie avant l'arrondi à 15 chiffres
    if len(d) > SIG:
        haut = d[SIG] >= "5"
        e += len(d) - SIG
        d = d[:SIG]
        if haut:
            d = str(int(d) + 1)
    r = float(("-" if signe else "") + d + "e" + str(e))
    # V146 (D6), comme conditional-format.js : arrondi débordant → valeur exacte ; conversion hors des doubles → NaN (exclue)
    if not math.isfinite(r):
        r = exact
    if not math.isfinite(r) or r == 0:
        return math.nan
    return r


def famille(fmt: dict) -> str:
    """V144 (D3), conditional-format.js › family : pourcentage (fraction, points, bps), devise (par code), nombre."""
    if fmt.get("kind") in ("percent", "bps"):
        return "pct"
    if fmt.get("kind") == "currency":
        return "cur:" + (fmt["currency"] if isinstance(fmt.get("currency"), str) and fmt.get("currency") else "?")
    return "num"


def numerique(el: dict, ligne: dict, ck):
    """(valeur normalisée, échelle 'pct'|'plain', famille) ou None : vide, texte, booléen, non fini, erreur, date."""
    cell = _obj(ligne.get("cells")).get(ck)
    if not isinstance(cell, dict):
        return None
    f = cell.get("formula")
    if isinstance(f, dict) and (f.get("state") == "error" or f.get("error")):
        return None
    v = cell.get("value")
    if not _fini(v):
        return None
    fmt = format_cellule(el, ligne.get("rowKey"), ck)
    kind = fmt.get("kind")
    if kind == "date":
        return None
    fam = famille(fmt)
    n = normaliser(v, -2 if kind == "bps" else 2 if kind == "percent" and fmt.get("percentBasis") == "fraction" else 0)
    if not math.isfinite(n):   # V146 (D6) : non représentable après conversion d'unité
        return None
    return n, ("pct" if kind in ("percent", "bps") else "plain"), fam


def comparer(v, r) -> bool:
    a = normaliser(r["a"], 0)
    b = normaliser(r["b"], 0) if _fini(r.get("b")) else None
    op = r.get("op")
    if op == "gt":
        return v > a
    if op == "gte":
        return v >= a
    if op == "lt":
        return v < a
    if op == "lte":
        return v <= a
    if op == "eq":
        return v == a
    if op == "neq":
        return v != a
    if op == "between":
        return a <= v <= b
    return False


def melange(a: str, b: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    out = "#"
    for i in (1, 3, 5):
        x = int(a[i:i + 2], 16) * (1 - t) + int(b[i:i + 2], 16) * t
        out += f"{math.floor(x + 0.5):02x}"
    return out.upper()


# --- validation ------------------------------------------------------------------------------------------------
def _valider_style(s, w, err) -> None:
    if not isinstance(s, dict):
        err(f"{w}.style : objet {{ fill, color, bold }} attendu")
        return
    for k in s:
        if k not in ("fill", "color", "bold"):
            err(f"{w}.style : clé inconnue « {k} »")
    for k in ("fill", "color"):   # V144 (D4) : clés obligatoires (null autorisé), comme conditional-format.js
        if k not in s or (s[k] is not None and not _couleur(s[k])):
            err(f"{w}.style.{k} : couleur #RRGGBB ou null attendue")
    if not isinstance(s.get("bold"), bool):
        err(f"{w}.style.bold : booléen attendu")
    if s.get("fill") is None and s.get("color") is None and s.get("bold") is not True:
        err(f"{w}.style : au moins une propriété (fond, texte ou gras) attendue")


def _position(p) -> bool:
    """P12-19 : numéro de ligne entier ; 1.0 est le même nombre JSON que 1 (même contrat que « n » et que le moteur JavaScript)."""
    return _fini(p) and float(p).is_integer() and 1 <= p <= MAX_POSITION


def valider(regles, err, ou: str = "style.conditionalRules") -> None:
    """Même règle que conditional-format.js › validateRules (clés de ligne / colonne inconnues tolérées)."""
    if regles is None:
        return
    if not isinstance(regles, list) or len(regles) > MAX_REGLES:
        err(f"{ou} : liste de {MAX_REGLES} règles au plus attendue")
        return
    vus = set()
    for i, r in enumerate(regles):
        w = f"{ou}[{i}]"
        if not isinstance(r, dict) or r.get("type") not in TYPES:
            err(f"{w} : type de règle inconnu")
            continue
        t = r["type"]
        for k in r:
            if k not in ("id", "type", "enabled") + CLES[t]:
                err(f"{w} : clé inconnue « {k} »")
        if not (isinstance(r.get("id"), str) and ID_REGLE.fullmatch(r["id"])):
            err(f"{w}.id : identifiant [A-Za-z0-9_-]{{1,64}} attendu")
        elif r["id"] in vus:
            err(f"{w}.id : identifiant en double ({r['id']})")
        else:
            vus.add(r["id"])
        if not isinstance(r.get("enabled"), bool):
            err(f"{w}.enabled : booléen attendu")
        if "columnKey" not in r or not _cle_ou_nul(r.get("columnKey")):
            err(f"{w}.columnKey : columnKey ou null attendu")
        for k in {"sign": ("positive", "negative"), "bars": ("positive", "negative"), "heat": ("low", "mid", "high")}.get(t, ()):
            if not _couleur(r.get(k)):
                err(f"{w}.{k} : couleur #RRGGBB attendue")
        if t == "sign" and not isinstance(r.get("bold"), bool):
            err(f"{w}.bold : booléen attendu")
        if t == "heat" and not isinstance(r.get("three"), bool):
            err(f"{w}.three : booléen attendu")
        if t in ("permanent", "threshold", "rank"):
            if r.get("scope") not in ("cell", "row"):
                err(f"{w}.scope : cell ou row attendu")
            _valider_style(r.get("style"), w, err)
        if t == "permanent":
            m = r.get("match")
            if m not in ("row", "series", "text", "position"):
                err(f"{w}.match : row, series, text ou position attendu")
                continue
            if m == "row" and not _cle_ou_nul(r.get("rowKey")):
                err(f"{w}.rowKey : rowKey ou null attendu")
            if m == "series" and not (isinstance(r.get("seriesId"), str) and 0 < len(r["seriesId"]) <= 200):
                err(f"{w}.seriesId : identifiant de série attendu")
            if m == "text" and not (isinstance(r.get("text"), str) and 0 < len(r["text"]) <= MAX_TEXTE):
                err(f"{w}.text : texte exact de 1 à {MAX_TEXTE} caractères attendu")
            p = r.get("position")
            if m == "position" and not _position(p):
                err(f"{w}.position : entier de 1 à {MAX_POSITION} attendu (1 = première ligne de données, hors en-têtes)")
            if m in ("series", "text") and not _cle_ou_nul(r.get("refColumnKey")):
                err(f"{w}.refColumnKey : columnKey ou null attendu")
            besoin = {"rowKey": m == "row", "seriesId": m == "series", "text": m == "text",
                      "refColumnKey": m in ("series", "text"), "position": m == "position"}
            for k, requis in besoin.items():
                if not requis and k in r:
                    err(f"{w}.{k} : sans objet pour match = {m}")
                if requis and k not in r:
                    err(f"{w}.{k} : obligatoire pour match = {m}")
        if t == "threshold":
            if r.get("op") not in OPS:
                err(f"{w}.op : opérateur inconnu")
            if not _fini(r.get("a")):
                err(f"{w}.a : seuil numérique fini attendu")
            if r.get("op") == "between":
                if not _fini(r.get("b")) or (_fini(r.get("a")) and r["b"] < r["a"]):
                    err(f"{w}.b : borne haute finie ≥ seuil bas attendue")
            elif "b" not in r or r["b"] is not None:
                err(f"{w}.b : null attendu hors intervalle")
            if r.get("unit") not in ("pct", "plain"):
                err(f"{w}.unit : pct ou plain attendu")
        if t == "rank":
            if r.get("dir") not in ("top", "bottom"):
                err(f"{w}.dir : top ou bottom attendu")
            n = r.get("n")
            if not (_fini(n) and float(n).is_integer() and 1 <= n <= MAX_N):
                err(f"{w}.n : entier de 1 à {MAX_N} attendu")
            if not isinstance(r.get("ties"), bool):
                err(f"{w}.ties : booléen attendu")


# --- résolution ------------------------------------------------------------------------------------------------
def _regles(el):
    lst = _obj(el.get("style")).get("conditionalRules")
    return lst if isinstance(lst, list) else []


def _lignes_donnees(el):
    tete = _obj(_obj(el.get("content")).get("sort")).get("headerRows")
    tete = tete if isinstance(tete, list) else []
    return [r for r in el["content"]["rows"] if r.get("rowKey") not in tete]


def _colonne(el, ck) -> bool:
    return isinstance(ck, str) and any(c.get("columnKey") == ck for c in el["content"]["columns"])


def stats(el, ck) -> dict:
    vals, familles = [], set()
    for r in _lignes_donnees(el):
        n = numerique(el, r, ck)
        if n:
            vals.append((r["rowKey"], n[0]))
            familles.add(n[2])
    # V144 (D3) : plus d'une famille d'unités = valeurs non comparables (règles statistiques suspendues)
    s = {"vals": vals, "min": 0, "max": 0, "abs": 0, "pos": False, "neg": False, "mixte": len(familles) > 1}
    for i, (_, v) in enumerate(vals):
        if not i or v < s["min"]:
            s["min"] = v
        if not i or v > s["max"]:
            s["max"] = v
        if abs(v) > s["abs"]:
            s["abs"] = abs(v)
        if v > 0:
            s["pos"] = True
        if v < 0:
            s["neg"] = True
    return s


def barre(v, s):
    if not _fini(v) or v == 0 or not s["abs"] > 0:
        return None
    mix = s["pos"] and s["neg"]
    w = abs(v) / s["abs"] * (50 if mix else 100)
    return {"left": (50 - w if mix else 100 - w) if v < 0 else (50 if mix else 0), "width": w}


def rapport(x, lo, hi):
    """V146 (D6), conditional-format.js › ratio : (x - lo) / (hi - lo) sans débordement intermédiaire (moitiés exactes)."""
    d = hi - lo
    if d == 0:
        return x - lo
    return (x - lo) / d if math.isfinite(d) else (x / 2 - lo / 2) / (hi / 2 - lo / 2)


def couleur_echelle(v, s, r):
    if not s["vals"]:
        return None
    if s["min"] == s["max"]:
        return (r["mid"] if r["three"] else r["low"]).upper()
    if not r["three"]:
        return melange(r["low"], r["high"], rapport(v, s["min"], s["max"]))
    somme = s["min"] + s["max"]
    c = 0 if s["min"] < 0 < s["max"] else somme / 2 if math.isfinite(somme) else s["min"] / 2 + s["max"] / 2   # V146 (D6)
    if v <= c:
        return melange(r["low"], r["mid"], rapport(v, s["min"], c))
    return melange(r["mid"], r["high"], rapport(v, c, s["max"]))


def _classement(el, r) -> set:
    s = stats(el, r["columnKey"])
    # départage déterministe par rowKey (ordre des points de code, comme < en JavaScript sur des clés ASCII)
    lst = sorted(s["vals"], key=lambda x: (-x[1] if r["dir"] == "top" else x[1], x[0]))
    choisis = lst[:int(r["n"])]
    if r["ties"] and choisis and len(lst) > len(choisis):
        bord = choisis[-1][1]
        return {k for i, (k, v) in enumerate(lst) if i < len(choisis) or v == bord}
    return {k for k, _ in choisis}


def _serie(el, cell):
    if not isinstance(cell, dict) or not isinstance(cell.get("bindingId"), str):
        return None
    for b in el.get("bindings") or []:
        if isinstance(b, dict) and b.get("bindingId") == cell["bindingId"]:
            return b.get("seriesId") if isinstance(b.get("seriesId"), str) and b.get("seriesId") else None
    return None


def lignes_permanentes(el, r):
    lignes = el["content"]["rows"]
    if r["match"] == "row":
        if r.get("rowKey") and any(x.get("rowKey") == r["rowKey"] for x in lignes):
            return {r["rowKey"]}, "ok"
        return set(), "missing-row"
    if r["match"] == "position":   # P12-19 : suit la position courante, jamais la donnée
        donnees = _lignes_donnees(el)
        p = r.get("position")
        if _position(p) and p <= len(donnees):
            return {donnees[int(p) - 1]["rowKey"]}, "ok"
        return set(), "missing-row"   # position momentanément inexistante : règle conservée, inactive
    if not _colonne(el, r.get("refColumnKey")):
        return set(), "missing-column"
    trouve = set()
    for x in lignes:
        cell = _obj(x.get("cells")).get(r["refColumnKey"])
        if r["match"] == "text":
            ok = isinstance(cell, dict) and isinstance(cell.get("value"), str) and cell["value"] == r["text"]
        else:
            ok = _serie(el, cell) == r["seriesId"]
        if ok:
            trouve.add(x["rowKey"])
    if not trouve:
        return set(), "missing-row"
    if r["match"] == "series" and len(trouve) > 1:
        return set(), "ambiguous"
    return trouve, "ok"


def resoudre(el: dict) -> dict:
    """Même résultat que conditional-format.js › resolve : {"cells": {rk: {ck: {...}}}, "status": {id: statut}}."""
    out = {"cells": {}, "status": {}}
    regles = _regles(el)
    contenu = _obj(el.get("content"))
    if not regles or not isinstance(contenu.get("rows"), list) or not isinstance(contenu.get("columns"), list):
        return out
    donnees, cols = _lignes_donnees(el), [c["columnKey"] for c in contenu["columns"]]

    # P12-19, comme conditional-format.js : la position l'emporte, par propriété, sur les seules valeurs posées par donnée/nom/série
    origine, nommees = [""], set()

    def put(rk, ck, prop, v):
        c = out["cells"].setdefault(rk, {}).setdefault(ck, {})
        if prop not in c or (origine[0] == "position" and (rk, ck, prop) in nommees):
            c[prop] = v
            nommees.discard((rk, ck, prop))
            if origine[0] == "named":
                nommees.add((rk, ck, prop))

    def style(rk, ck, s):
        if s.get("fill"):
            put(rk, ck, "fill", s["fill"].upper())
        if s.get("color"):
            put(rk, ck, "color", s["color"].upper())
        if s.get("bold"):
            put(rk, ck, "bold", True)

    def cibles(r):
        return cols if r["scope"] == "row" else [r["columnKey"]]

    for r in regles:
        if not isinstance(r, dict):
            continue
        origine[0] = "" if r.get("type") != "permanent" else "position" if r.get("match") == "position" else "named"
        if not r.get("enabled"):
            out["status"][r.get("id")] = "disabled"
            continue
        t = r.get("type")
        if t == "permanent":
            if r.get("scope") == "cell" and not _colonne(el, r.get("columnKey")):
                out["status"][r["id"]] = "missing-column"
                continue
            vis, statut = lignes_permanentes(el, r)
            out["status"][r["id"]] = statut
            for x in contenu["rows"]:
                if x["rowKey"] in vis:
                    for ck in cibles(r):
                        style(x["rowKey"], ck, r["style"])
            continue
        if not _colonne(el, r.get("columnKey")):
            out["status"][r["id"]] = "missing-column"
            continue
        ck = r["columnKey"]
        if t in ("bars", "rank", "heat") and stats(el, ck)["mixte"]:   # V144 (D3), comme conditional-format.js
            out["status"][r["id"]] = "incompatible-units"
            continue
        out["status"][r["id"]] = "ok"
        if t == "sign":
            for x in donnees:
                n = numerique(el, x, ck)
                if not n or n[0] == 0:
                    continue
                put(x["rowKey"], ck, "color", (r["positive"] if n[0] > 0 else r["negative"]).upper())
                if r.get("bold"):
                    put(x["rowKey"], ck, "bold", True)
        elif t == "bars":
            s = stats(el, ck)
            mix = s["pos"] and s["neg"] and s["abs"] > 0
            for x in donnees:
                n = numerique(el, x, ck)
                if not n:
                    continue
                g = barre(n[0], s)
                if g:
                    put(x["rowKey"], ck, "bar", {"left": g["left"], "width": g["width"],
                                                 "color": (r["positive"] if n[0] > 0 else r["negative"]).upper(), "zero": 50 if mix else None})
                elif mix:
                    put(x["rowKey"], ck, "bar", {"left": 50, "width": 0, "color": None, "zero": 50})
        elif t == "threshold":
            for x in donnees:
                n = numerique(el, x, ck)
                if n and n[1] == r["unit"] and comparer(n[0], r):
                    for c in cibles(r):
                        style(x["rowKey"], c, r["style"])
        elif t == "rank":
            ens = _classement(el, r)
            for x in donnees:
                if x["rowKey"] in ens:
                    for c in cibles(r):
                        style(x["rowKey"], c, r["style"])
        elif t == "heat":
            s = stats(el, ck)
            for x in donnees:
                n = numerique(el, x, ck)
                c = couleur_echelle(n[0], s, r) if n else None
                if c:
                    put(x["rowKey"], ck, "fill", c)
    return out
