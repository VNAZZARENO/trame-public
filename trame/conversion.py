"""Reconstruction d'un .pptx en projet de l'atelier (schéma « Project » du POC).

Chaque forme devient un élément modifiable : graphes (camemberts et anneaux compris) et
tableaux avec les données du fichier, textes avec leur premier style, formes simples, images.
Ce que l'atelier ne sait pas dessiner (anneaux à plusieurs séries, camemberts de plus de 12
parts, secteurs de secteurs, SmartArt, formes libres, objets incorporés, images EMF) est repris
en image, découpée dans le rendu LibreOffice de la diapositive quand il existe.

Les coordonnées passent en fraction de la diapositive et les tailles restent en points :
le projet garde le format d'origine (`slideSize` : 16:9, 4:3, A4 paysage...), que le
Workspace respecte.
"""
from __future__ import annotations

import colorsys
import copy
import io
import math
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_LEGEND_POSITION, XL_TICK_MARK
from pptx.enum.dml import MSO_COLOR_TYPE, MSO_FILL, MSO_THEME_COLOR
from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE, MSO_SHAPE_TYPE, PP_PLACEHOLDER
from pptx.opc.constants import RELATIONSHIP_TYPE as RT
from pptx.oxml.ns import qn
from pptx.util import Emu

from config import Settings

from . import formes, poc2, projets
from .lecture import ErreurLecture, _repere_groupe

PALETTE = ["#2A78D6", "#1BAF7A", "#EDA100", "#E87BA4", "#008300"]
MAX_LIAISONS_TABLEAU = 80
HAUTEUR_LIGNE = (4.0, 400.0)   # contrat : style.rowStyles.heightPt de 4 à 400 pt (contrats.js LIMITS, poc2._STYLE_LIGNE)
TAILLE_POLICE_MIN = 1.0   # P11-16 : tailles de police importées de 1 à 4 000 pt, comme le contrat (poc2._TAILLE, contrats.js LIMITS) ; avant : 2 à 200 pt
TAILLE_POLICE_MAX = 4000.0
_A = "http://schemas.openxmlformats.org/drawingml/2006/main"
# P9-03 : bordures du cadre (zones de texte, graphiques). Mêmes constantes que trame/export_pptx.py : une ligne
# technique exportée pour un côté porte MARQUE_BORDURE + côté + identifiant PowerPoint de l'objet (texte de remplacement).
COTES_CADRE = ("top", "right", "bottom", "left")
MARQUE_BORDURE = "TRAME:bordure:"

_NS = {"a": _A, "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
       "c": "http://schemas.openxmlformats.org/drawingml/2006/chart"}

# noms du schéma de couleurs ; tx1, bg1, tx2, bg2 passent ensuite par la table du masque (p:clrMap)
_THEME = {MSO_THEME_COLOR.TEXT_1: "tx1", MSO_THEME_COLOR.DARK_1: "dk1", MSO_THEME_COLOR.BACKGROUND_1: "bg1",
          MSO_THEME_COLOR.LIGHT_1: "lt1", MSO_THEME_COLOR.TEXT_2: "tx2", MSO_THEME_COLOR.DARK_2: "dk2",
          MSO_THEME_COLOR.BACKGROUND_2: "bg2", MSO_THEME_COLOR.LIGHT_2: "lt2",
          MSO_THEME_COLOR.ACCENT_1: "accent1", MSO_THEME_COLOR.ACCENT_2: "accent2",
          MSO_THEME_COLOR.ACCENT_3: "accent3", MSO_THEME_COLOR.ACCENT_4: "accent4",
          MSO_THEME_COLOR.ACCENT_5: "accent5", MSO_THEME_COLOR.ACCENT_6: "accent6",
          MSO_THEME_COLOR.HYPERLINK: "hlink", MSO_THEME_COLOR.FOLLOWED_HYPERLINK: "folHlink"}
_FORMES = {MSO_AUTO_SHAPE_TYPE.RECTANGLE: "rect", MSO_AUTO_SHAPE_TYPE.FLOWCHART_PROCESS: "rect",
           MSO_AUTO_SHAPE_TYPE.ROUNDED_RECTANGLE: "roundRect", MSO_AUTO_SHAPE_TYPE.FLOWCHART_ALTERNATE_PROCESS: "roundRect",
           MSO_AUTO_SHAPE_TYPE.OVAL: "ellipse", MSO_AUTO_SHAPE_TYPE.FLOWCHART_CONNECTOR: "ellipse"}
_LEGENDE = {XL_LEGEND_POSITION.BOTTOM: "bottom", XL_LEGEND_POSITION.TOP: "top", XL_LEGEND_POSITION.LEFT: "left",
            XL_LEGEND_POSITION.RIGHT: "right", XL_LEGEND_POSITION.CORNER: "right"}
_TITRES = (PP_PLACEHOLDER.TITLE, PP_PLACEHOLDER.CENTER_TITLE, PP_PLACEHOLDER.VERTICAL_TITLE)
_CORPS = (PP_PLACEHOLDER.BODY, PP_PLACEHOLDER.OBJECT, PP_PLACEHOLDER.SUBTITLE, PP_PLACEHOLDER.VERTICAL_BODY,
          PP_PLACEHOLDER.VERTICAL_OBJECT)
_ALIGN_XML = {"l": "left", "ctr": "center", "r": "right", "just": "justify", "dist": "justify"}
_ANCRE_XML = {"t": "top", "ctr": "middle", "b": "bottom"}
_VERTICAL = {"vert": 90, "eaVert": 90, "vert270": 270}   # texte vertical : rendu comme une zone pivotée
_R_EMBED = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed"
_P14 = "{http://schemas.microsoft.com/office/powerpoint/2010/main}"
# T05.28 : nom court de chaque type d'espace réservé (placeholderKey = « nom-idx ») ; emplacements de texte
_EMPLACEMENTS = {PP_PLACEHOLDER.TITLE: "title", PP_PLACEHOLDER.CENTER_TITLE: "title", PP_PLACEHOLDER.VERTICAL_TITLE: "title",
                 PP_PLACEHOLDER.SUBTITLE: "subtitle", PP_PLACEHOLDER.BODY: "body", PP_PLACEHOLDER.VERTICAL_BODY: "body",
                 PP_PLACEHOLDER.OBJECT: "object", PP_PLACEHOLDER.VERTICAL_OBJECT: "object", PP_PLACEHOLDER.PICTURE: "picture",
                 PP_PLACEHOLDER.CHART: "chart", PP_PLACEHOLDER.TABLE: "table", PP_PLACEHOLDER.DATE: "date",
                 PP_PLACEHOLDER.FOOTER: "footer", PP_PLACEHOLDER.SLIDE_NUMBER: "slidenum", PP_PLACEHOLDER.MEDIA_CLIP: "media"}
_EMPLACEMENTS_TEXTE = ("title", "subtitle", "body", "date", "footer", "slidenum")
_STYLE_EMPLACEMENT = ("fontFamily", "fontSizePt", "bold", "italic", "underline", "color", "align", "verticalAlign", "background")
_TYPES_IMAGE = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif", "image/svg+xml": "svg"}
_NOMBRE = re.compile(r"^[-+−]?\d+(?:[.,]\d+)?$")


# -- thème : couleurs et polices de la présentation -----------------------------------

class Theme:
    def __init__(self, maitre):
        self.couleurs: dict[str, str] = {}
        self.styles: dict[str, list] = {}   # TASK 30 : styles du thème (a:fmtScheme) visés par p:style d'une forme
        self.titre, self.corps = "Calibri", "Calibri"
        table = maitre._element.find("p:clrMap", _NS)
        self.correspondance = {"bg1": "lt1", "tx1": "dk1", "bg2": "lt2", "tx2": "dk2",
                               **(dict(table.attrib) if table is not None else {})}
        try:
            xml = etree.fromstring(maitre.part.part_related_by(RT.THEME).blob)
        except Exception:
            return
        schema = xml.find(".//a:clrScheme", _NS)
        for noeud in schema if schema is not None else []:
            couleur = noeud.find("a:srgbClr", _NS)
            valeur = couleur.get("val") if couleur is not None else None
            if valeur is None and noeud.find("a:sysClr", _NS) is not None:
                valeur = noeud.find("a:sysClr", _NS).get("lastClr")
            if valeur:
                self.couleurs[etree.QName(noeud).localname] = "#" + valeur.upper()
        for nom in ("fillStyleLst", "lnStyleLst", "bgFillStyleLst"):
            liste = xml.find(f".//a:fmtScheme/a:{nom}", _NS)
            self.styles[nom] = list(liste) if liste is not None else []
        majeure, mineure = xml.find(".//a:majorFont/a:latin", _NS), xml.find(".//a:minorFont/a:latin", _NS)
        self.titre = (majeure.get("typeface") if majeure is not None else None) or self.titre
        self.corps = (mineure.get("typeface") if mineure is not None else None) or self.corps

    def couleur(self, format_couleur) -> str | None:
        """#RRGGBB d'une couleur python-pptx (RVB ou de thème, luminosité appliquée), sinon None."""
        try:
            if format_couleur is None or format_couleur.type is None:
                return None
            if format_couleur.type == MSO_COLOR_TYPE.RGB:
                hexa = "#" + str(format_couleur.rgb).upper()
            elif format_couleur.type == MSO_COLOR_TYPE.SCHEME:
                hexa = self.schema(_THEME.get(format_couleur.theme_color, ""))
            else:
                return None
            luminosite = format_couleur.brightness or 0
        except (AttributeError, KeyError, TypeError, ValueError):
            return None
        if not hexa:
            return None
        if luminosite:
            rvb = RGBColor.from_string(hexa[1:])
            rvb = [round(c + (255 - c) * luminosite) if luminosite > 0 else round(c * (1 + luminosite)) for c in rvb]
            hexa = "#" + "".join(f"{max(0, min(255, c)):02X}" for c in rvb)
        return hexa

    def schema(self, nom: str) -> str | None:
        return self.couleurs.get(self.correspondance.get(nom, nom))

    def couleur_xml(self, parent) -> str | None:
        """#RRGGBB du premier enfant couleur d'un nœud DrawingML (a:solidFill...), modulations comprises."""
        for enfant in parent:
            nom = etree.QName(enfant).localname
            if nom == "srgbClr":
                base = enfant.get("val")
            elif nom == "sysClr":
                base = enfant.get("lastClr")
            elif nom == "schemeClr":
                base = (self.schema(enfant.get("val")) or "")[1:] or None
            elif nom == "prstClr":
                base = {"black": "000000", "white": "FFFFFF"}.get(enfant.get("val"))
            else:
                continue
            if not base or len(base) != 6:
                return None
            r, g, b = (int(base[i:i + 2], 16) / 255 for i in (0, 2, 4))
            teinte, lum, sat = colorsys.rgb_to_hls(r, g, b)
            for mod in enfant:
                cle, val = etree.QName(mod).localname, int(mod.get("val", "100000")) / 100000
                if cle == "lumMod":
                    lum *= val
                elif cle == "lumOff":
                    lum += val
                elif cle == "tint":
                    lum += (1 - lum) * (1 - val)
                elif cle == "shade":
                    lum *= val
            r, g, b = colorsys.hls_to_rgb(teinte, max(0.0, min(1.0, lum)), sat)
            return "#" + "".join(f"{round(c * 255):02X}" for c in (r, g, b))
        return None

    def remplissage(self, forme_ou_cellule) -> str | None:
        """Couleur de remplissage ; un dégradé est approché par sa première couleur."""
        try:
            fill = forme_ou_cellule.fill
            if fill.type == MSO_FILL.SOLID:
                return self.couleur(fill.fore_color)
            if fill.type == MSO_FILL.GRADIENT and len(fill.gradient_stops):
                return self.couleur(fill.gradient_stops[0].color)
            return None
        except (AttributeError, TypeError, ValueError, NotImplementedError, IndexError):
            return None

    def style_herite(self, forme, ref: str):
        """TASK 30 : style du thème d'une forme (p:style/a:fillRef ou a:lnRef), pour un remplissage ou un contour que
        spPr ne définit pas. Renvoie None (aucun style : idx 0), ou (couleur, nœud du style du thème). Seul un aplat
        donne une couleur : celle de la référence remplace phClr, modulations comprises. Un dégradé, un motif ou une
        image du thème donne (None, nœud) : non représentable, jamais une couleur unie."""
        reference = forme._element.find(f"p:style/a:{ref}", _NS)
        idx = int(reference.get("idx", "0")) if reference is not None and (reference.get("idx") or "").isdigit() else 0
        liste = self.styles.get("bgFillStyleLst" if idx >= 1001 else "lnStyleLst" if ref == "lnRef" else "fillStyleLst", [])
        rang = idx - 1001 if idx >= 1001 else idx - 1
        if idx == 0 or not 0 <= rang < len(liste):
            return None   # idx 0 : aucun remplissage ni contour
        style = liste[rang]
        if etree.QName(style).localname == "ln" and style.find("a:noFill", _NS) is not None:
            return None   # contour du thème sans trait
        aplat = style if etree.QName(style).localname == "solidFill" else style.find("a:solidFill", _NS)
        couleur = next(iter(aplat), None) if aplat is not None else None
        if couleur is None:
            return None, style
        if etree.QName(couleur).localname == "schemeClr" and couleur.get("val") == "phClr":
            base = next(iter(reference), None)
            if base is None:
                return None, style
            fusion = copy.deepcopy(base)
            for modulation in couleur:
                fusion.append(copy.deepcopy(modulation))
            couleur = fusion
        boite = etree.Element("boite")
        boite.append(copy.deepcopy(couleur))
        return self.couleur_xml(boite), style

    @staticmethod
    def opacite(forme) -> float:
        """Opacité du remplissage uni (a:alpha), 1 si opaque."""
        alpha = forme._element.find("p:spPr/a:solidFill/*/a:alpha", _NS)
        return round(int(alpha.get("val")) / 100000, 3) if alpha is not None and alpha.get("val") else 1.0


# -- géométrie ---------------------------------------------------------------------------

class Cadre:
    """Passage EMU -> points et fraction de la diapositive d'origine."""

    def __init__(self, largeur_emu: int, hauteur_emu: int):
        self.largeur, self.hauteur = largeur_emu / 12700, hauteur_emu / 12700   # en points

    @staticmethod
    def pt(emu) -> float:
        return emu / 12700

    def taille(self) -> dict:
        rapport = self.largeur / self.hauteur
        libelle = next((nom for nom, r in (("16:9", 16 / 9), ("16:10", 1.6), ("4:3", 4 / 3), ("A4", 2 ** 0.5)) if abs(rapport - r) < 0.01),
                       f"{rapport:.2f}:1")
        return {"aspectRatio": libelle, "widthPt": round(self.largeur, 3), "heightPt": round(self.hauteur, 3)}

    def boite(self, forme, repere) -> tuple[float, float, float, float] | None:
        """(x, y, l, h) en points, ou None si la forme n'a pas de position."""
        if forme.left is None or forme.top is None or forme.width is None or forme.height is None:
            return None
        (ox, oy), (ex, ey) = repere
        return (self.pt(ox + ex * forme.left), self.pt(oy + ey * forme.top), self.pt(ex * forme.width), self.pt(ey * forme.height))

    def disposition(self, boite, rotation: float = 0.0, rogner: bool = False) -> dict | None:
        """Fraction de la diapositive (P12-17 : hors slide conservé ; None seulement pour une découpe sans partie visible).

        Une forme qui dépasse du cadre garde sa vraie position (le Workspace masque ce qui dépasse) :
        la rogner déplacerait son centre, donc l'endroit où elle apparaît une fois pivotée. `rogner`
        sert aux découpes du rendu, qui ne contiennent que la partie visible.
        """
        W, H = self.largeur, self.hauteur
        x, y, l, h = boite
        l, h = max(l, 1.0), max(h, 1.0)
        rotation = ((rotation + 180) % 360) - 180 if rotation else 0.0
        if rogner:
            x0, y0 = max(0.0, x), max(0.0, y)
            x1, y1 = min(W, x + l), min(H, y + h)
            if x1 - x0 < 0.5 or y1 - y0 < 0.5:
                return None
            x, y, l, h, rotation = x0, y0, x1 - x0, y1 - y0, 0.0
        else:
            # P12-17 : géométrie conservée telle quelle, même entièrement hors de la slide ou plus grande qu'elle ; seules
            # les valeurs au-delà de l'espace de travail (±ETENDUE slides) sont ramenées à sa limite (protection).
            E = projets.ETENDUE
            l, h = min(l, E * W), min(h, E * H)
            x, y = min(max(x, -E * W), E * W - l), min(max(y, -E * H), E * H - h)
        return {"x": round(x / W, 6), "y": round(y / H, 6), "width": round(l / W, 6), "height": round(h / H, 6),
                "rotation": round(rotation, 2)}


# -- valeurs ------------------------------------------------------------------------------

def _texte_cellule(brut: str) -> str:
    """P7-20 : texte d'une cellule de tableau importée. Les paragraphes et sauts de ligne de la source sont gardés (le
    tableau les affiche comme PowerPoint) ; dans chaque ligne, blancs réduits comme avant ; lignes vides de début et de fin
    retirées. Cellule vide ou faite de blancs : chaîne vide."""
    lignes = [" ".join(l.split()) for l in brut.replace("\v", "\n").split("\n")]
    while lignes and not lignes[-1]:
        lignes.pop()
    while lignes and not lignes[0]:
        lignes.pop(0)
    return "\n".join(lignes)


def _nombre(texte: str):
    """Nombre lu dans une cellule (« 1 234,5 », « -2.3 % ») : (valeur, est_pourcentage) ou None."""
    brut = (texte or "").strip().replace(" ", "").replace("\xa0", "").replace(" ", "")
    pourcent = brut.endswith("%")
    brut = brut.rstrip("%").replace("−", "-")
    if not _NOMBRE.match(brut):
        return None
    # Identifiants sans unité : préserver les zéros initiaux et les entiers hors précision JS sûre.
    if not pourcent and (re.match(r"^[+-]?0\d", brut) or (re.fullmatch(r"[+-]?\d+", brut) and abs(Decimal(brut)) > 2**53 - 1)):
        return None
    return float(brut.replace(",", ".")), pourcent


_TIRETS = {"solid": "solid", "dot": "dotted", "sysDot": "dotted"}   # les autres tirets PowerPoint : « dashed »
_COTES_CELLULE = (("lnL", "left"), ("lnR", "right"), ("lnT", "top"), ("lnB", "bottom"))
_ANCRES = {"t": "top", "ctr": "middle", "b": "bottom"}


_ALIGNEMENTS = {"l": "left", "ctr": "center", "r": "right", "just": "justify", "dist": "justify"}


def _alignement(cellule) -> str:
    """P7-20 : alignement du 1er paragraphe de la cellule source (a:pPr/@algn) ; absent = à gauche, défaut PowerPoint."""
    ppr = cellule.text_frame.paragraphs[0]._p.pPr if cellule.text_frame.paragraphs else None
    return _ALIGNEMENTS.get(ppr.get("algn") if ppr is not None else None, "left")


def _decimales_texte(texte: str) -> int:
    """P7-20 : nombre de décimales ÉCRITES dans la cellule source (« 5 » : 0, « 1 234,50 » : 2, « 2,5 % » : 1), 0 à 6."""
    brut = (texte or "").strip().rstrip("%").strip()
    trouve = re.search(r"[.,](\d+)$", brut)
    return min(6, len(trouve.group(1))) if trouve else 0


def _style_cellule(cellule, theme) -> dict:
    """P7-20 : mise en forme EXPLICITE d'une cellule (a:tcPr) : fond uni et traits de chaque côté. Elle l'emporte sur le
    style de tableau résolu (_resoudre_style), comme dans PowerPoint."""
    tcpr = cellule._tc.tcPr
    if tcpr is None:
        return {}
    propre, traits = {}, {}   # ancrage et marges : _ancre_cellule, _marges_cellule (valeurs par défaut de PowerPoint)
    fond = tcpr.find("a:solidFill", _NS)
    if fond is not None and theme.couleur_xml(fond):
        propre["background"] = theme.couleur_xml(fond)
    for balise, cote in _COTES_CELLULE:
        ln = tcpr.find(f"a:{balise}", _NS)
        if ln is None:
            continue
        if ln.find("a:noFill", _NS) is not None:
            traits[cote] = {"widthPt": 0, "dash": "solid", "color": None}   # trait retiré explicitement
            continue
        plein = ln.find("a:solidFill", _NS)
        if plein is None:
            continue   # trait sans couleur propre (dégradé, motif) : non repris
        tirets = ln.find("a:prstDash", _NS)
        traits[cote] = {"widthPt": round(min(6.0, int(ln.get("w", "12700")) / 12700), 2),
                        "dash": _TIRETS.get(tirets.get("val") if tirets is not None else "solid", "dashed"),
                        "color": theme.couleur_xml(plein)}
    if traits:
        propre["borders"] = traits
    return propre


# P7-20 (D1) : marges et ancrage d'une cellule PowerPoint quand le fichier n'en écrit pas (a:tcPr, valeurs par défaut du
# schéma, relevées aussi dans PowerPoint réel : 3,6 pt en haut et en bas, 7,2 pt à gauche et à droite, texte en haut)
MARGES_POWERPOINT = (("marT", 45720), ("marR", 91440), ("marB", 45720), ("marL", 91440))   # EMU


def _marges_cellule(cellule) -> tuple:
    """P7-20 (D1) : (haut, droite, bas, gauche) en pt, lus dans a:tcPr ou valeurs PowerPoint par défaut, bornés 0 à 100."""
    tcpr = cellule._tc.tcPr

    def lu(attr, defaut):
        brut = tcpr.get(attr) if tcpr is not None else None
        return int(brut) if brut and brut.lstrip("-").isdigit() else defaut
    return tuple(round(min(100.0, max(0.0, lu(a, d) / 12700)), 2) for a, d in MARGES_POWERPOINT)


def _ancre_cellule(cellule) -> str:
    """P7-20 (D1) : ancrage vertical de la cellule (a:tcPr/@anchor) ; absent = en haut, comme PowerPoint."""
    tcpr = cellule._tc.tcPr
    return _ANCRES.get(tcpr.get("anchor") if tcpr is not None else None, "top")


