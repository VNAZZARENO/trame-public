"""P9-12 (B à H) : modèle JavaScript de l'automatisation spéciale, exécuté SANS navigateur (Node fourni par Playwright),
sur les sorties RÉELLES du lecteur Excel (classeurs synthétiques v1, v2, v3) ; puis export PowerPoint natif du projet
construit par le vrai module (moteur d'export existant)."""
from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import excel_synthetique as X  # noqa: E402

from config import Settings  # noqa: E402
from trame import excel_source as E  # noqa: E402
from trame import export_service, projets  # noqa: E402

RACINE = Path(__file__).resolve().parents[1]


def _node():
    try:
        import playwright
    except ImportError:
        return None
    p = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
    return str(p) if p.exists() else None


NODE = _node()
pytestmark = pytest.mark.skipif(NODE is None, reason="Node de Playwright indisponible")


@pytest.fixture(scope="module")
def fixtures(tmp_path_factory):
    d = tmp_path_factory.mktemp("excel")
    reglages = Settings(data_dir=d / "data")
    reglages.excel_racines = {"recette": str(d)}
    sortie = {}
    for v in (1, 2, 3):
        X.reporting(d / f"R{v}.xlsx", version=v)
        res = E.lire(reglages, {"chemin": f"recette\\R{v}.xlsx"},
                     [{"type": "table", "name": "Tableau_Perf", "sheet": "Performances"},
                      {"type": "name", "name": "Plage_Perf", "sheet": "Performances", "scope": None},
                      {"type": "chart", "name": "Graphique_Perf", "sheet": "Performances"},
                      {"type": "chart", "name": "Graphique_Alloc", "sheet": "Allocation"}])
        assert all(r["ok"] for r in res["resultats"]), res
        sortie[v] = {"source": res["source"], "sha": res["empreinte"]["sha256"], "objs": [r["objet"] for r in res["resultats"]]}
    chemin = d / "fixtures.json"
    chemin.write_text(json.dumps(sortie, ensure_ascii=False), encoding="utf-8")
    return d, chemin


def _lancer(*args):
    r = subprocess.run([NODE, *map(str, args)], capture_output=True, text=True, encoding="utf-8", timeout=120)
    return r.returncode, r.stdout + r.stderr


def test_modele_creation_comparaison_conservation_verrou(fixtures):
    _, chemin = fixtures
    code, sortie = _lancer(RACINE / "tests" / "p9_12_excel_modele.js", RACINE, chemin)
    print(sortie)
    assert code == 0 and "TOUT OK" in sortie, sortie


def test_export_powerpoint_natif_sans_liaison_externe(fixtures):
    d, chemin = fixtures
    projet_json = d / "projet.json"
    code, sortie = _lancer(RACINE / "tests" / "p9_12_excel_projet_export.js", RACINE, chemin, projet_json)
    assert code == 0, sortie
    projet = json.loads(projet_json.read_text(encoding="utf-8"))
    assert projets.erreurs(projet) == []
    plan, octets, _ = export_service.preparer(Settings(data_dir=d / "data2"), projet)
    assert not plan.bloquant and octets
    from pptx import Presentation
    formes = list(Presentation(io.BytesIO(octets)).slides[0].shapes)
    tableau = next(f for f in formes if f.has_table).table
    assert (len(tableau.rows), len(tableau.columns)) == (8, 6)            # tableau agrandi, natif, éditable
    assert str(tableau.cell(2, 2).fill.fore_color.rgb) == "7030A0"      # personnalisation TRAME conservée
    graphe = next(f for f in formes if f.has_chart and "LINE" in str(f.chart.chart_type)).chart
    series = list(graphe.plots[0].series)
    assert [s.name for s in series] == ["Fonds A", "Benchmark", "Indice"]
    assert str(series[0].format.line.color.rgb) == "7030A0"             # violet TRAME malgré la couleur Excel
    assert list(series[0].values)[:2] == [100.0, 103.0]                  # valeurs actualisées
    z = zipfile.ZipFile(io.BytesIO(octets))
    xml = b"".join(z.read(n) for n in z.namelist() if n.endswith((".xml", ".rels")))
    assert b'TargetMode="External"' not in xml and not any("externalLink" in n for n in z.namelist())
    for fuite in (b"R1.xlsx", b"R2.xlsx", b"excelLink", b"axl-", str(d).encode()):
        assert fuite not in xml
