"""Export PowerPoint (P6-26, E9) : graphique TRAME → graphique PowerPoint NATIF, données dans un classeur Excel intégré
(« Modifier les données »). Jamais d'image.

Fidélité au moteur du Workspace (chart-render.js) : catégories dans l'ordre d'apparition et libellées comme TRAME
(dates « avr 26 », espacement régulier), échelles calculées comme TRAME (computeScale : min, max, pas), formats des
axes et des étiquettes, couleurs, épaisseurs, marqueurs, aires translucides, empilements, combinés et axe secondaire,
grille, légende, titre, polices — tout est écrit explicitement (aucun style hérité du thème PowerPoint). Un point
absent reste une cellule VIDE du classeur (jamais 0).
"""
from __future__ import annotations

import calendar
import copy
import io
import math
import re
import unicodedata
import zipfile
from xml.sax.saxutils import escape as _xml
from collections import Counter

from lxml import etree
from pptx.chart.data import CategoryChartData, XyChartData
from pptx.enum.chart import XL_CHART_TYPE
from pptx.opc.package import Part
from pptx.opc.packuri import PackURI
from pptx.oxml.ns import qn
from pptx.util import Emu

from . import axe_libelles as AL
from . import export_formats as F
from .export_plan import Plan
from .export_tableaux import _police as _police_pillow

PALETTE, AUTRE = ["#2A78D6", "#1BAF7A", "#EDA100", "#E87BA4", "#008300"], "#98A2B3"
TEXTE, TITRE, GRILLE, AXE, NOIR = "45404F", "17131F", "E4E7EC", "98A2B3", "000000"
MOIS_COURTS = ["janv", "févr", "mars", "avr", "mai", "juin", "juil", "août", "sept", "oct", "nov", "déc"]
CAT1, VAL1, CAT2, VAL2 = 50010, 50020, 50030, 50040
NNBSP = " "