# P7-20 (D2) : styles de tableau intégrés de PowerPoint (a:tblPr/a:tableStyleId). Un fichier enregistré par PowerPoint
# contient la DÉFINITION des styles qu'il utilise (ppt/tableStyles.xml) : elle est lue telle quelle, quel que soit le style.
# Sans définition dans le fichier (fichier produit par un autre outil), seule la famille « Style moyen 2 » est connue :
# identifiants vérifiés dans PowerPoint réel (16.0) et définition recopiée de celle qu'écrit PowerPoint, identique pour les
# sept styles à une couleur près. Les couleurs viennent du thème du fichier, jamais de valeurs RVB figées.
_STYLE_MOYEN_2 = {"{073A0DAA-6AF3-43AB-8588-CEC1D06C72B9}": "dk1", "{5C22544A-7EE6-4342-B048-85BDC9FD1C3A}": "accent1",
                  "{21E4AEA4-8DFA-4A89-87EB-49C32662AFE0}": "accent2", "{F5AB1C69-6EDB-4FF4-983F-18BD219EF322}": "accent3",
                  "{00A15C55-8517-42AA-B614-E9B94910E393}": "accent4", "{7DF18680-E054-41AD-8BC1-D1AEF772440D}": "accent5",
                  "{93296810-A885-4BE3-A3E7-6D5BEEA58F35}": "accent6"}
SANS_STYLE_TABLEAU = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"   # « Aucun style, aucune grille » (export TRAME) : rien à résoudre
_MODELE_STYLE_MOYEN_2 = (   # {C} = dk1 ou accent1 à accent6
    '<a:wholeTbl><a:tcTxStyle><a:fontRef idx="minor"><a:prstClr val="black"/></a:fontRef><a:schemeClr val="dk'
    '1"/></a:tcTxStyle><a:tcStyle><a:tcBdr><a:left><a:ln w="12700" cmpd="sng"><a:solidFill><a:schemeClr val="'
    'lt1"/></a:solidFill></a:ln></a:left><a:right><a:ln w="12700" cmpd="sng"><a:solidFill><a:schemeClr val="l'
    't1"/></a:solidFill></a:ln></a:right><a:top><a:ln w="12700" cmpd="sng"><a:solidFill><a:schemeClr val="lt1'
    '"/></a:solidFill></a:ln></a:top><a:bottom><a:ln w="12700" cmpd="sng"><a:solidFill><a:schemeClr val="lt1"'
    '/></a:solidFill></a:ln></a:bottom><a:insideH><a:ln w="12700" cmpd="sng"><a:solidFill><a:schemeClr val="l'
    't1"/></a:solidFill></a:ln></a:insideH><a:insideV><a:ln w="12700" cmpd="sng"><a:solidFill><a:schemeClr va'
    'l="lt1"/></a:solidFill></a:ln></a:insideV></a:tcBdr><a:fill><a:solidFill><a:schemeClr val="{C}"><a:tint '
    'val="20000"/></a:schemeClr></a:solidFill></a:fill></a:tcStyle></a:wholeTbl><a:band1H><a:tcStyle><a:tcBdr'
    '/><a:fill><a:solidFill><a:schemeClr val="{C}"><a:tint val="40000"/></a:schemeClr></a:solidFill></a:fill>'
    '</a:tcStyle></a:band1H><a:band2H><a:tcStyle><a:tcBdr/></a:tcStyle></a:band2H><a:band1V><a:tcStyle><a:tcB'
    'dr/><a:fill><a:solidFill><a:schemeClr val="{C}"><a:tint val="40000"/></a:schemeClr></a:solidFill></a:fil'
    'l></a:tcStyle></a:band1V><a:band2V><a:tcStyle><a:tcBdr/></a:tcStyle></a:band2V><a:lastCol><a:tcTxStyle b'
    '="on"><a:fontRef idx="minor"><a:prstClr val="black"/></a:fontRef><a:schemeClr val="lt1"/></a:tcTxStyle><'
    'a:tcStyle><a:tcBdr/><a:fill><a:solidFill><a:schemeClr val="{C}"/></a:solidFill></a:fill></a:tcStyle></a:'
    'lastCol><a:firstCol><a:tcTxStyle b="on"><a:fontRef idx="minor"><a:prstClr val="black"/></a:fontRef><a:sc'
    'hemeClr val="lt1"/></a:tcTxStyle><a:tcStyle><a:tcBdr/><a:fill><a:solidFill><a:schemeClr val="{C}"/></a:s'
    'olidFill></a:fill></a:tcStyle></a:firstCol><a:lastRow><a:tcTxStyle b="on"><a:fontRef idx="minor"><a:prst'
    'Clr val="black"/></a:fontRef><a:schemeClr val="lt1"/></a:tcTxStyle><a:tcStyle><a:tcBdr><a:top><a:ln w="3'
    '8100" cmpd="sng"><a:solidFill><a:schemeClr val="lt1"/></a:solidFill></a:ln></a:top></a:tcBdr><a:fill><a:'
    'solidFill><a:schemeClr val="{C}"/></a:solidFill></a:fill></a:tcStyle></a:lastRow><a:firstRow><a:tcTxStyl'
    'e b="on"><a:fontRef idx="minor"><a:prstClr val="black"/></a:fontRef><a:schemeClr val="lt1"/></a:tcTxStyl'
    'e><a:tcStyle><a:tcBdr><a:bottom><a:ln w="38100" cmpd="sng"><a:solidFill><a:schemeClr val="lt1"/></a:soli'
    'dFill></a:ln></a:bottom></a:tcBdr><a:fill><a:solidFill><a:schemeClr val="{C}"/></a:solidFill></a:fill></'
    'a:tcStyle></a:firstRow>')
# ordre de priorité croissante de PowerPoint (une partie plus loin dans la liste l'emporte)
_PARTIES_STYLE = ("wholeTbl", "band1V", "band2V", "band1H", "band2H", "lastCol", "firstCol", "lastRow", "firstRow",
                  "neCell", "nwCell", "seCell", "swCell")
_COULEURS_XML = ("srgbClr", "schemeClr", "prstClr", "sysClr")


def _couleur_style(theme, parent) -> str | None:
    """P7-20 (D2) : #RRGGBB du premier enfant couleur d'un nœud de style de tableau. tint et shade sont appliqués en RVB
    linéaire, comme PowerPoint (mesuré : accent1 #4F81BD teinté à 40 % → #D0D8E8) ; lumMod et lumOff en TSL."""
    for enfant in parent if parent is not None else []:
        nom = etree.QName(enfant).localname
        if nom not in _COULEURS_XML:
            continue
        base = (enfant.get("val") if nom == "srgbClr" else (theme.schema(enfant.get("val")) or "")[1:] if nom == "schemeClr"
                else {"black": "000000", "white": "FFFFFF"}.get(enfant.get("val")) if nom == "prstClr" else enfant.get("lastClr"))
        if not base or len(base) != 6:
            return None
        rvb = [int(base[i:i + 2], 16) / 255 for i in (0, 2, 4)]
        lin = lambda c: c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4          # noqa: E731
        srgb = lambda c: c * 12.92 if c <= 0.0031308 else 1.055 * c ** (1 / 2.4) - 0.055     # noqa: E731
        for mod in enfant:
            cle, val = etree.QName(mod).localname, int(mod.get("val", "100000")) / 100000
            if cle == "tint":
                rvb = [srgb(lin(c) * val + 1 - val) for c in rvb]
            elif cle == "shade":
                rvb = [srgb(lin(c) * val) for c in rvb]
            elif cle in ("lumMod", "lumOff"):
                h, lum, s = colorsys.rgb_to_hls(*rvb)
                rvb = list(colorsys.hls_to_rgb(h, max(0.0, min(1.0, lum * val if cle == "lumMod" else lum + val)), s))
        return "#" + "".join(f"{round(max(0.0, min(1.0, c)) * 255):02X}" for c in rvb)
    return None


def _trait_style(theme, noeud):
    """P7-20 (D2) : trait d'un bord de style (a:ln ou a:lnRef) : (épaisseur pt, tirets, couleur) ; épaisseur 0 = sans trait."""
    ln, ref = noeud.find("a:ln", _NS), noeud.find("a:lnRef", _NS)
    if ln is None and ref is not None:   # trait du thème : épaisseur de sa liste de traits, couleur de la référence
        idx = int(ref.get("idx", "0")) if (ref.get("idx") or "").isdigit() else 0
        liste = theme.styles.get("lnStyleLst", [])
        w = int(liste[idx - 1].get("w", "12700")) if 0 < idx <= len(liste) else 12700
        return (round(min(6.0, w / 12700), 2), "solid", _couleur_style(theme, ref)) if idx else (0, "solid", None)
    if ln is None:
        return None
    if ln.find("a:noFill", _NS) is not None:
        return (0, "solid", None)
    tirets = ln.find("a:prstDash", _NS)
    return (round(min(6.0, int(ln.get("w", "12700")) / 12700), 2),
            _TIRETS.get(tirets.get("val") if tirets is not None else "solid", "dashed"),
            _couleur_style(theme, ln.find("a:solidFill", _NS)))


def _resoudre_style(definition, theme, drapeaux: dict, n_l: int, n_c: int, spans: dict) -> dict:
    """P7-20 (D2) : style de tableau résolu pour chaque cellule (r, c) de la grille PowerPoint : fond, couleur et gras du
    texte, trait de chaque côté. Régions des parties : en-tête (1re ligne), total (dernière), 1re et dernière colonnes,
    bandes alternées (hors en-tête et total), coins. Les bords d'une partie s'appliquent au contour de sa région (left,
    right, top, bottom) ou à l'intérieur (insideH, insideV)."""
    corps_l = [r for r in range(n_l) if not (drapeaux["firstRow"] and r == 0) and not (drapeaux["lastRow"] and r == n_l - 1)]
    corps_c = [c for c in range(n_c) if not (drapeaux["firstCol"] and c == 0) and not (drapeaux["lastCol"] and c == n_c - 1)]

    def regions(partie):
        if partie == "wholeTbl":
            return [(0, n_l - 1, 0, n_c - 1)]
        if partie in ("band1H", "band2H"):
            return [(r, r, 0, n_c - 1) for k, r in enumerate(corps_l) if drapeaux["bandRow"] and k % 2 == (partie == "band2H")]
        if partie in ("band1V", "band2V"):
            return [(0, n_l - 1, c, c) for k, c in enumerate(corps_c) if drapeaux["bandCol"] and k % 2 == (partie == "band2V")]
        coins = {"nwCell": ("firstRow", "firstCol", 0, 0), "neCell": ("firstRow", "lastCol", 0, n_c - 1),
                 "swCell": ("lastRow", "firstCol", n_l - 1, 0), "seCell": ("lastRow", "lastCol", n_l - 1, n_c - 1)}
        if partie in coins:
            a, b, r, c = coins[partie]
            return [(r, r, c, c)] if drapeaux[a] and drapeaux[b] else []
        if not drapeaux[partie]:
            return []
        return {"firstRow": [(0, 0, 0, n_c - 1)], "lastRow": [(n_l - 1, n_l - 1, 0, n_c - 1)],
                "firstCol": [(0, n_l - 1, 0, 0)], "lastCol": [(0, n_l - 1, n_c - 1, n_c - 1)]}[partie]

    grille = {(r, c): {"fond": None, "couleur": None, "gras": None, "traits": {}} for r in range(n_l) for c in range(n_c)}
    for partie in _PARTIES_STYLE:
        noeud = definition.find(f"a:{partie}", _NS)
        if noeud is None:
            continue
        txt, tc = noeud.find("a:tcTxStyle", _NS), noeud.find("a:tcStyle", _NS)
        fond, couleur, gras, bords = None, None, None, {}
        if txt is not None:
            couleur = _couleur_style(theme, [e for e in txt if etree.QName(e).localname in _COULEURS_XML])
            gras = {"on": True, "off": False}.get(txt.get("b"))
        if tc is not None:
            remplissage = tc.find("a:fill", _NS)
            plein = remplissage.find("a:solidFill", _NS) if remplissage is not None else None
            fond = (_couleur_style(theme, plein) if plein is not None
                    else "aucun" if remplissage is not None and remplissage.find("a:noFill", _NS) is not None
                    else _couleur_style(theme, tc.find("a:fillRef", _NS)))
            bdr = tc.find("a:tcBdr", _NS)
            for cote in ("left", "right", "top", "bottom", "insideH", "insideV"):
                n = bdr.find(f"a:{cote}", _NS) if bdr is not None else None
                t = _trait_style(theme, n) if n is not None else None
                if t is not None:
                    bords[cote] = t
        for r0, r1, c0, c1 in regions(partie):
            for r in range(r0, r1 + 1):
                for c in range(c0, c1 + 1):
                    g = grille[(r, c)]
                    g["fond"] = fond or g["fond"]
                    g["couleur"] = couleur or g["couleur"]
                    g["gras"] = g["gras"] if gras is None else gras
                    for cote, interieur, bord in (("top", "insideH", r == r0), ("bottom", "insideH", r == r1),
                                                  ("left", "insideV", c == c0), ("right", "insideV", c == c1)):
                        t = bords.get(cote if bord else interieur)
                        if t is not None:
                            g["traits"][cote] = t
    for (r, c), (rs, cs) in spans.items():   # cellule fusionnée : bas et droite pris sur la dernière ligne / colonne couverte
        g = grille[(r, c)]
        for cote, cle in (("bottom", (r + rs - 1, c)), ("right", (r, c + cs - 1))):
            if cote in grille[cle]["traits"]:
                g["traits"][cote] = grille[cle]["traits"][cote]
    return grille


def _appliquer_style(st: dict, grille: dict, n_l: int, cles: list, couvertes: set, garder_couleur: bool, garder_tete: bool) -> None:
    """P7-20 (D2) : style de tableau résolu écrit avec les clés TRAME existantes : couleur du texte (bodyColor), fond,
    couleur et gras de chaque ligne (rowStyles), traits (style.border + borderColor pour le trait le plus fréquent),
    exceptions par cellule (cellStyles). La mise en forme EXPLICITE déjà présente (a:tcPr de la cellule) n'est jamais
    remplacée, comme dans PowerPoint."""
    n_c = len(cles)
    plus_frequent = lambda v: max(sorted(set(v), key=str), key=v.count) if v else None   # noqa: E731
    visibles = [(r, c) for r in range(n_l) for c in range(n_c) if (r, c) not in couvertes]
    lignes, cellules = st.setdefault("rowStyles", {}), st.setdefault("cellStyles", {})
    propre = lambda r, c: cellules.setdefault(f"r{r}", {}).setdefault(cles[c], {})   # noqa: E731
    couleurs = [grille[p]["couleur"] for p in visibles if grille[p]["couleur"]]
    if couleurs and not garder_couleur:
        st["bodyColor"] = plus_frequent(couleurs)
    for r in range(n_l):
        rang = [(r, c) for c in range(n_c) if (r, c) not in couvertes]
        ls = lignes.setdefault(f"r{r}", {})
        fonds = [grille[p]["fond"] for p in rang]
        commun = plus_frequent(fonds) if all(f and f != "aucun" for f in fonds) else None
        if commun:
            ls["background"] = commun
        else:
            ls.pop("background", None)
        for p in rang:
            f = grille[p]["fond"]
            if f and f != "aucun" and f != commun and "background" not in (cellules.get(f"r{p[0]}") or {}).get(cles[p[1]], {}):
                propre(*p)["background"] = f
        if not (r == 0 and garder_tete):
            teintes = [grille[p]["couleur"] or st.get("bodyColor") for p in rang]
            ligne_couleur = plus_frequent(teintes)
            if ligne_couleur and ligne_couleur != st.get("bodyColor"):
                ls["color"] = ligne_couleur
            else:
                ls.pop("color", None)
            for p, t in zip(rang, teintes):
                if t and t != (ls.get("color") or st.get("bodyColor")):
                    propre(*p).setdefault("color", t)
        gras = [grille[p]["gras"] for p in rang]
        if gras and all(g is True for g in gras):
            ls["bold"] = True
        else:
            ls.pop("bold", None) if r else None
            for p, g in zip(rang, gras):
                if g is True:
                    propre(*p).setdefault("bold", True)
        if not ls:
            lignes.pop(f"r{r}")
    sans = (0, "solid", None)
    traits = [grille[p]["traits"].get(cote, sans) for p in visibles for cote in ("top", "right", "bottom", "left")]
    commun = plus_frequent(traits) or sans
    st["border"] = ({"widthPt": commun[0], "dash": commun[1], "inner": "all", "outer": True} if commun[0] > 0
                    else {"widthPt": 0, "dash": "solid", "inner": "none", "outer": False})
    if commun[0] > 0 and commun[2]:
        st["borderColor"] = commun[2]
    for p in visibles:
        for cote in ("top", "right", "bottom", "left"):
            t = grille[p]["traits"].get(cote, sans)
            if t != commun:
                bords = propre(*p).setdefault("borders", {})
                bords.setdefault(cote, {"widthPt": t[0], "dash": t[1], "color": t[2]})   # trait explicite : gardé
    for rk in list(cellules):
        for ck in list(cellules[rk]):
            if not cellules[rk][ck]:
                del cellules[rk][ck]
        if not cellules[rk]:
            del cellules[rk]
    for cle in ("rowStyles", "cellStyles"):
        if not st.get(cle):
            st.pop(cle, None)


def _date_iso(etiquette: str, axe_date: bool, base_1904: bool = False) -> str | None:
    texte = str(etiquette).strip()
    if axe_date and re.fullmatch(r"\d+(\.0+)?", texte) and 1 < float(texte) < 2958466:
        # D1 : numéro de série Excel, système 1900 (origine 30/12/1899) ou 1904 (c:date1904, origine 01/01/1904)
        return ((date(1904, 1, 1) if base_1904 else date(1899, 12, 30)) + timedelta(days=int(float(texte)))).isoformat()
    for motif in ("%Y-%m-%d", "%d/%m/%Y", "%Y-%m-%d %H:%M:%S", "%m/%d/%Y"):
        try:
            return datetime.strptime(texte, motif).date().isoformat()
        except ValueError:
            continue
    return None


_PTS_CAT_FEUILLE = etree.XPath("./c:cat//c:lvl[1]/c:pt", namespaces=_NS)
_PTS_CAT = etree.XPath("./c:cat//c:pt", namespaces=_NS)
_NB_CAT = etree.XPath("./c:cat//c:ptCount/@val", namespaces=_NS)


def _categories_serie(ser) -> list[str] | None:
    """P10-12 (D2-B) : catégories PROPRES à une série (cache de SA référence c:cat, niveau feuille), indexées par c:pt/@idx comme
    python-pptx › Plot.categories (position sans point = « ») ; None si la série n'a pas de c:cat."""
    if ser.find("c:cat", _NS) is None:
        return None
    pts = _PTS_CAT_FEUILLE(ser) or _PTS_CAT(ser)
    nb = _NB_CAT(ser)
    try:
        n = int(nb[0]) if nb else len(pts)
    except ValueError:
        n = len(pts)
    etiquettes = [""] * n
    for pt in pts:
        try:
            idx = int(pt.get("idx"))
        except (TypeError, ValueError):
            continue
        if 0 <= idx < n:
            etiquettes[idx] = pt.findtext("c:v", default="", namespaces=_NS)
    return etiquettes


def _observations_distinctes(toutes, cats_series, vers_date: bool, axe_date: bool, base_1904: bool):
    """P10-12 (D2-B) : couples (date ou catégorie, valeur) PROPRES à chaque série quand les séries n'ont pas les mêmes catégories.
    Le modèle TRAME porte l'abscisse de CHAQUE point ; le Workspace et l'export alignent les séries sur l'union des abscisses (ordre de
    première apparition ; axe de dates natif : ordre chronologique), observation absente = cellule vide (jamais zéro, jamais interpolée).
    Alignement qui changerait le sens (observation sans catégorie, catégorie répétée dans une série, ordres contradictoires, dates
    entrelacées hors ordre chronologique) → (…, motif) : reprise en image par l'appelant, jamais de graphique natif trompeur."""
    paires = [[(cats[i] if i < len(cats) else "", v) for i, v in enumerate(serie.values) if isinstance(v, (int, float)) and math.isfinite(v)]
              for (serie, _), cats in zip(toutes, cats_series)]
    etiq = [e for p in paires for e, _ in p]
    if any(not str(e).strip() for e in etiq):
        return [], False, "observation sans catégorie"
    en_dates = bool(etiq) and vers_date and all(_date_iso(e, True, base_1904) for e in etiq)
    obs = [[(_date_iso(e, True, base_1904) if en_dates else e, v) for e, v in p] for p in paires]
    xs = [[xo for xo, _ in o] for o in obs]
    if any(len(set(s)) != len(s) for s in xs):
        return [], False, "catégorie répétée dans une série"
    if not (en_dates and axe_date):   # axe de dates natif (« time ») : chaque point est placé à SA date, aucun ordre à préserver
        union = list(dict.fromkeys(xo for s in xs for xo in s))
        rang = {xo: i for i, xo in enumerate(union)}
        if any(rang[a] > rang[b] for s in xs for a, b in zip(s, s[1:])):
            return [], False, "ordre des catégories contradictoire entre séries"
        if en_dates and union != sorted(union) and union != sorted(union, reverse=True):
            return [], False, "dates des séries entrelacées hors ordre chronologique"
    return obs, en_dates, None


_FORMATS_DATE_REPRIS = {"dd/mm/yyyy": "day", "dd/mm/yy": "day", "d/m/yyyy": "day", "mmm yy": "monthYear", "mmm-yy": "monthYear",
                        "mmm yyyy": "monthYear", "mmmm yyyy": "full", "mmmm yy": "full", "yyyy": "year"}
_UNITES_TEMPS_REPRISES = {"days": "days", "months": "months", "years": "years"}


