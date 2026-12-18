"""P11-38 — marges horizontales artificielles des courbes temporelles (11 - PHASE 11.md, bug « marge horizontale indésirable »).

Cause : chart-render.js › drawXY ajoutait un retrait `inset` = min(largeur / 6, 1,8 × police) avant la première et après la dernière observation
de toute courbe / aire (axe de dates compris). Correctif : aucun retrait sur un axe de dates SANS colonne ; colonnes, combinés (au moins une colonne),
catégories textuelles et observation unique inchangés. Export natif : c:crossBetween « midCat » sur l'axe de valeurs dans les mêmes cas, « between » sinon.

Oracles : (1) coordonnées numériques (pt) du vrai chart-render.js dans Chromium sans interface, sous le verrou navigateur commun ;
(2) XML réel d'un export PPTX (API /export.pptx). Données synthétiques uniquement. Fidélité visuelle PowerPoint : NON vérifiée ici (pas de PowerPoint).
"""
import datetime as dt
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
from p11_38_banc import mesurer, verrou_navigateur
from p11_38_cas import cas, MENSUELLES, IRREGULIERES, LONGUE, COURTE
from test_p11_30_fidelite_graphiques import chart, exporter

EPS = 0.01


@pytest.fixture(scope="module")
def mesures():
    c = cas()
    with verrou_navigateur():
        m = mesurer(list(c.values()))
    return dict(zip(c.keys(), m))


def jour(d):
    return dt.date.fromisoformat(d).toordinal()


@pytest.mark.parametrize("nom", ["courbe_simple", "dates_irregulieres", "aire", "axe_par_observation", "axe_secondaire"])
def test_extremites_aux_bords_de_la_zone_de_trace(mesures, nom):
    m = mesures[nom]
    for cle, s in m["series"].items():
        assert abs(s["first"][0] - m["plot"]["L"]) < EPS, (nom, cle, s["first"], m["plot"])
        assert abs(s["last"][0] - m["plot"]["R"]) < EPS, (nom, cle, s["last"], m["plot"])


def test_espacement_proportionnel_aux_dates_reelles(mesures):
    m = mesures["dates_irregulieres"]
    pl, pts = m["plot"], m["series"]["A"]["pts"]
    j = [jour(d) for d, _ in IRREGULIERES]
    for (x, _), jj in zip(pts, j):
        assert abs(x - (pl["L"] + (jj - j[0]) / (j[-1] - j[0]) * (pl["R"] - pl["L"]))) < EPS
    pas = [b[0] - a[0] for a, b in zip(pts, pts[1:])]
    assert pas[0] < pas[1] / 5   # 4 jours contre 42 : l'écart réel est conservé (jamais équidistant)


def test_series_a_historiques_differents_non_etirees(mesures):
    m = mesures["historiques_differents"]
    pl = m["plot"]
    j0, j1 = jour(LONGUE[0][0]), jour(LONGUE[-1][0])
    a, b = m["series"]["A"], m["series"]["B"]
    assert abs(a["first"][0] - pl["L"]) < EPS and abs(a["last"][0] - pl["R"]) < EPS      # la plus longue couvre le domaine
    for serie, obs in ((a, LONGUE), (b, COURTE)):
        for (x, _), (d, _v) in zip(serie["pts"], obs):
            assert abs(x - (pl["L"] + (jour(d) - j0) / (j1 - j0) * (pl["R"] - pl["L"]))) < EPS   # même échelle de dates pour toutes les séries
    assert b["first"][0] > pl["L"] + 100 and b["last"][0] < pl["R"] - 50                # la série courte n'est pas étirée


def test_observation_unique_centree(mesures):
    m = mesures["observation_unique"]
    assert abs(m["series"]["A"]["first"][0] - (m["plot"]["L"] + m["plot"]["R"]) / 2) < EPS


@pytest.mark.parametrize("nom", ["colonnes", "combine"])
def test_colonnes_et_combines_gardent_leur_espacement(mesures, nom):
    m = mesures[nom]
    pl = m["plot"]
    for s in m["series"].values():
        assert s["first"][0] - pl["L"] > 20 and pl["R"] - s["last"][0] > 20          # colonnes jamais coupées : marge d'au moins une demi-colonne
    # valeurs exactes de la version précédente (V158) : première / dernière graduation à 64,94 / 536,87 pt
    assert abs(m["ticks"][0]["x"] - 64.94) < EPS and abs(m["ticks"][-1]["x"] - 536.87) < EPS


