"""Formes T05.22 côté serveur : géométries de l'atelier, sites d'ancrage, import PowerPoint des formes prédéfinies et des
connecteurs.

La géométrie reprend exactement celle du navigateur (`static/js/atelier/workspace-render.js`, OUTLINES et `anchor`) :
proportions par défaut de PowerPoint, sites d'ancrage au milieu de chaque côté portés sur le contour et tournés avec
l'objet. Elle sert à l'import : une extrémité de connecteur PowerPoint est attachée à un objet seulement si elle tombe
(à `TOLERANCE_PT` près) sur un site de l'atelier ; sinon elle reste libre, à sa position exacte.

Limites assumées (rapport T05.22) : les ajustements PowerPoint (tête de flèche plus longue, chevron plus creux…) ne
sont pas repris (proportions par défaut) ; un miroir simple qui n'a pas d'équivalent devient une image découpée ; le
tracé coudé ou courbe est celui de l'atelier (mêmes extrémités, chemin possiblement différent de PowerPoint).
"""
from __future__ import annotations

import math

from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE as M

from . import projets

TOLERANCE_PT = 3.0
MIN_CADRE_PT = 2.0   # cadre minimal d'un connecteur horizontal ou vertical (comme le navigateur)

# formes prédéfinies PowerPoint → shapeType (rectangle, rectangle arrondi et ellipse : conversion._FORMES)
GEOMETRIES = {M.ISOSCELES_TRIANGLE: "triangle", M.RIGHT_TRIANGLE: "rightTriangle", M.DIAMOND: "diamond",
              M.REGULAR_PENTAGON: "pentagon", M.HEXAGON: "hexagon", M.PARALLELOGRAM: "parallelogram",
              M.TRAPEZOID: "trapezoid", M.RIGHT_ARROW: "arrowRight", M.LEFT_ARROW: "arrowLeft", M.UP_ARROW: "arrowUp",
              M.DOWN_ARROW: "arrowDown", M.LEFT_RIGHT_ARROW: "arrowLeftRight", M.UP_DOWN_ARROW: "arrowUpDown",
              M.CHEVRON: "chevron", M.PENTAGON: "homePlate"}
# miroir simple (a:xfrm flipH ou flipV) : forme identique ou symétrique ; absente de la table = sans équivalent
_MIROIR_H = {"triangle": "triangle", "diamond": "diamond", "pentagon": "pentagon", "hexagon": "hexagon",
             "trapezoid": "trapezoid", "arrowRight": "arrowLeft", "arrowLeft": "arrowRight", "arrowUp": "arrowUp",
             "arrowDown": "arrowDown", "arrowLeftRight": "arrowLeftRight", "arrowUpDown": "arrowUpDown"}
_MIROIR_V = {"diamond": "diamond", "hexagon": "hexagon", "arrowRight": "arrowRight", "arrowLeft": "arrowLeft",
             "arrowUp": "arrowDown", "arrowDown": "arrowUp", "arrowLeftRight": "arrowLeftRight",
             "arrowUpDown": "arrowUpDown", "chevron": "chevron", "homePlate": "homePlate"}
ROUTES_PPTX = {"straightConnector1": "straight", "bentConnector2": "elbow", "bentConnector3": "elbow",
               "bentConnector4": "elbow", "bentConnector5": "elbow", "curvedConnector2": "curved",
               "curvedConnector3": "curved", "curvedConnector4": "curved", "curvedConnector5": "curved"}
TIRETS_PPTX = {"dash": "dashed", "lgDash": "dashed", "sysDash": "dashed", "dashDot": "dashed", "lgDashDot": "dashed",
               "lgDashDotDot": "dashed", "sysDashDot": "dashed", "sysDashDotDot": "dashed", "dot": "dotted",
               "sysDot": "dotted"}
SITES = {"top": (0, -1), "right": (1, 0), "bottom": (0, 1), "left": (-1, 0)}
_A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
_P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"


