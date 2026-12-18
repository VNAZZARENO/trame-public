"""P10-12 (D3) — rendu réel de l'axe Y (Chromium) : graduations uniquement dans les limites, données hors limites découpées à la zone de traçage
(clipPath vérifié en coordonnées), marqueurs et étiquettes hors limites non dessinés, valeurs du modèle intactes, intervalle incompatible
refusé à la saisie et repli signalé (réglage conservé)."""
import json
import re

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur
from test_p10_11_echelle_temporelle import cap
from test_p10_11_menu_axes import MENU, element, enregistrer
from test_p10_11_d2_d4_d6_rendu import donnees
from test_p10_12_axe_y_rendu import fixer, valeurs, onglet_y, ctl

SVG = ".dm-workspace-slide [data-dm-element-id='el-courbe'] svg"


def geo(page):
    """Zone de traçage, rectangle de découpe et éléments de données réellement dessinés (coordonnées SVG)."""
    return page.evaluate("""() => {
      const s = document.querySelector(".dm-workspace-slide [data-dm-element-id='el-courbe'] svg");
      const pa = s.querySelector('[data-chart-part=plotArea]'), g = s.querySelector('g[data-dm-clip=y]');
      const id = g ? g.getAttribute('clip-path').match(/#([^)]+)/)[1] : null, cr = id ? s.querySelector('#' + id + ' rect') : null;
      const nb = sel => [...s.querySelectorAll(sel)];
      return { plot: [+pa.getAttribute('x'), +pa.getAttribute('y'), +pa.getAttribute('width'), +pa.getAttribute('height')],
               clip: cr ? [+cr.getAttribute('x'), +cr.getAttribute('y'), +cr.getAttribute('width'), +cr.getAttribute('height')] : null,
               dansClip: g ? g.querySelectorAll('[data-chart-part=series]').length : 0,
               horsClip: nb('[data-chart-part=series]').filter(e => !e.closest('g[data-dm-clip]') && e.tagName !== 'polyline').length,
               cercles: nb('circle[data-chart-part=series]').map(c => +c.getAttribute('cy')),
               etiquettes: nb('text.dm-workspace-chart__datalabel').map(t => t.textContent) };
    }""")


