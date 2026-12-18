"""Oracles indépendants pour le calcul d'ESSAI ; aucune validation financière réelle."""
from decimal import Decimal

import pytest


POLICY = {"version": "synthetic-test-only", "dateBasis": "requested_end", "calendar": "phase5",
          "observation": "at_or_before", "initialValue": "positive", "finalValue": "nonnegative", "maxAgeDays": 7}
SOURCE = {"kind": "price_level", "currency": "SYNTHETIC", "sameSeries": True, "distributions": "excluded"}


@pytest.fixture(scope="module")
def preview(contrat):
    contrat.add_script_tag(url="/static/js/atelier/table-data.js")
    contrat.add_script_tag(url="/static/js/atelier/period-return-preview.js")
    return contrat


def calculate(page, points, period="1M", reporting="2026-09-30", **extra):
    args = {"points": points, "period": period, "reportingDate": reporting, "source": SOURCE, "policy": POLICY, **extra}
    return page.evaluate("o => DeckMaker.periodReturnPreview.calculate(o)", args)


@pytest.mark.parametrize("end, expected", [(105, ".05"), (95, "-.05"), (100, "0"), (0, "-1")])
def test_signed_simple_returns(preview, end, expected):
    result = calculate(preview, [{"date": "2026-08-31", "value": 100}, {"date": "2026-09-30", "value": end}])
    assert result["ok"], result
    assert abs(Decimal(str(result["fraction"])) - Decimal(expected)) < Decimal("1e-14")
    assert result["mode"] == "preview" and result["financiallyValidated"] is False


@pytest.mark.parametrize("period, start", [("1M", "2026-08-31"), ("3M", "2026-06-30"),
    ("6M", "2026-03-31"), ("YTD", "2025-12-31"), ("1A", "2025-09-30")])
def test_all_horizons(preview, period, start):
    result = calculate(preview, [{"date": start, "value": 100}, {"date": "2026-09-30", "value": 110}], period=period)
    assert result["ok"] and result["start"]["requested"] == start, result
    assert result["end"]["requested"] == "2026-09-30"
    assert abs(result["fraction"] - .1) < 1e-14


@pytest.mark.parametrize("period, reporting, start", [("YTD", "2026-01-02", "2025-12-31"),
    ("YTD", "2027-01-04", "2026-12-31"), ("1M", "2024-03-31", "2024-02-29"),
    ("1A", "2025-02-28", "2024-02-29")])
def test_year_change_and_leap_dates(preview, period, reporting, start):
    result = calculate(preview, [{"date": start, "value": 100}, {"date": reporting, "value": 105}], period, reporting)
    assert result["ok"] and result["start"]["requested"] == start


def test_weekend_and_no_lookahead(preview):
    result = calculate(preview, [{"date": "2026-07-30", "value": 100}, {"date": "2026-08-28", "value": 105},
        {"date": "2026-08-31", "value": 999}], reporting="2026-08-30")
    assert result["ok"], result
    assert result["end"]["observed"] == "2026-08-28"
    assert result["end"]["value"] == 105 and result["start"]["observed"] == "2026-07-30"


@pytest.mark.parametrize("points, extra", [
    ([], {}), ([{"date": "2026-09-30", "value": 105}], {"truncated": True}),
    ([{"date": "2026-08-31", "value": 0}, {"date": "2026-09-30", "value": 105}], {}),
    ([{"date": "2026-08-31", "value": -1}, {"date": "2026-09-30", "value": 105}], {}),
    ([{"date": "2026-08-31", "value": 100}, {"date": "2026-09-30", "value": -1}], {}),
    ([{"date": "2026-08-31", "value": None}, {"date": "2026-09-30", "value": 105}], {}),
    ([{"date": "2026-08-31", "value": 100}, {"date": "2026-09-01", "value": 105}], {}),
    ([{"date": "2026-08-31", "value": 100}, {"date": "2026-08-31", "value": 105}], {}),
    ([{"date": "2026-02-30", "value": 100}], {}),
    ([{"date": "2026-08-31", "value": "100"}, {"date": "2026-09-30", "value": 105}], {}),
])
def test_invalid_missing_old_and_nonpositive_values(preview, points, extra):
    result = calculate(preview, points, **extra)
    assert not result["ok"] and result["error"]["message"], result


def test_policy_and_source_required(preview):
    points = [{"date": "2026-08-31", "value": 100}, {"date": "2026-09-30", "value": 105}]
    assert not calculate(preview, points, policy=None)["ok"]
    assert not calculate(preview, points, source=None)["ok"]
    assert not calculate(preview, points, source={**SOURCE, "sameSeries": False})["ok"]
    assert not calculate(preview, points, period="CAGR")["ok"]
    assert not calculate(preview, points, reporting=None)["ok"]


def test_fraction_format_never_changes_raw_value(preview):
    result = calculate(preview, [{"date": "2026-08-31", "value": 10000}, {"date": "2026-09-30", "value": 10435}])
    assert abs(Decimal(str(result["fraction"])) - (Decimal(10435) / Decimal(10000) - 1)) < Decimal("1e-14")
    text = preview.evaluate("v => DeckMaker.periodReturnPreview.formatFraction(v,2)", result["fraction"])
    assert text.replace("\u00a0", " ").replace("\u202f", " ") == "+4,35 %"
