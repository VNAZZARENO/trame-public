"""P6-15 — demi-anneau : clé facultative `style.pie.arc` (proposition de contrat), rendu SVG et opérations.

Contrat : chaque valeur est contrôlée par DeckMaker.utils.validateProject (Edge sans fenêtre) ET par
trame.projets.erreurs (parité navigateur / serveur). Rendu : géométrie relue dans le SVG produit par
chart-render.js et comparée à des proportions calculées ici, indépendamment du moteur. Données synthétiques.
"""
from __future__ import annotations

import copy
import math
import re

import pytest

from conftest import fixture
from trame import projets

ANNEAU, CAMEMBERT = "el-p2-anneau", "el-p2-pie"


def projet_avec(element_id, pie):
    projet = copy.deepcopy(fixture("poc2_complet.json"))
    el = next(e for s in projet["slides"] for e in s["elements"] if e["elementId"] == element_id)
    el["style"]["pie"] = pie
    return projet


def valider(page, projet):
    return page.evaluate("p => DeckMaker.utils.validateProject(p)", projet)


VALIDES = [
    (ANNEAU, {"startAngleDeg": 90, "holeRatio": 0.5, "sort": "desc"}),                     # anneau existant inchangé
    (ANNEAU, {"startAngleDeg": 90, "holeRatio": 0.5, "sort": "desc", "arc": "full"}),
    (ANNEAU, {"startAngleDeg": 90, "holeRatio": 0.5, "sort": "desc", "arc": None}),
    (ANNEAU, {"startAngleDeg": 0, "holeRatio": 0.5, "sort": "desc", "arc": "half"}),
    (ANNEAU, {"holeRatio": 0.2, "arc": "half"}),
    (ANNEAU, {"startAngleDeg": None, "holeRatio": 0.9, "arc": "half"}),
    (CAMEMBERT, {"startAngleDeg": 90, "holeRatio": 0, "sort": "desc", "arc": "full"}),
]
INVALIDES = [
    (CAMEMBERT, {"startAngleDeg": 0, "holeRatio": 0, "arc": "half"}, "arc"),               # pas de demi-camembert
    (ANNEAU, {"startAngleDeg": 90, "holeRatio": 0.5, "arc": "half"}, "startAngleDeg"),     # orientation fixe
    (ANNEAU, {"holeRatio": 0.5, "arc": "demi"}, "arc"),
    (ANNEAU, {"holeRatio": 0.5, "arc": "HALF"}, "arc"),
    (ANNEAU, {"holeRatio": 0.5, "arc": 180}, "arc"),
    (ANNEAU, {"holeRatio": 0.5, "arc": True}, "arc"),
    (ANNEAU, {"holeRatio": 0.05, "arc": "half"}, "holeRatio"),                             # bornes de l'anneau
]


@pytest.mark.parametrize("element_id, pie", VALIDES)
def test_arc_valide_des_deux_cotes(contrat, element_id, pie):
    projet = projet_avec(element_id, pie)
    assert valider(contrat, projet) == {"ok": True, "errors": []}
    assert projets.erreurs(projet) == []


@pytest.mark.parametrize("element_id, pie, cle", INVALIDES)
def test_arc_invalide_refuse_des_deux_cotes(contrat, element_id, pie, cle):
    projet = projet_avec(element_id, pie)
    js = valider(contrat, projet)
    assert not js["ok"] and any(element_id in e and cle in e for e in js["errors"]), js
    py = projets.erreurs(projet)
    assert py and any(cle in str(e) for e in py), py


def test_projet_existant_valide_sans_ajout_de_cle(contrat):
    projet = fixture("poc2_complet.json")
    assert valider(contrat, projet) == {"ok": True, "errors": []}
    assert projets.erreurs(projet) == []
    assert "'arc'" not in str(projet)


# -- opérations (element-ops.js) -------------------------------------------------------------------------------