def test_d3a_graduations_dans_les_limites(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(SVG)
    cas = [((0, 20, 5), [0, 5, 10, 15, 20]), ((-0.0001, 4, 1), [0, 1, 2, 3, 4]), ((0.3, 4.7, 1), [1, 2, 3, 4]), ((-4.7, -0.3, 1), [-4, -3, -2, -1]), ((-2.5, 2.5, 1), [-2, -1, 0, 1, 2]), ((0.25, 1.05, 0.25), [0.25, 0.5, 0.75, 1.0])]
    for (mn, mx, pas), attendu in cas:
        fixer(page, pid, "el-courbe", [1.0, 2.0, 3.0], axe_y={"min": mn, "max": mx, "format": {"kind": "number", "decimals": 2, "currency": None},
                                                               "ticks": {"majorStep": pas, "minorMode": "auto"}})
        assert valeurs(page, "el-courbe") == attendu, (mn, mx, valeurs(page, "el-courbe"))     # jamais 0 pour un minimum 0,3 ; bornes inchangées
        from test_p10_12_axe_y_rendu import ylabels
        assert not any(re.match(r"^-0([,.]0+)?$", l.strip()) for l in ylabels(page, "el-courbe")), ylabels(page, "el-courbe")   # jamais « -0 »
        p = geo(page)["plot"]
        ys = page.evaluate("() => [...document.querySelectorAll(\".dm-workspace-slide [data-dm-element-id='el-courbe'] svg line[data-dm-minor-y]\")].map(l => +l.getAttribute('y1'))")
        assert ys and all(p[1] - 0.01 <= y <= p[1] + p[3] + 0.01 for y in ys), (mn, mx, ys, p)   # secondaires dans la zone
        st = element(serveur(page, pid), "el-courbe")["style"]["axisY"]
        assert (st["min"], st["max"]) == (mn, mx)
    cap(page, "P10-12_D3A_graduations_0_3_4_7")


def test_d3b_donnees_hors_limites_decoupees_modele_intact(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(SVG)
    for typ in ("line", "area", "column", "bar"):
        fixer(page, pid, "el-courbe", [2.0, 22.0, 3.0], typ=typ, axe_y={"max": 10, "min": 0})
        poser_etiquettes = lambda e: e["style"].__setitem__("dataLabels", {"show": True, "position": "auto"})  # noqa: E731
        from test_p10_11_complements import poser
        poser(page, pid, "el-courbe", poser_etiquettes)
        avant = donnees(page, pid, "el-courbe")
        g = geo(page)
        assert g["clip"] is not None, typ
        p, c = g["plot"], g["clip"]
        assert abs(c[0] - (p[0] - 1)) < 0.01 and abs(c[1] - (p[1] - 1)) < 0.01 and abs(c[2] - (p[2] + 2)) < 0.01 and abs(c[3] - (p[3] + 2)) < 0.01, (typ, c, p)
        assert g["dansClip"] >= 1 and g["horsClip"] == 0, (typ, g)                               # toutes les données dans le groupe découpé
        assert all(p[1] <= cy <= p[1] + p[3] for cy in g["cercles"]), (typ, g["cercles"])        # aucun marqueur hors zone
        assert not any(re.sub(r"\D", "", e).startswith("22") for e in g["etiquettes"]), (typ, g["etiquettes"])   # pas d'étiquette « 22 » hors zone
        assert donnees(page, pid, "el-courbe") == avant and [q["y"] for q in json.loads(avant)["series"][0]["cachedPoints"]] == [2.0, 22.0, 3.0]
        cap(page, f"P10-12_D3B_{typ}_22_max_10")
    fixer(page, pid, "el-courbe", [-5.0, 4.0, 3.0], typ="column", axe_y={"min": 0, "max": 10})  # valeur sous le minimum
    g = geo(page)
    assert g["clip"] is not None and g["horsClip"] == 0


def test_d3c_intervalle_incompatible_refuse_et_repli_signale(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(SVG)
    fixer(page, pid, "el-courbe", [1.0, 2.0, 3.0], axe_y={"min": 0, "max": 5})
    onglet_y(page, "el-courbe")
    ctl(page, "y-major-auto").uncheck()
    ctl(page, "y-major-step").fill("100"); ctl(page, "y-major-step").press("Enter")              # supérieur à l'amplitude : refusé
    assert "incompatible" in ctl(page, "y-tick-hint").inner_text()
    page.keyboard.press("Escape")
    assert element(enregistrer(page, pid), "el-courbe")["style"]["axisY"].get("ticks", {}).get("majorStep") != 100
    # intervalle valide enregistré, puis nouvelles données (actualisation) : réglage CONSERVÉ, repli automatique SIGNALÉ
    fixer(page, pid, "el-courbe", [1.0, 2.0, 3.0], axe_y={"ticks": {"majorStep": 0.5, "minorMode": "none"}})
    assert valeurs(page, "el-courbe") == [1.0, 1.5, 2.0, 2.5, 3.0]                                # intervalle 0,5 appliqué
    fixer(page, pid, "el-courbe", [1.0, 5000.0, 30000.0], axe_y={"ticks": {"majorStep": 0.5, "minorMode": "none"}})
    v = valeurs(page, "el-courbe")
    assert len(v) <= 20, v                                                                        # aucune génération excessive (repli automatique)
    assert element(serveur(page, pid), "el-courbe")["style"]["axisY"]["ticks"]["majorStep"] == 0.5   # réglage conservé
    onglet_y(page, "el-courbe")
    assert ctl(page, "y-tick-hint").get_attribute("data-dm-ax-fallback") == "1" and "conservé" in ctl(page, "y-tick-hint").inner_text()