def geometrie_retournee(genre: str, flip_h: bool, flip_v: bool) -> tuple[str | None, float]:
    """(shapeType, rotation ajoutée) d'une forme en miroir ; (None, 0) si l'atelier n'a pas d'équivalent.
    Les deux miroirs ensemble font une rotation de 180°."""
    if flip_h and flip_v:
        return genre, 180.0
    if flip_h:
        return _MIROIR_H.get(genre), 0.0
    if flip_v:
        return _MIROIR_V.get(genre), 0.0
    return genre, 0.0


def miroirs(forme) -> tuple[bool, bool]:
    xfrm = forme._element.find(f".//{_A}xfrm")
    return (xfrm is not None and xfrm.get("flipH") in ("1", "true"), xfrm is not None and xfrm.get("flipV") in ("1", "true"))


def ajustee(forme) -> bool:
    """Vrai si la forme a des ajustements PowerPoint propres (proportions non reprises par l'atelier)."""
    av = forme._element.find(f".//{_A}prstGeom/{_A}avLst")
    return av is not None and av.find(f"{_A}gd") is not None


# -- géométrie (identique à workspace-render.js) ------------------------------------------------------------

def contour(genre: str, w: float, h: float) -> list | None:
    ss = min(w, h)
    if genre == "triangle":
        return [(w / 2, 0), (w, h), (0, h)]
    if genre == "rightTriangle":
        return [(0, 0), (w, h), (0, h)]
    if genre == "diamond":
        return [(w / 2, 0), (w, h / 2), (w / 2, h), (0, h / 2)]
    if genre == "pentagon":
        return [(w / 2, 0), (w, h * 0.382), (w * 0.809, h), (w * 0.191, h), (0, h * 0.382)]
    if genre in ("hexagon", "parallelogram", "trapezoid"):
        a = ss / 4
        return {"hexagon": [(a, 0), (w - a, 0), (w, h / 2), (w - a, h), (a, h), (0, h / 2)],
                "parallelogram": [(a, 0), (w, 0), (w - a, h), (0, h)],
                "trapezoid": [(a, 0), (w - a, 0), (w, h), (0, h)]}[genre]
    if genre in ("arrowRight", "arrowLeft"):
        x = w - min(ss / 2, w)
        pts = [(0, h / 4), (x, h / 4), (x, 0), (w, h / 2), (x, h), (x, h * 3 / 4), (0, h * 3 / 4)]
        return pts if genre == "arrowRight" else [(w - px, py) for px, py in pts]
    if genre in ("arrowDown", "arrowUp"):
        y = h - min(ss / 2, h)
        pts = [(w / 4, 0), (w * 3 / 4, 0), (w * 3 / 4, y), (w, y), (w / 2, h), (0, y), (w / 4, y)]
        return pts if genre == "arrowDown" else [(px, h - py) for px, py in pts]
    if genre == "arrowLeftRight":
        a = min(ss / 2, w / 2)
        return [(0, h / 2), (a, 0), (a, h / 4), (w - a, h / 4), (w - a, 0), (w, h / 2), (w - a, h), (w - a, h * 3 / 4),
                (a, h * 3 / 4), (a, h)]
    if genre == "arrowUpDown":
        a = min(ss / 2, h / 2)
        return [(w / 2, 0), (w, a), (w * 3 / 4, a), (w * 3 / 4, h - a), (w, h - a), (w / 2, h), (0, h - a),
                (w / 4, h - a), (w / 4, a), (0, a)]
    if genre in ("chevron", "homePlate"):
        a = min(ss / 2, w)
        return [(0, 0), (w - a, 0), (w, h / 2), (w - a, h), (0, h)] + ([(a, h / 2)] if genre == "chevron" else [])
    return None


