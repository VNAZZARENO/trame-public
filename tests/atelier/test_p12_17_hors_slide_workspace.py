"""P12-17 : placement libre hors slide dans le VRAI Workspace — projet synthétique, coordonnées réelles du modèle et du DOM.

Workspace : objets hors slide visibles, sélectionnables, modifiables, jamais ramenés dans la slide. Miniatures : masquage strict.
Données synthétiques ; aucune lecture DataLoader."""
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from test_phase5_sidebar_donnees import trame  # noqa: F401

PREUVES = Path(os.environ.get("P12_17_PREUVES") or Path(os.environ.get("TEMP", ".")) / "trame-p12-17")
SLIDE = ".dm-workspace-slide"
MAGENTA, CYAN = "#FF00FF", "#00FFFF"

# elementId : (genre, layout, réglages)
OBJETS = {
    "big":   ("shape", {"x": -0.2, "y": -0.15, "width": 1.4, "height": 1.3, "rotation": 0}, {"fill": "#FFF6C8"}),   # plus grand que la slide
    "left":  ("shape", {"x": -0.12, "y": 0.1, "width": 0.25, "height": 0.2, "rotation": 0}, {"fill": MAGENTA}),
    "txt":   ("text", {"x": 0.85, "y": 0.35, "width": 0.3, "height": 0.1, "rotation": 0}, None),                     # droite
    "tab":   ("table", {"x": 0.55, "y": 0.85, "width": 0.3, "height": 0.25, "rotation": 0}, None),                   # bas
    "chart": ("chart", {"x": 1.1, "y": 0.2, "width": 0.3, "height": 0.3, "rotation": 0}, None),                     # entièrement dehors
    "img":   ("image", {"x": -0.05, "y": 0.75, "width": 0.15, "height": 0.35, "rotation": 0}, None),                 # gauche + bas
    "rot":   ("shape", {"x": 0.4, "y": -0.08, "width": 0.2, "height": 0.15, "rotation": 30}, {"fill": "#2040FF"}),  # pivoté, haut
    "out":   ("shape", {"x": -0.4, "y": 0.5, "width": 0.1, "height": 0.1, "rotation": 0}, {"fill": CYAN}),          # entièrement dehors
    "g1":    ("shape", {"x": 0.92, "y": 0.6, "width": 0.1, "height": 0.1, "rotation": 0}, {"fill": "#FF8800"}),     # groupe, droite
    "g2":    ("shape", {"x": 1.04, "y": 0.6, "width": 0.1, "height": 0.1, "rotation": 0}, {"fill": "#FF8800"}),
    "inner": ("shape", {"x": 0.4, "y": 0.4, "width": 0.2, "height": 0.2, "rotation": 0}, {"fill": "#33AA33"}),
}


@pytest.fixture
def ws(navigateur, trame):
    contexts, errors = [], []

    def start(objets=OBJETS):
        ctx = navigateur.new_context(viewport={"width": 1600, "height": 1000})
        contexts.append(ctx)
        ctx.add_init_script("localStorage.setItem('trame-nom',JSON.stringify('Test'))")
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.p1217_erreurs = errors   # lu par controle_js() DANS le corps du test (le teardown peut ne jamais s'exécuter si le processus est tué)
        page.goto(trame + "/donnees")
        page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        pid = page.evaluate("""async objets => {
          const c = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({nom: 'P12-17 hors slide (fictif)', auteur: 'Test'})})).json();
          const p = await (await fetch('api/projets/' + c.projectId)).json();
          p.slides[0].elements = Object.entries(objets).map(([id, [kind, layout, style]]) => {
            const e = DeckMaker.utils.createElement(kind); e.elementId = id; e.name = id; e.layout = layout;
            if (style) Object.assign(e.style, style);
            if (id === 'g1' || id === 'g2') e.groupId = 'grp-hors';
            return e;
          });
          p.slides.push(DeckMaker.utils.createBlankSlide());
          const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
          if (!r.ok) throw Error(await r.text());
          return p.projectId;
        }""", objets)
        page.goto(trame + "/projets/" + pid)
        page.wait_for_selector(SLIDE)
        return page, pid

    yield start
    for c in contexts:
        c.close()
    assert not errors, errors


