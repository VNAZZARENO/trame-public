"""P11-38 : cas synthétiques communs au banc de mesure et aux tests (aucune donnée réelle)."""
from p11_38_banc import element

MENSUELLES = [("2024-01-31", 10.0), ("2024-02-29", 12.5), ("2024-03-31", 11.0), ("2024-04-30", 14.0), ("2024-05-31", 13.0), ("2024-06-30", 15.5)]
LONGUE = [("2023-01-31", 8.0), ("2023-04-30", 9.5), ("2023-07-31", 7.0), ("2023-10-31", 11.0), ("2024-01-31", 12.0), ("2024-06-30", 15.0)]
COURTE = [("2023-10-31", 5.0), ("2024-01-31", 6.5), ("2024-03-31", 5.5)]
IRREGULIERES = [("2024-01-05", 10.0), ("2024-01-09", 11.0), ("2024-02-20", 9.0), ("2024-02-22", 12.0), ("2024-06-30", 14.0)]
TS = {"axisX": {"timeScale": "time"}}


def cas():
    c = {}
    c["courbe_simple"] = element("line", [("A", MENSUELLES)], TS)
    c["historiques_differents"] = element("line", [("A", LONGUE), ("B", COURTE)], TS)
    c["dates_irregulieres"] = element("line", [("A", IRREGULIERES)], TS)
    c["observation_unique"] = element("line", [("A", [("2024-03-31", 10.0)])], TS)
    c["colonnes"] = element("column", [("A", MENSUELLES)], TS)
    c["combine"] = element("column", [("A", MENSUELLES), ("B", [(d, v * 0.8) for d, v in MENSUELLES])], {**TS, "seriesStyles": {"B": {"chartType": "line"}}})
    c["bornes_personnalisees"] = element("line", [("A", MENSUELLES)], {"axisX": {"timeScale": "time", "min": "2024-01-01", "max": "2024-07-31"}})
    c["axe_par_observation"] = element("line", [("A", MENSUELLES)], {"axisX": {"timeScale": "index"}})
    c["aire"] = element("area", [("A", MENSUELLES)], TS)
    c["axe_secondaire"] = element("line", [("A", MENSUELLES), ("B", [(d, v * 100) for d, v in MENSUELLES])],
                                  {**TS, "seriesStyles": {"B": {"axis": "secondary"}}, "axisY2": {"show": True}})
    c["categories_texte"] = element("line", [("A", [("T1", 1.0), ("T2", 2.0), ("T3", 1.5)])], {}, x_kind="text")
    return c
