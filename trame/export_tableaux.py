"""Export PowerPoint (P6-25) : tableau TRAME → VRAI tableau PowerPoint (a:tbl), cellules modifiables.

Port de table-render.js : largeurs (widthRatio, colonnes automatiques à parts égales), hauteurs (rowLayout :
police × 1,2 + filet 0,75 + marges, lignes fixes, partage de l'espace libre, marges compactées), priorité
cellule > ligne > colonne > tableau, bordures du tableau et par côté avec résolution des arêtes communes, fusions,
valeurs formatées par le formateur serveur (parité E1), « Non renseigné » en italique gris. Aucun style de tableau
PowerPoint hérité : tout est écrit explicitement. Jamais d'image.
"""
from __future__ import annotations

import functools
import math
import os
import re

from lxml import etree
from pptx.oxml.ns import qn
from pptx.util import Emu

from . import export_formats as F
from . import mise_en_forme_conditionnelle as MFC
from .export_plan import Plan, emu

SANS_STYLE = "{2D5ABB26-0587-4C30-8999-92F81FD0307C}"   # « Aucun style, aucune grille » : rien d'imposé par PowerPoint
LIGNE, FILET, MARGE = 1.2, 0.75, 4.0                      # table-render.js › LINE, RULE_PT, PAD_PT
MARGE_X = 7.2                                              # table-render.js › PAD_X_PT (P11-07 : marge gauche/droite par défaut, 0,1 po comme PowerPoint)
POLICE, COULEUR, BORDURE, GRIS = "Calibri", "#101828", "#DFE4EA", "#837E8C"
ALIGN = {"left": "l", "center": "ctr", "right": "r"}
ANCRE = {"top": "t", "middle": "ctr", "bottom": "b"}
TIRETS = {"dashed": "dash", "dotted": "sysDot", "solid": "solid"}
COTES = ("top", "right", "bottom", "left")
CTRL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")
FACE = {"top": "bottom", "bottom": "top", "left": "right", "right": "left"}


def _obj(v):
    return v if isinstance(v, dict) else {}


def _premier(*valeurs):
    return next((v for v in valeurs if v is not None), None)


def fusions(contenu: dict):
    """table-render.js › mergeMap : origines (i, j) → (rowSpan, colSpan) et cellules couvertes."""
    li = {r["rowKey"]: i for i, r in enumerate(contenu["rows"])}
    co = {c["columnKey"]: i for i, c in enumerate(contenu["columns"])}
    origines, couvertes = {}, set()
    for m in contenu.get("merges") or []:
        r0, c0 = li.get(m.get("rowKey")), co.get(m.get("columnKey"))
        if r0 is None or c0 is None:
            continue
        rs, cs = max(1, int(m.get("rowSpan") or 1)), max(1, int(m.get("colSpan") or 1))
        if r0 + rs > len(contenu["rows"]) or c0 + cs > len(contenu["columns"]):
            continue
        for r in range(r0, r0 + rs):
            for c in range(c0, c0 + cs):
                if (r, c) != (r0, c0):
                    couvertes.add((r, c))
        origines[(r0, c0)] = (rs, cs)
    return origines, couvertes


# P7-20 (comportement natif PowerPoint) : mesure du texte avec les vraies métriques de la police, comme le navigateur
# (table-render.js › wrappedLines) et PowerPoint : coupure aux espaces, mot trop long coupé, sauts de ligne saisis gardés.
_FICHIERS_POLICES = {   # (normal, gras, italique, gras italique) — polices proposées par le ruban TRAME
    "calibri": ("calibri.ttf", "calibrib.ttf", "calibrii.ttf", "calibriz.ttf"),
    "arial": ("arial.ttf", "arialbd.ttf", "ariali.ttf", "arialbi.ttf"),
    "segoe ui": ("segoeui.ttf", "segoeuib.ttf", "segoeuii.ttf", "segoeuiz.ttf"),
    "cambria": ("cambria.ttc", "cambriab.ttf", "cambriai.ttf", "cambriaz.ttf"),
    "georgia": ("georgia.ttf", "georgiab.ttf", "georgiai.ttf", "georgiaz.ttf"),
    "times new roman": ("times.ttf", "timesbd.ttf", "timesi.ttf", "timesbi.ttf"),
    "verdana": ("verdana.ttf", "verdanab.ttf", "verdanai.ttf", "verdanaz.ttf"),
}
_DOSSIERS_POLICES = [os.path.join(os.environ.get("WINDIR", "C:/Windows"), "Fonts"), "/usr/share/fonts/truetype/msttcorefonts"]