def controle_js(page):
    """Aucune erreur JavaScript levée par la page pendant le test (vérifié dans le test, pas seulement au teardown de la fixture)."""
    page.wait_for_timeout(300)
    assert not page.p1217_erreurs, page.p1217_erreurs


def serveur(page, pid):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)


def layouts(p, slide=0):
    return {e["elementId"]: e["layout"] for e in p["slides"][slide]["elements"]}


def enregistrer(page, pid):
    page.keyboard.press("Escape")
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url) as rep:
        page.keyboard.press("Control+s")
    assert rep.value.ok, rep.value.text()
    return serveur(page, pid)


def noeud(page, eid):
    return page.locator(f"{SLIDE} .dm-workspace-el[data-dm-element-id='{eid}']")


def fractions(page, eid):
    """Position du nœud (non pivoté : left/top/width/height en %) rapportée à la slide, telle qu'affichée."""
    return page.evaluate("""id => { const n = document.querySelector(".dm-workspace-slide .dm-workspace-el[data-dm-element-id='" + id + "']");
      const s = document.querySelector('.dm-workspace-slide').getBoundingClientRect(); const st = n.style;
      return {x: parseFloat(st.left) / 100, y: parseFloat(st.top) / 100, width: parseFloat(st.width) / 100, height: parseFloat(st.height) / 100,
              sw: s.width, visible: getComputedStyle(n).visibility !== 'hidden' && getComputedStyle(n).display !== 'none'}; }""", eid)


def compter(page, box, rgb, tol=24):
    """Pixels proches de rgb dans une zone de la page (capture réelle)."""
    png = page.screenshot(clip=box, animations="disabled")
    return page.evaluate("""async ([b64, rgb, tol]) => {
      const img = new Image(); img.src = 'data:image/png;base64,' + b64; await img.decode();
      const c = new OffscreenCanvas(img.width, img.height), g = c.getContext('2d'); g.drawImage(img, 0, 0);
      const d = g.getImageData(0, 0, img.width, img.height).data; let n = 0;
      for (let i = 0; i < d.length; i += 4) if (Math.abs(d[i]-rgb[0]) <= tol && Math.abs(d[i+1]-rgb[1]) <= tol && Math.abs(d[i+2]-rgb[2]) <= tol) n++;
      return n; }""", [__import__("base64").b64encode(png).decode(), rgb, tol])


def rect(page, sel):
    b = page.locator(sel).first.bounding_box()
    assert b, sel
    return b


def test_a_projet_hors_slide_charge_visible_et_conserve(ws):
    page, pid = ws()
    avant = layouts(serveur(page, pid))
    for eid, (_, lay, _) in OBJETS.items():
        assert avant[eid] == lay, eid                          # aucun recadrage à l'enregistrement
        f = fractions(page, eid)
        assert f["visible"], eid
        for k in ("x", "y", "width", "height"):
            assert f[k] == pytest.approx(lay[k], abs=1e-4), (eid, k, f)
    s = rect(page, SLIDE)
    # partie extérieure VISIBLE dans le Workspace (bande à gauche de la slide, à la hauteur de « left »)
    y = s["y"] + 0.15 * s["height"]
    assert compter(page, {"x": s["x"] - 0.08 * s["width"], "y": y, "width": 0.06 * s["width"], "height": 10}, (255, 0, 255)) > 0
    PREUVES.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(PREUVES / "ws_01_hors_slide_clair.png"))
    page.evaluate("document.documentElement.setAttribute('data-theme','dark')")
    page.screenshot(path=str(PREUVES / "ws_01_hors_slide_sombre.png"))
    page.evaluate("document.documentElement.setAttribute('data-theme','light')")
    # miniature : masquage strict (rien hors du cadre, partie intérieure présente)
    fr = rect(page, ".dm-workspace-thumb__frame")
    assert compter(page, {"x": fr["x"] + 1, "y": fr["y"] + fr["height"] * 0.12, "width": fr["width"] * 0.05, "height": fr["height"] * 0.15}, (255, 0, 255)) > 0
    assert compter(page, {"x": fr["x"] - 7, "y": fr["y"] + fr["height"] * 0.12, "width": 6, "height": fr["height"] * 0.15}, (255, 0, 255)) == 0
    assert compter(page, {"x": fr["x"] - 7, "y": fr["y"], "width": fr["width"] + 14, "height": fr["height"]}, (0, 255, 255), 10) == 0
    page.locator(".dm-workspace-thumb__frame").first.screenshot(path=str(PREUVES / "ws_02_miniature.png"))
    page.reload()
    page.wait_for_selector(SLIDE)
    assert layouts(serveur(page, pid)) == avant                # F5 : rien ne bouge
    controle_js(page)