def _n(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


# -- ports de chart-render.js ------------------------------------------------------------------------------------------
def pas_rond(etendue, cible=4):
    brut = etendue / max(1, cible)
    mag = 10 ** math.floor(math.log10(brut))
    norm = brut / mag
    return (1 if norm < 1.5 else 2 if norm < 3 else 5 if norm < 7 else 10) * mag


class EchelleImpossible(ValueError):
    """Aucune échelle finie et cohérente n'est représentable (valeurs extrêmes)."""


def pas_y(ax):
    """Intervalle principal personnalisé de l'axe Y (style.axisY.ticks.majorStep) ou None (automatique)."""
    t = ax.get("ticks") if isinstance(ax, dict) and isinstance(ax.get("ticks"), dict) else {}
    return t.get("majorStep")


def drapeaux_y(ax, ech, fixe=False):
    """(min_manuel, max_manuel, pas_manuel) : ce que l'utilisateur a réellement fixé ; `fixe` = convention de l'empilement à 100 %."""
    return (fixe or _n(ax.get("min")), fixe or _n(ax.get("max")), fixe or pas_valide(pas_y(ax), ech[0], ech[1]) is not None)


def mineur_y(ax, ech, pas_manuel):
    """Graduations secondaires de l'axe Y selon ticks.minorMode (parité chart-render.js › yMinorValues) : None, True (auto : marques natives,
    intervalle laissé au moteur quand l'intervalle principal est lui-même automatique) ou un intervalle. Aucun objet ticks = aucune."""
    t = ax.get("ticks") if isinstance(ax.get("ticks"), dict) else None
    if t is None:
        return None
    mode = t.get("minorMode")
    if mode is None:
        mode = "custom" if pas_valide(t.get("minorStep"), ech[0], ech[1]) else "none"
    if mode == "custom":
        pas = pas_valide(t.get("minorStep"), ech[0], ech[1])
        if pas is not None:
            return pas
        # P10-12 (D3-D) : intervalle personnalisé devenu incompatible → repli AUTOMATIQUE effectif (réglage conservé dans le modèle) ;
        # repli impossible → aucune graduation (comme le Workspace) ; principal automatique → marques natives (intervalle choisi par Office)
        auto = pas_mineur_repli(ech)
        return None if auto is None else (auto if pas_manuel else True)
    if mode == "auto":
        return (pas_valide(ech[2] / 2, ech[0], ech[1]) or True) if pas_manuel else True
    return None


def pas_mineur_repli(ech):
    """D3-D (parité chart-render.js › yMinorInfo) : moitié de l'écart entre les deux premières graduations principales réellement dessinées
    (aucun multiple dans la fenêtre : les deux bornes), None si une seule graduation ou intervalle invalide (repli impossible)."""
    bas, haut, pas = ech
    n = math.floor(haut / pas + 1e-6) - math.ceil(bas / pas - 1e-9) + 1
    ecart = pas if n >= 2 else (haut - bas) if n <= 0 else None
    return pas_valide(ecart / 2, bas, haut) if ecart else None


def etat_mineur_y(ax, ech):
    """D3-D : « repli », « impossible » ou None (intervalle secondaire personnalisé applicable, ou autre mode)."""
    t = ax.get("ticks") if isinstance(ax, dict) and isinstance(ax.get("ticks"), dict) else None
    if t is None or t.get("minorMode") != "custom":   # mode absent : intervalle invalide = aucune (convention historique, pas de repli)
        return None
    if pas_valide(t.get("minorStep"), ech[0], ech[1]) is not None:
        return None
    return "repli" if pas_mineur_repli(ech) is not None else "impossible"


def signaler_mineur_y(plan, el, sid, ax, ech):
    """D3-D : diagnostic d'export conforme au comportement réellement exporté."""
    etat = etat_mineur_y(ax, ech)
    pas = (ax.get("ticks") or {}).get("minorStep")
    if etat == "repli":
        plan.signaler("info", "intervalle-secondaire-y-repli",
                      f"Graphique « {el.get('name')} » : intervalle secondaire personnalisé de l'axe Y ({pas}) temporairement inapplicable à l'échelle actuelle : "
                      "graduations secondaires automatiques exportées, réglage conservé.", sid, el.get("elementId"))
    elif etat == "impossible":
        plan.signaler("info", "intervalle-secondaire-y-impossible",
                      f"Graphique « {el.get('name')} » : intervalle secondaire personnalisé de l'axe Y ({pas}) inapplicable et aucun intervalle automatique compatible : "
                      "aucune graduation secondaire exportée, réglage conservé.", sid, el.get("elementId"))


def _echelle_ou_bloquer(plan, el, sid, fn, *args):
    try:
        return fn(*args)
    except EchelleImpossible as exc:
        plan.signaler("bloquant", "echelle-impossible", f"Graphique « {el.get('name')} » : {exc}", sid, el.get("elementId"))
        return (0.0, 1.0, 0.25)


def _ecart(x):
    """Écart de la borne automatique (parité chart-render.js › gapOf) : au moins 1, ou 0,1 % de la valeur (reste distinct en virgule flottante)."""
    return max(1.0, abs(x) * 1e-3)


def echelle(valeurs, zero, mini=None, maxi=None, pas_force=None):
    """computeScale : (min, max, pas) des graduations, comme le Workspace."""
    lo, hi = min(valeurs), max(valeurs)
    if zero:
        lo, hi = min(0, lo), max(0, hi)
    if _n(mini):
        lo = mini
    if _n(maxi):
        hi = maxi
    # D10 (parité computeScale) : une seule borne manuelle incompatible -> seule la borne automatique s'ajuste ; deux bornes manuelles
    # incompatibles -> hi = lo + 1 (géométrie finie ; l'appelant signale l'incompatibilité), jamais d'amplitude négative ni de log d'un négatif
    if _n(mini) and _n(maxi) and lo >= hi:
        hi = lo + _ecart(lo)
    elif not hi > lo:
        if _n(mini):
            hi = lo + _ecart(lo)
        elif _n(maxi):
            lo = hi - _ecart(hi)
        else:
            e = _ecart(lo)
            lo, hi = lo - e, hi + e
    if not (math.isfinite(lo) and math.isfinite(hi) and hi > lo):
        raise EchelleImpossible("Échelle non représentable : valeurs ou limites trop grandes pour une amplitude finie.")
    pas = pas_valide(pas_force, lo, hi) or pas_rond(hi - lo, 4)   # D6.2 : intervalle principal personnalisé valide
    bas = lo if _n(mini) else math.floor(lo / pas) * pas
    haut = hi if _n(maxi) else math.ceil(hi / pas) * pas
    return bas, haut, pas


MAX_GRADUATIONS = 200


def pas_valide(pas, bas, haut):
    """D6.2 : intervalle numérique personnalisé strictement positif, fini et sans graduations excessives, sinon None (automatique).
    Parité : chart-render.js › validStep."""
    if not _n(pas) or pas <= 0 or not _n(bas) or not _n(haut) or haut <= bas or pas > haut - bas:
        return None
    return pas if (haut - bas) / pas <= MAX_GRADUATIONS else None


def libelle_categorie(x, x_kind, axe_x):
    """formatCategory : date « avr 26 » (Intl fr-FR mois court + année 2 chiffres, premier point retiré), sinon texte."""
    brut = (axe_x or {}).get("format", {}).get("kind") == "text"
    if x_kind == "date" and not brut and isinstance(x, str) and len(x) == 10 and x[4] == "-" and x[7] == "-":
        try:
            return f"{MOIS_COURTS[int(x[5:7]) - 1]} {x[2:4]}"
        except (ValueError, IndexError):
            pass
    return F.js_texte(x)


def format_axe(fmt, toutes_decimales=False):
    """Format d'axe : 0 à 1 décimale (historique, axe Y) ; P10-11 : l'axe X numérique du nuage garde la décimale choisie (0 à 4)."""
    f = fmt or {"kind": "number", "decimals": 1}
    d = f.get("decimals") if _n(f.get("decimals")) else 1
    return {"kind": "number" if f.get("kind") in ("date", "text") else f.get("kind"), "decimals": min(d, 4 if toutes_decimales else 1),
            "currency": f.get("currency"), **({"percentBasis": f["percentBasis"]} if "percentBasis" in f else {})}


def format_etiquette(propre, axe):
    f = propre or axe or {"kind": "number", "decimals": 1}
    return {"kind": "number" if f.get("kind") in ("date", "text") else f.get("kind"), "decimals": f.get("decimals") if _n(f.get("decimals")) else 1,
            "currency": f.get("currency"), **({"percentBasis": f["percentBasis"]} if "percentBasis" in f else {})}


def contraste(hexa):
    v = int((hexa or "#FFFFFF").lstrip("#"), 16)
    r, g, b = v >> 16 & 255, v >> 8 & 255, v & 255
    return "101828" if 0.299 * r + 0.587 * g + 0.114 * b > 160 else "FFFFFF"


def etiquettes(st, cle=None):
    """labelsFor : style.dataLabels surchargé clé par clé par seriesStyles[k].dataLabels."""
    g = st.get("dataLabels") if isinstance(st.get("dataLabels"), dict) else {}
    propre = ((st.get("seriesStyles") or {}).get(cle) or {}).get("dataLabels") if cle else None
    propre = propre if isinstance(propre, dict) else {}

    def pick(k, d):
        return propre[k] if propre.get(k) is not None else g[k] if g.get(k) is not None else d
    return {"show": g.get("hideAll") is not True and pick("show", False) is True,   # P10-08 D1 : interrupteur général OFF
            "position": pick("position", "auto"), "content": pick("content", "value"),
            "format": pick("format", None), "fontSizePt": pick("fontSizePt", None), "color": pick("color", None),
            "highlightColor": pick("highlightColor", None),   # P10-17
            "lastPointOnly": pick("lastPointOnly", False) is True}


def diagnostic_empilement(el):
    """D8-B/C : None, « visible » (plusieurs observations numériques d'une même série à une même date dans la période affichée) ou
    « hors-periode » (doublons uniquement hors des limites de l'axe X : le Workspace les masque, le classeur embarqué les garderait).
    Ne concerne que les empilements (column / bar / area empilés)."""
    contenu, st = el.get("content") or {}, el.get("style") or {}
    if contenu.get("chartType") not in ("column", "bar", "area") or not empilement(contenu, st):
        return None
    ax = st.get("axisX") or {}
    fen = (ax.get("min"), ax.get("max")) if contenu.get("xKind") == "date" and ax.get("timeScale") == "time" else (None, None)
    fen = tuple(v if isinstance(v, str) else None for v in fen)
    visible = hors = False
    for s in contenu.get("series") or []:
        if not isinstance(s.get("cachedPoints"), list):
            continue
        for x, n in Counter(p.get("x") for p in s["cachedPoints"] if _n(p.get("y"))).items():
            if n > 1:
                if isinstance(x, str) and ((fen[0] and x < fen[0]) or (fen[1] and x > fen[1])):
                    hors = True
                else:
                    visible = True
    return "visible" if visible else "hors-periode" if hors else None


def diagnostics_empilement(projet, inclure_masquees=True):
    """Un diagnostic bloquant par graphique empilé ambigu : {slideId, elementId, message} (slide, graphique, nature du problème)."""
    sortie = []
    for i, sl in enumerate(projet.get("slides") or [], start=1):
        if sl.get("hidden") and not inclure_masquees:
            continue
        for el in sl.get("elements") or []:
            if el.get("kind") != "chart":
                continue
            nature = diagnostic_empilement(el)
            if not nature:
                continue
            nom = el.get("name") or el.get("elementId")
            cause = ("plusieurs observations d'une même série partagent une date" if nature == "visible" else
                     "des observations dupliquées d'une même série existent HORS de la période actuellement affichée (limites de l'axe X) : "
                     "le Workspace les masque mais le classeur embarqué les contiendrait")
            sortie.append({"slideId": sl.get("slideId"), "elementId": el.get("elementId"),
                           "message": f"Slide {i}, graphique « {nom} » : empilement financièrement ambigu — {cause}. Corrigez les observations "
                                      f"dupliquées ou choisissez volontairement un autre type de graphique ; aucune donnée n'a été modifiée et rien n'est exporté."})
    return sortie


def empilement(contenu, st):
    m, ss = st.get("stacking"), st.get("seriesStyles") or {}
    if m not in ("stacked", "percent") or contenu.get("chartType") not in ("column", "bar", "area"):
        return None
    if any((x or {}).get("chartType") not in (None, contenu["chartType"]) or (x or {}).get("axis") == "secondary" for x in ss.values()):
        return None
    return m


# -- Base 100 (style.rebase) : port de chart-render.js › rebased ; affichage et export seuls, modèle jamais modifié ---------------
_BASE100_PRINCIPAUX, _BASE100_SERIES = ("line", "area", "column"), ("line", "area")


def _type_serie_base100(contenu, st, s):
    return ((st.get("seriesStyles") or {}).get(s.get("seriesKey")) or {}).get("chartType") or contenu.get("chartType")


def base100_applicable(contenu, st):
    """Base 100 possible : type principal line, area ou column, non empilé, au moins une série courbe ou aire."""
    if contenu.get("chartType") not in _BASE100_PRINCIPAUX or empilement(contenu, st):
        return False
    return any(isinstance(s, dict) and _type_serie_base100(contenu, st, s) in _BASE100_SERIES for s in contenu.get("series") or [])


def _format_nombre_base100(f):
    if isinstance(f, dict) and f.get("kind") != "number":
        return {"kind": "number", "decimals": f["decimals"] if _n(f.get("decimals")) else 1, "currency": None}
    return f


def _origine_synthetique(series):
    """P12-35 (C1) : départ du benchmark synthétique = première date commune à toutes les séries (chart-render.js › syntheticOrigin)."""
    dates = [s["cachedPoints"][0].get("x") for s in series if isinstance(s, dict) and s.get("synthetic") and s.get("cachedPoints")]
    return max((d for d in dates if isinstance(d, str)), default=None)


def _format_cumule(st, s):
    """Format % de l'axe d'une série confirmée « performance cumulée », sinon None (chart-render.js › cumulativeFormat)."""
    ss = (st.get("seriesStyles") or {}).get(s.get("seriesKey")) or {}
    f = ((st.get("axisY2") if ss.get("axis") == "secondary" else st.get("axisY")) or {}).get("format") or {}
    return f if s.get("percentNature") == "cumulative" and f.get("kind") == "percent" else None


def _croissance(y, pct):
    return y if not pct else 1 + (y if pct.get("percentBasis") == "fraction" else y / 100)


def _depuis_origine(s, st, origine, actif):
    """Série ramenée à l'origine commune (base 100, ou (1 + R) / (1 + R0) − 1 dans son unité) ; antérieur masqué, jamais supprimé du modèle."""
    pct = _format_cumule(st, s)
    p0 = next((p for p in s["cachedPoints"] if isinstance(p, dict) and p.get("x") == origine and _n(p.get("y"))), None)
    base = _croissance(p0["y"], pct) if p0 else None

    def valeur(y):
        ratio = _croissance(y, pct) / base
        v = round(100 * ratio if actif else 100 * (ratio - 1), 9)
        return v / 100 if not actif and pct.get("percentBasis") == "fraction" else v
    return dict(s, cachedPoints=[dict(p, y=valeur(p["y"]) if base is not None and base > 0 and _n(p.get("y")) else None)
                                 for p in s["cachedPoints"] if isinstance(p, dict) and isinstance(p.get("x"), str) and p["x"] >= origine])


def base100(contenu, st):
    """(contenu, style) rebasés si style.rebase vaut true et s'applique, sinon les objets d'origine. Chaque courbe ou aire vaut
    100 × y / y du premier point visible (numérique, non nul) de la série : axe de dates valide = date la plus ancienne dans la
    fenêtre [axisX.min, axisX.max] (comme TRAME, y compris en échelle par observation) ; sinon premier point dans l'ordre enregistré.
    Les formats percent, bps et currency des axes et étiquettes concernés deviennent des nombres (mêmes décimales).
    P12-35 (C1) : avec un benchmark synthétique, toutes les séries partent de l'origine commune, en base 100 ou en performance cumulée."""
    toutes = contenu.get("series") if isinstance(contenu.get("series"), list) else []
    origine = _origine_synthetique(toutes)
    actif = st.get("rebase") is True and base100_applicable(contenu, st)
    if not actif:
        a_recaler = [bool(origine and isinstance(s, dict) and not s.get("synthetic") and isinstance(s.get("cachedPoints"), list) and _format_cumule(st, s))
                     for s in toutes]
        if not any(a_recaler):
            return contenu, st
        return dict(contenu, series=[_depuis_origine(s, st, origine, False) if r else s for s, r in zip(toutes, a_recaler)]), st
    styles = st.get("seriesStyles") or {}
    axe_x = st.get("axisX") or {}
    y2 = isinstance(st.get("axisY2"), dict)
    series = contenu.get("series") if isinstance(contenu.get("series"), list) else []
    xs = [p.get("x") if isinstance(p, dict) else None for s in series if isinstance(s, dict) and isinstance(s.get("cachedPoints"), list)
          for p in s["cachedPoints"]]
    dates = contenu.get("xKind") == "date" and bool(xs) and all(_jour_iso(x) for x in xs)
    bas = _jour_iso(axe_x.get("min")) if dates and isinstance(axe_x.get("min"), str) else None
    haut = _jour_iso(axe_x.get("max")) if dates and isinstance(axe_x.get("max"), str) else None

    def base_de(points):
        base, meilleur = None, None
        for p in points:
            if not isinstance(p, dict) or not _n(p.get("y")) or p["y"] == 0:
                continue
            if not dates:
                return p["y"]
            d = _jour_iso(p.get("x"))
            if (bas is None or d >= bas) and (haut is None or d <= haut) and (meilleur is None or d < meilleur):
                base, meilleur = p["y"], d
        return base

    touches, cles, sortie = set(), [], []
    for s in series:
        if not isinstance(s, dict) or not isinstance(s.get("cachedPoints"), list) or _type_serie_base100(contenu, st, s) not in _BASE100_SERIES:
            sortie.append(s)
            continue
        touches.add("secondary" if y2 and (styles.get(s.get("seriesKey")) or {}).get("axis") == "secondary" else "primary")
        cles.append(s.get("seriesKey"))
        if s.get("synthetic"):
            sortie.append(s)
            continue
        if origine:
            sortie.append(_depuis_origine(s, st, origine, True))
            continue
        base = base_de(s["cachedPoints"])
        sortie.append(dict(s, cachedPoints=[dict(p, y=round(100 * p["y"] / base, 9) if base is not None and _n(p.get("y")) else None)
                                            if isinstance(p, dict) else p for p in s["cachedPoints"]]))
    nst = dict(st)
    if "primary" in touches and isinstance(st.get("axisY"), dict) and st["axisY"].get("format"):
        nst["axisY"] = dict(st["axisY"], format=_format_nombre_base100(st["axisY"]["format"]))
    if "secondary" in touches and st["axisY2"].get("format"):
        nst["axisY2"] = dict(st["axisY2"], format=_format_nombre_base100(st["axisY2"]["format"]))
    gfmt = st["dataLabels"].get("format") if isinstance(st.get("dataLabels"), dict) else None
    nss = None
    for k in cles:
        ss = styles.get(k) or {}
        propre = ss.get("dataLabels") if isinstance(ss.get("dataLabels"), dict) else {}
        f = propre.get("format") or gfmt
        if not isinstance(f, dict) or f.get("kind") == "number":
            continue
        nss = nss if nss is not None else dict(styles)
        nss[k] = dict(ss, dataLabels=dict(propre, format=_format_nombre_base100(f)))
    if nss is not None:
        nst["seriesStyles"] = nss
    return dict(contenu, series=sortie), nst


def couleur_serie(st, s, i):
    return ((st.get("seriesStyles") or {}).get(s.get("seriesKey")) or {}).get("color") or (PALETTE[i] if i < len(PALETTE) else AUTRE)


# -- XML ---------------------------------------------------------------------------------------------------------------
def _e(parent, tag, val=None, **att):
    n = etree.SubElement(parent, qn(tag))
    if val is not None:
        n.set("val", str(val))
    for k, v in att.items():
        n.set(k, str(v))
    return n


def _remplir(parent, couleur, alpha=None):
    c = _e(_e(parent, "a:solidFill"), "a:srgbClr", couleur.lstrip("#").upper())
    if alpha is not None and alpha < 1:
        _e(c, "a:alpha", int(round(alpha * 100000)))


def opacite_courbe(ss):
    """P12-07 (parité chart-render.js › curveOpacity) : style.seriesStyles[k].lineOpacity (0–1) ; None = 100 % (clé absente ou 1)."""
    v = ss.get("lineOpacity") if isinstance(ss, dict) else None
    return v if _n(v) and 0 <= v < 1 else None


def _ligne(parent, couleur=None, largeur=None, rond=False, alpha=None):
    ln = _e(parent, "a:ln")
    if couleur is None:
        _e(ln, "a:noFill")
        return ln
    ln.set("w", str(int(round((largeur or 0.75) * 12700))))
    if rond:
        ln.set("cap", "rnd")
    _remplir(ln, couleur, alpha)
    if rond:
        _e(ln, "a:round")
    return ln


def ligne_axe(ax, defaut):
    """P11-29 : trait d'un axe (style.axisX / axisY / axisY2 .line = { show, color, widthPt, dash }). Sans réglage : `defaut` (tuple (#couleur, pt) ou None
    = aucun trait), XML historique inchangé. Parité : chart-render.js › axisLine. Seuls la visibilité et l'apparence du TRAIT changent (jamais les
    graduations, libellés, titres, échelles ni le quadrillage)."""
    ln = ax.get("line") if isinstance(ax, dict) else None
    if not isinstance(ln, dict) or not ln:
        return defaut
    visible = ln["show"] if isinstance(ln.get("show"), bool) else defaut is not None
    if not visible:
        return None
    base = defaut or ("#" + AXE, 0.9)
    largeur = float(ln["widthPt"]) if _n(ln.get("widthPt")) and not isinstance(ln.get("widthPt"), bool) and ln["widthPt"] > 0 else base[1]
    tiret = ln.get("dash") if ln.get("dash") in GRILLE_TIRETS else None
    return (ln["color"] if isinstance(ln.get("color"), str) else base[0], largeur, tiret)


def _ligne_axe_sp(sp, ligne):
    """a:ln de c:spPr d'un axe : noFill si aucun trait ; sinon couleur, épaisseur et a:prstDash (tirets / points) éventuels."""
    ln = _ligne(sp, *((ligne[:2]) if ligne else (None,)))
    if ligne and len(ligne) > 2 and ligne[2] in GRILLE_TIRETS:
        _e(ln, "a:prstDash", GRILLE_TIRETS[ligne[2]])


def _surligner(rpr, couleur):
    """P10-17 : a:highlight natif (éditable dans PowerPoint, sonde réelle du 23/11) — après le remplissage, avant les polices (ordre du schéma)."""
    if isinstance(couleur, str) and couleur:
        _e(_e(rpr, "a:highlight"), "a:srgbClr", val=couleur.lstrip("#").upper())


def taille_titre_axe(axe, fs):
    """P10-17 (parité chart-render.js › axisTitleSize) : titleStyle.fontSizePt, sinon 1,05 × police du graphique (rendu historique)."""
    ts = axe.get("titleStyle") if isinstance(axe, dict) and isinstance(axe.get("titleStyle"), dict) else {}
    return ts["fontSizePt"] if _n(ts.get("fontSizePt")) else fs * 1.05


def _look_titre_axe(axe):
    """P10-17 (parité chart-render.js › axisTitle) : mesure modélisée seulement si police / gras / italique sont personnalisés, sinon None."""
    ts = axe.get("titleStyle") if isinstance(axe, dict) and isinstance(axe.get("titleStyle"), dict) else {}
    return (ts.get("fontFamily"), ts.get("bold") is True, ts.get("italic") is True) if (ts.get("fontFamily") or ts.get("bold") is True or ts.get("italic") is True) else None


def _titre_axe(racine, st, cle, texte, rot, fs, police, W, H):
    """Titre d'axe natif (c:title) ; P10-17 : style.axisX / axisY.titleStyle facultatif (police, taille, gras, italique, souligné, couleur,
    surlignage). Sans titleStyle : exactement l'ancien XML."""
    if not texte:
        return None
    axe = st.get("axisX" if cle == "axisTitleX" else "axisY") or {}
    ts = axe.get("titleStyle") if isinstance(axe.get("titleStyle"), dict) else {}
    taille = taille_titre_axe(axe, fs)
    pos = _position(st, cle, texte, taille, rot == -5400000, W, H, _look_titre_axe(axe))
    sp = {"ts": {k: v for k, v in ts.items() if k != "align"}, "taille": taille} if ts else None   # alignement : sans objet pour un titre d'axe
    return _titre(racine, texte, taille, NOIR, police, gras=False, rot=rot, sp=sp, **pos)


def _txpr(parent, taille, couleur, police, gras=False, rot=None, surlignage=None):
    t = _e(parent, "c:txPr")
    bp = _e(t, "a:bodyPr")
    if rot is not None:
        bp.set("rot", str(rot))
        bp.set("vert", "horz")
    _e(t, "a:lstStyle")
    p = _e(t, "a:p")
    d = _e(_e(p, "a:pPr"), "a:defRPr", sz=int(round(taille * 100)), b=int(gras), i=0, u="none")
    _remplir(d, couleur)
    _surligner(d, surlignage)   # P10-17 (absent : XML inchangé)
    for tg in ("a:latin", "a:ea", "a:cs"):
        _e(d, tg, typeface=police)
    _e(p, "a:endParaRPr", lang="fr-FR")
    return t


def _txpr_axe(parent, axe, taille, police, rot=None):
    """P10-15 : texte natif des libellés d'un axe (c:txPr). Sans style.axisX / axisY.labelStyle : exactement l'ancien rendu."""
    ls = axe.get("labelStyle") if isinstance(axe, dict) and isinstance(axe.get("labelStyle"), dict) else {}
    return _txpr(parent, ls["fontSizePt"] if _n(ls.get("fontSizePt")) else taille, ls["color"] if isinstance(ls.get("color"), str) and ls.get("color") else TEXTE,
                 ls["fontFamily"] if isinstance(ls.get("fontFamily"), str) and ls.get("fontFamily") else police, gras=ls.get("bold") is True,
                 surlignage=ls.get("highlightColor"), rot=rot)   # P10-17 : surlignage des graduations ; P12-30 : orientation


_APPARENCE_LEGENDE = ("fontFamily", "fontSizePt", "bold", "italic", "underline", "color", "highlightColor")


def _txpr_legende(parent, st, fs, police):
    """P10-07 : texte natif de la légende (c:legend/c:txPr/a:p/a:pPr/a:defRPr). Sans apparence propre : exactement l'ancien rendu
    (fs x 0,9, couleur du texte, police du graphique). Avec : taille, gras, italique, souligné, couleur, surlignage, police.
    P12-18 : style.legendStyle.align ne s'écrit pas dans a:pPr. Cet attribut aligne le texte dans la boîte de chaque entrée,
    que PowerPoint dimensionne déjà sur le texte : il ne déplace pas la ligne de pastilles. Le cadre natif est décalé à la place."""
    ts = st.get("legendStyle") if isinstance(st.get("legendStyle"), dict) else {}
    if not any(ts.get(k) is not None for k in _APPARENCE_LEGENDE):
        return _txpr(parent, fs * 0.9, TEXTE, police)
    eq, _look, _ts = legende_style(st, fs)
    t = _e(parent, "c:txPr")
    _e(t, "a:bodyPr")
    _e(t, "a:lstStyle")
    p = _e(t, "a:p")
    _rpr_texte(_e(p, "a:pPr"), {"ts": ts, "taille": eq * 0.9}, police, TEXTE, False, tag="a:defRPr")
    _e(p, "a:endParaRPr", lang="fr-FR")
    return t


# -- P10-06 : titre et description (ports de chart-render.js › textSpec / placeText) ----------------------------------------
CT_FORMES = "application/vnd.openxmlformats-officedocument.drawingml.chartshapes+xml"
RT_FORMES = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/chartUserShapes"
NS_CDR = "http://schemas.openxmlformats.org/drawingml/2006/chartDrawing"
MARQUEUR_DESCRIPTION = "trame:chart-description:v1"
NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"


def _tronquer(valeur, n):
    s = "" if valeur is None else str(valeur)
    return s[:max(1, n - 1)] + "…" if len(s) > n else s


_EM_GROUPES = ((0.222, "ijl"), (0.278, " !,./:;I[]ft|"), (0.333, "()-`r{}"), (0.355, '"'), (0.25, "'"), (0.389, "*"), (0.5, "cksvxyzJ"),
               (0.556, "0123456789#$?_abdeghnopquL"), (0.584, "+<=>~"), (0.611, "FTZ"), (0.667, "ABEKPSVXY&"), (0.722, "CDHNRUw"),
               (0.778, "GOQ"), (0.833, "Mm"), (0.889, "%"), (0.944, "W"), (1.015, "@"))
_EM = {c: w for w, cs in _EM_GROUPES for c in cs}


def largeur_texte(valeur, taille, police=None, gras=False, italique=False):
    """P10-06 D5 — port de chart-render.js › modelWidth : largeur par caractère (métriques Arial, gras +8 %, monospace 0,6 em,
    Verdana / Comic Sans +17 %), volontairement prudente. Le navigateur mesure la police réelle (canvas) ; l'export ne peut que modéliser."""
    fam = police or ""
    mono = bool(re.search(r"courier|consolas|lucida console|monospace|\bmono\b", fam, re.I))
    k = (1.08 if gras else 1.0) * (1.17 if re.search(r"verdana|comic sans", fam, re.I) else 1.0)
    total = 0.0
    for ch in str(valeur):
        if mono:
            total += 0.6
            continue
        base = unicodedata.normalize("NFD", ch)[:1]
        em = _EM.get(base)
        total += em if em is not None else (1.0 if ord(base or " ") >= 0x2E80 else 0.6)
    return total * taille * k


def ajuste_ligne(valeur, taille, largeur, look, mesure=None):
    """Port de fitLine : la ligne entière si elle tient, sinon le plus long début + « … » ; '' si même « … » ne tient pas."""
    s = str(valeur)
    mesure = mesure or (lambda texte: largeur_texte(texte, taille, *look))
    if mesure(s) <= largeur:
        return s
    for n in range(len(s) - 1, 0, -1):
        t = s[:n].rstrip() + "…"
        if mesure(t) <= largeur:
            return t
    return "…" if mesure("…") <= largeur else ""


def coupe_lignes(valeur, taille, largeur, max_lignes, look=(None, False, False)):
    """Port exact de chart-render.js › wrapLines : mots, largeur modélisée, mot trop long coupé entre deux caractères, au plus
    max_lignes (la dernière se termine par « … »), aucune ligne plus large que `largeur`. look = (police, gras, italique)."""
    large = lambda t: largeur_texte(t, taille, *look) > largeur
    sortie = []
    for par in str(valeur).split("\n"):
        ligne = ""
        for w in re.split(r"\s+", par):
            if large(w):
                if ligne:
                    sortie.append(ligne)
                    ligne = ""
                morceau = ""
                for ch in w:
                    if morceau and large(morceau + ch):
                        sortie.append(morceau)
                        morceau = ch
                    else:
                        morceau += ch
                w = morceau
            t = ligne + " " + w if ligne else w
            if ligne and large(t):
                sortie.append(ligne)
                ligne = w
            else:
                ligne = t
        sortie.append(ligne)
    if len(sortie) > max_lignes:
        sortie = sortie[:max_lignes]
        sortie[max_lignes - 1] = ajuste_ligne(sortie[max_lignes - 1] + "…", taille, largeur, look)
    return [ajuste_ligne(l, taille, largeur, look) if large(l) else l for l in sortie]


def specification_texte(st, genre, fs):
    """Port de textSpec : style, texte, position d'un composant « title » | « description » ; None : non affiché."""
    d = st.get("description") if isinstance(st.get("description"), dict) else None
    titre = genre == "title"
    valeur = (st.get("title") if st.get("showTitle") is not False else None) if titre else (d.get("text") if d and d.get("show") is not False else None)
    if not valeur:
        return None
    ts = (st.get("titleStyle") if titre else d.get("style")) or {}
    return {"genre": genre, "valeur": str(valeur), "ts": ts, "taille": ts.get("fontSizePt") or (fs * 1.25 if titre else fs * 0.9),
            "position": (st.get("titlePosition") if titre else d.get("position")) or "top", "align": ts.get("align") or "left"}


def reserver_textes(st, W, H, box, fs=None, police_titre=None):
    """Port de placeTexts (D5 : largeurs modélisées, blocs bornés au graphique) : réserve la place du titre puis de la description
    (box modifiée) et renvoie, par composant, {rect (x, y, w, h en pt), lignes, spec}. Position manuelle : style.layout.title {x, y},
    style.layout.description {x, y, w, h (non utilisée : hauteur automatique)}. Une ligne plus haute que le graphique : composant omis."""
    fs = fs or st.get("fontSizePt") or 11
    lay, sortie, niveau = disposition_manuelle(st), {}, st.get("_niveauTextes") or 0
    for genre in ("title", "description"):
        sp = specification_texte(st, genre, fs)
        if sp is None:
            continue
        if not lay.get(genre) and ((genre == "description" and niveau >= 2) or (genre == "title" and niveau >= 3)):
            continue   # D7-B : repli décidé sur la géométrie finale (cf. niveau_repli) ; modèle inchangé, composant non écrit
        taille, pos, titre = sp["taille"], sp["position"], genre == "title"
        dispo = box["right"] - box["left"]
        if taille * 1.3 > H or dispo < 4:
            continue
        ts = sp["ts"]
        look = (ts.get("fontFamily"), bool(ts.get("bold")) if ts.get("bold") is not None else titre, bool(ts.get("italic")))
        f = _police_pillow(ts.get("fontFamily") or police_titre, look[1], look[2]) if titre and police_titre else None
        mesure = (lambda ligne: f.getlength(ligne) * taille / 100) if f else (lambda ligne: largeur_texte(ligne, taille, *look))
        horiz = pos in ("top", "bottom")
        source = sp["valeur"].replace("\r\n", "\n").replace("\r", "\n").split("\n")
        plus_large = max(source, key=mesure)
        # D7 — les données sont prioritaires : budget 40 % de la hauteur (Haut/Bas) et 35 % de la largeur (Gauche/Droite) ; au-delà moins de
        # lignes, puis composant omis (modèle inchangé). Port exact de chart-render.js › placeText.
        m = lay.get(genre)
        ecart = max(4, fs * 0.5)
        rest_v = max(0.0, 0.4 * H - box.get("_vu", 0.0))
        rest_h = max(0.0, 0.35 * W - box.get("_hu", 0.0))
        bw = dispo if horiz else min(max(mesure(plus_large) + 8, 40), dispo * 0.35)
        place = box["bottom"] - box["top"]
        marge = max(0.0, min(place - 0.25 * H, rest_v)) if horiz else place
        max_l = min(6, int((marge - taille * 0.3) // (taille * 1.3)))
        if not m and (max_l < 1 if horiz else (max_l < 1 or rest_h - ecart < 40)):
            continue
        if not horiz and not m:
            bw = min(bw, max(40, rest_h - ecart))
        max_l = max(1, max_l)
        if not titre and not m and niveau >= 1:
            max_l = 1
        lignes = ([ajuste_ligne(l, taille, bw, look, mesure) for l in source[:max_l]] if titre
                  else coupe_lignes(sp["valeur"], taille, bw, max_l, look))
        h = min(taille * 1.3 * len(lignes) + taille * 0.3, H)
        x0 = box["right"] - bw if pos == "right" else box["left"]
        y0 = box["bottom"] - h if pos == "bottom" else box["top"]
        res_v = min(h, rest_v) if horiz else 0.0
        res_h = 0.0 if horiz else min(bw + ecart, rest_h)
        if pos == "top":
            box["top"] += res_v
        elif pos == "bottom":
            box["bottom"] -= res_v
        elif pos == "left":
            box["left"] += res_h
        else:
            box["right"] -= res_h
        box["_vu"] = box.get("_vu", 0.0) + res_v
        box["_hu"] = box.get("_hu", 0.0) + res_h
        X, Y, BW = x0, y0, bw
        if m and titre:
            max_manuel = max(1, min(6, int((H - taille * 0.3) // (taille * 1.3))))
            source = source[:max_manuel]
            plus_large = max(source, key=mesure)
            tbw, tbh = boite_titre(ajuste_ligne(plus_large, taille, bw, look, mesure), taille, False, W, H, look, mesure)
            tbh = min(H, tbh + (len(source) - 1) * taille * 1.3)
            X, Y = _borne(m["x"] * W, 0, W - tbw), _borne(m["y"] * H, 0, H - tbh)
            lignes = [ajuste_ligne(l, taille, W - X, look, mesure) for l in source]
            BW = boite_titre(max(lignes, key=mesure), taille, False, W, H, look, mesure)[0]
            h = min(taille * 1.3 * len(lignes) + taille * 0.3, H)
        elif m:   # D3 : largeur manuelle → lignes → hauteur effective → position bornée (hauteur enregistrée non utilisée)
            BW = _borne(m["w"] * W, 10, W)
            lignes = coupe_lignes(sp["valeur"], taille, BW, max(1, min(6, int((H - taille * 0.3) // (taille * 1.3)))), look)
            h = min(taille * 1.3 * len(lignes) + taille * 0.3, H)
            X, Y = _borne(m["x"] * W, 0, W - BW), _borne(m["y"] * H, 0, max(0, H - h))
        Y, X = _borne(Y, 0, max(0, H - h)), _borne(X, 0, max(0, W - BW))
        sortie[genre] = {"rect": (X, Y, BW, h), "lignes": lignes, "spec": sp}
        if titre:
            largeur = max(map(mesure, lignes))
            align = {"left": 0, "center": 0.5, "right": 1}[sp["align"]]
            sortie[genre]["x_texte"] = X + max(0, BW - largeur) * align
    return sortie


def marges_effectives(st, W, H):
    """P10-10 : marges intérieures (style.chartMargins) EFFECTIVES, mêmes règles que chart-render.js (marginBox) : pt de 0 à 60 ; le contenu garde au
    moins 30 % de la largeur et de la hauteur (réduction proportionnelle, valeurs enregistrées intactes). None = disposition automatique historique.
    Retourne {top, right, bottom, left, reduit}."""
    m = st.get("chartMargins")
    if not isinstance(m, dict) or not (_n(W) and _n(H) and W > 0 and H > 0):
        return None
    s = {}
    for k in ("top", "right", "bottom", "left"):
        if not _n(m.get(k)) or m[k] < 0:
            return None
        s[k] = min(60.0, float(m[k]))
    reduit = False
    fx, fy = min(1.0, 0.7 * W / max(1e-9, s["left"] + s["right"])), min(1.0, 0.7 * H / max(1e-9, s["top"] + s["bottom"]))
    if fx < 1:
        s["left"] *= fx
        s["right"] *= fx
        reduit = True
    if fy < 1:
        s["top"] *= fy
        s["bottom"] *= fy
        reduit = True
    s["reduit"] = reduit
    return s


def _boite_initiale(st, W, H, pad):
    mg = marges_effectives(st, W, H)
    if mg:
        return {"top": mg["top"], "bottom": H - mg["bottom"], "left": mg["left"], "right": W - mg["right"]}
    return {"top": pad, "bottom": H - pad, "left": pad, "right": W - pad}


def conflits_marges(st, W, H):
    """P10-10 D2 : composants positionnés MANUELLEMENT (zone de tracé, légende, description : rectangles ; titre, titres d'axes : coin) qui sortent
    de la zone de contenu délimitée par les marges demandées (tolérance 0,5 pt). Positions et propriétés enregistrées jamais modifiées."""
    mg = marges_effectives(st, W, H)
    if not mg:
        return []
    tol, out = 0.5, []
    fs = st.get("fontSizePt") or 11
    pad = max(4, fs * 0.5)
    rects = {k: v["rect"] for k, v in reserver_textes(st, W, H, {"top": pad, "bottom": H - pad, "left": pad, "right": W - pad}, fs).items()}   # D2-B : titre, description
    for cle, b in disposition_manuelle(st).items():
        x, y = b["x"] * W, b["y"] * H
        w, h = (b["w"] * W, b["h"] * H) if "w" in b else (0.0, 0.0)
        if cle in rects:   # rectangle EFFECTIF (texte mesuré, ligne(s) réelle(s)), pas seulement le coin
            x, y, w, h = rects[cle]
        elif cle in ("axisTitleX", "axisTitleY"):   # titre d'axe manuel : boîte mesurée (comme chart-render.js › axisTitle)
            ax = st.get("axisX" if cle == "axisTitleX" else "axisY") or {}
            if ax.get("title"):
                tfs = taille_titre_axe(ax, fs)   # P10-17
                bw, bh = boite_titre(str(ax["title"]), tfs, cle == "axisTitleY", W, H, _look_titre_axe(ax))
                x, y = _borne(x, 0, W - bw), _borne(y, 0, H - bh)
                w, h = bw, bh
        if x < mg["left"] - tol or y < mg["top"] - tol or x + w > W - mg["right"] + tol or y + h > H - mg["bottom"] + tol:
            out.append(cle)
    return out


def _largeur_graduations(st, ct, contenu, f):
    """P10-10 D4 : largeur (pt) du plus long libellé de graduation de l'axe des valeurs, comme chart-render.js (computeScale, formatNumber, textWidth =
    0,54 × taille × nombre de caractères). None si non estimable (axe secondaire, empilement) : l'estimation prudente historique reste utilisée."""
    ss = st.get("seriesStyles") or {}
    if st.get("axisY2") or empilement(contenu, st) or any((x or {}).get("axis") == "secondary" for x in ss.values()):
        return None
    vals, zero = [], False
    for s in contenu.get("series") or []:
        if ((ss.get(s.get("seriesKey")) or {}).get("chartType") or ct) != "line":
            zero = True
        vals += [p["y"] for p in s.get("cachedPoints") or [] if _n(p.get("y"))]
    if not vals:
        vals = [0]
    ay = st.get("axisY") or {}
    bas, haut, pas = echelle(vals, zero, ay.get("min"), ay.get("max"))
    if not pas or pas <= 0:
        return None
    fmt, n, labels = format_axe(ay.get("format")), 0, []
    while bas + n * pas <= haut + pas * 1e-9 and n < 200:
        labels.append(F.format_nombre(bas + n * pas, fmt))
        n += 1
    return max(len(l) for l in labels) * f * 0.54


def _boite_textes_legende(st, ct, noms, W, H, niveau):
    """Boîte restante (pt) après marges, titre, description et légende : point de départ des axes (chart-render.js)."""
    fs = st.get("fontSizePt") or 11
    pad = max(4, fs * 0.5)
    box = _boite_initiale(st, W, H, pad)   # P10-10 : marges intérieures demandées, sinon marge historique
    reserver_textes(dict(st, _niveauTextes=niveau), W, H, box, fs)
    if st.get("showLegend") and noms:
        lfs, pos = legende_style(st, fs)[0] * 0.9, st.get("legendPosition") or "bottom"
        sw = lfs * 0.9
        if pos in ("top", "bottom"):
            maxw, rangs, rw = box["right"] - box["left"], 1, 0.0
            for n in noms:
                w = sw + 4 + largeur_texte(str(n), lfs) + 12
                if rw + w > maxw and rw:
                    rangs, rw = rangs + 1, 0.0
                rw += w
            bloc = rangs * lfs * 1.5
            box["top" if pos == "top" else "bottom"] += (bloc + lfs * 0.4) if pos == "top" else -(bloc + lfs * 0.2)
        else:
            col = min((box["right"] - box["left"]) * 0.35, max(largeur_texte(str(n), lfs) for n in noms) + sw * 1.4 + 8)
            box["left" if pos == "left" else "right"] += (col + pad) if pos == "left" else -(col + pad)
    return box


def _zone_estimee(st, ct, noms, contenu, W, H, niveau, rect=False):
    """D7-B : estimation (pt) de la zone de tracé FINALE pour un niveau de repli : textes, légende, axes, titres d'axes et marges, avec les
    mêmes formules que chart-render.js (largeurs de graduations estimées : PowerPoint dispose lui-même les axes)."""
    fs = st.get("fontSizePt") or 11
    box = _boite_textes_legende(st, ct, noms, W, H, niveau)
    L, R, T, B = box["left"], box["right"], box["top"], box["bottom"]
    if ct in ("pie", "doughnut"):
        return max(0.0, min(R - L, B - T)), max(0.0, min(R - L, B - T))
    ax, ay = st.get("axisX") or {}, st.get("axisY") or {}
    f = fs * 0.85
    tg = taille_titre_axe(ax, fs) * 1.4 if ax.get("show") is not False and ax.get("title") else 0   # P10-17 : taille propre de chaque titre d'axe
    tb = taille_titre_axe(ay, fs) * 1.4 if ay.get("show") is not False and ay.get("title") else 0
    if ct == "bar" and rect:   # P10-10 D4-C : rectangle INTÉRIEUR des barres horizontales — mêmes formules que chart-render.js › drawBars (libellés de catégories
        # formatés, textWidth = 0,54 × taille ; catégories à gauche bornées à 35 %, valeurs en bas, titres d'axes verticaux / horizontaux)
        vus = []
        for sr in (contenu or {}).get("series") or []:
            for p in sr.get("cachedPoints") or []:
                if p.get("x") not in vus:
                    vus.append(p.get("x"))
        libelles = [libelle_categorie(c, (contenu or {}).get("xKind"), ax) for c in vus]
        cw = 0 if ax.get("show") is False else min((R - L) * 0.35, max([len(str(s)) * f * 0.54 for s in libelles] or [0]) + f * 0.8)
        return L + tg + cw, T + f * 0.3, R - f, B - tb - (0 if ay.get("show") is False else f * 1.7)
    if ct == "bar":   # catégories à gauche (largeur bornée à 35 %), valeurs en bas
        cats = [str(p.get("x")) for sr in (contenu or {}).get("series") or [] for p in sr.get("cachedPoints") or []]
        cw = 0 if ax.get("show") is False else min((R - L) * 0.35, max([largeur_texte(c, f) for c in cats] or [0]) + f * 0.8)
        return max(0.0, R - f - L - tg - cw), max(0.0, B - T - f * 0.3 - tb - (0 if ay.get("show") is False else f * 1.7))
    yw = 0 if ay.get("show") is False else largeur_texte("00 000", f) + f * 0.6
    if rect and ay.get("show") is not False:   # D4 : largeur RÉELLE des graduations (mêmes échelle et libellés que le rendu : textWidth = 0,54 × taille)
        lg = _largeur_graduations(st, ct, contenu, f)
        yw = f * 0.6 + lg if lg is not None else yw
    xh = 0 if ax.get("show") is False else f * 1.7
    if rect:   # P10-10 D4 : rectangle (pt) de la zone de tracé INTÉRIEURE — mêmes formules que chart-render.js (drawCategories)
        return L + tb + yw, T + f * 0.4, R, B - tg - xh
    return max(0.0, R - L - tb - yw - 0.0), max(0.0, B - T - f * 0.4 - tg - xh)


def etiquettes_masquees(st, contenu, W, H):
    """P10-08 D3 : même règle que chart-render.js protectLabels — étiquettes masquées temporairement quand une ligne d'étiquette (1,2 × taille)
    dépasse 40 % de la hauteur de la zone de tracé estimée (secteurs : du diamètre) ou qu'elles couvrent plus de 45 % de cette zone (largeurs
    estimées par largeur_texte, parité P10-07 D2). Estimation géométrique : PowerPoint dispose lui-même ses étiquettes. Modèle jamais modifié."""
    ct = contenu.get("chartType")
    defaut = (st.get("fontSizePt") or 11) * 0.85 * 0.95
    textes, noms = [], []
    if ct in ("pie", "doughnut"):
        dl = etiquettes(st)
        parts = [p for p in contenu.get("slices") or [] if _n(p.get("value")) and p["value"] > 0]
        noms = [p.get("label") or "" for p in contenu.get("slices") or []]
        total = sum(p["value"] for p in parts) or 1
        fmt = format_etiquette(dl.get("format"), None)
        for p in parts if dl["show"] else []:
            pct = F.format_nombre(p["value"] / total * 100, {"kind": "percent", "decimals": fmt["decimals"] if fmt["kind"] == "percent" else 0})
            t = {"category": p.get("label") or "", "percent": pct, "categoryPercent": f"{p.get('label') or ''} {pct}"}.get(dl["content"], F.format_nombre(p["value"], fmt))
            textes.append((t[:28], dl["fontSizePt"] or defaut))
    else:
        axe = (st.get("axisY") or {}).get("format")
        for s in contenu.get("series") or []:
            noms.append(s.get("label") or "")
            dl = etiquettes(st, s.get("seriesKey"))
            if not dl["show"]:
                continue
            pts = [p for p in s.get("cachedPoints") or [] if _n(p.get("y"))]
            fmt = format_etiquette(dl.get("format"), axe)
            for p in pts[-1:] if dl["lastPointOnly"] else pts:
                textes.append((str(p.get("x")) if dl["content"] == "category" else F.format_nombre(p["y"], fmt), dl["fontSizePt"] or defaut))
    if not textes:
        return False
    pw, ph = _zone_estimee(st, ct, noms, contenu, W, H, st.get("_niveauTextes") or 0)
    pw, ph = max(1.0, pw), max(1.0, ph)
    ligne = max(t[1] * 1.2 for t in textes)
    aire = sum(largeur_texte(t, f) * f * 1.2 for t, f in textes)
    return ligne > 0.4 * ph or aire > 0.45 * pw * ph


def niveau_repli(st, contenu, W, H):
    """D7-B : plus petit niveau de repli (0 : rien ; 1 : description à 1 ligne ; 2 : description omise ; 3 : titre omis aussi) pour lequel la
    zone de tracé finale fait au moins 20 % de la largeur ET de la hauteur ; à défaut, celui de la plus grande zone. Borné à 4 essais ;
    composants et Plot Area manuels jamais touchés. Mêmes règles que chart-render.js › render."""
    lay = disposition_manuelle(st)
    ct = (contenu or {}).get("chartType")
    if lay.get("plot") or not (specification_texte(st, "title", 11) and not lay.get("title") or specification_texte(st, "description", 11) and not lay.get("description")):
        return 0
    if ct in ("pie", "doughnut"):
        noms = [p.get("label") or f"Part {i + 1}" for i, p in enumerate((contenu or {}).get("slices") or [])]
    else:
        noms = [s.get("label") or s.get("seriesKey") or "" for s in (contenu or {}).get("series") or [] if isinstance(s.get("cachedPoints"), list)]
    meilleur, aire_max = 0, -1.0
    for niv in range(4):
        w, h = _zone_estimee(st, ct, noms, contenu, W, H, niv)
        if w >= 0.2 * W and h >= 0.2 * H:
            return niv
        if w * h > aire_max + 1e-9:
            meilleur, aire_max = niv, w * h
    return meilleur


def _rpr_texte(parent, sp, police, couleur_defaut, gras_defaut, tag="a:rPr"):
    """a:rPr d'un texte de composant : taille, gras, italique, souligné, couleur, surlignage, police (ordre du schéma)."""
    ts = sp["ts"]
    gras = ts.get("bold") if ts.get("bold") is not None else gras_defaut
    att = {"lang": "fr-FR", "sz": int(round(sp["taille"] * 100)), "b": int(bool(gras)), "i": int(bool(ts.get("italic"))), "u": "sng" if ts.get("underline") else "none"}
    rp = _e(parent, tag, **att)
    _remplir(rp, ts.get("color") or couleur_defaut)
    if ts.get("highlightColor"):
        _e(_e(rp, "a:highlight"), "a:srgbClr", val=str(ts["highlightColor"]).lstrip("#").upper())   # a:highlight porte directement la couleur (pas de solidFill : schéma CT_Color)
    for tg in ("a:latin", "a:ea", "a:cs"):
        _e(rp, tg, typeface=ts.get("fontFamily") or police)
    return rp


_ALGN = {"left": "l", "center": "ctr", "right": "r"}


def _description_native(g, rect, sp, police, W, H):
    """P10-06 : la description est une zone de texte NATIVE du graphique (c:userShapes → ppt/drawings/drawingN.xml, cdr:relSizeAnchor),
    attachée au graphique (déplacement, redimensionnement, duplication, données) — jamais une forme de la slide. POC PowerPoint réel
    du 18/11 : ouverture sans erreur, texte éditable, position libre, duplication, sauvegarde/réouverture."""
    cs = g._chartSpace
    for n in cs.findall(qn("c:userShapes")):
        cs.remove(n)
    x, y, w, h = rect
    ancre = etree.Element(f"{{{NS_CDR}}}relSizeAnchor")
    for nom, (ax, ay) in (("from", (x / W, y / H)), ("to", ((x + w) / W, (y + h) / H))):
        n = etree.SubElement(ancre, f"{{{NS_CDR}}}{nom}")
        etree.SubElement(n, f"{{{NS_CDR}}}x").text = repr(round(_borne(ax, 0, 1), 5))
        etree.SubElement(n, f"{{{NS_CDR}}}y").text = repr(round(_borne(ay, 0, 1), 5))
    sh = etree.SubElement(ancre, f"{{{NS_CDR}}}sp", macro="", textlink="")
    nv = etree.SubElement(sh, f"{{{NS_CDR}}}nvSpPr")
    # Marqueur stable (P10-06 D4) : le texte de remplacement (descr) identifie sans ambiguïté la description écrite par TRAME ;
    # une autre zone de texte du graphique (annotation PowerPoint) ne porte pas ce marqueur et n'est jamais confondue avec elle.
    etree.SubElement(nv, f"{{{NS_CDR}}}cNvPr", id="2", name="Description du graphique", descr=MARQUEUR_DESCRIPTION)
    etree.SubElement(nv, f"{{{NS_CDR}}}cNvSpPr", txBox="1")
    sppr = etree.SubElement(sh, f"{{{NS_CDR}}}spPr")
    xf = etree.SubElement(sppr, f"{{{NS_A}}}xfrm")
    etree.SubElement(xf, f"{{{NS_A}}}off", x="0", y="0")
    etree.SubElement(xf, f"{{{NS_A}}}ext", cx="0", cy="0")
    geo = etree.SubElement(sppr, f"{{{NS_A}}}prstGeom", prst="rect")
    etree.SubElement(geo, f"{{{NS_A}}}avLst")
    etree.SubElement(sppr, f"{{{NS_A}}}noFill")
    tx = etree.SubElement(sh, f"{{{NS_CDR}}}txBody")
    etree.SubElement(tx, f"{{{NS_A}}}bodyPr", vertOverflow="clip", wrap="square", lIns="0", tIns="0", rIns="0", bIns="0", rtlCol="0", anchor="t")
    etree.SubElement(tx, f"{{{NS_A}}}lstStyle")
    for ligne in sp["valeur"].split("\n"):
        pa = etree.SubElement(tx, f"{{{NS_A}}}p")
        etree.SubElement(pa, f"{{{NS_A}}}pPr", algn=_ALGN.get(sp["align"], "l"))
        rr = etree.SubElement(pa, f"{{{NS_A}}}r")
        _rpr_texte(rr, sp, police, TEXTE, False)
        etree.SubElement(rr, f"{{{NS_A}}}t").text = ligne
    racine = etree.Element("{http://schemas.openxmlformats.org/drawingml/2006/chart}userShapes", nsmap={"c": "http://schemas.openxmlformats.org/drawingml/2006/chart"})
    racine.append(ancre)
    octets = etree.tostring(racine, xml_declaration=True, encoding="UTF-8", standalone=True)
    partie = g.part
    paquet = partie.package
    n = 1 + sum(1 for q in paquet.iter_parts() if str(q.partname).startswith("/ppt/drawings/drawing"))
    nouveau = Part(PackURI(f"/ppt/drawings/drawing{n}.xml"), CT_FORMES, paquet, octets)
    rid = partie.relate_to(nouveau, RT_FORMES)
    us = etree.Element(qn("c:userShapes"))
    us.set(qn("r:id"), rid)
    ext = cs.find(qn("c:externalData"))
    (ext.addnext(us) if ext is not None else cs.append(us))   # ordre du schéma : après c:externalData


def _titre(parent, texte, taille, couleur, police, gras=True, rot=None, x=None, y=None, sp=None, largeur=None):
    t = _e(parent, "c:title")
    tx = _e(_e(t, "c:tx"), "c:rich")
    bp = _e(tx, "a:bodyPr")
    if rot is not None:
        bp.set("rot", str(rot))
        bp.set("vert", "horz")
    _e(tx, "a:lstStyle")
    lignes = texte.replace("\r\n", "\n").replace("\r", "\n").split("\n") if largeur is not None else [texte]
    for ligne in lignes:
        p = _e(tx, "a:p")
        ppr = _e(p, "a:pPr")
        if sp is not None and sp["ts"].get("align"):
            ppr.set("algn", _ALGN[sp["ts"]["align"]])
        _e(ppr, "a:defRPr", sz=int(round(taille * 100)), b=int(gras))
        r = _e(p, "a:r")
        if sp is not None and sp["ts"]:
            _rpr_texte(r, sp, police, couleur, gras)
        else:
            rp = _e(r, "a:rPr", lang="fr-FR", sz=int(round(taille * 100)), b=int(gras))
            _remplir(rp, couleur)
            for tg in ("a:latin", "a:ea", "a:cs"):
                _e(rp, tg, typeface=police)
        etree.SubElement(r, qn("a:t")).text = ligne
    if x is not None:
        ml = _e(_e(t, "c:layout"), "c:manualLayout")
        _e(ml, "c:xMode", "edge"), _e(ml, "c:yMode", "edge")
        if largeur is not None:
            _e(ml, "c:wMode", "factor")
        _e(ml, "c:x", round(x, 5)), _e(ml, "c:y", round(y, 5))
        if largeur is not None:
            _e(ml, "c:w", round(largeur, 5))
    _e(t, "c:overlay", 0)
    sp = _e(t, "c:spPr")
    _e(sp, "a:noFill")
    _ligne(sp)
    return t


def _dlbls(parent, dl, fmt_excel, taille, couleur, police, position, n_points, dernier, contenu_cat=False, pourcent=False,
           separateur=None, rang_masque=None):
    d = _e(parent, "c:dLbls")
    caches = set()
    if rang_masque is not None:
        caches.add(rang_masque)
    if dl["lastPointOnly"]:
        caches |= {i for i in range(n_points) if i != dernier}
    for i in sorted(caches):
        x = _e(d, "c:dLbl")
        _e(x, "c:idx", i), _e(x, "c:delete", 1)
    _e(d, "c:numFmt", formatCode=fmt_excel, sourceLinked=0)
    sp = _e(d, "c:spPr")
    _e(sp, "a:noFill")
    _ligne(sp)
    _txpr(d, taille, couleur, police, surlignage=dl.get("highlightColor"))   # P10-17 : surlignage des étiquettes
    if position:
        _e(d, "c:dLblPos", position)
    _e(d, "c:showLegendKey", 0)
    _e(d, "c:showVal", 0 if (contenu_cat or pourcent) and not separateur else (1 if not contenu_cat and not pourcent else 0))
    _e(d, "c:showCatName", 1 if contenu_cat else 0)
    _e(d, "c:showSerName", 0)
    _e(d, "c:showPercent", 1 if pourcent else 0)
    _e(d, "c:showBubbleSize", 0)
    if separateur:
        etree.SubElement(d, qn("c:separator")).text = separateur
    return d


GRILLE_OPACITE = {"full": 1.0, "medium": 0.65, "light": 0.35}
GRILLE_TIRETS = {"dash": "dash", "dot": "sysDot"}   # mêmes proportions que le rendu (4:3 et 1:1), relues par PowerPoint (DashStyle 4 et 11)


def grille_cfg(st, role):
    """P10-13 : réglages du quadrillage d'un axe (parité chart-render.js › gridCfg). role « value » : affichage = style.showGridlines
    (historique, défaut oui) ; « category » (abscisses) : gridlines.category.show (défaut non). Défauts = rendu historique exact."""
    tout = st.get("gridlines") if isinstance(st.get("gridlines"), dict) else {}
    g = tout.get(role) if isinstance(tout.get(role), dict) else {}
    w, n = g.get("widthPt"), g.get("every")
    return {"show": st.get("showGridlines") is not False if role == "value" else g.get("show") is True,
            "minor": g.get("minor") is True,
            "color": g["color"] if isinstance(g.get("color"), str) else None,
            "widthPt": float(w) if _n(w) and w > 0 else 0.75,
            "dash": g.get("dash") if g.get("dash") in GRILLE_TIRETS else "solid",
            "intensity": g.get("intensity") if g.get("intensity") in GRILLE_OPACITE else "full",
            "every": int(n) if _n(n) and n >= 1 else 1}


def _trait_grille(a, tag, cfg):
    """c:majorGridlines / c:minorGridlines natif : couleur, épaisseur, transparence (a:alpha) et tirets (a:prstDash). Défauts : XML historique."""
    gl = _e(a, tag)
    ln = _ligne(_e(gl, "c:spPr"), cfg["color"] or GRILLE, cfg["widthPt"])
    if GRILLE_OPACITE[cfg["intensity"]] < 1:
        _e(ln.find(qn("a:solidFill")).find(qn("a:srgbClr")), "a:alpha", int(round(GRILLE_OPACITE[cfg["intensity"]] * 100000)))
    if cfg["dash"] in GRILLE_TIRETS:
        _e(ln, "a:prstDash", GRILLE_TIRETS[cfg["dash"]])
    return gl


def pas_grille_mineure(ax, ech, mineur):
    """P10-13 (parité chart-render.js › valueGridMinor) : intervalle des lignes intermédiaires d'un axe de valeurs, seulement si PowerPoint les
    place comme TRAME — intervalle secondaire personnalisé valide, ou intervalle principal fixé par l'utilisateur ; sinon None (non écrites).
    Réutilise l'intervalle secondaire de l'axe (P10-12, repli D3-D compris), sinon la moitié de l'intervalle principal."""
    t = ax.get("ticks") if isinstance(ax.get("ticks"), dict) else {}
    mode = t.get("minorMode") or ("custom" if pas_valide(t.get("minorStep"), ech[0], ech[1]) else "none")
    perso = mode == "custom" and pas_valide(t.get("minorStep"), ech[0], ech[1]) is not None
    if not perso and pas_valide(pas_y(ax), ech[0], ech[1]) is None:
        return None
    if _n(mineur) and not isinstance(mineur, bool):
        return mineur
    return pas_mineur_repli(ech)


def _axe_cat(pa, ident, croise, pos, supprime, orientation, txt, ligne_axe, saut=None, titre=None, inverse_valeur=False, fmt="General", grille=None):
    a = _e(pa, "c:catAx")
    _e(a, "c:axId", ident)
    _e(_e(a, "c:scaling"), "c:orientation", orientation)
    _e(a, "c:delete", int(supprime))
    _e(a, "c:axPos", pos)
    if grille and grille["show"]:   # P10-13 : lignes aux limites de bandes toutes les N catégories (c:tickMarkSkip) ; intermédiaires au centre
        _trait_grille(a, "c:majorGridlines", grille)        # de la catégorie médiane : N impair seulement (mesuré : aucune pour N pair)
        if grille["minor"] and (grille["every"] or 1) % 2 == 1:
            _trait_grille(a, "c:minorGridlines", grille)
    if titre is not None:
        a.append(titre)
    _e(a, "c:numFmt", formatCode=fmt, sourceLinked=0)
    _e(a, "c:majorTickMark", "none"), _e(a, "c:minorTickMark", "none"), _e(a, "c:tickLblPos", "low")
    sp = _e(a, "c:spPr")
    _e(sp, "a:noFill")
    _ligne_axe_sp(sp, ligne_axe)
    a.append(txt)
    _e(a, "c:crossAx", croise), _e(a, "c:crosses", "autoZero")
    _e(a, "c:auto", 1), _e(a, "c:lblAlgn", "ctr"), _e(a, "c:lblOffset", 100)
    libelles = saut if saut and saut > 1 else None
    # P10-13 : quadrillage affiché → intervalle des MARQUES (invisibles : c:majorTickMark « none ») = espacement du quadrillage ; les
    # libellés (c:tickLblSkip) ne changent pas. Quadrillage masqué : XML historique (marques = libellés).
    marques = grille["every"] if grille and grille["show"] and grille["every"] else libelles
    if libelles:
        _e(a, "c:tickLblSkip", libelles)
    if marques and (marques > 1 or libelles):
        _e(a, "c:tickMarkSkip", marques)
    _e(a, "c:noMultiLvlLbl", 0)
    return a


FORMATS_DATE_AXE = {"day": "dd/mm/yyyy", "monthYear": "mmm yy", "full": "mmmm yyyy", "year": "yyyy"}
_MOIS_LONGS = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")
UNITES_TEMPS = {"days": "days", "months": "months", "years": "years"}


def _jour_iso(v):
    """Date ISO AAAA-MM-JJ valide -> datetime.date, sinon None (jamais déduite d'un texte d'une autre forme)."""
    import re
    from datetime import date
    if not (isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v)):
        return None
    try:
        return date.fromisoformat(v)
    except ValueError:
        return None


def _serie_excel(d) -> int:
    """Numéro de série Excel (jours depuis le 30/12/1899) : indépendant des fuseaux."""
    from datetime import date
    return (d - date(1899, 12, 30)).days


# V232 : PowerPoint pose chaque point sur le mois ou l'année civile, pas sur le nombre de jours.
# Une unité n'est fidèle que si chaque date tombe sur l'anniversaire calendaire de la précédente
# (même quantième, borné à la fin du mois, après un nombre entier de mois ou d'années), à 5 jours près.
# 5 jours = plus grand écart mesuré, de 2000 à 2039, entre cet anniversaire et la fin de mois ouvrée suivante
# (26/02/2010 → 31/03/2010, anniversaire le 26/03). Cela couvre les mois de 28 à 31 jours (28/02 → 31/03 = 3 jours),
# le 29 février (1 jour) et les fins de mois ouvrées du jeu de tests (2 jours). Au-delà, l'unité est le jour.
_ECART_CALENDRIER = 5


def _anniversaire(jour, n, annuel):
    """Date située `n` mois ou `n` années après `jour`, quantième conservé et borné à la fin du mois."""
    if annuel:
        annee, mois = jour.year + n, jour.month
    else:
        annee = jour.year + (jour.month - 1 + n) // 12
        mois = (jour.month - 1 + n) % 12 + 1
    return jour.replace(year=annee, month=mois, day=min(jour.day, calendar.monthrange(annee, mois)[1]))


def unite_base(abscisses, axe_x):
    """P11-30 : unité de base (c:baseTimeUnit) d'un axe de dates portant des COLONNES. PowerPoint donne à chaque colonne la largeur
    d'une unité de base : en jours, des observations mensuelles deviennent des colonnes d'un jour sur un axe de 60 jours (défaut
    N°27). TRAME les dessine à 72 % du plus petit écart réel (chart-render.js › timeGroupW). Unité retenue : la plus grande
    (années, mois, jours) dans laquelle toutes les observations restent DISTINCTES, déduite des seules dates ; jamais plus grande
    qu'une unité de graduation choisie par l'utilisateur. Courbes et aires seules : « days » (P10-11 inchangé).
    V150 (D1) : « distinctes » ne suffit pas (31/12 et 01/01 sont dans deux années distinctes mais à un jour d'écart).
    V232 : un écart minimal (25 jours, 300 jours) ne suffit pas non plus. PowerPoint quantifie le mois ou l'année civile :
    01/01, 28/02 et 25/03 (58 j puis 25 j) étaient dessinés comme deux mois égaux. L'unité n'est retenue que si chaque
    observation successive tombe à au plus `_ECART_CALENDRIER` jours de l'anniversaire calendaire de la précédente
    (quantième conservé, borné à la fin du mois) après un nombre entier de mois, ou d'années. Une observation par mois
    ou par année est exigée par ce nombre entier (zéro = même mois ou même année). Le trimestriel reste en mois.
    Sinon jours : hebdomadaire, quantièmes irréguliers, dates dupliquées (`abscisses` doit alors contenir les répétitions),
    observation unique (aucune fréquence déductible : comportement P10-11)."""
    jours = [_jour_iso(c) for c in abscisses]
    rang = {"days": 0, "months": 1, "years": 2}

    def regulier(annuel):
        sj = sorted(jours)
        for a, b in zip(sj, sj[1:]):
            n = (b.year - a.year) if annuel else (b.year - a.year) * 12 + (b.month - a.month)
            if n < 1 or abs((b - _anniversaire(a, n, annuel)).days) > _ECART_CALENDRIER:
                return False
        return True

    unite = "days" if len(jours) < 2 or len(set(jours)) != len(jours) else "years" if regulier(True) else "months" if regulier(False) else "days"
    t = axe_x.get("ticks") if isinstance(axe_x.get("ticks"), dict) else {}
    for cle, pas in (("majorUnit", "majorStep"), ("minorUnit", "minorStep")):
        u = UNITES_TEMPS.get(t.get(cle)) if t.get(pas) else None
        if u and rang[u] < rang[unite]:
            unite = u
    return unite


def _axe_date(pa, ident, croise, supprime, txt, ligne_axe, axe_x, bornes, titre=None, grille=None, base="days"):
    """P10-11 : VRAI axe temporel natif (c:dateAx) : positions proportionnelles aux dates, format des libellés (numFmt),
    unité principale / secondaire (majorUnit + majorTimeUnit), limites manuelles (c:min / c:max). Ordre des éléments du schéma
    CT_DateAx. Jamais de fausse catégorie ni de texte superposé. P10-13 : quadrillage aux graduations de l'axe."""
    a = _e(pa, "c:dateAx")
    _e(a, "c:axId", ident)
    sc = _e(a, "c:scaling")
    _e(sc, "c:orientation", "minMax")
    if bornes[1] is not None:
        _e(sc, "c:max", _serie_excel(bornes[1]))
    if bornes[0] is not None:
        _e(sc, "c:min", _serie_excel(bornes[0]))
    _e(a, "c:delete", int(supprime))
    _e(a, "c:axPos", "b")
    _tk = axe_x.get("ticks") if isinstance(axe_x.get("ticks"), dict) else {}
    _mineur_date = bool(_tk.get("minorStep") and _tk.get("minorUnit") in UNITES_TEMPS)   # D11-C : marques visibles dès qu'un intervalle secondaire est écrit
    if grille and grille["show"]:   # P10-13 : intermédiaires seulement avec un intervalle secondaire écrit (sinon PowerPoint choisirait le sien)
        _trait_grille(a, "c:majorGridlines", grille)
        if False and grille["minor"] and _mineur_date:   # P10-13 (D2) : intermédiaires temporelles désactivées (équivalence TRAME / PowerPoint non garantie)
            _trait_grille(a, "c:minorGridlines", grille)
    if titre is not None:
        a.append(titre)
    _e(a, "c:numFmt", formatCode=FORMATS_DATE_AXE.get(axe_x.get("labelFormat"), FORMATS_DATE_AXE["monthYear"]), sourceLinked=0)
    _e(a, "c:majorTickMark", "none"), _e(a, "c:minorTickMark", "out" if _mineur_date else "none"), _e(a, "c:tickLblPos", "low")
    sp = _e(a, "c:spPr")
    _e(sp, "a:noFill")
    _ligne_axe_sp(sp, ligne_axe)
    a.append(txt)
    _e(a, "c:crossAx", croise), _e(a, "c:crosses", "autoZero")
    _e(a, "c:auto", 0), _e(a, "c:lblOffset", 100), _e(a, "c:baseTimeUnit", base)   # auto = 0 : axe de dates explicite ; P11-30 : unité déduite (unite_base)
    t = axe_x.get("ticks") if isinstance(axe_x.get("ticks"), dict) else {}
    if t.get("majorStep") and t.get("majorUnit") in UNITES_TEMPS:
        _e(a, "c:majorUnit", int(max(1, round(t["majorStep"])))), _e(a, "c:majorTimeUnit", UNITES_TEMPS[t["majorUnit"]])
    if t.get("minorStep") and t.get("minorUnit") in UNITES_TEMPS:
        _e(a, "c:minorUnit", int(max(1, round(t["minorStep"])))), _e(a, "c:minorTimeUnit", UNITES_TEMPS[t["minorUnit"]])
    return a


def _axe_val(pa, ident, croise, pos, supprime, ech, fmt_excel, txt, grille, ligne_axe, croisement="autoZero", titre=None,
             entre=True, orientation="minMax", mineur=None, min_manuel=True, max_manuel=True, pas_manuel=True, pas_grille=None):
    """P10-12 : une borne ou un intervalle AUTOMATIQUE n'est plus écrit (c:min / c:max / c:majorUnit absents = échelle automatique native :
    PowerPoint la recalcule quand les données du classeur changent) ; seules les valeurs MANUELLES de l'utilisateur sont figées.
    mineur : None (aucune), True (marques secondaires, intervalle natif) ou nombre (c:minorUnit).
    P10-13 : grille = booléen (historique) ou réglages grille_cfg ; pas_grille = intervalle des lignes intermédiaires (pas_grille_mineure) :
    c:minorGridlines n'est écrit qu'avec cet intervalle, les marques secondaires de l'axe restent celles de `mineur`."""
    grille = grille if isinstance(grille, dict) else ({**grille_cfg({}, "value"), "show": True} if grille else None)
    grille_mineure = bool(grille and grille["show"] and grille["minor"] and pas_grille)
    a = _e(pa, "c:valAx")
    _e(a, "c:axId", ident)
    sc = _e(a, "c:scaling")
    _e(sc, "c:orientation", orientation)
    # P11-30 (décision utilisateur du 02/12/2026, remplace P10-12) : l'échelle RÉSOLUE par TRAME (bornes manuelles, sinon automatiques
    # calculées comme le Workspace) est toujours écrite, pour que PowerPoint affiche exactement l'échelle de TRAME. Compromis : une
    # modification des données DANS PowerPoint ne recalcule plus l'échelle (repasser l'axe en « Auto »). Modèle jamais modifié.
    _e(sc, "c:max", repr(float(ech[1])))
    _e(sc, "c:min", repr(float(ech[0])))
    _e(a, "c:delete", int(supprime))
    _e(a, "c:axPos", pos)
    if grille and grille["show"]:
        _trait_grille(a, "c:majorGridlines", grille)
        if grille_mineure:
            _trait_grille(a, "c:minorGridlines", grille)
    if titre is not None:
        a.append(titre)
    _e(a, "c:numFmt", formatCode=fmt_excel, sourceLinked=0)
    _e(a, "c:majorTickMark", "none"), _e(a, "c:minorTickMark", "out" if mineur else "none"), _e(a, "c:tickLblPos", "nextTo")   # D11-C : marques visibles
    sp = _e(a, "c:spPr")
    _e(sp, "a:noFill")
    _ligne_axe_sp(sp, ligne_axe)
    a.append(txt)
    _e(a, "c:crossAx", croise)
    _e(a, "c:crosses", croisement)
    _e(a, "c:crossBetween", "between" if entre else "midCat")
    _e(a, "c:majorUnit", repr(float(ech[2])))   # P11-30 : intervalle affiché par TRAME (manuel ou automatique)
    if mineur and mineur is not True:
        _e(a, "c:minorUnit", repr(float(mineur)))
    elif grille_mineure:   # P10-13 : intervalle des lignes intermédiaires sans marque secondaire (c:minorTickMark reste « none »)
        _e(a, "c:minorUnit", repr(float(pas_grille)))
    return a


def _cadre_graphique(g, st, police, fs):
    """chartSpace : coins droits, fond du style (ou aucun), aucun contour, police et couleur par défaut explicites."""
    cs = g._chartSpace
    rc = cs.find(qn("c:roundedCorners"))
    if rc is None:
        rc = etree.Element(qn("c:roundedCorners"))
        cs.insert(0 if cs.find(qn("c:date1904")) is None else 1, rc)
    rc.set("val", "0")
    for tag in ("c:spPr", "c:txPr"):
        for n in cs.findall(qn(tag)):
            cs.remove(n)
    sp = etree.Element(qn("c:spPr"))
    # P10-05 : opacité propre du fond de la Chart Area (a:alpha ; absente = opaque)
    (_remplir(sp, st["background"], st.get("backgroundOpacity") if _n(st.get("backgroundOpacity")) else None) if st.get("background") else _e(sp, "a:noFill"))
    _ligne(sp)
    tx = etree.Element(qn("c:txPr"))
    racine = etree.Element("x")
    _txpr(racine, fs, TEXTE, police)
    tx = racine[0]
    chart = cs.find(qn("c:chart"))
    chart.addnext(sp)
    sp.addnext(tx)


def legende_style(st, fs):
    """P10-07 : (taille équivalente, apparence (police, gras, italique), style) de la légende. La police de légende vaut fs x 0,9 ;
    style.legendStyle (facultatif, même schéma que titleStyle) la remplace. Port de chart-render.js › legendCtx."""
    ts = st.get("legendStyle") if isinstance(st.get("legendStyle"), dict) else {}
    eq = ts["fontSizePt"] / 0.9 if _n(ts.get("fontSizePt")) and ts["fontSizePt"] > 0 else fs
    # D2 : police effective = legendStyle.fontFamily || style.fontFamily || défaut (la légende hérite de la police du graphique)
    return eq, (ts.get("fontFamily") or st.get("fontFamily") or None, ts.get("bold") is True, ts.get("italic") is True), ts


_ECART_LEGENDE = 12.0


def _largeur_nom(nom, lfs, look, reelle):
    """P12-18 : largeur réelle du modèle de caractères. L'estimation 0,54 em ne reste un plancher que pour une légende
    verticale. Horizontale : la mesure, ou l'estimation si elle est impossible."""
    if look:
        mesure = largeur_texte(str(nom), lfs, *look)
    elif reelle:
        mesure = largeur_texte(str(nom), lfs)
    else:
        mesure = 0.0
    estime = len(str(nom)) * lfs * 0.54
    if reelle and mesure > 0:
        return mesure
    return max(estime, mesure)


def _entrees_legende(noms, pastille, lfs, look, cap, reelle=False):
    """Largeurs (pt) des noms et des entrées (pastille + 4 + nom), sans l'écart de 12 pt qui ne sépare que deux entrées.
    Plafonnées (cap) : au-delà le libellé affiché est coupé par « … » (nom complet conservé)."""
    larg = []
    for n in noms:
        w = _largeur_nom(n, lfs, look, reelle)
        larg.append(min(w, cap) if cap > 0 else w)
    return larg, [pastille[i] + 4 + larg[i] for i in range(len(noms))]


def _cap_legende(horizontale, dispo, lfs, W):
    """Port de chart-render.js : plafond d'un nom (horizontale : largeur disponible - pastille - écart texte ; verticale : 35 % du graphique)."""
    return max(20.0, dispo - lfs * 0.9 * 1.4 - 4) if horizontale else (W * 0.35 if W > 0 else 0.0)


def _repartir(largeurs, maxw):
    """Rangées dans l'ordre. L'écart de 12 pt n'est pas exigé après la dernière entrée de la ligne."""
    rangs, rw = [[]], 0.0
    for w in largeurs:
        ajout = w if not rangs[-1] else _ECART_LEGENDE + w
        if rw + ajout > maxw + 1e-6 and rangs[-1]:
            rangs.append([])
            rw, ajout = 0.0, w
        rangs[-1].append(w)
        rw += ajout
    return rangs


def _largeur_ligne(ligne):
    if not ligne:
        return 0.0
    return sum(ligne) + _ECART_LEGENDE * (len(ligne) - 1)


def _alignement_legende(st, horizontale):
    """Clé absente ou légende verticale : gauche (projets déjà enregistrés, colonne historique)."""
    if not horizontale:
        return "left"
    ts = st.get("legendStyle") if isinstance(st.get("legendStyle"), dict) else {}
    return ts.get("align") if ts.get("align") in ("center", "right") else "left"


def _origine_legende(gauche, largeur, contenu, align):
    mou = max(0.0, largeur - contenu)
    if align == "center":
        return gauche + mou / 2.0
    if align == "right":
        return gauche + mou
    return gauche


def geometrie(st, noms, W, H, pastille_ligne=None):
    """Port de chart-render.js (render + drawLegend) : marge, titre et légende ; renvoie la boîte de tracé restante (pt)
    et le cadre de la légende (pt) pour placer les éléments PowerPoint aux mêmes endroits que le Workspace."""
    fs = st.get("fontSizePt") or 11
    pad = max(4, fs * 0.5)
    box = _boite_initiale(st, W, H, pad)   # P10-10 : marges intérieures demandées, sinon marge historique
    reserver_textes(st, W, H, box, fs)   # P10-06 : titre puis description (position prédéfinie)
    pos = (st.get("legendPosition") or "bottom") if st.get("showLegend") and noms else "none"
    legende = None
    if pos != "none":
        eq, look, _ts = legende_style(st, fs)
        lfs = eq * 0.9
        sw = lfs * 0.9
        pastille = [sw * 1.4 if pastille_ligne and pastille_ligne[i] else sw for i in range(len(noms))]
        if pos in ("top", "bottom"):
            maxw = box["right"] - box["left"]
            _larg, entree = _entrees_legende(noms, pastille, lfs, look, _cap_legende(True, maxw, lfs, W), True)
            rangs = _repartir(entree, maxw)
            contenu = max((_largeur_ligne(r) for r in rangs), default=0.0)
            bloc = len(rangs) * lfs * 1.5
            y0 = box["top"] if pos == "top" else box["bottom"] - bloc
            # P12-18 : cadre natif = largeur du bloc, décalé. PowerPoint aligne ensuite les entrées à gauche dans ce cadre.
            largeur = min(maxw, contenu)
            x0 = _origine_legende(box["left"], maxw, largeur, _alignement_legende(st, True))
            legende = (x0, y0, largeur, bloc)
            if pos == "top":
                box["top"] += bloc + lfs * 0.4
            else:
                box["bottom"] -= bloc + lfs * 0.2
        else:
            larg, _e2 = _entrees_legende(noms, pastille, lfs, look, _cap_legende(False, 0, lfs, W))
            col = min((box["right"] - box["left"]) * 0.35, max(larg) + sw * 1.4 + 8)
            x0 = box["left"] if pos == "left" else box["right"] - col
            legende = (x0, box["top"], col, len(noms) * lfs * 1.6 + lfs * 0.4)
            if pos == "left":
                box["left"] += col + pad
            else:
                box["right"] -= col + pad
    return box, legende


def _disposition(parent, x, y, w, h, interieur=False):
    lay = etree.Element(qn("c:layout"))
    ml = _e(lay, "c:manualLayout")
    if interieur:
        _e(ml, "c:layoutTarget", "inner")
    _e(ml, "c:xMode", "edge"), _e(ml, "c:yMode", "edge")
    _e(ml, "c:x", round(max(0.0, x), 5)), _e(ml, "c:y", round(max(0.0, y), 5))
    _e(ml, "c:w", round(max(0.01, w), 5)), _e(ml, "c:h", round(max(0.01, h), 5))
    return lay


TIRETS_ZONE = {"dashed": "dash", "dotted": "sysDot"}


def disposition_manuelle(st) -> dict:
    """P10-03 : style.layout (fractions de la Chart Area), entrées valides seulement — mêmes tolérances que
    chart-render.js (layoutOf) : une entrée invalide laisse la disposition automatique."""
    if isinstance(st.get("pie"), dict) and st["pie"].get("arc") == "half":
        return {}   # D9-C : demi-anneau = disposition en sommeil (gardée dans le modèle, jamais exportée)
    src = st.get("layout") if isinstance(st.get("layout"), dict) else {}
    out = {}
    for cle in ("plot", "legend", "description"):
        b = src.get(cle)
        if isinstance(b, dict) and all(_n(b.get(c)) for c in ("x", "y", "w", "h")) and b["w"] > 0 and b["h"] > 0:
            out[cle] = b
    for cle in ("title", "axisTitleX", "axisTitleY"):
        p = src.get(cle)
        if isinstance(p, dict) and _n(p.get("x")) and _n(p.get("y")):
            out[cle] = p
    return out


def _borne(v, a, b):
    return max(a, min(max(a, b), v))


def boite_titre(texte, taille, vertical, W, H, look=None, mesure=None):
    """D2 (port de chart-render.js › titleBox) : boîte d'un titre en pt — largeur du texte complet + 4, hauteur
    1,2 × taille + 3,5 (au moins la boîte mesurée dans PowerPoint réel), bornées par la Chart Area."""
    if mesure is None:
        mesure = (lambda ligne: largeur_texte(ligne, taille, *look)) if look else (lambda ligne: len(str(ligne)) * taille * 0.54)
    w, h = mesure(texte) + 4, taille * 1.2 + 3.5
    return (min(h, W), min(w, H)) if vertical else (min(w, W), min(h, H))


def _position(st, cle, texte=None, taille=None, vertical=False, W=None, H=None, look=None) -> dict:
    """Coin supérieur gauche manuel d'un titre (c:manualLayout x / y, mode edge), sinon {} (position automatique).
    D2 : la boîte entière reste dans la Chart Area (même borne que le Workspace : PowerPoint ne la déplace plus)."""
    p = disposition_manuelle(st).get(cle)
    if not p:
        return {}
    if texte is None or not W or not H:
        return {"x": p["x"], "y": p["y"]}
    bw, bh = boite_titre(texte, taille, vertical, W, H, look)   # P10-17 : look = style personnalisé d'un titre d'axe (None : mesure historique)
    return {"x": _borne(p["x"] * W, 0, W - bw) / W, "y": _borne(p["y"] * H, 0, H - bh) / H}


def legende_ajustee(noms, lignes, fs, position, x, y, w, h, W, H, look=None):
    """D1 (port de chart-render.js › fitLegendRect) : cadre utilisé par une légende manuelle (pt), jamais plus petit
    que son contenu — PowerPoint masque les entrées qui ne tiennent pas (recette réelle) ; TRAME n'en masque aucune.
    P10-07 : fs = taille équivalente (cf. legende_style), look = (police, gras, italique) des noms."""
    lfs = fs * 0.9
    sw = lfs * 0.9
    pastille = [sw * 1.4 if (lignes and lignes[i]) else sw for i in range(len(noms))]
    horizontal = position in ("top", "bottom")

    def besoin(dispo):
        larg, entree = _entrees_legende(noms, pastille, lfs, look, 0.0, horizontal)   # besoin réel (détection), non plafonné
        if not horizontal:
            col = (max(larg) + max(pastille) + 8) if noms else 0
            return col, len(noms) * lfs * 1.6 + lfs * 0.4, col
        rangs = _repartir(entree, dispo)
        contenu = max((_largeur_ligne(r) for r in rangs), default=0.0)
        return min(dispo, contenu), len(rangs) * lfs * 1.5, max(entree + [0])

    w2 = _borne(max(w, min(besoin(W)[2], W)), 0, W)
    h2 = _borne(max(h, besoin(w2)[1]), 0, H)
    return _borne(x, 0, W - w2), _borne(y, 0, H - h2), w2, h2


def legende_besoin(noms, lignes, fs, position, W, H, w=None, look=None):
    """D11 (port de chart-render.js › fitLegendRect) : (largeur minimale, hauteur nécessaire, tient) d'une légende
    manuelle. tient = faux quand le contenu ne peut physiquement pas tenir dans la Chart Area : le cadre de
    legende_ajustee est alors borné au graphique, sans que l'impossibilité disparaisse."""
    lfs = fs * 0.9
    sw = lfs * 0.9
    pastille = [sw * 1.4 if (lignes and lignes[i]) else sw for i in range(len(noms))]
    horizontale = position in ("top", "bottom")
    larg, entree = _entrees_legende(noms, pastille, lfs, look, 0.0, horizontale)   # besoin réel (détection), non plafonné
    if not horizontale:
        col = (max(larg) + max(pastille) + 8) if noms else 0
        need_w, need_h = col, len(noms) * lfs * 1.6 + lfs * 0.4
    else:
        need_w = max(entree + [0])
        # D13 : rangées calculées à la largeur RÉELLEMENT utilisée — le graphique entier (faisabilité maximale) si w est
        # absent, sinon max(w, entrée la plus large) borné au graphique
        larg_utile = W if w is None else min(max(w, min(need_w, W)), W)
        need_h = len(_repartir(entree, larg_utile)) * lfs * 1.5
    return need_w, need_h, need_w <= W + 1e-9 and need_h <= H + 1e-9


def _zone_tracage(sp, st):
    """P10-05 : fond, opacité (a:alpha) et contour natifs de la Plot Area (c:plotArea/c:spPr). Sans réglage : aucun
    remplissage ni contour (inchangé). Contour : un seul a:ln, les quatre côtés (natif PowerPoint, arbitrage 3)."""
    for n in list(sp):
        sp.remove(n)
    za = st.get("plotArea") if isinstance(st.get("plotArea"), dict) else {}
    if za.get("background"):
        _remplir(sp, za["background"], za.get("opacity") if _n(za.get("opacity")) else None)
    else:
        _e(sp, "a:noFill")
    fb = za.get("frameBorder")
    if isinstance(fb, dict) and fb.get("enabled") and fb.get("color") and _n(fb.get("widthPt")):
        ln = _e(sp, "a:ln", w=int(round(fb["widthPt"] * 12700)))
        _remplir(ln, fb["color"])
        _e(ln, "a:prstDash", TIRETS_ZONE.get(fb.get("dash"), "solid"))
    else:
        _ligne(sp)


def _disposer_zone(pa, st):
    """P10-03 : zone de traçage manuelle = c:plotArea/c:layout/c:manualLayout (layoutTarget inner, edge)."""
    p = disposition_manuelle(st).get("plot")
    if p is None and isinstance(st.get("_zoneMarges"), dict):   # P10-10 D4 : zone déduite des marges EFFECTIVES (copie d'export seulement)
        p = st["_zoneMarges"]
    if p is None:
        return False
    for n in pa.findall(qn("c:layout")):
        pa.remove(n)
    pa.insert(0, _disposition(pa, p["x"], p["y"], p["w"], p["h"], interieur=True))
    return True


def disposition_automatique(el, W, H) -> dict:
    """D8 : positions (fractions) que l'export écrit pour un graphique SANS position manuelle : titre (marge), légende
    (calcul du Workspace, + 6 pt de largeur) et cercle d'un camembert. Sert à l'import à reconnaître une position
    automatique d'un ancien export TRAME (elle reste automatique) ; mêmes calculs que _legende_titre et _secteurs."""
    st, contenu = el.get("style") or {}, el.get("content") or {}
    contenu, st = base100(contenu, st)   # base 100 : mêmes valeurs dessinées que l'export
    st = dict(st, _niveauTextes=niveau_repli(st, contenu, W, H))   # D7-B : même repli que l'export (copie : modèle inchangé)
    fs, out, ct = st.get("fontSizePt") or 11, {}, contenu.get("chartType")
    if st.get("showTitle") is not False and st.get("title"):
        pad = max(4, fs * 0.5)
        auto = reserver_textes(dict(st, layout={}), W, H, {"top": pad, "bottom": H - pad, "left": pad, "right": W - pad}, fs)
        if "title" in auto:   # D7-C : titre temporairement omis (repli D7) = pas de position automatique à reconnaître
            out["title"] = (auto["title"]["rect"][0] / W, auto["title"]["rect"][1] / H)
    if ct in ("pie", "doughnut"):
        parts = list(enumerate(contenu.get("slices") or []))
        pie = st.get("pie") if isinstance(st.get("pie"), dict) else {}
        valeur = lambda p: p["value"] if _n(p.get("value")) and p["value"] > 0 else 0
        if pie.get("sort") in ("desc", "asc"):
            parts.sort(key=lambda ip: valeur(ip[1]), reverse=pie["sort"] == "desc")
        box, leg = geometrie(st, [p.get("label") or f"Part {i + 1}" for i, p in parts], W, H)
        dl = etiquettes(st, None)
        w, h = box["right"] - box["left"], box["bottom"] - box["top"]
        r = max(4.0, min(w, h) / 2 * (0.72 if dl["show"] and dl["position"] == "outsideEnd" else 0.92))
        ccx, ccy = (box["left"] + box["right"]) / 2, (box["top"] + box["bottom"]) / 2
        out["plot"] = (max(0.0, (ccx - r) / W), max(0.0, (ccy - r) / H), max(0.01, 2 * r / W), max(0.01, 2 * r / H))
    else:
        series = [s for s in contenu.get("series") or [] if isinstance(s.get("cachedPoints"), list)]
        styles = st.get("seriesStyles") or {}
        genre = lambda s: ct if ct == "bar" else ((styles.get(s["seriesKey"]) or {}).get("chartType") or ct)
        _box, leg = geometrie(st, [s.get("label") or s["seriesKey"] for s in series], W, H,
                              None if ct == "scatter" else [genre(s) == "line" for s in series])
        if not series:
            leg = None
    if leg and st.get("showLegend"):
        lx, ly, lw, lh = leg
        out["legend"] = (max(0.0, lx / W), max(0.0, ly / H), max(0.01, (lw + 6) / W), max(0.01, lh / H))
    return out


def _legende_titre(g, st, items, police, fs, W, H):
    chart = g._chartSpace.find(qn("c:chart"))
    for tag in ("c:title", "c:legend"):
        for n in chart.findall(qn(tag)):
            chart.remove(n)
    atd = chart.find(qn("c:autoTitleDeleted"))
    if atd is None:
        atd = etree.Element(qn("c:autoTitleDeleted"))
        chart.insert(0, atd)
    man = disposition_manuelle(st)
    pad = max(4, fs * 0.5)
    tx = reserver_textes(st, W, H, _boite_initiale(st, W, H, pad), fs, police_titre=police)
    if "title" in tx:
        sp = tx["title"]["spec"]
        racine = etree.Element("x")
        x, gy, bw, _ = tx["title"]["rect"]
        # PowerPoint place le texte au bord du titre natif, même si le paragraphe est centré.
        # Écrire le début visible calculé dans le repère du graphique et borner le cadre au bloc utile.
        gx = tx["title"]["x_texte"]
        largeur = min(W - gx, max(4, x + bw - gx + 4))
        t = _titre(racine, sp["valeur"], sp["taille"], TITRE, police,
                   x=gx / W, y=gy / H, sp=sp, largeur=largeur / W)
        chart.insert(0, t)
        atd.set("val", "0")
    else:
        atd.set("val", "1")
    if "description" in tx:   # P10-06 : zone de texte native du graphique
        _description_native(g, tx["description"]["rect"], tx["description"]["spec"], police, W, H)
    else:
        for n in g._chartSpace.findall(qn("c:userShapes")):
            g._chartSpace.remove(n)
    position = (st.get("legendPosition") or "bottom") if st.get("showLegend") and items else "none"
    if position != "none":
        leg = etree.Element(qn("c:legend"))
        _e(leg, "c:legendPos", {"bottom": "b", "top": "t", "left": "l", "right": "r"}.get(position, "b"))
        for i in items.get("caches", []):
            le = _e(leg, "c:legendEntry")
            _e(le, "c:idx", i), _e(le, "c:delete", 1)
        if man.get("legend"):   # P10-03 : légende déplacée ou redimensionnée ; D1 : cadre ajusté au contenu (= Workspace)
            m = man["legend"]
            eq, look, _ts = legende_style(st, fs)   # P10-07
            lx, ly, lw, lh = legende_ajustee(items.get("noms") or [], items.get("lignes"), eq, position,
                                             m["x"] * W, m["y"] * H, m["w"] * W, m["h"] * H, W, H, look)
            leg.append(_disposition(leg, lx / W, ly / H, lw / W, lh / H))
        elif items.get("legende"):   # P12-18 : même bloc que le Workspace (largeur du contenu, décalé selon l'alignement). Office ne recentre pas chaque ligne plus courte.
            lx, ly, lw, lh = items["legende"]
            leg.append(_disposition(leg, lx / W, ly / H, (lw + 6) / W, lh / H))
        _e(leg, "c:overlay", 0)
        sp = _e(leg, "c:spPr")
        _e(sp, "a:noFill")
        _ligne(sp)
        _txpr_legende(leg, st, fs, police)
        chart.find(qn("c:plotArea")).addnext(leg)


def _pied(g, vide):
    chart = g._chartSpace.find(qn("c:chart"))
    for tag in ("c:plotVisOnly", "c:dispBlanksAs"):
        for n in chart.findall(qn(tag)):
            chart.remove(n)
    _e(chart, "c:plotVisOnly", 1)
    _e(chart, "c:dispBlanksAs", vide)


# -- graphiques à catégories ------------------------------------------------------------------------------------------
# -- P12-30 : disposition des libellés X, calculée comme le rendu TRAME puis transmise explicitement à PowerPoint ------------------
def _zone_trame(st, ct, series, W, H, fs, ech1, axe_y, axe_y2, ech2):
    """Zone de tracé (L, T, R, B en pt) et boîte des axes, mêmes formules que chart-render.js › drawXY ; B = bas SANS la hauteur de
    l'axe X. -> (L, T, R, B, boite, zone manuelle ?)."""
    box = _boite_textes_legende(st, ct, [s.get("label") or "" for s in series], W, H, st.get("_niveauTextes") or 0)
    f = fs * 0.85
    ax = st.get("axisX") or {}
    largeur = lambda ech, fmt, taille: max([len(F.format_nombre(ech[0] + k * ech[2], fmt)) for k in range(int(round((ech[1] - ech[0]) / ech[2])) + 1)]) * taille * 0.54
    bas = taille_titre_axe(ax, fs) * 1.4 if ax.get("show") is not False and ax.get("title") else 0
    gauche = taille_titre_axe(axe_y, fs) * 1.4 if axe_y.get("show") is not False and axe_y.get("title") else 0
    droite = fs * 1.05 * 1.4 if axe_y2 and axe_y2.get("show") and axe_y2.get("title") else 0
    fy = ((axe_y.get("labelStyle") or {}).get("fontSizePt") or f)
    lg = 0 if axe_y.get("show") is False else largeur(ech1, format_axe(axe_y.get("format"), True), fy) + fy * 0.6
    ld = largeur(ech2, format_axe(axe_y2.get("format")), f) + f * 0.6 if axe_y2 and axe_y2.get("show") is not False and ech2 else 0
    L, R, T, B = box["left"] + gauche + lg, box["right"] - droite - ld, box["top"] + f * 0.4, box["bottom"] - bas
    manuel = disposition_manuelle(st).get("plot")
    if manuel:
        L, T, R, B = manuel["x"] * W, manuel["y"] * H, (manuel["x"] + manuel["w"]) * W, (manuel["y"] + manuel["h"]) * H
    return L, T, R, B, box, bool(manuel)


def _jours_visibles(contenu, axe_x, cats, temps):
    """Abscisses de dates telles que le rendu TRAME les dessine (uniques, fenêtre des limites, tri en échelle temporelle) :
    liste de dates strictement croissantes, sinon None (disposition P12-30 non applicable, comme dans le Workspace)."""
    if contenu.get("xKind") != "date" or not cats or axe_x.get("show") is False or not all(_jour_iso(c) for c in cats):
        return None
    vus = list(dict.fromkeys(cats))
    vus.sort(key=_jour_iso)   # P12-35 (C2) : ordre chronologique dans les deux échelles
    lo, hi = _jour_iso(axe_x.get("min")), _jour_iso(axe_x.get("max"))
    vus = [c for c in vus if (lo is None or _jour_iso(c) >= lo) and (hi is None or _jour_iso(c) <= hi)]
    return vus if vus and all(_jour_iso(a) < _jour_iso(b) for a, b in zip(vus, vus[1:])) else None


def _libelle_jour(axe_x, v) -> str:
    """Libellé d'une date tel que l'axe l'affiche (format « texte » : valeur brute)."""
    if (axe_x.get("format") or {}).get("kind") == "text":
        return v
    return _libelle_date(_jour_iso(v), axe_x.get("labelFormat") or "monthYear")


def _disposer_dates(st, contenu, series, genre, vus, temps, principal, W, H, fs, police, ech1, axe_y, axe_y2, ech2):
    """-> (disposition AL.disposer, zone de tracé en fractions) pour les dates visibles `vus`."""
    axe_x = st.get("axisX") or {}
    L, T, R, B, box, manuel = _zone_trame(st, principal, series, W, H, fs, ech1, axe_y, axe_y2, ech2)
    f = fs * 0.85
    ls = axe_x.get("labelStyle") if isinstance(axe_x.get("labelStyle"), dict) else {}
    ax_fs = ls["fontSizePt"] if _n(ls.get("fontSizePt")) else f
    jours = [AL.jour(_jour_iso(c)) for c in vus]
    n = len(jours)
    colonnes = any(genre(s) == "column" for s in series)
    jours_colonnes = sorted({AL.jour(_jour_iso(p["x"])) for s in series if genre(s) == "column" for p in s["cachedPoints"]
                             if _n(p.get("y")) and _jour_iso(p.get("x"))})
    borne = lambda cle, defaut: AL.jour(_jour_iso(axe_x[cle])) if _jour_iso(axe_x.get(cle)) else defaut
    bas, haut = borne("min", jours[0]), borne("max", jours[-1])

    def xs(extra):
        g = L + extra
        if temps:
            etendue, large = haut - bas, R - g
            ins = 0.0
            if colonnes:
                ecarts = sorted(b - a for a, b in zip(jours_colonnes, jours_colonnes[1:]) if b > a)
                if ecarts and etendue > 0:
                    med = ecarts[(len(ecarts) - 1) // 2]
                    k = 0.72 * (ecarts[0] if ecarts[0] >= med * 0.5 else med) / etendue
                    groupe = min(k * (large - 2) / (1 + k), large * 0.72)
                else:
                    groupe = (large - 2) * 0.72
                ins = max(0.0, groupe / 2 + 1)
            return [g + ins + (j - bas) / etendue * (large - 2 * ins) if etendue > 0 else (g + R) / 2 for j in jours]
        if colonnes:
            bande = (R - g) / max(1, n)
            return [g + bande * (i + 0.5) for i in range(n)]
        return [(g + R) / 2] if n == 1 else [g + i * (R - g) / (n - 1) for i in range(n)]

    opt = AL.options(axe_x)
    forme = axe_x.get("labelFormat") or "monthYear"
    d = AL.disposer({"days": jours, "fmt": forme, "ticks": axe_x.get("ticks"), "time": temps, "xs": xs,
                     "minX": box["left"], "maxX": box["right"], "edge": 2, "maxExtra": 0 if manuel else (R - L) * 0.15, "hardHeight": 0 if manuel else (B - T) * 0.6,
                     "maxHeight": max(ax_fs * 1.7, H - B - 2) if manuel else max(ax_fs * 1.7, (B - T) * 0.32),
                     "font": opt["fontSizePt"] if opt["fontSizePt"] is not None else ax_fs,
                     "fixed": opt["fontSizePt"] is not None or _n(ls.get("fontSizePt")), "minFont": opt["minFontPt"], "angle": opt["angle"],
                     "density": opt["density"], "family": ls.get("fontFamily") or police, "bold": ls.get("bold") is True,
                     "label": lambda i: _libelle_jour(axe_x, vus[i])})
    L += d["extraLeft"]
    if not manuel:
        B -= d["height"]
    zone = {"x": L / W, "y": T / H, "w": (R - L) / W, "h": (B - T) / H} if R - L > 1 and B - T > 1 else None
    return d, zone


def _libelle_date(d, forme):
    """axis-x.js formatDate."""
    if forme == "day":
        return f"{d.day:02d}/{d.month:02d}/{d.year}"
    if forme == "year":
        return str(d.year)
    if forme == "full":
        return f"{_MOIS_LONGS[d.month - 1]} {d.year}"
    return f"{MOIS_COURTS[d.month - 1].replace('.', '')} {d.year % 100:02d}"


def _libelles_par_point(plot_area, visibles, format_date):
    """Sélection EXACTE des libellés d'un axe de catégories de dates : format d'affichage par point dans le cache du graphique
    (« ;;; » = libellé non affiché). Le classeur, les dates, les valeurs et les positions ne changent pas."""
    for cat in plot_area.iter(qn("c:cat")):
        cache_ = cat.find(".//" + qn("c:numCache"))
        if cache_ is None:
            continue
        cache_.find(qn("c:formatCode")).text = format_date
        for pt in cache_.findall(qn("c:pt")):
            pt.set("formatCode", format_date if int(pt.get("idx")) in visibles else ";;;")


def _texte_incline(txpr, angle):
    """Orientation explicite des libellés (jamais celle que PowerPoint choisirait) ; wrap « none » : aucun découpage de ligne."""
    bp = txpr.find(qn("a:bodyPr"))
    bp.set("rot", str(int(-angle * 60000)))
    bp.set("vert", "horz")
    bp.set("wrap", "none")
    return txpr


def _inserer_avant(axe, tag, val, suivants):
    """Insère c:<tag val> dans un axe, avant le premier élément de `suivants` (ordre du schéma)."""
    ancien = axe.find(qn(tag))
    if ancien is None:
        ancien = etree.Element(qn(tag))
        ref = next((e for e in axe if etree.QName(e).localname in suivants), None)
        ref.addprevious(ancien) if ref is not None else axe.append(ancien)
    ancien.set("val", str(val))


def _ecrire_unite_majeure(axe, unite, pas):
    """c:majorUnit + c:majorTimeUnit de la cadence retenue (remplace l'intervalle manuel : multiple régulier)."""
    _inserer_avant(axe, "c:majorUnit", int(max(1, round(pas))), ("majorTimeUnit", "minorUnit", "minorTimeUnit"))
    _inserer_avant(axe, "c:majorTimeUnit", UNITES_TEMPS[unite], ("minorUnit", "minorTimeUnit"))


def _indices_export(cats, vus, dl):
    """Rangs (dans le classeur exporté) de la première observation de chaque date étiquetée."""
    premier = {}
    for k, c in enumerate(cats):
        premier.setdefault(c, k)
    return sorted(premier[vus[i]] for i in dl["indices"])


def _saut_natif(cats, vus, dl):
    """Intervalle c:tickLblSkip reproduisant exactement la sélection (0, k, 2k, …), sinon None."""
    visibles = _indices_export(cats, vus, dl)
    pas = visibles[1] - visibles[0] if len(visibles) > 1 else max(1, len(cats))
    return pas if visibles == list(range(0, len(cats), max(1, pas))) else None


def _libelles_categorie_dates(axe, plot_area, cats, vus, dl, format_date, grille):
    """Axe « une bande par observation » : c:auto 0 (jamais converti en axe temporel, espacement TRAME conservé). Sélection régulière
    depuis la première observation : saut natif c:tickLblSkip ; sinon un format par point (libellés exacts)."""
    pas = _saut_natif(cats, vus, dl)
    natif = pas is not None
    axe.find(qn("c:auto")).set("val", "0")
    _inserer_avant(axe, "c:tickLblSkip", pas if natif else 1, ("tickMarkSkip", "noMultiLvlLbl"))
    if not grille["show"]:   # P10-13 conservé : marques (invisibles) = libellés ; quadrillage affiché : intervalle déjà fixé par _axe_cat
        if natif and pas > 1:
            _inserer_avant(axe, "c:tickMarkSkip", pas, ("noMultiLvlLbl",))
        elif axe.find(qn("c:tickMarkSkip")) is not None:
            axe.remove(axe.find(qn("c:tickMarkSkip")))
    if format_date is None:   # libellés texte (toujours en saut natif)
        return
    nf = axe.find(qn("c:numFmt"))
    nf.set("formatCode", format_date)
    nf.set("sourceLinked", "0" if natif else "1")
    if not natif:
        _libelles_par_point(plot_area, set(_indices_export(cats, vus, dl)), format_date)


def _xls_col(numero):
    """Colonne Excel, 1 = A."""
    n, lettres = numero, ""
    while n:
        n, r = divmod(n - 1, 26)
        lettres = chr(65 + r) + lettres
    return lettres


def _num_xls(v):
    return format(float(v), ".12g")


def _nature_pourcentage(serie):
    """Même règle que chart-render.js › fillPairReason : un benchmark synthétique est cumulatif."""
    if serie.get("synthetic"):
        return "cumulative"
    return serie.get("percentNature")


def _natures_incompatibles(a, b):
    na, nb = _nature_pourcentage(a), _nature_pourcentage(b)
    return bool(na) and bool(nb) and na != nb


def analyser_zones(zones, series, valeurs, cats, axe_y, axe_y2, genre, axe_de, empile, barres):
    """Zones de remplissage exportables en aires empilées natives, ou causes de blocage.

    Périmètre démontré dans PowerPoint (prototype P12-13, ouverture réelle) : bande entièrement
    positive ou entièrement négative, sans croisement, sans observation manquante, sans abscisse
    répétée ; sous une courbe seulement si le minimum d'axe est déjà fixé et que l'intervalle ne
    traverse pas zéro. Le Workspace et le PDF ne passent pas par ici.
    """
    actifs = [z for z in zones if isinstance(z, dict) and z.get("enabled") is True] if isinstance(zones, list) else []
    if not actifs:
        return [], []
    nom = lambda z: "zone " + str(z.get("id") or "?")
    if barres:
        return [], [nom(z) + " : les barres horizontales n'ont pas de remplissage natif démontré" for z in actifs]
    if empile:
        return [], [nom(z) + " : un graphique empilé n'a pas de remplissage natif démontré" for z in actifs]
    if len(cats) < 2:
        return [], [nom(z) + " : au moins deux observations sont nécessaires" for z in actifs]
    if len(set(cats)) != len(cats):
        return [], [nom(z) + " : abscisses répétées, la bande ne serait plus univoque" for z in actifs]
    index = {}
    for i, s in enumerate(series):
        index.setdefault(s.get("seriesKey"), i)
    plans, causes = [], []
    n = len(cats)

    def colonne(i):
        return _xls_col(i + 2)

    for z in actifs:
        a = index.get(z.get("seriesA"))
        if a is None or genre(series[a]) != "line":
            causes.append(nom(z) + " : série absente ou ce n'est pas une courbe")
            continue
        mode = z.get("mode")
        if mode == "between":
            b = index.get(z.get("seriesB"))
            if b is None or genre(series[b]) != "line":
                causes.append(nom(z) + " : seconde série absente ou ce n'est pas une courbe")
                continue
            if axe_de(series[a]) != axe_de(series[b]):
                causes.append(nom(z) + " : les deux courbes n'ont pas le même axe Y")
                continue
            if _natures_incompatibles(series[a], series[b]):
                causes.append(nom(z) + " : les natures de pourcentage déclarées diffèrent")
                continue
            va, vb = valeurs[a], valeurs[b]
            if any(v is None for v in va) or any(v is None for v in vb):
                causes.append(nom(z) + " : observation manquante (une aire empilée en ferait un zéro)")
                continue
            ecarts = [vb[i] - va[i] for i in range(n)]
            sens = next((e for e in ecarts if e != 0), 0)
            if any(e * sens < 0 for e in ecarts):
                causes.append(nom(z) + " : les courbes se croisent entre deux observations")
                continue
            bas, haut = (va, vb) if sens >= 0 else (vb, va)
            ib, ih = (a, b) if sens >= 0 else (b, a)
            if any(bas[i] < 0 < haut[i] for i in range(n)) or not (
                    all(v >= 0 for v in bas + haut) or all(v <= 0 for v in bas + haut)):
                causes.append(nom(z) + " : la zone traverse zéro")
                continue
            positif = all(v >= 0 for v in bas + haut)
            if positif:
                base, epaisseur = bas, [haut[i] - bas[i] for i in range(n)]
                fb = lambda row, ib=ib: f"'{'{feuille}'}'!{colonne(ib)}{row}"
                fe = lambda row, ib=ib, ih=ih: f"'{'{feuille}'}'!{colonne(ih)}{row}-'{'{feuille}'}'!{colonne(ib)}{row}"
                controles = [
                    f"COUNT('{'{feuille}'}'!{colonne(ib)}$2:{colonne(ib)}${n + 1})={n}",
                    f"COUNT('{'{feuille}'}'!{colonne(ih)}$2:{colonne(ih)}${n + 1})={n}",
                    f"SUMPRODUCT(('{'{feuille}'}'!{colonne(ib)}$2:{colonne(ib)}${n + 1}<0)*1)=0",
                    f"SUMPRODUCT((('{'{feuille}'}'!{colonne(ih)}$2:{colonne(ih)}${n + 1})-('{'{feuille}'}'!{colonne(ib)}$2:{colonne(ib)}${n + 1})<0)*1)=0",
                ]
            else:
                base, epaisseur = haut, [bas[i] - haut[i] for i in range(n)]
                fb = lambda row, ih=ih: f"'{'{feuille}'}'!{colonne(ih)}{row}"
                fe = lambda row, ib=ib, ih=ih: f"'{'{feuille}'}'!{colonne(ib)}{row}-'{'{feuille}'}'!{colonne(ih)}{row}"
                controles = [
                    f"COUNT('{'{feuille}'}'!{colonne(ib)}$2:{colonne(ib)}${n + 1})={n}",
                    f"COUNT('{'{feuille}'}'!{colonne(ih)}$2:{colonne(ih)}${n + 1})={n}",
                    f"SUMPRODUCT(('{'{feuille}'}'!{colonne(ih)}$2:{colonne(ih)}${n + 1}>0)*1)=0",
                    f"SUMPRODUCT((('{'{feuille}'}'!{colonne(ib)}$2:{colonne(ib)}${n + 1})-('{'{feuille}'}'!{colonne(ih)}$2:{colonne(ih)}${n + 1})>0)*1)=0",
                ]
        elif mode == "under":
            ax = axe_y2 if axe_de(series[a]) == "secondary" else axe_y
            if not isinstance(ax, dict) or not _n(ax.get("min")):
                causes.append(nom(z) + " : le bas de l'axe Y est automatique et ne peut pas être suivi sans le figer")
                continue
            mn, va = ax["min"], valeurs[a]
            if any(v is None for v in va):
                causes.append(nom(z) + " : observation manquante (une aire empilée en ferait un zéro)")
                continue
            if any(v < mn for v in va):
                causes.append(nom(z) + " : la courbe passe sous le minimum fixé de l'axe")
                continue
            if not ((mn >= 0 and all(v >= 0 for v in va)) or (mn <= 0 and all(v <= 0 for v in va))):
                causes.append(nom(z) + " : la zone traverse zéro")
                continue
            if mn >= 0:
                base, epaisseur = [mn] * n, [v - mn for v in va]
                fb = lambda row, mn=mn: _num_xls(mn)
                fe = lambda row, a=a, mn=mn: f"'{'{feuille}'}'!{colonne(a)}{row}-{_num_xls(mn)}"
                controles = [
                    f"COUNT('{'{feuille}'}'!{colonne(a)}$2:{colonne(a)}${n + 1})={n}",
                    f"SUMPRODUCT(('{'{feuille}'}'!{colonne(a)}$2:{colonne(a)}${n + 1}<{_num_xls(mn)})*1)=0",
                ]
            else:
                base, epaisseur = list(va), [mn - v for v in va]
                fb = lambda row, a=a: f"'{'{feuille}'}'!{colonne(a)}{row}"
                fe = lambda row, a=a, mn=mn: f"{_num_xls(mn)}-'{'{feuille}'}'!{colonne(a)}{row}"
                controles = [
                    f"COUNT('{'{feuille}'}'!{colonne(a)}$2:{colonne(a)}${n + 1})={n}",
                    f"SUMPRODUCT(('{'{feuille}'}'!{colonne(a)}$2:{colonne(a)}${n + 1}>0)*1)=0",
                    f"SUMPRODUCT(('{'{feuille}'}'!{colonne(a)}$2:{colonne(a)}${n + 1}<{_num_xls(mn)})*1)=0",
                ]
            positif = mn >= 0
        else:
            causes.append(nom(z) + " : mode de remplissage inconnu")
            continue
        couleur = z.get("color") if isinstance(z.get("color"), str) else "#888888"
        opacity = z.get("opacity") if _n(z.get("opacity")) else 40
        ident = str(z.get("id") or "zone")
        plans.append({
            "quel": axe_de(series[a]), "positif": positif, "controles": controles,
            "parts": [
                {"nom": f"AUX {ident} base", "values": base, "formule": fb, "couleur": None, "opacite": 0},
                {"nom": f"AUX {ident}", "values": epaisseur, "formule": fe, "couleur": couleur, "opacite": opacity},
            ],
        })
    return (plans if not causes else []), causes


def _feuille_zones(plans, n, feuille):
    """Feuille auxiliaire : formules dérivées, sans écrire dans les cellules financières."""
    def cellule(ref, formule, valeur, texte=False):
        aff = _xml(formule.replace("{feuille}", feuille.replace("'", "''")))
        if texte:
            return f'<c r="{ref}" t="str"><f>{aff}</f><v>{valeur}</v></c>'
        return f'<c r="{ref}"><f>{aff}</f><v>{valeur}</v></c>'

    controles = [c.replace("{feuille}", feuille.replace("'", "''")) for p in plans for c in p["controles"]]
    entetes = '<c r="A1" t="inlineStr"><is><t>Diagnostic</t></is></c><c r="B1" t="inlineStr"><is><t>Garde</t></is></c>'
    colonnes = []
    for plan in plans:
        for part in plan["parts"]:
            colonnes.append(part)
            entetes += f'<c r="{_xls_col(len(colonnes) + 2)}1" t="inlineStr"><is><t>{part["nom"]}</t></is></c>'
    garde = _xml("AND(" + ",".join(controles) + ")")
    lignes = ['<row r="1">' + entetes + "</row>"]
    for i in range(n):
        row = i + 2
        cellules = cellule(f"A{row}", 'IF(B2,"OK","ZONE INVALIDE : revoir les donnees ou l\'ordre des bandes")', "OK", True) if i == 0 else ""
        if i == 0:
            cellules += f'<c r="B2" t="b"><f>{garde}</f><v>1</v></c>'
        for k, part in enumerate(colonnes):
            cellules += cellule(f"{_xls_col(k + 3)}{row}", f'IF($B$2,{part["formule"](row)},NA())', _num_xls(part["values"][i]))
        lignes.append(f'<row r="{row}">{cellules}</row>')
    return (
        '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
        + "".join(lignes) + "</sheetData></worksheet>"
    )


def _greffer_zones(blob, xml):
    """Ajoute la feuille Zones au classeur embarqué. La feuille financière n'est pas réécrite."""
    origine = zipfile.ZipFile(io.BytesIO(blob))
    parties = {nom: origine.read(nom) for nom in origine.namelist()}
    classeur = parties["xl/workbook.xml"].decode("utf-8")
    nom_financier = re.search(r'<sheet [^>]*name="([^"]+)"', classeur).group(1)
    if 'name="Zones"' in classeur:
        raise ValueError("feuille Zones déjà présente")
    k = 9
    rels = parties["xl/_rels/workbook.xml.rels"].decode("utf-8")
    while f'Id="rId{k}"' in rels:
        k += 1
    rid = f"rId{k}"
    cible = f"worksheets/sheet{k}.xml"
    sid = 1 + max(int(v) for v in re.findall(r'sheetId="(\d+)"', classeur))
    classeur = classeur.replace("</sheets>", f'<sheet name="Zones" sheetId="{sid}" r:id="{rid}"/></sheets>', 1)
    rels = rels.replace("</Relationships>",
                        f'<Relationship Id="{rid}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="{cible}"/></Relationships>', 1)
    types = parties["[Content_Types].xml"].decode("utf-8").replace(
        "</Types>",
        f'<Override PartName="/xl/{cible}" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/></Types>', 1)
    parties["xl/workbook.xml"] = classeur.encode("utf-8")
    parties["xl/_rels/workbook.xml.rels"] = rels.encode("utf-8")
    parties["[Content_Types].xml"] = types.encode("utf-8")
    parties["xl/" + cible] = _feuille_zones(xml["plans"], xml["n"], nom_financier).encode("utf-8")
    flux = io.BytesIO()
    with zipfile.ZipFile(flux, "w", compression=zipfile.ZIP_DEFLATED) as dest:
        for nom, contenu in parties.items():
            dest.writestr(nom, contenu)
    return flux.getvalue(), nom_financier, "Zones"


_DIAGNOSTIC = "ZONE INVALIDE : revoir les donnees ou l'ordre des bandes"


def _chaine_excel(texte):
    morceaux = (texte or "").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    formule = '"' + morceaux[0].replace('"', '""') + '"'
    for morceau in morceaux[1:]:
        formule += '&CHAR(10)&"' + morceau.replace('"', '""') + '"'
    return formule


def _relier_diagnostic(g):
    """Le titre reste le texte d'origine tant que la garde est vraie, puis affiche ZONE INVALIDE. Même lien que le prototype."""
    chart = g._chartSpace.find(qn("c:chart"))
    titre = chart.find(qn("c:title"))
    texte = "\n".join((n.text or "") for n in titre.findall(".//" + qn("a:t"))) if titre is not None else ""
    formule = f'IF(B2,{_chaine_excel(texte)},"{_DIAGNOSTIC}")'
    origine = zipfile.ZipFile(io.BytesIO(g.part.chart_workbook.xlsx_part.blob))
    parties = {nom: origine.read(nom) for nom in origine.namelist()}
    cible = next(nom for nom, contenu in parties.items() if b"ZONE INVALIDE" in contenu)
    xml = parties[cible].decode("utf-8")
    ancien = _xml(f'IF(B2,"OK","{_DIAGNOSTIC}")')
    if ancien not in xml:
        raise ValueError("diagnostic de zone introuvable")
    xml = xml.replace(f"<f>{ancien}</f><v>OK</v>", f"<f>{_xml(formule)}</f><v>{_xml(texte)}</v>", 1)
    parties[cible] = xml.encode("utf-8")
    flux = io.BytesIO()
    with zipfile.ZipFile(flux, "w", compression=zipfile.ZIP_DEFLATED) as dest:
        for nom, contenu in parties.items():
            dest.writestr(nom, contenu)
    g.part.chart_workbook.update_from_xlsx_blob(flux.getvalue())
    if titre is None:
        titre = etree.Element(qn("c:title"))
        chart.insert(0, titre)
        _e(titre, "c:overlay", 0)
    atd = chart.find(qn("c:autoTitleDeleted"))
    if atd is not None:
        atd.set("val", "0")
    tx = titre.find(qn("c:tx"))
    if tx is not None:
        titre.remove(tx)
    tx = etree.Element(qn("c:tx"))
    titre.insert(0, tx)
    ref = _e(tx, "c:strRef")
    etree.SubElement(ref, qn("c:f")).text = "Zones!$A$2"
    cache = _e(ref, "c:strCache")
    _e(cache, "c:ptCount", 1)
    pt = etree.SubElement(cache, qn("c:pt"))
    pt.set("idx", "0")
    etree.SubElement(pt, qn("c:v")).text = texte


def _poser_zones(g, pa, plans, n):
    """Groupes d'aires empilées devant les courbes. Les séries financières ne sont pas modifiées."""
    if not plans:
        return 0
    blob, feuille, nom_zones = _greffer_zones(g.part.chart_workbook.xlsx_part.blob, {"plans": plans, "n": n})
    g.part.chart_workbook.update_from_xlsx_blob(blob)
    ref = next((noeud for noeud in pa if etree.QName(noeud).localname in ("barChart", "lineChart", "areaChart")), None)
    precedent, rang, idx0 = None, 0, len(pa.findall(".//" + qn("c:ser")))
    # idx0 compte aussi les séries pas encore... les aires financières sont déjà dans pa. On numérote après elles.
    idx0 = sum(1 for _ in pa.iter(qn("c:ser")))
    for plan in plans:
        pl = etree.Element(qn("c:areaChart"))
        _e(pl, "c:grouping", "stacked")
        _e(pl, "c:varyColors", 0)
        ids = (CAT2, VAL2) if plan["quel"] == "secondary" else (CAT1, VAL1)
        cat = None
        for groupe in pa:
            if etree.QName(groupe).localname not in ("lineChart", "areaChart", "barChart"):
                continue
            if str(ids[0]) not in [a.get("val") for a in groupe.findall(qn("c:axId"))]:
                continue
            ser0 = groupe.find(qn("c:ser"))
            if ser0 is not None and ser0.find(qn("c:cat")) is not None:
                cat = ser0.find(qn("c:cat"))
                break
        if cat is None:
            raise ValueError("catégories sources introuvables")
        for part in plan["parts"]:
            col = _xls_col(rang + 3)
            ser = _e(pl, "c:ser")
            _e(ser, "c:idx", idx0 + rang)
            _e(ser, "c:order", idx0 + rang)
            tx = _e(ser, "c:tx")
            ref_nom = _e(tx, "c:strRef")
            f = etree.SubElement(ref_nom, qn("c:f"))
            f.text = f"{nom_zones}!${col}$1"
            cache = _e(ref_nom, "c:strCache")
            _e(cache, "c:ptCount", 1)
            pt = etree.SubElement(cache, qn("c:pt"))
            pt.set("idx", "0")
            etree.SubElement(pt, qn("c:v")).text = part["nom"]
            sp = _e(ser, "c:spPr")
            if part["couleur"]:
                _remplir(sp, part["couleur"], None if part["opacite"] >= 100 else part["opacite"] / 100)
            else:
                _e(sp, "a:noFill")
            _ligne(sp)
            ser.append(copy.deepcopy(cat))
            val = _e(ser, "c:val")
            num = _e(val, "c:numRef")
            fv = etree.SubElement(num, qn("c:f"))
            fv.text = f"{nom_zones}!${col}$2:${col}${n + 1}"
            nc = _e(num, "c:numCache")
            etree.SubElement(nc, qn("c:formatCode")).text = "General"
            _e(nc, "c:ptCount", n)
            for i, v in enumerate(part["values"]):
                p = etree.SubElement(nc, qn("c:pt"))
                p.set("idx", str(i))
                etree.SubElement(p, qn("c:v")).text = _num_xls(v)
            rang += 1
        _e(pl, "c:axId", ids[0])
        _e(pl, "c:axId", ids[1])
        if precedent is None and ref is not None:
            ref.addprevious(pl)
        elif precedent is None:
            pa.append(pl)
        else:
            precedent.addnext(pl)
        precedent = pl
    return rang


def _categories(shapes, o, plan, sid, el, st, contenu, police, fs, W, H):
    principal = contenu["chartType"]
    series = [s for s in contenu.get("series") or [] if isinstance(s.get("cachedPoints"), list)]
    styles = st.get("seriesStyles") or {}
    axe_x, axe_y = st.get("axisX") or {}, st.get("axisY") or {}
    axe_y2 = st.get("axisY2") if isinstance(st.get("axisY2"), dict) else None
    genre = lambda s: principal if principal == "bar" else ((styles.get(s["seriesKey"]) or {}).get("chartType") or principal)
    axe = lambda s: "secondary" if axe_y2 is not None and (styles.get(s["seriesKey"]) or {}).get("axis") == "secondary" else "primary"
    # D8 : empilement avec plusieurs observations d'une même série à une même date = représentation financière ambiguë : comme dans TRAME
    # (message, rien additionné ni choisi), aucune série n'est tracée dans ce graphique ; les données TRAME restent intactes
    if diagnostic_empilement(el):   # normalement déjà bloqué en amont (export_service / export_pdf) ; repli si l'écrivain est appelé seul
        plan.signaler("bloquant", "empilement-ambigu",
                      f"Graphique « {el.get('name')} » : empilement financièrement ambigu (observations dupliquées d'une même série à une même date) ; "
                      "corrigez les observations ou choisissez volontairement un autre type de graphique.",
                      sid, el.get("elementId"))
        series = []
        ambigu = True
    else:
        ambigu = False
    # D3 : une ligne du classeur par OBSERVATION (jamais de déduplication) ; le rang d'une observation parmi celles de sa série à la
    # même abscisse l'associe à la ligne de même rang (le modèle ne définit pas d'autre association) ; manque = cellule vide
    abscisses = []
    for s in series:
        for p in s["cachedPoints"]:
            if p.get("x") not in abscisses:
                abscisses.append(p.get("x"))
    if not abscisses and not ambigu:
        plan.signaler("info", "graphique-vide", f"Graphique « {el.get('name')} » sans donnée : exporté vide (« Aucune donnée » dans TRAME).", sid, el.get("elementId"))
    # P10-11 : échelle temporelle proportionnelle (timeScale « time », axe de dates, hors barres horizontales) → axe natif c:dateAx
    temps = bool(abscisses) and principal != "bar" and contenu.get("xKind") == "date" and axe_x.get("timeScale") == "time" and all(_jour_iso(c) for c in abscisses)
    if contenu.get("xKind") == "date" and all(_jour_iso(c) for c in abscisses):   # P12-35 (C2) : ordre chronologique, aussi par observation
        abscisses = sorted(abscisses)   # D2 : tri STABLE de la représentation d'export (AAAA-MM-JJ), le modèle enregistré n'est jamais modifié
    par_serie = []
    for s in series:
        dico = {}
        for p in s["cachedPoints"]:
            dico.setdefault(p.get("x"), []).append(p["y"] if _n(p.get("y")) else None)
        par_serie.append(dico)
    cats, valeurs = [], [[] for _ in series]
    for c in abscisses:
        lignes = max([len(dico.get(c, [])) for dico in par_serie] or [1])
        for rang in range(lignes):
            cats.append(c)
            for i, dico in enumerate(par_serie):
                v = dico.get(c, [])
                valeurs[i].append(v[rang] if rang < len(v) else None)
    if len(series) > 1 and any(len(dico.get(c, [])) != len(par_serie[0].get(c, [])) for dico in par_serie[1:] for c in abscisses):
        plan.signaler("info", "observations-multiples-asymetriques",
                      f"Graphique « {el.get('name')} » : des séries n'ont pas le même nombre d'observations à une même date ; elles sont rangées par rang (aucune valeur perdue ni agrégée).",
                      sid, el.get("elementId"))
    pile = empilement(contenu, st)
    plans_zones, causes_zones = analyser_zones(
        st.get("fillZones"), series, valeurs, cats, axe_y, axe_y2, genre, axe, bool(pile), principal == "bar")
    if causes_zones:
        plan.signaler(
            "bloquant", "remplissage-pptx",
            (f"Diapositive {sid}, graphique « {el.get('name') or el.get('elementId')} » : "
             + " ; ".join(causes_zones)
             + " Désactivez ces zones dans Accueil > Remplissage pour exporter. Le Workspace et le PDF les conservent.")[:900],
            sid, el.get("elementId"))
        plans_zones = []
    n_aux = 0
    donnees = CategoryChartData(number_format=F.format_excel(format_axe(axe_y.get("format"), True)))
    # D5 : axe par observation avec réglage explicite des libellés de dates (labelFormat, ou timeScale « index » choisi) : les catégories
    # restent de VRAIES dates (numRef) et le format s'applique nativement (c:numFmt) ; clé absente → libellés texte historiques
    dates_cat = (not temps) and contenu.get("xKind") == "date" and bool(cats) and all(_jour_iso(c) for c in cats)         and ("labelFormat" in axe_x or axe_x.get("timeScale") == "index")
    # P12-30 : axe de dates dont la disposition est calculée comme dans TRAME → vraies dates en catégories (classeur compris)
    vus = _jours_visibles(contenu, axe_x, cats, temps) if principal != "bar" else None
    if vus and len({_libelle_jour(axe_x, v) for v in vus}) < 2:   # une seule période affichable : rendu historique, comme TRAME
        vus = None
    # échelles comme le Workspace
    def ech_pour(quel, ax):
        if pile and quel == "primary":
            if pile == "percent":
                return (0.0, 1.0, 0.25) if not _n(ax.get("max")) else (0.0, ax["max"] / 100, 0.25)
            bas, haut = [0.0], [0.0]
            for ci in range(len(cats)):
                pos = sum(v[ci] for v in valeurs if v[ci] is not None and v[ci] > 0) if principal != "area" else sum(v[ci] or 0 for v in valeurs)
                neg = sum(v[ci] for v in valeurs if v[ci] is not None and v[ci] < 0) if principal != "area" else 0
                haut.append(pos), bas.append(neg)
            return echelle(bas + haut, True, ax.get("min"), ax.get("max"), pas_y(ax) if quel == "primary" else None)
        vals, zero = [], False
        for s, v in zip(series, valeurs):
            if axe(s) != quel:
                continue
            zero = zero or genre(s) != "line"
            vals += [p["y"] for p in s["cachedPoints"] if _n(p.get("y")) and visible(p.get("x"))]
        return echelle(vals or [0], zero, ax.get("min"), ax.get("max"), pas_y(ax) if quel == "primary" else None)
    # fenêtre de dates (axe proportionnel) : échelle des points visibles, comme chart-render.js xyModel ; rien n'est retiré du classeur
    lo, hi = (_jour_iso(axe_x.get("min")), _jour_iso(axe_x.get("max"))) if temps else (None, None)

    def visible(x):
        j = _jour_iso(x) if (lo or hi) else None
        return j is None or ((lo is None or j >= lo) and (hi is None or j <= hi))
    ech1 = _echelle_ou_bloquer(plan, el, sid, ech_pour, "primary", axe_y)
    ech2 = _echelle_ou_bloquer(plan, el, sid, ech_pour, "secondary", axe_y2) if axe_y2 else None
    # P12-30 : disposition calculée comme TRAME (mêmes échelles, même zone de tracé)
    disp = zone_disp = None
    if vus is not None:
        disp, zone_disp = _disposer_dates(st, contenu, series, genre, vus, temps, principal, W, H, fs, police, ech1, axe_y, axe_y2, ech2)
        # libellés texte historiques conservés tant que le saut natif suffit ; sinon vraies dates (seule voie native d'une sélection exacte)
        dates_cat = dates_cat or (not temps and _saut_natif(cats, vus, disp) is None)
    if temps or dates_cat:
        donnees.categories = [_jour_iso(c) for c in cats]
    else:
        donnees.categories = [libelle_categorie(c, contenu.get("xKind"), axe_x) for c in cats] or [""]
    if not temps and (axe_x.get("min") or axe_x.get("max")) and contenu.get("xKind") == "date":
        plan.signaler("info", "limites-dates-par-observation",
                      f"Graphique « {el.get('name')} » : les limites de dates ne s'appliquent qu'à l'échelle proportionnelle ; PowerPoint ne limite pas nativement un axe de catégories sans retirer des observations (aucune supprimée) : toutes les observations sont exportées.",
                      sid, el.get("elementId"))
    if contenu.get("xKind") == "category" and axe_x.get("labelFormat") == "short":
        plan.signaler("info", "categories-abregees-non-exportees",
                      f"Graphique « {el.get('name')} » : l'abréviation des catégories est un réglage d'affichage TRAME ; les noms complets sont exportés (aucune modification du classeur).",
                      sid, el.get("elementId"))
    for s, v in zip(series, valeurs):
        # Le classeur et le cache natifs héritent sinon du format de l’axe principal.
        ax = axe_y2 if axe_y2 and axe(s) == "secondary" else axe_y
        donnees.add_series(s.get("label") or s["seriesKey"], v or [None],
                           number_format=F.format_excel(format_axe(ax.get("format"), True)))
    x, y, cx, cy = o["cadre"]
    gf = shapes.add_chart(XL_CHART_TYPE.BAR_CLUSTERED if principal == "bar" else XL_CHART_TYPE.COLUMN_CLUSTERED, Emu(x), Emu(y), Emu(cx), Emu(cy), donnees)
    g = gf.chart
    pa = g._chartSpace.find(".//" + qn("c:plotArea"))
    anciennes = {int(s.find(qn("c:idx")).get("val")): s for s in pa.iter(qn("c:ser"))}
    for n in [n for n in pa if n.tag not in (qn("c:layout"),)]:
        pa.remove(n)
    fmt_axe1 = '0"' + NNBSP + '"%' if pile == "percent" else F.format_excel(format_axe(axe_y.get("format"), True))
    drap1 = drapeaux_y(axe_y, ech1, fixe=(pile == "percent"))
    if pas_y(axe_y) is not None and not drap1[2] and pile != "percent":   # P10-12 (D3-C) : réglage conservé, repli explicite
        plan.signaler("info", "intervalle-y-incompatible",
                      f"Graphique « {el.get('name')} » : intervalle principal de l'axe Y ({pas_y(axe_y)}) incompatible avec l'échelle actuelle : graduations automatiques exportées, réglage conservé.",
                      sid, el.get("elementId"))
    mineur1 = mineur_y(axe_y, ech1, drap1[2])
    signaler_mineur_y(plan, el, sid, axe_y, ech1)
    drap2 = drapeaux_y(axe_y2, ech2) if axe_y2 else None
    fmt_axe2 = F.format_excel(format_axe(axe_y2.get("format"), True)) if axe_y2 else None
    fsl = fs * 0.85
    groupes = []   # ordre de dessin TRAME : aires, colonnes, courbes
    for g_ in ("area", "column", "bar", "line"):
        for quel in ("primary", "secondary"):
            membres = [i for i, s in enumerate(series) if genre(s) == g_ and axe(s) == quel]
            if membres:
                groupes.append((g_, quel, membres))
    largeur_util = W - 2 * max(4, fs * 0.5)
    saut = max(1, math.ceil(len(cats) / max(1, math.floor(largeur_util * 0.85 / (fsl * 3.6))))) if principal != "bar" else 1
    for g_, quel, membres in groupes:
        if g_ in ("column", "bar"):
            pl = _e(pa, "c:barChart")
            _e(pl, "c:barDir", "bar" if g_ == "bar" else "col")
            _e(pl, "c:grouping", {"stacked": "stacked", "percent": "percentStacked"}.get(pile, "clustered") if quel == "primary" else "clustered")
        elif g_ == "line":
            pl = _e(pa, "c:lineChart")
            _e(pl, "c:grouping", "standard")
        else:
            pl = _e(pa, "c:areaChart")
            _e(pl, "c:grouping", {"stacked": "stacked", "percent": "percentStacked"}.get(pile, "standard") if quel == "primary" else "standard")
        _e(pl, "c:varyColors", 0)
        for i in membres:
            s, ancienne = series[i], anciennes[i]
            ss = styles.get(s["seriesKey"]) or {}
            couleur = couleur_serie(st, s, i)
            ser = _e(pl, "c:ser")
            _e(ser, "c:idx", i), _e(ser, "c:order", i)
            ser.append(ancienne.find(qn("c:tx")))
            sp = _e(ser, "c:spPr")
            lw = ss.get("lineWidthPt") if _n(ss.get("lineWidthPt")) else 2
            if g_ in ("column", "bar"):
                _remplir(sp, couleur)
                _ligne(sp)
                _e(ser, "c:invertIfNegative", 0)
            elif g_ == "line":
                lop = opacite_courbe(ss)   # P12-07 : a:alpha du trait et des marqueurs de cette série seulement
                _ligne(sp, couleur, lw, rond=True, alpha=lop)
                mk = _e(ser, "c:marker")
                if ss.get("showMarkers"):
                    _e(mk, "c:symbol", "circle"), _e(mk, "c:size", max(2, min(72, int(round(ss["markerSizePt"] if _n(ss.get("markerSizePt")) else 2 * max(2.4, lw * 1.3))))))   # P10-15 : taille indépendante si renseignée
                    msp = _e(mk, "c:spPr")
                    _remplir(msp, couleur, lop)
                    _ligne(msp, "#FFFFFF", 1, alpha=lop)
                else:
                    _e(mk, "c:symbol", "none")
            else:
                _remplir(sp, couleur, 0.55 if pile else 0.16)
                _ligne(sp, couleur, lw)
            dl = etiquettes(st, s["seriesKey"])
            if dl["show"]:
                fmt = format_etiquette(dl.get("format"), (axe_y2 if quel == "secondary" else axe_y).get("format") if (axe_y2 if quel == "secondary" else axe_y) else None)
                if temps:   # D9-B : dernier point VISIBLE (limites de l'axe X), à date égale le dernier enregistré ; aucun visible -> aucune étiquette
                    mini_f, maxi_f = axe_x.get("min") if isinstance(axe_x.get("min"), str) else None, axe_x.get("max") if isinstance(axe_x.get("max"), str) else None
                    visibles = [ci for ci in range(len(cats)) if valeurs[i][ci] is not None and (not mini_f or cats[ci] >= mini_f) and (not maxi_f or cats[ci] <= maxi_f)]
                    dernier = max(visibles) if visibles else -1
                else:
                    dernier = max([ci for ci in range(len(cats)) if valeurs[i][ci] is not None] or [0])
                pos = dl["position"]
                if g_ in ("column", "bar"):
                    defaut = "ctr" if pile else "outEnd"
                    carte = {"center": "ctr", "insideEnd": "inEnd", "outsideEnd": "outEnd", "above": "outEnd", "below": "inBase"}
                    position = defaut if pos == "auto" else carte.get(pos, defaut)
                    if pile and position == "outEnd":
                        position = "inEnd"
                    dedans = position in ("ctr", "inEnd")
                elif g_ == "line":
                    position, dedans = {"below": "b", "center": "ctr"}.get(pos, "t"), False
                else:
                    position, dedans = None, False
                coul = (dl["color"] or ("#" + contraste(couleur) if dedans else couleur)).lstrip("#")
                _dlbls(ser, dl, F.format_excel(fmt), dl["fontSizePt"] or fsl * 0.95, coul, police, position, len(cats), dernier,
                       contenu_cat=dl["content"] == "category")
            ser.append(ancienne.find(qn("c:cat")))
            ser.append(ancienne.find(qn("c:val")))
            if g_ == "line":
                _e(ser, "c:smooth", 0)
        if g_ in ("column", "bar"):
            _e(pl, "c:gapWidth", max(0, min(500, int(round(st["gapWidthPct"])))) if _n(st.get("gapWidthPct")) else (52 if g_ == "bar" else 39))   # P10-15 : espacement choisi (sinon historique)
            _e(pl, "c:overlap", 100 if pile and quel == "primary" else 0)
        if g_ == "line":
            _e(pl, "c:marker", 1)
        ids = (CAT2, VAL2) if quel == "secondary" else (CAT1, VAL1)
        _e(pl, "c:axId", ids[0]), _e(pl, "c:axId", ids[1])
    if plans_zones:
        n_aux = _poser_zones(g, pa, plans_zones, len(cats))
    racine = etree.Element("x")
    txt = lambda: _txpr(racine, fsl, TEXTE, police)
    txt_x, txt_y = (lambda: _txpr_axe(racine, st.get("axisX"), fsl, police)), (lambda: _txpr_axe(racine, st.get("axisY"), fsl, police))   # P10-15 : apparence des libellés par axe
    titre_axe = lambda texte, rot=None, cle=None: _titre_axe(racine, st, cle, texte, rot, fs, police, W, H)   # P10-17 : titleStyle facultatif
    horizontal = principal == "bar"
    tx_x = titre_axe(axe_x.get("title") if axe_x.get("show") is not False else None, -5400000 if horizontal else None, "axisTitleX")
    tx_y = titre_axe(axe_y.get("title") if axe_y.get("show") is not False else None, None if horizontal else -5400000, "axisTitleY")
    bornes_t = (_jour_iso(axe_x.get("min")), _jour_iso(axe_x.get("max")))
    # V231 : PowerPoint quantifie l'axe sur c:baseTimeUnit (mois = un cran par mois civil, pas le nombre de jours).
    # L'unité se déduit de TOUTES les dates de l'axe (cats, répétitions d'une série comprises). Les seules colonnes
    # laissaient une courbe au 01/02 sur le cran de février, à un mois du 31/01 (écart réel : 1 jour).
    base_t = unite_base(cats, axe_x) if temps and any(genre(s) == "column" for s in series) else "days"
    # P12-30 : cadence, orientation, taille et zone de tracé identiques à TRAME, écrites explicitement
    horizontales = False
    noms = None
    if disp is not None:
        ls_x = axe_x.get("labelStyle") if isinstance(axe_x.get("labelStyle"), dict) else {}
        axe_txt = dict(axe_x, labelStyle=dict(ls_x, fontSizePt=disp["font"]))
        txt_x = lambda: _texte_incline(_txpr_axe(racine, axe_txt, fsl, police), disp["angle"])
        if zone_disp and not disposition_manuelle(st).get("plot"):
            st = dict(st, _zoneMarges=zone_disp)
    elif not horizontal and contenu.get("xKind") != "date":   # catégories : horizontales comme dans TRAME, même saut de libellés
        L_, _T, R_, _B, _box, _m = _zone_trame(st, principal, series, W, H, fs, ech1, axe_y, axe_y2, ech2)
        ax_fs = ((axe_x.get("labelStyle") or {}).get("fontSizePt") or fsl)
        saut = max(1, math.ceil(len(cats) / max(1, math.floor((R_ - L_) / (ax_fs * 3.6)))))
        # horizontales seulement si les noms COMPLETS tiennent (TRAME abrège à l'écran, PowerPoint ne peut pas sans changer la donnée) ;
        # sinon PowerPoint les incline lui-même et affiche le même nombre de libellés
        place = (R_ - L_) / max(1, len(cats)) * saut * 0.95
        horizontales = bool(cats) and all(AL.mesure(libelle_categorie(c, contenu.get("xKind"), axe_x), ax_fs, police) <= place for c in cats)
        # A1 : noms longs → 45°, noms complets et saut identiques à TRAME (zone de tracé comprise)
        if contenu.get("xKind") == "category" and axe_x.get("show") is not False and not isinstance(axe_x.get("ticks"), dict):
            ls_n = axe_x.get("labelStyle") if isinstance(axe_x.get("labelStyle"), dict) else {}
            libres = disposition_manuelle(st).get("plot")
            noms = AL.disposer_noms({"labels": [libelle_categorie(c, "category", axe_x) for c in cats], "left": L_, "right": R_,
                                     "minX": _box["left"], "maxExtra": 0 if libres else (R_ - L_) * 0.3,
                                     "maxHeight": H - _B - 2 if libres else (_B - _T) * 0.55, "font": ax_fs,
                                     "minFont": ax_fs if ls_n.get("fontSizePt") is not None else 7,
                                     "family": ls_n.get("fontFamily") or police, "bold": ls_n.get("bold") is True})
            horizontales = noms is None
        if noms:
            saut = noms["step"]
            axe_noms = dict(axe_x, labelStyle=dict(ls_n, fontSizePt=noms["font"]))
            txt_x = lambda: _texte_incline(_txpr_axe(racine, axe_noms, fsl, police), noms["angle"])
            if noms["cut"]:
                plan.signaler("info", "noms-axe-abreges", f"Graphique « {el.get('name')} » : noms trop longs pour la place disponible : TRAME les "
                              "abrège, PowerPoint affiche les noms complets. Données inchangées.", sid, el.get("elementId"))
            if not libres and R_ - L_ - noms["extraLeft"] > 1 and _B - noms["height"] - _T > 1:
                st = dict(st, _zoneMarges={"x": (L_ + noms["extraLeft"]) / W, "y": _T / H, "w": (R_ - L_ - noms["extraLeft"]) / W,
                                           "h": (_B - noms["height"] - _T) / H})
        elif horizontales:
            txt_x = lambda: _txpr_axe(racine, st.get("axisX"), fsl, police, rot=0)
    if disp is not None and not disp["fit"]:
        plan.signaler("info", "libelles-axe-insuffisants", f"Graphique « {el.get('name')} » : place insuffisante pour les réglages de libellés "
                      "demandés : orientation et taille conservées, un seul repère. Agrandissez le graphique ou allégez les réglages.", sid, el.get("elementId"))
    if temps:
        ax_d = _axe_date(pa, CAT1, VAL1, axe_x.get("show") is False, txt_x(), ligne_axe(axe_x, ("#" + AXE, 0.9)), axe_x, bornes_t, tx_x, grille=grille_cfg(st, "category"), base=base_t)
        if disp and disp["unit"] in ("days", "weeks", "months", "years") and disp["step"]:
            unite, pas = ("days", disp["step"] * 7) if disp["unit"] == "weeks" else (disp["unit"], disp["step"])
            _ecrire_unite_majeure(ax_d, unite, pas)
            tk_x = axe_x.get("ticks") if isinstance(axe_x.get("ticks"), dict) else {}
            if tk_x.get("mode") == "smart" and tk_x.get("keepLast") is not False:
                plan.signaler("info", "dernier-libelle-axe-temporel", f"Graphique « {el.get('name')} » : sur une échelle proportionnelle au temps, "
                              "PowerPoint compte les graduations depuis la première date : les mois affichés peuvent différer de ceux de TRAME "
                              "(ancrés sur la dernière observation). Données et positions inchangées.", sid, el.get("elementId"))
    else:
        ax_c = _axe_cat(pa, CAT1, VAL1, "l" if horizontal else "b", axe_x.get("show") is False, "maxMin" if horizontal else "minMax", txt_x(),
                 ligne_axe(axe_x, ("#" + AXE, 0.9) if not horizontal else None), saut, tx_x,
                 fmt=FORMATS_DATE_AXE.get(axe_x.get("labelFormat"), FORMATS_DATE_AXE["monthYear"]) if dates_cat else "General",
                 # P10-13 : dates écrites comme dates → axe de dates automatique pour PowerPoint (une ligne par date, c:tickMarkSkip ignoré,
                 # mesuré) : ni espacement « toutes les N » ni intermédiaires (parité chart-render.js › dateCategoryAxis)
                 grille={**grille_cfg(st, "category"), "every": None, "minor": False} if dates_cat else grille_cfg(st, "category"))
        if disp is not None:
            _libelles_categorie_dates(ax_c, pa, cats, vus, disp, None if not dates_cat else "yyyy-mm-dd" if (axe_x.get("format") or {}).get("kind") == "text"
                                      else FORMATS_DATE_AXE.get(axe_x.get("labelFormat"), FORMATS_DATE_AXE["monthYear"]), grille_cfg(st, "category"))
        elif (horizontales or noms) and ax_c.find(qn("c:tickLblSkip")) is None:
            _inserer_avant(ax_c, "c:tickLblSkip", 1, ("tickMarkSkip", "noMultiLvlLbl"))
    # P11-38 : axe de dates SANS colonne (courbes, aires) : aucune marge de demi-intervalle avant la première date ni après la dernière
    # (c:crossBetween « midCat », parité chart-render.js › flushDates). Colonnes, combinés, barres horizontales, catégories et observation
    # unique (centrée) : « between » inchangé.
    plat = (not horizontal) and contenu.get("xKind") == "date" and len(set(cats)) > 1 and all(_jour_iso(c) for c in cats)         and not any(genre(s) == "column" for s in series)
    _axe_val(pa, VAL1, CAT1, "b" if horizontal else "l", axe_y.get("show") is False, ech1, fmt_axe1, txt_y(), grille_cfg(st, "value"),
             ligne_axe(axe_y, ("#" + AXE, 0.9) if (horizontal or mineur1) else None), "max" if horizontal else "autoZero", tx_y,   # P10-12 : les marques secondaires s'appuient sur la ligne de l'axe
             entre=not plat, mineur=mineur1, min_manuel=drap1[0], max_manuel=drap1[1], pas_manuel=drap1[2], pas_grille=pas_grille_mineure(axe_y, ech1, mineur1))
    if axe_y2:
        tx_y2 = titre_axe(axe_y2.get("title") if axe_y2.get("show") else None, 5400000)
        if temps:
            _axe_date(pa, CAT2, VAL2, True, txt(), None, axe_x, bornes_t, base=base_t)
        else:
            ax_2 = _axe_cat(pa, CAT2, VAL2, "b", True, "minMax", txt(), None, fmt=FORMATS_DATE_AXE.get(axe_x.get("labelFormat"), FORMATS_DATE_AXE["monthYear"]) if dates_cat else "General")
            if disp is not None:
                ax_2.find(qn("c:auto")).set("val", "0")   # P12-30 : même espacement par observation que l'axe principal
        _axe_val(pa, VAL2, CAT2, "r", axe_y2.get("show") is False, ech2, fmt_axe2, txt(), False, ligne_axe(axe_y2, ("#" + AXE, 0.9)), "max", tx_y2, entre=not plat,
                 min_manuel=drap2[0], max_manuel=drap2[1], pas_manuel=drap2[2])
    # P10-13 (D2) : réglages de quadrillage ENREGISTRÉS mais non reproductibles fidèlement dans PowerPoint : conservés, non écrits, signalés
    _gc = grille_cfg(st, "category")
    if _gc["show"] and _gc["minor"] and (temps or dates_cat or (_gc["every"] or 1) % 2 == 0):
        plan.signaler("info", "quadrillage-intermediaire-indisponible",
                      f"Graphique « {el.get('name')} » : lignes intermédiaires du quadrillage vertical enregistrées mais non exportées (configuration temporelle ou espacement pair : "
                      "reproduction fidèle dans PowerPoint non garantie) ; réglage conservé.", sid, el.get("elementId"))
    _zone_tracage(_e(pa, "c:spPr"), st)   # P10-05
    _disposer_zone(pa, st)                # P10-03
    _cadre_graphique(g, st, police, fs)
    _box, _leg = geometrie(st, [s.get("label") or s["seriesKey"] for s in series], W, H, [genre(s) == "line" for s in series])
    legende = {"n": len(series), "legende": _leg, "noms": [s.get("label") or f"Série {i + 1}" for i, s in enumerate(series)],
               "lignes": [genre(s) == "line" for s in series]} if series else {}
    if n_aux and legende:
        legende["caches"] = list(range(n_aux))   # indices de tracé : les aires auxiliaires précèdent les courbes
    _legende_titre(g, st, legende, police, fs, W, H)
    if n_aux:
        _relier_diagnostic(g)
    _pied(g, "zero" if pile and principal == "area" else "span" if any(genre(s) in ("line", "area") for s in series) else "gap")
    return gf


# -- nuage de points ----------------------------------------------------------------------------------------------------
def _nuage(shapes, o, plan, sid, el, st, contenu, police, fs, W, H):
    series = [s for s in contenu.get("series") or [] if isinstance(s.get("cachedPoints"), list)]
    styles, axe_x, axe_y = st.get("seriesStyles") or {}, st.get("axisX") or {}, st.get("axisY") or {}
    d = XyChartData()
    xs, ys = [], []
    for s in series:
        sd = d.add_series(s.get("label") or s["seriesKey"], number_format=F.format_excel(format_axe(axe_y.get("format"), True)))
        for p in s["cachedPoints"]:
            if _n(p.get("x")) and _n(p.get("y")):
                sd.add_data_point(p["x"], p["y"])
                xs.append(p["x"]), ys.append(p["y"])
    x, y, cx, cy = o["cadre"]
    gf = shapes.add_chart(XL_CHART_TYPE.XY_SCATTER, Emu(x), Emu(y), Emu(cx), Emu(cy), d)
    g = gf.chart
    pa = g._chartSpace.find(".//" + qn("c:plotArea"))
    sc = pa.find(qn("c:scatterChart"))
    for ancien in [n for n in pa if n.tag in (qn("c:valAx"),)]:
        pa.remove(ancien)
    for n in sc.findall(qn("c:axId")):
        n.set("val", str(CAT1 if n is sc.findall(qn("c:axId"))[0] else VAL1))
    fsl = fs * 0.85
    for i, ser in enumerate(sc.findall(qn("c:ser"))):
        s = series[i]
        ss = styles.get(s["seriesKey"]) or {}
        couleur = couleur_serie(st, s, i)
        for n in [n for n in ser if n.tag in (qn("c:spPr"), qn("c:marker"), qn("c:dLbls"), qn("c:smooth"))]:
            ser.remove(n)
        tx = ser.find(qn("c:tx"))
        sp = etree.Element(qn("c:spPr"))
        lw = ss.get("lineWidthPt") if _n(ss.get("lineWidthPt")) else 2
        (_ligne(sp, couleur, lw, rond=True) if ss.get("showLine") else _ligne(sp))
        mk = etree.Element(qn("c:marker"))
        if ss.get("showMarkers") is not False or not ss.get("showLine"):
            _e(mk, "c:symbol", "circle"), _e(mk, "c:size", max(2, min(72, int(round(ss["markerSizePt"] if _n(ss.get("markerSizePt")) else 5)))))
            msp = _e(mk, "c:spPr")
            _remplir(msp, couleur, 0.85)
            _ligne(msp, "#FFFFFF", 0.75)
        else:
            _e(mk, "c:symbol", "none")
        tx.addnext(sp)
        sp.addnext(mk)
        dl = etiquettes(st, s["seriesKey"])
        if dl["show"]:
            fmt = format_etiquette(dl.get("format"), axe_y.get("format"))
            n_pts = sum(1 for p in s["cachedPoints"] if _n(p.get("x")) and _n(p.get("y")))
            racine = etree.Element("x")
            _dlbls(racine, dl, F.format_excel(fmt), dl["fontSizePt"] or fsl * 0.95, (dl["color"] or couleur).lstrip("#"), police,
                   {"below": "b", "center": "ctr"}.get(dl["position"], "t"), n_pts, n_pts - 1)
            mk.addnext(racine[0])
        smooth = ser.find(qn("c:smooth"))
        if smooth is None:
            ext = ser.find(qn("c:extLst"))
            smooth = etree.Element(qn("c:smooth"))
            (ext.addprevious(smooth) if ext is not None else ser.append(smooth))
        smooth.set("val", "0")
    sty = sc.find(qn("c:scatterStyle"))
    sty.set("val", "lineMarker")
    racine = etree.Element("x")
    txt = lambda: _txpr(racine, fsl, TEXTE, police)
    txt_x, txt_y = (lambda: _txpr_axe(racine, st.get("axisX"), fsl, police)), (lambda: _txpr_axe(racine, st.get("axisY"), fsl, police))   # P10-15 : apparence des libellés par axe
    titre_axe = lambda texte, rot=None, cle=None: _titre_axe(racine, st, cle, texte, rot, fs, police, W, H)   # P10-17 : titleStyle facultatif
    tk = axe_x.get("ticks") if isinstance(axe_x.get("ticks"), dict) else {}
    if _n(axe_x.get("min")) and _n(axe_x.get("max")) and axe_x["min"] >= axe_x["max"]:
        plan.signaler("avertissement", "limites-incompatibles",
                      f"Graphique « {el.get('name')} » : limites de l'axe X incompatibles (minimum ≥ maximum) ; échelle exportée sur [minimum ; minimum + 1], aucune borne modifiée dans TRAME.",
                      sid, el.get("elementId"))
    ech_x = _echelle_ou_bloquer(plan, el, sid, echelle, xs or [0], False, axe_x.get("min"), axe_x.get("max"), tk.get("majorStep"))
    # D11-B : minorMode none | auto | custom. Absent : intervalle valide = custom ; objet ticks présent sans intervalle = auto (V83) ; sinon aucun
    mode_m = tk.get("minorMode")
    if mode_m is None:
        mode_m = "custom" if pas_valide(tk.get("minorStep"), ech_x[0], ech_x[1]) else ("auto" if isinstance(axe_x.get("ticks"), dict) else "none")
    mineur_x = (pas_valide(tk.get("minorStep"), ech_x[0], ech_x[1]) if mode_m == "custom"
                else pas_valide(ech_x[2] / 2, ech_x[0], ech_x[1]) if mode_m == "auto" else None)
    ech_y = _echelle_ou_bloquer(plan, el, sid, echelle, ys or [0], False, axe_y.get("min"), axe_y.get("max"), pas_y(axe_y))
    drap_y = drapeaux_y(axe_y, ech_y)
    mineur_y_ = mineur_y(axe_y, ech_y, drap_y[2])
    signaler_mineur_y(plan, el, sid, axe_y, ech_y)
    fmt_x = F.format_excel(format_axe(axe_x.get("format") if (axe_x.get("format") or {}).get("kind") != "date" else {"kind": "number", "decimals": 1}, True))
    _axe_val(pa, CAT1, VAL1, "b", axe_x.get("show") is False, ech_x, fmt_x, txt_x(), grille_cfg(st, "category"), ligne_axe(axe_x, ("#" + AXE, 0.9)), "autoZero",   # P10-13 : X numérique
             titre_axe(axe_x.get("title") if axe_x.get("show") is not False else None, None, "axisTitleX"), entre=False, mineur=mineur_x,
             pas_grille=mineur_x or pas_valide(ech_x[2] / 2, ech_x[0], ech_x[1]))
    _axe_val(pa, VAL1, CAT1, "l", axe_y.get("show") is False, ech_y, F.format_excel(format_axe(axe_y.get("format"), True)), txt_y(),
             grille_cfg(st, "value"), ligne_axe(axe_y, ("#" + AXE, 0.9)), "autoZero",
             titre_axe(axe_y.get("title") if axe_y.get("show") is not False else None, -5400000, "axisTitleY"), entre=False,
             mineur=mineur_y_, min_manuel=drap_y[0], max_manuel=drap_y[1], pas_manuel=drap_y[2], pas_grille=pas_grille_mineure(axe_y, ech_y, mineur_y_))
    for axe_nuage in pa.findall(qn("c:valAx")):   # P12-30 : libellés au bord de la zone de tracé comme TRAME, même avec des valeurs négatives
        axe_nuage.find(qn("c:tickLblPos")).set("val", "low")
    _zone_tracage(_e(pa, "c:spPr"), st)   # P10-05
    _disposer_zone(pa, st)                # P10-03
    _cadre_graphique(g, st, police, fs)
    _box, _leg = geometrie(st, [s.get("label") or s["seriesKey"] for s in series], W, H)
    _legende_titre(g, st, {"n": len(series), "legende": _leg, "noms": [s.get("label") or f"Série {i + 1}" for i, s in enumerate(series)]}
                   if series else {}, police, fs, W, H)
    _pied(g, "gap")
    return gf


# -- camembert et anneau ------------------------------------------------------------------------------------------------
def _secteurs(shapes, o, plan, sid, el, st, contenu, police, fs, W, H):
    parts = list(enumerate(contenu.get("slices") or []))
    pie = st.get("pie") if isinstance(st.get("pie"), dict) else {}
    anneau = contenu["chartType"] == "doughnut"
    valeur = lambda p: p["value"] if _n(p.get("value")) and p["value"] > 0 else 0
    if pie.get("sort") in ("desc", "asc"):
        parts.sort(key=lambda ip: valeur(ip[1]), reverse=pie["sort"] == "desc")
        plan.signaler("info", "secteurs-tries", f"Graphique « {el.get('name')} » : parts écrites dans l'ordre affiché (tri "
                      f"{'décroissant' if pie['sort'] == 'desc' else 'croissant'}).", sid, el.get("elementId"))
    d = CategoryChartData(number_format="General")
    d.categories = [p.get("label") or f"Part {i + 1}" for i, p in parts]
    d.add_series(st.get("title") or "Valeurs", [p.get("value") if _n(p.get("value")) else None for _, p in parts])
    x, y, cx, cy = o["cadre"]
    gf = shapes.add_chart(XL_CHART_TYPE.DOUGHNUT if anneau else XL_CHART_TYPE.PIE, Emu(x), Emu(y), Emu(cx), Emu(cy), d)
    g = gf.chart
    pa = g._chartSpace.find(".//" + qn("c:plotArea"))
    pl = pa.find(qn("c:doughnutChart" if anneau else "c:pieChart"))
    ser = pl.find(qn("c:ser"))
    for n in [n for n in ser if n.tag in (qn("c:spPr"), qn("c:dPt"), qn("c:dLbls"), qn("c:explosion"))]:
        ser.remove(n)
    ancre = ser.find(qn("c:tx"))
    sp = etree.Element(qn("c:spPr"))
    _ligne(sp, "#FFFFFF", 1)
    ancre.addnext(sp)
    precedent = sp
    for k, (i, p) in enumerate(parts):
        couleur = ((st.get("sliceStyles") or {}).get(p.get("sliceKey")) or {}).get("color") or (PALETTE[i % len(PALETTE)])
        dpt = etree.Element(qn("c:dPt"))
        _e(dpt, "c:idx", k), _e(dpt, "c:bubble3D", 0)
        s2 = _e(dpt, "c:spPr")
        _remplir(s2, couleur)
        _ligne(s2, "#FFFFFF", 1, rond=True)
        precedent.addnext(dpt)
        precedent = dpt
    dl = etiquettes(st, None)
    dl["lastPointOnly"] = False   # sans objet pour un camembert (chart-render.js)
    if dl["show"]:
        fsl = fs * 0.85
        fmt = format_etiquette(dl.get("format"), None)
        pos = dl["position"]
        position = None if anneau else ("outEnd" if pos == "outsideEnd" else "ctr" if pos == "center" else "inEnd")
        pourcent = dl["content"] in ("percent", "categoryPercent")
        dec = fmt["decimals"] if fmt["kind"] == "percent" else 0
        fmt_pct = "0" + ("." + "0" * dec if dec else "") + '"' + NNBSP + '"%'
        racine = etree.Element("x")
        coul = (dl["color"] or "FFFFFF").lstrip("#")
        dls = _dlbls(racine, dl, fmt_pct if pourcent else F.format_excel(fmt), dl["fontSizePt"] or fsl * 0.95, coul, police, position,
                     len(parts), len(parts) - 1, contenu_cat=dl["content"] in ("category", "categoryPercent"), pourcent=pourcent,
                     separateur=" " if dl["content"] == "categoryPercent" else None)
        if not dl["color"]:   # couleur contrastée par part (TRAME) ou couleur de la part à l'extérieur
            for k, (i, p) in enumerate(parts):
                couleur = ((st.get("sliceStyles") or {}).get(p.get("sliceKey")) or {}).get("color") or PALETTE[i % len(PALETTE)]
                c2 = couleur.lstrip("#") if pos == "outsideEnd" else contraste(couleur)
                lbl = etree.Element(qn("c:dLbl"))
                _e(lbl, "c:idx", k)
                _e(lbl, "c:numFmt", formatCode=fmt_pct if pourcent else F.format_excel(fmt), sourceLinked=0)
                s3 = _e(lbl, "c:spPr")
                _e(s3, "a:noFill")
                _ligne(s3)
                _txpr(lbl, dl["fontSizePt"] or fsl * 0.95, c2, police, surlignage=dl.get("highlightColor"))   # P10-17
                if position:
                    _e(lbl, "c:dLblPos", position)
                for drap in ("showLegendKey", "showVal", "showCatName", "showSerName", "showPercent", "showBubbleSize"):
                    lbl.append(__import__("copy").deepcopy(dls.find(qn("c:" + drap))))
                if dls.find(qn("c:separator")) is not None:
                    lbl.append(__import__("copy").deepcopy(dls.find(qn("c:separator"))))
                dls.insert(k, lbl)
        precedent.addnext(dls)
    for tag in ("c:firstSliceAng", "c:holeSize"):
        n = pl.find(qn(tag))
        if n is not None:
            pl.remove(n)
    _e(pl, "c:firstSliceAng", int(pie.get("startAngleDeg") or 0) % 360)
    if anneau:
        _e(pl, "c:holeSize", max(10, min(90, int(round((pie.get("holeRatio") if _n(pie.get("holeRatio")) and pie["holeRatio"] > 0 else 0.5) * 100)))))
    vary = pl.find(qn("c:varyColors"))
    if vary is not None:
        vary.set("val", "1")
    sp = pa.find(qn("c:spPr"))
    if sp is None:
        sp = _e(pa, "c:spPr")
    _zone_tracage(sp, st)   # P10-05
    # zone de tracé = cercle du Workspace (drawPie : rayon 92 % du demi-petit côté, 72 % avec étiquettes extérieures)
    box, leg = geometrie(st, [p.get("label") or f"Part {i + 1}" for i, p in parts], W, H)
    if not _disposer_zone(pa, st):   # P10-03 : zone manuelle prioritaire, sinon le carré du cercle automatique
        w, h = box["right"] - box["left"], box["bottom"] - box["top"]
        r = max(4.0, min(w, h) / 2 * (0.72 if dl["show"] and dl["position"] == "outsideEnd" else 0.92))
        ccx, ccy = (box["left"] + box["right"]) / 2, (box["top"] + box["bottom"]) / 2
        for n in pa.findall(qn("c:layout")):
            pa.remove(n)
        pa.insert(0, _disposition(pa, (ccx - r) / W, (ccy - r) / H, 2 * r / W, 2 * r / H, interieur=True))
    _cadre_graphique(g, st, police, fs)
    _legende_titre(g, st, {"n": len(parts), "legende": leg, "noms": [p.get("label") or f"Part {i + 1}" for i, p in sorted(parts, key=lambda ip: ip[0])]} if parts else {}, police, fs, W, H)
    _pied(g, "gap")
    return gf


def legende_hors_cadre(rect, horizontale, lfs, W, H) -> bool:
    """D14 (port de chart-render.js › legendPlacementOverflow) : le bloc de légende placé automatiquement dépasse-t-il l'un
    des quatre bords de la Chart Area ? Limites du texte (dernière ligne de base + 0,3 × taille), tolérance 0,5 pt."""
    tol = 0.5
    bas = rect[1] + rect[3] - (0.2 if horizontale else 0.7) * lfs
    return rect[0] < -tol or rect[1] < -tol or rect[0] + rect[2] > W + tol or bas > H + tol


def _signaler_legende(plan, sid, el, st, contenu, fs, W, H):
    """D11 (arbitrage : signaler, ne rien changer) : si le contenu de la légende ne peut physiquement pas tenir
    dans le graphique, l'export reste natif (cadre borné, aucune entrée retirée, police inchangée) mais n'est jamais
    présenté comme conforme : avertissement « légende incomplète dans PowerPoint »."""
    if not st.get("showLegend") or contenu.get("chartType") == "doughnut" and (st.get("pie") or {}).get("arc") == "half":
        return
    if contenu.get("chartType") in ("pie", "doughnut"):
        noms = [p.get("label") or f"Part {i + 1}" for i, p in enumerate(contenu.get("slices") or [])]
        lignes = None
    else:
        series = [s for s in contenu.get("series") or [] if isinstance(s.get("cachedPoints"), list)]
        noms = [s.get("label") or f"Série {i + 1}" for i, s in enumerate(series)]
        styles = st.get("seriesStyles") or {}
        ct = contenu.get("chartType")
        lignes = None if ct == "scatter" else [(ct if ct == "bar" else ((styles.get(s["seriesKey"]) or {}).get("chartType") or ct)) == "line" for s in series]
    if not noms:
        return
    pos = st.get("legendPosition") or "bottom"
    man = disposition_manuelle(st).get("legend")
    pad = max(4, fs * 0.5)
    # D12 : légende automatique contrôlée comme la manuelle ; D13 : largeur réellement utilisée (cadre manuel, sinon boîte de tracé)
    larg = man["w"] * W if man else (W - 2 * pad if pos in ("top", "bottom") else None)
    eq, look, _ts = legende_style(st, fs)   # P10-07
    _, _, tient = legende_besoin(noms, lignes, eq, pos, W, H, larg, look)
    decalee = coupee = False
    if tient and not man:   # D14 : position réelle de la légende automatique (titre, graphique très bas)
        _box, rect = geometrie(st, noms, W, H, lignes)
        lfs = eq * 0.9
        if rect:   # P10-07 D1 : mêmes bornes que chart-render.js › drawLegend (30 % de H en horizontal ; hauteur disponible en vertical)
            if pos in ("top", "bottom"):
                coupee = round(rect[3] / (lfs * 1.5)) > int(0.3 * H / (lfs * 1.5) + 1e-9)
            else:
                coupee = len(noms) > int((H - pad - rect[1]) / (lfs * 1.6))
        decalee = not coupee and bool(rect) and legende_hors_cadre(rect, pos in ("top", "bottom"), lfs, W, H)
    if not tient:
        plan.signaler("avertissement", "legende-incomplete", f"Graphique « {el.get('name')} » : la légende ne peut pas tenir dans le graphique "
                      "(trop d'entrées, noms trop longs ou police trop grande) ; PowerPoint masquera des entrées. Agrandissez le graphique, "
                      "réduisez la police ou raccourcissez les noms.", sid, el.get("elementId"))
    elif coupee:
        # P10-07 D1 : dans TRAME les entrées en trop ne sont pas dessinées (données prioritaires) ; le PPTX garde la légende NATIVE complète
        # (rien n'est supprimé du fichier) : la différence est signalée au lieu d'être tue.
        plan.signaler("avertissement", "legende-trop-grande", f"Graphique « {el.get('name')} » : la légende occupe trop de place pour les "
                      "données ; dans TRAME, ses entrées en trop ne sont pas dessinées (données prioritaires). Le PowerPoint garde la légende "
                      "native complète : PowerPoint peut réduire la zone de tracé. Agrandissez le graphique ou réduisez la police de la légende.",
                      sid, el.get("elementId"))
    elif decalee:
        # D14 — recette PowerPoint réelle (légende à gauche, 7 parts, 18 pt, avec titre) : PowerPoint ramène la légende dans le
        # graphique, les 7 entrées restent visibles ; aucun faux « incomplète ». La position TRAME reste hors du graphique.
        plan.signaler("avertissement", "legende-decalee", f"Graphique « {el.get('name')} » : dans TRAME, la légende (placée automatiquement, "
                      "décalée par le titre ou par le manque de hauteur) dépasse du graphique. Dans PowerPoint elle est ramenée dans le "
                      "graphique (mesuré sur une légende à gauche : toutes les entrées restent visibles) et peut chevaucher le titre ; "
                      "vérifiez le rendu. Agrandissez le graphique ou réduisez la police pour obtenir la même disposition.", sid, el.get("elementId"))

    if not man:
        _bloquer_legende_illisible(plan, sid, el, st, contenu, noms, eq, pos, pad, W, H)


def _bloquer_legende_illisible(plan, sid, el, st, contenu, noms, eq, pos, pad, W, H):
    """P10-07 sécurité d'export (arbitrage du 18/11) : une légende AUTOMATIQUE qui compromet matériellement la visibilité des données
    BLOQUE l'export PowerPoint (le PPTX garde la légende native complète : PowerPoint lui sacrifie la zone de tracé — recette réelle : données
    illisibles en 90 x 100 pt / légende 30 pt). Règle déterministe, deux déclencheurs :
    1. masquage forcé : une seule rangée (horizontale) ou une seule entrée (verticale) dépasse déjà le budget D1 de TRAME (30 % de la hauteur /
       hauteur disponible) — TRAME devrait masquer la légende pour préserver les données ;
    2. zone de tracé écrasée PAR la légende : estimée (`_zone_estimee`, textes repliés) sous 20 % de la largeur ou de la hauteur avec la légende,
       au-dessus sans elle. Les noms sont remplacés par un libellé court de même nombre : un nom LONG ne bloque jamais (simple ellipse).
    Rien n'est modifié dans le modèle ; légende manuelle, masquée ou absente : jamais bloquée. Les autres diagnostics restent des avertissements."""
    lfs = eq * 0.9
    horiz = pos in ("top", "bottom")
    force = lfs * 1.5 > 0.3 * H + 1e-9 if horiz else lfs * 1.6 > H - 2 * pad + 1e-9
    ct = contenu.get("chartType")
    courts = ["Série"] * len(noms)
    avec = _zone_estimee(st, ct, courts, contenu, W, H, 3)
    sans = _zone_estimee(dict(st, showLegend=False), ct, courts, contenu, W, H, 3)
    ecrase = (avec[0] < 0.2 * W or avec[1] < 0.2 * H) and sans[0] >= 0.2 * W and sans[1] >= 0.2 * H
    if not (force or ecrase):
        return
    rang = next((k + 1 for k, ps in enumerate(getattr(plan, "slides", None) or []) if (ps.get("slide") or {}).get("slideId") == sid), None)
    plan.signaler("bloquant", "legende-donnees-illisibles", (f"Slide {rang} — " if rang else "") + f"Graphique « {el.get('name') or el.get('elementId')} » : "
                  "la légende est trop grande et risque de masquer les données dans PowerPoint. Réduisez sa taille, agrandissez le graphique ou "
                  "masquez la légende avant de relancer l'export.", sid, el.get("elementId"))


def _marges_natives(plan, sid, el, st, contenu, W, H, ct):
    """P10-10 D4 : marges intérieures (style.chartMargins) reproduites dans PowerPoint NATIF par une zone de tracé manuelle (c:plotArea/c:layout/
    c:manualLayout inner, via _disposer_zone) calculée sur les marges EFFECTIVES et les mêmes formules que le rendu TRAME. Copie d'export seulement :
    le modèle n'est jamais modifié. Une zone de tracé déjà personnalisée reste prioritaire ; pas de marges = export historique inchangé.
    Non reproduites (graphique natif et disposition automatique de PowerPoint conservés, avertissement non bloquant) : camemberts, anneaux, nuages,
    demi-anneau, zone de tracé trop petite avec ces marges. Les positions manuelles incompatibles avec les marges sont signalées, jamais déplacées."""
    nom = el.get("name") or el.get("elementId")
    if not isinstance(st.get("chartMargins"), dict) or marges_effectives(st, W, H) is None:
        return st
    cx = conflits_marges(st, W, H)
    if cx:
        plan.signaler("avertissement", "marges-positions-manuelles", f"Graphique « {nom} » : certains éléments positionnés manuellement ne respectent pas "
                      "les marges demandées. Leurs positions sont conservées.", sid, el.get("elementId"))
    if disposition_manuelle(st).get("plot"):
        return st   # zone de tracé personnalisée : prioritaire (P10-03)
    if ct in ("pie", "doughnut") and (st.get("pie") or {}).get("arc") != "half":
        return st   # secteurs : le cercle natif est déjà calculé par geometrie() sur la boîte réduite par les marges (aucune zone supplémentaire)
    if ct not in ("line", "column", "area", "bar") or (st.get("pie") or {}).get("arc") == "half":   # nuage, demi-anneau : non reproduits (reporté à l'intégration)
        plan.signaler("avertissement", "marges-interieures-non-exportees", f"Graphique « {nom} » : les marges intérieures de TRAME ne sont pas "
                      "reprises pour ce type de graphique dans le PowerPoint natif (disposition automatique de PowerPoint) ; cadre et données inchangés.",
                      sid, el.get("elementId"))
        return st
    noms = [s.get("label") or "" for s in contenu.get("series") or []]
    L, T, R, B = _zone_estimee(st, ct, noms, contenu, W, H, st.get("_niveauTextes") or 0, rect=True)
    if R - L < 0.1 * W or B - T < 0.1 * H:
        plan.signaler("avertissement", "marges-interieures-non-exportees", f"Graphique « {nom} » : ces marges laissent trop peu de place aux données : "
                      "disposition automatique de PowerPoint conservée.", sid, el.get("elementId"))
        return st
    return dict(st, _zoneMarges={"x": L / W, "y": T / H, "w": (R - L) / W, "h": (B - T) / H})


def _bloquer_zone_inexploitable(plan, sid, el, st, contenu, W, H, ct):
    """P10-10 D4-D (sécurité d'export, même mécanisme que P10-07) : un graphique dont la zone de tracé EXPORTÉE est nulle ou négative ne peut pas être
    livré silencieusement (recette réelle : 120 x 100 pt avec titre et légende = hauteur de zone nulle dans PowerPoint, avec ou sans marges).
    Disposition effective : zone native déduite des marges si elle est écrite (valide par construction), sinon disposition AUTOMATIQUE (marges absentes
    ou repliées). Estimation `_zone_estimee` (textes repliés par `niveau_repli`) ; critique = largeur ou hauteur <= 1 pt (secteurs : diamètre).
    Non évalué (jamais bloqué) : demi-anneau, composant textuel ou zone de tracé positionné manuellement (disposition choisie par l'utilisateur).
    Seuil de repli de 10 % NON utilisé comme seuil bloquant : un petit graphique lisible reste exportable. Rien n'est modifié dans le modèle."""
    if isinstance(st.get("_zoneMarges"), dict) or (st.get("pie") or {}).get("arc") == "half" or disposition_manuelle(st):
        return
    auto = {k: v for k, v in st.items() if k not in ("chartMargins", "_zoneMarges")}
    auto["_niveauTextes"] = niveau_repli(auto, contenu, W, H)
    noms = [s.get("label") or "" for s in (contenu.get("series") or contenu.get("slices") or [])]
    w, h = _zone_estimee(auto, ct, noms, contenu, W, H, auto["_niveauTextes"], rect=False)
    if w > 1.0 and h > 1.0:
        return
    rang = next((k + 1 for k, ps in enumerate(getattr(plan, "slides", None) or []) if (ps.get("slide") or {}).get("slideId") == sid), None)
    plan.signaler("bloquant", "zone-tracage-inexploitable", (f"Slide {rang} — " if rang else "") + f"Graphique « {el.get('name') or el.get('elementId')} » : "
                  "l'espace disponible ne permet pas de représenter correctement les données dans PowerPoint. Agrandissez le graphique ou réduisez "
                  "ses marges, son titre ou sa légende avant de relancer l'export.", sid, el.get("elementId"))


def ecrire_graphique(shapes, o, plan: Plan, sid):
    el = o["el"]
    st, contenu = el.get("style") or {}, el.get("content") or {}
    contenu, st = base100(contenu, st)   # base 100 (style.rebase) : copies rebasées (classeur, échelles, formats), modèle intact
    police, fs = st.get("fontFamily") or "Calibri", st.get("fontSizePt") or 11
    W, H = o["cadre"][2] / 12700, o["cadre"][3] / 12700
    ct = contenu.get("chartType")
    st = dict(st, _niveauTextes=niveau_repli(st, contenu, W, H))   # D7-B : repli borné décidé sur la zone de tracé finale (copie, modèle intact)
    _signaler_legende(plan, sid, el, st, contenu, fs, W, H)   # D11 : légende impossible à contenir
    st = _marges_natives(plan, sid, el, st, contenu, W, H, ct)   # P10-10 D4 : marges intérieures -> zone de tracé native (copie d'export)
    _bloquer_zone_inexploitable(plan, sid, el, st, contenu, W, H, ct)   # P10-10 D4-D : zone de tracé nulle ou négative = export refusé
    if etiquettes_masquees(st, contenu, W, H):   # P10-08 D3 : comme le rendu TRAME / PDF ; copie du style, modèle intact
        plan.signaler("avertissement", "etiquettes-masquees", f"Graphique « {el.get('name') or el.get('elementId')} » : certaines étiquettes "
                      "sont temporairement masquées car l'espace disponible est insuffisant (comme dans TRAME). Agrandissez le graphique ou "
                      "réduisez leur taille.", sid, el.get("elementId"))
        st = dict(st, dataLabels=dict(st.get("dataLabels") or {}, hideAll=True))
    if o["rot"]:
        plan.signaler("avertissement", "graphique-rotation", f"Graphique « {el.get('name')} » : PowerPoint ne fait pas pivoter un "
                      "graphique ; exporté sans rotation.", sid, el.get("elementId"))
    actifs = [z for z in (st.get("fillZones") or []) if isinstance(z, dict) and z.get("enabled") is True]
    if actifs and ct in ("pie", "doughnut", "scatter"):
        plan.signaler(
            "bloquant", "remplissage-pptx",
            (f"Diapositive {sid}, graphique « {el.get('name') or el.get('elementId')} » : "
             + " ; ".join(f"zone {z.get('id') or '?'} : ce type de graphique n'a pas de remplissage natif démontré" for z in actifs)
             + " Désactivez ces zones dans Accueil > Remplissage pour exporter. Le Workspace et le PDF les conservent.")[:900],
            sid, el.get("elementId"))
    if ct == "doughnut" and (st.get("pie") or {}).get("arc") == "half":
        try:
            from . import export_demi_anneau   # P6-27
        except ImportError:
            plan.signaler("bloquant", "demi-anneau-non-exporte", f"Demi-anneau « {el.get('name')} » : export natif livré par P6-27 "
                          "(jamais remplacé par une image).", sid, el.get("elementId"))
            o["resultat"] = "ecarte"
            return None
        return export_demi_anneau.ecrire(shapes, o, plan, sid, el, st, contenu, police, fs, W, H)
    if ct in ("pie", "doughnut"):
        return _secteurs(shapes, o, plan, sid, el, st, contenu, police, fs, W, H)
    if ct == "scatter":
        return _nuage(shapes, o, plan, sid, el, st, contenu, police, fs, W, H)
    return _categories(shapes, o, plan, sid, el, st, contenu, police, fs, W, H)
