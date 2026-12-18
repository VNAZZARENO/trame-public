"""Vrai Workspace et DataLoader synthétique. Attendus calendaires explicites."""
from copy import deepcopy

import pytest
from playwright.sync_api import expect
from test_p5_batch3_clipboard import app, save
from test_phase5_sidebar_donnees import trame
from test_p6_batch02_textes import CHAMPS, LIAISONS, champs, creer_texte, editer, inner, onglet, ouvrir_donnees, selectionner


PANEL = ".dm-tdp[data-context=text]"
D = PANEL + "[data-step=dates]"


def click(page, action):
    page.locator(f"{PANEL} [data-act={action}]").first.click()


def direction(page, value):
    page.locator(f"{D} [data-dir={value}][data-act=cal-dir]").click()


def result(page, text):
    expect(page.locator(D + " [data-result]")).to_contain_text(text)


def serveur(page, pid):
    return page.evaluate("id=>fetch('api/projets/'+id).then(r=>r.json()).then(p=>p.slides)", pid)


def test_date_directe_brouillons_serie_et_annulation(app):
    page, pid = app()
    creer_texte(page, pid)
    original = serveur(page, pid)
    onglet(page, "Accueil")
    editer(page)
    selectionner(page, 3, 13)
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Données", exact=True).click()
    expect(page.locator(PANEL + "[data-step=catalog]")).to_be_visible()
    click(page, "pick-date")
    expect(page.locator(D)).to_be_visible()
    expect(page.locator("[data-cal-title]")).to_be_focused()
    result(page, "31/08/2026")
    direction(page, "future")
    page.locator("[data-input=cal-n]").fill("2")
    page.locator("[data-input=cal-unit]").select_option("months")
    page.locator("[data-input=fmt-pattern]").select_option("yyyy-mm-dd")
    result(page, "2026-10-31")
    click(page, "preview")
    expect(inner(page)).to_contain_text("2026-10-31")
    click(page, "prev")
    expect(inner(page)).to_contain_text("30/09/2026")
    click(page, "pick-series")
    expect(page.locator(PANEL + "[data-step=catalog]")).to_be_visible()
    expect(page.locator(PANEL + " .dm-tdp-foot [data-act=next]")).to_be_disabled()
    search = page.locator("[data-input=catalog-search]")
    search.fill("ZZF01")
    search.press("Enter")
    # Catalogue P11-27 (panier) : groupe ticker replié, puis choix explicite de la série.
    page.locator(PANEL + " [data-cs-action=expand]").first.click()
    page.locator(PANEL + " [data-cs-series$='|ZZF01 XX|NAV']").first.check()
    page.locator(PANEL + " .dm-tdp-foot [data-act=next]").click()
    expect(page.locator(D)).to_be_visible()
    expect(page.locator(D + " [data-result]")).to_contain_text("108,31")
    page.locator("[data-input=fmt-decimals]").fill("4")
    page.locator("[data-input=fmt-decimals]").press("Tab")
    click(page, "prev")
    click(page, "pick-date")
    result(page, "2026-10-31")
    expect(page.locator("[data-input=cal-n]")).to_have_value("2")
    expect(page.locator("[data-input=cal-unit]")).to_have_value("months")
    expect(page.locator("[data-input=fmt-pattern]")).to_have_value("yyyy-mm-dd")
    click(page, "prev")
    click(page, "pick-series")
    expect(page.locator(PANEL + "[data-step=catalog]")).to_be_visible()
    page.locator(PANEL + " .dm-tdp-foot [data-act=next]").click()
    expect(page.locator("[data-input=fmt-decimals]")).to_have_value("4")
    click(page, "cancel")
    assert save(page, pid)["slides"] == original


@pytest.mark.parametrize("ancre,sens,n,unit,iso", [
    ("2024-01-31", "future", 1, "months", "2024-02-29"),
    ("2024-02-29", "future", 1, "years", "2025-02-28"),
    ("2026-12-31", "future", 1, "days", "2027-01-01"),
    ("2027-01-01", "past", 1, "weeks", "2026-12-25"),
])
def test_calendrier_formats_et_f5(app, ancre, sens, n, unit, iso):
    page, pid = app()
    creer_texte(page, pid, deepcopy(CHAMPS[:4]), {"bindings": deepcopy(LIAISONS[:1])})
    page.evaluate("day=>window.TRAME_PARIS_TODAY=day", ancre)
    ouvrir_donnees(page)
    click(page, "field-edit")
    direction(page, "present")
    page.locator("[data-input=fmt-pattern]").select_option("yyyy-mm-dd")
    result(page, ancre)
    direction(page, sens)
    page.locator("[data-input=cal-n]").fill("")
    expect(page.locator(D + " [data-act=apply]")).to_be_disabled()
    page.locator("[data-input=cal-n]").fill(str(n))
    page.locator("[data-input=cal-unit]").select_option(unit)
    result(page, iso)
    expect(page.locator("[data-cal-track]")).to_have_attribute("data-dir", sens)
    expect(page.locator("[data-cal-gap]")).not_to_have_text("")
    click(page, "apply")
    expect(page.locator(PANEL + "[data-step=grid]")).to_be_visible()
    expect(inner(page)).to_contain_text(iso)
    saved = save(page, pid)
    fields = champs(saved["slides"][0]["elements"][0])
    assert fields[0]["dateRule"] == {"kind": "calendar", "direction": sens, "n": n, "unit": unit}
    assert fields[0]["value"] == iso and fields[0]["format"]["pattern"] == "yyyy-mm-dd"
    assert fields[1] == CHAMPS[3]["field"]
    assert saved["slides"][0]["elements"][0]["bindings"] == LIAISONS[:1]
    page.reload()
    expect(inner(page)).to_contain_text(iso)


@pytest.mark.parametrize("rule", [{"kind":"fixed","date":"2026-08-31"}, {"kind":"offset","n":1,"unit":"months"}])
def test_format_seul_preserve_ancienne_regle_et_historique(app, rule):
    page,pid=app()
    runs=deepcopy(CHAMPS[:4])
    runs[1]["field"]["dateRule"]=rule
    creer_texte(page,pid,runs,{"bindings":deepcopy(LIAISONS[:1])})
    before=serveur(page,pid)
    ouvrir_donnees(page)
    click(page,"field-edit")
    page.locator("[data-input=fmt-pattern]").select_option("yyyy-mm-dd")
    result(page,"2026-08-31")
    click(page,"apply")
    after=save(page,pid)
    e=after["slides"][0]["elements"][0]
    assert champs(e)[0]["dateRule"]==rule
    assert champs(e)[1]==runs[3]["field"]
    page.keyboard.press("Control+z")
    assert save(page,pid)["slides"]==before
    page.keyboard.press("Control+y")
    assert save(page,pid)["slides"]==after["slides"]
