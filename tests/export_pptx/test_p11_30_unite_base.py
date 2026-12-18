"""P11-30 PATCH V150 — D1 : détermination de l'unité de base (c:baseTimeUnit) d'un axe de dates portant des colonnes.

Chaque cas est vérifié sur la valeur de unite_base() ET sur un VRAI export PPTX (XML du graphique + valeurs + classeur embarqué).
Critères (justification dans trame/export_graphiques.py › unite_base) : une unité n'est retenue que si chaque observation
tombe à au plus 5 jours de l'anniversaire calendaire de la précédente (quantième borné à la fin du mois), après un nombre
entier de mois ou d'années. Sinon « days ».
"""
import datetime as dt

import pytest

from test_p11_30_fidelite_graphiques import chart, exporter, cache, classeur
from test_p10_11_import_echelle import serie_excel
from trame.export_graphiques import unite_base

TEMPS = {"timeScale": "time", "labelFormat": "monthYear"}


def obs(*dates):
    return [(d, float(i + 1)) for i, d in enumerate(dates)]


CAS = [
    # --- les quatre cas reproduits indépendamment par le contre-audit (V148 : years / years / months / months) ---
    ("audit-31dec-01jan", obs("2025-12-31", "2026-01-01"), "days"),
    ("audit-31dec-31jan", obs("2025-12-31", "2026-01-31"), "months"),
    ("audit-31jan-01fev", obs("2026-01-31", "2026-02-01"), "days"),
    ("audit-bug-utilisateur", obs("2026-09-30", "2026-10-30", "2026-11-30"), "months"),
    # --- franchissements de mois et d'année ---
    ("fins-de-mois-sur-2-annees", obs("2025-11-30", "2025-12-31", "2026-01-31"), "months"),
    ("jours-sur-2-annees", obs("2025-12-30", "2026-01-02"), "days"),
    # --- février et années bissextiles ---
    ("fevrier-bissextile-mensuel", obs("2024-01-31", "2024-02-29", "2024-03-31"), "months"),
    ("fevrier-28-29-annuel", obs("2023-02-28", "2024-02-29"), "years"),
    ("29-fevrier-anniversaire-borne", obs("2024-02-29", "2025-02-28", "2026-02-28"), "years"),
    ("28-29-fevrier-quotidien", obs("2024-02-28", "2024-02-29"), "days"),
    ("30-borne-a-fin-fevrier", obs("2023-01-30", "2023-02-28", "2023-03-30"), "months"),
    # --- fins de mois, trimestriel (pas d'unité trimestre en OOXML : mois), annuel, périodes manquantes ---
    ("mensuel-fins-de-mois", obs("2026-01-31", "2026-02-28", "2026-03-31", "2026-04-30"), "months"),
    ("mensuel-mois-manquants", obs("2026-01-31", "2026-02-28", "2026-05-31"), "months"),
    ("trimestriel", obs("2026-03-31", "2026-06-30", "2026-09-30", "2026-12-31"), "months"),
    ("annuel", obs("2023-12-31", "2024-12-31", "2025-12-31"), "years"),
    ("annuel-annee-manquante", obs("2023-12-31", "2025-12-31"), "years"),
    ("mensuel-meme-jour", obs("2026-01-15", "2026-02-15", "2026-04-15"), "months"),
    # --- dates irrégulières, hebdomadaire, deux observations dans un mois ---
    ("irregulier-meme-mois", obs("2026-01-05", "2026-01-12", "2026-03-02"), "days"),
    # V232 : 15/01, 20/02, 03/05 (36 j puis 72 j). Le mois civil les espace de 1 puis 3 mois. L'anniversaire calendaire est manqué de 17 jours → jours.
    ("irregulier-jours-differents", obs("2026-01-15", "2026-02-20", "2026-05-03"), "days"),
    ("v232-58-puis-25", obs("2026-01-01", "2026-02-28", "2026-03-25"), "days"),
    ("v232-730-puis-365", obs("2024-01-01", "2025-12-31", "2026-12-31"), "days"),
    ("v232-derive", obs("2026-01-10", "2026-02-28", "2026-04-05"), "days"),
    ("v232-mars-court", obs("2026-01-15", "2026-03-01", "2026-04-15"), "days"),
    ("v232-bissextile-irregulier", obs("2024-01-01", "2024-02-28", "2024-03-25"), "days"),
    # 12 mois puis 7 mois, tous deux sur l'anniversaire : les pas en jours suivent les pas en mois → mois
    ("v232-pas-inegaux-calendaires", obs("2020-06-30", "2021-06-30", "2022-01-31"), "months"),
    ("fins-de-mois-ouvrees", obs("2025-05-30", "2025-06-30", "2025-07-31", "2025-08-29", "2026-02-27"), "months"),
    ("ecart-16-jours", obs("2026-01-20", "2026-02-05", "2026-03-20"), "days"),
    ("hebdomadaire", obs("2026-01-05", "2026-01-12", "2026-01-19"), "days"),
    ("deux-dans-un-mois", obs("2026-01-15", "2026-01-31", "2026-02-28"), "days"),
    # --- dates dupliquées, observation unique : aucune fréquence déductible → jours (P10-11 inchangé) ---
    ("dates-dupliquees", [("2026-01-31", 1.0), ("2026-01-31", 2.0), ("2026-02-28", 3.0)], "days"),
    ("observation-unique", obs("2026-09-30"), "days"),
]


