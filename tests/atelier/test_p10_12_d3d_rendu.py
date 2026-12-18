"""P10-12 (D3-D) — graduations secondaires de l'axe Y dont l'intervalle personnalisé devient incompatible (rendu réel Chromium) : repli
AUTOMATIQUE réellement dessiné (moitié de l'intervalle principal effectif, mesurée en coordonnées), réglage conservé, intervalle personnalisé
réappliqué dès que l'échelle le permet, repli impossible = aucune graduation + message conforme ; menu et rendu décrivent le même état."""
from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur
from test_p10_11_echelle_temporelle import cap
from test_p10_11_menu_axes import element
from test_p10_12_axe_y_rendu import fixer, valeurs, onglet_y, ctl

SVG = ".dm-workspace-slide [data-dm-element-id='%s'] svg"


def mineures(page, eid="el-courbe"):
    """Mode effectif annoncé par le moteur, ordonnées des graduations secondaires et des quadrillages principaux réellement dessinés."""
    return page.evaluate("""id => {
      const s = document.querySelector(`.dm-workspace-slide [data-dm-element-id='${id}'] svg`);
      const g = s.querySelector('[data-dm-minor-y-mode]');
      const ys = sel => [...s.querySelectorAll(sel)].filter(l => l.getAttribute('y1') === l.getAttribute('y2')).map(l => +l.getAttribute('y1'));
      return { mode: g ? g.getAttribute('data-dm-minor-y-mode') : null, mineures: ys('line[data-dm-minor-y]').sort((a, b) => a - b),
               principales: ys('line.dm-workspace-chart__grid').sort((a, b) => a - b) };
    }""", eid)


def au_milieu(m):
    """Chaque graduation secondaire est au milieu de deux graduations principales consécutives (principal ÷ 2), aucune sur une principale."""
    p = m["principales"]
    milieux = [(a + b) / 2 for a, b in zip(p, p[1:])]
    return len(m["mineures"]) == len(milieux) and all(abs(a - b) < 0.01 for a, b in zip(m["mineures"], milieux))


def menu(page):
    onglet_y(page, "el-courbe")
    h = ctl(page, "y-tick-hint")
    etat = (h.get_attribute("data-dm-minor-y-mode"), h.get_attribute("data-dm-ax-fallback"), h.inner_text())
    page.keyboard.press("Escape")
    return etat


def ticks(page, pid):
    return element(serveur(page, pid), "el-courbe")["style"]["axisY"]["ticks"]


def test_d3d_repli_effectif_restauration_aucune_auto_impossible(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(SVG % "el-courbe")
    base = {"min": 0, "max": 5, "format": {"kind": "number", "decimals": 1, "currency": None}}
    modes = []   # géométrie vérifiée à chaque étape ; modes annoncés (moteur, menu) vérifiés ensemble à la fin
    # 1. intervalle valide : personnalisé appliqué (0 ; 0,25 ; … ; 5 = 21 graduations)
    fixer(page, pid, "el-courbe", [1.0, 2.0, 3.0], axe_y={**base, "ticks": {"majorStep": 1, "minorMode": "custom", "minorStep": 0.25}})
    m = mineures(page)
    assert len(m["mineures"]) == 21, m
    modes.append((m["mode"], menu(page)[0]))
    # 2. intervalle incompatible : repli automatique EFFECTIF (0,5 ; 1,5 ; … ; 4,5), principales inchangées, réglage conservé, menu cohérent
    fixer(page, pid, "el-courbe", [1.0, 2.0, 3.0], axe_y={**base, "ticks": {"majorStep": 1, "minorMode": "custom", "minorStep": 50}})
    m = mineures(page)
    assert len(m["mineures"]) == 5 and au_milieu(m), m                                              # V86 : AUCUNE graduation dessinée
    assert valeurs(page, "el-courbe") == [0, 1, 2, 3, 4, 5]
    mode, repli, texte = menu(page)
    assert repli == "1" and "secondaires automatiques affichées" in texte and "conservé" in texte, texte
    assert ticks(page, pid) == {"majorStep": 1, "minorMode": "custom", "minorStep": 50}
    modes.append((m["mode"], mode))
    cap(page, "P10-12_D3D_repli_automatique_effectif")
    # 3. nouvelles données : incompatible (amplitude 0,3) puis compatible (amplitude 100) → personnalisé RÉAPPLIQUÉ automatiquement
    auto_y = {"min": 0, "format": base["format"], "ticks": {"minorMode": "custom", "minorStep": 2}}
    fixer(page, pid, "el-courbe", [0.1, 0.2, 0.3], axe_y=auto_y)
    m = mineures(page)
    assert m["mineures"] and au_milieu(m), m
    modes.append((m["mode"], menu(page)[0]))
    fixer(page, pid, "el-courbe", [10.0, 50.0, 100.0], axe_y=auto_y)
    m = mineures(page)
    assert len(m["mineures"]) == 51, m                                                             # 0 ; 2 ; … ; 100
    mode, repli, _ = menu(page)
    assert repli is None and ticks(page, pid) == {"minorMode": "custom", "minorStep": 2}
    modes.append((m["mode"], mode))
    cap(page, "P10-12_D3D_personnalise_restaure")
    # 4. modes Aucune et Automatique inchangés
    fixer(page, pid, "el-courbe", [1.0, 2.0, 3.0], axe_y={**base, "ticks": {"majorStep": 1, "minorMode": "none"}})
    m = mineures(page)
    assert m["mineures"] == [], m
    modes.append((m["mode"], menu(page)[0]))
    fixer(page, pid, "el-courbe", [1.0, 2.0, 3.0], axe_y={**base, "ticks": {"majorStep": 1, "minorMode": "auto"}})
    m = mineures(page)
    assert len(m["mineures"]) == 5 and au_milieu(m), m
    modes.append((m["mode"], menu(page)[0]))
    # 5. repli impossible (une seule graduation principale dans [0,5 ; 1,5]) : aucune graduation, message conforme (jamais « automatiques affichées »)
    fixer(page, pid, "el-courbe", [1.0, 1.2, 1.4], axe_y={**base, "min": 0.5, "max": 1.5, "ticks": {"majorStep": 1, "minorMode": "custom", "minorStep": 5}})
    m = mineures(page)
    assert m["mineures"] == [], m
    mode, repli, texte = menu(page)
    assert repli == "impossible" and "aucune graduation secondaire" in texte and "automatiques affichées" not in texte, texte
    assert ticks(page, pid)["minorStep"] == 5
    modes.append((m["mode"], mode))
    cap(page, "P10-12_D3D_repli_impossible")
    attendu = ["custom", "fallback", "fallback", "custom", "none", "auto", "impossible"]
    assert modes == [(x, x) for x in attendu], modes                                               # moteur et menu : même état effectif


def test_d3d_barres_horizontales_repli_effectif(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(SVG % "el-courbe")
    fixer(page, pid, "el-courbe", [1.0, 2.0, 3.0], typ="bar", axe_y={"min": 0, "max": 5, "ticks": {"majorStep": 1, "minorMode": "custom", "minorStep": 50}})
    n = page.evaluate("() => { const s = document.querySelector(\".dm-workspace-slide [data-dm-element-id='el-courbe'] svg\"), g = s.querySelector('[data-dm-minor-y-mode]');"
                      " return [s.querySelectorAll('line[data-dm-minor-y]').length, g && g.getAttribute('data-dm-minor-y-mode')]; }")
    assert n == [5, "fallback"], n
