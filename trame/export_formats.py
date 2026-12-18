"""Export PowerPoint (P6-24, arbitrage E1) : textes affichés calculés CÔTÉ SERVEUR, à l'identique du Workspace.

Port Python de `contrats.js` › formatNumber, formatTextField, formatDate et de `table-render.js` › tableDate
(Intl fr-FR : espace fine U+202F des milliers et avant %/pb, virgule décimale, U+00A0 avant la devise, arrondi au plus
loin de zéro sur la représentation décimale la plus courte, « -0 » d'un négatif arrondi à zéro). La parité est vérifiée
en permanence contre Edge (tests/export_pptx/test_export_formats_parite.py) : un écart est une régression.
"""
from __future__ import annotations

import math
import re
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, localcontext
from zoneinfo import ZoneInfo

NNBSP, NBSP = " ", " "
MANQUANT = "Non renseigné"   # contrats.js › MESSAGES.missingValue
SYMBOLES = {"EUR": "€", "USD": "$US", "GBP": "£GB", "CHF": "CHF", "JPY": "JPY"}   # Intl fr-FR (parité mesurée)
MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre"]
MOIS_COURT = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
JOURS = ["lundi", "mardi", "mercredi", "jeudi", "vendredi", "samedi", "dimanche"]
PARIS = ZoneInfo("Europe/Paris")


def est_nombre(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def js_texte(v) -> str:
    """String(v) de JavaScript pour les valeurs d'un modèle JSON (nombres, booléens, chaînes)."""
    if v is None:
        return "null"
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if math.isnan(v):
            return "NaN"
        if math.isinf(v):
            return "Infinity" if v > 0 else "-Infinity"
        if v.is_integer() and abs(v) < 1e21:
            return str(int(v))
        r = repr(v)
        if "e" in r:   # 1e-07 (Python) → 1e-7 (JS) ; 1e+21 identique
            mantisse, _, exposant = r.partition("e")
            signe = exposant[0] if exposant[0] in "+-" else "+"
            return f"{mantisse}e{signe}{int(exposant.lstrip('+-'))}"
        return r
    return str(v)


def _groupes(entier: str, grouper: bool) -> str:
    if not grouper or len(entier) <= 3:
        return entier
    s = entier[::-1]
    return NNBSP.join(s[i:i + 3] for i in range(0, len(s), 3))[::-1]


# P12-27 : unité d'AFFICHAGE des valeurs (miroir de contrats.js › scaledForDisplay) : décalage décimal exact, la valeur enregistrée est intacte
EXPOSANT_UNITE = {"k": 3, "M": 6, "Md": 9}


def _nombre(v, decimales: int, grouper: bool = True, plus: bool = False, pourcentage_fraction: bool = False, unite: str | None = None) -> str:
    valeur = Decimal(repr(float(v)))
    with localcontext() as contexte:
        contexte.prec = max(28, len(valeur.as_tuple().digits) + max(valeur.adjusted(), 0) + decimales + 4)
        if pourcentage_fraction:
            valeur = valeur.scaleb(2)   # affichage uniquement ; aucune modification de la valeur enregistrée
        if unite in EXPOSANT_UNITE:
            valeur = valeur.scaleb(-EXPOSANT_UNITE[unite])
        q = valeur.quantize(Decimal(1).scaleb(-decimales), rounding=ROUND_HALF_UP)
    if q == 0:   # Intl : un négatif arrondi à zéro garde « - » ; signDisplay « exceptZero » n'affiche aucun signe
        signe = "-" if math.copysign(1.0, float(v)) < 0 and not plus else ""   # -0 et négatif arrondi à zéro
    else:
        signe = "-" if q < 0 else ("+" if plus else "")
    ent, _, frac = format(abs(q), "f").partition(".")
    return signe + _groupes(ent, grouper) + ("," + frac if decimales else "")


def _decimales(fmt: dict) -> int:
    d = fmt.get("decimals")
    return int(d) if est_nombre(d) else 2


def format_date(valeur) -> str:
    """contrats.js › formatDate(iso, {withTime: false})."""
    if valeur is None or valeur == "":
        return MANQUANT
    texte = js_texte(valeur)
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", texte)
    if m:
        return f"{m[3]}/{m[2]}/{m[1]}"
    try:
        d = datetime.fromisoformat(texte.replace("Z", "+00:00"))
    except ValueError:
        return MANQUANT
    if d.tzinfo is None:   # new Date(« AAAA-MM-JJTHH:MM ») sans fuseau : heure locale du navigateur (Paris)
        d = d.replace(tzinfo=PARIS)
    return d.astimezone(PARIS).strftime("%d/%m/%Y")


def format_nombre(valeur, fmt: dict | None) -> str:
    """contrats.js › formatNumber(value, format)."""
    if valeur is None or valeur == "" or (isinstance(valeur, float) and not math.isfinite(valeur)):
        return MANQUANT
    f = fmt or {"kind": "number", "decimals": 2}
    if f.get("kind") == "text" or not est_nombre(valeur):
        return js_texte(valeur)
    if f.get("kind") == "date":
        return format_date(valeur)
    d = _decimales(f)
    fraction = f.get("kind") == "percent" and f.get("percentBasis") == "fraction"
    unite = f.get("displayUnit") if f.get("kind") in ("number", "currency") else None
    s = _nombre(valeur, d, pourcentage_fraction=fraction, unite=unite)
    if f.get("kind") == "currency" and f.get("currency"):
        return s + NBSP + SYMBOLES.get(f["currency"], f["currency"])
    if f.get("kind") == "percent":
        return s + (NBSP if fraction else NNBSP) + "%"
    if f.get("kind") == "bps":
        return s + NNBSP + "pb"
    return s


def format_date_motif(iso, motif) -> str:
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", iso) if isinstance(iso, str) else None
    if not m:
        return MANQUANT
    mois = MOIS[int(m[2]) - 1] if 1 <= int(m[2]) <= 12 else ""
    court = MOIS_COURT[int(m[2]) - 1] if 1 <= int(m[2]) <= 12 else ""
    jour = int(m[3])
    if motif == "d mmmm yyyy":
        return f"{jour} {mois} {m[1]}"
    if motif == "d mmm yyyy":
        return f"{jour} {court} {m[1]}"
    if motif == "dddd d mmmm yyyy":
        try:   # date impossible : jour de la semaine vide, jamais celui d'une autre date (contrats.js › formatDatePattern)
            nom = JOURS[datetime(int(m[1]), int(m[2]), jour).weekday()]
        except ValueError:
            nom = ""
        return f"{nom} {jour} {mois} {m[1]}"
    if motif == "mmmm yyyy":
        return f"{mois[:1].upper()}{mois[1:]} {m[1]}"
    if motif == "mmm yyyy":
        return f"{court} {m[1]}"
    if motif == "mm/yyyy":
        return f"{m[2]}/{m[1]}"
    if motif == "yyyy":
        return m[1]
    if motif == "yyyy-mm-dd":
        return f"{m[1]}-{m[2]}-{m[3]}"
    if motif == "dd/mm/yy":
        return f"{m[3]}/{m[2]}/{m[1][2:]}"
    return f"{m[3]}/{m[2]}/{m[1]}"


def format_champ(champ: dict | None) -> str:
    """contrats.js › formatTextField(field) : texte affiché d'un champ dynamique (valeur brute jamais modifiée)."""
    f = champ or {}
    fmt = f.get("format") or {"kind": "number", "decimals": 2, "currency": None}
    if fmt.get("kind") == "date":
        return format_date_motif(f.get("value"), fmt.get("pattern"))
    v = f.get("value")
    if not est_nombre(v) or not math.isfinite(v):
        return MANQUANT
    fraction = fmt.get("kind") == "percent" and fmt.get("percentBasis") == "fraction"
    s = _nombre(v, _decimales(fmt), fmt.get("thousands") is not False, fmt.get("plusSign") is True, fraction)
    if fmt.get("kind") == "currency" and fmt.get("currency"):
        s += NBSP + SYMBOLES.get(fmt["currency"], fmt["currency"])
    elif fmt.get("kind") == "percent":
        s += (NBSP if fraction else NNBSP) + "%"
    elif fmt.get("kind") == "bps":
        s += NNBSP + "pb"
    if isinstance(fmt.get("suffix"), str) and fmt["suffix"]:
        s += NBSP + fmt["suffix"]
    return s


def date_tableau(valeur) -> str | None:
    """table-render.js › tableDate : date ISO, française complète (j/m/aaaa) ou horodatage ISO ; sinon None."""
    if not isinstance(valeur, str):
        return None
    fr = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", valeur)
    if fr:
        valeur = f"{fr[3]}-{int(fr[2]):02d}-{int(fr[1]):02d}"
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})(?:$|T)", valeur)
    if not m or int(m[1]) == 0:
        return None
    try:
        datetime(int(m[1]), int(m[2]), int(m[3]))
    except ValueError:
        return None
    if len(valeur) > 10:
        try:
            datetime.fromisoformat(valeur.replace("Z", "+00:00"))
        except ValueError:
            return None
    return format_date(valeur)


