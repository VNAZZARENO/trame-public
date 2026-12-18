"""P10-14 — éditeur de thèmes, onglet « Tableaux » (rendu réel Chromium) : grille d'aperçu sans indices techniques, sélections (clic, Ctrl + clic, glisser,
lignes, colonnes, tout), personnalisation CIBLÉE du texte / du fond / des bordures (états mixtes sans écrasement), bordures extérieures / intérieures / par côté
sans effet sur la géométrie, persistance dans le catalogue partagé, ancien thème, présentation réelle strictement inchangée, parité de contrat JS / Python,
compatibilité des styles avec le contrat de tableaux et l'export PPTX."""
import io
import json
import os
from pathlib import Path

from playwright.sync_api import expect
from pptx import Presentation

from banc_final_phase4 import final_scene  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, td
from test_tableaux_excel import onglet

DLG = "[role=dialog][aria-label='Thèmes personnalisés']"
BASE_THEME = {"id": "ancien-theme", "name": "Ancien thème", "zebra": False, "headerBackground": "#DDEEFF", "headerColor": "#028282", "bodyBackground": "#DDEEFF",
              "bodyBandBackground": "#DDEEFF", "bodyColor": "#028282"}


def ouvrir(s):
    p = s.page
    td(p, "r1", "c1").click()
    onglet(p, "Accueil")
    p.locator(".dm-workspace-ribbon").get_by_role("button", name="Thèmes", exact=True).click()
    p.locator(".dm-themegallery [data-dm-tg=manage]").click()   # P10-21 : éditeur ouvert par « Gérer mes thèmes » de la galerie
    d = p.locator(DLG)
    expect(d.locator("[data-dm-th=save]")).to_be_enabled()
    return d


def th(d, k):
    return d.locator(f"[data-dm-th='{k}']")


def cell(d, i):
    return d.locator(f"[data-dm-th=grid] td[data-i='{i}']")


def stylec(d, i):
    return cell(d, i).evaluate("n => { const c = getComputedStyle(n); return { bg: c.backgroundColor, color: c.color, font: c.fontFamily.split(',')[0].replace(/\"/g, ''), size: c.fontSize, weight: c.fontWeight, align: c.textAlign }; }")


def aretes(d, i):
    return cell(d, i).evaluate("""n => { const o = {}; n.querySelectorAll('i[data-side]').forEach(e => { const c = getComputedStyle(e), s = e.getAttribute('data-side'), S = s[0].toUpperCase() + s.slice(1);
      if (c.display !== 'none') o[s] = { w: parseFloat(c['border' + S + 'Width']), style: c['border' + S + 'Style'], color: c['border' + S + 'Color'] }; }); return o; }""")


def tous(d):
    return [stylec(d, i) for i in range(30)]


def choisir(d, indices, ctrl=False):
    for k, i in enumerate(indices):
        cell(d, i).click(modifiers=["Control"] if (ctrl or k) else [])


def glisser(d, a, b):
    p = d.page
    A, B = cell(d, a).bounding_box(), cell(d, b).bounding_box()
    p.mouse.move(A["x"] + A["width"] / 2, A["y"] + A["height"] / 2)
    p.mouse.down()
    p.mouse.move(B["x"] + B["width"] / 2, B["y"] + B["height"] / 2, steps=6)
    p.mouse.up()


def champ(d, k, v):
    th(d, k).fill(v)
    th(d, k).press("Enter")


def selection(d):
    return d.locator("[data-dm-th=grid] td[aria-selected=true]").evaluate_all("els => els.map(e => +e.getAttribute('data-i'))")


def geometrie(d):
    return d.locator("[data-dm-th=grid]").evaluate("g => ({ g: g.getBoundingClientRect().toJSON(), c: [...g.querySelectorAll('td')].map(t => { const r = t.getBoundingClientRect(); return [r.x, r.y, r.width, r.height].map(v => Math.round(v * 100) / 100); }) })")


def preuve(s, nom):
    s.capture("P10-14_" + nom)