DANS_SLIDE = {k: OBJETS[k] for k in ("inner",)} | {"txt": ("text", {"x": 0.6, "y": 0.35, "width": 0.3, "height": 0.1, "rotation": 0}, None)}


def test_b_deplacement_souris_clavier_redimension_undo_redo(ws):
    page, pid = ws(DANS_SLIDE)   # objets d'abord DANS la slide : les gestes doivent pouvoir les en faire sortir
    s = rect(page, SLIDE)
    n = noeud(page, "inner").bounding_box()
    cx, cy = n["x"] + n["width"] / 2, n["y"] + n["height"] / 2
    page.mouse.move(cx, cy); page.mouse.down()
    page.mouse.move(cx - 0.3 * s["width"], cy, steps=5); page.mouse.move(cx - 0.6 * s["width"], cy, steps=5)
    page.keyboard.down("Alt"); page.mouse.up(); page.keyboard.up("Alt")    # Alt : sans magnétisme
    l = layouts(enregistrer(page, pid))["inner"]
    assert l["x"] == pytest.approx(-0.2, abs=0.01) and l["y"] == pytest.approx(0.4, abs=1e-4), l
    assert (l["width"], l["height"]) == (0.2, 0.2)
    noeud(page, "inner").click(position={"x": 5, "y": 5}, force=True)
    for _ in range(30):
        page.keyboard.press("Shift+ArrowUp")                   # 30 × 0,025 vers le haut
    l2 = layouts(enregistrer(page, pid))["inner"]
    assert l2["y"] == pytest.approx(0.4 - 0.75, abs=1e-3) and l2["x"] == pytest.approx(l["x"], abs=1e-4), l2
    # redimensionnement : poignée est tirée au-delà du bord droit de la slide (objet intérieur)
    noeud(page, "txt").click(force=True)
    h = page.locator(f"{SLIDE} .dm-workspace-el[data-dm-element-id='txt'] .dm-workspace-handle[data-dir='e']").bounding_box()
    page.mouse.move(h["x"] + h["width"] / 2, h["y"] + h["height"] / 2); page.mouse.down()
    page.mouse.move(h["x"] + 0.2 * s["width"], h["y"] + h["height"] / 2, steps=6)
    page.keyboard.down("Alt"); page.mouse.up(); page.keyboard.up("Alt")
    l3 = layouts(enregistrer(page, pid))["txt"]
    assert l3["x"] == 0.6 and l3["width"] == pytest.approx(0.5, abs=0.01), l3   # x + width = 1,1 > 1
    page.keyboard.press("Control+z")
    l4 = layouts(enregistrer(page, pid))
    assert l4["txt"]["width"] == pytest.approx(0.3, abs=1e-4)
    page.keyboard.press("Control+y")
    assert layouts(enregistrer(page, pid))["txt"]["width"] == pytest.approx(l3["width"], abs=1e-4)
    page.reload(); page.wait_for_selector(SLIDE)
    assert layouts(serveur(page, pid))["inner"] == l2          # F5
    controle_js(page)


