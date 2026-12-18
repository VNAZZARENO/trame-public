"""Objets Query, lot 2 (10/12/2026) : graphiques Visualize de Query convertis en graphiques Trame natifs.

Spec : docs/superpowers/specs/2026-12-09-objets-query-dans-trame-design.md, section 5. Fonctions pures, sans réseau :
elles reçoivent la sortie « prête à convertir » de Query (GET /api/jobs/{id}/chart, query/viz/sortie.py) et rendent le
contenu et le style d'un graphique Trame. Tous les calculs (agrégats, top N et « Autres », classes, tendances) restent
dans Query ; Trame ne refait que deux transformations d'affichage qu'il sait déjà faire lui-même :
- base 100 : les valeurs BRUTES sont importées et la base 100 de Trame (style.rebase) est activée, pour que l'axe et
  l'export suivent le moteur de Trame (sauf avec une tendance, calculée par Query sur les valeurs en base 100) ;
- empilement 100 % : valeurs brutes, empilement « percent » de Trame.

Correspondances : bar vertical → column, horizontal → bar (empilement repris) ; line → line, aire → area ; tendance ou
moyenne mobile → série de plus ; pie → doughnut (anneau) ou pie, « Autres » gardé comme part ; scatter → scatter ;
histogram → column, catégories « [a ; b[ ». La couleur Query n'est pas importée : le thème Trame colore, et chaque série
garde son style d'une actualisation à l'autre par son NOM (mapping.series), chaque part par son libellé (mapping.slices).

Refus explicites (rien n'est inséré ni remplacé) : bulles, échelle logarithmique, histogrammes superposés, plus de
5 séries ou de 12 parts, aucune donnée, format de sortie inconnu.
"""
from __future__ import annotations

import copy
import math

FORMAT_SORTIE = 1
MAX_SERIES = 5               # trame/projets.py › MAX_SERIES, contrats.js › LIMITS.chartMaxSeries
MAX_PARTS = 12               # contrats.js › POC2.LIMITS.slices
LIBELLE_MAX = 120
PALETTE = ["#2A78D6", "#1BAF7A", "#EDA100", "#E87BA4", "#008300"]          # contrats.js › CHART_PALETTE
PALETTE_PARTS = PALETTE + ["#6E56CF", "#0E9AA7", "#D9534F", "#B5651D", "#4C9F38", "#7A8B99", "#C9971C"]
AUTRE = "#98A2B3"            # contrats.js › CHART_OTHER_COLOR : « Autres » et tendances
TYPES_CARTESIENS = ("column", "bar", "line", "area")


class RefusGraphique(ValueError):
    """Ce graphique Query n'a pas d'équivalent dans Trame : message lisible, rien n'est inséré."""


def _libelle(v) -> str:
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    s = "" if v is None else str(v)
    return s if len(s) <= LIBELLE_MAX else s[:LIBELLE_MAX - 1] + "…"


def _nombre(v):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) else None


def format_unite(unite: str, valeurs: list) -> dict:
    """Format Trame d'une unité Query. Les pourcentages de Query sont en POINTS : format percent SANS percentBasis."""
    nums = [abs(v) for v in valeurs if _nombre(v) is not None]
    grand = max(nums or [0])
    if unite in ("percent-points", "percent"):
        return {"kind": "percent", "decimals": 0 if grand >= 10 else 1, "currency": None}
    if unite == "eur":
        return {"kind": "currency", "decimals": 0, "currency": "EUR"}
    if unite in ("count", "index"):
        return {"kind": "number", "decimals": 0, "currency": None}
    entiers = all(float(v).is_integer() for v in nums)
    return {"kind": "number", "decimals": 0 if entiers or grand >= 100 else 1, "currency": None}