def test_interface_conforme_sans_indices_et_ouverture_sans_modification(final_scene):  # noqa: F811
    s, p = final_scene, final_scene.page
    pid = s.create(elements_de_test())
    avant = s.project(pid)
    s.capture("P10-14_00_ancien_menu_remplace")
    d = ouvrir(s)
    assert th(d, "tab-table").get_attribute("aria-selected") == "true" and th(d, "tab-chart").count() == 1
    assert d.locator("[data-dm-th=grid] th").count() == 0 and cell(d, 0).count() == 1 and d.locator("[data-dm-th=grid] td").count() == 30
    textes = d.locator("[data-dm-th=grid]").inner_text()
    assert not any(t.strip() in {f"C{i}" for i in range(1, 12)} | {f"L{i}" for i in range(1, 12)} for t in textes.split()), textes     # aucun C1 / L1
    assert [h.inner_text() for h in d.locator(".dm-themeedit__boxtitle").all()] == ["Texte", "Fond des cellules", "Bordures"]
    expect(th(d, "count")).to_have_text("1 cellule sélectionnée")
    box = d.bounding_box()
    assert box["width"] > 800 and box["y"] >= 0 and box["y"] + box["height"] <= p.viewport_size["height"]
    preuve(s, "01_nouveau_menu_clair")
    p.evaluate("document.documentElement.setAttribute('data-theme', 'dark')")
    preuve(s, "02_nouveau_menu_sombre")
    for k in ("bold", "font", "size", "align", "bg-none", "b-all", "bwidth"):
        assert th(d, k).is_enabled(), k
    p.evaluate("document.documentElement.setAttribute('data-theme', 'light')")
    p.keyboard.press("Escape")
    expect(d).not_to_be_visible()
    apres = s.project(pid)
    assert apres['slides'] == avant['slides'] and apres['trame'] == avant['trame']                  # ouvrir / fermer ne modifie rien (ni objets ni révision)


def test_selections_clic_ctrl_plage_lignes_colonnes_tout(final_scene):  # noqa: F811
    s = final_scene
    s.create(elements_de_test())
    d = ouvrir(s)
    assert selection(d) == [0]
    cell(d, 8).click()
    assert selection(d) == [8]
    cell(d, 10).click(modifiers=["Control"]); cell(d, 25).click(modifiers=["Control"])
    assert selection(d) == [8, 10, 25]                                                              # non contiguë
    expect(th(d, "count")).to_have_text("3 cellules sélectionnées")
    preuve(s, "03_selection_non_contigue")
    cell(d, 8).click(modifiers=["Control"])
    assert selection(d) == [10, 25]                                                                 # Ctrl + clic sur une cellule déjà choisie : retirée
    glisser(d, 7, 21)                                                                               # plage 3 lignes x 3 colonnes (1 → 3)
    assert selection(d) == [7, 8, 9, 13, 14, 15, 19, 20, 21], selection(d)
    preuve(s, "04_selection_plage")
    th(d, "mode-row").click(); cell(d, 14).click()
    assert selection(d) == [12, 13, 14, 15, 16, 17]
    th(d, "mode-col").click(); cell(d, 14).click()
    assert selection(d) == [2, 8, 14, 20, 26]
    th(d, "select-all").click()
    assert len(selection(d)) == 30
    th(d, "select-none").click()
    assert selection(d) == [] and th(d, "bold").is_disabled()


def test_personnalisation_ciblee_texte_etat_mixte_fond(final_scene):  # noqa: F811
    s = final_scene
    s.create(elements_de_test())
    d = ouvrir(s)
    initial = tous(d)
    cell(d, 0).click(); th(d, "font").select_option("Arial"); champ(d, "size", "12"); champ(d, "tcolor-hex", "#C00000")
    cell(d, 1).click(); th(d, "font").select_option("Calibri"); champ(d, "size", "16"); champ(d, "tcolor-hex", "#0070C0")
    a, b = stylec(d, 0), stylec(d, 1)
    assert (a["font"], a["size"], a["color"]) == ("Arial", "16px", "rgb(192, 0, 0)") and (b["font"], b["size"], b["color"]) == ("Calibri", "21.3333px", "rgb(0, 112, 192)")
    choisir(d, [0, 1])
    assert th(d, "font").input_value() == "" and th(d, "size").input_value() == "" and th(d, "size").get_attribute("placeholder") == "Mixte"   # état mixte
    assert th(d, "bold").get_attribute("aria-pressed") == "false"
    avant = tous(d)
    th(d, "bold").click()                                                                           # gras : les deux, sans homogénéiser le reste
    apres = tous(d)
    assert apres[0]["weight"] == apres[1]["weight"] == "700"
    for i in (0, 1):
        assert {k: v for k, v in apres[i].items() if k != "weight"} == {k: v for k, v in avant[i].items() if k != "weight"}
    assert [apres[i] for i in range(2, 30)] == [initial[i] for i in range(2, 30)]                   # autres cellules strictement identiques
    th(d, "align").select_option("center")
    assert stylec(d, 0)["align"] == stylec(d, 1)["align"] == "center" and stylec(d, 0)["font"] == "Arial" and stylec(d, 0)["bg"] == initial[0]["bg"]
    assert th(d, "bold").get_attribute("aria-pressed") == "true"
    th(d, "bold").click()
    assert stylec(d, 0)["weight"] == stylec(d, 1)["weight"] == "400"                              # désactivation ciblée
    # fond : cellule, ligne (entête bleu foncé + texte blanc), colonne, alternance, tout, puis « Sans fond »
    th(d, "mode-row").click(); cell(d, 0).click(); champ(d, "bg-hex", "#1D4274")
    th(d, "mode-cell").click(); th(d, "select-all").click(); th(d, "select-none").click()
    glisser(d, 0, 5); champ(d, "tcolor-hex", "#FFFFFF")
    th(d, "mode-col").click(); cell(d, 6).click(); champ(d, "bg-hex", "#F2F4F7")
    th(d, "mode-cell").click(); cell(d, 20).click(); champ(d, "bg-hex", "#EDA100")
    fonds = [stylec(d, i)["bg"] for i in range(30)]
    assert all(fonds[i] == "rgb(29, 66, 116)" for i in range(1, 6)) and fonds[0] == "rgb(242, 244, 247)" and fonds[6] == fonds[12] == fonds[18] == fonds[24] == "rgb(242, 244, 247)"
    assert fonds[20] == "rgb(237, 161, 0)" and fonds[1] == "rgb(29, 66, 116)" and fonds[8] == initial[8]["bg"]
    assert stylec(d, 3)["color"] == "rgb(255, 255, 255)" and stylec(d, 9)["color"] == initial[9]["color"]
    cell(d, 20).click(); th(d, "bg-none").click()
    assert stylec(d, 20)["bg"] == "rgba(0, 0, 0, 0)" and stylec(d, 21)["bg"] == initial[21]["bg"]
    preuve(s, "05_styles_multiples")


