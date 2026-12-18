"""P10-10 clôture — D2 positions manuelles (conservées, incompatibilités signalées), D3 trois états des marges (compatibles / réduites / ignorées /
non résolues), restauration automatique, camembert, graphique vide, duplication et copier-coller. Valeurs enregistrées jamais modifiées. Données synthétiques."""
import json

from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p10_01_composants_graphiques import creer, graphe, element, cliquer, noeud
from test_p10_01_correctifs_d1_d10 import modifier_el
from test_p6_batch02_textes import capture
from test_p10_06_workspace import onglet, bouton
from test_p10_10_marges import MENU, journal, zone

G = 'svg.dm-workspace-chart'
SANS_TEXTE = "e.style.showTitle = false; e.style.showLegend = false; e.style.axisX.show = false; e.style.axisY.show = false; e.style.axisX.title = null; e.style.axisY.title = null;"
MARGES = lambda v: "e.style.chartMargins = { mode: 'custom', top: %s, right: %s, bottom: %s, left: %s };" % ((v,) * 4)


def attrs(page, eid="ga"):
    return page.evaluate("""eid => { const s = document.querySelector('.dm-workspace-slide [data-dm-element-id="' + eid + '"] svg.dm-workspace-chart');
      return { clamped: s.getAttribute('data-margins-clamped'), ignored: s.getAttribute('data-margins-ignored'), unresolved: s.getAttribute('data-margins-unresolved'),
               conflict: s.getAttribute('data-margins-conflict') }; }""", eid)


def propre(a):
    return {k: v for k, v in a.items() if v}


def sans_nan(page):
    bad = page.evaluate("() => [...document.querySelectorAll('.dm-workspace-slide svg *')].flatMap(n => ['x','y','width','height','cx','cy','d','transform','viewBox'].map(a => n.getAttribute(a))).filter(v => v && (/NaN|Infinity/.test(v) || /(^|[ ,])-\\d/.test(v) && /width|height/.test(v)))")
    return not bad


def test_d2_positions_manuelles_conservees_et_signalees(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe("ga", w=.6, h=.6)])
    modifier_el(page, pid, "ga", MARGES(10))
    assert propre(attrs(page)) == {}                                                           # entièrement automatique
    modifier_el(page, pid, "ga", "e.style.layout = { plot: { x: .2, y: .25, w: .6, h: .5 } };")   # zone manuelle compatible
    assert propre(attrs(page)) == {}
    avant = element(page, pid, "ga")["style"]["layout"]
    modifier_el(page, pid, "ga", MARGES(60) + " e.style.layout = { plot: { x: .02, y: .02, w: .9, h: .9 } };")   # incompatible
    assert propre(attrs(page)) == {"conflict": "plot"}
    cas = {"title": "{ title: { x: .01, y: .01 } }", "legend": "{ legend: { x: .02, y: .8, w: .3, h: .1 } }", "description": "{ description: { x: .01, y: .01, w: .3, h: .05 } }"}
    for cle, lay in cas.items():
        modifier_el(page, pid, "ga", MARGES(40) + " e.style.layout = " + lay + ";" + (" e.style.description = { show: true, text: 'D' };" if cle == "description" else ""))
        assert attrs(page)["conflict"] == cle, (cle, attrs(page))
        assert list(element(page, pid, "ga")["style"]["layout"]) == [cle]                       # seule la position manuelle enregistrée, intacte
    modifier_el(page, pid, "ga", MARGES(40) + " e.style.layout = { title: { x: .01, y: .01 }, legend: { x: .02, y: .8, w: .3, h: .1 }, plot: { x: .02, y: .02, w: .9, h: .9 } };")
    assert set(attrs(page)["conflict"].split(",")) == {"title", "legend", "plot"}
    capture(page, "P10-10-D2-conflit")
    lay = element(page, pid, "ga")["style"]["layout"]
    assert lay["plot"] == {"x": .02, "y": .02, "w": .9, "h": .9} and lay["title"] == {"x": .01, "y": .01}   # positions manuelles intactes
    modifier_el(page, pid, "ga", "delete e.style.layout;")                                      # retour volontaire à l'automatique
    assert propre(attrs(page)) == {} and "layout" not in element(page, pid, "ga")["style"]
    assert avant == {"plot": {"x": .2, "y": .25, "w": .6, "h": .5}}