def texte_cellule(valeur, fmt: dict | None, formule: dict | None = None) -> tuple[str, bool]:
    """Texte d'une cellule de tableau comme table-render.js, et vrai si la valeur est absente (« Non renseigné »)."""
    manquante = valeur is None
    if isinstance(formule, dict):
        if formule.get("error"):
            return str(formule["error"]), manquante
        if isinstance(valeur, bool):
            return "VRAI" if valeur else "FAUX", False
    f = fmt or {"kind": "text"}
    if valeur == "":
        return "", False
    if f.get("kind") == "date" and not manquante:
        d = date_tableau(valeur)
        return (d if d is not None else js_texte(valeur)), False
    return format_nombre(valeur, f), manquante


# -- codes de format Excel (classeurs intégrés des graphiques, P6-26) -----------------------------------------------
def format_excel(fmt: dict | None) -> str:
    """Code Excel qui affiche la valeur BRUTE comme TRAME : pourcentage en points = « % » littéral, jamais ×100."""
    f = fmt or {"kind": "number", "decimals": 1}
    d = _decimales(f) if f.get("decimals") is not None else 1
    base = "#,##0" + ("." + "0" * d if d else "")
    k = f.get("kind")
    if k == "percent":
        if f.get("percentBasis") == "fraction":
            return base + '"' + NBSP + '"%'
        return base + '" %"'
    if k == "bps":
        return base + '" pb"'
    if k == "currency" and f.get("currency"):
        return base + ' "' + SYMBOLES.get(f["currency"], f["currency"]) + '"'
    if k == "date":
        return "dd/mm/yyyy"
    return base