def refus(export: dict) -> str | None:
    """Raison pour laquelle ce graphique ne se convertit pas, ou None. Vérifié avant toute conversion."""
    if not isinstance(export, dict) or export.get("format") != FORMAT_SORTIE:
        return "Sortie de Query dans un format inconnu de cette version de Trame : mettez Trame ou Query à jour."
    t, o = export.get("type"), export.get("options") or {}
    mesures = [s for s in export.get("series") or [] if s.get("role") == "measure"]
    if t == "scatter":
        if o.get("size"):
            return f"Graphique à bulles (taille « {o['size']} ») : Trame ne trace pas de bulles. Retirez la taille dans Query."
        axes = [a for a, k in (("abscisse", "log_x"), ("ordonnée", "log_y")) if o.get(k)]
        if axes:
            return (f"Échelle logarithmique ({' et '.join(axes)}) : Trame n'a pas d'axe logarithmique, le nuage serait déformé. "
                    "Retirez l'échelle logarithmique dans Query.")
        if not any(s.get("points") for s in mesures):
            return "Aucun point à tracer."
    elif t == "histogram":
        if len(mesures) > 1:
            return (f"Histogrammes superposés ({len(mesures)} séries) : pas d'équivalent dans Trame. "
                    "Retirez la série dans Query, ou choisissez un seul fonds avec le paramètre Fonds.")
    elif t == "pie":
        n = len(export.get("categories") or [])
        if n > MAX_PARTS:
            return f"{n} parts : Trame en trace {MAX_PARTS} au plus. Réduisez le nombre de parts (« top ») dans Query."
    elif t not in ("bar", "line"):
        return f"Type de graphique Query inconnu : {t}."
    if t != "scatter" and not export.get("categories"):
        return "Aucune donnée à tracer."
    n = len(export.get("series") or [])
    if t != "pie" and n > MAX_SERIES:
        tendance = " (tendances comprises)" if n > len(mesures) else ""
        return (f"{n} séries{tendance} : Trame en trace {MAX_SERIES} au plus. Choisissez moins de fonds avec le paramètre Fonds, "
                "ou réduisez les séries dans Query.")
    return None


def convertir(export: dict) -> dict:
    """Graphique Trame neuf : {chartType, xKind, series:[{name, label, points, trend}], slices:[{label, value}], style, notes}.
    Les clés (seriesKey, sliceKey) et les couleurs sont posées par `construire` ou `fusionner`."""
    probleme = refus(export)
    if probleme:
        raise RefusGraphique(probleme)
    t, o = export["type"], export.get("options") or {}
    notes = list(export.get("notes") or [])
    style: dict = {}
    if t == "pie":
        valeurs = export["series"][0]["values"]
        parts = [{"label": _libelle(c), "value": (v if _nombre(v) is not None and v >= 0 else None)}
                 for c, v in zip(export["categories"], valeurs)]
        genre = "doughnut" if o.get("donut") else "pie"
        style["pie"] = {"startAngleDeg": 0, "holeRatio": 0.55 if genre == "doughnut" else 0, "sort": "none"}
        style["dataLabels"] = {"show": True, "position": "auto", "content": "percent",
                               "format": {"kind": "percent", "decimals": 0, "currency": None}, "fontSizePt": None, "color": None,
                               "lastPointOnly": False}
        style["axisY"] = {"show": True, "title": None, "min": None, "max": None, "format": format_unite(export.get("unit"), valeurs)}
        return {"chartType": genre, "xKind": "category", "series": [], "slices": parts, "style": style, "notes": notes,
                "rows": len(parts)}
    if t == "scatter":
        if o.get("label"):
            notes.append(f"Étiquettes des points (« {o['label']} ») non reprises : Query les montre au survol seulement.")
        series, ys, xs = [], [], []
        for s in export["series"]:
            pts = [{"x": p["x"], "y": p["y"]} for p in s.get("points") or [] if _nombre(p.get("x")) is not None and _nombre(p.get("y")) is not None]
            ys += [p["y"] for p in pts]
            xs += [p["x"] for p in pts]
            series.append({"name": s["name"], "points": pts, "trend": s.get("role") == "trend"})
        style["axisX"] = {"show": True, "title": export["x"].get("col"), "format": format_unite(export["x"].get("unit"), xs)}
        style["axisY"] = {"show": True, "title": (export.get("y") or {}).get("label") or None, "min": None, "max": None,
                          "format": format_unite(export.get("unit"), ys)}
        return {"chartType": "scatter", "xKind": "number", "series": series, "slices": [], "style": style, "notes": notes,
                "rows": sum(len(s["points"]) for s in series if not s["trend"])}
    # barres, courbes, histogrammes : une valeur par catégorie et par série
    xk = export["x"].get("kind")
    x_kind = "date" if xk == "date" else "category"
    cats = [c if x_kind == "date" else _libelle(c) for c in export["categories"]]
    if t == "bar":
        genre = "bar" if o.get("horizontal") else "column"
        if o.get("stack") in ("stacked", "percent"):
            style["stacking"] = o["stack"]
    elif t == "line":
        genre = "area" if o.get("area") else "line"
    else:
        genre = "column"
        style["gapWidthPct"] = 5
    avec_tendance = any(s.get("role") == "trend" for s in export["series"])
    rebase = t == "line" and o.get("base100") and not avec_tendance
    if t == "line" and o.get("base100") and avec_tendance:
        notes.append("Base 100 calculée par Query (tendance tracée sur les valeurs en base 100) : la base 100 de Trame n'est pas activée.")
    series, toutes = [], []
    for s in export["series"]:
        brutes = (o.get("stack") == "percent" and t == "bar") or rebase
        vals = s["raw"] if brutes and "raw" in s else s["values"]
        pts = [{"x": c, "y": _nombre(v)} for c, v in zip(cats, vals)]
        toutes += [p["y"] for p in pts]
        series.append({"name": s["name"], "points": pts, "trend": s.get("role") == "trend"})
    if rebase:
        style["rebase"] = True
    unite = "index" if rebase else ("percent" if style.get("stacking") == "percent" else export.get("unit"))
    style["axisX"] = {"show": True, "title": None,
                      "format": {"kind": "date" if x_kind == "date" else "text", "decimals": 0, "currency": None},
                      **({"timeScale": "time" if genre in ("line", "area") else "index"} if x_kind == "date" else {})}
    style["axisY"] = {"show": True, "title": None, "min": None, "max": None, "format": format_unite(unite, toutes)}
    return {"chartType": genre, "xKind": x_kind, "series": series, "slices": [], "style": style, "notes": notes,
            "rows": len(cats)}


