"""P9-07 — période enregistrée d'une série de graphique (dateRule de sa liaison) : l'export PowerPoint natif est inchangé.

La période ne sert qu'à LIRE les points du DataLoader dans TRAME ; les points mis en cache (cachedPoints) restent la seule
source du graphique exporté. Même projet synthétique exporté avec et sans période : graphiques et classeurs identiques.
"""
from __future__ import annotations

import copy
import io

import openpyxl
from pptx import Presentation

from conftest import fixture_projet
from test_export_graphiques import sans_demi


def _graphiques(client, enregistrer, projet):
    p = enregistrer(projet)
    rep = client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 200, rep.text
    prs = Presentation(io.BytesIO(rep.content))
    def valeurs(sh):   # contenu du classeur intégré (le fichier xlsx porte des horodatages)
        ws = openpyxl.load_workbook(io.BytesIO(sh.chart.part.chart_workbook.xlsx_part.blob)).worksheets[0]
        return [[c.value for c in r] for r in ws.iter_rows()]
    return [(sh.name, sh.chart.part.blob, valeurs(sh)) for s in prs.slides for sh in s.shapes if sh.has_chart]


def _reliees(projet, periodes):
    """Chaque série de graphique (hors nuage) reliée à une série fictive ; avec periodes : une période P9-07 différente."""
    regles = [{"kind": "offset", "n": 3, "unit": "years"}, {"kind": "ytd"}, {"kind": "fixed", "date": "2025-01-31", "reference": "2025-12-31"},
              {"kind": "offset", "n": 6, "unit": "months", "reference": "2026-06-30"}]
    n = 0
    for s in projet["slides"]:
        for e in s["elements"]:
            if e["kind"] != "chart" or e["content"].get("chartType") == "scatter":
                continue
            for serie in e["content"].get("series") or []:
                b = next(x for x in e["bindings"] if x["bindingId"] == serie["bindingId"])
                if b.get("performance"):
                    continue
                b.update(seriesId="fixture_fonds|ZZF01 XX|NAV", universeId="fixture_fonds")
                if periodes:
                    b["dateRule"] = regles[n % len(regles)]
                b.pop("observation", None)
                n += 1
    assert n >= 4
    return projet


def test_export_identique_avec_ou_sans_periode(client, enregistrer):
    base = sans_demi(fixture_projet())
    sans = _graphiques(client, enregistrer, _reliees(copy.deepcopy(base), False))
    avec = _graphiques(client, enregistrer, _reliees(copy.deepcopy(base), True))
    assert len(avec) == len(sans) == 8
    assert [x[0] for x in avec] == [x[0] for x in sans]
    assert [x[1] for x in avec] == [x[1] for x in sans]          # XML des graphiques natifs identique
    assert [x[2] for x in avec] == [x[2] for x in sans]          # classeurs intégrés identiques
