"""P10-12 — onglet Axe Y du menu Axes (VRAI menu du ruban), rendu réel du Workspace (Chromium). Oracles : étiquettes et graduations réellement
dessinées, comparaison des valeurs brutes avant / après (JSON), réglages enregistrés, Annuler / Rétablir / F5 / duplication, sidebar épurée,
ancien graphique à deux axes inchangé."""
import json
import re

from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur
from test_p10_11_echelle_temporelle import cap
from test_p10_11_complements import poser
from test_p10_11_menu_axes import MENU, ouvrir_menu, element, enregistrer
from test_p10_11_d2_d4_d6_rendu import donnees

SEL = ".dm-workspace-slide [data-dm-element-id='%s'] svg"
NUM = re.compile(r"^-?[\d\s  ]+([,.]\d+)?(\s?(%|€|\$|£))?$")


def ylabels(page, eid):
    t = page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg text.dm-workspace-chart__label`)].map(t => t.textContent)", eid)
    return [x for x in t if NUM.match(x.strip())]


def valeurs(page, eid):
    return [float(x.replace(" ", "").replace(" ", "").replace(" ", "").replace("%", "").replace("€", "").replace("$", "").replace("£", "").replace(",", "."))
            for x in ylabels(page, eid)]


def fixer(page, pid, eid, vals, typ="line", axe_y=None):
    def fn(e):
        e["content"]["chartType"] = typ
        e["content"]["series"] = e["content"]["series"][:1]
        e["bindings"] = e["bindings"][:1]
        e["style"]["seriesStyles"] = {k: v for k, v in e["style"]["seriesStyles"].items() if k == e["content"]["series"][0]["seriesKey"]}
        e["style"]["seriesStyles"][e["content"]["series"][0]["seriesKey"]].pop("chartType", None)
        e["style"]["seriesStyles"][e["content"]["series"][0]["seriesKey"]].pop("axis", None)
        e["style"].pop("axisY2", None)
        xs = [p["x"] for p in e["content"]["series"][0]["cachedPoints"]][:len(vals)]
        e["content"]["series"][0]["cachedPoints"] = [{"x": x, "y": v} for x, v in zip(xs, vals)]
        e["style"]["axisY"] = {"show": True, "title": None, "min": None, "max": None, "format": {"kind": "number", "decimals": 1, "currency": None}, **(axe_y or {})}
    poser(page, pid, eid, fn)


def onglet_y(page, eid):
    ouvrir_menu(page, eid)
    page.locator(f"{MENU} [data-dm-ax-tab=y]").click()


def ctl(page, k):
    return page.locator(f"{MENU} [data-dm-ax={k}]")


def test_menu_y_structure_sans_axe_droit_ni_bouton_format(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(SEL % "el-courbe")
    onglet_y(page, "el-courbe")
    onglets = page.locator(f"{MENU} [data-dm-ax-tab]").evaluate_all("els => els.map(e => e.getAttribute('data-dm-ax-tab'))")
    assert onglets == ["x", "y", "y2"]                                                     # P11-26 : Axe X, Axe Y et Y secondaire
    assert page.locator(f"{MENU} [data-dm-ax-tab=y2]").is_disabled()                       # désactivé : ce graphique n'a pas d'axe secondaire
    page.locator(f"{MENU} [data-dm-ax-tab=x]").click()
    page.locator(f"{MENU} [data-dm-ax-tab=y]").click()
    assert page.locator(SEL % "el-courbe" + " .dm-workspace-chart__label--y2").count() == 0
    page.keyboard.press("Escape")
    enregistrer(page, pid)
    assert not element(serveur(page, pid), "el-courbe")["style"].get("axisY2")             # l'ouverture du menu ne crée aucun axe secondaire
    onglet_y(page, "el-courbe")
    for k in ("y-show", "y-title", "y-min-auto", "y-min", "y-max-auto", "y-max", "y-major-auto", "y-major-step", "y-minor-mode", "y-minor-step",
              "y-format-kind", "y-format-decimals", "y-format-currency"):
        assert ctl(page, k).count() == 1, k
    assert ctl(page, "y-more").count() == 0                                                # plus de renvoi vers la sidebar
    assert page.locator(".dm-workspace-ribbon").get_by_role("button", name="Format des valeurs").count() == 0
    cap(page, "P10-12_menu_axe_y")


def test_limites_quatre_configurations_et_bornes_unilaterales(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(SEL % "el-courbe")
    fixer(page, pid, "el-courbe", [10.0, 12.0, 11.0, 14.0, 13.0])
    avant = donnees(page, pid, "el-courbe")
    auto = valeurs(page, "el-courbe")
    assert auto and min(auto) <= 10 and max(auto) >= 14                                    # auto / auto
    onglet_y(page, "el-courbe")
    ctl(page, "y-min-auto").uncheck()
    ctl(page, "y-min").fill("0"); ctl(page, "y-min").press("Tab")                          # minimum manuel seul : conservé, maximum automatique
    v = valeurs(page, "el-courbe")
    assert min(v) == 0 and max(v) >= 14
    assert element(enregistrer(page, pid), "el-courbe")["style"]["axisY"]["min"] == 0
    onglet_y(page, "el-courbe")
    ctl(page, "y-min-auto").check()
    ctl(page, "y-max-auto").uncheck()
    ctl(page, "y-max").fill("20"); ctl(page, "y-max").press("Tab")                         # maximum manuel seul
    v = valeurs(page, "el-courbe")
    assert max(v) == 20 and min(v) <= 10
    onglet_y(page, "el-courbe")
    ctl(page, "y-min-auto").uncheck()                                                      # deux bornes manuelles (valeur initiale compatible)
    onglet_y(page, "el-courbe")
    ctl(page, "y-min").fill("30"); ctl(page, "y-min").press("Tab")                         # incompatible : refusée, message, rien d'écrit
    st = element(enregistrer(page, pid), "el-courbe")["style"]["axisY"]
    assert st["max"] == 20 and st["min"] is not None and st["min"] < 20                    # jamais min ≥ max
    assert donnees(page, pid, "el-courbe") == avant                                        # valeurs brutes intactes


def test_cas_financiers_negatifs_constante_et_manquantes_sans_nan(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(SEL % "el-courbe")
    for vals in ([-5.0, -3.0, -4.0], [-2.0, 3.0, 1.0], [0.001, 0.002, 0.0015], [7.0, 7.0, 7.0], [1e9, 2.5e9, 1.2e9], [0.0, 0.0, 0.0]):
        for typ in ("line", "column"):
            fixer(page, pid, "el-courbe", vals, typ)
            bad = page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg *`)].reduce((n, e) => n + [...e.attributes].filter(a => /NaN|Infinity/.test(a.value)).length, 0)", "el-courbe")
            assert bad == 0 and ylabels(page, "el-courbe"), (vals, typ)
    fixer(page, pid, "el-courbe", [1.0, None, 3.0])                                        # valeur manquante : jamais interpolée ni inventée
    assert [p["y"] for p in element(serveur(page, pid), "el-courbe")["content"]["series"][0]["cachedPoints"]] == [1.0, None, 3.0]