def _site_local(genre: str | None, site: str, w: float, h: float) -> tuple[float, float]:
    dx, dy = SITES[site]
    cx, cy = w / 2, h / 2
    poly = contour(genre, w, h) if genre else None
    meilleur = -1.0
    for i, (ax, ay) in enumerate(poly or []):
        bx, by = poly[(i + 1) % len(poly)]
        ex, ey = bx - ax, by - ay
        den = dx * ey - dy * ex
        if abs(den) < 1e-9:
            continue
        t = ((ax - cx) * ey - (ay - cy) * ex) / den
        u = ((ax - cx) * dy - (ay - cy) * dx) / den
        if t >= 0 and -1e-9 <= u <= 1 + 1e-9 and t > meilleur:
            meilleur = t
    if meilleur >= 0:
        return cx + dx * meilleur, cy + dy * meilleur
    return cx + dx * w / 2, cy + dy * h / 2


def _tourner(px, py, cx, cy, degres):
    if not degres:
        return px, py
    a = math.radians(degres)
    c, s = math.cos(a), math.sin(a)
    return cx + (px - cx) * c - (py - cy) * s, cy + (px - cx) * s + (py - cy) * c


def _direction(vx, vy) -> str:
    if abs(vx) >= abs(vy):
        return "right" if vx >= 0 else "left"
    return "bottom" if vy >= 0 else "top"


def ancre(element: dict, site: str, largeur: float, hauteur: float) -> tuple[tuple[float, float], str]:
    """Site d'ancrage d'un élément : point en pt de diapositive et direction de sortie (rotation comprise)."""
    lay = element["layout"]
    x, y, w, h = lay["x"] * largeur, lay["y"] * hauteur, lay["width"] * largeur, lay["height"] * hauteur
    rot = lay.get("rotation") or 0
    genre = element["content"].get("shapeType") if element.get("kind") == "shape" else None
    px, py = _site_local(genre, site, w, h)
    point = _tourner(x + px, y + py, x + w / 2, y + h / 2, rot)
    return point, _direction(*_tourner(*SITES[site], 0, 0, rot))


def site_proche(element: dict, point, largeur: float, hauteur: float):
    """(site, sortie, point du site) si un site de l'élément est à TOLERANCE_PT du point, sinon None."""
    meilleur = None
    for site in SITES:
        p, sortie = ancre(element, site, largeur, hauteur)
        d = math.hypot(p[0] - point[0], p[1] - point[1])
        if d <= TOLERANCE_PT and (meilleur is None or d < meilleur[0]):
            meilleur = (d, site, sortie, p)
    return meilleur[1:] if meilleur else None


STUB_PT = 12.0   # sortie d'un tracé coudé (comme workspace-render.js)


def _js_round6(n: float) -> float:
    """Math.round(n * 1e6) / 1e6 du navigateur (demi vers +∞), pour des cadres identiques au pt près des deux côtés."""
    return math.floor(n * 1e6 + 0.5) / 1e6


def _simplifier(pts: list) -> list:
    out = []
    for p in pts:
        if not out or abs(out[-1][0] - p[0]) > 1e-6 or abs(out[-1][1] - p[1]) > 1e-6:
            out.append(p)
    i = len(out) - 2
    while i >= 1:
        a, b, c = out[i - 1], out[i], out[i + 1]
        if (abs(a[0] - b[0]) < 1e-6 and abs(b[0] - c[0]) < 1e-6) or (abs(a[1] - b[1]) < 1e-6 and abs(b[1] - c[1]) < 1e-6):
            del out[i]
        i -= 1
    return out


