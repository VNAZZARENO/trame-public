"""Phase 10.5 patch final — D1 (empreinte des nuages) et D2 (fraîcheur de la date commune X/Y), vrai appelant chart-data-panel.js.

Faux DataLoader Phase 5 (synthétique) : ZZF01 XX quotidienne (jours ouvrés), ZZHOT XX mensuelle (fins de mois calendaires).
Au 31/05/2026 (dimanche) : Y dernière observation 29/05 (fraîche), X 31/05 (fraîche), mais la dernière date COMMUNE est le
30/04/2026 (31 j) : avant D2 aucune popup ; après D2 popup unique avec la vraie date commune.
"""
from __future__ import annotations

from pathlib import Path

from test_p9_06_sidebar_graphiques import app, element, ouvrir_donnees, sidebar  # noqa: F401
from test_p9_07_catalogue_dates_graphiques import enregistrer, graphique, liaison, projet, relier, resultats, valider
from test_phase5_sidebar_donnees import trame  # noqa: F401

PREUVES = Path(__file__).resolve().parents[2] / "docs" / "verification" / "p10_5_patch_final"


def _popup(page):
    sidebar(page).locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-partial-dialog")
    page.wait_for_timeout(600)                                                    # fin de l'animation d'ouverture (capture nette)
    return page.locator(".dm-partial-dialog")


def test_d2_date_commune_ancienne_popup_annuler_confirmer_f5(app):
    PREUVES.mkdir(parents=True, exist_ok=True)
    page, pid, ids = app()
    page.evaluate("t => { window.TRAME_PARIS_TODAY = t; }", "2026-05-31")
    ouvrir_donnees(page, ids["Nuage"])
    relier(page, 0, "ZZF01", "fixture_fonds|ZZF01 XX|NAV")
    valider(page)                                                                  # Y seule : points conservés, aucune popup
    relier(page, 1, "ZZHOT", "fixture_hotel|ZZHOT XX|nuitees")
    sidebar(page).locator("[data-preset='2y']").click()
    resultats(page)
    d = _popup(page)
    t = d.inner_text()
    assert "30/04/2026" in t and "31/05/2026" in t and "Dernière date commune X/Y utilisée" in t, t                             # vraie date commune + date demandée
    assert page.locator(".dm-partial-dialog").count() == 1                        # une seule confirmation pour l'anomalie
    page.screenshot(path=str(PREUVES / "popup_nuage_date_commune_clair.png"))
    d.locator("[data-partial=no]").click()                                         # Annuler : aucune opération
    assert page.locator(".dm-partial-dialog").count() == 0
    assert page.locator(".dm-cdp[data-step=dates]").count() == 1
    avant = graphique(projet(page, pid), ids["Nuage"])
    _, s0 = liaison(avant, "s1")
    assert not any(p.get("date") == "2026-04-30" for p in s0.get("cachedPoints") or [])   # rien d'écrit par l'annulation
    page.evaluate("() => { document.documentElement.setAttribute('data-theme', 'dark'); document.dispatchEvent(new Event('trame-theme-change')); }")                     # mode sombre réel du Workspace (data-theme)
    d = _popup(page)
    page.screenshot(path=str(PREUVES / "popup_nuage_date_commune_sombre.png"))
    d.locator("[data-partial=yes]").click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")
    e = graphique(enregistrer(page, pid), ids["Nuage"])
    _, s = liaison(e, "s1")
    pts = s["cachedPoints"]
    assert pts and pts[-1]["date"] == "2026-04-30"                                # dernière date commune réelle, rien d'inventé
    assert all(p["date"] <= "2026-05-31" for p in pts)
    page.reload()
    page.wait_for_selector(".dm-workspace-slide")
    _, s2 = liaison(graphique(projet(page, pid), ids["Nuage"]), "s1")
    assert s2["cachedPoints"] == pts                                               # F5 : conservé