def demi_anneau(page, valeurs=(35, 40, 25), hole=0.5, largeur=0.4, hauteur=0.4, etiquettes=None):
    return page.evaluate("""a => {
      const U = DeckMaker.utils, O = DeckMaker.workspace.ops07, e = U.createElement('chart');
      O.newChart(e, 'halfDoughnut');
      e.layout = {x: 0.1, y: 0.1, width: a.w, height: a.h, rotation: 0};
      e.style.showTitle = false; e.style.showLegend = false; e.style.pie.holeRatio = a.hole;
      e.content.slices.forEach((s, i) => { s.value = a.v[i]; s.label = 'Part ' + (i + 1); });
      if (a.dl) e.style.dataLabels = Object.assign(e.style.dataLabels, a.dl); else e.style.dataLabels.show = false;
      return e; }""", {"v": list(valeurs), "hole": hole, "w": largeur, "h": hauteur, "dl": etiquettes})


def avec_element(projet, el):
    projet = copy.deepcopy(projet)
    projet["slides"][0]["elements"].append(el)
    return projet


@pytest.fixture(scope="module")
def ops(navigateur, adresse):
    contexte = navigateur.new_context(viewport={"width": 1200, "height": 800})
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{adresse}/tests/contrat_poc2/page_workspace.html")
    page.wait_for_function("() => window.DeckMaker && DeckMaker.workspace && DeckMaker.workspace.ops07 && DeckMaker.workspace.charts")
    yield page
    contexte.close()
    assert not erreurs, erreurs


def test_insertion_demi_anneau_valide_et_type_affiche(ops):
    el = demi_anneau(ops)
    assert el["content"]["chartType"] == "doughnut" and el["style"]["pie"]["arc"] == "half"
    assert el["style"]["pie"]["startAngleDeg"] == 0
    assert all(b["seriesId"] is None for b in el["bindings"])                 # exemple : aucune liaison reliée
    projet = avec_element(fixture("poc2_complet.json"), el)
    assert valider(ops, projet) == {"ok": True, "errors": []}
    assert projets.erreurs(projet) == []
    assert ops.evaluate("e => DeckMaker.workspace.ops07.chartTypeOf(e)", el) == "halfDoughnut"


def appliquer(page, el, expr):
    return page.evaluate(f"e => {{ const O = DeckMaker.workspace.ops07; return {expr}; }}", el)


def test_passages_camembert_anneau_demi_anneau(ops):
    half = demi_anneau(ops)
    vers_cam = appliquer(ops, half, "O.setChartType(e, 'pie')")
    assert vers_cam["ok"] and vers_cam["replace"]["content"]["chartType"] == "pie"
    assert "arc" not in vers_cam["replace"]["style"]["pie"] and vers_cam["replace"]["style"]["pie"]["holeRatio"] == 0
    vers_anneau = appliquer(ops, half, "O.setChartType(e, 'doughnut')")
    assert vers_anneau["ok"] and "arc" not in vers_anneau["replace"]["style"]["pie"]
    assert vers_anneau["replace"]["style"]["pie"]["holeRatio"] == 0.5
    # anneau tourné à 90° -> demi-anneau : angle remis à 0 (orientation fixe), parts et liaisons conservées
    tourne = copy.deepcopy(vers_anneau["replace"])
    tourne["style"]["pie"]["startAngleDeg"] = 90
    retour = appliquer(ops, tourne, "O.setChartType(e, 'halfDoughnut')")["replace"]
    assert retour["style"]["pie"] == {**tourne["style"]["pie"], "arc": "half", "startAngleDeg": 0}
    assert retour["content"] == tourne["content"] and retour["bindings"] == tourne["bindings"]
    camembert = vers_cam["replace"]
    depuis_cam = appliquer(ops, camembert, "O.setChartType(e, 'halfDoughnut')")["replace"]
    assert depuis_cam["style"]["pie"]["holeRatio"] == 0.5 and depuis_cam["style"]["pie"]["arc"] == "half"
    for r in (vers_cam["replace"], vers_anneau["replace"], retour, depuis_cam):
        assert projets.erreurs(avec_element(fixture("poc2_complet.json"), r)) == []
    meme = appliquer(ops, half, "O.setChartType(e, 'halfDoughnut')")
    assert meme == {"ok": True, "path": "content.chartType", "value": "doughnut"}   # aucun chartType inventé