def _coude(p1, d1, p2, d2) -> list:
    a = (p1[0] + d1[0] * STUB_PT, p1[1] + d1[1] * STUB_PT)
    b = (p2[0] + d2[0] * STUB_PT, p2[1] + d2[1] * STUB_PT)
    h1, h2 = d1[0] != 0, d2[0] != 0
    if h1 and h2:
        if d1[0] == -d2[0] and (b[0] - a[0]) * d1[0] >= 0:
            mid = [((a[0] + b[0]) / 2, a[1]), ((a[0] + b[0]) / 2, b[1])]
        elif d1[0] == d2[0]:
            ex = max(a[0], b[0]) if d1[0] > 0 else min(a[0], b[0])
            mid = [(ex, a[1]), (ex, b[1])]
        else:
            mid = [(a[0], (a[1] + b[1]) / 2), (b[0], (a[1] + b[1]) / 2)]
    elif not h1 and not h2:
        if d1[1] == -d2[1] and (b[1] - a[1]) * d1[1] >= 0:
            mid = [(a[0], (a[1] + b[1]) / 2), (b[0], (a[1] + b[1]) / 2)]
        elif d1[1] == d2[1]:
            ey = max(a[1], b[1]) if d1[1] > 0 else min(a[1], b[1])
            mid = [(a[0], ey), (b[0], ey)]
        else:
            mid = [((a[0] + b[0]) / 2, a[1]), ((a[0] + b[0]) / 2, b[1])]
    else:
        c1 = (b[0], a[1]) if h1 else (a[0], b[1])
        if h1:
            ok1 = (c1[0] - a[0]) * d1[0] >= 0 and (c1[1] - b[1]) * d2[1] >= 0
        else:
            ok1 = (c1[1] - a[1]) * d1[1] >= 0 and (c1[0] - b[0]) * d2[0] >= 0
        mid = [c1 if ok1 else ((a[0], b[1]) if h1 else (b[0], a[1]))]
    return _simplifier([tuple(p1), a] + mid + [b, tuple(p2)])


def boite_trace(route: str, p1, sortie1, p2, sortie2) -> tuple:
    """Boîte (x0, y0, x1, y1) du tracé, en pt, calculée comme le navigateur (workspace-render.js, route / routeBox)."""
    d1 = SITES[sortie1 or _direction(p2[0] - p1[0], p2[1] - p1[1])]
    d2 = SITES[sortie2 or _direction(p1[0] - p2[0], p1[1] - p2[1])]
    if route == "elbow":
        pts = _coude(p1, d1, p2, d2)
    elif route == "curved":
        k = max(STUB_PT, math.hypot(p2[0] - p1[0], p2[1] - p1[1]) * 0.4)
        q = [p1, (p1[0] + d1[0] * k, p1[1] + d1[1] * k), (p2[0] + d2[0] * k, p2[1] + d2[1] * k), p2]
        pts = []
        for i in range(25):
            t = i / 24
            u = 1 - t
            pts.append(tuple(u * u * u * q[0][j] + 3 * u * u * t * q[1][j] + 3 * u * t * t * q[2][j] + t * t * t * q[3][j] for j in (0, 1)))
    else:
        pts = [p1, p2]
    return min(p[0] for p in pts), min(p[1] for p in pts), max(p[0] for p in pts), max(p[1] for p in pts)


def placer(element: dict, p1, p2, largeur: float, hauteur: float) -> None:
    """Cadre = boîte du tracé (droit, coudé ou courbe, 2 pt au moins), extrémités en fraction du cadre arrondi : MÊME
    calcul que le navigateur (placeConnector), pour qu'un connecteur importé soit déjà en cohérence (le Workspace ne le
    réécrit pas au premier enregistrement)."""
    k = element["content"]["connector"]
    x0, y0, x1, y1 = boite_trace(k["route"], p1, k["start"]["exit"], p2, k["end"]["exit"])
    if x1 - x0 < MIN_CADRE_PT:
        m = (x0 + x1) / 2
        x0, x1 = m - MIN_CADRE_PT / 2, m + MIN_CADRE_PT / 2
    if y1 - y0 < MIN_CADRE_PT:
        m = (y0 + y1) / 2
        y0, y1 = m - MIN_CADRE_PT / 2, m + MIN_CADRE_PT / 2
    element["layout"] = {"x": _js_round6(x0 / largeur), "y": _js_round6(y0 / hauteur), "width": _js_round6((x1 - x0) / largeur),
                         "height": _js_round6((y1 - y0) / hauteur), "rotation": 0}
    lay = element["layout"]
    fx, fy, fw, fh = lay["x"] * largeur, lay["y"] * hauteur, lay["width"] * largeur, lay["height"] * hauteur
    for bout, (px, py) in (("start", p1), ("end", p2)):
        e = k[bout]
        e["x"] = _js_round6(min(1.0, max(0.0, (px - fx) / fw)))
        e["y"] = _js_round6(min(1.0, max(0.0, (py - fy) / fh)))


