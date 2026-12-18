"""P10-11 (D2, D4, D6) — rendu réel du Workspace (Chromium). Oracles indépendants : trajectoire SVG (attribut d des tracés, lue
telle que dessinée), largeurs et positions mesurées des rectangles, positions des marqueurs et libellés réellement présents ;
comparaison des données brutes avant/après (aucune mutation)."""
import json
import re

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur
from test_p10_11_echelle_temporelle import fabriquer, jour, cap
from test_p10_11_complements import labels, poser
from test_p10_11_menu_axes import MENU, ouvrir_menu, element, enregistrer

SEL = ".dm-workspace-slide [data-dm-element-id='%s'] svg"


def chemins(page, eid):
    """Pour chaque tracé de série : liste des (x, y) lus dans l'attribut d, dans l'ordre du tracé."""
    return page.evaluate("""id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg path[data-chart-part=series]`)].map(p =>
        [p.getAttribute('data-chart-key'), p.getAttribute('fill'), (p.getAttribute('d').match(/-?[0-9.]+ -?[0-9.]+/g) || []).map(s => s.split(' ').map(Number))])""", eid)


def rects(page, eid):
    return page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg rect[data-chart-part=series]`)].map(r => [+r.getAttribute('x'), +r.getAttribute('width'), r.getAttribute('data-chart-key')])", eid)


def cercles(page, eid):
    return page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg circle[data-chart-part=series]`)].map(c => [+c.getAttribute('cx'), +c.getAttribute('cy')])", eid)