def test_conversion_impossible_et_angle_refuse(ops):
    courbes = ops.evaluate("() => DeckMaker.utils.createElement('chart')")
    r = appliquer(ops, courbes, "O.setChartType(e, 'halfDoughnut')")
    assert not r["ok"] and "demi-anneau" in r["message"]
    half = demi_anneau(ops)
    assert not appliquer(ops, half, "O.setPieOption(e, 'startAngleDeg', 45)")["ok"]
    assert appliquer(ops, half, "O.setPieOption(e, 'startAngleDeg', 0)")["ok"]
    ep = appliquer(ops, half, "O.setPieOption(e, 'holeRatio', 0.7)")
    assert ep == {"ok": True, "path": "style.pie", "value": {**half["style"]["pie"], "holeRatio": 0.7}}
    assert not appliquer(ops, half, "O.setPieOption(e, 'holeRatio', 0.95)")["ok"]


# -- rendu SVG (chart-render.js) : géométrie relue dans le tracé -------------------------------------------------

NOMBRE = r"-?\d+(?:\.\d+)?(?:e-?\d+)?"


def rendre(page, el):
    return page.evaluate("""e => {
      const host = document.createElement('div'); DeckMaker.workspace.charts.render(host, e);
      const svg = host.querySelector('svg'), vb = svg.getAttribute('viewBox').split(' ').map(Number);
      return {w: vb[2], h: vb[3], paths: [...svg.querySelectorAll('.dm-workspace-chart__pie path')].map(p => p.getAttribute('d')),
              circles: svg.querySelectorAll('.dm-workspace-chart__pie circle').length,
              half: !!svg.querySelector('.dm-workspace-chart__pie--half'),
              empty: (svg.querySelector('.dm-workspace-chart__empty') || {}).textContent || null,
              labels: [...svg.querySelectorAll('.dm-workspace-chart__datalabel')].map(t => t.textContent)}; }""", el)


def points_trace(d):
    """Arc extérieur (M départ, A … arrivée) et premier point intérieur (L) d'une part d'anneau."""
    n = [float(x) for x in re.findall(NOMBRE, d)]
    # M x0 y0 A r r 0 large 1 x1 y1 L xi yi A ...
    return {"depart": (n[0], n[1]), "r": n[2], "arrivee": (n[7], n[8]), "interieur": (n[9], n[10])}


def geometrie(rendu):
    traces = [points_trace(d) for d in rendu["paths"]]
    (xg, yg), (xd, yd) = traces[0]["depart"], traces[-1]["arrivee"]
    cx, cy, r = (xg + xd) / 2, (yg + yd) / 2, traces[0]["r"]
    angle = lambda p: math.atan2(p[0] - cx, cy - p[1])                         # 0 = midi, sens horaire
    return traces, cx, cy, r, angle


def test_proportions_demi_cercle_superieur(ops):
    rendu = rendre(ops, demi_anneau(ops, (35, 40, 25)))
    assert rendu["half"] and rendu["circles"] == 0 and len(rendu["paths"]) == 3
    traces, cx, cy, r, angle = geometrie(rendu)
    assert abs(traces[0]["depart"][1] - traces[-1]["arrivee"][1]) < 1e-6        # extrémités sur l'horizontale
    assert abs(angle(traces[0]["depart"]) + math.pi / 2) < 1e-9               # départ à 9 h
    assert abs(angle(traces[-1]["arrivee"]) - math.pi / 2) < 1e-9             # arrivée à 3 h
    attendu = [35 / 100, 40 / 100, 25 / 100]                                   # oracle indépendant : part / total
    for t, part in zip(traces, attendu):
        assert abs((angle(t["arrivee"]) - angle(t["depart"])) / math.pi - part) < 1e-9
        for p in (t["depart"], t["arrivee"]):
            assert p[1] <= cy + 1e-9                                           # rien sous le diamètre : aucun secteur caché
    for t, suivant in zip(traces, traces[1:]):
        assert t["arrivee"] == suivant["depart"]                               # parts jointives
    # épaisseur : rayon intérieur = trou × rayon (holeRatio 0,5)
    xi, yi = traces[0]["interieur"]
    assert abs(math.hypot(xi - cx, yi - cy) - 0.5 * r) < 1e-6