JS_D1 = r"""
() => {
  const DS = window.DeckMaker.dateSelection, out = {};
  // forme EXACTE des entrées produites par chart-data-panel.js apply() (D1)
  const ent = (y, x, rule, fy, fx, pts) => ({ key: 's1', name: 'S', seriesId: JSON.stringify({ y: y, x: x }), spec: undefined,
    kind: JSON.stringify(['b1', 'b2', rule, null, fy, fx]),
    ev: { points: pts, start: '2024-05-31', end: '2026-05-31', observed: '2026-04-30', value: pts.length, a: '2024-05-31', b: '2026-05-31',
      confirmations: [{ bound: 'Date commune X/Y', requested: '2026-05-31', observed: '2026-04-30', gapDays: 31, threshold: 5 }] } });
  const P = [{ x: 10, y: 20, date: '2026-03-31' }, { x: 11, y: 21, date: '2026-04-30' }], R = { kind: 'offset', n: 2, unit: 'years' };
  const st = (e) => DS.partialStamp([e]), s0 = st(ent('Y1', 'X1', R, 'daily', 'monthly', P));
  out.sameContext = st(ent('Y1', 'X1', R, 'daily', 'monthly', P)) === s0;
  out.changeX = st(ent('Y1', 'X2', R, 'daily', 'monthly', P)) !== s0;
  out.changeY = st(ent('Y2', 'X1', R, 'daily', 'monthly', P)) !== s0;
  out.swapXY = st(ent('X1', 'Y1', R, 'daily', 'monthly', P)) !== s0;
  out.ruleChange = st(ent('Y1', 'X1', { kind: 'offset', n: 1, unit: 'years' }, 'daily', 'monthly', P)) !== s0;
  out.freqChange = st(ent('Y1', 'X1', R, 'weekly', 'monthly', P)) !== s0;
  const PX = JSON.parse(JSON.stringify(P)); PX[1].x = 12; out.valueX = st(ent('Y1', 'X1', R, 'daily', 'monthly', PX)) !== s0;
  const PY = JSON.parse(JSON.stringify(P)); PY[0].y = 99; out.valueY = st(ent('Y1', 'X1', R, 'daily', 'monthly', PY)) !== s0;
  // avant D1 : seriesId = src.y || src.x et aucune règle -> changement de X invisible (défaut reproduit)
  const old = (y, x) => DS.partialStamp([{ key: 's1', seriesId: y || x, spec: undefined, ev: ent(y, x, R, 'daily', 'monthly', P).ev }]);
  out.oldDefectReproduced = old('Y1', 'X1') === old('Y1', 'X2');
  return out;
}
"""


def test_d1_empreinte_roles_x_y_regles_valeurs(app):
    page, pid, ids = app()
    out = page.evaluate(JS_D1)
    assert all(out.values()), {k: v for k, v in out.items() if not v}


def test_ruban_palette_absente_exporter_recalcul_clair_sombre(app):
    """Recette d'intégration : P10.5-09 (Palette retirée du ruban), P10.5-10 (Exporter), P10.5-08 (Recalcul)."""
    import re
    PREUVES.mkdir(parents=True, exist_ok=True)
    page, pid, ids = app()
    page.locator(f"[data-dm-element-id='{ids['Combiné']}']").click()
    assert page.get_by_role("button", name="Palette", exact=True).count() == 0          # P10.5-09
    assert page.get_by_role("button", name=re.compile("Exporter")).count() >= 1         # P10.5-10
    assert page.locator(".dm-workspace-recalc-status").count() >= 1                    # P10.5-08
    page.screenshot(path=str(PREUVES / "ruban_clair.png"))
    page.evaluate("() => { document.documentElement.setAttribute('data-theme', 'dark'); document.dispatchEvent(new Event('trame-theme-change')); }")
    page.wait_for_timeout(300)
    assert page.evaluate("document.documentElement.getAttribute('data-theme')") == "dark"
    page.screenshot(path=str(PREUVES / "ruban_sombre.png"))
