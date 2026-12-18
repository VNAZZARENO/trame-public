"""P11-21B V227 : modification réelle d'une date interne. Données synthétiques, ancre Paris injectée 2026-08-31."""
import os
from pathlib import Path

from playwright.sync_api import expect

from test_phase5_sidebar_donnees import trame  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p6_batch02_textes import creer_texte, editer, inner, onglet, runs0, selectionner

PREUVE = os.environ.get("P12_24_CAPTURE_DIR")


def test_modifier_date_interne_conserver_style_annuler_recalcul_f5(app):
    page, pid = app()
    creer_texte(page, pid)
    onglet(page, "Accueil")
    editer(page)
    selectionner(page, 3, 13)
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Données", exact=True).click()
    page.wait_for_selector(".dm-tdp[data-context=text]")
    page.locator("[data-act=pick-date]").click()
    expect(page.locator(".dm-tdp[data-context=text][data-step=dates]")).to_be_visible()
    page.locator("[data-act=cal-dir][data-dir=future]").click()
    page.locator("[data-act=cal-preset][data-n='1'][data-unit=months]").click()
    expect(page.locator("[data-result]")).to_contain_text("30/09/2026")
    page.locator("[data-input=fmt-pattern]").select_option("d mmmm yyyy")
    expect(page.locator("[data-format-sample]")).to_have_text("30 septembre 2026")
    expect(page.locator("[data-result]")).to_contain_text("30 septembre 2026")
    if PREUVE:
        Path(PREUVE).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(Path(PREUVE) / "nav-date-modifiee.png"), animations="disabled")
    page.locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    expect(inner(page)).to_contain_text("Au ")
    expect(inner(page)).to_contain_text("le fonds")
    run = runs0(save(page, pid)["slides"][0]["elements"][0])[1]
    assert run["style"].get("bold") is True
    assert run["field"]["value"] == "2026-09-30"
    assert run["field"]["dateRule"] == {"kind": "calendar", "direction": "future", "n": 1, "unit": "months"}
    assert run["field"]["format"]["pattern"] == "d mmmm yyyy"
    page.locator("[data-ref=btnRecalculate]").click()
    page.get_by_role("menuitem", name="Actualiser les données + recalculer", exact=True).click()
    page.wait_for_function("() => { const s=document.querySelector('[data-ref=calculationStatus]'); return s && s.dataset.state==='fresh'; }")
    assert save(page, pid)["slides"][0]["elements"][0]["content"]["paragraphs"][0]["runs"][1]["field"]["value"] == "2026-09-30"
    expect(page.locator(".dm-workspace-thumbs__list [role=option], .dm-workspace-thumbs__list li")).to_have_count(1)
    page.locator(".dm-workspace-slide").click()
    page.keyboard.press("Control+z")
    page.keyboard.press("Control+z")
    expect(inner(page)).to_contain_text("30/09/2026")
    page.keyboard.press("Control+y")
    expect(inner(page)).to_contain_text("30 septembre 2026")
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id=x0]")
    expect(inner(page)).to_contain_text("30 septembre 2026")
    assert save(page, pid)["pitContract"] == "trame-pit-1"