# ---------------------------------------------------------------------------------------------------------------------
# Élément Trame : neuf (construire) ou actualisé (fusionner), clés et couleurs suivies par nom
# ---------------------------------------------------------------------------------------------------------------------

def _style_serie(i: int, genre: str, tendance: bool, utilisees: set) -> dict:
    couleur = AUTRE if tendance else next((c for c in PALETTE if c not in utilisees), PALETTE[i % len(PALETTE)])
    if genre == "scatter":
        return {"color": couleur, "lineWidthPt": 1.5, "showMarkers": not tendance, "showLine": tendance,
                **({} if tendance else {"markerSizePt": 5})}
    st = {"color": couleur, "lineWidthPt": 1.25 if tendance else 2, "showMarkers": False}
    if tendance and genre in ("column", "area"):
        st["chartType"] = "line"                         # tendance d'une aire : courbe par-dessus (graphique combiné)
    return st


def _nouvelle_cle(prefixe: str, prises: set) -> str:
    n = 1
    while f"{prefixe}{n}" in prises:
        n += 1
    prises.add(f"{prefixe}{n}")
    return f"{prefixe}{n}"


def _series_et_parts(g: dict, genre: str, anciennes_series: dict, anciennes_parts: dict, style_ancien: dict):
    """Contenu (series, slices), styles par clé et correspondances par nom. Une série ou une part déjà connue garde sa
    clé, son libellé affiché et son style ; une nouvelle prend une couleur libre du thème."""
    styles_s = dict((style_ancien or {}).get("seriesStyles") or {})
    styles_p = dict((style_ancien or {}).get("sliceStyles") or {})
    series, map_s, nv_styles_s = [], [], {}
    prises = set(anciennes_series.values())
    # Une zone inerte garde sa référence ; une nouvelle série Query ne reprend pas cette clé.
    prises.update(z[k] for z in ((style_ancien or {}).get("fillZones") or [])
                  for k in ("seriesA", "seriesB") if k in z)
    utilisees = {styles_s[k].get("color") for k in anciennes_series.values() if k in styles_s and isinstance(styles_s[k], dict)}
    for i, s in enumerate(g["series"]):
        cle = anciennes_series.get(s["name"])
        if cle is None:
            cle = _nouvelle_cle("s", prises)
            st = _style_serie(i, genre, s["trend"], utilisees)
            utilisees.add(st["color"])
        else:
            st = styles_s.get(cle) or _style_serie(i, genre, s["trend"], utilisees)
        nv_styles_s[cle] = st
        series.append({"seriesKey": cle, "label": _libelle(s["name"]), "bindingId": None, "cachedPoints": s["points"]})
        map_s.append([s["name"][:200], cle])
    parts, map_p, nv_styles_p = [], [], {}
    prises_p = set(anciennes_parts.values())
    utilisees_p = {styles_p[k].get("color") for k in anciennes_parts.values() if isinstance(styles_p.get(k), dict)}
    for i, p in enumerate(g["slices"]):
        cle = anciennes_parts.get(p["label"])
        if cle is None or cle in nv_styles_p:
            cle = _nouvelle_cle("p", prises_p)
            couleur = AUTRE if p["label"] == "Autres" else next((c for c in PALETTE_PARTS if c not in utilisees_p), PALETTE_PARTS[i % len(PALETTE_PARTS)])
            utilisees_p.add(couleur)
            nv_styles_p[cle] = {"color": couleur}
        else:
            nv_styles_p[cle] = styles_p.get(cle) or {"color": PALETTE_PARTS[i % len(PALETTE_PARTS)]}
        parts.append({"sliceKey": cle, "label": p["label"], "value": p["value"], "bindingId": None})
        map_p.append([p["label"][:200], cle])
    return series, parts, nv_styles_s, nv_styles_p, {"series": map_s, "slices": map_p}