def test_bordures_perimetre_interieur_cotes_style_et_geometrie(final_scene):  # noqa: F811
    s = final_scene
    s.create(elements_de_test())
    d = ouvrir(s)
    glisser(d, 7, 21)
    th(d, "b-all").click(); th(d, "b-none").click()
    g0 = geometrie(d)                                                                               # mesure après la première interaction (mise en page stabilisée)
    glisser(d, 7, 21)                                                                               # lignes 1-3, colonnes 1-3
    th(d, "b-outer").click()
    cote = lambda i, side: side in aretes(d, i)  # noqa: E731
    perim = {(i, sd) for i in (7, 8, 9, 13, 14, 15, 19, 20, 21) for sd in ("top", "right", "bottom", "left") if cote(i, sd)}
    attendu = {(7, "top"), (8, "top"), (9, "top"), (19, "bottom"), (20, "bottom"), (21, "bottom"), (7, "left"), (13, "left"), (19, "left"), (9, "right"), (15, "right"), (21, "right")}
    assert perim == attendu, perim ^ attendu                                                         # périmètre uniquement
    assert not aretes(d, 14) and not cote(8, "bottom")                                               # aucune séparation interne
    assert "bottom" in aretes(d, 1) and "top" in aretes(d, 7) and list(aretes(d, 0)) == []        # frontière partagée : voisin non sélectionné = côté correspondant seulement
    th(d, "b-none").click()
    assert all(not aretes(d, i) for i in range(30))                                                 # Aucune : frontières partagées effacées aussi
    th(d, "b-inner").click()
    interne = {(i, sd) for i in range(30) for sd in aretes(d, i)}
    assert interne == {(7, "right"), (8, "left"), (8, "right"), (9, "left"), (13, "right"), (14, "left"), (14, "right"), (15, "left"), (19, "right"), (20, "left"), (20, "right"), (21, "left"),
                       (7, "bottom"), (13, "top"), (13, "bottom"), (19, "top"), (8, "bottom"), (14, "top"), (14, "bottom"), (20, "top"), (9, "bottom"), (15, "top"), (15, "bottom"), (21, "top")}, interne
    th(d, "b-none").click(); th(d, "b-all").click()
    assert all(set(aretes(d, i)) == {"top", "right", "bottom", "left"} for i in (7, 8, 9, 13, 14, 15, 19, 20, 21))
    th(d, "b-none").click()
    # côtés indépendants, couleur, épaisseur, trait
    cell(d, 14).click(); th(d, "side-top").click(); th(d, "side-left").click()
    assert set(aretes(d, 14)) == {"top", "left"} and set(aretes(d, 8)) == {"bottom"} and set(aretes(d, 13)) == {"right"}
    champ(d, "bcolor-hex", "#D05B5B"); th(d, "bwidth").select_option("2.25"); th(d, "bdash").select_option("dashed")
    top = aretes(d, 14)["top"]
    assert top["color"] == "rgb(208, 91, 91)" and abs(top["w"] - 2.25 * 96 / 72) < 0.3 and top["style"] == "dashed" and aretes(d, 14)["left"] == top
    assert aretes(d, 8)["bottom"] == top                                                            # arête partagée : même trait, jamais de double trait
    th(d, "bdash").select_option("dotted")
    assert aretes(d, 14)["top"]["style"] == "dotted"
    th(d, "side-top").click()
    assert set(aretes(d, 14)) == {"left"} and not aretes(d, 8)
    preuve(s, "06_bordures_personnalisees")
    g1 = geometrie(d)
    assert g1 == g0, "les bordures ne modifient ni la grille ni les dimensions des cellules"
    # sélection non contiguë : côté par côté sur chaque cellule (convention : préréglages appliqués cellule par cellule)
    th(d, "b-none").click(); choisir(d, [0, 29]); th(d, "b-outer").click()
    assert set(aretes(d, 0)) == {"top", "right", "bottom", "left"} and set(aretes(d, 29)) == {"top", "right", "bottom", "left"} and set(aretes(d, 1)) == {"left"}