def test_valeurs_nulles_absentes_et_somme_nulle(ops):
    rendu = rendre(ops, demi_anneau(ops, (None, 30, 0)))
    assert len(rendu["paths"]) == 1                                            # une seule part dessinée, en demi-cercle
    t = points_trace(rendu["paths"][0])
    assert abs(t["depart"][1] - t["arrivee"][1]) < 1e-6 and t["depart"][0] < t["arrivee"][0]
    vide = rendre(ops, demi_anneau(ops, (None, 0, 0)))
    assert vide["paths"] == [] and vide["circles"] == 0 and vide["empty"] == "Aucune donnée à afficher"


def test_tres_petite_proportion_conservee_sans_gonflement(ops):
    rendu = rendre(ops, demi_anneau(ops, (1e-6, 1, 1)))
    traces, cx, cy, r, angle = geometrie(rendu)
    assert len(traces) == 3
    part = (angle(traces[0]["arrivee"]) - angle(traces[0]["depart"])) / math.pi
    assert abs(part - 1e-6 / (2 + 1e-6)) < 1e-9


@pytest.mark.parametrize("largeur, hauteur", [(0.4, 0.4), (0.9, 0.15), (0.12, 0.8), (0.05, 0.05)])
def test_redimensionnement_reste_dans_le_cadre(ops, largeur, hauteur):
    rendu = rendre(ops, demi_anneau(ops, (35, 40, 25), largeur=largeur, hauteur=hauteur))
    traces, cx, cy, r, angle = geometrie(rendu)
    assert cx - r >= -1e-6 and cx + r <= rendu["w"] + 1e-6
    assert cy - r >= -1e-6 and cy <= rendu["h"] + 1e-6


def test_etiquettes_pourcentage_sur_le_total_visible(ops):
    rendu = rendre(ops, demi_anneau(ops, (35, 40, 25), etiquettes={"show": True, "content": "percent", "position": "auto"}))
    assert [re.sub(r"\s", " ", x) for x in rendu["labels"]] == ["35 %", "40 %", "25 %"]   # pas 17,5 % (aucune part cachée)
    valeurs = rendre(ops, demi_anneau(ops, (0.35, 0.4, 0.25), etiquettes={"show": True, "content": "value", "position": "outsideEnd",
                                                                    "format": {"kind": "number", "decimals": 2, "currency": None}}))
    assert [re.sub(r"\s", " ", x) for x in valeurs["labels"]] == ["0,35", "0,40", "0,25"]


def test_anneau_complet_inchange(ops):
    el = demi_anneau(ops, (35, 40, 25))
    del el["style"]["pie"]["arc"]
    rendu = rendre(ops, el)
    assert not rendu["half"] and len(rendu["paths"]) == 3
    n = [float(x) for x in re.findall(NOMBRE, rendu["paths"][0])]
    # anneau complet, angle 0 : la première part part de midi (même x que le centre, au-dessus)
    traces = [points_trace(d) for d in rendu["paths"]]
    assert traces[-1]["arrivee"] == pytest.approx(traces[0]["depart"], abs=1e-6)   # le cercle se referme
    assert n[0] == pytest.approx(rendu["w"] / 2, abs=1e-6)