def test_format_des_valeurs_nombre_pourcentage_devise_decimales_valeurs_brutes_intactes(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(SEL % "el-courbe")
    fixer(page, pid, "el-courbe", [0.125, 12.5, -3.0, 0.0, 4.0], axe_y={"min": -5, "max": 15})
    avant = donnees(page, pid, "el-courbe")
    onglet_y(page, "el-courbe")
    assert ctl(page, "y-format-currency").is_disabled()                                    # devise réservée au format Devise
    ctl(page, "y-format-kind").select_option("percent")
    assert all(l.strip().endswith("%") for l in ylabels(page, "el-courbe")), ylabels(page, "el-courbe")
    assert donnees(page, pid, "el-courbe") == avant                                        # Nombre → Pourcentage : valeurs brutes intactes, aucun ×100
    ctl(page, "y-format-kind").select_option("currency")
    assert ctl(page, "y-format-currency").is_enabled() and all("€" in l for l in ylabels(page, "el-courbe"))
    ctl(page, "y-format-currency").select_option("USD")
    assert all("$" in l for l in ylabels(page, "el-courbe")) and donnees(page, pid, "el-courbe") == avant   # € → $ : aucune conversion
    ctl(page, "y-format-decimals").select_option("3")
    assert all(re.search(r"[,.]\d{3}\b", l) for l in ylabels(page, "el-courbe")), ylabels(page, "el-courbe")
    ctl(page, "y-format-decimals").select_option("0")
    ctl(page, "y-format-kind").select_option("number")
    assert not any("$" in l or "%" in l for l in ylabels(page, "el-courbe"))               # Pourcentage → Nombre
    fmt = element(enregistrer(page, pid), "el-courbe")["style"]["axisY"]["format"]
    assert fmt == {"kind": "number", "decimals": 0, "currency": None}
    assert donnees(page, pid, "el-courbe") == avant
    cap(page, "P10-12_format_nombre")


def test_graduations_principal_secondaires_trois_modes_axe_masque_undo_f5(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(SEL % "el-courbe")
    fixer(page, pid, "el-courbe", [1.0, 3.0, 2.0, 4.0, 3.5], axe_y={"min": 0, "max": 5})
    minors = lambda: page.evaluate("id => document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg line[data-dm-minor-y]`).length", "el-courbe")
    assert minors() == 0                                                                    # ancien graphique sans réglage : aucune secondaire
    onglet_y(page, "el-courbe")
    ctl(page, "y-major-auto").uncheck()
    ctl(page, "y-major-step").fill("1"); ctl(page, "y-major-step").press("Tab")             # principal seul : n'active pas le secondaire
    assert valeurs(page, "el-courbe") == [0, 1, 2, 3, 4, 5] and minors() == 0
    onglet_y(page, "el-courbe")
    ctl(page, "y-minor-mode").select_option("auto")
    assert minors() == 5 and valeurs(page, "el-courbe") == [0, 1, 2, 3, 4, 5]               # 0,5 ; 1,5 ; … ; 4,5
    cap(page, "P10-12_secondaires_auto")
    ctl(page, "y-minor-mode").select_option("custom")
    ctl(page, "y-minor-step").fill("0.25"); ctl(page, "y-minor-step").press("Tab")
    assert minors() == 21                                                                   # 0 → 5 par 0,25
    onglet_y(page, "el-courbe")
    ctl(page, "y-minor-step").fill("-1"); ctl(page, "y-minor-step").press("Tab")            # invalide : refusé
    onglet_y(page, "el-courbe")
    assert minors() == 21
    ctl(page, "y-minor-mode").select_option("none")
    assert minors() == 0 and valeurs(page, "el-courbe") == [0, 1, 2, 3, 4, 5]
    # axe masqué : étiquettes absentes, tracé et réglages conservés
    ctl(page, "y-show").uncheck()
    assert ylabels(page, "el-courbe") == [] and page.locator(SEL % "el-courbe" + " path[data-chart-part=series]").count() >= 1
    st = element(enregistrer(page, pid), "el-courbe")["style"]["axisY"]
    assert st["show"] is False and st["min"] == 0 and st["max"] == 5 and st["ticks"]["majorStep"] == 1 and st["ticks"]["minorMode"] == "none"
    # Annuler / Rétablir
    page.locator(".dm-workspace-slide [data-dm-element-id='el-courbe']").click()
    page.keyboard.press("Control+z")
    assert len(ylabels(page, "el-courbe")) == 6                                             # axe de nouveau affiché
    page.keyboard.press("Control+y")
    assert ylabels(page, "el-courbe") == []
    page.keyboard.press("Control+z")
    enregistrer(page, pid)
    page.reload()
    page.wait_for_selector(SEL % "el-courbe")
    assert len(ylabels(page, "el-courbe")) == 6                                             # F5 : réglage conservé
    # duplication : le graphique copié garde ses réglages d'axe Y
    page.locator(".dm-workspace-slide [data-dm-element-id='el-courbe']").click()
    page.keyboard.press("Control+d")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length > 0")
    enregistrer(page, pid)
    charts = [e for s in serveur(page, pid)["slides"] for e in s["elements"] if e["kind"] == "chart" and e["style"].get("axisY", {}).get("ticks", {}).get("majorStep") == 1]
    assert len(charts) == 2 and charts[0]["style"]["axisY"] == charts[1]["style"]["axisY"]


def test_sidebar_epuree_et_axe_secondaire_historique_conserve(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(SEL % "el-combi")
    p = serveur(page, pid)
    combi = element(p, "el-combi")
    assert combi["style"].get("axisY2") and any((s or {}).get("axis") == "secondary" for s in combi["style"]["seriesStyles"].values())
    avant = json.dumps({"c": combi["content"], "s": combi["style"]["seriesStyles"], "y2": combi["style"]["axisY2"]}, sort_keys=True)
    page.locator(".dm-workspace-slide [data-dm-element-id='el-combi']").click()
    page.get_by_role("tab", name="Création de graphique", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Axes", exact=True).click()
    expect(page.locator(MENU)).to_be_visible()
    assert page.locator(f"{MENU} [data-dm-ax-tab]").count() == 3                            # P11-26 : onglet Y secondaire présent...
    assert page.locator(f"{MENU} [data-dm-ax-tab=y2]").is_enabled()                         # ...et accessible : l'axe secondaire historique existe
    page.locator(f"{MENU} [data-dm-ax-tab=y2]").click()
    assert page.locator(f"{MENU} #dm-ax-y2-show").is_checked()
    page.keyboard.press("Escape")
    # le graphique historique reste dessiné avec ses deux axes, données et affectations intactes
    assert page.locator(SEL % "el-combi" + " .dm-workspace-chart__label--y2").count() > 0
    assert json.dumps({"c": combi["content"], "s": combi["style"]["seriesStyles"], "y2": combi["style"]["axisY2"]}, sort_keys=True) == avant