@functools.lru_cache(maxsize=32)
def _police(nom: str, gras: bool, italique: bool):
    """Police Pillow à 100 px (1 px = 1/100 em) ; None si le fichier est introuvable (repli heuristique)."""
    fichiers = _FICHIERS_POLICES.get((nom or "").strip().lower())
    if not fichiers:
        return None
    nom_fichier = fichiers[(1 if gras else 0) + (2 if italique else 0)]
    for dossier in _DOSSIERS_POLICES:
        chemin = os.path.join(dossier, nom_fichier)
        if os.path.isfile(chemin):
            try:
                from PIL import ImageFont
                return ImageFont.truetype(chemin, 100)
            except Exception:   # police illisible : repli heuristique, jamais d'échec d'export
                return None
    return None


def nombre_lignes(texte: str, taille: float, dispo: float, police=None, gras=False, italique=False) -> int:
    """Lignes occupées par le texte dans une largeur disponible (pt), marge prudente d'1 pt comme le navigateur."""
    f = _police(police or POLICE, bool(gras), bool(italique))
    mesure = (lambda t: f.getlength(t) * taille / 100) if f else (lambda t: len(t) * taille * 0.54)
    dispo = max(1.0, dispo - 1)
    n = 0
    for ligne in lignes_renvoyees(texte):
        n += 1
        x = 0.0
        for mot in re.findall(r"\S+|\s+", ligne):
            w = mesure(mot)
            if mot.isspace() or x + w <= dispo:   # les espaces en fin de ligne « débordent » sans renvoyer
                x += w
                continue
            if x > 0:
                n += 1
                x = 0.0
            while w > dispo:                      # mot plus large que la cellule : coupé (overflow-wrap anywhere)
                k = 1
                while k < len(mot) and mesure(mot[:k + 1]) <= dispo:
                    k += 1
                mot = mot[k:]
                w = mesure(mot)
                n += 1
            x = w
    return max(1, n)


def glyphe_max(texte: str, taille: float, police=None, gras=False, italique=False) -> float:
    """P8-10 (D1, contre-audit), table-render.js › widestGlyphPt : largeur (pt) du caractère visible le plus large (0 : aucun).
    Le renvoi coupe entre deux caractères, jamais dans un caractère : une cellule plus étroite ne peut pas afficher son texte."""
    car = set(re.sub(r"\s+", "", texte or ""))
    if not car:
        return 0.0
    f = _police(police or POLICE, bool(gras), bool(italique))
    return max((f.getlength(c) / 100 if f else 0.54) for c in car) * taille


def lignes_renvoyees(texte: str) -> list[str]:
    """P7-20 : texte d'une cellule renvoyée à la ligne (CSS pre-wrap) ; sauts de ligne saisis gardés, contrôles retirés."""
    return CTRL.sub(" ", texte).replace("\r\n", "\n").replace("\r", "\n").split("\n")


def decimales_auto(v: float) -> int:
    """P7-20 (D3, contre-audit), table-render.js › autoDecimals : décimales INDÉPENDANTES de la grandeur du nombre. Écriture
    la plus courte de la valeur machine (repr) affichée en entier jusqu'à 6 décimales (contrat) ; au-delà, arrondi à
    6 décimales sans zéros finaux (aucun bruit binaire). La valeur n'est jamais modifiée."""
    m = re.fullmatch(r"-?\d+(?:\.(\d+))?(?:e([+-]\d+))?", repr(float(v)))
    if not m:
        return 0
    d = max(0, (len(m.group(1).rstrip("0")) if m.group(1) else 0) - (int(m.group(2)) if m.group(2) else 0))
    return d if d <= 6 else len(format(v, ".6f").split(".")[1].rstrip("0"))


def format_affiche(cellule: dict, fmt: dict) -> dict:
    """P7-20 (D3), table-render.js › displayFormat : résultat de formule dans un format déduit (auto) : au moins les
    décimales du format, davantage si la valeur l'exige (6 au plus). Saisie et format choisi : inchangés."""
    v = cellule.get("value")
    if not (isinstance(fmt, dict) and fmt.get("auto") is True and fmt.get("kind") == "number" and cellule.get("formula")
            and isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)):
        return fmt
    d = decimales_auto(v)
    return {**fmt, "decimals": d} if d > (fmt.get("decimals") or 0) else fmt


def marges(st: dict, propre: dict):
    """P7-20 (D1), table-render.js › cellPadding : marges de la cellule (paddingPt), sinon du tableau (cellPaddingPt) ;
    None = modèle par défaut (MARGE_X = 7,2 pt à gauche et à droite, marge verticale de MARGE et filet comptés)."""
    p = propre.get("paddingPt") if isinstance(propre.get("paddingPt"), dict) else st.get("cellPaddingPt")
    if not isinstance(p, dict):
        return None
    return {c: float(p.get(c) or 0) for c in ("top", "right", "bottom", "left")}


