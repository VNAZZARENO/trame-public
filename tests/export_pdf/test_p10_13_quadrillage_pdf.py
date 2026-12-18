"""P10-13 — export PDF du quadrillage (même moteur que le Workspace) : nombre, orientation, position, couleur, épaisseur, tirets et opacité des
lignes RÉELLEMENT tracées dans le PDF (lecteur de tracés vectoriels indépendant), absence en mode désactivé, courbe toujours tracée."""
import re

from test_p10_12_axe_y_pdf import FMT, texte
from test_p10_11_axes_pdf import exporter_pdf

PTS = [(f"2026-0{m}-01", float(m) - 0.5) for m in range(1, 7)]
Y = {"min": 0, "max": 6, "format": FMT("number", 0), "ticks": {"majorStep": 1, "minorMode": "none"}}
AX = {"show": True, "title": None, "format": {"kind": "date", "decimals": 0, "currency": None}}
GRIS, ROUGE, BLEU = "0.894 0.906 0.925", "0.816 0.357 0.357", "0.184 0.435 0.816"


def test_pdf_quadrillage_directions_espacement_styles_et_opacite(client, enregistrer, tmp_path):
    from lecture_vecteurs import formes

    def export(style, nom):
        pdf = exporter_pdf(client, enregistrer, {}, PTS, y=Y, style={"axisX": AX, **style})   # libellés texte : catégories pour PowerPoint
        texte(pdf, tmp_path, f"P13_{nom}")                                                     # PDF réel joint aux preuves
        f = formes(pdf)
        segs = [x for x in f if x["type"] == "polyline" and len(x["pts"]) == 2 and x["stroke"]]
        return pdf, f, segs

    def lignes(segs, couleur, sens):
        return [s for s in segs if s["stroke"] == couleur and ((abs(s["pts"][0][1] - s["pts"][1][1]) < 0.01) if sens == "h" else (abs(s["pts"][0][0] - s["pts"][1][0]) < 0.01))]

    _, f_off, off = export({"showGridlines": False}, "desactive")
    assert not [s for s in off if s["stroke"] == GRIS]                                          # OFF : aucune ligne du quadrillage
    assert any(x["type"] == "polyline" and len(x["pts"]) > 2 for x in f_off)                     # la courbe reste tracée
    _, _, base = export({}, "defaut")
    h = lignes(base, GRIS, "h")
    assert len(h) == 7 and not lignes(base, GRIS, "v")                                           # défaut historique : 0 à 6, aucune verticale
    ys = sorted(s["pts"][0][1] for s in h)
    assert len({round(b - a, 2) for a, b in zip(ys, ys[1:])}) == 1                               # graduations régulières de l'axe Y
    _, _, deux = export({"gridlines": {"category": {"show": True}}}, "horizontal_et_vertical")
    v = lignes(deux, GRIS, "v")
    assert len(v) == 7 and len(lignes(deux, GRIS, "h")) == 7                                     # limites de bandes k = 0 … 6 (bords compris)
    xs = [s["pts"][0][0] for s in h]
    assert all(min(xs) - 0.5 <= s["pts"][0][0] <= max(s["pts"][1][0] for s in h) + 0.5 for s in v)   # dans la zone de traçage
    pdf, f_perso, perso = export({"gridlines": {"value": {"color": "#D05B5B", "widthPt": 1.5, "dash": "dash"},
                                                 "category": {"show": True, "every": 3, "minor": True, "color": "#2F6FD0", "dash": "dot", "intensity": "light"}}}, "personnalise")
    assert not [s for s in perso if s["stroke"] == GRIS]                                         # plus aucune ligne grise par défaut
    # Chrome écrit un trait en tirets comme un motif répété : une cellule remplie (tiret ou point) par ligne. Mesures sur ces cellules.
    def cellules(couleur):
        out = []
        for x in f_perso:
            if x["type"] == "polyline" and len(x["pts"]) == 4 and x["fill"] == couleur:
                xs, ys = [p[0] for p in x["pts"]], [p[1] for p in x["pts"]]
                out.append((min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)))
        return out
    rouges, bleues = cellules(ROUGE), cellules(BLEU)
    assert len({round(c[1], 1) for c in rouges}) == 7 and len(rouges) == 7                       # 7 lignes horizontales (0 à 6), une rangée chacune
    assert all(abs(c[2] / c[3] - 4) < 0.05 for c in rouges), rouges                              # tiret 4:3 : longueur = 4 × épaisseur
    assert len({round(c[0], 1) for c in bleues}) == 5 and len(bleues) == 5                       # 3 principales (0, 3, 6) + 2 intermédiaires (1,5 ; 4,5)
    assert all(abs(c[2] - c[3]) < 0.05 for c in bleues), bleues                                  # points 1:1
    ep_r, ep_b = rouges[0][3], bleues[0][2]
    assert abs(ep_r / ep_b - 2) < 0.05, (ep_r, ep_b)                                              # épaisseurs : 1,5 pt = 2 × 0,75 pt
    assert re.search(rb"/ca\s+0?\.35", pdf), "opacité 35 % (Discrète) absente du PDF"
    assert any(x["type"] == "polyline" and len(x["pts"]) > 2 and x["stroke"] for x in f_perso)    # la courbe reste tracée
