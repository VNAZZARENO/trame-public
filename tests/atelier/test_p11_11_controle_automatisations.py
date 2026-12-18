"""P11-11 — le détail d'une slide s'ouvre dans la grille, sous sa rangée, sans fenêtre flottante."""
import pytest
from playwright.sync_api import expect

from test_p5_batch3_clipboard import save
from test_p9_09_controle_global import SETUP, SPECS, app, trame  # noqa: F401


def boite(b):
    return {"x": b["x"], "y": b["y"], "r": b["x"] + b["width"], "b": b["y"] + b["height"], "w": b["width"]}


def test_p11_11_detail_sous_la_rangee(app):
    page, pid = app()
    page.evaluate(SETUP, [pid, SPECS])
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    avant = save(page, pid)
    page.set_viewport_size({"width": 760, "height": 900})
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Contrôle des automatisations", exact=True).click()
    win = page.locator(".dm-ac-dialog")
    page.wait_for_function("!document.querySelector('.dm-ac-busy')")
    cartes = win.locator(".dm-ac-card")
    expect(cartes).to_have_count(3)
    expect(cartes.nth(2).locator("[data-act=detail]")).to_be_disabled()
    fleche = cartes.nth(0).locator("[data-act=detail]")
    fleche.click()
    detail = win.locator(".dm-ac-detail-row")
    expect(detail).to_have_count(1)
    expect(detail).to_have_attribute("data-detail-for", cartes.nth(0).get_attribute("data-slide"))
    expect(fleche).to_have_attribute("aria-expanded", "true")
    expect(fleche).to_have_class(re_class())
    grille = win.locator(".dm-ac-grid").bounding_box()
    d, c0, c1 = boite(detail.bounding_box()), boite(cartes.nth(0).bounding_box()), boite(cartes.nth(1).bounding_box())
    assert abs(d["w"] - grille["width"]) < 8
    assert d["y"] >= min(c0["b"], c1["b"]) - 2
    suivant = boite(cartes.nth(2).bounding_box())
    assert suivant["y"] >= d["b"] - 2
    assert detail.locator(".dm-ac-row").count() >= 1
    fleche.click()
    expect(detail).to_have_count(0)
    cartes.nth(1).locator("[data-act=detail]").click()
    expect(win.locator(".dm-ac-detail-row")).to_have_count(1)
    ident = win.locator(".dm-ac-detail-row").get_attribute("data-detail-for")
    page.set_viewport_size({"width": 1100, "height": 900})
    page.wait_for_timeout(100)
    expect(win.locator(".dm-ac-detail-row")).to_have_count(1)
    assert win.locator(".dm-ac-detail-row").get_attribute("data-detail-for") == ident
    page.evaluate("() => document.querySelector('[data-ref=btnTheme]').click()")
    expect(win.locator(".dm-ac-detail-row")).to_be_visible()
    win.locator("[data-act=detail-close]").focus()
    page.keyboard.press("Escape")
    expect(win.locator(".dm-ac-detail-row")).to_have_count(0)
    expect(win).to_be_visible()
    page.keyboard.press("Escape")
    assert save(page, pid)["slides"] == avant["slides"]