# -- connecteurs PowerPoint ---------------------------------------------------------------------------------

def lire_connecteur(forme) -> dict:
    """Tracé, extrémités (pt), objets reliés (identifiants PowerPoint), pointes et tirets d'un p:cxnSp."""
    el = forme._element
    prst = el.find(f"{_P}spPr/{_A}prstGeom")
    nv = el.find(f"{_P}nvCxnSpPr/{_P}cNvCxnSpPr")
    lien = lambda nom: (nv.find(f"{_A}{nom}") if nv is not None else None)   # noqa: E731
    ln = el.find(f"{_P}spPr/{_A}ln")
    pointe = lambda nom: (ln is not None and ln.find(f"{_A}{nom}") is not None   # noqa: E731
                          and ln.find(f"{_A}{nom}").get("type", "none") != "none")
    tiret = ln.find(f"{_A}prstDash") if ln is not None else None
    return {"route": ROUTES_PPTX.get(prst.get("prst") if prst is not None else "", "straight"),
            "relie": prst is not None and prst.get("prst") in ROUTES_PPTX,
            "debut": lien("stCxn").get("id") if lien("stCxn") is not None else None,
            "fin": lien("endCxn").get("id") if lien("endCxn") is not None else None,
            "fleche_debut": pointe("headEnd"), "fleche_fin": pointe("tailEnd"),
            "tirets": TIRETS_PPTX.get(tiret.get("val")) if tiret is not None else None}


def connecteur(nom: str | None, info: dict, p1, p2, couleur: str, epaisseur: float, largeur: float, hauteur: float) -> dict:
    """Élément connecteur aux extrémités libres (elles sont attachées ensuite si elles tombent sur un site)."""
    libre = lambda: {"elementId": None, "site": None, "exit": None, "x": 0, "y": 0}   # noqa: E731
    style = {"fill": None, "stroke": couleur, "strokeWidthPt": round(epaisseur, 2)}
    if info["fleche_debut"]:
        style["arrowStart"] = "triangle"
    if info["fleche_fin"]:
        style["arrowEnd"] = "triangle"
    if info["tirets"]:
        style["strokeDash"] = info["tirets"]
    el = {"elementId": projets.nouvel_id("el"), "kind": "shape", "name": nom, "description": None, "layout": {},
          "locked": False, "detection": {"detected": False, "origin": "pptx-import"}, "bindings": [],
          "content": {"shapeType": "connector", "connector": {"route": info["route"], "start": libre(), "end": libre()}},
          "style": style}
    placer(el, p1, p2, largeur, hauteur)
    return el


def attacher(connect: dict, bout: str, cible: dict, points: list, largeur: float, hauteur: float) -> bool:
    """Attache l'extrémité `bout` à `cible` si elle tombe sur un de ses sites ; le point devient celui du site."""
    i = 0 if bout == "start" else 1
    trouve = site_proche(cible, points[i], largeur, hauteur)
    if not trouve:
        return False
    site, sortie, point = trouve
    connect["content"]["connector"][bout].update(elementId=cible["elementId"], site=site, exit=sortie)
    points[i] = point
    placer(connect, points[0], points[1], largeur, hauteur)
    return True