def test_c_selection_recuperation_zoom_et_groupe(ws):
    page, pid = ws()
    zoom = page.get_by_label("Niveau de zoom de la slide")
    zoom.select_option("0.5")
    s = rect(page, SLIDE)
    f = fractions(page, "chart")
    assert f["x"] == pytest.approx(1.1, abs=1e-4)
    b = noeud(page, "chart").bounding_box()
    assert b["x"] >= s["x"] + s["width"] + 0.09 * s["width"]   # affiché à sa vraie place, hors slide
    canvas = rect(page, ".dm-workspace-canvas")
    assert b["x"] + b["width"] <= canvas["x"] + canvas["width"] + 1 or page.evaluate(
        "() => { const c = document.querySelector('.dm-workspace-canvas'); return c.scrollWidth > c.clientWidth; }")   # joignable
    page.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)       # sélection d'un objet entièrement dehors
    expect(noeud(page, "chart")).to_have_class(__import__("re").compile("dm-workspace-el--selected"))
    # graphique déjà sélectionné : Alt + glisser = déplacer l'objet (sans Alt, un clic vise un composant interne, P10-03)
    page.keyboard.down("Alt")
    page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2); page.mouse.down()
    page.mouse.move(b["x"] + b["width"] / 2 - 0.7 * s["width"], b["y"] + b["height"] / 2, steps=8)
    page.mouse.up(); page.keyboard.up("Alt")
    l = layouts(enregistrer(page, pid))["chart"]
    assert l["x"] == pytest.approx(0.4, abs=0.01), l                            # récupéré dans la slide
    page.screenshot(path=str(PREUVES / "ws_03_zoom50_recuperation.png"))
    # groupe entièrement déplacé au-delà du bord droit (sans être ramené)
    g = noeud(page, "g1").bounding_box()
    page.mouse.move(g["x"] + 3, g["y"] + 3); page.mouse.down()
    page.mouse.move(g["x"] + 3 + 0.2 * s["width"], g["y"] + 3, steps=6)
    page.keyboard.down("Alt"); page.mouse.up(); page.keyboard.up("Alt")
    lg = layouts(enregistrer(page, pid))
    assert lg["g1"]["x"] == pytest.approx(1.12, abs=0.01) and lg["g2"]["x"] == pytest.approx(1.24, abs=0.01), (lg["g1"], lg["g2"])
    zoom.select_option("2")
    assert fractions(page, "g2")["x"] == pytest.approx(lg["g2"]["x"], abs=1e-4)
    controle_js(page)


def test_d_copier_coller_dupliquer_couper_interslide(ws):
    page, pid = ws()
    noeud(page, "left").click(position={"x": 60, "y": 10}, force=True)
    page.keyboard.press("Control+c")
    page.keyboard.press("Control+v")
    p = enregistrer(page, pid)
    copies = [e for e in p["slides"][0]["elements"] if e["elementId"] not in OBJETS]
    assert len(copies) == 1 and copies[0]["layout"]["x"] == pytest.approx(-0.10, abs=1e-4), copies   # décalage du collage, jamais recadré
    noeud(page, "left").click(position={"x": 60, "y": 10}, force=True)
    page.keyboard.press("Control+x")
    page.locator(".dm-workspace-thumb__frame").nth(1).click()
    page.locator(SLIDE).click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+v")
    p2 = enregistrer(page, pid)
    moved = [e for e in p2["slides"][1]["elements"]]
    assert len(moved) == 1 and moved[0]["layout"]["x"] < 0 and moved[0]["layout"]["width"] == 0.25, moved[0]["layout"]
    assert "left" not in layouts(p2, 0)
    controle_js(page)


