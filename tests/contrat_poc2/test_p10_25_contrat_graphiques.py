"""P10-25 — extensions FACULTATIVES du contrat de période d'une série de graphique (arbitrage du 23/11) : dateRule.end (fin relative)
et binding.frequency. Parité contrats.js (exécuté par Node, sans navigateur) / trame/projets.py. Anciens projets inchangés."""
from __future__ import annotations

import copy
import json
import subprocess
import sys
from pathlib import Path

import playwright
import pytest

from trame import projets
from test_p9_07_contrat_periode import _base, _liaison, _regle

RACINE = Path(__file__).resolve().parents[2]
NODE = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
JS = """global.window = global; global.DeckMaker = {};
require(process.argv[process.argv.length - 1] + '/static/js/atelier/contrats.js');
let s = ''; process.stdin.on('data', d => s += d); process.stdin.on('end', () => {
  const out = JSON.parse(s).map(p => DeckMaker.utils.validateProject(p)); process.stdout.write(JSON.stringify(out)); });"""


def js_valider(projets_json):
    r = subprocess.run([str(NODE), "-e", JS, "--", RACINE.as_posix()], input=json.dumps(projets_json), capture_output=True, text=True, timeout=120, encoding="utf-8")
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)


OFF = lambda n, u: {"kind": "offset", "n": n, "unit": u}  # noqa: E731
CAS = [
    ("historique sans extension", _regle(OFF(5, "years")), True),
    ("fin relative 1 an", _regle(dict(OFF(5, "years"), end=OFF(1, "years"))), True),
    ("YTD + fin relative", _regle({"kind": "ytd", "end": OFF(3, "days")}), True),
    ("fréquence hebdomadaire", _regle(OFF(1, "years"), frequency="weekly"), True),
    ("fréquence source + fin relative", _regle(dict(OFF(3, "months"), end=OFF(10, "days")), frequency="source"), True),
    ("période fixe + fréquence", _regle({"kind": "fixed", "date": "2024-01-31", "reference": "2025-12-31"}, frequency="quarterly"), True),
    ("fin relative + fin fixe", _regle(dict(OFF(5, "years"), end=OFF(1, "years"), reference="2025-12-31")), False),
    ("fin relative sur début fixe", _regle({"kind": "fixed", "date": "2024-01-31", "end": OFF(1, "years")}), False),
    ("fin relative nulle", _regle(dict(OFF(5, "years"), end=OFF(0, "days"))), False),
    ("fin relative décimale", _regle(dict(OFF(5, "years"), end=OFF(1.5, "years"))), False),
    ("fin relative unité inconnue", _regle(dict(OFF(5, "years"), end=OFF(1, "weeks"))), False),
    ("fin relative clé en trop", _regle(dict(OFF(5, "years"), end=dict(OFF(1, "years"), x=1))), False),
    ("fin relative kind fixed", _regle(dict(OFF(5, "years"), end={"kind": "fixed", "date": "2025-01-01"})), False),
    ("fréquence inconnue", _regle(OFF(1, "years"), frequency="hourly"), False),
    ("fréquence sans période", _regle(None, frequency="monthly"), False),
]


def test_parite_python_js_extensions_p10_25():
    entrees, bids = [], []
    for _, modifier, _ in CAS:
        p, bid = _base()
        modifier(p, bid)
        entrees.append(p)
        bids.append(bid)
    js = js_valider(copy.deepcopy(entrees))
    for (nom, _, valide), p, r, bid in zip(CAS, entrees, js, bids):
        py = projets.erreurs(copy.deepcopy(p))
        assert r["ok"] is valide, (nom, r["errors"])
        assert (not py) is valide, (nom, py)
        if not valide:
            assert any("liaison " + bid in e for e in r["errors"]) and any("liaison " + bid in e for e in py), (nom, r["errors"], py)


def test_frequence_reservee_aux_series_de_graphique():
    p, bid = _base()
    for slide in p["slides"]:
        for el in slide["elements"]:
            if el["kind"] == "table":
                for b in el["bindings"]:
                    if b["role"] == "cell":
                        b.update(seriesId="fixture_taux|ZZTX10 XX|YIELD", universeId="fixture_taux", dateRule={"kind": "report"}, frequency="monthly")
                        assert projets.erreurs(copy.deepcopy(p)) and not js_valider([copy.deepcopy(p)])[0]["ok"]
                        return
    pytest.skip("poc2_complet sans cellule reliable")