TAILLE_MIN = 2.0   # P8-10B : table-render.js › FONT_MIN_PT


def taille_ajustee(taille: float, k: float) -> float:
    """P8-10B, table-render.js › fitSize : taille × k arrondie au dixième (comme Math.round), jamais sous 2 pt."""
    return taille if k >= 1 else max(min(TAILLE_MIN, taille), math.floor(taille * k * 10 + 0.5) / 10)


def hauteurs(el: dict, cadre_pt: float, larg_pt: list | None = None, seulement_besoin: bool = False):
    """table-render.js › rowLayout : (marge verticale totale, hauteur de chaque ligne en pt, débordement)."""
    if seulement_besoin:
        return ajustement(el, cadre_pt, larg_pt, seulement_besoin=True)
    a = ajustement(el, cadre_pt, larg_pt)
    return a["pad"], a["hauteurs"], a["deborde"]


def ajustement(el: dict, cadre_pt: float, larg_pt: list | None = None, seulement_besoin: bool = False):
    """table-render.js › rowLayout : marge verticale (pad), facteurs P8-10B des marges gauche/droite (hx) et des polices (k),
    hauteur de chaque ligne en pt, débordement.
    P7-20 : avec larg_pt (largeur des colonnes en pt), TOUTE cellule revient à la ligne et fait grandir sa ligne ; le nombre
    de lignes est mesuré avec les métriques de la police (nombre_lignes), comme le navigateur ; PowerPoint recalcule
    lui-même le renvoi à l'ouverture et agrandit une ligne trop basse."""
    st, contenu = _obj(el.get("style")), el["content"]
    fs, cellules, styles_lignes = st.get("fontSizePt") or 11, _obj(st.get("cellStyles")), _obj(st.get("rowStyles"))
    styles_cols = _obj(st.get("columnStyles"))

    tp = marges(st, {})

    def naturelles(pad, hx=1.0, k=1.0):
        kp = pad / MARGE   # marges PowerPoint compactées dans la même proportion que la marge historique
        base = (lambda: kp * (tp["top"] + tp["bottom"])) if tp else (lambda: FILET + pad)
        nat = {r["rowKey"]: max(taille_ajustee(t, k) for t in [fs] + [(_obj(_obj(cellules.get(r["rowKey"])).get(c["columnKey"])).get("fontSizePt") or fs)
                                                                    for c in contenu["columns"]]) * LIGNE + base() for r in contenu["rows"]}
        if not larg_pt:
            return nat, False
        origines, couvertes = fusions(contenu)
        hautes, etroit = [], False   # fusions verticales, comme table-render.js › naturalHeights
        for i, r in enumerate(contenu["rows"]):
            for j, c in enumerate(contenu["columns"]):
                propre = _obj(_obj(cellules.get(r["rowKey"])).get(c["columnKey"]))
                if (i, j) in couvertes:
                    continue
                n_lignes, n_cols = origines.get((i, j), (1, 1))
                cp = marges(st, propre)
                dispo = sum(larg_pt[j:j + n_cols]) - hx * (cp["left"] + cp["right"] if cp else 2 * MARGE_X)
                taille = taille_ajustee(propre.get("fontSizePt") if isinstance(propre.get("fontSizePt"), (int, float)) else fs, k)
                fmt = propre.get("format") or _obj(styles_cols.get(c["columnKey"])).get("format") or {"kind": "text"}
                cel = _obj(r["cells"].get(c["columnKey"]))
                texte, _ = F.texte_cellule(cel.get("value"), format_affiche(cel, fmt), cel.get("formula"))   # P7-28 : hauteur mesurée sur le texte exporté (erreurs, VRAI/FAUX)
                gras = bool(_premier(propre.get("bold"), _obj(styles_lignes.get(r["rowKey"])).get("bold"), False))
                # P8-10 (D1) : cellule plus étroite que son plus large caractère = ne tient pas (auparavant ignorée sous 4 pt)
                g = glyphe_max(texte, taille, propre.get("fontFamily") or st.get("fontFamily"), gras, propre.get("italic"))
                if g > 0:
                    if g > dispo - 1:
                        etroit = True
                        continue
                elif dispo < 4:
                    continue
                n = nombre_lignes(texte, taille, dispo, propre.get("fontFamily") or st.get("fontFamily"), gras, propre.get("italic"))
                if n == 1 and n_lignes == 1 and not isinstance(propre.get("paddingPt"), dict):
                    continue
                besoin = n * taille * LIGNE + (kp * (cp["top"] + cp["bottom"]) if cp else FILET + pad)
                if n_lignes > 1:
                    hautes.append(([x["rowKey"] for x in contenu["rows"][i:i + n_lignes]], besoin))
                else:
                    nat[r["rowKey"]] = max(nat[r["rowKey"]], besoin)
        for cles, besoin in hautes:   # manque réparti à parts égales entre les lignes de la fusion
            dispo_lignes = sum(nat[cle] for cle in cles)
            if besoin > dispo_lignes:
                for cle in cles:
                    nat[cle] += (besoin - dispo_lignes) / len(cles)
        return nat, etroit

    def ajuster(pad, hx=1.0, k=1.0, largeur_ignoree=False):
        (nat, etroit), fixe, auto = naturelles(pad, hx, k), 0.0, []
        for r in contenu["rows"]:
            h = _obj(styles_lignes.get(r["rowKey"])).get("heightPt")
            if isinstance(h, (int, float)):
                fixe += max(h, nat[r["rowKey"]])
            else:
                auto.append(r["rowKey"])
        # P8-10 (D1) : cellule trop étroite = besoin infini, comme table-render.js › rowLayout (sauf hauteur d'import)
        return nat, fixe, auto, math.inf if etroit and not largeur_ignoree else sum(nat[x] for x in auto) + fixe

    # P12-22 (bug critique n° 1), comme table-render.js › rowLayout : on ne compacte que ce qui libère de la place. Cible = le
    # cadre, ou, s'il est inatteignable même au plus compact (hauteurs imposées plus hautes que le cadre), ce besoin minimal :
    # plus de polices exportées à 2 pt quand la réduction ne raccourcit rien. Cadre atteignable ou cellule trop étroite : inchangé.
    cible = cadre_pt

    def plus_grand(bas, besoin_de):   # P8-10B, table-render.js › rowLayout › largest : facteur en 1/100
        a, b = bas, 100
        while a < b:
            m = -(-(a + b) // 2)
            if besoin_de(m / 100) <= cible:
                a = m
            else:
                b = m - 1
        return a / 100

    pad, hx, k = MARGE, 1.0, 1.0
    if seulement_besoin:   # P7-20 (D1) : hauteur nécessaire, marges entières (import : cadre ajusté comme PowerPoint)
        return ajuster(pad, largeur_ignoree=True)[3]
    nat, fixe, auto, besoin = ajuster(pad)
    if besoin > cadre_pt:
        plancher = ajuster(0, 0.0, 0.01)[3]
        if math.isfinite(plancher) and plancher > cadre_pt:
            cible = plancher
    if besoin > cible:
        n0 = ajuster(0)
        pad = 0.0 if n0[3] >= cible else int(MARGE * (cible - n0[3]) / (besoin - n0[3]) * 100) / 100
        nat, fixe, auto, besoin = ajuster(pad)
        if n0[3] > cible:   # P8-10B : marges verticales à 0 insuffisantes → marges horizontales, puis polices
            if ajuster(0, 0.0)[3] <= cible:
                hx = plus_grand(0, lambda v: ajuster(0, v)[3])
            else:
                hx, k = 0.0, plus_grand(1, lambda v: ajuster(0, 0.0, v)[3])
            nat, fixe, auto, besoin = ajuster(0, hx, k)
    sortie, libre, liste, change = {}, cadre_pt - fixe, list(auto), True
    for r in contenu["rows"]:
        h = _obj(styles_lignes.get(r["rowKey"])).get("heightPt")
        if isinstance(h, (int, float)):
            sortie[r["rowKey"]] = max(h, nat[r["rowKey"]])   # tr.style.height = minimum : la ligne grandit avec son texte
    while change and liste:
        part, change = libre / len(liste), False
        garde = []
        for cle in liste:
            if nat[cle] <= part:
                garde.append(cle)
            else:
                sortie[cle] = nat[cle]
                libre -= nat[cle]
                change = True
        liste = garde
    for x in liste:
        sortie[x] = libre / len(liste)
    return {"pad": pad, "hx": hx, "k": k, "hauteurs": sortie, "deborde": besoin > cadre_pt + 0.5}


def largeurs(el: dict, cadre_emu: int):
    """Colonnes : widthRatio, sinon part égale de la place restante (table-layout fixed + colgroup)."""
    st, cols = _obj(el.get("style")), el["content"]["columns"]
    ratios = [(_obj(_obj(st.get("columnStyles")).get(c["columnKey"])).get("widthRatio")) for c in cols]
    fixes = sum(r for r in ratios if isinstance(r, (int, float)))
    libres = [r for r in ratios if not isinstance(r, (int, float))]
    reste = max(0.0, 1.0 - fixes) / len(libres) if libres else 0.0
    vals = [r if isinstance(r, (int, float)) else reste for r in ratios]
    total = sum(vals) or 1.0
    larg = [int(cadre_emu * v / total) for v in vals]
    larg[-1] += cadre_emu - sum(larg)
    return larg


def _trait(largeur, tirets, couleur):
    return None if not (isinstance(largeur, (int, float)) and largeur > 0) else {"w": largeur, "dash": tirets or "solid", "color": couleur}


def bordures(el: dict):
    """table-render.js › borderCells + resolveSharedEdges : trait final de chaque côté de chaque cellule visible."""
    st, contenu = _obj(el.get("style")), el["content"]
    origines, couvertes = fusions(contenu)
    table = st.get("border") if isinstance(st.get("border"), dict) else None
    couleur_tab = st.get("borderColor") or BORDURE
    n_l, n_c = len(contenu["rows"]), len(contenu["columns"])
    items, ou = [], {}
    for i, r in enumerate(contenu["rows"]):
        for j, c in enumerate(contenu["columns"]):
            if (i, j) in couvertes:
                continue
            rs, cs = origines.get((i, j), (1, 1))
            propre = _obj(_obj(_obj(_obj(st.get("cellStyles")).get(r["rowKey"])).get(c["columnKey"])).get("borders"))
            res = {}
            if table:
                w = table.get("widthPt") if isinstance(table.get("widthPt"), (int, float)) else 0.75
                inner = table.get("inner") or "horizontal"
                t = _trait(w, table.get("dash"), couleur_tab)
                der_l, der_c = i + rs - 1 >= n_l - 1, j + cs - 1 >= n_c - 1
                base = {"top": t if i == 0 and table.get("outer") else None, "left": t if j == 0 and table.get("outer") else None,
                        "bottom": (t if table.get("outer") else None) if der_l else (None if inner == "none" else t),
                        "right": (t if table.get("outer") else None) if der_c else (t if inner == "all" else None)}
            else:   # poc-1 : filet bas de 0,75 pt (workspace.css)
                base = {"top": None, "right": None, "bottom": _trait(0.75, "solid", couleur_tab), "left": None}
            for cote in COTES:
                s = propre.get(cote)
                if isinstance(s, dict):
                    res[cote] = {"trait": _trait(s.get("widthPt"), s.get("dash"), s.get("color") or couleur_tab), "propre": True}
                else:
                    res[cote] = {"trait": base[cote], "propre": False}
            it = {"pos": (i, j, rs, cs), "b": res}
            items.append(it)
            for a in range(i, i + rs):
                for b in range(j, j + cs):
                    ou[(a, b)] = it

    def voisins(it, cote):
        i, j, rs, cs = it["pos"]
        cases = [((i - 1 if cote == "top" else i + rs), b) for b in range(j, j + cs)] if cote in ("top", "bottom") else \
                [(a, (j - 1 if cote == "left" else j + cs)) for a in range(i, i + rs)]
        out = []
        for k in cases:
            n = ou.get(k)
            if n is not None and n not in out:
                out.append(n)
        return out

    for it in items:   # un trait POSÉ sur une cellule l'emporte sur le trait du tableau de sa voisine (TASK 07)
        for cote in COTES:
            b = it["b"][cote]
            if b["trait"] is None:
                continue
            autres, face = voisins(it, cote), FACE[cote]
            etendue = 3 if cote in ("top", "bottom") else 2
            partiel = b["propre"] and any(n["b"][face]["propre"] and n["pos"][etendue] < it["pos"][etendue] for n in autres)
            if (b["propre"] and not partiel) or not any(n["b"][face]["propre"] for n in autres):
                continue
            trait = b["trait"]
            it["b"][cote] = {"trait": None, "propre": False}
            for n in autres:
                f = n["b"][face]
                if not f["propre"] and (partiel or f["trait"] is None):
                    n["b"][face] = {"trait": trait, "propre": False}
    # arête commune : PowerPoint lit les deux cellules ; on écrit le même trait des deux côtés (le plus fort, comme
    # border-collapse : épaisseur, puis continu, puis cellule du haut / de gauche)
    rang = {"solid": 3, "dashed": 2, "dotted": 1}
    for it in items:
        for cote in ("right", "bottom"):
            for n in voisins(it, cote):
                a, b = it["b"][cote]["trait"], n["b"][FACE[cote]]["trait"]
                fort = max([t for t in (a, b) if t], key=lambda t: (t["w"], rang.get(t["dash"], 0)), default=None)
                if a and b and (a["w"], rang.get(a["dash"], 0)) == (b["w"], rang.get(b["dash"], 0)):
                    fort = a
                it["b"][cote]["trait"] = fort
                n["b"][FACE[cote]]["trait"] = fort
    return {(it["pos"][0], it["pos"][1]): it for it in items}


def _ligne(tcPr, cote, trait):
    tag = {"left": "a:lnL", "right": "a:lnR", "top": "a:lnT", "bottom": "a:lnB"}[cote]
    ln = etree.SubElement(tcPr, qn(tag))
    if trait is None:
        ln.set("w", "0")
        etree.SubElement(ln, qn("a:noFill"))
        return
    ln.set("w", str(emu(trait["w"])))
    ln.set("cmpd", "sng")
    etree.SubElement(etree.SubElement(ln, qn("a:solidFill")), qn("a:srgbClr")).set("val", trait["color"].lstrip("#").upper())
    etree.SubElement(ln, qn("a:prstDash")).set("val", TIRETS.get(trait["dash"], "solid"))


def _texte_cellule(cell, texte, look, morceaux=None):
    txBody = cell._tc.get_or_add_txBody()
    for p in txBody.findall(qn("a:p")):
        txBody.remove(p)
    p = etree.SubElement(txBody, qn("a:p"))
    etree.SubElement(p, qn("a:pPr")).set("algn", ALIGN.get(look["align"], "l"))

    def rpr(parent, tag):
        r = etree.SubElement(parent, qn(tag), lang="fr-FR", sz=str(int(round(look["taille"] * 100))), b=str(int(look["gras"])),
                             i=str(int(look["italique"])), u="sng" if look["souligne"] else "none", dirty="0")
        etree.SubElement(etree.SubElement(r, qn("a:solidFill")), qn("a:srgbClr")).set("val", look["couleur"].lstrip("#").upper())
        if look.get("surlignage") and tag == "a:rPr":   # P10-17 : a:highlight natif (après le remplissage, avant les polices : ordre du schéma)
            etree.SubElement(etree.SubElement(r, qn("a:highlight")), qn("a:srgbClr")).set("val", look["surlignage"].lstrip("#").upper())
        for t in ("a:latin", "a:ea", "a:cs"):
            etree.SubElement(r, qn(t)).set("typeface", look["police"])
    for k, morceau in enumerate(morceaux if morceaux is not None else [texte]):   # P7-20 : saut de ligne saisi → a:br
        if k:
            rpr(etree.SubElement(p, qn("a:br")), "a:rPr")
        if morceau:
            run = etree.SubElement(p, qn("a:r"))
            rpr(run, "a:rPr")
            etree.SubElement(run, qn("a:t")).text = morceau
    rpr(p, "a:endParaRPr")


ZERO_PPTX, ZERO_PT = "#A2ACB9", 0.75   # ligne du zéro : #64748B à 60 % sur blanc (workspace.css › .dm-cf-zero), 0,75 pt


def degrade_barre(tcPr, fond, barre: dict, largeur_pt: float):
    """P11-10 (option validée) : barre de données = fond de la cellule en dégradé linéaire horizontal à ARRÊTS
    NETS (a:gradFill natif) : position et longueur au % près, ligne du zéro comprise ; cellule et texte restent natifs et
    modifiables, aucune forme ajoutée, aucune image. Fond absent : zones hors barre transparentes (alpha 0)."""
    segments = [(0.0, 100.0, fond)]

    def poser(a, b, couleur):
        a, b = max(0.0, min(100.0, a)), max(0.0, min(100.0, b))
        if b <= a:
            return
        out = []
        for x, y, c in segments:
            if y <= a or x >= b:
                out.append((x, y, c))
                continue
            if x < a:
                out.append((x, a, c))
            if y > b:
                out.append((b, y, c))
        out.append((a, b, couleur))
        segments[:] = sorted(out, key=lambda s: s[0])

    if barre.get("width", 0) > 0 and barre.get("color"):
        poser(barre["left"], barre["left"] + barre["width"], barre["color"])
    if barre.get("zero") is not None and largeur_pt > 0:
        demi = max(0.15, ZERO_PT / largeur_pt * 100 / 2)
        poser(barre["zero"] - demi, barre["zero"] + demi, ZERO_PPTX)
    g = etree.SubElement(tcPr, qn("a:gradFill"))
    g.set("rotWithShape", "1")
    lst = etree.SubElement(g, qn("a:gsLst"))
    for x, y, c in segments:
        for pos in (x, y):
            gs = etree.SubElement(lst, qn("a:gs"))
            gs.set("pos", str(int(round(pos * 1000))))
            clr = etree.SubElement(gs, qn("a:srgbClr"))
            clr.set("val", (c or "#FFFFFF").lstrip("#").upper())
            if not c:
                etree.SubElement(clr, qn("a:alpha")).set("val", "0")
    lin = etree.SubElement(g, qn("a:lin"))
    lin.set("ang", "0")
    lin.set("scaled", "0")


def ecrire_tableau(shapes, o, plan: Plan, sid):
    el = o["el"]
    st, contenu, eid = _obj(el.get("style")), el["content"], el.get("elementId")
    lignes, colonnes = contenu.get("rows") or [], contenu.get("columns") or []
    if not lignes or not colonnes:
        plan.signaler("avertissement", "tableau-vide", f"Tableau « {el.get('name') or eid} » sans ligne ni colonne : non exporté.", sid, eid)
        o["resultat"] = "ecarte"
        return None
    x, y, cx, cy = o["cadre"]
    if o["rot"]:
        plan.signaler("avertissement", "tableau-rotation", f"Tableau « {el.get('name') or eid} » : PowerPoint ne fait pas pivoter un "
                      "tableau ; exporté sans rotation.", sid, eid)
    bords = bordures(el)
    inset = 0.0   # table-render.js › frameBorderInsetPt : demi-traits haut et bas retirés du cadre disponible
    haut = max([b["b"]["top"]["trait"]["w"] for (i, _), b in bords.items() if i == 0 and b["b"]["top"]["trait"]] + [0])
    bas = max([b["b"]["bottom"]["trait"]["w"] for (i, _), b in bords.items() if i + b["pos"][2] == len(lignes) and b["b"]["bottom"]["trait"]] + [0])
    inset = (haut + bas) / 2
    aj = ajustement(el, max(0.0, cy / 12700 - inset), [w / 12700 for w in largeurs(el, cx)])
    pad, h_lignes, deborde, hx, kf = aj["pad"], aj["hauteurs"], aj["deborde"], aj["hx"], aj["k"]   # P8-10B : comme le rendu
    if hasattr(shapes, "add_table"):
        gf = shapes.add_table(len(lignes), len(colonnes), Emu(x), Emu(y), Emu(cx), Emu(cy))
    else:   # P8-04 : tableau membre d'un groupe — python-pptx n'expose add_table que sur la slide ; même XML, dans p:grpSp
        nid = shapes._next_shape_id
        gf = shapes._shape_factory(shapes._grpSp.add_table(nid, f"Table {nid - 1}", len(lignes), len(colonnes), Emu(x), Emu(y), Emu(cx), Emu(cy)))
        shapes._recalculate_extents()
    tbl = gf.table
    tblPr = tbl._tbl.tblPr
    for att in list(tblPr.attrib):
        del tblPr.attrib[att]
    tblPr.set("firstRow", "0")
    tblPr.set("bandRow", "0")
    sid_style = tblPr.find(qn("a:tableStyleId"))
    if sid_style is None:
        sid_style = etree.SubElement(tblPr, qn("a:tableStyleId"))
    sid_style.text = SANS_STYLE
    for j, w in enumerate(largeurs(el, cx)):
        tbl.columns[j].width = Emu(w)
    for i, r in enumerate(lignes):
        tbl.rows[i].height = Emu(emu(h_lignes[r["rowKey"]]))
    origines, couvertes = fusions(contenu)
    styles_cols, styles_lignes, styles_cell = _obj(st.get("columnStyles")), _obj(st.get("rowStyles")), _obj(st.get("cellStyles"))
    mfc = MFC.resoudre(el)["cells"]   # P11-10 : styles conditionnels effectifs (même moteur que le Workspace), base intacte
    larg_pt = [w / 12700 for w in largeurs(el, cx)]
    if any("bar" in fx for lg in mfc.values() for fx in lg.values()):
        plan.signaler("info", "tableau-barres", f"Tableau « {el.get('name') or eid} » : barres de données exportées dans le fond des cellules "
                      "(dégradé natif, tableau modifiable) ; elles ne se recalculent pas si une valeur est modifiée dans PowerPoint.", sid, eid)
    for i, r in enumerate(lignes):
        rs_ = _obj(styles_lignes.get(r["rowKey"]))
        for j, c in enumerate(colonnes):
            k = c["columnKey"]
            cell = tbl.cell(i, j)
            if (i, j) in couvertes:
                continue
            cs = _obj(styles_cols.get(k))
            propre = _obj(_obj(styles_cell.get(r["rowKey"])).get(k))
            valeur = _obj(r["cells"].get(k)).get("value")
            fmt = propre.get("format") or cs.get("format") or {"kind": "text"}
            texte, manquant = F.texte_cellule(valeur, format_affiche(_obj(r["cells"].get(k)), fmt), _obj(r["cells"].get(k)).get("formula"))
            morceaux = lignes_renvoyees(texte)   # P7-20 : renvoi automatique ; sauts de ligne saisis → a:br, texte intégral
            look = {"taille": taille_ajustee(propre.get("fontSizePt") if isinstance(propre.get("fontSizePt"), (int, float)) else (st.get("fontSizePt") or 11), kf),
                    "police": propre.get("fontFamily") or st.get("fontFamily") or POLICE,
                    "gras": bool(_premier(propre.get("bold"), rs_.get("bold"), False)),
                    "italique": bool(propre.get("italic")) or manquant, "souligne": bool(propre.get("underline")),
                    "couleur": GRIS if manquant else (_premier(propre.get("color"), rs_.get("color"), st.get("bodyColor")) or COULEUR),
                    "align": _premier(propre.get("align"), cs.get("align")) or "left",
                    "surlignage": propre.get("highlightColor") if isinstance(propre.get("highlightColor"), str) else None}   # P10-17 : surlignage du texte (jamais le fond)
            fx = _obj(_obj(mfc.get(r["rowKey"])).get(k))
            if fx.get("color") and not manquant:   # P11-10 (comme table-render.js › applyConditional)
                look["couleur"] = fx["color"]
            if fx.get("bold"):
                look["gras"] = True
            if _obj(_obj(r["cells"].get(k)).get("formula")).get("error"):
                look["couleur"] = "#B42318"   # formula-bar.css : couleur d'erreur du Workspace (P7-28)
            _texte_cellule(cell, texte, look, morceaux)
            tcPr = cell._tc.get_or_add_tcPr()
            for n in list(tcPr):
                tcPr.remove(n)
            cp, kp = marges(st, propre), pad / MARGE   # P7-20 (D1) : marges PowerPoint (compactées comme le rendu)
            m = (hx * cp["left"], hx * cp["right"], kp * cp["top"], kp * cp["bottom"]) if cp else (MARGE_X * hx, MARGE_X * hx, pad / 2, pad / 2)
            for a, v in (("marL", emu(m[0])), ("marR", emu(m[1])), ("marT", emu(m[2])), ("marB", emu(m[3])),
                         ("anchor", ANCRE.get(propre.get("verticalAlign") or st.get("verticalAlign") or "middle", "ctr"))):
                tcPr.set(a, str(v))
            b = bords.get((i, j))
            for cote in ("left", "right", "top", "bottom"):   # ordre du schéma : lnL, lnR, lnT, lnB, puis remplissage
                _ligne(tcPr, cote, b["b"][cote]["trait"] if b else None)
            fond = fx.get("fill") or _premier(propre.get("background"), rs_.get("background"), st.get("bodyBackground"))
            if fx.get("bar"):
                n_col = origines.get((i, j), (1, 1))[1]
                degrade_barre(tcPr, fond, fx["bar"], sum(larg_pt[j:j + n_col]))
            elif fond:
                etree.SubElement(etree.SubElement(tcPr, qn("a:solidFill")), qn("a:srgbClr")).set("val", fond.lstrip("#").upper())
            else:
                etree.SubElement(tcPr, qn("a:noFill"))
    for (i, j), (rs, cs) in origines.items():   # cellules couvertes : arêtes extérieures et fond de la zone fusionnée
        tcPr_o = tbl.cell(i, j)._tc.tcPr
        b, fond_o = bords.get((i, j)), next((n for n in tcPr_o if n.tag in (qn("a:solidFill"), qn("a:gradFill"))), None)
        for a in range(i, i + rs):
            for bb in range(j, j + cs):
                if (a, bb) == (i, j):
                    continue
                tcPr = tbl.cell(a, bb)._tc.get_or_add_tcPr()
                for n in list(tcPr):
                    tcPr.remove(n)
                aretes = {"left": bb == j, "right": bb == j + cs - 1, "top": a == i, "bottom": a == i + rs - 1}
                for cote in ("left", "right", "top", "bottom"):
                    _ligne(tcPr, cote, b["b"][cote]["trait"] if b and aretes[cote] else None)
                tcPr.append(__import__("copy").deepcopy(fond_o) if fond_o is not None else etree.Element(qn("a:noFill")))
        tbl.cell(i, j).merge(tbl.cell(i + rs - 1, j + cs - 1))
    if kf < 1 and not deborde:   # P8-10B : même ajustement que le Workspace, tailles exportées réelles (éditables)
        plan.signaler("info", "tableau-police", f"Tableau « {el.get('name') or eid} » : polices réduites à {round(kf * 100)} % "
                      "(2 pt au moins) pour tenir dans le cadre, comme dans TRAME.", sid, eid)
    if deborde:
        plan.signaler("info", "tableau-hauteur", f"Tableau « {el.get('name') or eid} » : texte plus haut que le cadre (déjà signalé dans "
                      "TRAME) ; PowerPoint agrandit les lignes.", sid, eid)
    return gf