def test_e_alignement_repartition_et_tableau_modifie(ws):
    page, pid = ws()
    noeud(page, "left").click(position={"x": 60, "y": 10}, force=True)
    noeud(page, "inner").click(modifiers=["Control"], force=True)
    noeud(page, "txt").click(modifiers=["Control"], force=True)
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Organiser").click()
    page.locator(".dm-workspace-menu:not([aria-hidden=true]) .dm-workspace-menu__label").filter(has_text="Distribuer horizontalement").click()
    l = layouts(enregistrer(page, pid))
    assert l["left"]["x"] == -0.12 and l["txt"]["x"] == 0.85, l                 # extrémités hors slide conservées
    assert l["inner"]["x"] == pytest.approx((-0.12 + 0.25 + (0.85 + 0.3 - (-0.12) - 0.25 - 0.2 - 0.3) / 2), abs=1e-4)
    # tableau partiellement sous la slide : une saisie (hauteur recalculée) ne le remonte pas
    cell = page.locator(f"{SLIDE} .dm-workspace-el[data-dm-element-id='tab'] td").first
    cell.dblclick(force=True)
    page.keyboard.type("Valeur synthétique")
    page.keyboard.press("Enter")
    page.keyboard.press("Escape")
    t = layouts(enregistrer(page, pid))["tab"]
    assert t["x"] == 0.55 and t["y"] == 0.85, t
    controle_js(page)


LIEN = {"bindingId": "financial-hors", "role": "cell", "label": "Synthetic NAV", "seriesId": "fixture_fonds|ZZF01 XX|NAV",
        "universeId": "fixture_fonds", "dateRule": {"kind": "report"}, "observation": {"requested": "2026-08-31", "observed": "2026-08-31"}}


def organiser(page, libelle):
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Organiser").click()
    page.locator(".dm-workspace-menu:not([aria-hidden=true]) .dm-workspace-menu__label").filter(has_text=libelle).first.click()


def test_f_lie_rotation_duplication_groupe_fenetre_rognage(ws):
    page, pid = ws()
    # tableau lié (DataLoader synthétique) partiellement hors slide : chargé, enregistré, jamais repositionné
    page.evaluate("""async ([id, lien]) => {
      const p = await (await fetch('api/projets/' + id)).json();
      const t = p.slides[0].elements.find(e => e.elementId === 'tab');
      const c = t.content.rows[0].cells.c1; c.value = 108.31; c.bindingId = lien.bindingId; t.bindings = [lien];
      const r = await fetch('api/projets/' + id, {method: 'PUT', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
      if (!r.ok) throw Error(await r.text()); }""", [pid, LIEN])
    page.reload(); page.wait_for_selector(SLIDE)
    base = layouts(serveur(page, pid))
    assert base["tab"] == OBJETS["tab"][1]
    # rotation d'un objet extérieur : centre et dimensions inchangés
    noeud(page, "out").click(force=True)
    organiser(page, "Pivoter de 90° à droite")
    l = layouts(enregistrer(page, pid))
    assert l["out"]["rotation"] == 90 and (l["out"]["x"], l["out"]["y"], l["out"]["width"]) == (-0.4, 0.5, 0.1), l["out"]
    assert l["tab"] == base["tab"]                                  # enregistrement : le tableau lié n'a pas bougé
    # duplication (Ctrl+D) d'un objet extérieur : copie décalée, jamais ramenée
    noeud(page, "out").click(force=True)
    page.keyboard.press("Control+d")
    p = enregistrer(page, pid)
    dup = [e for e in p["slides"][0]["elements"] if e["elementId"] not in OBJETS]
    assert len(dup) == 1 and dup[0]["layout"]["x"] == pytest.approx(-0.38, abs=1e-4) and dup[0]["layout"]["rotation"] == 90, dup
    # groupe hors slide : duplication puis dissociation, coordonnées conservées
    noeud(page, "g1").click(force=True)
    organiser(page, "Dissocier")
    l2 = layouts(enregistrer(page, pid))
    assert l2["g1"] == OBJETS["g1"][1] and l2["g2"] == OBJETS["g2"][1]
    assert all("groupId" not in e for e in serveur(page, pid)["slides"][0]["elements"] if e["elementId"] in ("g1", "g2"))
    # taille de fenêtre : mêmes fractions affichées
    page.set_viewport_size({"width": 1100, "height": 700})
    for eid in ("chart", "left", "g2"):
        assert fractions(page, eid)["x"] == pytest.approx(l2[eid]["x"], abs=1e-4), eid
    page.set_viewport_size({"width": 1600, "height": 1000})
    # rognage d'image : « Réinitialiser » / proportions d'origine ne ramènent plus l'image dans la slide
    res = page.evaluate("""() => { const IC = DeckMaker.workspace.imageCrop;
      const e = DeckMaker.utils.createElement('image'); e.layout = {x: 1.3, y: -0.6, width: 0.4, height: 0.3, rotation: 0};
      e.style.crop = {left: 0.25, top: 0, right: 0.25, bottom: 0};
      return {u: IC.uncroppedLayout(e, 960, 540, 4 / 3).layout, n: IC.naturalLayout(e, 960, 540, 4 / 3)}; }""")
    assert res["u"]["x"] > 1 and res["u"]["y"] < 0, res                # reste hors slide (à droite, au-dessus)
    assert res["n"]["x"] == 1.3, res
    page.reload(); page.wait_for_selector(SLIDE)
    assert layouts(serveur(page, pid))["tab"] == base["tab"]       # F5 après actualisation au chargement
    controle_js(page)