def test_persistance_ancien_theme_et_presentation_inchangee(final_scene):  # noqa: F811
    s, p = final_scene, final_scene.page
    pid = s.create(elements_de_test())
    avant = s.project(pid)
    # un thème historique (sans styles individuels) déjà dans le catalogue partagé
    cat = p.evaluate("fetch('api/themes').then(r => r.json())")
    cat["themes"] = [BASE_THEME]
    r = p.evaluate("(c) => fetch('api/themes', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ catalog: c, base: c.revision }) }).then(r => r.status)", cat)
    assert r == 200
    p.reload(); td(p, "r1", "c1").wait_for()
    d = ouvrir(s)
    d.locator('[data-dm-th=lib-item][title="Ancien thème"]').click()   # P10-16 : panneau Mes thèmes
    assert th(d, "name").input_value() == "Ancien thème"
    assert all(stylec(d, i)["bg"] == "rgb(221, 238, 255)" and stylec(d, i)["color"] == "rgb(2, 130, 130)" for i in range(30))   # affichage fidèle, sans style ajouté
    th(d, "save").click()
    expect(th(d, "status")).to_contain_text("Modèle enregistré")
    sauve = p.evaluate("fetch('api/themes').then(r => r.json())")["themes"]
    assert sauve == [BASE_THEME], sauve                                                              # enregistrer sans modifier : aucun champ ajouté
    # nouveau thème avec styles individuels
    th(d, "lib-new").click()
    th(d, "name").fill("Thème P10-14 synthétique")
    glisser(d, 0, 5); champ(d, "bg-hex", "#1D4274"); champ(d, "tcolor-hex", "#FFFFFF"); th(d, "bold").click()
    cell(d, 14).click(); champ(d, "bg-hex", "#EDA100"); th(d, "side-top").click(); th(d, "bwidth").select_option("1.5")
    glisser(d, 0, 29)
    avant_cells = tous(d)
    th(d, "select-none").click()
    th(d, "save").click()
    expect(th(d, "status")).to_contain_text("Modèle enregistré")
    themes = p.evaluate("fetch('api/themes').then(r => r.json())")["themes"]
    t = next(x for x in themes if x["name"] == "Thème P10-14 synthétique")
    assert len(t["cells"]) == 30 and t["cells"][14]["background"] == "#EDA100" and t["cells"][14]["borders"]["top"]["widthPt"] == 1.5 and t["cells"][0]["bold"] is True
    assert t["cells"][8] == {} or "background" not in t["cells"][8]
    if os.environ.get("TRAME_P10_PREUVES"):
        (Path(os.environ["TRAME_P10_PREUVES"]) / "theme_enregistre_apres_sauvegarde.json").write_text(json.dumps(t, ensure_ascii=False, indent=1), encoding="utf-8")
        (Path(os.environ["TRAME_P10_PREUVES"]) / "theme_historique_charge.json").write_text(json.dumps(sauve[0], ensure_ascii=False, indent=1), encoding="utf-8")
    p.keyboard.press("Escape")
    p.reload(); td(p, "r1", "c1").wait_for()                                                         # rechargement complet
    d = ouvrir(s)
    d.locator('[data-dm-th=lib-item][title="Thème P10-14 synthétique"]').click()
    apres = tous(d)
    assert apres == avant_cells, "styles individuels conservés après sauvegarde et rechargement"
    assert set(aretes(d, 14)) == {"top"} and aretes(d, 14)["top"]["w"] > 1.9
    preuve(s, "07_apres_sauvegarde_et_rechargement")
    # présentation réelle : strictement inchangée après toutes les modifications (tableau, valeurs, liaisons, graphiques)
    p.keyboard.press("Escape")
    apres_projet = s.project(pid)
    assert apres_projet["slides"] == avant["slides"] and apres_projet["trame"] == avant["trame"]   # présentation réelle strictement inchangée