def xticks(page, eid):
    """Libellés de l'axe X du nuage (texte portant data-dm-tick), dans l'ordre du dessin."""
    return page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg text[data-dm-tick]`)].map(t => t.textContent)", eid)


def donnees(page, pid, eid):
    return json.dumps(element(serveur(page, pid), eid)["content"], sort_keys=True)


def croissant(xs):
    return all(b >= a - 1e-9 for a, b in zip(xs, xs[1:]))


def test_d2_trajectoire_courbe_chronologique_sans_modifier_les_donnees(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-courbe']")
    cas = {
        "desordonnees": [("2026-01-31", 3), ("2026-01-01", 1), ("2026-01-02", 2)],
        "decroissantes": [("2026-03-01", 3), ("2026-02-01", 2), ("2026-01-01", 1)],
        "identiques": [("2026-01-31", 4), ("2026-01-01", 1), ("2026-01-01", 2), ("2026-01-02", 3)],
        "manquantes": [("2026-01-31", 3), ("2026-01-01", 1), ("2026-01-15", None), ("2026-01-02", 2)],
    }
    for nom, pts in cas.items():
        fabriquer(page, pid, "el-courbe", {"s1": pts}, {"timeScale": "time"})
        avant = donnees(page, pid, "el-courbe")
        (cle, _, seg), = [c for c in chemins(page, "el-courbe") if c[1] == "none"][:1]
        xs = [x for x, _ in seg]
        assert croissant(xs), (nom, xs)                                              # le tracé parcourt le temps dans l'ordre
        assert len(seg) == sum(1 for _, y in pts if y is not None), (nom, seg)      # aucune valeur manquante comblée ou inventée
        assert [p["x"] for p in element(serveur(page, pid), "el-courbe")["content"]["series"][0]["cachedPoints"]] == [x for x, _ in pts]   # ordre enregistré
        assert donnees(page, pid, "el-courbe") == avant
    fabriquer(page, pid, "el-courbe", {"s1": cas["desordonnees"]}, {"timeScale": "time"})
    cap(page, "P10-11_D2_courbe_dates_desordonnees")
    # identiques : ordre relatif conservé (tri stable) -> y de 1 puis 2 à la même abscisse
    fabriquer(page, pid, "el-courbe", {"s1": cas["identiques"]}, {"timeScale": "time"})
    seg = [c for c in chemins(page, "el-courbe") if c[1] == "none"][0][2]
    assert seg[0][0] == seg[1][0] and seg[0][1] > seg[1][1], seg                      # 1 (plus bas) puis 2 (plus haut), même date
    # mode historique « index » : inchangé, le tracé suit l'ordre de saisie
    fabriquer(page, pid, "el-courbe", {"s1": cas["desordonnees"]}, {"timeScale": "index"})
    seg = [c for c in chemins(page, "el-courbe") if c[1] == "none"][0][2]
    assert croissant([x for x, _ in seg])                                            # bandes égales, même ordre de stockage


def test_d2_aire_et_plusieurs_series_chronologiques(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-combi']")
    s1 = [("2026-01-31", 3), ("2026-01-01", 1), ("2026-01-02", 2)]
    s2 = [("2026-01-02", 5), ("2026-01-31", 6), ("2026-01-01", 4)]
    fabriquer(page, pid, "el-combi", {"s1": s1, "s2": s2}, {"timeScale": "time"}, typ="area", marqueurs=False)
    for cle, fill, seg in chemins(page, "el-combi"):
        if fill == "none":
            assert croissant([x for x, _ in seg]), (cle, seg)
    aires = [c for c in chemins(page, "el-combi") if c[1] != "none"]
    for _, _, seg in aires:
        haut = seg[:len(seg) - 2]                                                    # bord supérieur : points puis 2 points de base
        assert croissant([x for x, _ in haut]), seg


def test_d4_colonnes_sans_plancher_ni_chevauchement_dix_ans_et_dates_identiques(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-courbe']")
    # dix ans d'historique, deux observations espacées d'un seul jour : aucun chevauchement
    s1 = [("2016-01-01", 1), ("2026-01-01", 2), ("2026-01-02", 3)]
    fabriquer(page, pid, "el-courbe", {"s1": s1}, {"timeScale": "time"}, typ="column", marqueurs=False)
    b = sorted(rects(page, "el-courbe"))
    cap(page, "P10-11_D4_colonnes_dix_ans")
    assert len(b) == 3 and all(w > 0 for _, w, _ in b), b
    assert all(b[i][0] + b[i][1] <= b[i + 1][0] + 1e-6 for i in range(2)), b       # 1 jour d'écart : largeur ≤ écart réel, pas de plancher
    # plusieurs séries, même historique
    fabriquer(page, pid, "el-combi", {"s1": s1, "s2": [("2016-01-01", 2), ("2026-01-01", 1), ("2026-01-02", 4)]}, {"timeScale": "time"}, typ="column", marqueurs=False)
    b = sorted(rects(page, "el-combi"))
    assert len(b) == 6 and all(b[i][0] + b[i][1] <= b[i + 1][0] + 1e-6 for i in range(5)), b
    # dates identiques d'une même série : toutes les colonnes dessinées côte à côte, aucune supprimée ni additionnée
    dup = [("2026-01-01", 1), ("2026-01-01", 9), ("2026-01-31", 3)]
    fabriquer(page, pid, "el-courbe", {"s1": dup}, {"timeScale": "time"}, typ="column", marqueurs=False)
    b = sorted(rects(page, "el-courbe"))
    assert len(b) == 3 and all(b[i][0] + b[i][1] <= b[i + 1][0] + 1e-6 for i in range(2)), b
    assert abs(b[0][1] - b[1][1]) < 1e-6
    # une seule date ; limites temporelles manuelles ; petit graphique
    fabriquer(page, pid, "el-courbe", {"s1": [("2026-05-05", 7)]}, {"timeScale": "time"}, typ="column", marqueurs=False)
    assert len(rects(page, "el-courbe")) == 1
    fabriquer(page, pid, "el-courbe", {"s1": s1}, {"timeScale": "time", "min": "2026-01-01", "max": "2026-01-02"}, typ="column", marqueurs=False)
    b = sorted(rects(page, "el-courbe"))
    assert len(b) == 2 and b[0][0] + b[0][1] <= b[1][0] + 1e-6, b
    fabriquer(page, pid, "el-courbe", {"s1": s1}, {"timeScale": "time"}, typ="column", marqueurs=False)     # autre gabarit de graphique
    b = sorted(rects(page, "el-courbe"))
    assert len(b) == 3 and all(b[i][0] + b[i][1] <= b[i + 1][0] + 1e-6 for i in range(2)), b


def xy(page, pid, eid, pts, axe, axe_y=None):
    def fn(e):
        e["content"]["chartType"], e["content"]["xKind"] = "scatter", "number"
        e["content"]["series"][0]["cachedPoints"] = [{"x": x, "y": y} for x, y in pts]
        e["content"]["series"] = e["content"]["series"][:1]
        e["style"]["axisX"] = {"show": True, "title": None, "format": {"kind": "number", "decimals": 0, "currency": None}, **axe}
        e["style"]["axisY"] = {**(e["style"].get("axisY") or {}), "min": None, "max": None, **(axe_y or {})}
    poser(page, pid, eid, fn)


def test_d6_1_observations_hors_limites_non_dessinees_modele_intact(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-nuage']")
    pts = [(1, 2), (5, 3), (10, 4)]
    xy(page, pid, "el-nuage", pts, {"min": 4, "max": 6})
    avant = donnees(page, pid, "el-nuage")
    cap(page, "P10-11_D6_nuage_limites_4_6")
    cx = cercles(page, "el-nuage")
    zone = page.evaluate("id => { const r = document.querySelector(`.dm-workspace-slide [data-dm-element-id='${id}'] svg [data-chart-part=plotArea]`); return [+r.getAttribute('x'), +r.getAttribute('x') + +r.getAttribute('width')]; }", "el-nuage")
    assert len(cx) == 1 and zone[0] <= cx[0][0] <= zone[1], (cx, zone)             # seule l'observation x = 5 est dessinée, dans la zone
    assert json.loads(avant)["series"][0]["cachedPoints"] == [{"x": x, "y": y} for x, y in pts]    # observations complètes conservées
    # entièrement hors limites : aucun point, sans erreur
    xy(page, pid, "el-nuage", pts, {"min": 20, "max": 30})
    assert cercles(page, "el-nuage") == []
    # bornes négatives et observation partiellement visible (ligne reliant des points hors zone, découpée par clip-path)
    def ligne(e):
        e["style"]["seriesStyles"][e["content"]["series"][0]["seriesKey"]].update({"showLine": True, "showMarkers": True})
    xy(page, pid, "el-nuage", [(-8, 1), (-2, 3), (6, 5)], {"min": -4, "max": 0})
    poser(page, pid, "el-nuage", ligne)
    cx = cercles(page, "el-nuage")
    assert len(cx) == 1                                                              # seul (-2 ; 3) est dans [-4 ; 0]
    clip = page.evaluate("id => !!document.querySelector(`.dm-workspace-slide [data-dm-element-id='${id}'] svg g[clip-path]`)", "el-nuage")
    assert clip                                                                      # le segment traversant la limite est découpé, pas supprimé
    seg = [c for c in page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg path[data-chart-part=series]`)].map(p => p.getAttribute('d'))", "el-nuage")]
    assert seg and seg[0].count("L") == 2                                            # le tracé garde ses 3 sommets (clippés à l'affichage)
    # graphique vide et une seule observation
    xy(page, pid, "el-nuage", [], {})
    xy(page, pid, "el-nuage", [(5, 5)], {"min": 4, "max": 6})
    assert len(cercles(page, "el-nuage")) == 1