def test_g_tableau_qui_grandit_hors_slide_jamais_deplace(ws):
    page, pid = ws({"inner": OBJETS["inner"]})
    r = page.evaluate("""() => { const T = DeckMaker.workspace.tableStructure;
      const mk = (y, h) => { const e = DeckMaker.utils.createElement('table'); e.layout = {x: 0.3, y, width: 0.4, height: h, rotation: 0};
        e.content.rows.forEach(r => Object.keys(r.cells).forEach(k => r.cells[k].value = 'ligne\\nligne\\nligne\\nligne')); return e; };
      const dehors = T.fitFrame(mk(0.85, 0.2), 540), dedans = T.fitFrame(mk(0.6, 0.05), 540);
      return {dehors: dehors.layout, dedans: dedans.layout}; }""")
    assert r["dehors"]["y"] == 0.85 and r["dehors"]["height"] > 0.05, r      # dépasse déjà : grandit vers le bas, jamais remonté
    assert r["dedans"]["y"] + r["dedans"]["height"] <= 1 + 1e-9, r        # entièrement dans la slide : règle existante conservée
    controle_js(page)


def test_h_groupe_hors_slide_pivote_et_proportion_sans_erreur(ws):
    page, pid = ws()
    avant = layouts(serveur(page, pid))
    noeud(page, "g1").click(force=True)                          # groupe g1+g2, partiellement à droite de la slide
    organiser(page, "Pivoter de 90° à droite")
    apres = layouts(enregistrer(page, pid))
    # le groupe a réellement pivoté (rotation des membres) ; aucun objet supprimé, aucun autre objet déplacé
    assert apres["g1"]["rotation"] != avant["g1"]["rotation"] and apres["g2"]["rotation"] != avant["g2"]["rotation"], (apres["g1"], apres["g2"])
    assert set(apres) == set(avant)
    for eid in set(avant) - {"g1", "g2"}:
        assert apres[eid] == avant[eid], eid
    # mise à l'échelle du groupe (même contrôle que la poignée) : le résultat reste hors slide, sans refus ni recadrage
    res = page.evaluate("""async id => {
      const p = await (await fetch('api/projets/' + id)).json();
      const els = p.slides[0].elements.filter(e => e.groupId === 'grp-hors' || e.elementId === 'g1' || e.elementId === 'g2');
      const size = {widthPt: 960, heightPt: 540};
      const b = DeckMaker.workspace.groupOps.bounds(els, size);
      const r = DeckMaker.workspace.groupOps.scale(els, 1.2, b.x, b.y, size);
      const droite = l => l.x + l.width;
      return {ok: r.ok, message: r.message || null, avant: Math.max(...els.map(e => droite(e.layout))),
              apres: r.ok ? Math.max(...r.elements.map(e => droite(e.layout))) : null}; }""", pid)
    assert res["ok"], res["message"]                  # avant le correctif : « layoutInWorkspace is not a function »
    assert res["avant"] > 1 and res["apres"] > 1 and res["apres"] > res["avant"], res   # reste hors slide et déborde davantage
    controle_js(page)