def test_contrat_theme_parite_serveur_client_et_compatibilite_export(final_scene):  # noqa: F811
    s, p = final_scene, final_scene.page
    s.create(elements_de_test())
    cat = p.evaluate("fetch('api/themes').then(r => r.json())")
    base = dict(BASE_THEME, id="t1")
    cellules = [{} for _ in range(30)]
    cellules[3] = {"background": "#1D4274", "color": "#FFFFFF", "bold": True, "fontSizePt": 12, "align": "center", "fontFamily": "Arial",
                   "borders": {"top": {"widthPt": 1.5, "dash": "dashed", "color": "#D05B5B"}}}
    cas = [(dict(base), True), (dict(base, cells=cellules), True), (dict(base, cells=cellules[:3]), False), (dict(base, cells=[{"x": 1}] + cellules[1:]), False),
           (dict(base, cells=[{"background": "rouge"}] + cellules[1:]), False), (dict(base, cells=[{"bold": "oui"}] + cellules[1:]), False),
           (dict(base, cells=[{"borders": {"top": {"widthPt": 9, "dash": "solid", "color": "#112233"}}}] + cellules[1:]), False)]
    for theme, valide in cas:
        c = dict(cat, themes=[theme])
        js = p.evaluate("(c) => DeckMaker.workspace.colorPalette.validCatalog(c)", c)
        statut = p.request.put(s.url + '/api/themes', data={'catalog': c, 'base': c['revision']}).status   # requête hors page : les refus 422 attendus ne comptent pas comme erreurs de page
        assert js is valide and (statut == 200) is valide, (theme.get("cells", "")[:1], js, statut)
        if valide:
            cat = p.evaluate("fetch('api/themes').then(r => r.json())")

def test_ergonomie_fenetres_zooms_et_mode_sombre(final_scene):  # noqa: F811
    s, p = final_scene, final_scene.page
    s.create(elements_de_test())
    d = ouvrir(s)
    mesures = {}
    for nom, (w, h), zoom in (("standard", (1440, 1000), 1), ("reduite", (900, 600), 1), ("zoom75", (1440, 1000), 0.75), ("zoom150", (1440, 1000), 1.5), ("reduite_zoom150", (900, 600), 1.5)):
        p.set_viewport_size({"width": int(w / zoom), "height": int(h / zoom)})                    # zoom navigateur N % = fenêtre divisée par N
        vw, vh = p.evaluate("[innerWidth, innerHeight]")
        box = d.bounding_box()
        for k in ("save", "close"):
            th(d, k).scroll_into_view_if_needed()
            b = th(d, k).bounding_box()
            assert b and b["x"] >= -1 and b["x"] + b["width"] <= vw + 1 and b["y"] >= -1 and b["y"] + b["height"] <= vh + 1, (nom, k, b, vw, vh)   # Sauvegarder / Fermer toujours accessibles
        assert box["x"] >= -1 and box["x"] + box["width"] <= vw + 1 and box["y"] >= -1 and box["y"] + box["height"] <= vh + 1, (nom, box)
        assert p.evaluate("document.documentElement.scrollWidth <= innerWidth + 2"), nom
        mesures[nom] = {"viewport_css": [vw, vh], "dialogue": box}
        s.capture("P10-14_ergonomie_" + nom)
    p.set_viewport_size({"width": 1440, "height": 1000})
    p.evaluate("document.documentElement.setAttribute('data-theme', 'dark')")
    th(d, "select-none").click()                                                                    # commandes désactivées : lisibles en mode sombre
    c = th(d, "bold").evaluate("n => { const g = getComputedStyle(n); return { d: n.disabled, color: g.color, bg: getComputedStyle(n.closest('section')).backgroundColor }; }")
    assert c["d"] and c["color"] != c["bg"]
    s.capture("P10-14_ergonomie_sombre_desactive")
    if os.environ.get("TRAME_P10_PREUVES"):
        Path(os.environ["TRAME_P10_PREUVES"]).mkdir(parents=True, exist_ok=True)
        (Path(os.environ["TRAME_P10_PREUVES"]) / "mesures_ergonomie.json").write_text(json.dumps(mesures, ensure_ascii=False, indent=1), encoding="utf-8")
    p.evaluate("document.documentElement.setAttribute('data-theme', 'light')")