@pytest.mark.parametrize("nom,pts,unite", CAS, ids=[c[0] for c in CAS])
def test_unite_de_base_et_export_reel(tmp_path, nom, pts, unite):
    dates = [x for x, _ in pts]
    assert unite_base(dates, TEMPS) == unite                                   # fonction pure
    r, m, _ = chart(tmp_path, pts, axe_x=TEMPS, nom=nom[:20])
    xml, wb = exporter(r, m, "unite_" + nom)                                   # export PPTX réel
    assert xml.xpath(".//c:dateAx/c:baseTimeUnit/@val") == [unite] and not xml.xpath(".//c:catAx")
    assert [float(v) for v in cache(xml, 0, "val")] == [y for _, y in pts]    # valeurs exactes, aucune observation ajoutée ni retirée
    assert [int(float(v)) for v in cache(xml, 0, "cat")] == [serie_excel(dt.date.fromisoformat(x)) for x in dates]   # dates natives
    assert [l[1] for l in classeur(wb)[1:]] == [y for _, y in pts] and all(isinstance(l[0], dt.datetime) for l in classeur(wb)[1:])


TICKS = [  # graduations choisies par l'utilisateur : l'unité de base n'est jamais plus grande
    ("graduation-jours-sur-mensuel", obs("2026-09-30", "2026-10-30", "2026-11-30"), {"majorStep": 7, "majorUnit": "days"}, "days"),
    ("graduation-mois-sur-annuel", obs("2023-12-31", "2024-12-31", "2025-12-31"), {"majorStep": 3, "majorUnit": "months"}, "months"),
    ("graduation-annees-sur-mensuel", obs("2026-09-30", "2026-10-30", "2026-11-30"), {"majorStep": 1, "majorUnit": "years"}, "months"),
    ("graduation-secondaire-jours", obs("2026-09-30", "2026-10-30", "2026-11-30"), {"majorStep": 1, "majorUnit": "months", "minorStep": 15, "minorUnit": "days"}, "days"),
]


@pytest.mark.parametrize("nom,pts,ticks,unite", TICKS, ids=[c[0] for c in TICKS])
def test_graduations_manuelles_plafonnent_l_unite(tmp_path, nom, pts, ticks, unite):
    axe = {**TEMPS, "ticks": ticks}
    assert unite_base([x for x, _ in pts], axe) == unite
    r, m, _ = chart(tmp_path, pts, axe_x=axe, nom=nom[:20])
    xml, _ = exporter(r, m, "ticks_" + nom)
    assert xml.xpath(".//c:dateAx/c:baseTimeUnit/@val") == [unite]
    assert xml.xpath(".//c:dateAx/c:majorUnit/@val") == [str(ticks["majorStep"])]    # réglage de l'utilisateur écrit tel quel


def test_courbes_et_aires_restent_en_jours(tmp_path):
    for genre in ("line", "area"):
        r, m, _ = chart(tmp_path, obs("2026-09-30", "2026-10-30", "2026-11-30"), genre, axe_x=TEMPS, nom="c_" + genre)
        assert exporter(r, m)[0].xpath(".//c:dateAx/c:baseTimeUnit/@val") == ["days"]


