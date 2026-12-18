"""Export PowerPoint (P6-24 à P6-27) : plan d'export → fichier .pptx en mémoire, objets NATIFS et modifiables.

python-pptx 1.0.2 + lxml pour ce que l'API ne couvre pas. Règles : aucun style hérité du thème PowerPoint (couleurs,
polices, contours écrits explicitement, `p:style` retiré) ; aucun objet remplacé par une image ; un objet non
exportable est écarté AVEC un avertissement ; aucun fichier temporaire ; aucune donnée externe lue hors du magasin
d'images et du PowerPoint d'origine du dépôt (E4).
"""
from __future__ import annotations

import base64
import io
import re
import unicodedata
import zipfile

from lxml import etree
from PIL import Image
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.oxml.ns import qn
from pptx.util import Emu

from . import export_formats as F
from .export_plan import EMU_PT, Plan, emu

NS_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
NS_P14 = "http://schemas.microsoft.com/office/powerpoint/2010/main"
NS_ASVG = "http://schemas.microsoft.com/office/drawing/2016/SVG/main"
URI_SECTIONS = "{521415D9-36F7-43E2-AB2F-B90AF26B5E84}"
URI_SVG = "{96DAC541-7B7A-43D3-8B79-37D633B846F1}"
POLICE_DEFAUT, COULEUR_TEXTE, TAILLE_TEXTE = "Calibri", "#101828", 18
MARGE_H, MARGE_V = 6, 4               # pt : workspace.css › .dm-workspace-text (padding 4 × 6)
FORMES = {"rect": MSO_SHAPE.RECTANGLE, "roundRect": MSO_SHAPE.ROUNDED_RECTANGLE, "ellipse": MSO_SHAPE.OVAL,
          "triangle": MSO_SHAPE.ISOSCELES_TRIANGLE, "rightTriangle": MSO_SHAPE.RIGHT_TRIANGLE, "diamond": MSO_SHAPE.DIAMOND,
          "pentagon": MSO_SHAPE.REGULAR_PENTAGON, "hexagon": MSO_SHAPE.HEXAGON, "parallelogram": MSO_SHAPE.PARALLELOGRAM,
          "trapezoid": MSO_SHAPE.TRAPEZOID, "arrowRight": MSO_SHAPE.RIGHT_ARROW, "arrowLeft": MSO_SHAPE.LEFT_ARROW,
          "arrowUp": MSO_SHAPE.UP_ARROW, "arrowDown": MSO_SHAPE.DOWN_ARROW, "arrowLeftRight": MSO_SHAPE.LEFT_RIGHT_ARROW,
          "arrowUpDown": MSO_SHAPE.UP_DOWN_ARROW, "chevron": MSO_SHAPE.CHEVRON, "homePlate": MSO_SHAPE.PENTAGON}
TIRETS = {"dashed": "dash", "dotted": "sysDot"}
ALIGN = {"left": "l", "center": "ctr", "right": "r", "justify": "just"}
ANCRE = {"top": "t", "middle": "ctr", "bottom": "b"}
VERTICAL = {"rotate90": "vert", "rotate270": "vert270", "stacked": "wordArtVert"}
PUCES_DEFAUT = ["•", "–", "▪", "•", "–", "▪", "▪", "▪", "▪"]   # contrats.js › POC2.DEFAULT_BULLETS
# sites de connexion PowerPoint des géométries rectangulaires et de l'ellipse
SITES = {"rect": {"top": 0, "left": 1, "bottom": 2, "right": 3}, "ellipse": {"top": 0, "left": 2, "bottom": 4, "right": 6}}
CTRL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f￾￿]")
SVG_INTERDIT = re.compile(rb"<!DOCTYPE|<!ENTITY", re.I)


class ExportImpossible(Exception):
    """Export refusé (message destiné à l'utilisateur)."""


# -- utilitaires XML -------------------------------------------------------------------------------------------------
def _sub(parent, tag, **attrs):
    return etree.SubElement(parent, qn(tag), {k: str(v) for k, v in attrs.items()})


def _couleur(parent, hexa, alpha=None):
    clr = _sub(_sub(parent, "a:solidFill"), "a:srgbClr", val=(hexa or "#000000").lstrip("#").upper())
    if alpha is not None and alpha < 1:
        _sub(clr, "a:alpha", val=int(round(max(0.0, alpha) * 100000)))
    return clr


def _nettoyer(texte: str, plan: Plan, sid, eid) -> str:
    propre = CTRL.sub("", texte)
    if propre != texte:
        plan.signaler("info", "caracteres-retires", "Caractères de contrôle non admis par PowerPoint retirés du texte.", sid, eid)
    return propre


def _sp_pr(shape):
    return shape._element.spPr


def _retirer_style(shape):
    """python-pptx ajoute `p:style` (ombre, texte clair du thème) : écart démontré en P6-23, retiré."""
    st = shape._element.find(qn("p:style"))
    if st is not None:
        shape._element.remove(st)


def _nommer(shape, el, descr=None):
    c = shape._element.find(".//" + qn("p:cNvPr"))
    if c is not None:
        c.set("name", (el.get("name") or el.get("kind") or "Objet")[:255])
        texte = descr or ((el.get("content") or {}).get("alt") if el.get("kind") == "image" else None)
        if texte:
            c.set("descr", CTRL.sub("", texte)[:1000])


def _rotation(shape, rot):
    if rot:
        shape.rotation = rot % 360


# -- texte (zones, formes, P6-24) --------------------------------------------------------------------------------------
def _marqueurs(paras):
    """workspace-render.js › listMarkers : numéro de départ de chaque séquence de liste numérotée (startAt)."""
    cont, sortie = {}, []
    for p in paras:
        niveau, liste = p.get("level") or 0, p.get("list")
        for k in [k for k in cont if k >= niveau + 1]:
            del cont[k]
        if not liste:
            cont.pop(niveau, None)
            sortie.append(None)
            continue
        if liste.get("type") == "bullet":
            cont[niveau] = {"format": "bullet"}
            sortie.append(("bullet", None))
            continue
        fmt, prev = liste.get("format") or "arabicPeriod", cont.get(niveau)
        if prev and prev.get("format") == fmt:
            n, debut = prev["n"] + 1, prev["debut"]
        else:
            n = liste.get("start") or 1
            debut = n
        cont[niveau] = {"format": fmt, "n": n, "debut": debut}
        sortie.append(("number", debut))
    return sortie