def construire(g: dict, titre: str | None = None) -> tuple[dict, dict, dict]:
    """(content, style, mapping) d'un graphique neuf converti par `convertir`."""
    genre = g["chartType"]
    series, parts, st_s, st_p, mapping = _series_et_parts(g, genre, {}, {}, {})
    camembert = genre in ("pie", "doughnut")
    content = {"chartType": genre, "xKind": g["xKind"], "series": series}
    if camembert:
        content["slices"] = parts
    style = {"title": titre or None, "showTitle": bool(titre), "showLegend": camembert or len(series) > 1,
             "legendPosition": "right" if camembert else "bottom", "fontFamily": "Calibri", "fontSizePt": 11, "background": None,
             "showGridlines": not camembert, "seriesStyles": st_s}
    style.update(copy.deepcopy(g["style"]))
    if camembert:
        style["sliceStyles"] = st_p
    _nettoyer_types(style, genre)
    return content, style, mapping


# Clés de style qui découlent du graphique Query : reprises à « Reprendre la nouvelle version » si le graphique a changé
STYLE_DERIVE = ("stacking", "rebase", "gapWidthPct", "pie", "dataLabels")


def fusionner(el: dict, g: dict, reprise: bool) -> tuple[dict, dict, dict]:
    """(content, style, mapping) après une nouvelle lecture. Mise en forme gardée (couleurs, polices, titres, légende,
    type choisi dans Trame parmi colonnes, barres, courbes et aires) ; séries et parts suivies par leur nom. `reprise` :
    le graphique Query a changé (Reprendre la nouvelle version) : son type et ses options d'affichage s'appliquent."""
    ancien, style = el.get("content") or {}, copy.deepcopy(el.get("style") or {})
    m = (el.get("queryLink") or {}).get("mapping") or {}
    anciennes_s = {n: k for n, k in m.get("series") or []}
    anciennes_p = {n: k for n, k in m.get("slices") or []}
    genre = g["chartType"]
    if not reprise and ancien.get("chartType") in TYPES_CARTESIENS and genre in TYPES_CARTESIENS:
        genre = ancien["chartType"]                    # type choisi dans Trame (colonnes ↔ courbes) : gardé
    labels = {s.get("seriesKey"): s.get("label") for s in ancien.get("series") or [] if isinstance(s, dict)}
    series, parts, st_s, st_p, mapping = _series_et_parts(g, genre, anciennes_s, anciennes_p, style)
    for s in series:                                   # libellé renommé dans Trame : gardé, comme un en-tête de colonne
        if s["seriesKey"] in labels and labels[s["seriesKey"]]:
            s["label"] = labels[s["seriesKey"]]
    content = {**{k: v for k, v in ancien.items() if k not in ("series", "slices")}, "chartType": genre, "xKind": g["xKind"], "series": series}
    camembert = genre in ("pie", "doughnut")
    if camembert:
        content["slices"] = parts
    style["seriesStyles"] = st_s
    if camembert:
        style["sliceStyles"] = st_p
    else:
        style.pop("sliceStyles", None)
        style.pop("pie", None)
    if reprise:
        for k in STYLE_DERIVE:
            style.pop(k, None)
        for k in STYLE_DERIVE:
            if k in g["style"]:
                style[k] = copy.deepcopy(g["style"][k])
        for axe in ("axisX", "axisY"):
            if axe in g["style"]:
                style[axe] = {**(style.get(axe) or {}), **copy.deepcopy(g["style"][axe])}
    elif g["xKind"] != ancien.get("xKind") and "axisX" in g["style"]:
        style["axisX"] = {**(style.get("axisX") or {}), **copy.deepcopy(g["style"]["axisX"])}
    if not camembert and len(series) > 1 and len(ancien.get("series") or []) <= 1:
        style["showLegend"] = True                     # une deuxième série arrive : la légende devient nécessaire
    _nettoyer_types(style, genre)
    return content, style, mapping


def _nettoyer_types(style: dict, genre: str) -> None:
    """Type par série (tendance en courbe) seulement si le type principal l'admet (contrat : column, line, area, sans
    empilement)."""
    for st in (style.get("seriesStyles") or {}).values():
        if isinstance(st, dict) and "chartType" in st and (genre not in ("column", "line", "area") or style.get("stacking")
                                                          or st["chartType"] == genre):
            st.pop("chartType")