def test_d3_trois_etats_messages_restauration(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe("ga", w=150 / 960, h=120 / 540, x=.05, y=.05)])
    modifier_el(page, pid, "ga", SANS_TEXTE + MARGES(10))
    assert propre(attrs(page)) == {} and sans_nan(page)                                         # compatibles
    modifier_el(page, pid, "ga", SANS_TEXTE + MARGES(50))                                       # excessives mais utilisables : réduites
    assert propre(attrs(page)) == {"clamped": "1"}, attrs(page)
    pl = zone(page)
    assert pl[2] >= 0.1 and pl[3] >= 0.1 and sans_nan(page)
    cliquer(page, "ga", .5, .5)
    onglet(page, "Format")
    bouton(page, "Marges").click()
    note = page.locator(MENU + " .dm-workspace-margins__note")
    expect(note).to_have_text("Ces marges sont temporairement réduites afin de préserver la zone de traçage.")
    capture(page, "P10-10-D3-reduites")
    page.keyboard.press("Escape")
    # incompatibles (120 x 100, titre + légende, 4 x 60) : repli automatique réellement améliorant
    modifier_el(page, pid, "ga", "e.style.showTitle = true; e.style.showLegend = true; e.style.axisX.show = true; e.style.axisY.show = true;"
                                 " e.layout.width = 120 / 960; e.layout.height = 100 / 540;" + MARGES(60))
    assert attrs(page)["ignored"] == "1" and sans_nan(page), attrs(page)
    zi = zone(page)
    assert zi and zi[2] >= 0.1 and zi[3] >= 0.1
    cliquer(page, "ga", .5, .5)
    onglet(page, "Format")
    bouton(page, "Marges").click()
    expect(page.locator(MENU + " .dm-workspace-margins__note")).to_have_text("Ces marges sont temporairement ignorées car l’espace disponible est insuffisant. La disposition automatique est utilisée.")
    capture(page, "P10-10-D3-ignorees")
    page.keyboard.press("Escape")
    assert element(page, pid, "ga")["style"]["chartMargins"]["top"] == 60                       # enregistrées intactes
    # restauration : graphique agrandi, les marges réapparaissent automatiquement
    modifier_el(page, pid, "ga", "e.layout.width = .6; e.layout.height = .6;")
    assert propre(attrs(page)) == {}
    z_ok = zone(page)
    modifier_el(page, pid, "ga", "e.style.chartMargins = { mode: 'custom', top: 5, right: 5, bottom: 5, left: 5 };")
    assert zone(page)[2] > z_ok[2]                                                              # marges réellement appliquées (60 -> 5 : zone plus grande)
    # non résolues : ni les marges ni l'automatique ne donnent de zone exploitable : aucun remplacement, diagnostic explicite
    modifier_el(page, pid, "ga", "e.layout.width = 50 / 960; e.layout.height = 40 / 540;" + MARGES(60))
    a = attrs(page)
    assert a["unresolved"] == "1" and not a["ignored"] and sans_nan(page), a
    assert element(page, pid, "ga")["style"]["chartMargins"]["left"] == 60


def test_d3_vide_secteurs_legende_etiquettes(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe("ga", kind="doughnut", w=.35, h=.4, x=.02), graphe("gb", w=.3, h=.3, x=.45), graphe("gc", w=240 / 960, h=160 / 540, x=.45, y=.5)])
    modifier_el(page, pid, "ga", MARGES(40))
    pl = zone(page, "ga")
    assert (pl is None or (pl[2] > 0 and pl[3] > 0)) and sans_nan(page)
    modifier_el(page, pid, "gb", "e.content.series = []; e.bindings = []; e.style.seriesStyles = {}; " + MARGES(30))
    assert noeud(page, "gb").locator(G).get_attribute("data-empty") == "1" and sans_nan(page)
    modifier_el(page, pid, "gc", MARGES(25) + " e.style.legendStyle = { fontSizePt: 30 }; e.style.dataLabels = { show: true, position: 'above', content: 'value', format: null, fontSizePt: 28, color: null, lastPointOnly: false };")
    assert sans_nan(page)
    z = zone(page, "gc")
    assert z is None or (z[2] > 0 and z[3] > 0)


def test_duplication_et_copier_coller_conservent_les_marges(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe("ga", w=.3, h=.3, x=.02, y=.1)])
    marges = {"mode": "custom", "top": 30, "right": 4, "bottom": 12, "left": 40}
    modifier_el(page, pid, "ga", "e.style.chartMargins = %s;" % json.dumps(marges))
    avant = element(page, pid, "ga")
    cliquer(page, "ga", .5, .5)
    page.keyboard.press("Control+d")                                                            # duplication
    page.wait_for_function("document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length >= 2")
    cliquer(page, "ga", .5, .5)
    page.keyboard.press("Control+c")
    page.keyboard.press("Control+v")                                                            # copier-coller
    page.wait_for_function("document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length >= 3")
    p = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    page.keyboard.press("Control+s")
    page.wait_for_timeout(600)
    p = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    graphes = [e for e in p["slides"][0]["elements"] if e["kind"] == "chart"]
    assert len(graphes) == 3 and len({g["elementId"] for g in graphes}) == 3
    for g in graphes:
        assert g["style"]["chartMargins"] == marges
        assert g["content"] == avant["content"] and g["bindings"] == avant["bindings"] or [s["seriesKey"] for s in g["content"]["series"]] == ["s1", "s2"]
        assert round(g["layout"]["width"], 4) == round(avant["layout"]["width"], 4)
    journal("p10_10_duplication_collage", {"marges": [g["style"]["chartMargins"] for g in graphes], "layouts": [g["layout"] for g in graphes]})