def test_categories_textuelles_inchangees(mesures):
    s = mesures["categories_texte"]["series"]["A"]
    assert abs(s["first"][0] - 43.09) < EPS and abs(s["last"][0] - 553.67) < EPS      # retrait historique conservé (valeurs V158)


def test_bornes_personnalisees_respectees(mesures):
    m = mesures["bornes_personnalisees"]
    pl, s = m["plot"], m["series"]["A"]
    j0, j1 = jour("2024-01-01"), jour("2024-07-31")          # le domaine EST [min ; max] : il occupe toute la zone de tracé
    for (x, _), (d, _v) in zip(s["pts"], MENSUELLES):
        assert abs(x - (pl["L"] + (jour(d) - j0) / (j1 - j0) * (pl["R"] - pl["L"]))) < EPS
    assert s["first"][0] > pl["L"] and s["last"][0] < pl["R"]


@pytest.mark.parametrize("nom", ["courbe_simple", "historiques_differents", "axe_par_observation", "aire"])
def test_libelles_des_extremites_restent_dans_le_graphique(mesures, nom):
    m = mesures[nom]
    assert m["xlabels"], nom
    for lab in m["xlabels"]:
        assert lab["x0"] >= -0.01 and lab["x1"] <= m["W"] + 0.01, (nom, lab, m["W"])   # jamais rognés par le cadre du graphique
    assert m["xlabels"][-1]["anchor"] == "end"                                         # dernier libellé aligné sur le bord droit du tracé


# --------------------------------------------------------------------- export PowerPoint natif
def croisement(xml):
    return xml.xpath(".//c:valAx/c:crossBetween/@val")


@pytest.mark.parametrize("genre,axe_x,attendu", [
    ("line", {"timeScale": "time", "labelFormat": "monthYear"}, "midCat"),          # axe de dates natif
    ("line", {"timeScale": "index", "labelFormat": "monthYear"}, "midCat"),         # axe par observation (dates réelles)
    ("line", {"timeScale": "index"}, "midCat"),
    ("area", {"timeScale": "time", "labelFormat": "monthYear"}, "midCat"),
    ("column", {"timeScale": "time", "labelFormat": "monthYear"}, "between"),       # colonnes : demi-intervalle nécessaire
    ("column", {"timeScale": "index", "labelFormat": "monthYear"}, "between"),
])
def test_export_croisement_des_axes(tmp_path, genre, axe_x, attendu):
    pts = [("2026-01-31", 1.0), ("2026-02-28", 2.0), ("2026-03-31", 1.5)]
    r, m, _ = chart(tmp_path, pts, genre=genre, axe_x=axe_x, nom=f"{genre}{axe_x['timeScale']}")
    xml, _ = exporter(r, m)
    assert croisement(xml) == [attendu]


def test_export_combine_colonnes_conserve_between(tmp_path):
    pts = [("2026-01-31", 1.0), ("2026-02-28", 2.0), ("2026-03-31", 1.5)]
    r, m, ch = chart(tmp_path, pts, genre="column", series=[pts, [(d, v + 1) for d, v in pts]], styles_series={"s2": {"chartType": "line"}}, nom="comb")
    xml, _ = exporter(r, m)
    assert set(croisement(xml)) == {"between"}


def test_export_observation_unique_et_categories_inchangees(tmp_path):
    r, m, _ = chart(tmp_path, [("2026-01-31", 1.0)], genre="line", nom="unique")
    xml, _ = exporter(r, m)
    assert croisement(xml) == ["between"]                                            # observation unique : centrée comme dans TRAME
    r, m, _ = chart(tmp_path, [("T1", 1.0), ("T2", 2.0), ("T3", 1.5)], genre="line", kind="category", axe_x={}, nom="cat")
    xml, _ = exporter(r, m)
    assert croisement(xml) == ["between"]


def test_export_courbe_donnees_et_axes_inchanges(tmp_path):
    pts = [("2026-01-31", 1.0), ("2026-02-28", 2.0), ("2026-03-31", 1.5)]
    r, m, _ = chart(tmp_path, pts, genre="line", nom="donnees")
    xml, _ = exporter(r, m)
    assert [float(v) for v in xml.xpath(".//c:ser[1]/c:val//c:v/text()")] == [1.0, 2.0, 1.5]
    assert xml.xpath(".//c:dateAx") and not xml.xpath(".//c:catAx")                   # l'axe temporel reste temporel
    assert xml.xpath(".//c:valAx/c:scaling/c:min") and xml.xpath(".//c:valAx/c:majorUnit")   # échelle Y résolue (P11-30) conservée