def test_courbe_voisine_garde_l_unite_jour(tmp_path):
    """V231 : 31/01, 01/02 et 31/03 ne peuvent pas partager une unité mois (PowerPoint les espace alors d'un mois).
    V230 échoue ici : il écrivait months à partir des seules colonnes. Valeurs et dates inchangées."""
    cols = obs("2026-01-31", "2026-02-28", "2026-03-31")
    ligne = [("2026-01-31", 10.0), ("2026-02-01", 11.0), ("2026-03-31", 12.0)]
    r, m, _ = chart(tmp_path, cols, series=[cols, ligne], styles_series={"s2": {"chartType": "line"}}, nom="combo")
    xml, _ = exporter(r, m, "combo_courbe_voisine")
    assert xml.xpath(".//c:barChart") and xml.xpath(".//c:lineChart") and not xml.xpath(".//c:catAx")
    assert xml.xpath(".//c:dateAx/c:baseTimeUnit/@val") == ["days"]
    assert [float(v) for v in cache(xml, 0, "val") if v is not None] == [1.0, 2.0, 3.0]
    assert [float(v) for v in cache(xml, 1, "val") if v is not None] == [10.0, 11.0, 12.0]
    couples = list(zip(cache(xml, 1, "cat"), cache(xml, 1, "val")))
    lus = [(int(float(c)), float(v)) for c, v in couples if v is not None]
    assert lus == [(serie_excel(dt.date.fromisoformat(d)), y) for d, y in ligne]
    assert any(v is None for _, v in couples)   # 28/02 n'appartient qu'aux colonnes : cellule vide, pas un zéro inventé


def test_combo_irregulier_partage_l_axe_en_jours(tmp_path):
    """V232 : colonnes et courbe sur 01/01, 28/02, 25/03. Les deux séries partagent l'axe ; l'unité reste le jour."""
    pts = obs("2026-01-01", "2026-02-28", "2026-03-25")
    r, m, _ = chart(tmp_path, pts, series=[pts, [(d, y * 10) for d, y in pts]], styles_series={"s2": {"chartType": "line"}}, nom="irr")
    xml, _ = exporter(r, m, "combo_irregulier")
    assert xml.xpath(".//c:barChart") and xml.xpath(".//c:lineChart") and not xml.xpath(".//c:catAx")
    assert xml.xpath(".//c:dateAx/c:baseTimeUnit/@val") == ["days"]
    assert [float(v) for v in cache(xml, 1, "val")] == [10.0, 20.0, 30.0]


def test_mensuel_aligne_reste_en_mois(tmp_path):
    pts = obs("2026-01-31", "2026-02-28", "2026-03-31")
    r, m, _ = chart(tmp_path, pts, series=[pts, [(d, y * 10) for d, y in pts]], styles_series={"s2": {"chartType": "line"}}, nom="aligne")
    xml, _ = exporter(r, m, "combo_aligne")
    assert xml.xpath(".//c:dateAx/c:baseTimeUnit/@val") == ["months"]
    assert [float(v) for v in cache(xml, 1, "val")] == [10.0, 20.0, 30.0]


def test_axe_secondaire_date_voisine_repasse_en_jours(tmp_path):
    cols = obs("2026-01-31", "2026-02-28", "2026-03-31")
    ligne = [("2026-01-31", 1.0), ("2026-02-01", 2.0), ("2026-03-31", 3.0)]
    y2 = {"show": True, "title": None, "min": None, "max": None, "format": {"kind": "number", "decimals": 1, "currency": None}}
    r, m, _ = chart(tmp_path, cols, series=[cols, ligne], style={"axisY2": y2},
                    styles_series={"s2": {"chartType": "line", "axis": "secondary"}}, nom="y2")
    xml, _ = exporter(r, m, "combo_axe_secondaire")
    assert set(xml.xpath(".//c:dateAx/c:baseTimeUnit/@val")) == {"days"}
    assert len(xml.xpath(".//c:valAx")) == 2
    assert [float(v) for v in cache(xml, 1, "val") if v is not None] == [1.0, 2.0, 3.0]
