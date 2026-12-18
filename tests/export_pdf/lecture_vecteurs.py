"""Relecture indépendante des tracés vectoriels d'un PDF (flux de contenu Flate), sans dépendance externe : suit q/Q et cm,
retourne les chemins (polylignes m/l) et rectangles (re) en coordonnées de page, avec leur couleur de remplissage / trait.
Sert à vérifier la GÉOMÉTRIE réellement exportée (ordre chronologique, largeurs de colonnes), pas seulement la présence de texte."""
import re
import zlib

_NOMBRE = r"-?\d*\.?\d+(?:[eE][-+]?\d+)?"


def _flux(octets: bytes):
    for m in re.finditer(rb"stream\r?\n", octets):
        fin = octets.find(b"endstream", m.end())
        brut = octets[m.end():fin]
        try:
            yield zlib.decompress(brut)
        except zlib.error:
            continue


def _mul(a, b):
    return (a[0] * b[0] + a[1] * b[2], a[0] * b[1] + a[1] * b[3], a[2] * b[0] + a[3] * b[2], a[2] * b[1] + a[3] * b[3],
            a[4] * b[0] + a[5] * b[2] + b[4], a[4] * b[1] + a[5] * b[3] + b[5])


def formes(octets: bytes):
    """[{'type': 'polyline' | 'rect', 'pts': [(x, y)…], 'fill': 'r g b' | None, 'stroke': 'r g b' | None}] de toutes les pages."""
    sortie = []
    for contenu in _flux(octets):
        texte = contenu.decode("latin-1")
        jetons = re.findall(rf"({_NOMBRE})|(/[A-Za-z0-9_.]+)|([A-Za-z*'\"]+)", texte)
        pile, ctm, op, chemin, fill, stroke, courant = [], (1, 0, 0, 1, 0, 0), [], [], None, None, []
        largeur, tirets = None, ()   # P10-13 : épaisseur (w, espace utilisateur) et motif de tirets (d) du trait courant
        pt = lambda x, y: (ctm[0] * x + ctm[2] * y + ctm[4], ctm[1] * x + ctm[3] * y + ctm[5])
        for nombre, _, mot in jetons:
            if nombre:
                op.append(float(nombre))
                continue
            if mot == "q":
                pile.append((ctm, fill, stroke, largeur, tirets))
            elif mot == "Q" and pile:
                ctm, fill, stroke, largeur, tirets = pile.pop()
            elif mot == "w" and op:
                largeur = op[-1] * (abs(ctm[0] * ctm[3] - ctm[1] * ctm[2]) ** 0.5)   # en coordonnées de page
            elif mot == "d" and op:
                tirets = tuple(op[:-1])
            elif mot == "cm" and len(op) >= 6:
                ctm = _mul(tuple(op[-6:]), ctm)
            elif mot == "rg" and len(op) >= 3:
                fill = " ".join(f"{v:.3f}" for v in op[-3:])
            elif mot == "RG" and len(op) >= 3:
                stroke = " ".join(f"{v:.3f}" for v in op[-3:])
            elif mot == "m" and len(op) >= 2:
                courant = [pt(op[-2], op[-1])]
            elif mot == "l" and len(op) >= 2:
                courant.append(pt(op[-2], op[-1]))
            elif mot == "re" and len(op) >= 4:
                x, y, w, h = op[-4:]
                chemin.append({"type": "rect", "pts": [pt(x, y), pt(x + w, y + h)]})
            elif mot in ("S", "s", "f", "F", "f*", "B", "B*", "b", "b*"):
                if courant:
                    chemin.append({"type": "polyline", "pts": courant})
                for c in chemin:
                    sortie.append({**c, "fill": fill if mot not in ("S", "s") else None, "stroke": stroke if mot in ("S", "s", "B", "B*", "b", "b*") else None,
                                   "width": largeur, "dash": tirets})
                chemin, courant = [], []
            elif mot == "n":
                chemin, courant = [], []
            op = []
    return sortie