def _axe_x_importe(xml, en_dates: bool, base_1904: bool) -> dict:
    """D1 : propriétés de l'axe X relues dans le fichier (jamais inventées) : échelle d'origine (c:dateAx → « time », c:catAx de dates
    numériques → « index »), limites manuelles, format reconnu, unités des graduations."""
    if not en_dates:
        return {}
    axe_date = xml.xpath(".//c:dateAx")
    axe = (axe_date or xml.xpath(".//c:catAx") or [None])[0]
    sortie: dict = {"timeScale": "time" if axe_date else "index"}
    if axe is None:
        return sortie
    for cle, tag in (("min", "min"), ("max", "max")):
        v = axe.xpath(f"c:scaling/c:{tag}/@val")
        if v and axe_date:
            try:
                iso = _date_iso(str(int(float(v[0]))), True, base_1904)
            except ValueError:
                iso = None
            if iso:
                sortie[cle] = iso
    code = (axe.xpath("c:numFmt[@sourceLinked='0' or @sourceLinked='false']/@formatCode") or [""])[0].strip().lower()
    if code in _FORMATS_DATE_REPRIS:
        sortie["labelFormat"] = _FORMATS_DATE_REPRIS[code]   # format personnalisé non représentable : laissé absent (limite documentée)
    graduations = {}
    for nom in ("major", "minor"):
        pas, unite = axe.xpath(f"c:{nom}Unit/@val"), axe.xpath(f"c:{nom}TimeUnit/@val")
        if axe_date and pas and unite and unite[0] in _UNITES_TEMPS_REPRISES:
            try:
                if float(pas[0]) > 0:
                    graduations[f"{nom}Step"], graduations[f"{nom}Unit"] = float(pas[0]), _UNITES_TEMPS_REPRISES[unite[0]]
            except ValueError:
                pass
    if graduations:
        sortie["ticks"] = graduations
    return sortie


_DEVISES_LUES = (("$us", "USD"), ("usd", "USD"), ("us$", "USD"), ("$", "USD"), ("£gb", "GBP"), ("gbp", "GBP"), ("£", "GBP"),
                 ("€", "EUR"), ("eur", "EUR"), ("chf", "CHF"), ("jpy", "JPY"), ("¥", "JPY"))


def _sections_format(code: str) -> list[str]:
    """Sections d'un format Excel (séparateur « ; » hors texte entre guillemets et hors caractère échappé)."""
    sections, courante, guillemets, i = [], "", False, 0
    while i < len(code):
        c = code[i]
        if c == "\\" and not guillemets and i + 1 < len(code):
            courante += code[i:i + 2]
            i += 2
            continue
        if c == '"':
            guillemets = not guillemets
        if c == ";" and not guillemets:
            sections.append(courante)
            courante = ""
        else:
            courante += c
        i += 1
    sections.append(courante)
    return sections


def _format_valeurs(code: str, valeurs=()) -> tuple[dict, int, str | None]:
    """P10-12 (D1, D4) : (format TRAME, facteur, diagnostic) d'un format numérique d'axe. Réutilise le classifieur Excel existant
    (excel_source._classer_format : texte entre guillemets, caractères échappés et crochets ignorés) :
    - opérateur % ACTIF dans toutes les sections numériques → Excel affiche valeur × 100 : facteur 100 (normalisation historique) ;
    - « % » littéral (entre guillemets ou échappé, ce qu'exporte TRAME) → points de pourcentage, facteur 1 ;
    - sections contradictoires → ambigu : AUCUNE conversion (facteur 1), diagnostic ;
    - devise reconnue (symbole littéral ou [$…-…]) → Devise sans conversion ; devise inconnue → Nombre + diagnostic ; « pb » → points de base."""
    from .excel_source import _classer_format
    code = (code or "").strip()
    if not code or code.lower() == "general":
        return {"kind": "number", "decimals": _decimales(code, valeurs), "currency": None}, 1, None
    sections = [x for x in _sections_format(code)[:2] if x.strip()]
    genres = [_classer_format(x) for x in sections] or [("number", 0)]
    decimales = genres[0][1]
    actifs = [g == "percent" for g, _ in genres]
    if any(actifs) and not all(actifs):
        return ({"kind": "number", "decimals": decimales, "currency": None}, 1,
                f"format d'axe « {code} » ambigu (pourcentage dans une seule section) : valeurs reprises telles quelles, sans conversion")
    if all(actifs):
        return {"kind": "percent", "decimals": decimales, "currency": None}, 100, None
    premiere = sections[0] if sections else code
    litteral = " ".join(re.findall(r'"([^"]*)"', premiere) + re.findall(r"\\(.)", premiere)
                        + re.findall(r"\[\$([^\]-]*)", premiere)).lower()
    nu = re.sub(r'"[^"]*"|\\.|\[[^\]]*\]', "", premiere).lower()
    texte = litteral + " " + "".join(c for c in nu if c in "€$£¥")
    if "%" in litteral:
        return {"kind": "percent", "decimals": decimales, "currency": None}, 1, None
    if re.search(r"(^|\s)pb(\s|$)", litteral.strip()) or litteral.strip() == "pb":
        return {"kind": "bps", "decimals": decimales, "currency": None}, 1, None
    for symbole, devise in _DEVISES_LUES:
        if symbole in texte:
            return {"kind": "currency", "decimals": decimales, "currency": devise}, 1, None
    inconnue = re.findall(r"\[\$([^\]-]+)", premiere)
    if inconnue:
        return ({"kind": "number", "decimals": decimales, "currency": None}, 1,
                f"devise « {inconnue[0]} » non prise en charge : format Nombre, valeurs inchangées")
    return {"kind": "number", "decimals": decimales, "currency": None}, 1, None


def _axe_valeurs_lu(ax) -> dict:
    """Propriétés relues dans un c:valAx (jamais inventées) : format, bornes écrites, visibilité (c:delete), graduations, quadrillage."""
    lire = lambda chemin: (ax.xpath(chemin) or [None])[0] if ax is not None else None  # noqa: E731
    nombre = lambda v: float(v) if v is not None else None  # noqa: E731
    supprime = lire("c:delete/@val")
    return {"code": lire("c:numFmt/@formatCode") or "", "min": nombre(lire("c:scaling/c:min/@val")), "max": nombre(lire("c:scaling/c:max/@val")),
            "masque": supprime in ("1", "true"), "majorUnit": nombre(lire("c:majorUnit/@val")), "minorUnit": nombre(lire("c:minorUnit/@val")),
            "minorTickMark": lire("c:minorTickMark/@val"), "grille": ax is not None and bool(ax.xpath("c:majorGridlines")), "axPos": lire("c:axPos/@val")}


_TIRETS_GRILLE = {"dash": "dash", "lgDash": "dash", "sysDash": "dash", "dashDot": "dash", "lgDashDot": "dash", "lgDashDotDot": "dash",
                  "sysDashDot": "dash", "sysDashDotDot": "dash", "dot": "dot", "sysDot": "dot"}


def _signature_trait(gl) -> tuple:
    """Signature du trait d'un c:majorGridlines / c:minorGridlines (couleur, épaisseur, transparence, tirets) pour comparer deux jeux de lignes."""
    ln = gl.find(f"{qn('c:spPr')}/{qn('a:ln')}")
    if ln is None:
        return ()
    clr = ln.find(f"{qn('a:solidFill')}/{qn('a:srgbClr')}")
    alpha = clr.find(qn("a:alpha")) if clr is not None else None
    tiret = ln.find(qn("a:prstDash"))
    return ((clr.get("val") or "").upper() if clr is not None else None, ln.get("w"), alpha.get("val") if alpha is not None else None,
            _TIRETS_GRILLE.get(tiret.get("val")) if tiret is not None else None)


def _grille_diagnostics(ax, nom: str) -> list[str]:
    """P10-13 (D3) : simplifications du quadrillage importé NON représentables par le contrat (jamais silencieuses) : lignes secondaires seules,
    ou styles différents entre lignes principales et secondaires d'une même direction (apparence commune = celle des principales)."""
    if ax is None:
        return []
    majeur, mineur = ax.find(qn("c:majorGridlines")), ax.find(qn("c:minorGridlines"))
    if mineur is not None and majeur is None:
        return [f"le quadrillage secondaire indépendant de PowerPoint ({nom}) n'est pas pris en charge par TRAME (aucune ligne reprise pour cette direction)"]
    if mineur is not None and _signature_trait(majeur) != _signature_trait(mineur):
        return [f"les lignes principales et secondaires du quadrillage ({nom}) utilisent des styles distincts dans PowerPoint ; TRAME applique une apparence commune (celle des lignes principales) pour cette direction"]
    return []


def _grille_lue(ax, categories: bool) -> tuple[bool, dict]:
    """P10-13 : quadrillage RELU sur un axe (jamais inventé) : (affiché, réglages non par défaut de style.gridlines.<rôle>). Lignes principales
    (c:majorGridlines) et intermédiaires (c:minorGridlines), couleur, épaisseur, transparence (→ intensité) et tirets du trait ; axe de
    catégories : c:tickMarkSkip = une ligne toutes les N catégories. Valeurs par défaut de TRAME (gris E4E7EC, 0,75 pt, plein, continu) omises."""
    if ax is None:
        return False, {}
    majeur, mineur = ax.find(qn("c:majorGridlines")), ax.find(qn("c:minorGridlines"))
    if majeur is None:
        return False, {}
    reglage: dict = {}
    if mineur is not None:
        reglage["minor"] = True
    ln = majeur.find(f"{qn('c:spPr')}/{qn('a:ln')}")
    if ln is not None:
        clr = ln.find(f"{qn('a:solidFill')}/{qn('a:srgbClr')}")
        if clr is not None and re.fullmatch(r"[0-9A-Fa-f]{6}", clr.get("val") or "") and clr.get("val").upper() != "E4E7EC":
            reglage["color"] = "#" + clr.get("val").upper()
        alpha = clr.find(qn("a:alpha")) if clr is not None else None
        if alpha is not None and (alpha.get("val") or "").isdigit():
            a = int(alpha.get("val")) / 100000
            if a < 0.83:
                reglage["intensity"] = "medium" if a >= 0.5 else "light"
        if (ln.get("w") or "").isdigit():
            w = round(min(6.0, max(0.25, int(ln.get("w")) / 12700)), 2)
            if w != 0.75:
                reglage["widthPt"] = w
        tiret = ln.find(qn("a:prstDash"))
        if tiret is not None and _TIRETS_GRILLE.get(tiret.get("val")):
            reglage["dash"] = _TIRETS_GRILLE[tiret.get("val")]
    saut = ax.find(qn("c:tickMarkSkip"))
    if categories and saut is not None and (saut.get("val") or "").isdigit() and 1 < int(saut.get("val")) <= 1000:
        reglage["every"] = int(saut.get("val"))
    return True, reglage


def _ticks_y_lus(axe: dict, facteur: float) -> dict:
    """P10-12 : graduations de l'axe Y RELUES dans le fichier (jamais inventées) : intervalle principal / secondaire écrits, marques secondaires.
    Bornes : déjà reprises telles quelles (une borne absente reste automatique, une borne écrite reste manuelle)."""
    principal, secondaire = axe["majorUnit"], axe["minorUnit"]
    visible = axe["minorTickMark"] not in (None, "none")
    ticks: dict = {}
    if principal and principal > 0:
        ticks["majorStep"] = _fois(principal, facteur)
    if visible and secondaire and secondaire > 0:
        ticks["minorMode"], ticks["minorStep"] = "custom", _fois(secondaire, facteur)
    elif visible:
        ticks["minorMode"] = "auto"
    elif ticks:
        ticks["minorMode"] = "none"
    return {"ticks": ticks} if ticks else {}


def _fois(valeur, facteur: float):
    """Valeur × facteur (100 : décimal exact, jamais d'écart binaire) ; None reste None."""
    if valeur is None:
        return None
    return _fois_cent(valeur) if facteur == 100 else valeur


def _decimales(format_nombre: str, valeurs=()) -> int:
    """Décimales d'un format Excel ; au format « Standard », déduites de l'amplitude des valeurs."""
    if not format_nombre or format_nombre.lower() == "general":
        nombres = [v for v in valeurs if isinstance(v, (int, float))]
        amplitude = max(nombres) - min(nombres) if nombres else 0
        return 0 if amplitude >= 20 else 1 if amplitude >= 2 else 2
    trouve = re.search(r"\.(0+)", format_nombre)
    return len(trouve.group(1)) if trouve else 0


# -- camemberts et anneaux (T05.25) -------------------------------------------------------

# types PowerPoint repris en graphique modifiable. Camembert 3D et « secteurs de secteurs » : python-pptx ne les lit
# pas (c:pie3DChart, c:ofPieChart), ils restent en image avec leur nom (_TRACES_NON_LUS)
_CAMEMBERTS = {"PIE": "pie", "PIE_EXPLODED": "pie", "DOUGHNUT": "doughnut", "DOUGHNUT_EXPLODED": "doughnut"}
_TRACES_NON_LUS = {"pie3DChart": "Camembert 3D", "ofPieChart": "Secteurs de secteurs"}
_POSITION_ETIQUETTE = {"bestFit": "auto", "ctr": "center", "inEnd": "insideEnd", "outEnd": "outsideEnd"}
# P10-08 : courbes / colonnes / barres (inverse de l'export : au-dessus = t, en dessous = b ou inBase pour une colonne)
_POSITION_ETIQUETTE_SERIE = {"ctr": "center", "inEnd": "insideEnd", "outEnd": "outsideEnd", "t": "above", "b": "below", "inBase": "below"}


def _format_etiquette_lu(code: str, pourcent_axe: bool, ecarts: list) -> dict | None:
    """P10-08 : format d'affichage des étiquettes d'après leur code Excel (inverse de export_formats.format_excel). Classement par le classifieur
    commun excel_source._classer_format (1re section ; littéraux "…" et caractères échappés \\x ignorés : seul un % NU est l'opérateur Excel
    ×100) — à mutualiser à l'intégration avec la lecture des formats de P10-12. « % » littéral ou échappé = pourcentage en points, valeur
    inchangée. Vrai % Excel : repris seulement quand les valeurs ont été converties en points (axe en %) ; sinon ignoré avec écart (jamais ×100 ni
    ÷100 sur l'affichage seul, jamais déduit de l'ordre de grandeur). None = format de l'axe."""
    if not code or code.lower() == "general":
        return None
    from .excel_source import _classer_format
    from .export_formats import SYMBOLES
    genre, dec = _classer_format(code)
    section = code.split(";")[0]
    sans_guillemets = re.sub(r'"[^"]*"', "", section)
    litteral = "".join(re.findall(r'"([^"]*)"', section)) + "".join(re.findall(r"\\(.)", sans_guillemets)) + \
        "".join(re.findall(r"\[\$([^\-\]]*)", sans_guillemets))
    dec = min(4, dec)
    if genre == "percent":   # opérateur Excel : PowerPoint affiche la valeur × 100
        if not pourcent_axe:
            ecarts.append("format % des étiquettes non repris (valeurs du fichier qui ne sont pas des pourcentages)")
            return None
        return {"kind": "percent", "decimals": dec, "currency": None}
    if genre != "number":
        return None
    if "%" in litteral:
        return {"kind": "percent", "decimals": dec, "currency": None}
    if pourcent_axe:   # valeurs converties en points de % (axe en %) : un format nombre afficherait des points sans unité
        ecarts.append("format nombre des étiquettes sur des valeurs en % : format de l'axe (%) utilisé")
        return None
    if "pb" in litteral:
        return {"kind": "bps", "decimals": dec, "currency": None}
    devise = next((c for c, s in SYMBOLES.items() if s and s.strip() and s.strip() in litteral), None)
    if devise:
        return {"kind": "currency", "decimals": dec, "currency": devise}
    return {"kind": "number", "decimals": dec, "currency": None}
_FORMAT_DATE = re.compile(r"[dmy]", re.I)


def _fois_cent(valeur: float) -> float:
    """valeur × 100 en décimal (0.2304 -> 23.04 exactement, sans l'écart binaire de 0.2304 * 100)."""
    return float(Decimal(repr(float(valeur))) * 100)


def _drapeau(noeud, nom: str) -> bool:
    """Booléen DrawingML `c:<nom> val="1"` d'un nœud (absent : faux ; val absent : vrai)."""
    enfant = noeud.find(f"c:{nom}", _NS) if noeud is not None else None
    return enfant is not None and enfant.get("val", "1") in ("1", "true")


def _texte(forme, numero: int) -> list[str]:
    """Paragraphes d'une zone (`a:p`), sauts de ligne `a:br` gardés en « \\n » dans le paragraphe ; le champ « numéro
    de diapositive » est résolu. Les sauts de ligne en tête et en fin de zone sont retirés, comme avant poc-2.
    """
    lignes = []
    for paragraphe in forme.text_frame.paragraphs:
        morceaux = []
        for enfant in paragraphe._p:
            nom = etree.QName(enfant).localname
            if nom == "r":
                morceaux.append(enfant.findtext("a:t", default="", namespaces=_NS))
            elif nom == "br":
                morceaux.append("\n")
            elif nom == "fld":
                morceaux.append(str(numero) if enfant.get("type") == "slidenum" else enfant.findtext("a:t", default="", namespaces=_NS))
        lignes.append("".join(morceaux).replace("\r\n", "\n").replace("\r", "\n"))   # « \r » interdit (contrat A2)
    while lignes and not lignes[0].strip("\n"):
        lignes.pop(0)
    while lignes and not lignes[-1].strip("\n"):
        lignes.pop()
    if not lignes:
        return [""]
    lignes[0] = lignes[0].lstrip("\n")
    lignes[-1] = lignes[-1].rstrip("\n")
    return lignes


def _numero_seul(forme) -> bool:
    """La zone ne contient que le champ « numéro de diapositive » (blancs permis) : elle devient `slideNumber`."""
    champ = False
    for paragraphe in forme.text_frame.paragraphs:
        for enfant in paragraphe._p:
            nom = etree.QName(enfant).localname
            if nom == "fld" and enfant.get("type") == "slidenum":
                champ = True
            elif nom in ("r", "fld") and enfant.findtext("a:t", default="", namespaces=_NS).strip():
                return False
    return champ


def _cle_emplacement(forme) -> str | None:
    """placeholderKey d'un espace réservé : type et index (« title-0 », « body-1 »...)."""
    try:
        fmt = forme.placeholder_format
        return f"{_EMPLACEMENTS.get(fmt.type, 'other')}-{int(fmt.idx)}"
    except (AttributeError, ValueError, TypeError):
        return None


def _nom_structure(texte, defaut: str) -> str:
    """Nom valide pour le contrat v1.4 (une ligne, 1 à 120 caractères)."""
    nom = " ".join(re.sub(r"[\x00-\x1f\x7f]", " ", str(texte or "")).split())[:120].strip()
    return nom or defaut


# -- conversion ---------------------------------------------------------------------------

