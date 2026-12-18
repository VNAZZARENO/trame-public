"""P10-21 — moteur d'application des thèmes (tests/p10_21_theme_apply.js, Node, sans navigateur) puis PARITÉ du contrat Python (trame/poc2.py) :
les éléments produits par le moteur JS sont valides côté serveur ; une trace corrompue ou d'un autre type d'objet est refusée des deux côtés."""
import json
import subprocess
import sys
from pathlib import Path

import playwright

from trame import poc2

RACINE = Path(__file__).resolve().parents[2]


def erreurs(el):
    out = []
    poc2.erreurs_element(el, out.append)
    return out


def test_p10_21_moteur_et_parite_python(tmp_path):
    node = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
    sortie = tmp_path / "elements.json"
    r = subprocess.run([str(node), str(RACINE / "tests" / "p10_21_theme_apply.js"), RACINE.as_posix(), str(sortie)], capture_output=True, text=True, timeout=120, encoding="utf-8")
    assert r.returncode == 0 and "TOUT PASSE" in r.stdout, r.stdout + r.stderr
    produits = json.loads(sortie.read_text(encoding="utf-8"))
    assert len(produits["valides"]) == 6   # t1, manuel, A puis B, fusion, graphique A, graphique A puis B
    traces = [el for el in produits["valides"] if el["style"].get("appliedTheme") is not None]
    assert len(traces) == 5   # tous sauf « A puis B » : B sans styles de cellule ne laisse aucune trace (base P5-04)
    for el in produits["valides"]:
        assert erreurs(el) == [], (el["kind"], erreurs(el))
    for el in produits["invalides"]:
        assert any("appliedTheme" in e for e in erreurs(el)), erreurs(el)
    # ancien objet sans trace : inchangé côté contrat (extension facultative)
    sans = json.loads(json.dumps(traces[0]))
    del sans["style"]["appliedTheme"]
    assert erreurs(sans) == []
    # Contre-audit V108 : chemins de trace en liste blanche — chaque attaque refusée côté Python comme côté JS ; même verdict chemin par chemin
    assert len(produits["attaques"]) == 2 + 21 + 10
    for el in produits["attaques"]:
        assert any("appliedTheme" in e for e in erreurs(el)), (el["style"]["appliedTheme"]["owned"][-1], erreurs(el))
    assert len(produits["chemins"]) == 3 + 15 + 21 + 10 + 6 + 3
    for c in produits["chemins"]:
        assert bool(poc2.chemin_theme_autorise(c["k"], c["p"])) is c["js"], c
    assert sum(c["js"] for c in produits["chemins"]) == 18   # seuls les chemins de style attendus sont autorisés


def test_p10_21_trace_axe_min_refusee_python():
    """Reproduction exacte du contre-audit côté serveur : une trace « possédant » axisY.min est refusée, pas seulement côté navigateur."""
    trace = {"kind": "chart", "id": "theme-a", "owned": [{"p": ["seriesStyles", "s1", "color"], "h": False, "v": "#111111"},
                                                        {"p": ["axisY", "min"], "h": True, "o": 55, "v": 90}]}
    out = []
    poc2._controler_theme_applique(trace, "chart", out.append)
    assert out == ["style.appliedTheme.owned[1].p : chemin de style non autorisé pour un thème"]
    proto = {"kind": "chart", "id": "theme-a", "owned": [{"p": ["__proto__", "__proto__"], "h": True, "o": {}, "v": None}]}
    out = []
    poc2._controler_theme_applique(proto, "chart", out.append)
    assert out and "non autorisé" in out[0]
