"""Grammaire d'APERÇU et calculs purs ; aucun contrat de formule n'est activé."""
from decimal import Decimal
import re

import pytest


@pytest.fixture(scope="module")
def preview(contrat):
    contrat.add_script_tag(url="/static/js/atelier/formula-preview.js")
    return contrat


def calculate(page, expression, cells=None):
    return page.evaluate("([expr,cells]) => DeckMaker.formulaPreview.calculate(expr, r => cells[r.address])", [expression, cells or {}])


@pytest.mark.parametrize("expression, expected", [
    ("=2+3*4", 14), ("=(2+3)*4", 20), ("=10/4-1", 1.5),
    ("=2^3", 8), ("=(-2)^2", 4), ("=-(2^2)", -4),
    ("=2^(3^2)", 512), ("=(2^3)^2", 64), ("=2^(-2)", .25),
    ("=1,5+.5", 2), ("=--3", 3), ("=0", 0),
])
def test_arithmetic(preview, expression, expected):
    result = calculate(preview, expression)
    assert result["ok"], result
    assert result["value"]["number"] == expected
    assert result["value"]["mode"] == "preview"


def test_references_and_multiple_dependencies(preview):
    result = calculate(preview, "=($B$2-A1)/(C$3+$A1)", {"A1": 100, "B2": 110, "C3": 100})
    assert result["ok"], result
    assert result["value"]["number"] == .05
    assert result["value"]["dependencies"] == ["B2", "A1", "C3"]
    changed = calculate(preview, "=A1+B2", {"A1": 7, "B2": 9})
    assert changed["value"]["number"] == 16


def test_decimal_precision_independent_oracle(preview):
    obtained = calculate(preview, "=105/100-1")["value"]["number"]
    expected = Decimal(105) / Decimal(100) - 1
    assert abs(Decimal(str(obtained)) - expected) < Decimal("1e-14")


@pytest.mark.parametrize("expression, kind", [
    ("=1/0", "DIVISION"), ("=0/0", "DIVISION"), ("=0^0", "DOMAIN"),
    ("=(-1)^0.5", "DOMAIN"), ("=10^400", "DOMAIN"),
    ("=-2^2", "SYNTAX"), ("=2^3^2", "SYNTAX"),
    ("=A0", "SYNTAX"), ("=XFE1", "REFERENCE"), ("=A1048577", "REFERENCE"),
    ("=1+", "SYNTAX"), ("=(1+2", "SYNTAX"), ("=1 2", "SYNTAX"),
    ("=A1:A2+1", "TYPE"), ("=", "SYNTAX"), ("1+2", "SYNTAX"),
])
def test_explicit_errors(preview, expression, kind):
    result = calculate(preview, expression)
    assert not result["ok"] and result["error"]["kind"] == kind, result


@pytest.mark.parametrize("value, kind", [(None, "EMPTY"), ("", "EMPTY"), ("105,25", "TYPE"), (True, "TYPE")])
def test_empty_and_text_never_coerced(preview, value, kind):
    result = calculate(preview, "=A1+1", {"A1": value})
    assert result["error"]["kind"] == kind


def test_reference_outside_supplied_table(preview):
    assert calculate(preview, '=Z999+1')['error']['kind'] == 'REFERENCE'


@pytest.mark.parametrize("payload", [
    '=alert(1)', '=globalThis', '=window.location', '=fetch("https://example.invalid")',
    '=constructor.constructor("alert(1)")()', '=__proto__', '=A1["value"]',
    '=import("x")', '=(()=>7)()', '=<img src=x onerror=alert(1)>',
    '=1;alert(1)', '=eval("2+2")', '=new Function("return 1")()',
    '=SOMME(A1:A2)', '=Sheet1!A1', '=A1=7', '=1/*x*/+2',
])
def test_injection_and_unapproved_functions_rejected(preview, payload):
    before = preview.evaluate("() => [Object.keys(window).length, document.body.innerHTML]")
    result = calculate(preview, payload)
    assert not result["ok"], payload
    assert preview.evaluate("() => [Object.keys(window).length, document.body.innerHTML]") == before


def test_limits_and_range_ast(preview):
    for expression in ["=" + "1" * 4096, "=" + "(" * 65 + "1" + ")" * 65,
                       "=" + "-" * 66 + "1", "=" + "1+" * 1100 + "1"]:
        result = calculate(preview, expression)
        assert result["error"]["kind"] == "LIMIT", result
    result = preview.evaluate("() => DeckMaker.formulaPreview.parse('=$A1:B$3')")
    assert result["ok"] and result["value"]["kind"] == "range"
    assert result["value"]["first"]["absoluteColumn"]
    assert result["value"]["last"]["absoluteRow"]


def test_source_has_no_code_execution_or_network(preview):
    from pathlib import Path
    code = (Path(__file__).resolve().parents[2] / "static/js/atelier/formula-preview.js").read_text(encoding="utf-8")
    assert not re.search(r"\beval\s*\(|\bnew\s+Function\s*\(|\bfetch\s*\(|XMLHttpRequest", code)
