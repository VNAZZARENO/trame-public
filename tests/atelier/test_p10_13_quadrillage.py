"""P10-13 — menu Quadrillage du ruban (rendu réel Chromium) : structure conforme à la capture du POC et aux arbitrages du 19/11
(directions indépendantes, apparence unique avec sélecteur Les deux / Horizontal / Vertical, espacements fidèles à PowerPoint), positions
MESURÉES des lignes (graduations effectives des axes, limites de bandes toutes les N catégories, intermédiaires), styles effectifs (couleur,
épaisseur, opacité, tirets), indépendance horizontal / vertical, axes et données inchangés, barres horizontales, nuage de points, axe de dates,
empilement, limites, Undo / Redo, restauration, F5, ancien graphique au rendu identique, mode clair et sombre."""
import json

from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur
from test_p10_11_echelle_temporelle import cap
from test_p10_11_menu_axes import element, enregistrer
from test_p10_11_complements import poser
from test_p10_12_axe_y_rendu import fixer
from test_p5_batch6_darkmode import theme

GM = ".dm-workspace-menu--grid:not([inert])"
EID = "el-courbe"


def ouvrir(page, eid=EID):
    page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']").click()
    page.get_by_role("tab", name="Création de graphique", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Quadrillage", exact=True).click()
    expect(page.locator(GM)).to_be_visible()


def ctl(page, k):
    return page.locator(f"{GM} [data-dm-grid='{k}']")


def couleur(page, hexa):
    """Palettes unifiées : la couleur des traits se choisit dans la palette TRAME commune (Autres couleurs… → code HEX → Appliquer)."""
    ctl(page, "color-palette").click()
    pal = page.locator(".dm-palette")
    expect(pal).to_be_visible()
    pal.locator(".dm-palette__more").click()
    pal.locator(".dm-palette__hex").fill(hexa)
    pal.get_by_role("button", name="Appliquer", exact=True).click()
    expect(pal).to_have_count(0)


def fermer(page):
    page.keyboard.press("Escape")
    expect(page.locator(GM)).to_have_count(0)


def lignes(page, eid=EID):
    """Lignes du quadrillage réellement dessinées (coordonnées SVG, style CALCULÉ), zone de traçage et graduations Y écrites."""
    return page.evaluate("""id => {
      const s = document.querySelector(`.dm-workspace-slide [data-dm-element-id='${id}'] svg`);
      const pa = s.querySelector('[data-chart-part=plotArea]');
      const L = [...s.querySelectorAll('line[data-dm-grid]')].map(l => { const c = getComputedStyle(l); return {
        role: l.getAttribute('data-dm-grid').replace('-minor', ''), minor: l.getAttribute('data-dm-grid').endsWith('-minor'),
        x1: +l.getAttribute('x1'), y1: +l.getAttribute('y1'), x2: +l.getAttribute('x2'), y2: +l.getAttribute('y2'),
        stroke: c.stroke, width: parseFloat(c.strokeWidth), opacity: parseFloat(c.strokeOpacity), dash: c.strokeDasharray, inline: l.hasAttribute('style') }; });
      const labels = [...s.querySelectorAll('text.dm-workspace-chart__label')].filter(t => t.getAttribute('text-anchor') === 'end').map(t => +t.getAttribute('y'));
      return { lignes: L, plot: [+pa.getAttribute('x'), +pa.getAttribute('y'), +pa.getAttribute('width'), +pa.getAttribute('height')], ylabels: labels };
    }""", eid)


def de(g, role, minor=False):
    return [l for l in g["lignes"] if l["role"] == role and l["minor"] == minor]


def dans_zone(g):
    x, y, w, h = g["plot"]
    return all(x - 0.02 <= min(l["x1"], l["x2"]) and max(l["x1"], l["x2"]) <= x + w + 0.02 and y - 0.02 <= min(l["y1"], l["y2"]) and max(l["y1"], l["y2"]) <= y + h + 0.02 for l in g["lignes"])


def modele(page, pid, eid=EID):
    e = element(enregistrer(page, pid), eid)   # modèle du Workspace enregistré (Ctrl+S) puis relu sur le serveur
    return e["style"], json.dumps({"content": e["content"], "axisX": e["style"].get("axisX"), "axisY": e["style"].get("axisY"),
                                   "seriesStyles": e["style"].get("seriesStyles"), "bindings": e.get("bindings")}, sort_keys=True)


def six(page, pid, typ="line", axe_y=None):
    fixer(page, pid, EID, [1.0, 2.0, 3.0, 2.5, 4.0, 3.5], typ=typ, axe_y={"min": 0, "max": 5, **(axe_y or {})})


def test_menu_conforme_ouverture_sans_modification_et_doublons_retires(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    avant = json.dumps(element(serveur(page, pid), EID), sort_keys=True)
    ouvrir(page)
    cols = page.locator(f"{GM} .dm-axesmenu__col")
    assert cols.count() == 3
    assert [cols.nth(i).get_attribute("data-dm-grid-dir") for i in range(2)] == ["horizontal", "vertical"]
    assert [cols.nth(i).get_attribute("data-dm-grid-role") for i in range(2)] == ["value", "category"]   # courbe : horizontal = axe des valeurs
    for k in ("h-show", "h-every", "h-minor", "v-show", "v-every", "v-minor", "target", "dash-solid", "dash-dash", "dash-dot", "color-auto",
              "color-palette", "color-hex", "width", "intensity", "reset", "done"):
        assert ctl(page, k).count() == 1, k
    assert page.locator(f"{GM} input[type=color]").count() == 0                                    # palettes unifiées : plus de sélecteur système
    assert ctl(page, "target").input_value() == "both" and ctl(page, "h-every").is_disabled()   # valeurs : graduations de l'axe (seul espacement fidèle)
    box = page.locator(GM).bounding_box()
    assert box["height"] < 520 and box["width"] > 600, box                                         # large et bas : la slide reste visible
    cap(page, "P10-13_menu_quadrillage_clair")
    fermer(page)
    assert json.dumps(element(serveur(page, pid), EID), sort_keys=True) == avant                   # ouvrir / fermer ne modifie rien
    theme(page, True)
    ouvrir(page)
    cap(page, "P10-13_menu_quadrillage_sombre")
    ctl(page, "done").click()
    expect(page.locator(GM)).to_have_count(0)
    theme(page, False)
    page.get_by_role("tab", name="Format", exact=True).click()                                    # plus de doublon dans l'onglet Format
    assert page.locator(".dm-workspace-ribbon").get_by_role("button", name="Quadrillage", exact=True).count() == 0


def test_independance_positions_styles_et_axes_inchanges(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    six(page, pid, axe_y={"ticks": {"majorStep": 1, "minorMode": "none"}})
    g0 = lignes(page)
    h0 = de(g0, "value")
    assert [l["inline"] for l in h0] == [False] * 6 and not de(g0, "category")                    # défaut : rendu historique (0 à 5), pas de vertical
    # lignes horizontales = graduations Y effectives : même nombre et même écart constant que les libellés de l'axe
    ly, gy = sorted(g0["ylabels"]), sorted(l["y1"] for l in h0)
    assert len(ly) == len(gy) and len({round(a - b, 2) for a, b in zip(ly, gy)}) == 1, (ly, gy)
    _, axes0 = modele(page, pid)
    ouvrir(page)
    ctl(page, "v-show").check()                                                                    # vertical : une ligne par catégorie (limites de bandes)
    g = lignes(page)
    v = de(g, "category")
    assert len(v) == 7 and all(abs(l["y1"] - g["plot"][1]) < 0.02 and abs(l["y2"] - g["plot"][1] - g["plot"][3]) < 0.02 for l in v), v
    assert [round(l["y1"], 3) for l in de(g, "value")] == [round(l["y1"], 3) for l in h0]          # horizontal inchangé
    # apparence : Horizontal seulement → couleur et épaisseur sur les lignes horizontales, rien sur les verticales
    ctl(page, "target").select_option("horizontal")
    couleur(page, "#D05B5B")
    ctl(page, "width").select_option("1.5")
    g = lignes(page)
    assert {l["stroke"] for l in de(g, "value")} == {"rgb(208, 91, 91)"} and {l["width"] for l in de(g, "value")} == {1.5}
    assert {l["stroke"] for l in de(g, "category")} == {"rgb(228, 231, 236)"} and {l["width"] for l in de(g, "category")} == {0.75}
    # Vertical seulement → tirets et intensité discrète sur les verticales
    ctl(page, "target").select_option("vertical")
    ctl(page, "dash-dash").click()
    ctl(page, "intensity").select_option("light")
    g = lignes(page)
    assert all(l["dash"] not in ("none", "") and abs(l["opacity"] - 0.35) < 1e-6 for l in de(g, "category"))
    assert all(l["dash"] in ("none", "") and l["opacity"] == 1 for l in de(g, "value"))
    # « Les deux » : seule la propriété modifiée s'applique aux deux (les autres restent différentes)
    ctl(page, "target").select_option("both")
    assert ctl(page, "width").input_value() == ""                                                  # épaisseurs différentes affichées comme telles
    couleur(page, "#1F9A87")
    g = lignes(page)
    assert {l["stroke"] for l in g["lignes"]} == {"rgb(31, 154, 135)"} and {l["width"] for l in de(g, "value")} == {1.5} and {l["width"] for l in de(g, "category")} == {0.75}
    # masquer l'horizontal : vertical inchangé ; réactiver : réglages précédents restaurés
    ctl(page, "h-show").uncheck()
    g = lignes(page)
    assert not de(g, "value") and len(de(g, "category")) == 7
    ctl(page, "h-show").check()
    g = lignes(page)
    assert {l["width"] for l in de(g, "value")} == {1.5} and {l["stroke"] for l in de(g, "value")} == {"rgb(31, 154, 135)"}
    assert dans_zone(g)
    cap(page, "P10-13_horizontal_vertical_personnalises")
    fermer(page)
    st, axes = modele(page, pid)
    assert axes == axes0                                                                           # axes, graduations, données, liaisons inchangés
    assert st["gridlines"] == {"value": {"color": "#1F9A87", "widthPt": 1.5}, "category": {"show": True, "color": "#1F9A87", "dash": "dash", "intensity": "light"}}, st["gridlines"]


def test_intervalles_lignes_intermediaires_et_marques_independantes(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    six(page, pid, typ="column")                                                                   # intervalle principal automatique
    ouvrir(page)
    assert ctl(page, "h-minor").is_disabled() and "Axes" in ctl(page, "h-minor").locator("xpath=..").get_attribute("title")   # non fidèle : refusé
    ctl(page, "v-show").check()
    ctl(page, "v-every").select_option("2")
    assert ctl(page, "v-minor").is_disabled()                                                      # N pair : PowerPoint ne trace aucune intermédiaire (mesuré)
    ctl(page, "v-every").select_option("3")
    ctl(page, "v-minor").check()
    g = lignes(page)
    x, _, w, _ = g["plot"]
    band = w / 6
    assert [round(l["x1"], 2) for l in de(g, "category")] == [round(x + band * k, 2) for k in (0, 3, 6)]          # k = 0, 3, 6 (bords compris, mesuré dans PowerPoint)
    assert [round(l["x1"], 2) for l in de(g, "category", True)] == [round(x + band * k, 2) for k in (1.5, 4.5)]    # centre de la catégorie médiane
    fermer(page)
    six(page, pid, typ="column", axe_y={"ticks": {"majorStep": 1, "minorMode": "none"}})                          # principal fixé → intermédiaires fidèles
    poser(page, pid, EID, lambda e: e["style"].__setitem__("gridlines", {"value": {"minor": True}}))
    g = lignes(page)
    ys = sorted(l["y1"] for l in de(g, "value")); ym = sorted(l["y1"] for l in de(g, "value", True))
    assert len(ys) == 6 and len(ym) == 5 and all(abs(m - (a + b) / 2) < 0.02 for m, a, b in zip(ym, ys, ys[1:])), (ys, ym)
    assert page.locator(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg line[data-dm-minor-y]").count() == 0   # marques de l'axe : aucune
    assert element(serveur(page, pid), EID)["style"]["axisY"]["ticks"] == {"majorStep": 1, "minorMode": "none"}
    # marques secondaires de l'axe (0,25) sans lignes intermédiaires : aucune ligne ajoutée ; avec : positions des marques, jamais sur une principale
    six(page, pid, typ="column", axe_y={"ticks": {"majorStep": 1, "minorMode": "custom", "minorStep": 0.25}})
    poser(page, pid, EID, lambda e: e["style"].pop("gridlines", None))
    assert not de(lignes(page), "value", True)
    poser(page, pid, EID, lambda e: e["style"].__setitem__("gridlines", {"value": {"minor": True}}))
    g = lignes(page)
    assert len(de(g, "value", True)) == 15 and not {round(l["y1"], 3) for l in de(g, "value", True)} & {round(l["y1"], 3) for l in de(g, "value")}
    # intervalle supérieur au nombre de catégories : aucune ligne verticale (jamais inventée)
    poser(page, pid, EID, lambda e: e["style"].__setitem__("gridlines", {"category": {"show": True, "every": 24}}))
    assert [round(l["x1"], 2) for l in de(lignes(page), "category")] == [round(x, 2)]               # seule la limite k = 0 (comme PowerPoint)
    cap(page, "P10-13_intervalles_intermediaires")
    # dates écrites comme dates (libellés de dates choisis) : axe de dates pour PowerPoint → une ligne par date, ni « toutes les N » ni intermédiaires
    poser(page, pid, EID, lambda e: (e["style"].__setitem__("axisX", {**e["style"].get("axisX", {}), "labelFormat": "monthYear"}),
                                     e["style"].__setitem__("gridlines", {"category": {"show": True, "every": 2, "minor": True}})))
    g = lignes(page)
    assert len(de(g, "category")) == 7 and not de(g, "category", True)
    ouvrir(page)
    assert ctl(page, "v-every").is_disabled() and ctl(page, "v-minor").is_disabled()
    fermer(page)


def test_barres_horizontales_nuage_dates_empilement_et_limites(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    six(page, pid, typ="bar")
    ouvrir(page)
    assert page.locator(f"{GM} [data-dm-grid-dir=horizontal]").get_attribute("data-dm-grid-role") == "category"   # orientation réelle
    ctl(page, "h-show").check()                                                                    # horizontal = catégories (lignes horizontales)
    g = lignes(page)
    assert de(g, "category") and all(abs(l["y1"] - l["y2"]) < 1e-6 for l in de(g, "category"))
    assert de(g, "value") and all(abs(l["x1"] - l["x2"]) < 1e-6 for l in de(g, "value"))          # valeurs : lignes verticales
    ctl(page, "v-show").uncheck()
    g = lignes(page)
    assert not de(g, "value") and len(de(g, "category")) == 7 and dans_zone(g)
    cap(page, "P10-13_barres_horizontales")
    fermer(page)
    # axe de dates proportionnel : lignes verticales aux graduations X effectives (libellés), intermédiaires refusées sans intervalle secondaire X
    six(page, pid)
    poser(page, pid, EID, lambda e: (e["style"].__setitem__("axisX", {**e["style"].get("axisX", {}), "timeScale": "time"}),
                                     e["style"].__setitem__("gridlines", {"category": {"show": True, "minor": True}})))
    g = lignes(page)
    xs = sorted(round(l["x1"], 2) for l in de(g, "category"))
    ticks = sorted(round(v, 2) for v in page.evaluate(f"() => [...document.querySelectorAll(\".dm-workspace-slide [data-dm-element-id='{EID}'] svg [data-dm-ticks=x] text\")].map(t => +t.getAttribute('x'))"))
    assert xs == ticks and not de(g, "category", True), (xs, ticks)
    # petit graphique et valeurs négatives traversant zéro
    six(page, pid, axe_y={"min": -3, "max": 5, "ticks": {"majorStep": 1, "minorMode": "none"}})
    poser(page, pid, EID, lambda e: e.__setitem__("layout", {**e["layout"], "width": 0.12, "height": 0.16}))
    g = lignes(page)
    assert len(de(g, "value")) == 9 and dans_zone(g)
    # empilement : quadrillage sur l'échelle de l'empilement, données intactes
    poser(page, pid, EID, lambda e: (e["content"].__setitem__("chartType", "column"), e["style"].__setitem__("stacking", "stacked")))
    g = lignes(page)
    assert de(g, "value") and de(g, "category") and dans_zone(g)


def test_duplication_et_copier_coller_conservent_le_quadrillage(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    G = {"value": {"color": "#C08A3E", "dash": "dash"}, "category": {"show": True, "every": 2, "minor": True}}
    poser(page, pid, EID, lambda e: e["style"].__setitem__("gridlines", G))
    page.locator(f".dm-workspace-slide [data-dm-element-id='{EID}']").click()
    page.keyboard.press("Control+d")                                                               # la copie dupliquée reste sélectionnée
    page.keyboard.press("Control+c")
    page.keyboard.press("Control+v")
    projet = enregistrer(page, pid)
    copies = [e for s in projet["slides"] for e in s["elements"] if e["kind"] == "chart" and e["elementId"] != EID and e["style"].get("gridlines") == G]
    assert len(copies) >= 2, [e["elementId"] for s in projet["slides"] for e in s["elements"]]
    for c in copies:                                                                                # rendu identique au graphique source
        assert [(l["role"], l["minor"], l["stroke"]) for l in lignes(page, c["elementId"])["lignes"]] == [(l["role"], l["minor"], l["stroke"]) for l in lignes(page)["lignes"]]


def test_contrat_parite_js_python(ws):  # noqa: F811
    """Mêmes cas acceptés / refusés par contrats.js › validateGridlines et poc2._controler_quadrillage."""
    from trame import poc2
    page, pid = ws()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    projet = serveur(page, pid)
    cas = [{"value": {"color": "#123456", "widthPt": 1.5, "dash": "dot", "intensity": "light", "minor": True}, "category": {"show": True, "every": 3}},
           {"value": {"every": 2}}, {"category": {"every": 0}}, {"category": {"every": 2.5}}, {"category": {"widthPt": 9}}, {"value": {"dash": "x"}},
           {"value": {"color": "rouge"}}, {"autre": {}}, {"category": {"show": "oui"}}, {"value": {"intensity": "forte"}}]
    for g in cas:
        err = []
        poc2._controler_quadrillage(g, err.append)
        js = page.evaluate("""([p, g]) => { const q = JSON.parse(JSON.stringify(p)); q.slides.forEach(s => s.elements.forEach(e => { if (e.elementId === 'el-courbe') e.style.gridlines = g; }));
          return (DeckMaker.utils.validateProject(q).errors || []).filter(m => m.indexOf('gridlines') !== -1); }""", [projet, g])
        assert bool(err) == bool(js), (g, err, js)


def test_nuage_de_points_axe_x_numerique(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")

    def nuage(e):
        e["content"]["chartType"], e["content"]["xKind"] = "scatter", "number"
        e["content"]["series"] = e["content"]["series"][:1]
        e["bindings"] = e["bindings"][:1]
        k = e["content"]["series"][0]["seriesKey"]
        e["style"]["seriesStyles"] = {k: {kk: vv for kk, vv in e["style"]["seriesStyles"][k].items() if kk not in ("chartType", "axis")}}
        e["style"].pop("axisY2", None)
        e["content"]["series"][0]["cachedPoints"] = [{"x": float(i), "y": float(i % 3)} for i in range(0, 11)]
        e["style"]["axisX"] = {"show": True, "title": None, "format": {"kind": "number", "decimals": 0, "currency": None}, "min": 0, "max": 10, "ticks": {"majorStep": 2}}
        e["style"]["gridlines"] = {"category": {"show": True, "minor": True}}
    poser(page, pid, EID, nuage)
    g = lignes(page)
    assert len(de(g, "category")) == 6 and len(de(g, "category", True)) == 5 and dans_zone(g)       # 0, 2, … 10 et milieux 1, 3, … 9


def test_restauration_undo_redo_f5_et_ancien_graphique(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    ancien = lignes(page)
    assert de(ancien, "value") and all(not l["inline"] for l in ancien["lignes"]) and not de(ancien, "category")   # ancien graphique : rendu historique
    _, axes0 = modele(page, pid)
    ouvrir(page)
    ctl(page, "v-show").check()
    couleur(page, "#3B2C9E")
    ctl(page, "dash-dot").click()
    perso = lignes(page)
    ctl(page, "reset").click()                                                                     # Par défaut : quadrillage seulement, une opération
    g = lignes(page)
    assert [(l["role"], l["inline"]) for l in g["lignes"]] == [(l["role"], l["inline"]) for l in ancien["lignes"]]
    fermer(page)
    page.keyboard.press("Control+z")
    assert [l["stroke"] for l in lignes(page)["lignes"]] == [l["stroke"] for l in perso["lignes"]]  # Undo : personnalisation rétablie d'un coup
    page.keyboard.press("Control+y")
    assert not de(lignes(page), "category")
    page.keyboard.press("Control+z")
    st = enregistrer(page, pid)
    page.reload()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    apres = lignes(page)
    assert [(l["role"], l["stroke"], l["dash"]) for l in apres["lignes"]] == [(l["role"], l["stroke"], l["dash"]) for l in perso["lignes"]]   # F5
    s, axes = modele(page, pid)
    assert axes == axes0 and s["gridlines"] == {"value": {"color": "#3B2C9E", "dash": "dot"}, "category": {"show": True, "color": "#3B2C9E", "dash": "dot"}}, s["gridlines"]
    cap(page, "P10-13_apres_F5")