def test_d6_2_intervalles_principal_et_secondaire(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-nuage']")
    pts = [(7, 2), (10, 3), (13, 4)]
    xy(page, pid, "el-nuage", pts, {"min": 7, "max": 13})
    ouvrir_menu(page, "el-nuage")
    assert page.locator(f"{MENU} [data-dm-ax=x-major-auto]").is_enabled() and page.locator(f"{MENU} [data-dm-ax=x-minor-mode]").is_enabled()
    page.locator(f"{MENU} [data-dm-ax=x-major-auto]").uncheck()
    page.locator(f"{MENU} [data-dm-ax=x-major-step]").fill("2")
    page.locator(f"{MENU} [data-dm-ax=x-major-step]").press("Tab")
    page.locator(f"{MENU} [data-dm-ax=x-minor-mode]").select_option("custom")     # D11-B : trois modes
    page.locator(f"{MENU} [data-dm-ax=x-minor-step]").fill("0.5")
    page.locator(f"{MENU} [data-dm-ax=x-minor-step]").press("Tab")
    page.keyboard.press("Escape")
    assert xticks(page, "el-nuage") == ["7", "9", "11", "13"], xticks(page, "el-nuage")   # 7, 9, 11, 13
    mineures = page.evaluate("id => document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg line[data-dm-minor]`).length", "el-nuage")
    assert mineures == 13                                                            # 7 → 13 par 0,5
    e = element(enregistrer(page, pid), "el-nuage")
    assert e["style"]["axisX"]["ticks"]["majorStep"] == 2 and e["style"]["axisX"]["ticks"]["minorStep"] == 0.5
    # Annuler / Rétablir
    page.locator(".dm-workspace-slide [data-dm-element-id='el-nuage']").click()
    page.keyboard.press("Control+z")
    assert element(enregistrer(page, pid), "el-nuage")["style"]["axisX"]["ticks"]["minorStep"] != 0.5       # Annuler : dernier réglage défait
    page.keyboard.press("Control+y")
    assert element(enregistrer(page, pid), "el-nuage")["style"]["axisX"]["ticks"]["minorStep"] == 0.5       # Rétablir
    page.reload()
    page.wait_for_selector(SEL % "el-nuage")
    assert xticks(page, "el-nuage") == ["7", "9", "11", "13"]       # F5


def test_d6_2_intervalles_invalides_retombent_en_automatique_et_decimales_insuffisantes(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-nuage']")
    pts = [(7, 2), (13, 4)]
    for tk in ({"majorStep": 0.00001}, {"majorStep": 100000}, {"majorStep": 3, "minorStep": 0.0001}):
        xy(page, pid, "el-nuage", pts, {"min": 7, "max": 13, "ticks": tk})
        lab = xticks(page, "el-nuage")
        assert 2 <= len(lab) <= 40, (tk, lab)                                        # jamais de génération excessive de graduations
    # pas 0,5 avec 0 décimale : libellés identiques non répétés, précision demandée inchangée
    xy(page, pid, "el-nuage", pts, {"min": 7, "max": 9, "ticks": {"majorStep": 0.5}})
    lab = xticks(page, "el-nuage")
    assert len(lab) == len(set(lab)) and lab, lab
    assert element(serveur(page, pid), "el-nuage")["style"]["axisX"]["format"]["decimals"] == 0
    # pas décimal avec 1 décimale
    xy(page, pid, "el-nuage", pts, {"min": 0.1, "max": 0.5, "format": {"kind": "number", "decimals": 1, "currency": None}, "ticks": {"majorStep": 0.1}})
    assert xticks(page, "el-nuage") == ["0,1", "0,2", "0,3", "0,4", "0,5"]