def _retrait(p):
    if p.get("indent"):
        return p["indent"]["leftPt"], p["indent"]["firstLinePt"]
    niveau = p.get("level") or 0
    return (27 * (niveau + 1), -27) if p.get("list") else (27 * niveau, 0)


def _rpr(parent, style: dict, zone: dict, tag="a:rPr"):
    """Propriétés d'un passage, TOUTES explicites (zone puis passage), dans l'ordre du schéma CT_TextCharacterProperties."""
    s = style or {}
    taille = s.get("fontSizePt") or zone.get("fontSizePt") or TAILLE_TEXTE
    gras = s.get("bold") if isinstance(s.get("bold"), bool) else bool(zone.get("bold"))
    ital = s.get("italic") if isinstance(s.get("italic"), bool) else bool(zone.get("italic"))
    soul = s.get("underline") if isinstance(s.get("underline"), bool) else bool(zone.get("underline"))
    rpr = _sub(parent, tag, lang="fr-FR", sz=int(round(taille * 100)), b=int(gras), i=int(ital), u="sng" if soul else "none",
               strike="sngStrike" if s.get("strike") else "noStrike", dirty="0")
    if isinstance(s.get("letterSpacingPt"), (int, float)) and s["letterSpacingPt"]:
        rpr.set("spc", str(int(round(s["letterSpacingPt"] * 100))))
    if s.get("baseline") == "super":
        rpr.set("baseline", "30000")
    elif s.get("baseline") == "sub":
        rpr.set("baseline", "-25000")
    _couleur(rpr, s.get("color") or zone.get("color") or COULEUR_TEXTE)
    if s.get("shadow") is True:   # ombre prédéfinie de PowerPoint (3 pt à 45°, flou 3 pt, noir à 43 %), comme le Workspace
        sh = _sub(_sub(rpr, "a:effectLst"), "a:outerShdw", blurRad=38100, dist=38100, dir=2700000, algn="tl", rotWithShape=0)
        _sub(_sub(sh, "a:srgbClr", val="000000"), "a:alpha", val=43000)
    if s.get("highlightColor"):
        _sub(_sub(rpr, "a:highlight"), "a:srgbClr", val=s["highlightColor"].lstrip("#").upper())
    police = s.get("fontFamily") or zone.get("fontFamily") or POLICE_DEFAUT
    for t in ("a:latin", "a:ea", "a:cs"):
        _sub(rpr, t, typeface=police)
    return rpr


def ecrire_paragraphes(tx_body, paras: list, zone: dict, plan: Plan, sid, eid):
    """Paragraphes TRAME → a:p (alignement, retraits, espacements, interligne, puces/numéros, passages, champs figés)."""
    for p in tx_body.findall(qn("a:p")):
        tx_body.remove(p)
    marques = _marqueurs(paras)
    for p, marque in zip(paras, marques):
        ap = _sub(tx_body, "a:p")
        gauche, premiere = _retrait(p)
        ppr = _sub(ap, "a:pPr", marL=emu(gauche), indent=emu(premiere), algn=ALIGN.get(p.get("align") or zone.get("align") or "left", "l"))
        if p.get("level"):
            ppr.set("lvl", str(min(8, int(p["level"]))))
        ls = p.get("lineSpacing")
        if ls:   # TRAME : multiple m = interligne 1,2 × m (100 % PowerPoint ≈ 1,2) ; exact = points
            ln = _sub(ppr, "a:lnSpc")
            if ls["mode"] == "exact":
                _sub(ln, "a:spcPts", val=int(round(ls["value"] * 100)))
            else:
                _sub(ln, "a:spcPct", val=int(round(ls["value"] * 100000)))
        _sub(_sub(ppr, "a:spcBef"), "a:spcPts", val=int(round((p.get("spaceBeforePt") or 0) * 100)))
        _sub(_sub(ppr, "a:spcAft"), "a:spcPts", val=int(round((p.get("spaceAfterPt") or 0) * 100)))
        premier = ((p.get("runs") or [{}])[0].get("style")) or {}
        liste = p.get("list")
        if marque is None:
            _sub(ppr, "a:buNone")
        else:
            couleur = (liste.get("color") if liste.get("type") == "bullet" else None) or premier.get("color") or zone.get("color") or COULEUR_TEXTE
            _sub(_sub(ppr, "a:buClr"), "a:srgbClr", val=couleur.lstrip("#").upper())
            if liste.get("type") == "bullet" and liste.get("sizeRatio"):
                _sub(ppr, "a:buSzPct", val=int(round(liste["sizeRatio"] * 100000)))
            police = (liste.get("font") if liste.get("type") == "bullet" else None) or premier.get("fontFamily") or zone.get("fontFamily") or POLICE_DEFAUT
            _sub(ppr, "a:buFont", typeface=police)
            if marque[0] == "bullet":
                _sub(ppr, "a:buChar", char=liste.get("char") or PUCES_DEFAUT[min(8, p.get("level") or 0)])
            else:
                _sub(ppr, "a:buAutoNum", type=liste.get("format") or "arabicPeriod", startAt=marque[1])
        runs = p.get("runs") or []
        dernier_style = {}
        for r in runs:
            texte = F.format_champ(r["field"]) if r.get("field") else (r.get("text") or "")
            if not texte and len(runs) > 1:
                continue
            texte = _nettoyer(texte, plan, sid, eid)
            dernier_style = r.get("style") or {}
            for j, morceau in enumerate(texte.split("\n")):
                if j:
                    _rpr(_sub(ap, "a:br"), dernier_style, zone)
                if morceau or j == 0:
                    ar = _sub(ap, "a:r")
                    _rpr(ar, dernier_style, zone)
                    _sub(ar, "a:t").text = morceau
        _rpr(ap, dernier_style, zone, tag="a:endParaRPr")


