"""P10.5-13 — données synthétiques. Le contrat de calcul n'est pas assoupli."""
import subprocess
import sys
from pathlib import Path

from trame.calculations import errors

ROOT = Path(__file__).resolve().parents[1]


def test_modele_javascript():
    r = subprocess.run(["node", str(ROOT / "tests" / "p10_5_13_validation_flexible.js")], cwd=ROOT, capture_output=True, text=True)
    print(r.stdout)
    print(r.stderr)
    assert r.returncode == 0, r.stdout + r.stderr


def _perf(max_age, end_obs, start_val=100):
    return {
        "role": "cell", "seriesId": "synth|AAA|px",
        "dateRule": {"kind": "report"},
        "observation": {"requested": "2026-11-30", "observed": end_obs},
        "performance": {
            "version": "level-return-2", "startRule": {"kind": "ytd"},
            "source": {"kind": "price_level", "currency": "EUR", "distributions": "unknown", "sameSeries": True},
            "maxAgeDays": max_age, "anchor": "2026-11-30",
            "start": {"requested": "2025-12-31", "observed": "2025-12-31", "value": start_val},
            "end": {"requested": "2026-11-30", "observed": end_obs, "value": 110},
        },
    }


def test_contrat_performance_non_assoupli():
    stale = errors({"calculationContract": "trame-calc-1", "probe": _perf(7, "2026-11-20")})
    fresh = errors({"calculationContract": "trame-calc-1", "probe": _perf(7, "2026-11-27")})
    zero = errors({"calculationContract": "trame-calc-1", "probe": _perf(40, "2026-11-27", 0)})
    assert any("trop ancienne" in e for e in stale)
    assert not any("trop ancienne" in e for e in fresh)
    assert any("domaine" in e for e in zero)