def test_p11_11_focus_et_detail_vide(app):
    page, pid = app()
    page.evaluate(SETUP, [pid, SPECS])
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    page.set_viewport_size({"width": 760, "height": 900})
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Contrôle des automatisations", exact=True).click()
    win = page.locator(".dm-ac-dialog")
    page.wait_for_function("!document.querySelector('.dm-ac-busy')")
    win.locator(".dm-ac-card").nth(0).locator("[data-act=detail]").click()
    close = win.locator("[data-act=detail-close]")
    expect(close).to_be_focused()
    slide = close.get_attribute("data-slide")
    page.set_viewport_size({"width": 1200, "height": 900})
    page.wait_for_timeout(150)
    import os
    from pathlib import Path
    folder = Path(os.environ.get("TRAME_V153_DIR", "docs/verification/_v153"))
    folder.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(folder / "controle-focus.png"), animations="disabled")
    expect(close).to_have_count(1)
    assert page.evaluate("() => document.activeElement && document.activeElement.getAttribute('data-act')") == "detail-close"
    assert page.evaluate("() => document.activeElement.getAttribute('data-slide')") == slide
    page.keyboard.press("Escape")
    expect(win.locator(".dm-ac-detail-row")).to_have_count(0)
    expect(win).to_be_visible()
    # D2 : le composant réel referme un détail dont la slide n'a plus d'automatisation
    vide = page.evaluate("""() => {
      let n = 0;
      const slide = { slideId: 's-vide', index: 0, counts: { ok: 1, warning: 0, error: 0, neutral: 0, pending: 0 },
        objects: [{ elementId: 'e1', kind: 'table', name: 'Seul', source: 'trame', items: [{}], counts: { ok: 1, warning: 0, error: 0, neutral: 0, pending: 0 } }] };
      const engine = { overview() { n += 1; const empty = n > 1; return { total: empty ? { ok: 0, warning: 0, error: 0, neutral: 0, pending: 0 } : slide.counts, busy: false,
        slides: [empty ? Object.assign({}, slide, { counts: { ok: 0, warning: 0, error: 0, neutral: 0, pending: 0 }, objects: [] }) : slide] }; }, verifyAll() {} };
      const ui = DeckMaker.automationControl.open({ root: document.body, engine, project: () => ({ name: 'P', slides: [] }), excelItems: () => [], renderPreview: () => document.createElement('div'), onClose() {} });
      document.querySelectorAll('.dm-ac-dialog')[1].querySelector('[data-act=detail]').click();
      ui.refresh();
      const box = document.querySelectorAll('.dm-ac-dialog')[1];
      const out = { detail: box.querySelectorAll('.dm-ac-detail-row').length, disabled: box.querySelector('[data-act=detail]').disabled };
      ui.close();
      return out;
    }""")
    assert vide == {"detail": 0, "disabled": True}
    page.keyboard.press("Escape")


def test_p11_11_suppression_reelle_ferme_le_detail(app):
    """Suppression réelle dans le Workspace : le détail ouvert disparaît et la flèche se désactive."""
    import os
    from pathlib import Path
    page, pid = app()
    page.evaluate(SETUP, [pid, SPECS])
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator('.dm-workspace-slide [data-dm-element-id="t00"]').click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Contrôle des automatisations", exact=True).click()
    win = page.locator(".dm-ac-dialog")
    page.wait_for_function("!document.querySelector('.dm-ac-busy')")
    carte = win.locator(".dm-ac-card").nth(0)
    fleche = carte.locator("[data-act=detail]")
    expect(fleche).to_be_enabled()
    fleche.click()
    expect(win.locator(".dm-ac-detail-row")).to_have_count(1)
    suppr = page.locator(".dm-workspace-ribbon").get_by_role("button", name="Supprimer", exact=True)
    expect(suppr).to_be_enabled()
    # La fenêtre est modale : le clic réel du ruban est le même gestionnaire, appelé directement.
    page.evaluate("() => document.querySelector('.dm-workspace-ribbon button[aria-label=\"Supprimer\"]').click()")
    expect(win.locator(".dm-ac-detail-row")).to_have_count(0)
    expect(win.locator(".dm-ac-card").nth(0).locator("[data-act=detail]")).to_be_disabled()
    expect(win.locator(".dm-ac-card").nth(0)).to_contain_text("Aucune automatisation")
    expect(win.locator(".dm-ac-card").nth(1).locator("[data-act=detail]")).to_be_enabled()
    folder = Path(os.environ.get("TRAME_V153_DIR", "docs/verification/_v153_cloture"))
    folder.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(folder / "suppression-reelle.png"), animations="disabled")
    projet = save(page, pid)
    assert all(e["elementId"] != "t00" for s in projet["slides"] for e in s["elements"])
    assert any(e["elementId"] == "t10" for s in projet["slides"] for e in s["elements"])


def re_class():
    import re
    return re.compile(r"is-open")