def _corps_texte(tx_body, zone: dict, ancre: str | None):
    """a:bodyPr : marges du Workspace, retour à la ligne, ancrage, orientation, aucun ajustement automatique."""
    bp = tx_body.find(qn("a:bodyPr"))
    for enfant in list(bp):
        bp.remove(enfant)
    margins = zone.get('textMarginsPt') or {'left':MARGE_H,'right':MARGE_H,'top':MARGE_V,'bottom':MARGE_V}
    for k, v in {"wrap": "square", "lIns": emu(margins['left']), "rIns": emu(margins['right']), "tIns": emu(margins['top']), "bIns": emu(margins['bottom']),
                 "anchor": ANCRE.get(ancre or "top", "t"), "rtlCol": "0"}.items():
        bp.set(k, str(v))
    if zone.get("textDirection") in VERTICAL:
        bp.set("vert", VERTICAL[zone["textDirection"]])
    _sub(bp, "a:noAutofit")
    ls = tx_body.find(qn("a:lstStyle"))
    if ls is None:
        bp.addnext(etree.Element(qn("a:lstStyle")))


def ecrire_texte(shapes, o, plan: Plan, sid):
    el = o["el"]
    st, c = el.get("style") or {}, el.get("content") or {}
    x, y, cx, cy = o["cadre"]
    sh = shapes.add_textbox(Emu(x), Emu(y), Emu(cx), Emu(cy))
    _corps_texte(sh._element.txBody, st, st.get("verticalAlign"))
    ecrire_paragraphes(sh._element.txBody, _paragraphes(c), st, plan, sid, el.get("elementId"))
    if st.get("background"):
        _remplir(sh, st["background"], None)
    _rotation(sh, o["rot"])
    return sh


def _paragraphes(contenu: dict) -> list:
    paras = contenu.get("paragraphs")
    if isinstance(paras, list) and paras:
        return paras
    return [{"runs": [{"text": ligne, "style": {}}], "level": 0, "list": None} for ligne in str(contenu.get("text") or "").split("\n")]


# -- formes, lignes, connecteurs ---------------------------------------------------------------------------------------
def _remplir(shape, couleur, opacite):
    sp = _sp_pr(shape)
    for n in sp.findall(qn("a:solidFill")) + sp.findall(qn("a:noFill")):
        sp.remove(n)
    fill = etree.Element(qn("a:solidFill"))
    clr = _sub(fill, "a:srgbClr", val=couleur.lstrip("#").upper())
    if isinstance(opacite, (int, float)) and opacite < 1:
        _sub(clr, "a:alpha", val=int(round(max(0.0, opacite) * 100000)))
    geo = sp.find(qn("a:prstGeom"))
    (geo.addnext(fill) if geo is not None else sp.append(fill))


def _sans_remplissage(shape):
    sp = _sp_pr(shape)
    for n in sp.findall(qn("a:solidFill")):
        sp.remove(n)
    geo = sp.find(qn("a:prstGeom"))
    nf = etree.Element(qn("a:noFill"))
    (geo.addnext(nf) if geo is not None else sp.append(nf))


def _trait(shape, st: dict, defaut_couleur=None, defaut_largeur=None, pointes=None):
    sp = _sp_pr(shape)
    for n in sp.findall(qn("a:ln")):
        sp.remove(n)
    couleur = st.get("stroke") or defaut_couleur
    largeur = st.get("strokeWidthPt") if (st.get("strokeWidthPt") or 0) > 0 else defaut_largeur
    ln = _sub(sp, "a:ln")
    if not couleur or not largeur:
        _sub(ln, "a:noFill")
        return
    ln.set("w", str(emu(largeur)))
    _couleur(ln, couleur, st.get("strokeOpacity") if isinstance(st.get("strokeOpacity"), (int, float)) else None)
    _sub(ln, "a:prstDash", val=TIRETS.get(st.get("strokeDash"), "solid"))
    _sub(ln, "a:miter", lim=800000)
    for cote, cle in (("a:headEnd", "arrowStart"), ("a:tailEnd", "arrowEnd")):
        if pointes is not None:
            _sub(ln, cote, type="triangle" if st.get(cle) == "triangle" else "none")


