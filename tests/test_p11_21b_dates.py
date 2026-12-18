"""P11-21B : dates internes et refus d'une observation financière sur une règle calendaire."""
import subprocess
import sys
from pathlib import Path

import pytest

from trame.regles_dates import date_demandee
from trame.export_formats import format_date_motif
from trame.poc2 import _regle_champ
from trame.pit import automatisations


def test_calendrier_paris_et_bissextile():
    assert date_demandee({"kind": "calendar", "direction": "present"}, "2026-11-18")["date"] == "2026-11-18"
    assert date_demandee({"kind": "calendar", "direction": "past", "n": 1, "unit": "weeks"}, "2026-11-18")["date"] == "2026-11-11"
    assert date_demandee({"kind": "calendar", "direction": "future", "n": 1, "unit": "months"}, "2026-11-18")["date"] == "2026-12-18"
    assert date_demandee({"kind": "calendar", "direction": "future", "n": 1, "unit": "years"}, "2024-02-29")["date"] == "2025-02-28"
    assert date_demandee({"kind": "calendar", "direction": "past", "n": 1, "unit": "years"}, "2024-02-29")["date"] == "2023-02-28"
    assert date_demandee({"kind": "fixed", "date": "2020-01-15"}, "2026-11-18")["date"] == "2020-01-15"




def test_formats_et_contrat():
    assert format_date_motif("2026-11-18", "dddd d mmmm yyyy") == "mercredi 18 novembre 2026"
    assert format_date_motif("2026-11-18", "d mmm yyyy") == "18 nov. 2026"
    erreurs = []
    _regle_champ({"kind": "calendar", "direction": "present"}, "c", erreurs.append)
    _regle_champ({"kind": "fixed", "date": "2020-01-15"}, "c", erreurs.append)
    assert erreurs == []
    projet = {"slides": [{"slideId": "s", "elements": [{"kind": "text", "elementId": "e", "content": {"paragraphs": [{"runs": [
        {"field": {"value": "2026-11-11", "format": {"kind": "date"}, "dateRule": {"kind": "calendar", "direction": "past", "n": 1, "unit": "weeks"}}},
        {"field": {"value": "2020-01-15", "format": {"kind": "date"}, "dateRule": {"kind": "fixed", "date": "2020-01-15"}}}
    ]}]}}]}]}
    etats = {x["etat"] for x in automatisations(projet, "2026-11-18")}
    assert etats == {"a_jour", "fixe"}


def test_decalage_extreme_sans_exception():
    futur = date_demandee({"kind": "calendar", "direction": "future", "n": 10000, "unit": "years"}, "2026-11-18")
    passe = date_demandee({"kind": "calendar", "direction": "past", "n": 10000, "unit": "years"}, "2026-11-18")
    assert futur == {"error": "date demandée hors limites (1900-2199)"}
    assert passe == {"error": "date demandée hors limites (1900-2199)"}
    assert "date" not in futur and "date" not in passe
    assert date_demandee({"kind": "calendar", "direction": "future", "n": 1, "unit": "months"}, "2026-11-18")["date"] == "2026-12-18"
    assert date_demandee({"kind": "fixed", "date": "2020-01-15"}, "2026-11-18")["date"] == "2020-01-15"
    assert date_demandee({"kind": "offset", "n": 10000, "unit": "years"}, "2026-11-18") == {"error": "date demandée hors limites (1900-2199)"}


def test_logique_javascript():
    root = Path(__file__).resolve().parents[1]
    import playwright
    node = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
    r = subprocess.run([str(node), str(root / "tests/p11_21b_dates.js"), str(root)], capture_output=True, encoding="utf-8", timeout=30)
    print(r.stdout)
    assert r.returncode == 0, r.stdout + r.stderr