class Convertisseur:
    def __init__(self, reglages: Settings, chemin: Path, rendus: Path | None, numerotation: str = "toutes"):
        try:
            self.pres = Presentation(str(chemin))
        except Exception as exc:
            raise ErreurLecture(f"Fichier illisible comme présentation PowerPoint : {exc}") from exc
        self.reglages = reglages
        self.cadre = Cadre(int(self.pres.slide_width or Emu(12192000)), int(self.pres.slide_height or Emu(6858000)))
        self.rendus = rendus
        # « toutes » : une image par diapositive, masquées comprises (T05.28) ; « visibles » : anciens rendus, sans elles
        self.numerotation = numerotation
        self.en_image = 0      # objets repris en image découpée
        self.perdus = 0        # objets sans rendu disponible pour les reprendre
        self.perdus_par_diapositive: dict[str, int] = {}
        self.masquees_sans_rendu: list[int] = []
        self.sections_ignorees: list[str] = []
        self.dispositions: dict = {}   # (partie de la disposition, décor du masque affiché) -> disposition v1.4
        self._rendu = None     # image PIL de la diapositive en cours
        self._numero = 0       # numéro de la diapositive en cours dans le fichier (champ « n° de page »)
        self.comment_elements = {}
        self._comments_active = False

    # -- aides ----------------------------------------------------------------------------

    def _element(self, genre: str, forme, disposition: dict, **champs) -> dict:
        nom = (" ".join((forme.name or "").split())[:120] or None) if forme is not None else None
        value = {"elementId": projets.nouvel_id("el"), "kind": genre, "name": nom, "description": None,
                "layout": disposition, "locked": False,
                "detection": {"detected": genre in ("chart", "table"), "origin": "pptx-import"},
                "bindings": [], "content": {}, "style": {}, **champs}
        if self._comments_active and forme is not None:self.comment_elements.setdefault((self._numero,int(forme.shape_id)),value['elementId'])
        return value

    def _decoupe(self, forme, boite, motif: str) -> dict | None:
        """L'objet repris en image depuis le rendu de la diapositive."""
        disposition = self.cadre.disposition(boite, rogner=True)
        if disposition is None:
            return None
        src = None
        if self._rendu is not None:
            largeur, hauteur = self._rendu.size
            x0, y0 = disposition["x"], disposition["y"]
            x1, y1 = x0 + disposition["width"], y0 + disposition["height"]
            zone = (round(x0 * largeur), round(y0 * hauteur), round(x1 * largeur), round(y1 * hauteur))
            if zone[2] > zone[0] and zone[3] > zone[1]:
                tampon = io.BytesIO()
                self._rendu.crop(zone).save(tampon, format="PNG", optimize=True)
                src = projets.sauver_image(self.reglages, tampon.getvalue(), "png")
        if src:
            self.en_image += 1
        else:
            self.perdus += 1
        el = self._element("image", forme, disposition, content={"src": src, "alt": f"{motif} (repris en image)", "fileName": None},
                           style={"objectFit": "fill"})
        el["description"] = f"{motif} : non modifiable dans l'atelier, repris en image depuis le rendu de la diapositive."
        return el

    def _chaine(self, forme, maitre, niveau=0) -> list:
        """Nœuds du niveau de texte demandé, du plus proche au plus lointain :
        la forme, la disposition puis le masque (placeholders), sinon le style par défaut de la présentation."""
        chaine = []

        def ajouter(element, chemin):
            noeud = element.find(chemin, _NS) if element is not None else None
            if noeud is not None:
                chaine.append(noeud)

        niveau = max(0, min(8, niveau)) + 1
        ajouter(forme._element, f"p:txBody/a:lstStyle/a:lvl{niveau}pPr")
        if forme.is_placeholder:
            base = forme
            for _ in range(2):
                try:
                    base = base._base_placeholder
                except Exception:
                    base = None
                if base is None:
                    break
                ajouter(base._element, f"p:txBody/a:lstStyle/a:lvl{niveau}pPr")
            nature = forme.placeholder_format.type
            style = "titleStyle" if nature in _TITRES else "bodyStyle" if nature in _CORPS else "otherStyle"
            ajouter(maitre._element, f"p:txStyles/p:{style}/a:lvl{niveau}pPr")
        else:
            ajouter(self.pres._element, f"p:defaultTextStyle/a:lvl{niveau}pPr")
        return chaine

    @staticmethod
    def _corps_texte(forme, attribut: str):
        """Attribut de a:bodyPr (ancrage, vertical...) de la forme, sinon de ses placeholders de base."""
        base = forme
        for _ in range(3):
            noeud = base._element.find("p:txBody/a:bodyPr", _NS) if base is not None else None
            if noeud is not None and noeud.get(attribut) is not None:
                return noeud.get(attribut)
            try:
                base = base._base_placeholder if base.is_placeholder else None
            except Exception:
                base = None
        return None

    def _style_texte(self, forme, theme: Theme, maitre, taille_defaut: float) -> dict:
        paragraphes = forme.text_frame.paragraphs
        # une zone n'a qu'un style dans l'atelier : celui du passage le plus long (une étiquette en gras
        # en tête de paragraphe ne rend pas tout le texte gras)
        passages = [r for p in paragraphes for r in p.runs if r.text.strip()]
        premier = max(passages, key=lambda r: len(r.text.strip())) if passages else None
        chaine = self._chaine(forme, maitre)
        p_pr = paragraphes[0]._p.find("a:pPr", _NS)
        rprs = ([premier._r.find("a:rPr", _NS)] if premier is not None else []) + ([p_pr.find('a:defRPr', _NS)] if p_pr is not None else []) + [n.find("a:defRPr", _NS) for n in chaine]
        rprs = [n for n in rprs if n is not None]

        def attribut(nom):
            return next((n.get(nom) for n in rprs if n.get(nom) is not None), None)

        # TASK 30 : la couleur du style de la forme (p:style/a:fontRef) passe après celles de la forme elle-même (passage,
        # lstStyle) et avant les styles par défaut de la présentation ; sans fontRef, ordre inchangé
        reference = forme._element.find("p:style/a:fontRef", _NS)
        propres = [n for n in rprs if any(a is forme._element for a in n.iterancestors())]
        sources = propres + ([reference] if reference is not None and len(reference) else []) + [n for n in rprs if n not in propres]
        couleur = None
        for n in sources:
            if n is reference:
                couleur = theme.couleur_xml(n)
                break
            if n.find("a:solidFill", _NS) is not None:
                couleur = theme.couleur_xml(n.find("a:solidFill", _NS))
                break
        police = next((n.find("a:latin", _NS).get("typeface") for n in rprs
                       if n.find("a:latin", _NS) is not None and n.find("a:latin", _NS).get("typeface")), None)
        titre = forme.is_placeholder and forme.placeholder_format.type in _TITRES
        police = {"+mj-lt": theme.titre, "+mn-lt": theme.corps}.get(police, police) or (theme.titre if titre else theme.corps)
        taille = int(attribut("sz")) / 100 if attribut("sz") else taille_defaut
        ajuste = forme._element.find("p:txBody/a:bodyPr/a:normAutofit", _NS)
        if ajuste is not None and ajuste.get("fontScale"):
            taille *= int(ajuste.get("fontScale")) / 100000   # texte rétréci par PowerPoint pour tenir dans la zone
        p_pr = paragraphes[0]._p.find("a:pPr", _NS)
        alignement = (p_pr.get("algn") if p_pr is not None else None) or next((n.get("algn") for n in chaine if n.get("algn")), None)
        return {"fontFamily": police, "fontSizePt": round(max(TAILLE_POLICE_MIN, min(TAILLE_POLICE_MAX, taille)), 1),
                "bold": attribut("b") in ("1", "true"), "italic": attribut("i") in ("1", "true"),
                "underline": attribut("u") not in (None, "none"),
                "color": couleur or theme.schema("tx1") or "#101828",
                "align": _ALIGN_XML.get(alignement, "left"),
                "verticalAlign": _ANCRE_XML.get(self._corps_texte(forme, "anchor"), "top"),
                "textMarginsPt": {side: round(int(self._corps_texte(forme, attr) or default) / 12700, 4)
                                  for side, attr, default in (('left','lIns',91440),('right','rIns',91440),('top','tIns',45720),('bottom','bIns',45720))},
                "background": theme.remplissage(forme)}

    def _paragraphes_importes(self, forme, theme, maitre, style):
        """P11-24 : listes, retraits, espacements et passages ; heritage par niveau et priorite OOXML."""
        result=[]
        fit=forme._element.find('p:txBody/a:bodyPr/a:normAutofit',_NS)
        scale=int(fit.get('fontScale','100000'))/100000 if fit is not None else 1
        for paragraph in forme.text_frame.paragraphs:
            ppr=paragraph._p.find('a:pPr',_NS)
            level=int(ppr.get('lvl','0')) if ppr is not None else 0
            chain=([ppr] if ppr is not None else [])+self._chaine(forme,maitre,level)
            def attr(key):return next((x.get(key) for x in chain if x.get(key) is not None),None)
            def child(*tags):
                return next((x for parent in chain for x in parent if etree.QName(x).localname in tags),None)
            p={'runs':[],'level':level,'list':None}
            align=attr('algn')
            if align in _ALIGN_XML:p['align']=_ALIGN_XML[align]
            left,first=attr('marL'),attr('indent')
            if left is not None or first is not None:p['indent']={'leftPt':int(left or 0)/12700,'firstLinePt':int(first or 0)/12700}
            for tag,key in (('spcBef','spaceBeforePt'),('spcAft','spaceAfterPt')):
                node=child(tag)
                pts=node.find('a:spcPts',_NS) if node is not None else None
                if pts is not None:p[key]=int(pts.get('val'))/100
            node=child('lnSpc')
            if node is not None:
                pts,pct=node.find('a:spcPts',_NS),node.find('a:spcPct',_NS)
                if pts is not None:p['lineSpacing']={'mode':'exact','value':int(pts.get('val'))/100}
                elif pct is not None:p['lineSpacing']={'mode':'multiple','value':int(pct.get('val'))/100000}
            bullet=child('buNone','buChar','buAutoNum')
            if bullet is not None and etree.QName(bullet).localname=='buChar':
                p['list']={'type':'bullet','char':bullet.get('char')}
                color=child('buClr','buClrTx');font=child('buFont','buFontTx');size=child('buSzPct','buSzPts','buSzTx')
                if color is not None and etree.QName(color).localname=='buClr':p['list']['color']=theme.couleur_xml(color)
                if font is not None and font.get('typeface'):p['list']['font']=font.get('typeface')
                if size is not None and size.get('val'):
                    p['list']['sizeRatio']=int(size.get('val'))/(100000 if etree.QName(size).localname=='buSzPct' else 100*style['fontSizePt'])
            elif bullet is not None and etree.QName(bullet).localname=='buAutoNum' and bullet.get('type') in poc2.NUMEROTATIONS:
                p['list']={'type':'number','format':bullet.get('type'),'start':int(bullet.get('startAt','1'))}
            defaults=[x.find('a:defRPr',_NS) for x in chain]
            for node in paragraph._p:
                tag=etree.QName(node).localname
                if tag=='br':text='\n'
                elif tag in ('r','fld'):text=str(self._numero) if node.get('type')=='slidenum' else node.findtext('a:t',default='',namespaces=_NS)
                else:continue
                rprs=[x for x in [node.find('a:rPr',_NS)]+defaults if x is not None]
                local={}
                for name,key in (('b','bold'),('i','italic')):
                    v=next((x.get(name) for x in rprs if x.get(name) is not None),None)
                    if v is not None:local[key]=v in ('1','true')
                size=next((x.get('sz') for x in rprs if x.get('sz') is not None),None)
                if size is not None:
                    local['fontSizePt']=max(TAILLE_POLICE_MIN,min(TAILLE_POLICE_MAX,int(size)/100*scale))
                font=next((x.find('a:latin',_NS).get('typeface') for x in rprs if x.find('a:latin',_NS) is not None),None)
                if font:local['fontFamily']={'+mj-lt':theme.titre,'+mn-lt':theme.corps}.get(font,font)
                color=next((x.find('a:solidFill',_NS) for x in rprs if x.find('a:solidFill',_NS) is not None),None)
                if color is not None:local['color']=theme.couleur_xml(color) or style['color']
                # La taille globale inclut deja l'eventuel normAutofit ; un passage identique l'herite.
                for key in list(local):
                    if key in style and local[key]==style[key]:del local[key]
                if text:p['runs'].append({'text':text.replace('\r\n','\n').replace('\r','\n'),'style':local})
            if not p['runs']:p['runs']=[{'text':'','style':{}}]
            result.append(p)
        while len(result)>1 and not any(r['text'].strip('\n') for r in result[0]['runs']):result.pop(0)
        while len(result)>1 and not any(r['text'].strip('\n') for r in result[-1]['runs']):result.pop()
        result[0]['runs'][0]['text']=result[0]['runs'][0]['text'].lstrip('\n')
        result[-1]['runs'][-1]['text']=result[-1]['runs'][-1]['text'].rstrip('\n')
        for paragraph in (result[0], result[-1]):
            paragraph['runs'] = [r for r in paragraph['runs'] if r['text']] or [{'text':'','style':{}}]
        return result

    # -- par genre ------------------------------------------------------------------------

    def _graphe(self, forme, boite, theme: Theme) -> dict | None:
        graphe = forme.chart
        try:
            nature = graphe.chart_type.name
            trace = graphe.plots[0]
            series = list(trace.series)
            etiquettes = [str(c) for c in trace.categories]
        except Exception:
            traces = [etree.QName(t).localname for t in graphe._chartSpace.iterfind("c:chart/c:plotArea/*", _NS)]
            return self._decoupe(forme, boite, next((_TRACES_NON_LUS[t] for t in traces if t in _TRACES_NON_LUS), "Graphe d'un type non lu"))
        if nature in _CAMEMBERTS and series:
            return self._camembert(forme, boite, theme, graphe, trace, nature, series, etiquettes)
        genre = next((g for cle, g in (("LINE", "line"), ("COLUMN", "column"), ("BAR", "bar"), ("AREA", "area"))
                      if nature.startswith(cle)), None)
        if genre is None or not series:
            return self._decoupe(forme, boite, f"Graphe « {nature.lower().replace('_', ' ')} »")
        xml = graphe._chartSpace
        # P10-12 (D2) : TOUS les groupes de tracés pris en charge, rattachés à LEUR axe de valeurs (relation c:axId, jamais l'ordre des groupes)
        from pptx.chart.plot import PlotTypeInspector
        groupes = []
        for plot in graphe.plots:
            tag = etree.QName(plot._element).localname
            g = {"lineChart": "line", "areaChart": "area"}.get(tag) or (
                ("bar" if (plot._element.xpath("c:barDir/@val") or ["col"])[0] == "bar" else "column") if tag == "barChart" else None)
            if g is None:
                return self._decoupe(forme, boite, f"Graphe combiné (tracé « {tag} » non pris en charge)")
            ids = plot._element.xpath("c:axId/@val")
            val_id = next((i for i in ids if xml.xpath(f".//c:valAx[c:axId/@val='{i}']")), None)
            try:
                marqueurs = "MARKERS" in PlotTypeInspector.chart_type(plot).name
            except Exception:
                marqueurs = False
            groupes.append({"plot": plot, "genre": g, "val": val_id, "marqueurs": marqueurs})
        axes_val = list(dict.fromkeys(gr["val"] for gr in groupes))
        if len(axes_val) > 2 or any(gr["genre"] == "bar" for gr in groupes) and len({gr["genre"] for gr in groupes}) > 1:
            return self._decoupe(forme, boite, "Graphe combiné non représentable dans l'atelier (aucune série perdue : repris en image)")
        ax_el = {i: (xml.xpath(f".//c:valAx[c:axId/@val='{i}']") or [None])[0] for i in axes_val}
        lus = {i: _axe_valeurs_lu(ax_el[i]) for i in axes_val}
        position_principale = "b" if groupes[0]["genre"] == "bar" else "l"
        primaire = next((i for i in axes_val if lus[i]["axPos"] == position_principale), axes_val[0])
        secondaire = next((i for i in axes_val if i != primaire), None)
        genre = next(gr["genre"] for gr in groupes if gr["val"] == primaire)
        if len({gr["genre"] for gr in groupes}) > 1 and genre not in ("column", "line", "area"):
            return self._decoupe(forme, boite, "Graphe combiné non représentable dans l'atelier (aucune série perdue : repris en image)")
        axe_date = bool(xml.xpath(".//c:dateAx"))
        marque_1904 = xml.xpath("c:date1904")
        base_1904 = bool(marque_1904) and (marque_1904[0].get("val") or "1") in ("1", "true")
        # D1 : le TYPE D'AXE du fichier décide (jamais le texte des libellés) : c:dateAx → dates ; c:catAx → dates seulement si les
        # catégories sont de vrais nombres de dates (cache numérique au format date) ; libellés texte « ressemblant » à des dates → catégories
        code_cat = " ".join(xml.xpath(".//c:ser[1]/c:cat//c:numCache/c:formatCode/text()")).lower()
        cat_dates_numeriques = bool(xml.xpath(".//c:catAx")) and bool(re.search(r"[dmy]", code_cat.replace("general", "")))
        vers_date = axe_date or cat_dates_numeriques
        toutes = [(serie, gr) for gr in groupes for serie in gr["plot"].series]
        # P10-12 (D2-B) : catégories PROPRES à chaque série (sa référence native c:cat et son cache), jamais celles du premier groupe appliquées
        # aux autres ; série sans c:cat : catégories de la première série de SON groupe (sinon celles du graphe, comportement historique)
        cats_series, par_groupe = [], {}
        for serie, gr in toutes:
            c = _categories_serie(serie._element)
            if c is None:
                c = par_groupe.get(id(gr), etiquettes)
            par_groupe.setdefault(id(gr), c)
            cats_series.append(c)
        distinctes = any(c != cats_series[0] for c in cats_series)   # toutes[0] = première série du premier tracé = source de `etiquettes`
        if not distinctes:   # mêmes catégories pour toutes les séries : chemin historique inchangé
            dates = [_date_iso(e, True, base_1904) if vers_date else None for e in etiquettes]
            en_dates = bool(dates) and all(dates)
            x = dates if en_dates else etiquettes
            observations = [[(x[i], v) for i, v in enumerate(list(serie.values)[:len(x)])] for serie, _ in toutes]
        else:
            observations, en_dates, motif = _observations_distinctes(toutes, cats_series, vers_date, axe_date, base_1904)
            if motif:
                return self._decoupe(forme, boite, f"Graphe dont les séries n'ont pas les mêmes dates ou catégories ({motif}) : repris en image, "
                                                   "aucune valeur associée à une autre date")
        brutes = {i: [v for serie, gr in toutes if gr["val"] == i for v in serie.values if isinstance(v, (int, float))] for i in axes_val}
        formats, diagnostics = {}, []
        if distinctes:
            diagnostics.append("les séries n'ont pas toutes les mêmes dates ou catégories : chaque valeur reste associée à sa propre date, "
                               "les observations absentes restent vides (jamais zéro ni interpolées)")
        for i in axes_val:   # D1 / D4 : format, facteur et diagnostic PROPRES à chaque axe (jamais le facteur d'un axe appliqué à l'autre)
            code = lus[i]["code"]   # règle historique : seul le format de l'AXE compte (jamais celui du cache des séries)
            formats[i] = _format_valeurs(code, brutes[i])
            if formats[i][2]:
                diagnostics.append(formats[i][2])
        liaisons, contenu, styles = [], [], {}
        for rang, ((serie, gr), obs) in enumerate(list(zip(toutes, observations))[:projets.MAX_SERIES], start=1):
            cle, liaison = f"s{rang}", projets.nouvel_id("bnd")
            nom = (serie.name or f"Série {rang}").strip()
            facteur = formats[gr["val"]][1]
            # observation absente : AUCUN point (jamais zéro, jamais interpolée) ; couple date/valeur de la série elle-même
            points = [{"x": xo, "y": round(_fois(v, facteur), 9)} for xo, v in obs
                      if isinstance(v, (int, float)) and math.isfinite(v)]
            liaisons.append({"bindingId": liaison, "role": "series", "label": f"Série {rang} — {nom}",
                             "seriesId": None, "universeId": None})
            contenu.append({"seriesKey": cle, "label": nom, "bindingId": liaison, "cachedPoints": points})
            try:
                format_serie = serie.format.line if gr["genre"] == "line" else serie.format.fill
                couleur = theme.couleur(format_serie.color if gr["genre"] == "line" else format_serie.fore_color) \
                    if (format_serie.fill.type if gr["genre"] == "line" else format_serie.type) == MSO_FILL.SOLID else None
            except Exception:
                couleur = None
            styles[cle] = {"color": couleur or PALETTE[(rang - 1) % len(PALETTE)], "lineWidthPt": 2, "showMarkers": gr["marqueurs"]}
            if gr["genre"] != genre:
                styles[cle]["chartType"] = gr["genre"]
            if gr["val"] == secondaire:
                styles[cle]["axis"] = "secondary"
        titre = None
        if graphe.has_title and graphe.chart_title.has_text_frame:
            titre = " ".join(graphe.chart_title.text_frame.text.split()) or None
        try:
            taille = graphe.font.size.pt if graphe.font.size else 10
        except Exception:
            taille = 10
        p_lu, (p_fmt, p_fac, _) = lus[primaire], formats[primaire]
        axe_y = {"show": not p_lu["masque"], "title": None, "min": _fois(p_lu["min"], p_fac), "max": _fois(p_lu["max"], p_fac),
                 "format": p_fmt, **_ticks_y_lus(p_lu, p_fac)}
        # P10-13 : quadrillage relu sur l'axe de valeurs principal et sur l'axe des abscisses de son groupe (jamais celui d'un autre groupe)
        ids_cat = [i for gr in groupes if gr["val"] == primaire for i in gr["plot"]._element.xpath("c:axId/@val") if i != primaire][:1]
        ax_cat = (xml.xpath(f".//c:catAx[c:axId/@val='{ids_cat[0]}'] | .//c:dateAx[c:axId/@val='{ids_cat[0]}']") or [None])[0] if ids_cat else None
        diagnostics += _grille_diagnostics(ax_el[primaire], "axe des valeurs") + _grille_diagnostics(ax_cat, "axe des abscisses")   # P10-13 (D3)
        _, grille_v = _grille_lue(ax_el[primaire], False)
        # « toutes les N » relu seulement pour des catégories TEXTE (dates : axe de dates pour PowerPoint, c:tickMarkSkip sans effet)
        grille_c_on, grille_c = _grille_lue(ax_cat, ax_cat is not None and etree.QName(ax_cat).localname == "catAx" and not en_dates)
        grilles = {**({"value": grille_v} if grille_v else {}), **({"category": {"show": True, **grille_c}} if grille_c_on else {})}
        if secondaire is not None and any(st.get("axis") == "secondary" for st in styles.values()):
            s_lu, (s_fmt, s_fac, _) = lus[secondaire], formats[secondaire]
            axe_y2 = {"show": not s_lu["masque"], "title": None, "min": _fois(s_lu["min"], s_fac), "max": _fois(s_lu["max"], s_fac), "format": s_fmt}
        else:
            axe_y2 = None
        el = self._element("chart", forme, self.cadre.disposition(boite, forme.rotation),
                           bindings=liaisons,
                           content={"chartType": genre, "xKind": "date" if en_dates else "category", "series": contenu},
                           style={"title": titre, "showTitle": bool(titre), "showLegend": bool(graphe.has_legend),
                                  "legendPosition": _LEGENDE.get(graphe.legend.position, "bottom") if graphe.has_legend else "none",
                                  "fontFamily": self._police_generale(graphe, theme), "fontSizePt": round(max(TAILLE_POLICE_MIN, taille), 1),
                                  "background": theme.remplissage(forme), "showGridlines": bool(p_lu["grille"]),
                                  "axisX": {"show": True, "title": None,
                                            "format": {"kind": "date" if en_dates else "text", "decimals": 0, "currency": None},
                                            **_axe_x_importe(xml, en_dates, base_1904)},
                                  "axisY": axe_y,
                                  **({"axisY2": axe_y2} if axe_y2 else {}),
                                  **({"gridlines": grilles} if grilles else {}),
                                  "seriesStyles": styles})
        series = [serie for serie, _ in toutes]
        reprises = len(series[:projets.MAX_SERIES])
        el["description"] = (f"Graphe importé : {reprises} série{'s' if reprises > 1 else ''}, valeurs du fichier, à relier à une donnée"
                             + (f" ({len(series) - reprises} série(s) au-delà de {projets.MAX_SERIES} non reprises)" if len(series) > reprises else "") + "."
                             + "".join(f" Attention : {d}." for d in diagnostics))
        return el

    def _camembert(self, forme, boite, theme: Theme, graphe, trace, nature: str, series: list, etiquettes: list) -> dict | None:
        """Camembert ou anneau -> graphique `pie` / `doughnut` modifiable (contrat § 7.2), une part par point de la
        première série, valeurs du fichier. Ce que le contrat ne représente pas (plusieurs anneaux, plus de 12 parts,
        aucune valeur) reste en image, motif à l'appui ; ce qui est simplifié est dit dans la description."""
        genre = _CAMEMBERTS[nature]
        nom_type = "Camembert" if genre == "pie" else "Anneau"
        ser = series[0]._element
        valeurs = list(series[0].values)
        if genre == "doughnut" and len(series) > 1:
            return self._decoupe(forme, boite, f"Anneau à {len(series)} séries (anneaux concentriques)")
        if not valeurs:
            return self._decoupe(forme, boite, f"{nom_type} sans valeur")
        if len(valeurs) > poc2.MAX_PARTS:
            return self._decoupe(forme, boite, f"{nom_type} de {len(valeurs)} parts (au plus {poc2.MAX_PARTS})")
        ecarts = []
        if len(series) > 1:
            ecarts.append(f"{len(series) - 1} série(s) suivante(s) non reprise(s) (PowerPoint ne dessine que la première)")
        if any(int(n.get("val", "0")) > 0 for n in ser.iter(f"{{{_NS['c']}}}explosion")):
            ecarts.append("éclatement des parts non repris")
        # étiquettes : celles de la série, sinon celles du graphique
        etiq = ser.find("c:dLbls", _NS)
        etiq = etiq if etiq is not None else trace._element.find("c:dLbls", _NS)
        # unité des valeurs : le format des DONNÉES seul (0.2304 au format 0.0 % = 23,04 %) ; celui des étiquettes ne
        # règle que leur affichage (un format % posé sur des étiquettes de valeurs 60 ne fait pas de 60 une fraction)
        code_donnees = ser.findtext("c:val/c:numRef/c:numCache/c:formatCode", default="", namespaces=_NS)
        pourcent = "%" in code_donnees
        format_etiq = etiq.find("c:numFmt", _NS) if etiq is not None else None
        code = format_etiq.get("formatCode", "") if format_etiq is not None and format_etiq.get("sourceLinked") != "1" else code_donnees
        # catégories : libellés du fichier ; dates d'une catégorie numérique datée en ISO ; sans catégorie : 1, 2, 3...
        # comme la légende de PowerPoint
        code_categories = ser.findtext("c:cat/c:numRef/c:numCache/c:formatCode", default="", namespaces=_NS)
        en_dates = bool(code_categories) and bool(_FORMAT_DATE.search(code_categories)) and "%" not in code_categories
        noms = []
        for i in range(len(valeurs)):
            nom = etiquettes[i] if i < len(etiquettes) else str(i + 1)
            nom = (_date_iso(nom, True) or nom) if en_dates else nom
            if len(nom) > 120:
                ecarts.append(f"libellé de la part {i + 1} coupé à 120 caractères")
            noms.append(nom[:120])
        # couleurs : point (c:dPt), sinon couleurs variées du thème (accent1 à 6), sinon couleur de la série
        varie = trace._element.find("c:varyColors", _NS) is None or _drapeau(trace._element, "varyColors")
        points = {int(d.find("c:idx", _NS).get("val")): d for d in ser.findall("c:dPt", _NS) if d.find("c:idx", _NS) is not None}
        remplissage_serie = ser.find("c:spPr/a:solidFill", _NS)
        parts, liaisons, couleurs, sans_valeur = [], [], {}, 0
        for i, (nom, brut) in enumerate(zip(noms, valeurs), start=1):
            if not isinstance(brut, (int, float)) or not math.isfinite(brut):
                valeur = None   # cellule vide du fichier : aucune valeur inventée
                sans_valeur += 1
            elif brut < 0:
                valeur = None
                ecarts.append(f"part « {nom} » : valeur négative {brut:g} non reprise (le contrat n'accepte que des valeurs ≥ 0)")
            else:
                valeur = _fois_cent(brut) if pourcent else brut
            cle, liaison = f"p{i}", projets.nouvel_id("bnd")
            parts.append({"sliceKey": cle, "label": nom, "value": valeur, "bindingId": liaison})
            liaisons.append({"bindingId": liaison, "role": "cell", "label": f"Part {i} — {nom}"[:120],
                             "seriesId": None, "universeId": None})
            point = points.get(i - 1)
            remplissage = point.find("c:spPr/a:solidFill", _NS) if point is not None else None
            couleur = theme.couleur_xml(remplissage) if remplissage is not None else None
            if couleur is None and varie:
                couleur = theme.schema(f"accent{(i - 1) % 6 + 1}")
            elif couleur is None and remplissage_serie is not None:
                couleur = theme.couleur_xml(remplissage_serie)
            couleurs[cle] = {"color": couleur or PALETTE[(i - 1) % len(PALETTE)]}
        if sans_valeur:
            ecarts.append(f"{sans_valeur} part(s) sans valeur dans le fichier, laissée(s) vide(s)")
        # forme : angle de la première part ; trou de l'anneau en % du diamètre, borné comme le contrat
        angle = trace._element.find("c:firstSliceAng", _NS)
        debut = int(angle.get("val", "0")) % 360 if angle is not None and (angle.get("val") or "0").isdigit() else 0
        trou = 0
        if genre == "doughnut":
            taille = trace._element.find("c:holeSize", _NS)
            chiffres = re.sub(r"\D", "", taille.get("val", "")) if taille is not None else ""
            trou = int(chiffres) / 100 if chiffres else 0.5
            if not 0.1 <= trou <= 0.9:
                ecarts.append(f"trou de {round(trou * 100)} % ramené entre 10 et 90 %")
                trou = min(0.9, max(0.1, trou))
        # étiquettes de données : contenu, position, police, format d'affichage
        visible = etiq is not None and not _drapeau(etiq, "delete")
        contenus = ("showVal", "showCatName", "showPercent")
        val, cat, pct = (_drapeau(etiq, n) if visible else False for n in contenus)
        source = etiq   # nœud qui donne position et police des étiquettes
        propres = [d for d in etiq.findall("c:dLbl", _NS) if not _drapeau(d, "delete")] if visible else []
        if visible and not (val or cat or pct) and propres:
            # étiquettes posées part par part (fréquent dans les fichiers ACME) : un réglage commun à TOUTES les parts
            # vaut pour le graphique ; texte saisi et positions manuelles ne sont pas repris
            reglages = {tuple(_drapeau(d, n) for n in contenus) for d in propres}
            couvertes = {int(d.find("c:idx", _NS).get("val", "-1")) for d in propres if d.find("c:idx", _NS) is not None}
            if len(reglages) == 1 and any(next(iter(reglages))) and couvertes >= set(range(len(valeurs))):
                val, cat, pct = next(iter(reglages))
                source, propres = propres[0], []
                ecarts.append("étiquettes réglées part par part dans le fichier : réglage commun repris")
                if any(d.find("c:tx", _NS) is not None for d in etiq.findall("c:dLbl", _NS)):
                    ecarts.append("texte saisi des étiquettes non repris (valeurs affichées)")
                if any(d.find("c:layout/c:manualLayout", _NS) is not None for d in etiq.findall("c:dLbl", _NS)):
                    ecarts.append("positions manuelles des étiquettes non reprises")
        if pct:
            contenu_etiq = "categoryPercent" if cat else "percent"
            if val:
                ecarts.append("valeur non reprise dans les étiquettes (pourcentage affiché)")
        elif val:
            contenu_etiq = "value"
            if cat:
                ecarts.append("nom de catégorie non repris dans les étiquettes (valeur affichée)")
        else:
            contenu_etiq = "category" if cat else "percent"
        if visible and _drapeau(etiq, "showSerName"):
            ecarts.append("nom de série non repris dans les étiquettes")
        if propres:
            ecarts.append("réglages d'étiquettes propres à certaines parts non repris")
        position = source.find("c:dLblPos", _NS) if source is not None else None
        police_etiq = source.find("c:txPr/a:p/a:pPr/a:defRPr", _NS) if source is not None else None
        if police_etiq is None and source is not None:
            police_etiq = source.find("c:tx/c:rich/a:p/a:r/a:rPr", _NS)
        taille_etiq = int(police_etiq.get("sz")) / 100 if police_etiq is not None and (police_etiq.get("sz") or "").isdigit() else None
        remplissage_etiq = police_etiq.find("a:solidFill", _NS) if police_etiq is not None else None
        decimales = min(6, _decimales(code, [p["value"] for p in parts]))
        if contenu_etiq == "value" and "%" in code and not pourcent:
            ecarts.append("format % des étiquettes non repris (valeurs du fichier qui ne sont pas des pourcentages)")
        format_affiche = {"kind": "percent", "decimals": decimales, "currency": None} if pourcent or (contenu_etiq != "value" and "%" in code) \
            else {"kind": "number", "decimals": decimales, "currency": None} if contenu_etiq == "value" else None
        etiquettes_style = {"show": bool(val or cat or pct), "position": _POSITION_ETIQUETTE.get(position.get("val") if position is not None else None, "auto"),
                            "content": contenu_etiq,
                            "format": format_affiche,
                            "fontSizePt": round(max(TAILLE_POLICE_MIN, min(TAILLE_POLICE_MAX, taille_etiq)), 1) if taille_etiq else None,
                            "color": theme.couleur_xml(remplissage_etiq) if remplissage_etiq is not None else None,
                            "lastPointOnly": False}
        titre = None
        if graphe.has_title and graphe.chart_title.has_text_frame:
            titre = " ".join(graphe.chart_title.text_frame.text.split()) or None
        try:
            taille_police = graphe.font.size.pt if graphe.font.size else 10
        except Exception:
            taille_police = 10
        el = self._element("chart", forme, self.cadre.disposition(boite, forme.rotation), bindings=liaisons,
                           content={"chartType": genre, "xKind": "category", "series": [], "slices": parts},
                           style={"title": titre, "showTitle": bool(titre), "showLegend": bool(graphe.has_legend),
                                  "legendPosition": _LEGENDE.get(graphe.legend.position, "right") if graphe.has_legend else "none",
                                  "fontFamily": self._police_generale(graphe, theme), "fontSizePt": round(max(TAILLE_POLICE_MIN, taille_police), 1),
                                  "background": theme.remplissage(forme), "showGridlines": False,
                                  "axisX": {"show": True, "title": None, "format": {"kind": "text", "decimals": 0, "currency": None}},
                                  "axisY": {"show": True, "title": None, "min": None, "max": None,
                                            "format": {"kind": "percent" if pourcent else "number", "decimals": decimales, "currency": None}},
                                  "seriesStyles": {}, "sliceStyles": couleurs,
                                  "pie": {"startAngleDeg": debut, "holeRatio": trou, "sort": "none"},
                                  "dataLabels": etiquettes_style})
        el["description"] = (f"{nom_type} importé : {len(parts)} part{'s' if len(parts) > 1 else ''}, valeurs du fichier, à relier à une donnée"
                             + (" ; valeurs au format % du fichier multipliées par 100 (0,25 -> 25)" if pourcent else "")
                             + "".join(f" ; {e}" for e in ecarts) + ".")
        return el

    def _tableau(self, forme, boite, theme: Theme) -> dict | None:
        tableau = forme.table
        lignes = list(tableau.rows)
        if not lignes:
            return None
        largeurs = [c.width for c in tableau.columns]
        total = sum(largeurs) or 1
        cles = [f"c{i}" for i in range(1, len(largeurs) + 1)]
        entete = [" ".join(c.text.split()) for c in lignes[0].cells]
        colonnes = [{"columnKey": k, "header": entete[i] or f"Colonne {i + 1}"} for i, k in enumerate(cles)]
        case = lambda r, i: f"ligne {r + 1}, colonne {i + 1}"   # noqa: E731 — numérotation PowerPoint (en-tête = ligne 1)
        # P5-03 : sans « Ligne d'en-tête » PowerPoint, la 1re ligne est une ligne de données VISIBLE (r0), plus un en-tête
        # masqué ; avec, elle reste l'intitulé des colonnes, converti en 1re ligne stylée par la migration (poc2._sans_entete)
        debut = 1 if tableau.first_row else 0
        # TASK 10 (import) : fusions PowerPoint (gridSpan, rowSpan) reprises dans content.merges quand le contrat le
        # permet : origine dans le corps (l'en-tête est la ligne des colonnes) et cellules couvertes vides. Sinon les
        # cellules restent séparées, chacune AVEC son propre texte, et le cas est signalé : aucun contenu supprimé.
        fusions, couvertes, ecartees = [], set(), []
        for r, ligne in enumerate(lignes):
            for i, cellule in enumerate(ligne.cells):
                if not cellule.is_merge_origin:
                    continue
                zone = [(r + dr, i + dc) for dr in range(cellule.span_height) for dc in range(cellule.span_width) if dr or dc]
                pleines = [p for p in zone if tableau.cell(*p).text.strip()]
                if r < debut:
                    ecartees.append(f"{case(r, i)} (touche la ligne d'en-tête)")
                elif pleines:
                    ecartees.append(f"{case(r, i)} (cellules couvertes non vides : {' ; '.join(case(*p) for p in pleines)}, "
                                    "contenu conservé)")
                else:
                    fusions.append({"rowKey": f"r{r}", "columnKey": cles[i], "rowSpan": cellule.span_height,
                                    "colSpan": cellule.span_width})
                    couvertes.update(zone)
        # TASK 10 (import) : hauteur de chaque ligne (a:tr/@h) dans style.rowStyles.heightPt, bornée par le contrat
        # (4 à 400 pt) ; le moteur de TASK 10 la traite comme un minimum (jamais de texte masqué). P7-20 : la ligne
        # d'en-tête aussi (r0, posée après la conversion de l'en-tête en 1re ligne, voir plus bas)
        hauteurs, bornees = {}, []
        for n, ligne in enumerate(lignes):
            brute =round(self.cadre.pt(ligne.height), 2) if ligne.height else 0
            if brute <= 0:
                continue   # pas de hauteur exploitable : parts égales de TASK 10, comme avant
            valeur = min(HAUTEUR_LIGNE[1], max(HAUTEUR_LIGNE[0], brute))
            if valeur != brute:
                bornees.append(f"{case(n, 0).split(',')[0]} : {brute} pt ramenée à {valeur} pt")
            hauteurs[f"r{n}"] = {"heightPt": valeur}
        liaisons, rangs = [], []
        numeriques = {k: True for k in cles}
        # P7-20 : décimales écrites dans la source ; alignement des cellules écrites ; mise en forme explicite (a:tcPr)
        decimales, alignements, styles_cellules, marges_c, ancres = {}, {}, {}, {}, {}
        for n, ligne in enumerate(lignes[debut:], start=debut):
            cellules = {}
            for i, cellule in enumerate(ligne.cells):
                texte = "" if (n, i) in couvertes else _texte_cellule(cellule.text)
                lu = _nombre(texte)
                # P7-20 (fidélité PowerPoint) : une cellule VIDE de la source reste vide ("" = vide voulu, affiché vide) ;
                # null reste réservé à une donnée absente (« Non renseigné ») et aux cellules couvertes par une fusion
                valeur = lu[0] if lu else (None if (n, i) in couvertes else texte)
                if valeur not in (None, "") and lu is None:
                    numeriques[cles[i]] = False
                if lu is not None:
                    decimales[(n, i)] = _decimales_texte(texte)
                if texte and (n, i) not in couvertes:
                    alignements[(n, i)] = _alignement(cellule)
                propre = {} if (n, i) in couvertes else _style_cellule(cellule, theme)
                if propre:
                    styles_cellules.setdefault(f"r{n}", {})[cles[i]] = propre
                if (n, i) not in couvertes:   # P7-20 (D1) : marges et ancrage de la source (ou valeurs PowerPoint par défaut)
                    marges_c[(n, i)], ancres[(n, i)] = _marges_cellule(cellule), _ancre_cellule(cellule)
                liaison = None
                if lu is not None and len(liaisons) < MAX_LIAISONS_TABLEAU:
                    liaison = projets.nouvel_id("bnd")
                    liaisons.append({"bindingId": liaison, "role": "cell",
                                     "label": f"Ligne {n} — {colonnes[i]['header']}", "seriesId": None, "universeId": None})
                cellules[cles[i]] = {"value": valeur, "bindingId": liaison}
            rangs.append({"rowKey": f"r{n}", "cells": cellules})
        for i, cellule in enumerate(lignes[0].cells if debut else []):   # en-tête : mise en forme explicite seulement
            if (0, i) not in couvertes and (propre := _style_cellule(cellule, theme)):
                styles_cellules.setdefault("r0", {})[cles[i]] = propre
            if (0, i) not in couvertes:
                marges_c[(0, i)], ancres[(0, i)] = _marges_cellule(cellule), _ancre_cellule(cellule)

        def police(cellule):
            run = next((r for p in cellule.text_frame.paragraphs for r in p.runs if r.text.strip()), None)
            return run.font if run is not None else None

        tete = lignes[0].cells[0]
        # couleur du corps prise dans une cellule de valeurs : la 1re colonne porte souvent des libellés sur fond foncé
        corps = lignes[1].cells[min(1, len(cles) - 1)] if len(lignes) > 1 else tete
        p_tete, p_corps = police(tete), police(corps)
        decimales_col = [max([d for (_, j), d in decimales.items() if j == i] or [0]) for i in range(len(cles))]
        # alignement de colonne : le plus fréquent dans ses cellules écrites (PowerPoint aligne à gauche par défaut, nombres
        # compris) ; une colonne sans texte garde l'ancien choix (nombres à droite)
        alignements_col = [max(sorted(set(a)), key=a.count) if (a := [v for (_, j), v in alignements.items() if j == i])
                           else ("right" if numeriques[k] else "left") for i, k in enumerate(cles)]
        taille = p_corps.size.pt if p_corps is not None and p_corps.size else 11
        el = self._element("table", forme, self.cadre.disposition(boite, forme.rotation), bindings=liaisons,
                           content={"columns": colonnes, "rows": rangs},
                           style={"fontFamily": (p_corps.name if p_corps is not None and p_corps.name else theme.corps),
                                  "fontSizePt": round(max(TAILLE_POLICE_MIN, min(TAILLE_POLICE_MAX, taille)), 1),
                                  "headerBackground": theme.remplissage(tete) or theme.couleurs.get("accent1", "#1D4274"),
                                  "headerColor": (theme.couleur(p_tete.color) if p_tete is not None and p_tete.color.type else None) or "#FFFFFF",
                                  "bodyColor": (theme.couleur(p_corps.color) if p_corps is not None and p_corps.color.type else None) or "#101828",
                                  "borderColor": "#DFE4EA", "zebra": bool(tableau.horz_banding),
                                  "showHeader": bool(tableau.first_row),
                                  "columnStyles": {k: {"align": alignements_col[i],
                                                       "widthRatio": round(largeurs[i] / total, 4),
                                                       "format": {"kind": "number", "decimals": decimales_col[i],
                                                                  "currency": None, "auto": True} if numeriques[k]
                                                       else {"kind": "text", "decimals": 0, "currency": None}}
                                                   for i, k in enumerate(cles)}})
        # P7-20 (format des nombres) : « 0 » reste « 0 », « 5 » reste « 5 », « 1,25 » garde 2 décimales. La colonne prend
        # le plus grand nombre de décimales écrit dans la source ; une cellule qui en écrit moins reçoit son propre format
        for (n, i), d in decimales.items():
            if numeriques[cles[i]] and d != decimales_col[i]:
                styles_cellules.setdefault(f"r{n}", {}).setdefault(cles[i], {})["format"] = {"kind": "number", "decimals": d,
                                                                                            "currency": None, "auto": True}
        for (n, i), a in alignements.items():   # cellule alignée autrement que sa colonne (contrat : left, center, right)
            if a != alignements_col[i] and a != "justify":
                styles_cellules.setdefault(f"r{n}", {}).setdefault(cles[i], {})["align"] = a
        # P7-20 (D1) : marges et ancrage de la source : la valeur la plus fréquente va au tableau (style.cellPaddingPt,
        # style.verticalAlign), une cellule différente garde la sienne (paddingPt, verticalAlign)
        cotes = ("top", "right", "bottom", "left")
        for valeurs, cle_tableau, cle_cellule, forme_valeur in ((marges_c, "cellPaddingPt", "paddingPt", lambda m: dict(zip(cotes, m))),
                                                                (ancres, "verticalAlign", "verticalAlign", lambda a: a)):
            if valeurs:
                commune = max(sorted(set(valeurs.values())), key=list(valeurs.values()).count)
                el["style"][cle_tableau] = forme_valeur(commune)
                for (n, i), v in valeurs.items():
                    if v != commune:
                        styles_cellules.setdefault(f"r{n}", {}).setdefault(cles[i], {})[cle_cellule] = forme_valeur(v)
        # P7-20 (D2) : style de tableau PowerPoint (tableStyleId) résolu ; inconnu : rien d'inventé, perte signalée
        spans = {(int(f["rowKey"][1:]), cles.index(f["columnKey"])): (f["rowSpan"], f["colSpan"]) for f in fusions}
        grille, style_inconnu = self._style_tableau(tableau, theme, len(lignes), len(cles), spans)
        if grille is not None:
            el["style"]["zebra"] = False   # les bandes viennent du style résolu, pas du gris par défaut de la migration
        if tableau.first_row:   # en-tête : sa mise en forme explicite passe par headerCellStyles (copiée en r0 à la migration)
            tete_propre = styles_cellules.pop("r0", None)
            if tete_propre:
                el["style"]["headerCellStyles"] = tete_propre
        if styles_cellules:
            el["style"]["cellStyles"] = styles_cellules
        hauteur_tete = hauteurs.pop("r0", None) if tableau.first_row else None
        if hauteurs:
            el["style"]["rowStyles"] = hauteurs
        if tableau.first_row:
            # P7-20 : l'en-tête devient ici la 1re ligne stylée (migration P5 existante, inchangée : elle ne refait rien à la
            # création), pour lui donner la hauteur de la source au lieu de la hauteur naturelle (17,95 pt à 11 pt)
            poc2._sans_entete(el, None)
            ligne_tete = (el["style"].get("rowStyles") or {}).get("r0")
            if hauteur_tete and ligne_tete is not None:
                ligne_tete["heightPt"] = hauteur_tete["heightPt"]
        if grille is not None:
            _appliquer_style(el["style"], grille, len(lignes), cles, couvertes,
                             garder_couleur=p_corps is not None and bool(p_corps.color.type),
                             garder_tete=p_tete is not None and bool(p_tete.color.type))
        if fusions:
            el["content"]["merges"] = fusions
        el["description"] = (f"Tableau importé : {len(lignes) - debut} ligne(s) × {len(cles)} colonne(s), "
                             f"{len(liaisons)} cellule(s) chiffrée(s) à relier à une donnée.")
        if ecartees:
            el["description"] += f" Fusion(s) PowerPoint non reprise(s), cellules gardées séparées : {' ; '.join(ecartees)}."
        if bornees:
            el["description"] += f" Hauteur(s) hors des limites de Trame (4 à 400 pt) : {' ; '.join(bornees)}."
        if style_inconnu:
            el["description"] += (f" Style de tableau PowerPoint {style_inconnu} non reconnu : ses couleurs et traits ne sont pas "
                                  "repris (mise en forme propre des cellules conservée).")
        self._ajuster_cadre(el)
        return el

    def _style_tableau(self, tableau, theme, n_l: int, n_c: int, spans: dict):
        """P7-20 (D2) : (grille résolue ou None, identifiant du style inconnu ou None). Définition lue dans le fichier
        (ppt/tableStyles.xml), sinon modèle Office de la famille « Style moyen 2 »."""
        noeud = tableau._tbl.tblPr.find("a:tableStyleId", _NS) if tableau._tbl.tblPr is not None else None
        ident = (noeud.text or "").strip().upper() if noeud is not None else ""
        if not ident or ident == SANS_STYLE_TABLEAU:
            return None, None
        if getattr(self, "_definitions_styles", None) is None:
            self._definitions_styles = {}
            for rel in self.pres.part.rels.values():
                if rel.reltype.endswith("/tableStyles"):
                    try:
                        racine = etree.fromstring(rel.target_part.blob)
                    except (etree.XMLSyntaxError, ValueError):
                        continue
                    for s in racine.findall("a:tblStyle", _NS):
                        self._definitions_styles[(s.get("styleId") or "").upper()] = s
        definition = self._definitions_styles.get(ident)
        if definition is None and ident in _STYLE_MOYEN_2:
            definition = etree.fromstring(f'<a:tblStyle xmlns:a="{_A}">'
                                          + _MODELE_STYLE_MOYEN_2.replace("{C}", _STYLE_MOYEN_2[ident]) + "</a:tblStyle>")
        if definition is None:
            return None, ident
        drapeaux = {"firstRow": bool(tableau.first_row), "lastRow": bool(tableau.last_row), "firstCol": bool(tableau.first_col),
                    "lastCol": bool(tableau.last_col), "bandRow": bool(tableau.horz_banding), "bandCol": bool(tableau.vert_banding)}
        return _resoudre_style(definition, theme, drapeaux, n_l, n_c, spans), None

    def _ajuster_cadre(self, el: dict) -> None:
        """P7-20 (D1) : comme PowerPoint, le cadre d'un tableau importé prend la hauteur que demandent ses lignes, marges
        comprises (a:graphicFrame/@cy est souvent plus petit que le tableau affiché) ; jamais réduit. Même calcul que
        l'export (export_tableaux.hauteurs) ; un échec de mesure laisse le cadre tel quel. Contre-audit : la POSITION
        d'origine n'est jamais modifiée ; comme dans PowerPoint, le tableau grandit vers le bas, et un dépassement du bas
        de la diapositive est signalé (aucun objet voisin n'est déplacé)."""
        from . import export_tableaux as X   # import local : export_tableaux n'importe pas la conversion
        lay = el.get("layout") or {}
        try:
            larg = [w / 12700 for w in X.largeurs(el, round(lay["width"] * self.cadre.largeur * 12700))]
            bords = X.bordures(el)
            n_l = len(el["content"]["rows"])
            haut = max([b["b"]["top"]["trait"]["w"] for (i, _), b in bords.items() if i == 0 and b["b"]["top"]["trait"]] + [0])
            bas = max([b["b"]["bottom"]["trait"]["w"] for (i, _), b in bords.items()
                       if i + b["pos"][2] == n_l and b["b"]["bottom"]["trait"]] + [0])
            besoin = X.hauteurs(el, 0.0, larg, seulement_besoin=True) + (haut + bas) / 2
        except (KeyError, TypeError, ValueError, ZeroDivisionError):
            return
        h = math.ceil(besoin / self.cadre.hauteur * 1e4) / 1e4
        if h > lay["height"]:
            lay["height"] = min(2.0, h)   # contrat : hauteur relative de 2 au plus ; x et y inchangés
            if lay["y"] + lay["height"] > 1 + 1e-6:
                el["description"] += (" Comme dans PowerPoint, le tableau agrandi par son texte dépasse le bas de la diapositive "
                                      f"d'environ {round((lay['y'] + lay['height'] - 1) * self.cadre.hauteur, 1)} pt : "
                                      "position d'origine conservée, à ajuster si besoin.")

    def _image(self, forme, boite) -> dict | None:
        try:
            image = forme.image
            extension = {"image/png": "png", "image/jpeg": "jpg", "image/gif": "gif",
                         "image/svg+xml": "svg"}.get(image.content_type)
            rogne = any(abs(getattr(forme, f"crop_{c}", 0) or 0) > 1e-4 for c in ("left", "right", "top", "bottom"))
        except Exception:
            extension, rogne = None, False
        crop = {c: getattr(forme, 'crop_'+c, 0) or 0 for c in ('left','right','top','bottom')}
        crop_ok = all(0 <= v <= 1 for v in crop.values()) and crop['left']+crop['right'] <= .99 and crop['top']+crop['bottom'] <= .99
        if extension is None or rogne and not crop_ok:
            return self._decoupe(forme, boite, "Image recadrée ou d'un format non affichable")
        disposition = self.cadre.disposition(boite, forme.rotation)
        if disposition is None:
            return None
        descr = forme._element.xpath("./p:nvPicPr/p:cNvPr/@descr")
        return self._element("image", forme, disposition,
                             content={"src": projets.sauver_image(self.reglages, image.blob, extension),
                                      "alt": (descr[0] if descr else "") or (forme.name or ""), "fileName": image.filename},
                             style={"objectFit": "fill", **({'crop': crop} if rogne else {})})

    @staticmethod
    def _image_de_remplissage(element, partie):
        """(contenu, extension, recadrée) de l'image d'un remplissage a:blipFill, ou None."""
        remplissage = element.find("a:blipFill", _NS) if element is not None else None
        blip = remplissage.find("a:blip", _NS) if remplissage is not None else None
        if blip is None or not blip.get(_R_EMBED):
            return None
        try:
            image = partie.related_part(blip.get(_R_EMBED))
        except (KeyError, AttributeError):
            return None
        recadre = remplissage.find("a:srcRect", _NS)
        return image.blob, _TYPES_IMAGE.get(image.content_type), recadre is not None and any(recadre.get(k) for k in "ltrb")

    def _fond_image(self, diapo) -> dict | None:
        """Fond de diapositive en image (diapositive, sinon disposition, sinon masque) : élément verrouillé, dessous."""
        for porteur in (diapo, diapo.slide_layout, diapo.slide_layout.slide_master):
            fond = porteur._element.find("p:cSld/p:bg/p:bgPr", _NS)
            if fond is None:
                continue
            lu = self._image_de_remplissage(fond, porteur.part)
            if lu is None or lu[1] is None:
                return None
            el = self._element("image", None, {"x": 0, "y": 0, "width": 1, "height": 1, "rotation": 0},
                               content={"src": projets.sauver_image(self.reglages, lu[0], lu[1]), "alt": "Fond de diapositive", "fileName": None},
                               style={"objectFit": "cover"})
            el.update(name="Fond de diapositive", locked=True)
            el["detection"]["detected"] = False
            return el
        return None

    def _style_trait(self, forme, theme: Theme) -> dict:
        """Couleur, épaisseur, tirets et visibilité du trait d'une ligne ou d'un connecteur (p:cxnSp).

        Mêmes priorités que les formes (TASK 30) : a:ln de spPr d'abord (a:solidFill, a:noFill, dégradé), sinon le
        style du thème visé par p:style/a:lnRef (`Theme.style_herite`). Aucun contour (a:noFill, lnRef idx 0, ou
        aucun style) : trait invisible (strokeOpacity 0) mais conservé et modifiable. Ce qui n'est pas représentable
        est approché et SIGNALÉ dans `note` (description de l'élément), jamais remplacé en silence par dk1.
        """
        ln = forme._element.find("p:spPr/a:ln", _NS)
        try:
            genre = forme.line.fill.type
        except Exception:
            genre = None
        couleur, note, invisible = None, None, False
        try:
            herite = theme.style_herite(forme, "lnRef")   # épaisseur et tirets manquants : ceux du style du thème
        except Exception:
            herite = None
        style = herite[1] if herite else None
        try:
            if genre == MSO_FILL.SOLID:
                couleur = theme.couleur(forme.line.color)
            elif genre == MSO_FILL.BACKGROUND:   # a:noFill explicite
                invisible = True
            elif genre == MSO_FILL.GRADIENT and len(forme.line.fill.gradient_stops):
                couleur = theme.couleur(forme.line.fill.gradient_stops[0].color)   # même règle que Theme.remplissage
                note = "Trait PowerPoint en dégradé : repris avec la première couleur du dégradé."
            elif genre is None:
                if herite is None:   # lnRef idx 0, contour du thème sans trait, ou aucun style : pas de trait
                    invisible = True
                else:
                    couleur = herite[0]
                    if couleur is None:
                        note = "Trait du thème PowerPoint non uni (dégradé ou motif) : couleur non reprise, à vérifier."
            else:
                note = "Trait PowerPoint à motif ou en image : couleur non reprise, à vérifier."
        except Exception:
            note = "Couleur du trait PowerPoint illisible : couleur non reprise, à vérifier."
        largeur = ln.get("w") if ln is not None else None
        if not (largeur or "").isdigit() and style is not None and etree.QName(style).localname == "ln":
            largeur = style.get("w")   # épaisseur du style du thème
        tiret = ln.find("a:prstDash", _NS) if ln is not None else None
        if tiret is None and style is not None:
            tiret = style.find("a:prstDash", _NS)
        if invisible:
            note = "Trait absent dans PowerPoint (aucun contour) : invisible ici aussi, rendez-le visible avec la " \
                   "transparence du contour."
        elif couleur is None and note is None:   # jamais de couleur par défaut sans le dire
            note = "Couleur du trait PowerPoint non lue : couleur du texte du thème par défaut, à vérifier."
        return {"couleur": couleur or theme.couleurs.get("dk1", "#101828"),
                "epaisseur": self.cadre.pt(int(largeur)) if (largeur or "").isdigit() else None,
                "tirets": formes.TIRETS_PPTX.get(tiret.get("val")) if tiret is not None else None,
                "invisible": invisible, "note": note}

    @staticmethod
    def _appliquer_trait(el: dict, trait: dict) -> dict:
        if trait["tirets"]:
            el["style"]["strokeDash"] = trait["tirets"]   # contrat T05.23
        if trait["invisible"]:
            el["style"]["strokeOpacity"] = 0
        if trait["note"]:
            el["description"] = trait["note"]
        return el

    def _trait(self, forme, theme: Theme, repere=((0, 0), (1, 1))) -> dict | None:
        (ox, oy), (ex, ey) = repere   # P9 clôture (D5) : repère d'un groupe pour une ligne technique non associée
        points = self._segment(forme._element)   # P11-24 : flip et rotation OOXML, aussi dans les dispositions
        if points is None:return None
        x1, y1 = (self.cadre.pt(ox + ex * points[0][0]), self.cadre.pt(oy + ey * points[0][1]))
        x2, y2 = (self.cadre.pt(ox + ex * points[1][0]), self.cadre.pt(oy + ey * points[1][1]))
        longueur = math.hypot(x2 - x1, y2 - y1)
        if longueur < 1:
            return None
        trait = self._style_trait(forme, theme)
        epaisseur = max(1.0, trait["epaisseur"] or 1.0)
        hauteur = max(2.0, epaisseur)
        cx, cy = (x1 + x2) / 2, (y1 + y2) / 2
        disposition = self.cadre.disposition((cx - longueur / 2, cy - hauteur / 2, longueur, hauteur),
                                        math.degrees(math.atan2(y2 - y1, x2 - x1)))
        if disposition is None:
            return None
        return self._appliquer_trait(self._element("shape", forme, disposition, content={"shapeType": "line"},
                                                   style={"fill": None, "stroke": trait["couleur"],
                                                          "strokeWidthPt": round(epaisseur, 2)}), trait)

    def _forme(self, forme, boite, theme: Theme, maitre) -> list[dict]:
        sortie = []
        texte = forme.has_text_frame and forme.text_frame.text.strip()
        geometrie, miroir, paths = None, 0.0, None
        if forme.shape_type == MSO_SHAPE_TYPE.AUTO_SHAPE:
            try:
                geometrie = _FORMES.get(forme.auto_shape_type) or formes.GEOMETRIES.get(forme.auto_shape_type)
            except (NotImplementedError, ValueError, AttributeError):
                geometrie = None
            if geometrie in formes.GEOMETRIES.values():   # T05.22 : forme dessinée par l'atelier, miroir compris
                geometrie, miroir = formes.geometrie_retournee(geometrie, *formes.miroirs(forme))
            if geometrie is None:
                return [e for e in [self._decoupe(forme, boite, "Forme")] if e]
        elif forme.shape_type == MSO_SHAPE_TYPE.FREEFORM:
            from .geometries_libres import lire
            paths = lire(forme)
            if paths is None:return [e for e in [self._decoupe(forme, boite, "Forme libre non numerique ou chemin non pris en charge")] if e]
            geometrie = 'freeform'
        disposition = self.cadre.disposition(boite, forme.rotation)
        if disposition is None:
            return []
        image = self._image_de_remplissage(forme._element.find("p:spPr", _NS), forme.part)
        if image is not None:
            # forme remplie d'une image (photo dans un rectangle) : l'image, ou sa découpe si elle est recadrée
            # ou détourée par une forme autre qu'un rectangle
            if image[1] and not image[2] and geometrie in ("rect", None):
                sortie.append(self._element("image", forme, dict(disposition),
                                            content={"src": projets.sauver_image(self.reglages, image[0], image[1]),
                                                     "alt": forme.name or "", "fileName": None},
                                            style={"objectFit": "fill"}))
            else:
                decoupe = self._decoupe(forme, boite, "Image dans une forme")
                if decoupe:
                    sortie.append(decoupe)
            geometrie = None   # le remplissage est porté par l'image
        remplissage = theme.remplissage(forme) if image is None else None
        if geometrie == "freeform" and forme.fill.type not in (None, MSO_FILL.BACKGROUND):
            # Un contour ou la première couleur d'un dégradé ne représente pas le remplissage.
            if forme.fill.type != MSO_FILL.SOLID or remplissage is None:
                el = self._decoupe(forme, boite, "Forme libre au remplissage non pris en charge")
                return [el] if el else []
        tiret, theme_non_lu = None, False
        try:
            # TASK 30 : sans remplissage dans spPr (fill.type None), celui du style de la forme (p:style/a:fillRef) ;
            # a:noFill, dégradé, motif ou remplissage de groupe explicites restent prioritaires
            if image is None and remplissage is None and forme.fill.type is None:
                herite = theme.style_herite(forme, "fillRef")
                if herite:
                    remplissage, theme_non_lu = herite[0], herite[0] is None
            trait = theme.couleur(forme.line.color) if forme.line.fill.type == MSO_FILL.SOLID else None
            epaisseur = self.cadre.pt(forme.line.width) if forme.line.width else 0.75
            if trait is None and forme.line.fill.type is None:   # TASK 30 : contour du thème (a:lnRef) ; a:ln/a:noFill respecté
                herite = theme.style_herite(forme, "lnRef")
                if herite and herite[0] is None:
                    theme_non_lu = True
                elif herite:
                    trait, ln = herite
                    if not forme.line.width and (ln.get("w") or "").isdigit():
                        epaisseur = self.cadre.pt(int(ln.get("w")))
                    propre = forme._element.find("p:spPr/a:ln/a:prstDash", _NS)
                    noeud = propre if propre is not None else ln.find("a:prstDash", _NS)
                    tiret = formes.TIRETS_PPTX.get(noeud.get("val")) if noeud is not None else None
        except Exception:
            trait, epaisseur = None, 0
        if geometrie and theme_non_lu:
            # TASK 30 : dégradé, motif ou image du thème : la découpe du rendu le montre fidèlement (jamais un aplat
            # trompeur, ni une forme qui perdrait ce remplissage)
            return [e for e in [self._decoupe(forme, boite, "Forme")] if e]
        if (geometrie == "freeform" or geometrie in formes.GEOMETRIES.values()) and not (remplissage or trait):
            # T05.22 : remplissage non uni (dégradé, motif, remplissage de groupe) sans contour : l'atelier ne le dessine
            # pas ; la découpe du rendu (comme avant T05.22) le montre fidèlement, texte compris
            return [e for e in [self._decoupe(forme, boite, "Forme")] if e]
        if geometrie and (remplissage or trait):
            style = {"fill": remplissage, "stroke": trait, "strokeWidthPt": round(epaisseur, 2) if trait else 0}
            if tiret:
                style["strokeDash"] = tiret   # contrat T05.23
            if remplissage and Theme.opacite(forme) < 1:
                style["fillOpacity"] = Theme.opacite(forme)   # Trame : remplissage translucide
            sortie.append(self._element("shape", forme, dict(disposition), content={"shapeType": geometrie}, style=style))
            if paths is not None:sortie[-1]['content']['paths'] = paths
            if miroir:   # T05.22 : double miroir = demi-tour de la forme (le texte posé dessus garde son sens)
                sortie[-1]["layout"]["rotation"] = round(((disposition["rotation"] + miroir + 180) % 360) - 180, 2)
            if geometrie in formes.GEOMETRIES.values() and formes.ajustee(forme):
                sortie[-1]["description"] = "Forme PowerPoint aux proportions ajustées : reprise avec les proportions par défaut."
        # P9 clôture (D3-A) : zone de texte VIDE qui porte une bordure (contour natif ou lignes techniques) : gardée
        vide_bordee = not texte and not geometrie and forme.shape_type == MSO_SHAPE_TYPE.TEXT_BOX and (
            self._trait_cadre(forme._element.find("p:spPr/a:ln", _NS)) is not None or self._a_des_lignes(forme._element))
        if texte or vide_bordee:
            style = self._style_texte(forme, theme, maitre, 18)
            if geometrie:
                style["background"] = None   # le fond est porté par la forme dessinée dessous
            elif forme.shape_type == MSO_SHAPE_TYPE.TEXT_BOX:   # P9-03 : contour d'une zone de texte = bordure du cadre
                trait_cadre = self._trait_cadre(forme._element.find("p:spPr/a:ln", _NS))
                if trait_cadre:
                    style["frameBorder"] = dict(trait_cadre, enabled=True, sides=dict.fromkeys(COTES_CADRE, True))
            lignes = _texte(forme, self._numero) if texte else [""]
            zone = dict(disposition)
            quart = _VERTICAL.get(self._corps_texte(forme, "vert"))
            if quart:   # zone haute et étroite au texte vertical : même centre, côtés échangés, pivotée
                x, y, l, h = boite
                zone = self.cadre.disposition((x + l / 2 - h / 2, y + h / 2 - l / 2, h, l), (forme.rotation or 0) + quart) or zone
            paragraphs = self._paragraphes_importes(forme, theme, maitre, style) if texte else poc2.paragraphes(lignes)
            content = {"text": poc2.vers_texte(paragraphs), "paragraphs": paragraphs}
            erreurs = []
            poc2._controler_texte(content, erreurs.append)
            if erreurs:
                # Un format hors contrat (p. ex. retrait négatif) ne doit pas rendre le projet entier illisible.
                content = {"text": "\n".join(lignes), "paragraphs": poc2.paragraphes(lignes)}
            el = self._element("text", forme, zone, style=style,
                               content=content)
            if erreurs:
                el["description"] = "Mise en forme de paragraphe PowerPoint hors des limites TRAME : texte conservé."
            el["detection"]["detected"] = False
            if _numero_seul(forme):
                el["slideNumber"] = True   # T05.28 : numéro tenu à jour par l'atelier (ordre des slides)
            sortie.append(el)
        return sortie

    def _convertir(self, forme, repere, theme: Theme, maitre, sortie: list) -> None:
        avant = len(sortie)
        try:
            self._convertir_forme(forme, repere, theme, maitre, sortie)
        except Exception:
            # une forme que python-pptx lit mal ne doit pas faire échouer tout l'import
            boite = self.cadre.boite(forme, repere) if forme.left is not None else None
            el = self._decoupe(forme, boite, "Objet non lu") if boite else None
            if el:
                sortie.append(el)
        if forme.shape_type != MSO_SHAPE_TYPE.GROUP:
            self._retenir(forme, sortie[avant:])

    # -- T05.22 : connecteurs reliés ----------------------------------------------------------------------
    # Les identifiants PowerPoint (stCxn / endCxn) désignent des formes de la même partie (diapositive, disposition ou
    # masque) : registre par (diapositive, partie). Un connecteur lu avant la forme qu'il relie l'attend.

    def _registre(self, forme) -> tuple[dict, list]:
        if not hasattr(self, "_reliables"):
            self._reliables, self._en_attente = {}, {}
        cle = (self._numero, id(forme.part))
        return self._reliables.setdefault(cle, {}), self._en_attente.setdefault(cle, [])

    def _retenir(self, forme, nouveaux: list) -> None:
        """Objet reliable créé pour cette forme (la forme dessinée, sinon le texte, l'image...) ; connecteurs en attente."""
        cible = next((e for e in nouveaux if e["kind"] == "shape" and e["content"].get("shapeType") not in poc2.FORMES_TRAIT), None) \
            or next((e for e in nouveaux if e["kind"] in ("text", "image", "table", "chart")), None)
        if cible is None:
            return
        reliables, attente = self._registre(forme)
        reliables[str(forme.shape_id)] = cible
        for lien in attente:
            self._relier(*lien, reliables)
        bordures = getattr(self, "_bordures_attente", {}).get((self._numero, id(forme.part), str(forme.shape_id)))
        if bordures:   # P9-03
            self._poser_bordures(cible, bordures)

    # -- P9-03 : bordures du cadre (zones de texte, graphiques) -------------------------------------------------------
    @staticmethod
    def _trait_cadre(ln) -> dict | None:
        """{widthPt, dash, color} d'un a:ln explicite de couleur sRVB (celui qu'écrit l'export), sinon None."""
        if ln is None or ln.find("a:noFill", _NS) is not None:
            return None
        rvb = ln.find("a:solidFill/a:srgbClr", _NS)
        if rvb is None or not re.fullmatch(r"[0-9A-Fa-f]{6}", rvb.get("val") or ""):
            return None
        w = int(ln.get("w")) if (ln.get("w") or "").isdigit() else 12700
        tiret = ln.find("a:prstDash", _NS)
        return {"widthPt": min(6.0, max(0.25, round(w / 12700, 2))), "color": "#" + rvb.get("val").upper(),
                "dash": formes.TIRETS_PPTX.get(tiret.get("val"), "solid") if tiret is not None else "solid"}

    @staticmethod
    def _alpha(couleur) -> float:
        """D7 : opacité d'un nœud couleur DrawingML : a:alpha, puis a:alphaMod (facteur) et a:alphaOff (décalage) ; 1 sans."""
        opacite = 1.0
        for mod in couleur:
            cle = etree.QName(mod).localname
            try:
                val = int(mod.get("val")) / 100000
            except (TypeError, ValueError):
                continue
            if cle == "alpha":
                opacite = val
            elif cle == "alphaMod":
                opacite *= val
            elif cle == "alphaOff":
                opacite += val
        return round(max(0.0, min(1.0, opacite)), 2)

    @staticmethod
    def _aplat(sp, theme: Theme) -> tuple[str, float] | str | None:
        """D7 : remplissage d'un spPr de graphique. (#RRGGBB, opacité) pour un aplat (sRVB, couleur du thème ou système,
        modulations de luminosité et transformations d'alpha comprises, via Theme.couleur_xml) ; None sans remplissage
        (a:noFill ou absent) ; « non-representable » pour un dégradé, un motif ou une image (jamais approché par un aplat)."""
        if sp is None:
            return None
        aplat = sp.find("a:solidFill", _NS)
        if aplat is None:
            return "non-representable" if any(sp.find(f"a:{t}", _NS) is not None for t in ("gradFill", "pattFill", "blipFill")) else None
        hexa = theme.couleur_xml(aplat)
        couleur = next(iter(aplat), None)
        return (hexa, Convertisseur._alpha(couleur)) if hexa and couleur is not None else "non-representable"

    def _zones_graphe(self, el: dict, cs, theme: Theme) -> None:
        """P10-05 / D7 : fond de la Chart Area et de la Plot Area (couleur, opacité explicite — 0 % compris), contour
        uniforme de la Plot Area. Absence de remplissage ≠ opacité 0 %. Remplissage non représentable : signalé, jamais
        approché. Demi-anneau : fond de la Chart Area seulement (style.plotArea non permis)."""
        st = el["style"]
        demi = el["content"].get("chartType") == "doughnut" and (st.get("pie") or {}).get("arc") == "half"
        notes = []
        fond = self._aplat(cs.find("c:spPr", _NS), theme)
        if fond == "non-representable":
            notes.append("fond du graphique (dégradé, motif ou image) non repris")
        elif fond and not st.get("background"):
            st["background"] = fond[0]
            if fond[1] < 1:
                st["backgroundOpacity"] = fond[1]
        sp = cs.find("c:chart/c:plotArea/c:spPr", _NS)
        zone = {}
        aplat = self._aplat(sp, theme)
        if aplat == "non-representable":
            notes.append("fond de la zone de traçage (dégradé, motif ou image) non repris")
        elif aplat:
            zone["background"] = aplat[0]
            if aplat[1] < 1:
                zone["opacity"] = aplat[1]
        trait = self._trait_cadre(sp.find("a:ln", _NS)) if sp is not None else None
        if trait:
            zone["frameBorder"] = dict(trait, enabled=True, sides=dict.fromkeys(COTES_CADRE, True))
        if zone and not demi:
            st["plotArea"] = zone
        elif zone:
            notes.append("zone de traçage d'un demi-anneau : réglages non repris (disposition automatique)")
        if notes:
            el["description"] = (el.get("description") or "") + " Import partiel : " + " ; ".join(notes) + "."

    # D8 : positions natives (c:manualLayout). Reprises si leur conversion est sûre : modes edge (w / h en taille ou en
    # bord), Plot Area intérieure. Une position IDENTIQUE à celle que l'export automatique de TRAME écrit (titre,
    # légende, cercle d'un camembert) reste automatique : TRAME ne la distingue d'un choix que par cette comparaison.
    _TOL = 0.0006

    @staticmethod
    def _manuel(parent, cadre: bool, interieur: bool = False):
        """(x, y[, w, h]) d'un c:layout/c:manualLayout convertible, None sans position, « non-supporte » sinon."""
        ml = parent.find("c:layout/c:manualLayout", _NS) if parent is not None else None
        if ml is None:
            return None
        v = {etree.QName(n).localname: n.get("val") for n in ml}
        if v.get("xMode") != "edge" or v.get("yMode") != "edge":
            return "non-supporte"   # mode factor par défaut : décalage relatif à une position automatique inconnue
        if interieur and v.get("layoutTarget") != "inner":
            return "non-supporte"   # zone extérieure (graduations comprises) : pas la zone intérieure du contrat
        try:
            x, y = float(v["x"]), float(v["y"])
            if not cadre:
                return (x, y)
            w, h = float(v["w"]), float(v["h"])
        except (KeyError, TypeError, ValueError):
            return "non-supporte"
        if v.get("wMode") == "edge":
            w -= x
        if v.get("hMode") == "edge":
            h -= y
        return (x, y, w, h)

    def _positions_graphe(self, el: dict, cs, W: float, H: float) -> None:
        st, contenu = el["style"], el["content"]
        if contenu.get("chartType") == "doughnut" and (st.get("pie") or {}).get("arc") == "half":
            return
        from .export_graphiques import disposition_automatique   # mêmes calculs que l'export (pas de second moteur)
        auto = disposition_automatique(el, W, H)
        chart, notes, dispo = cs.find("c:chart", _NS), [], {}
        cibles = [("plot", chart.find("c:plotArea", _NS), True, True), ("legend", chart.find("c:legend", _NS), True, False),
                  ("title", chart.find("c:title", _NS), False, False)]
        for cle, noeud, cadre, interieur in cibles:
            if noeud is None or (cle == "title" and not (st.get("showTitle") is not False and st.get("title"))) or (cle == "legend" and not st.get("showLegend")):
                continue
            pos = self._manuel(noeud, cadre, interieur)
            if pos is None:
                continue
            if pos == "non-supporte":
                notes.append({"plot": "zone de traçage", "legend": "légende", "title": "titre"}[cle])
                continue
            if cle in auto and all(abs(a - b) <= self._TOL for a, b in zip(pos, auto[cle])):
                continue   # position automatique écrite par l'export TRAME : reste automatique
            val = dict(zip(("x", "y", "w", "h"), (round(c, 5) for c in pos)))
            ok = all(0 <= val[k] <= 1 for k in ("x", "y")) and (not cadre or (0 < val["w"] <= 1 and 0 < val["h"] <= 1
                                                                                and val["x"] + val["w"] <= 1 + 1e-6 and val["y"] + val["h"] <= 1 + 1e-6))
            if ok:
                dispo[cle] = val
            else:
                notes.append({"plot": "zone de traçage", "legend": "légende", "title": "titre"}[cle] + " hors du graphique")
        if dispo:
            st["layout"] = dispo
        if notes:
            el["description"] = (el.get("description") or "") + " Position(s) PowerPoint non reprise(s), disposition automatique : " + ", ".join(notes) + "."

    def _description_graphe(self, el: dict, graphe, W: float, H: float, theme: Theme) -> None:
        """P10-06 D4 : reprend la description écrite par TRAME (zone de texte native c:userShapes portant le marqueur
        « trame:chart-description:v1 »). Les autres zones de texte du graphique (annotations PowerPoint, exports antérieurs au
        marqueur) ne sont JAMAIS reprises : elles sont signalées. Ne touche jamais à element.description comme texte
        d'accessibilité (seules des notes d'import y sont ajoutées, comme pour les positions) : la description visible va dans
        style.description. Récupéré : texte (paragraphes), position/largeur (relSizeAnchor), police, taille, couleur, gras,
        italique, souligné, surlignage, alignement de la 1re exécution. Non récupéré : mise en forme différente par portion
        (la 1re est retenue, signalé), visibilité (une description masquée n'est pas exportée)."""
        from .export_graphiques import MARQUEUR_DESCRIPTION, NS_CDR, RT_FORMES
        ns = {"cdr": NS_CDR, "a": _NS["a"]}
        rels = [r for r in graphe.part.rels.values() if r.reltype == RT_FORMES]
        if not rels:
            return
        try:
            racine = etree.fromstring(rels[0].target_part.blob)
        except Exception:
            el["description"] = (el.get("description") or "") + " Zones de texte du graphique illisibles, non reprises."
            return
        marquees = []
        for a in racine.findall("cdr:relSizeAnchor", ns):
            nv = a.find("cdr:sp/cdr:nvSpPr/cdr:cNvPr", ns)
            if nv is not None and nv.get("descr") == MARQUEUR_DESCRIPTION:
                marquees.append(a)
        autres = len(racine) - min(1, len(marquees))
        notes = []
        if autres:
            notes.append(f"{autres} zone(s) de texte du graphique non reprise(s)")
        if marquees:
            ancre = marquees[0]
            paras = ancre.findall("cdr:sp/cdr:txBody/a:p", ns)
            a_ns = "{" + _NS["a"] + "}"
            lignes = []
            for p in paras:
                morceaux = []
                for t in p:
                    if t.tag == a_ns + "br":
                        morceaux.append("\n")
                    elif t.tag == a_ns + "r":
                        morceaux.append(t.findtext("a:t", default="", namespaces=ns))
                lignes.append("".join(morceaux))
            texte = "\n".join(lignes)
            if not texte.strip():
                pass
            elif len(texte) > 500:
                notes.append("description du graphique > 500 caractères non reprise")
            else:
                self._appliquer_description(el, ancre, paras, texte, ns, W, H, theme, notes)
            if len(marquees) > 1:
                notes.append("plusieurs descriptions TRAME : la première est reprise")
        if notes:
            el["description"] = (el.get("description") or "") + " " + "; ".join(notes) + "."

    @staticmethod
    def _proprietes_texte(rpr, ppr, ns, theme, taille_defaut, couleur_defaut, gras_defaut, police_graphe) -> dict:
        """P10-06 D4/D6 : propriétés d'un texte de composant (a:rPr de la 1re exécution, repli sur a:pPr/a:defRPr pour les attributs
        absents) → style TRAME. Unités : sz en centièmes de point → pt (aucune autre conversion) ; couleurs du thème résolues.
        Les valeurs identiques au défaut du composant ne sont pas écrites ; rien n'est inventé."""
        defr = ppr.find("a:defRPr", ns) if ppr is not None else None
        sources = [n for n in (rpr, defr) if n is not None]
        style = {}

        def attr(nom):
            return next((n.get(nom) for n in sources if n.get(nom) is not None), None)

        def enfant(nom):
            return next((n.find(nom, ns) for n in sources if n.find(nom, ns) is not None), None)

        if attr("sz"):
            taille = round(int(attr("sz")) / 100, 2)
            if abs(taille - taille_defaut) > 0.01:
                style["fontSizePt"] = taille
        gras = attr("b")
        if gras is not None and (gras in ("1", "true")) != gras_defaut:
            style["bold"] = gras in ("1", "true")
        if attr("i") in ("1", "true"):
            style["italic"] = True
        if attr("u") not in (None, "none"):
            style["underline"] = True
        plein = enfant("a:solidFill")
        if plein is not None:
            couleur = theme.couleur_xml(plein)
            if couleur and couleur.lstrip("#").upper() != couleur_defaut:
                style["color"] = "#" + couleur.lstrip("#").upper()
        surl = enfant("a:highlight")
        if surl is not None and theme.couleur_xml(surl):
            style["highlightColor"] = "#" + theme.couleur_xml(surl).lstrip("#").upper()
        lat = enfant("a:latin")
        if lat is not None and lat.get("typeface") and not lat.get("typeface").startswith("+") and lat.get("typeface") != police_graphe:   # D3 : police héritée du graphique (jamais Calibri exclue d'office)
            style["fontFamily"] = lat.get("typeface")
        algn = {"ctr": "center", "r": "right"}.get(ppr.get("algn")) if ppr is not None else None
        if algn:
            style["align"] = algn
        return style

    def _titre_graphe(self, el: dict, cs, theme: Theme) -> None:
        """P10-06 D6 : style du titre (police, taille, couleur, gras, italique, souligné, surlignage, alignement) repris du
        c:title natif — jamais d'invention ; titre sans personnalisation : aucun style ; contenu, description et element.description
        non touchés. Mise en forme par portion : la première exécution (contrat de style global)."""
        st = el["style"]
        titre = cs.find("c:chart/c:title", _NS)
        if titre is None or not st.get("title"):
            return
        p = titre.find("c:tx/c:rich/a:p", _NS)
        if p is None:
            return
        ns = {"a": _NS["a"]}
        rpr = next((r.find("a:rPr", ns) for r in p.findall("a:r", ns) if r.find("a:rPr", ns) is not None), None)
        fs = st.get("fontSizePt") or 11
        style = self._proprietes_texte(rpr, p.find("a:pPr", ns), ns, theme, round(fs * 1.25, 2), "17131F", True, self._police_graphe(cs, st))
        if style:
            st["titleStyle"] = style

    _police_courante = "Calibri"

    @staticmethod
    def _police_generale(graphe, theme: Theme) -> str:
        """P10-07 D3-B : police GÉNÉRALE d'un graphique importé = celle de son c:chartSpace/c:txPr (police de thème « +mn-lt » / « +mj-lt »
        résolue) ; à défaut, la police du thème (héritage existant). Elle est conservée dans style.fontFamily, dont héritent la légende, le
        titre et la description : la police affichée par TRAME est celle affichée par PowerPoint."""
        lat = graphe._chartSpace.find("c:txPr/a:p/a:pPr/a:defRPr/a:latin", _NS)
        nom = lat.get("typeface") if lat is not None else None
        nom = {"+mj-lt": theme.titre, "+mn-lt": theme.corps}.get(nom, nom)
        return nom if nom and not nom.startswith("+") else theme.corps

    @staticmethod
    def _police_graphe(cs, st) -> str:
        """P10-07 D3 : police HÉRITÉE par les textes d'un graphique = celle du c:chartSpace/c:txPr du fichier (ce que PowerPoint applique aux
        composants sans police propre), à défaut style.fontFamily, à défaut Calibri (police par défaut de TRAME). Une police différente
        est une personnalisation explicite — Calibri comprise."""
        lat = cs.find("c:txPr/a:p/a:pPr/a:defRPr/a:latin", _NS)
        if lat is not None and lat.get("typeface") and not lat.get("typeface").startswith("+"):
            return lat.get("typeface")
        return st.get("fontFamily") or "Calibri"

    def _legende_graphe(self, el: dict, cs, theme: Theme) -> None:
        """P10-07 : style du texte de la légende repris de c:legend/c:txPr (taille, gras, italique, souligné, couleur, surlignage, police),
        sans rien inventer : seules les valeurs différentes du rendu TRAME par défaut sont écrites (style.legendStyle) ; pas d'alignement."""
        st = el["style"]
        leg = cs.find("c:chart/c:legend", _NS)
        if leg is None or not st.get("showLegend"):
            return
        ns = {"a": _NS["a"]}
        ppr = leg.find("c:txPr/a:p/a:pPr", _NS)
        if ppr is None:
            return
        fs = st.get("fontSizePt") or 11
        style = self._proprietes_texte(None, ppr, ns, theme, round(fs * 0.9, 2), "45404F", False, self._police_graphe(cs, st))
        style.pop("align", None)
        if style:
            st["legendStyle"] = style

    def _etiquettes_graphe(self, el: dict, graphe, theme: Theme) -> None:
        """P10-08 : étiquettes de données des courbes, colonnes, barres et aires (c:dLbls de chaque série, sinon celles du tracé), comme pour
        les camemberts : contenu, position, taille, couleur, format d'affichage, dernier point seul. style.dataLabels = valeurs communes aux
        séries étiquetées (sinon neutres) ; seriesStyles[k].dataLabels = ce qui diffère pour chaque série (D2). Aucune propriété ajoutée quand aucune étiquette n'est
        affichée (graphiques sans étiquettes inchangés). Les valeurs des séries ne sont jamais lues ni modifiées ici."""
        try:
            trace = graphe.plots[0]
            sers = [s._element for s in trace.series]
            n = len(list(trace.categories))
        except Exception:
            return
        series = el["content"]["series"]
        commun = trace._element.find("c:dLbls", _NS)
        pourcent_axe = (el["style"].get("axisY") or {}).get("format", {}).get("kind") == "percent"
        lus, ecarts = [], []
        for ser, s in zip(sers, series):
            d = ser.find("c:dLbls", _NS)
            valeurs = [ser.findtext(f"c:val/c:numRef/c:numCache/c:pt[@idx='{i}']/c:v", default=None, namespaces=_NS) for i in range(n)]
            dernier = max([i for i, v in enumerate(valeurs) if v not in (None, "")] or [n - 1])
            lu = self._lire_etiquettes(d if d is not None else commun, n, dernier, pourcent_axe, theme, ecarts)
            if lu["color"] and lu["color"].upper() == str(((el["style"].get("seriesStyles") or {}).get(s["seriesKey"]) or {}).get("color") or "").upper():
                lu["color"] = None   # couleur de la série (réglage « Couleur de la série » de TRAME, écrit explicitement à l'export)
            lus.append(lu)
        montres = [x for x in lus if x["show"]]
        if not montres:
            return
        # D2 : réglage général = valeur COMMUNE à toutes les séries étiquetées, sinon la valeur neutre (format de l'axe, couleur de la série,
        # taille automatique…) ; chaque série reçoit en surcharge ce qui diffère : aucune série n'hérite du format ou de la couleur d'une autre
        neutre = {"show": True, "position": "auto", "content": "value", "format": None, "fontSizePt": None, "color": None, "lastPointOnly": False}
        base = {k: montres[0][k] if all(x[k] == montres[0][k] for x in montres) else neutre[k] for k in neutre}
        base["show"] = True
        st = el["style"]
        st["dataLabels"] = dict(base)
        for x, s in zip(lus, series):
            diff = {k: v for k, v in x.items() if v != base[k]} if x["show"] else {"show": False}
            if diff:
                st.setdefault("seriesStyles", {}).setdefault(s["seriesKey"], {})["dataLabels"] = diff
        if ecarts:
            el["description"] = (el.get("description") or "").rstrip(".") + "".join(f" ; {e}" for e in dict.fromkeys(ecarts)) + "."

    @staticmethod
    def _lire_etiquettes(d, n: int, dernier: int, pourcent_axe: bool, theme: Theme, ecarts: list) -> dict:
        x = {"show": False, "position": "auto", "content": "value", "format": None, "fontSizePt": None, "color": None, "lastPointOnly": False}
        if d is None or _drapeau(d, "delete"):
            return x
        val, cat = _drapeau(d, "showVal"), _drapeau(d, "showCatName")
        x["show"] = bool(val or cat)
        if not x["show"]:
            return x
        x["content"] = "category" if cat and not val else "value"
        if val and cat:
            ecarts.append("nom de catégorie non repris dans les étiquettes (valeur affichée)")
        if _drapeau(d, "showSerName"):
            ecarts.append("nom de série non repris dans les étiquettes")
        pos = d.find("c:dLblPos", _NS)
        x["position"] = _POSITION_ETIQUETTE_SERIE.get(pos.get("val") if pos is not None else None, "auto")
        r = d.find("c:txPr/a:p/a:pPr/a:defRPr", _NS)
        if r is not None and (r.get("sz") or "").isdigit():
            x["fontSizePt"] = round(max(TAILLE_POLICE_MIN, min(TAILLE_POLICE_MAX, int(r.get("sz")) / 100)), 1)
        f = r.find("a:solidFill", _NS) if r is not None else None
        if f is not None:
            x["color"] = theme.couleur_xml(f)
        nf = d.find("c:numFmt", _NS)
        if nf is not None and nf.get("sourceLinked") != "1":
            x["format"] = _format_etiquette_lu(nf.get("formatCode", ""), pourcent_axe, ecarts)
        points = [p for p in d.findall("c:dLbl", _NS) if p.find("c:idx", _NS) is not None]
        caches = {int(p.find("c:idx", _NS).get("val", "-1")) for p in points if _drapeau(p, "delete")}
        if caches:
            if set(range(n)) - caches == {dernier}:
                x["lastPointOnly"] = True
            else:
                ecarts.append("étiquettes masquées sur certains points non reprises (étiquettes affichées partout)")
        if any(not _drapeau(p, "delete") for p in points):
            ecarts.append("réglages d'étiquettes propres à certains points non repris")
        return x

    def _appliquer_description(self, el, ancre, paras, texte, ns, W, H, theme, notes) -> None:
        from .export_graphiques import reserver_textes
        st = el["style"]
        fs = st.get("fontSizePt") or 11
        desc = {"show": True, "text": texte}
        rprs = [r.find("a:rPr", ns) for p in paras for r in p.findall("a:r", ns)]
        rprs = [r for r in rprs if r is not None]
        if len({etree.tostring(r) for r in rprs}) > 1:
            notes.append("mise en forme différente par portion de la description : celle du début est reprise")
        style = self._proprietes_texte(rprs[0] if rprs else None, paras[0].find("a:pPr", ns) if paras else None, ns, theme,
                                       round(fs * 0.9, 2), "45404F", False, self._police_courante)
        if style:
            desc["style"] = style

        def lire(n):
            return float(n.findtext("cdr:x", namespaces=ns)), float(n.findtext("cdr:y", namespaces=ns))

        (x0, y0), (x1, y1) = lire(ancre.find("cdr:from", ns)), lire(ancre.find("cdr:to", ns))
        if not (0 <= x0 < x1 <= 1.000001 and 0 <= y0 < y1 <= 1.000001):
            notes.append("position de la description hors du graphique : disposition automatique")
        else:
            rect = (x0 * W, y0 * H, (x1 - x0) * W, (y1 - y0) * H)
            pad = max(4, fs * 0.5)
            trouve = None
            for pos in ("top", "bottom", "left", "right"):
                essai = dict(st, description=dict(desc, position=pos))
                tx = reserver_textes(essai, W, H, {"top": pad, "bottom": H - pad, "left": pad, "right": W - pad}, fs)
                if "description" in tx and all(abs(a - b) <= max(1.5, 0.01 * max(W, H)) for a, b in zip(tx["description"]["rect"], rect)):
                    trouve = pos
                    break
            if trouve:
                if trouve != "top":
                    desc["position"] = trouve
            else:
                lay = dict(st.get("layout") or {})
                lay["description"] = {"x": round(x0, 5), "y": round(y0, 5), "w": round(x1 - x0, 5), "h": round(y1 - y0, 5)}
                st["layout"] = lay
        st["description"] = desc

    @staticmethod
    def _cadre_complet(el: dict, trait: dict | None) -> None:
        if trait:
            el["style"]["frameBorder"] = dict(trait, enabled=True, sides=dict.fromkeys(COTES_CADRE, True))

    @staticmethod
    def _est_cadre(n) -> bool:
        """Zone de texte (txBox) ou graphique : seuls objets porteurs d'une bordure de cadre."""
        nom = etree.QName(n).localname
        if nom == "sp":
            c = n.find("p:nvSpPr/p:cNvSpPr", _NS)
            return c is not None and c.get("txBox") in ("1", "true")
        return nom == "graphicFrame" and n.find(".//c:chart", _NS) is not None

    TOLERANCE_LIGNE = 6350   # 0,5 pt (EMU) : écart admis entre une ligne technique et le côté qu'elle matérialise

    @staticmethod
    def _xfrm(n):
        x = n.find("p:spPr/a:xfrm", _NS)
        return x if x is not None else n.find("p:xfrm", _NS)

    @staticmethod
    def _tourne(p, c, deg):
        a = math.radians(deg)
        dx, dy = p[0] - c[0], p[1] - c[1]
        return (c[0] + dx * math.cos(a) - dy * math.sin(a), c[1] + dx * math.sin(a) + dy * math.cos(a))

    @classmethod
    def _segment(cls, ligne):
        """Extrémités (EMU, repère du conteneur) d'une ligne : décalage, taille, retournements, rotation."""
        x = cls._xfrm(ligne)
        off, ext = (x.find("a:off", _NS), x.find("a:ext", _NS)) if x is not None else (None, None)
        if off is None or ext is None:
            return None
        ox, oy, cx, cy = int(off.get("x")), int(off.get("y")), int(ext.get("cx")), int(ext.get("cy"))
        fh, fv = x.get("flipH") in ("1", "true"), x.get("flipV") in ("1", "true")
        p1, p2 = (ox + (cx if fh else 0), oy + (cy if fv else 0)), (ox + (0 if fh else cx), oy + (0 if fv else cy))
        rot = int(x.get("rot") or 0) / 60000
        c = (ox + cx / 2, oy + cy / 2)
        return (cls._tourne(p1, c, rot), cls._tourne(p2, c, rot)) if rot else (p1, p2)

    @classmethod
    def _sur_cote(cls, objet, cote: str, seg) -> bool:
        """La ligne `seg` coïncide (aux deux extrémités) avec le côté `cote` du cadre de `objet`, rotation comprise."""
        x = cls._xfrm(objet)
        off, ext = (x.find("a:off", _NS), x.find("a:ext", _NS)) if x is not None else (None, None)
        if off is None or ext is None:
            return False
        ox, oy, cx, cy = int(off.get("x")), int(off.get("y")), int(ext.get("cx")), int(ext.get("cy"))
        bords = {"top": ((ox, oy), (ox + cx, oy)), "right": ((ox + cx, oy), (ox + cx, oy + cy)),
                 "bottom": ((ox, oy + cy), (ox + cx, oy + cy)), "left": ((ox, oy), (ox, oy + cy))}
        rot = int(x.get("rot") or 0) / 60000
        c = (ox + cx / 2, oy + cy / 2)
        a, b = (cls._tourne(q, c, rot) for q in bords[cote])
        proche = lambda u, v: abs(u[0] - v[0]) <= cls.TOLERANCE_LIGNE and abs(u[1] - v[1]) <= cls.TOLERANCE_LIGNE
        return (proche(seg[0], a) and proche(seg[1], b)) or (proche(seg[0], b) and proche(seg[1], a))

    @classmethod
    def _cible_ligne(cls, ligne, ref: str, cote: str) -> str | None:
        """P9 clôture (D3-B, D5) : identifiant de l'objet d'une ligne technique, sans se fier à la seule marque (une copie
        faite dans PowerPoint recopie la marque de l'original). Candidats : zones de texte et graphiques du MÊME conteneur
        (diapositive ou groupe, mêmes coordonnées) dont le côté `cote` coïncide géométriquement avec la ligne.
        - un seul candidat : lui ;
        - plusieurs (objets superposés au même cadre) : celui qui précède la ligne le plus près (ordre écrit par
          l'export, conservé par une copie), sinon celui que désigne la marque ;
        - aucun, ou ambiguïté non levée : None — la ligne reste un trait natif indépendant (jamais attribuée au hasard)."""
        parent, seg = ligne.getparent(), cls._segment(ligne)
        if parent is None or seg is None or cote not in COTES_CADRE:
            return None
        concordants = [n for n in parent if cls._est_cadre(n) and cls._sur_cote(n, cote, seg)]
        ident = lambda n: n.find("*/p:cNvPr", _NS).get("id")
        if len(concordants) == 1:
            return ident(concordants[0])
        n = ligne.getprevious()
        while n is not None:
            if any(n is c for c in concordants):
                return ident(n)
            n = n.getprevious()
        return next((ident(c) for c in concordants if ident(c) == ref), None)

    @classmethod
    def _a_des_lignes(cls, objet) -> bool:
        """Une ligne technique du même conteneur est associée à cet objet (D3-A : zone de texte vide bordée)."""
        nv, parent = objet.find("*/p:cNvPr", _NS), objet.getparent()
        if nv is None or parent is None:
            return False
        for n in parent:
            d = n.find("*/p:cNvPr", _NS)
            marque = d.get("descr") if d is not None else None
            cote, _, ref = (marque or "")[len(MARQUE_BORDURE):].partition(":")
            if marque and marque.startswith(MARQUE_BORDURE) and cls._cible_ligne(n, ref, cote) == nv.get("id"):
                return True
        return False

    def _ligne_bordure(self, forme, marque: str) -> bool:
        """Ligne technique d'un côté : rendue au cadre de son objet (lu avant ou après elle), jamais un objet de plus.
        Faux si la marque est illisible ou si aucun objet ne lui correspond : la ligne est alors importée comme un
        trait ordinaire (jamais supprimée en silence)."""
        cote, _, ref = marque[len(MARQUE_BORDURE):].partition(":")
        trait = self._trait_cadre(forme._element.find("p:spPr/a:ln", _NS))
        cible = self._cible_ligne(forme._element, ref, cote)
        if cote not in COTES_CADRE or not trait or not cible:
            return False
        reliables, _ = self._registre(forme)
        attente = self.__dict__.setdefault("_bordures_attente", {}).setdefault((self._numero, id(forme.part), cible), [])
        attente.append((cote, trait))
        if cible in reliables:
            self._poser_bordures(reliables[cible], attente)
        return True

    @staticmethod
    def _poser_bordures(el: dict, attente: list) -> None:
        if el.get("kind") not in ("text", "chart"):
            attente.clear()
            return
        while attente:
            cote, trait = attente.pop(0)
            fb = el["style"].get("frameBorder") or dict(trait, enabled=True, sides=dict.fromkeys(COTES_CADRE, False))
            fb["sides"][cote] = True
            el["style"]["frameBorder"] = fb

    def _relier(self, el: dict, info: dict, points: list, reliables: dict) -> None:
        for bout, ident in (("start", info["debut"]), ("end", info["fin"])):
            if ident in reliables and el["content"]["connector"][bout]["elementId"] is None:
                formes.attacher(el, bout, reliables[ident], points, self.cadre.largeur, self.cadre.hauteur)

    def _connecteur(self, forme, theme: Theme) -> dict | None:
        """Connecteur PowerPoint relié, coudé, courbe ou fléché : connecteur de l'atelier (extrémités attachées quand
        elles tombent sur un site). Un trait droit libre sans pointe reste une ligne (None : _trait, comme avant)."""
        info = formes.lire_connecteur(forme)
        if not (info["debut"] or info["fin"] or info["route"] != "straight" or info["fleche_debut"] or info["fleche_fin"]):
            return None
        points = self._segment(forme._element)
        if points is None:return None
        p1, p2 = [(self.cadre.pt(x), self.cadre.pt(y)) for x,y in points]
        if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) < 1:
            return None
        trait = self._style_trait(forme, theme)
        epaisseur = max(0.25, trait["epaisseur"] or 1.0)
        info["tirets"] = trait["tirets"]   # tirets de spPr, sinon du style du thème
        nom = " ".join((forme.name or "").split())[:120] or None
        el = self._appliquer_trait(formes.connecteur(nom, info, p1, p2, trait["couleur"], epaisseur,
                                                     self.cadre.largeur, self.cadre.hauteur), trait)
        reliables, attente = self._registre(forme)
        lien = (el, info, [p1, p2])
        attente.append(lien)
        self._relier(*lien, reliables)
        return el

    def _convertir_forme(self, forme, repere, theme: Theme, maitre, sortie: list) -> None:
        if forme.shape_type == MSO_SHAPE_TYPE.GROUP:
            for enfant in forme.shapes:
                self._convertir(enfant, _repere_groupe(forme, repere), theme, maitre, sortie)
            return
        nv = forme._element.find(".//p:cNvPr", _NS)
        if nv is not None and (nv.get("descr") or "").startswith(MARQUE_BORDURE):   # P9-03 : ligne technique
            if self._ligne_bordure(forme, nv.get("descr")):
                return
            if repere != ((0, 0), (1, 1)):   # D5 : non associée, dans un groupe : trait natif indépendant (jamais une image)
                el = self._trait(forme, theme, repere)
                if el:
                    sortie.append(el)
                return
        trait = forme._element.tag.endswith("}cxnSp")
        if trait and repere == ((0, 0), (1, 1)):
            el = self._connecteur(forme, theme) or self._trait(forme, theme)   # T05.22
            if el:
                sortie.append(el)
            return
        boite = self.cadre.boite(forme, repere)
        if boite is None:
            return
        if trait:   # trait dans un groupe : ses extrémités ne sont pas ramenées au repère du groupe
            el = self._decoupe(forme, boite, "Trait")
        elif getattr(forme, "has_chart", False) and forme.has_chart:
            el = self._graphe(forme, boite, theme)
            if el and el.get("kind") == "chart":   # P9-03 : contour de la zone du graphique
                self._cadre_complet(el, self._trait_cadre(forme.chart._chartSpace.find("c:spPr/a:ln", _NS)))
                self._zones_graphe(el, forme.chart._chartSpace, theme)   # P10-05 / D7 : fonds, opacités, contour de la Plot Area
                self._legende_graphe(el, forme.chart._chartSpace, theme)   # P10-07 (avant D8 : la position automatique de la légende dépend de sa police)
                if el["content"].get("series") and el["content"].get("chartType") in ("line", "column", "bar", "area"):
                    self._etiquettes_graphe(el, forme.chart, theme)   # P10-08 : étiquettes des séries (camemberts : _camembert)
                self._positions_graphe(el, forme.chart._chartSpace, forme.width / 12700, forme.height / 12700)   # D8
                self._police_courante = self._police_graphe(forme.chart._chartSpace, el["style"])   # D3
                self._description_graphe(el, forme.chart, forme.width / 12700, forme.height / 12700, theme)   # P10-06 D4
                self._titre_graphe(el, forme.chart._chartSpace, theme)   # P10-06 D6
        elif getattr(forme, "has_table", False) and forme.has_table:
            el = self._tableau(forme, boite, theme)
        elif forme.shape_type == MSO_SHAPE_TYPE.PICTURE or (forme.is_placeholder and hasattr(forme, "image")):
            el = self._image(forme, boite)
        elif forme.shape_type in (MSO_SHAPE_TYPE.AUTO_SHAPE, MSO_SHAPE_TYPE.TEXT_BOX, MSO_SHAPE_TYPE.PLACEHOLDER,
                                  MSO_SHAPE_TYPE.FREEFORM):
            sortie.extend(self._forme(forme, boite, theme, maitre))
            return
        else:   # objets incorporés, SmartArt, médias, encre...
            el = self._decoupe(forme, boite, "Objet incorporé")
        if el:
            sortie.append(el)

    @staticmethod
    def _notes(diapo) -> str | None:
        """Notes de l'orateur de la diapositive en texte brut (projets.normaliser_notes), None si aucune."""
        try:
            if not diapo.has_notes_slide:
                return None
            cadre = diapo.notes_slide.notes_text_frame
            return projets.normaliser_notes(cadre.text) if cadre is not None else None
        except Exception:   # partie notes illisible : la diapositive est importée sans ses notes
            return None

    def _fond(self, diapo, theme: Theme) -> str:
        return self._fond_porteurs((diapo, diapo.slide_layout, diapo.slide_layout.slide_master), theme)

    def _fond_porteurs(self, porteurs, theme: Theme) -> str:
        for porteur in porteurs:
            try:
                if porteur._element.find("p:cSld/p:bg", _NS) is None:
                    continue
                fill = porteur.background.fill
                if fill.type == MSO_FILL.SOLID:
                    return theme.couleur(fill.fore_color) or "#FFFFFF"
                return "#FFFFFF"
            except Exception:
                continue
        return theme.couleurs.get("lt1", "#FFFFFF")

    # -- structure (contrat v1.4, T05.28) --------------------------------------------------

    @staticmethod
    def _copie_decor(decor: list[dict]) -> list[dict]:
        """Décor à nouvelles identités (élément et liaisons), contenu identique."""
        copies = []
        for el in decor:
            el = {**copy.deepcopy(el), "elementId": projets.nouvel_id("el")}
            correspondance = {}
            for b in el.get("bindings", []):
                correspondance[b["bindingId"]] = b["bindingId"] = projets.nouvel_id("bnd")
            projets._renouveler(el.get("content"), correspondance)
            copies.append(el)
        return copies

    def _emplacements(self, gabarit, theme: Theme, maitre) -> list[dict]:
        """Espaces réservés d'une disposition PowerPoint : position, style de texte prévu et consigne."""
        sortie, vues = [], set()
        for forme in gabarit.placeholders:
            try:
                place = self._emplacement(forme, theme, maitre)
            except Exception:   # espace réservé que python-pptx lit mal : ignoré, l'import continue
                continue
            if place is None or place["placeholderKey"] in vues:
                continue
            vues.add(place["placeholderKey"])
            sortie.append(place)
        return sortie

    def _emplacement(self, forme, theme: Theme, maitre) -> dict | None:
        """Un espace réservé de disposition, ou None s'il n'a pas de position utilisable."""
        cle = _cle_emplacement(forme)
        boite = self.cadre.boite(forme, ((0, 0), (1, 1))) if cle else None
        disposition = self.cadre.disposition(boite, forme.rotation or 0) if boite else None
        if disposition is None or len(cle) > 40:
            return None
        nature = cle.split("-")[0]
        style = {}
        if nature not in ("picture", "chart", "table", "media") and forme.has_text_frame:
            complet = self._style_texte(forme, theme, maitre, 18)
            style = {k: complet[k] for k in _STYLE_EMPLACEMENT if k in complet}
            if not poc2._police(style.get("fontFamily")):
                style.pop("fontFamily", None)   # police au nom hors contrat : celle de la zone s'applique
            if not poc2.couleur_valide(style.get("background")):
                style.pop("background", None)
        consigne = "\n".join(_texte(forme, self._numero)) if forme.has_text_frame else ""
        return {"placeholderKey": cle, "kind": "text" if nature in _EMPLACEMENTS_TEXTE else "object",
                "layout": disposition, "style": style, "prompt": consigne.replace("\r", "")[:500]}

    def _disposition(self, diapo, gabarit, maitre, theme: Theme, decor: list[dict]) -> dict:
        """Disposition v1.4 de la diapositive (créée à sa première utilisation) : nom, fond, espaces réservés, décor.

        Une diapositive qui masque les graphismes du masque (`showMasterSp="0"`) utilise une variante distincte, sans
        décor : réinitialiser ou réappliquer la disposition ne lui ajoute donc jamais un décor qu'elle n'avait pas."""
        avec_masque = diapo._element.get("showMasterSp") != "0"
        cle = (str(gabarit.part.partname), avec_masque)
        if cle not in self.dispositions:
            nom = _nom_structure(gabarit.name, "Disposition")
            if not avec_masque:
                nom = _nom_structure(f"{nom[:100]} (sans décor)", "Disposition")
            self.dispositions[cle] = {
                "layoutId": projets.nouvel_id("lay"), "name": nom, "origin": "pptx",
                "background": self._fond_porteurs((gabarit, maitre), theme),
                "placeholders": self._emplacements(gabarit, theme, maitre), "decor": self._copie_decor(decor)}
        return self.dispositions[cle]

    def _sections(self, identifiants: dict) -> list[dict]:
        """Sections PowerPoint (extension p14:sectionLst) ; une section sans diapositive est ignorée et signalée."""
        sections = []
        for section in self.pres.part._element.iter(_P14 + "section"):
            membres = [identifiants[s.get("id")] for s in section.iter(_P14 + "sldId") if s.get("id") in identifiants]
            nom = _nom_structure(section.get("name"), "Section sans titre")
            if not membres:
                self.sections_ignorees.append(nom)
                continue
            sections.append({"sectionId": projets.nouvel_id("sec"), "name": nom, "startSlideId": membres[0]})
        return sections

    def projet(self, nom: str, nom_fichier: str) -> dict:
        from PIL import Image

        diapositives = []
        rang_visible = 0
        for numero, diapo in enumerate(self.pres.slides, start=1):
            self._numero = numero
            masquee = diapo._element.get("show") == "0"
            # T05.28 : la diapositive masquée est reprise ENTIÈREMENT ; son rendu vient de la copie où elle est affichée
            if not masquee:
                rang_visible += 1
            rang = numero if self.numerotation == "toutes" else (None if masquee else rang_visible)
            self._rendu = None
            if self.rendus is not None and rang is not None and (self.rendus / f"{rang:03d}.png").exists():
                self._rendu = Image.open(self.rendus / f"{rang:03d}.png").convert("RGB")
            perdus_avant = self.perdus
            gabarit = diapo.slide_layout
            maitre = gabarit.slide_master
            theme = Theme(maitre)
            decor: list[dict] = [e for e in [self._fond_image(diapo)] if e]
            # le décor du masque et de la disposition passe dessous, verrouillé et marqué « decor »
            couches = []
            if diapo._element.get("showMasterSp") != "0" and gabarit._element.get("showMasterSp") != "0":
                couches.append(maitre.shapes)
            if diapo._element.get("showMasterSp") != "0":
                couches.append(gabarit.shapes)
            for formes in couches:
                couche: list[dict] = []
                for forme in formes:
                    if not forme.is_placeholder:
                        self._convertir(forme, ((0, 0), (1, 1)), theme, maitre, couche)
                for el in couche:
                    el.update(locked=True, name=f"Masque — {el['name'] or el['kind']}"[:120])
                    el["detection"]["detected"] = False
                decor.extend(couche)
            for el in decor:
                el["decor"] = True
            disposition = self._disposition(diapo, gabarit, maitre, theme, decor)
            places = {p["placeholderKey"].split("-")[-1]: p for p in disposition["placeholders"]}
            elements = list(decor)
            prises = set()
            self._comments_active = True
            for forme in diapo.shapes:
                avant = len(elements)
                self._convertir(forme, ((0, 0), (1, 1)), theme, maitre, elements)
                if not forme.is_placeholder or len(elements) == avant:
                    continue
                # espace réservé de la diapositive : rattaché à celui de la disposition de même index
                try:
                    place = places.get(str(int(forme.placeholder_format.idx)))
                except (AttributeError, ValueError, TypeError):
                    place = None
                nouveaux = elements[avant:]
                cible = next((e for e in nouveaux if e["kind"] == "text"), None) if len(nouveaux) > 1 else nouveaux[0]
                if place and cible and place["placeholderKey"] not in prises and (place["kind"] == "object" or cible["kind"] == "text"):
                    cible["placeholderKey"] = place["placeholderKey"]
                    prises.add(place["placeholderKey"])
            self._comments_active = False
            titre = diapo.shapes.title.text_frame.text.strip() if diapo.shapes.title is not None else ""
            sortie = {"slideId": projets.nouvel_id("sld"), "name": " ".join(titre.split())[:120] or None,
                      "background": self._fond(diapo, theme), "layoutId": disposition["layoutId"], "elements": elements}
            notes = self._notes(diapo)   # notes de l'orateur
            if notes:
                sortie["notes"] = notes
            if masquee:
                sortie["hidden"] = True
                if self._rendu is None and self.perdus > perdus_avant:
                    self.masquees_sans_rendu.append(numero)
            if self.perdus > perdus_avant:
                self.perdus_par_diapositive[str(numero)] = self.perdus - perdus_avant
            diapositives.append(sortie)
        projet = {"schemaVersion": projets.SCHEMA, "projectId": projets.nouvel_id("prj"), "name": nom[:120],
                  "isMock": False, "sourceKind": "import", "importedFileName": nom_fichier, "slideSize": self.cadre.taille(),
                  "slides": diapositives or [projets.diapo_vierge()]}
        if diapositives:
            projet["layouts"] = list(self.dispositions.values())
            ids = {s.get("id"): d["slideId"] for s, d in zip(self.pres.slides._sldIdLst, diapositives)}
            sections = self._sections(ids)
            if sections:
                ordre = {d["slideId"]: i for i, d in enumerate(diapositives)}
                sections.sort(key=lambda s: ordre[s["startSlideId"]])
                if ordre[sections[0]["startSlideId"]] != 0:   # règle v1.4 : aucune slide hors section
                    sections.insert(0, {"sectionId": projets.nouvel_id("sec"), "name": "Section par défaut",
                                        "startSlideId": diapositives[0]["slideId"]})
                projet["sections"] = sections
        return projet


def convertir(reglages: Settings, chemin: Path, rendus: Path | None, nom_fichier: str,
              numerotation: str = "toutes") -> tuple[dict, dict]:
    """Projet reconstruit depuis le .pptx, et un bilan (objets repris en image, objets perdus, structure)."""
    conv = Convertisseur(reglages, chemin, rendus, numerotation)
    projet = conv.projet(Path(nom_fichier).stem or "Présentation importée", nom_fichier)
    from . import commentaires_pptx
    try:comment_entries=commentaires_pptx.lire(chemin,projet,conv.comment_elements)
    except commentaires_pptx.CommentaireInvalide as exc:raise ErreurLecture(str(exc)) from exc
    return projet, {"en_image": conv.en_image, "perdus": conv.perdus, "perdus_par_diapositive": conv.perdus_par_diapositive,
                    "masquees": sum(1 for d in projet["slides"] if d.get("hidden")), "masquees_sans_rendu": conv.masquees_sans_rendu,
                    "sections": len(projet.get("sections", [])), "sections_ignorees": conv.sections_ignorees,
                    "dispositions": len(projet.get("layouts", [])), "commentaires":len(comment_entries), '_commentaires':comment_entries}