def ecrire_forme(shapes, o, plan: Plan, sid, deja: dict):
    el = o["el"]
    st, c = el.get("style") or {}, el.get("content") or {}
    genre = c.get("shapeType") or "rect"
    x, y, cx, cy = o["cadre"]
    if genre == "line":   # Workspace : trait horizontal au milieu du cadre, pivoté avec lui
        sh = shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Emu(x), Emu(y + cy // 2), Emu(x + cx), Emu(y + cy // 2))
        _retirer_style(sh)
        _trait(sh, st, "#24528F", 1)
        _rotation(sh, o["rot"])
        return sh
    if genre == "connector":
        return _connecteur(shapes, o, plan, sid, deja)
    sh = shapes.add_shape(FORMES.get(genre, MSO_SHAPE.RECTANGLE), Emu(x), Emu(y), Emu(cx), Emu(cy))
    if genre == 'freeform':
        from .geometries_libres import ecrire
        ecrire(_sp_pr(sh), c.get('paths'))
    _retirer_style(sh)
    if genre == "roundRect":   # Workspace : rayon 12 % (CSS) ; PowerPoint : fraction du petit côté
        sh.adjustments[0] = 0.12
    if st.get("fill"):
        _remplir(sh, st["fill"], st.get("fillOpacity"))
    else:
        _sans_remplissage(sh)
    _trait(sh, st if st.get("stroke") and (st.get("strokeWidthPt") or 0) > 0 else {}, None, None)
    zone = {"fontFamily": st.get("fontFamily"), "fontSizePt": st.get("fontSizePt") or 18, "bold": bool(st.get("bold")),
            "italic": bool(st.get("italic")), "underline": bool(st.get("underline")), "color": st.get("color") or COULEUR_TEXTE,
            "align": st.get("align") or "center"}
    tx = sh._element.txBody
    _corps_texte(tx, {}, st.get("verticalAlign") or "middle")
    if isinstance(c.get("paragraphs"), list) and c["paragraphs"]:
        ecrire_paragraphes(tx, c["paragraphs"], zone, plan, sid, el.get("elementId"))
    else:
        ecrire_paragraphes(tx, [{"runs": [{"text": "", "style": {}}], "level": 0, "list": None}], zone, plan, sid, el.get("elementId"))
    _rotation(sh, o["rot"])
    return sh


# -- géométrie des sites (port de workspace-render.js › OUTLINES, localSite, anchor) : extrémités attachées placées
#    comme le Workspace les dessine (contour réel de la forme, rotation de l'objet comprise)
DIRS = {"top": (0, -1), "right": (1, 0), "bottom": (0, 1), "left": (-1, 0)}


def _contour(genre, w, h):
    s = min(w, h)
    if genre == "triangle":
        return [(w / 2, 0), (w, h), (0, h)]
    if genre == "rightTriangle":
        return [(0, 0), (w, h), (0, h)]
    if genre == "diamond":
        return [(w / 2, 0), (w, h / 2), (w / 2, h), (0, h / 2)]
    if genre == "pentagon":
        return [(w / 2, 0), (w, h * 0.382), (w * 0.809, h), (w * 0.191, h), (0, h * 0.382)]
    if genre in ("hexagon", "parallelogram", "trapezoid"):
        a = s / 4
        return {"hexagon": [(a, 0), (w - a, 0), (w, h / 2), (w - a, h), (a, h), (0, h / 2)],
                "parallelogram": [(a, 0), (w, 0), (w - a, h), (0, h)],
                "trapezoid": [(a, 0), (w - a, 0), (w, h), (0, h)]}[genre]
    if genre in ("arrowRight", "arrowLeft"):
        x = w - min(s / 2, w)
        pts = [(0, h / 4), (x, h / 4), (x, 0), (w, h / 2), (x, h), (x, h * 3 / 4), (0, h * 3 / 4)]
        return pts if genre == "arrowRight" else [(w - p[0], p[1]) for p in pts]
    if genre in ("arrowDown", "arrowUp"):
        y = h - min(s / 2, h)
        pts = [(w / 4, 0), (w * 3 / 4, 0), (w * 3 / 4, y), (w, y), (w / 2, h), (0, y), (w / 4, y)]
        return pts if genre == "arrowDown" else [(p[0], h - p[1]) for p in pts]
    if genre == "arrowLeftRight":
        a = min(s / 2, w / 2)
        return [(0, h / 2), (a, 0), (a, h / 4), (w - a, h / 4), (w - a, 0), (w, h / 2), (w - a, h), (w - a, h * 3 / 4), (a, h * 3 / 4), (a, h)]
    if genre == "arrowUpDown":
        a = min(s / 2, h / 2)
        return [(w / 2, 0), (w, a), (w * 3 / 4, a), (w * 3 / 4, h - a), (w, h - a), (w / 2, h), (0, h - a), (w / 4, h - a), (w / 4, a), (0, a)]
    if genre in ("chevron", "homePlate"):
        a = min(s / 2, w)
        return [(0, 0), (w - a, 0), (w, h / 2), (w - a, h), (0, h)] + ([(a, h / 2)] if genre == "chevron" else [])
    return None


def _tourner(p, c, deg):
    if not deg:
        return p
    import math
    a = math.radians(deg)
    dx, dy = p[0] - c[0], p[1] - c[1]
    return (c[0] + dx * math.cos(a) - dy * math.sin(a), c[1] + dx * math.sin(a) + dy * math.cos(a))


def _ancre(cible: dict, site: str, w_slide: float, h_slide: float):
    """Point du site d'un objet (pt de slide), comme workspace-render.js › anchor."""
    l = cible.get("layout") or {}
    fx, fy, fw, fh = l.get("x", 0) * w_slide, l.get("y", 0) * h_slide, l.get("width", 0) * w_slide, l.get("height", 0) * h_slide
    d, c = DIRS.get(site, DIRS["top"]), (fw / 2, fh / 2)
    genre = (cible.get("content") or {}).get("shapeType") if cible.get("kind") == "shape" else None
    poly, meilleur = _contour(genre, fw, fh), -1.0
    for i, a in enumerate(poly or []):
        b = poly[(i + 1) % len(poly)]
        ex, ey = b[0] - a[0], b[1] - a[1]
        den = d[0] * ey - d[1] * ex
        if abs(den) < 1e-9:
            continue
        t = ((a[0] - c[0]) * ey - (a[1] - c[1]) * ex) / den
        u = ((a[0] - c[0]) * d[1] - (a[1] - c[1]) * d[0]) / den
        if t >= 0 and -1e-9 <= u <= 1 + 1e-9 and t > meilleur:
            meilleur = t
    p = (c[0] + d[0] * meilleur, c[1] + d[1] * meilleur) if meilleur >= 0 else (c[0] + d[0] * fw / 2, c[1] + d[1] * fh / 2)
    return _tourner((fx + p[0], fy + p[1]), (fx + fw / 2, fy + fh / 2), float(l.get("rotation") or 0))


def _connecteur(shapes, o, plan: Plan, sid, deja: dict):
    """Connecteur droit, coudé ou courbe ; extrémités attachées aux objets de la slide quand la géométrie le permet."""
    el = o["el"]
    st, k = el.get("style") or {}, (el.get("content") or {}).get("connector") or {}
    x, y, cx, cy = o["cadre"]
    a, b = k.get("start") or {}, k.get("end") or {}
    p1 = (x + a.get("x", 0) * cx, y + a.get("y", 0) * cy)
    p2 = (x + b.get("x", 1) * cx, y + b.get("y", 1) * cy)
    enregistres = (p1, p2)
    elements = deja.get("__elements__") or {}
    if isinstance(a.get("elementId"), str) and a["elementId"] in elements:   # extrémité attachée : site réel de l'objet
        p1 = tuple(emu(v) for v in _ancre(elements[a["elementId"]], a.get("site"), plan.largeur_pt, plan.hauteur_pt))
    if isinstance(b.get("elementId"), str) and b["elementId"] in elements:
        p2 = tuple(emu(v) for v in _ancre(elements[b["elementId"]], b.get("site"), plan.largeur_pt, plan.hauteur_pt))
    if any((p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 > EMU_PT ** 2 for p, q in zip(enregistres, (p1, p2))):
        plan.signaler("avertissement", "connecteur-reancre",
                      "Connecteur : les positions enregistrées diffèrent des sites de ses objets cibles. "
                      "L'export le réancre sur ces objets ; son tracé peut différer du Workspace.", sid, el.get("elementId"))
    route = k.get("route") or "straight"
    genre = {"straight": MSO_CONNECTOR.STRAIGHT, "elbow": MSO_CONNECTOR.ELBOW, "curved": MSO_CONNECTOR.CURVE}.get(route, MSO_CONNECTOR.STRAIGHT)
    sh = shapes.add_connector(genre, Emu(int(p1[0])), Emu(int(p1[1])), Emu(int(p2[0])), Emu(int(p2[1])))
    _retirer_style(sh)
    if route != "straight" and a.get("exit") in ("top", "bottom"):
        # départ vertical : connecteur PowerPoint pivoté de 90° (son premier segment est horizontal dans son repère)
        dx, dy = p2[0] - p1[0], p2[1] - p1[1]
        xfrm = sh._element.spPr.find(qn("a:xfrm"))
        ext_x, ext_y = abs(dy), abs(dx)
        centre = ((p1[0] + p2[0]) / 2, (p1[1] + p2[1]) / 2)
        xfrm.set("rot", "5400000")
        for att in ("flipH", "flipV"):
            xfrm.attrib.pop(att, None)
        if dy < 0:
            xfrm.set("flipH", "1")
        if dx > 0:
            xfrm.set("flipV", "1")
        off, ext = xfrm.find(qn("a:off")), xfrm.find(qn("a:ext"))
        off.set("x", str(int(centre[0] - ext_x / 2)))
        off.set("y", str(int(centre[1] - ext_y / 2)))
        ext.set("cx", str(int(ext_x)))
        ext.set("cy", str(int(ext_y)))
    _trait(sh, st, "#24528F", 1, pointes=True)
    for bout, fin in ((a, False), (b, True)):
        if bout.get("elementId"):   # attaché après l'écriture de toute la slide (la cible peut être au-dessus)
            deja.setdefault("__attaches__", []).append((sh, bout, fin, sid, el.get("elementId")))
    if route != "straight":
        plan.signaler("info", "connecteur-trace", "Connecteur coudé ou courbe : tracé recalculé par PowerPoint "
                      "(attaches conservées, coudes intermédiaires possiblement différents).", sid, el.get("elementId"))
    return sh


def _attacher(plan: Plan, deja: dict):
    for sh, bout, fin, sid, eid in deja.pop("__attaches__", []):
        cible = deja.get(bout.get("elementId"))
        if cible is None:
            continue
        forme, genre_cible = cible
        sites = SITES["ellipse"] if genre_cible == "ellipse" else SITES["rect"] if genre_cible in ("rect", "roundRect", "diamond", "text", "image", "table", "chart") else None
        if sites is None or bout.get("site") not in sites:
            plan.signaler("info", "connecteur-libre", "Extrémité de connecteur posée au même endroit mais non attachée (géométrie sans site "
                          "de connexion équivalent dans PowerPoint).", sid, eid)
            continue
        nv = sh._element.find(qn("p:nvCxnSpPr")).find(qn("p:cNvCxnSpPr"))
        lien = _sub(nv, "a:endCxn" if fin else "a:stCxn", id=forme.shape_id, idx=sites[bout["site"]])
        if not fin and nv.find(qn("a:endCxn")) is not None:   # ordre du schéma : stCxn avant endCxn
            nv.remove(lien)
            nv.insert(0, lien)


# -- images (P6-24, E2 SVG) --------------------------------------------------------------------------------------------
DATA_URI = re.compile(r"^data:image/(png|jpeg|jpg|gif|webp|svg\+xml);base64,(.+)$", re.S)
FICHIER = re.compile(r"^api/images/([0-9a-f]{24}\.(png|jpg|gif|webp|svg))$")


def _octets_image(src: str, contexte, plan: Plan, sid, eid):
    m = DATA_URI.match(src or "")
    if m:
        genre = {"jpg": "jpeg"}.get(m[1], m[1])
        brut = m[2]
        if len(brut) * 3 // 4 > contexte.limites.image_max:
            return None, None
        try:
            return base64.b64decode(brut, validate=False), genre
        except ValueError:
            return None, None
    m = FICHIER.match(src or "")
    if m and contexte.chemin_image:
        chemin = contexte.chemin_image(m[1])
        if chemin is not None and chemin.stat().st_size <= contexte.limites.image_max:
            return chemin.read_bytes(), {"jpg": "jpeg", "svg": "svg+xml"}.get(m[2], m[2])
    return None, None


def _svg_sur(octets: bytes):
    """E2 : SVG assaini ou None. Refus : DOCTYPE/entités, script, foreignObject, on*, lien externe."""
    if SVG_INTERDIT.search(octets[:4096]) or len(octets) > 50 * 1024 * 1024:
        return None
    try:
        racine = etree.fromstring(octets, etree.XMLParser(resolve_entities=False, no_network=True, huge_tree=False))
    except etree.XMLSyntaxError:
        return None
    if etree.QName(racine).localname != "svg":
        return None
    for n in racine.iter():
        if not isinstance(n.tag, str):
            continue
        if etree.QName(n).localname in ("script", "foreignObject"):
            return None
        for att, val in n.attrib.items():
            nom = etree.QName(att).localname.lower()
            if nom.startswith("on"):
                return None
            if nom == "href" and not (val.startswith("#") or val.startswith("data:image/")):
                return None
    return racine


def _rapport_svg(racine) -> float | None:
    vb = (racine.get("viewBox") or "").replace(",", " ").split()
    if len(vb) == 4:
        try:
            w, h = float(vb[2]), float(vb[3])
            return w / h if w > 0 and h > 0 else None
        except ValueError:
            pass
    try:
        w, h = (float(re.sub(r"[a-z%]+$", "", racine.get(k) or "")) for k in ("width", "height"))
        return w / h if w > 0 and h > 0 else None
    except ValueError:
        return None


def _repli_png(rapport: float) -> bytes:
    """Repli matriciel neutre (lecteurs antérieurs à PowerPoint 2016) : aucune dépendance de rendu SVG."""
    w = 64
    h = max(1, int(round(w / rapport))) if rapport else 64
    b = io.BytesIO()
    Image.new("RGBA", (w, h), (255, 255, 255, 0)).save(b, "PNG")
    return b.getvalue()


def _cadre_image(o, rapport, st):
    """image-crop.js › keptRect / fullRect : cadre PowerPoint de l'image et rognage effectif (srcRect)."""
    x, y, cx, cy = o["cadre"]
    c = st.get("crop") or {}
    kl, kt, kr, kb = (float(c.get(s) or 0) for s in ("left", "top", "right", "bottom"))
    fit = st.get("objectFit") or "contain"
    W, H = float(cx), float(cy)
    if fit in ("contain", "cover") and rapport and (1 - kt - kb) > 0:
        ka = rapport * (1 - kl - kr) / (1 - kt - kb)
        large = W / H > ka
        par_hauteur = (not large) if fit == "cover" else large
        kw, kh = (H * ka, H) if par_hauteur else (W, W / ka)
        kx, ky = (W - kw) / 2, (H - kh) / 2
    else:
        kx, ky, kw, kh = 0.0, 0.0, W, H
    fw, fh = kw / max(1e-9, 1 - kl - kr), kh / max(1e-9, 1 - kt - kb)
    fx, fy = kx - kl * fw, ky - kt * fh
    px, py, pw, ph = (0.0, 0.0, W, H) if fit == "cover" else (kx, ky, kw, kh)   # zone affichée
    rogne = ((px - fx) / fw, (py - fy) / fh, (fx + fw - px - pw) / fw, (fy + fh - py - ph) / fh)
    return (int(x + px), int(y + py), max(1, int(pw)), max(1, int(ph))), rogne


def ecrire_image(shapes, o, plan: Plan, sid, contexte):
    el = o["el"]
    st, c, eid = el.get("style") or {}, el.get("content") or {}, el.get("elementId")
    nom = el.get("name") or eid
    if not c.get("src"):
        plan.signaler("avertissement", "image-absente", f"Image « {nom} » sans fichier (cadre vide dans TRAME) : non exportée.", sid, eid)
        o["resultat"] = "ecarte"
        return None
    octets, genre = _octets_image(c["src"], contexte, plan, sid, eid)
    if octets is None:
        plan.signaler("avertissement", "image-ecartee", f"Image « {nom} » illisible ou au-delà de la limite configurée : non exportée.", sid, eid)
        o["resultat"] = "ecarte"
        return None
    svg = None
    if genre == "svg+xml":
        racine = _svg_sur(octets)
        if racine is None:
            plan.signaler("avertissement", "svg-refuse", f"Image SVG « {nom} » refusée par le contrôle de sécurité (script, lien externe "
                          "ou contenu interdit) : non exportée.", sid, eid)
            o["resultat"] = "ecarte"
            return None
        rapport = _rapport_svg(racine) or (o["cadre"][2] / o["cadre"][3])
        svg, octets = etree.tostring(racine, xml_declaration=True, encoding="UTF-8"), _repli_png(rapport)
        plan.signaler("info", "svg-natif", f"Image SVG « {nom} » : SVG natif PowerPoint 2016+ (repli neutre pour les versions "
                      "antérieures).", sid, eid)
    else:
        try:
            im = Image.open(io.BytesIO(octets))
            im.load()
            rapport = im.width / im.height if im.height else None
        except Exception:   # image corrompue
            plan.signaler("avertissement", "image-ecartee", f"Image « {nom} » illisible : non exportée.", sid, eid)
            o["resultat"] = "ecarte"
            return None
        if genre == "webp":
            b = io.BytesIO()
            im.save(b, "PNG")
            octets = b.getvalue()
            plan.signaler("info", "webp-png", f"Image « {nom} » WebP convertie en PNG sans perte.", sid, eid)
    (x, y, cx, cy), rogne = _cadre_image(o, rapport, st)
    pic = shapes.add_picture(io.BytesIO(octets), Emu(x), Emu(y), Emu(cx), Emu(cy))
    pic.crop_left, pic.crop_top, pic.crop_right, pic.crop_bottom = rogne
    if svg is not None:
        _ajouter_svg(pic, svg)
    _rotation(pic, o["rot"])
    return pic


def _ajouter_svg(pic, svg: bytes):
    """a:blip/a:extLst/asvg:svgBlip : image SVG d'origine, affichée par PowerPoint 2016+ (format écrit par PowerPoint)."""
    from pptx.opc.package import Part
    from pptx.opc.packuri import PackURI
    from pptx.opc.constants import RELATIONSHIP_TYPE as RT
    partie_slide = pic.part
    paquet = partie_slide.package
    n = 1 + sum(1 for p in paquet.iter_parts() if str(p.partname).startswith("/ppt/media/image") and str(p.partname).endswith(".svg"))
    part = Part(PackURI(f"/ppt/media/image_svg{n}.svg"), "image/svg+xml", paquet, svg)
    rid = partie_slide.relate_to(part, RT.IMAGE)
    blip = pic._element.find(".//" + qn("a:blip"))
    ext = _sub(_sub(blip, "a:extLst"), "a:ext", uri=URI_SVG)
    etree.SubElement(ext, f"{{{NS_ASVG}}}svgBlip", nsmap={"asvg": NS_ASVG}).set(qn("r:embed"), rid)


# -- slides, sections, base ------------------------------------------------------------------------------------------
def _fond(slide, couleur):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = RGBColor.from_string(couleur.lstrip("#").upper())


def _sections(prs, plan: Plan, projet: dict, ids_pptx: list):
    pres = prs.part._element
    ext_lst = pres.find(qn("p:extLst"))
    if ext_lst is not None:   # E4 : sections du fichier d'origine retirées (elles visaient ses slides)
        for ext in [e for e in ext_lst if e.get("uri") == URI_SECTIONS]:
            ext_lst.remove(ext)
    sections = projet.get("sections") or []
    if not sections:
        return
    if ext_lst is None:
        ext_lst = _sub(pres, "p:extLst")
    ext = _sub(ext_lst, "p:ext", uri=URI_SECTIONS)
    lst = etree.SubElement(ext, f"{{{NS_P14}}}sectionLst", nsmap={"p14": NS_P14})
    ordre = [ps["slide"].get("slideId") for ps in plan.slides]
    debuts = [ordre.index(s["startSlideId"]) for s in sections if s.get("startSlideId") in ordre]
    for k, (sec, debut) in enumerate(zip(sections, debuts)):
        fin = debuts[k + 1] if k + 1 < len(debuts) else len(ordre)
        s = etree.SubElement(lst, f"{{{NS_P14}}}section", name=sec.get("name") or "Section",
                             id="{%08X-0000-4000-8000-%012X}" % (k + 1, k + 1))
        ids = etree.SubElement(s, f"{{{NS_P14}}}sldIdLst")
        for i in range(debut, fin):
            etree.SubElement(ids, f"{{{NS_P14}}}sldId", id=str(ids_pptx[i]))


def _verifier_origine(octets: bytes):
    """E4/G8 : conserver un theme ne doit pas recopier de macro ni de relation externe.

    Refus explicite plutot qu'une suppression silencieuse ou une reconstruction vierge.
    Aucun lien externe n'est suivi et le fichier d'origine reste intact.
    """
    with zipfile.ZipFile(io.BytesIO(octets)) as source:
        macros = any(n.lower().endswith("/vbaproject.bin") for n in source.namelist())
        externes = False
        parser = etree.XMLParser(resolve_entities=False, no_network=True)
        for nom in source.namelist():
            if not nom.endswith(".rels"):
                continue
            relations = etree.fromstring(source.read(nom), parser=parser)
            for relation in relations:
                macros = macros or relation.get("Type", "").lower().endswith(("/vbaproject", "/vbadata"))
                externes = externes or relation.get("TargetMode", "").lower() == "external"
        if macros or externes:
            motifs = (["des macros VBA"] if macros else []) + (["des relations externes"] if externes else [])
            raise ExportImpossible("Le PowerPoint d'origine contient " + " et ".join(motifs) +
                                   " : export refuse. Retirez ces contenus de la source puis reimportez-la ; "
                                   "le fichier d'origine n'a pas ete modifie.")


def _base(plan: Plan, contexte):
    """E4 : copie en mémoire du PowerPoint d'origine sans ses slides (masques, dispositions, thème gardés), ou vierge."""
    if plan.mode == "conservation":
        _verifier_origine(contexte.source_pptx)
        prs = Presentation(io.BytesIO(contexte.source_pptx))
        from .commentaires_pptx import AUTHOR_RELS
        for rel in list(prs.part.rels.values()):
            if rel.reltype in AUTHOR_RELS:prs.part.drop_rel(rel.rId)
        lst = prs.slides._sldIdLst
        for sld in list(lst):
            prs.part.drop_rel(sld.get(qn("r:id")))
            lst.remove(sld)
        pres = prs.part._element
        for tag in ("p:custShowLst",):   # diaporamas personnalisés : ils visaient les slides retirées
            n = pres.find(qn(tag))
            if n is not None:
                pres.remove(n)
    else:
        prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(emu(plan.largeur_pt)), Emu(emu(plan.hauteur_pt))
    return prs


def _disposition_pptx(prs, plan: Plan, ps):
    if plan.mode != "conservation":
        return prs.slide_layouts[6]
    nom = re.sub(r" \(sans décor\)$", "", ((ps.get("disposition") or {}).get("name") or ""))
    for maitre in prs.slide_masters:
        for disp in maitre.slide_layouts:
            if disp.name == nom or (nom and disp.name.startswith(nom)):
                return disp
    plan.signaler("avertissement", "disposition-introuvable", f"Disposition d'origine « {nom or 'inconnue'} » introuvable : slide "
                  "écrite sur une disposition vierge du fichier d'origine.", ps["slide"].get("slideId"))
    for disp in prs.slide_layouts:
        if not [s for s in disp.placeholders]:
            return disp
    return prs.slide_layouts[0]


# -- P9-03 : bordures du cadre des zones de texte et des graphiques (style.frameBorder) ----------------------------------
# Décision (12/11) : quatre côtés actifs = contour natif de l'objet (a:ln de la zone de texte, a:ln du
# chartSpace d'un graphique) ; côtés partiels = une ligne native (p:cxnSp) par côté, à la position exacte du bord,
# regroupée avec l'objet (groupe technique, ou groupe TRAME existant : jamais de groupe imbriqué). Chaque ligne porte la
# marque MARQUE_BORDURE dans son texte de remplacement : l'import la reconnaît et la rend à style.frameBorder (aucune
# ligne ajoutée à chaque aller-retour). Aucune image, contenu et données de l'objet inchangés.
COTES_CADRE = ("top", "right", "bottom", "left")
LIBELLES_COTES = {"top": "haut", "right": "droite", "bottom": "bas", "left": "gauche"}
MARQUE_BORDURE = "TRAME:bordure:"


def cadre_actif(el: dict) -> dict | None:
    """style.frameBorder d'une zone de texte ou d'un graphique, s'il dessine au moins un côté."""
    if el.get("kind") not in ("text", "chart"):
        return None
    fb = (el.get("style") or {}).get("frameBorder")
    if not isinstance(fb, dict) or not fb.get("enabled") or not isinstance(fb.get("sides"), dict):
        return None
    return fb if any(fb["sides"].get(c) for c in COTES_CADRE) else None


def cadre_complet(fb: dict) -> bool:
    return all(fb["sides"].get(c) for c in COTES_CADRE)


def _ln_cadre(ln, fb: dict):
    ln.set("w", str(emu(fb["widthPt"])))
    if (fb.get("dash") or "solid") == "solid":
        ln.set("cap", "sq")   # coins fermés comme dans l'atelier (bordure CSS)
    _couleur(ln, fb["color"])
    _sub(ln, "a:prstDash", val=TIRETS.get(fb.get("dash"), "solid"))
    _sub(ln, "a:miter", lim=800000)


def _contour_cadre(sh, fb: dict) -> bool:
    """Quatre côtés : contour natif. Faux si l'objet n'a pas de contour natif accessible (lignes alors)."""
    if getattr(sh, "has_chart", False) and sh.has_chart:
        sp = sh.chart._chartSpace.find(qn("c:spPr"))
        if sp is None:
            return False
        ancien = sp.find(qn("a:ln"))
        ln = etree.Element(qn("a:ln"))
        if ancien is not None:
            ancien.addprevious(ln)
            sp.remove(ancien)
        else:
            sp.append(ln)
        _ln_cadre(ln, fb)
        return True
    if sh._element.tag != qn("p:sp"):
        return False
    sp = _sp_pr(sh)
    for n in sp.findall(qn("a:ln")):
        sp.remove(n)
    _ln_cadre(_sub(sp, "a:ln"), fb)
    return True


def _lignes_cadre(shapes, o, fb: dict, sh):
    """Une ligne native par côté actif, sur le bord du cadre (rotation de la zone de texte comprise)."""
    x, y, cx, cy = o["cadre"]
    rot = o["rot"] if o["genre"] == "text" else 0   # un graphique est exporté sans rotation (avertissement existant)
    centre = (x + cx / 2, y + cy / 2)
    bords = {"top": ((x, y), (x + cx, y)), "right": ((x + cx, y), (x + cx, y + cy)),
             "bottom": ((x, y + cy), (x + cx, y + cy)), "left": ((x, y), (x, y + cy))}
    nom = o["el"].get("name") or o["genre"]
    for c in COTES_CADRE:
        if not fb["sides"].get(c):
            continue
        (x1, y1), (x2, y2) = (_tourner(pt, centre, rot) for pt in bords[c])
        ligne = shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Emu(round(x1)), Emu(round(y1)), Emu(round(x2)), Emu(round(y2)))
        sp = _sp_pr(ligne)
        for n in sp.findall(qn("a:ln")):
            sp.remove(n)
        _ln_cadre(_sub(sp, "a:ln"), fb)
        nv = ligne._element.find(".//" + qn("p:cNvPr"))
        nv.set("name", f"Bordure {LIBELLES_COTES[c]} — {nom}"[:255])
        nv.set("descr", f"{MARQUE_BORDURE}{c}:{sh.shape_id}")


def _ecrire_objet(shapes, o, plan: Plan, sid, contexte, deja):
    g = o["genre"]
    if g == "text":
        return ecrire_texte(shapes, o, plan, sid)
    if g == "shape":
        return ecrire_forme(shapes, o, plan, sid, deja)
    if g == "image":
        return ecrire_image(shapes, o, plan, sid, contexte)
    if g == "table" and contexte.ecrire_tableau:
        return contexte.ecrire_tableau(shapes, o, plan, sid)
    if g == "chart" and contexte.ecrire_graphique:
        return contexte.ecrire_graphique(shapes, o, plan, sid)
    return None


def ecrire(plan: Plan, projet: dict, contexte) -> bytes:
    if plan.bloquant:
        raise ExportImpossible("Export impossible : " + " ; ".join(a["message"] for a in plan.avertissements if a["niveau"] == "bloquant")[:900])
    suivi = getattr(contexte, "suivi", None)   # P10-02 : progression réelle (slides écrites) et annulation coopérative
    prs = _base(plan, contexte)
    comment_slides, comment_shapes = {}, {}
    for rang, ps in enumerate(plan.slides):
        if suivi is not None:
            suivi.marquer("generation", rang, len(plan.slides))
        s, sid = ps["slide"], ps["slide"].get("slideId")
        slide = prs.slides.add_slide(_disposition_pptx(prs, plan, ps))
        comment_slides[sid] = slide
        for ph in list(slide.placeholders):   # espaces réservés vides de la disposition : retirés (contenu = TRAME)
            ph._element.getparent().remove(ph._element)
        if ps["masquer_decor"]:
            slide._element.set("showMasterSp", "0")
        fond = s.get("background")
        if fond and not (plan.mode == "conservation" and fond == (ps.get("disposition") or {}).get("background") and not ps["masquer_decor"]):
            _fond(slide, fond)
        if s.get("hidden"):
            slide._element.set("show", "0")
        if isinstance(s.get("notes"), str) and s["notes"]:   # notes de l'orateur (texte brut, une ligne par paragraphe)
            slide.notes_slide.notes_text_frame.text = s["notes"]
        deja, groupes = {"__elements__": {e.get("elementId"): e for e in s.get("elements") or []}}, {}
        for o in ps["objets"]:
            if not o["ecrire"]:
                continue
            cible = slide.shapes
            if o["groupe"]:
                if o["groupe"] not in groupes:
                    groupes[o["groupe"]] = slide.shapes.add_group_shape()
                    nom = o["el"].get("groupName")   # P8-06 : nom donné dans le volet de sélection
                    groupes[o["groupe"]].name = nom if isinstance(nom, str) and nom.strip() else "Groupe"   # validé (projets.py), échappé par lxml
                cible = groupes[o["groupe"]].shapes
            fb, technique = cadre_actif(o["el"]), None   # P9-03
            if fb and not cadre_complet(fb) and not o["groupe"]:   # côtés partiels : groupe technique objet + lignes
                technique = cible.add_group_shape()
                technique.name = f"{o['el'].get('name') or o['genre']} (bordures)"[:255]
                cible = technique.shapes
            sh = _ecrire_objet(cible, o, plan, sid, contexte, deja)
            if sh is None:
                if technique is not None:
                    technique._element.getparent().remove(technique._element)
                o.setdefault("resultat", "ecarte")
                continue
            o["resultat"] = "natif"
            _nommer(sh, o["el"], o.get("descr"))
            if fb and not (cadre_complet(fb) and _contour_cadre(sh, fb)):
                _lignes_cadre(cible, o, fb, sh)
            comment_shapes[(sid,o['el'].get('elementId'))] = sh
            geo = ((o["el"].get("content") or {}).get("shapeType") or "rect") if o["genre"] == "shape" else o["genre"]
            deja[o["el"].get("elementId")] = (sh, "ellipse" if geo == "ellipse" else geo)
        _attacher(plan, deja)
    _sections(prs, plan, projet, [int(s.get("id")) for s in prs.slides._sldIdLst])
    from . import commentaires_pptx
    try:commentaires_pptx.ecrire(prs,projet,getattr(contexte,'comment_entries',None) or [],comment_slides,comment_shapes,getattr(contexte,'comment_format','modern'))
    except commentaires_pptx.CommentaireInvalide as exc:raise ExportImpossible(str(exc)) from exc
    if suivi is not None:
        suivi.marquer("finalisation", len(plan.slides), len(plan.slides))
    sortie = io.BytesIO()
    prs.save(sortie)   # non interruptible
    if suivi is not None:
        suivi.verifier()   # P10-02 : annulée pendant l'enregistrement : octets abandonnés, jamais une réussite
    octets = sortie.getvalue()
    if len(octets) > contexte.limites.taille_max:
        raise ExportImpossible(f"Fichier produit trop lourd ({len(octets) // 1024 // 1024} Mo) : au-delà de la limite configurée "
                               f"({contexte.limites.taille_max // 1024 // 1024} Mo).")
    return octets


def nom_fichier(nom: str) -> tuple[str, str]:
    """(nom ASCII sûr, nom UTF-8 complet) pour Content-Disposition."""
    propre = re.sub(r'[\\/:*?"<>|\x00-\x1f]+', " ", nom or "Presentation").strip() or "Presentation"
    simple = propre.translate(str.maketrans({"\u2014": "-", "\u2013": "-", "\u2019": "'", "\u00ab": "", "\u00bb": "", "\u00a0": " ", "\u202f": " "}))
    ascii_ = " ".join(unicodedata.normalize("NFKD", simple).encode("ascii", "ignore").decode().split()) or "Presentation"
    return ascii_[:120] + ".pptx", propre[:120] + ".pptx"
