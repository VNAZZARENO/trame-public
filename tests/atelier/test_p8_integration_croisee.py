"""Phase 8 — intégration générale : tests croisés entre les lignées (T-X1 à T-X11, Batch 6/7), données synthétiques,
faux DataLoader du banc. Chaque test croise au moins deux TASK venues de branches différentes :
B1 (P8-01 dimensions 1 px, P8-03 cadenas), B4 (P8-02, P8-04, P8-05, P8-05.5, P8-06), B5 (P8-07, P8-08, P8-10 et D1-D5).
T-X12 (polices des graphiques, import/export) est dans tests/test_p8_integration_backend.py ; T-X7 export ici (Workspace)."""
import base64
import io
import os
import re
import struct
import zipfile
import zlib

os.environ.setdefault("TRAME_EXPORT_PPTX", "1")   # export lu par Settings au lancement du serveur de ce module

from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p6_batch02_fx import cell, fx
from test_p6_batch03_return_trial import project
from test_p8_10_tableaux import entier, noeud, tableau
from test_p8_10_d1_largeurs import champ
from test_p8_10_d2_hauteurs import STYLE, cadre, lignes
from test_p8_05_collage_plans import choisir
from test_p8_02_multiobjets import exporter
from test_selection_alignement import volet

FACTEUR = "(el) => { const T = DeckMaker.workspace.tables; return T.rowLayout(el, el.layout.height * 540 - T.frameBorderInsetPt(el)).k; }"
PX = {"width": 0.0008, "height": 0.0014}          # 1 px stocké (P8-01) : 0,768 pt × 0,756 pt
TABLES = "() => [...document.querySelectorAll('.dm-workspace-slide .dm-workspace-el--table')].length"


def png(w=8, h=4, rgb=(204, 144, 23)):
    brut = zlib.compress((b"\x00" + bytes(rgb) * w) * h)
    bloc = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)  # noqa: E731
    return b"\x89PNG\r\n\x1a\n" + bloc(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)) + bloc(b"IDAT", brut) + bloc(b"IEND", b"")


IMAGE = "data:image/png;base64," + base64.b64encode(png()).decode()


def modifier(page, pid, js):
    """Applique un fragment JS (variables p = projet enregistré, U = DeckMaker.utils) puis PUT et rechargement."""
    page.evaluate("async ([id, img]) => { const p = await (await fetch('api/projets/' + id)).json(); const U = DeckMaker.utils; "
                  + js + "; const r = await fetch('api/projets/' + id, {method: 'PUT', headers: {'Content-Type': 'application/json'}, "
                  "body: JSON.stringify({projet: p, base: p.trame.revision, auteur: 'Test', calculationContract: (window.TRAME_CALCULATION_CAPABILITIES || {}).contract, "
                  "formulaSourceContract: (window.TRAME_CALCULATION_CAPABILITIES || {}).formulaSources})}); if (!r.ok) throw Error(await r.text()); }",
                  [pid, IMAGE])
    page.reload()
    page.wait_for_selector(".dm-workspace-slide")


def forme(eid, x, y, w=0.12, h=0.1, gid=None, nom=None, locked=False, kind="shape"):
    js = f"(() => {{ const e = U.createElement('{kind}'); e.elementId = '{eid}'; e.layout = {{x: {x}, y: {y}, width: {w}, height: {h}, rotation: 0}}; "
    if kind == "image":
        js += "e.content.src = img; e.content.alt = 'Logo'; e.content.fileName = 'logo.png'; "
    if gid:
        js += f"e.groupId = '{gid}'; "
    if nom:
        js += f"e.groupName = {nom!r}; "
    if locked:
        js += "e.locked = true; "
    return js + "return e; })()"


def slides_vides(n):
    return f"for (let i = 0; i < {n}; i++) p.slides.push(U.createBlankSlide())"


def els(p, s=0):
    return {e["elementId"]: e for e in p["slides"][s]["elements"]}


def clic(page, eid, modifiers=()):
    b = noeud(page, eid).bounding_box()                                     # centre géométrique (objets de 1 px compris)
    for m in modifiers:
        page.keyboard.down(m)
    page.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    for m in modifiers:
        page.keyboard.up(m)


def fond(page):
    page.keyboard.press("Escape")
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})


def toutes(page, mode):
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator('[aria-label="Options de collage"]').first.click()   # P9-10 : flèche du bouton Coller
    choisir(page, "Toutes les slides — " + mode)                      # P9-10 : icône directe (plus de sous-menu)


def ruban_coller(page, label):
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator('[aria-label="Options de collage"]').first.click()
    choisir(page, label)


def compte(page, n):
    page.wait_for_function(f"() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === {n}")


def undo_redo(page, pid, avant, apres):
    fond(page)
    page.keyboard.press("Control+z")
    assert save(page, pid)["slides"] == avant                                # UN Undo
    page.keyboard.press("Control+y")
    assert save(page, pid)["slides"] == apres                                # UN Redo


def ids_bindings(e):
    return {b["bindingId"] for b in e.get("bindings") or []}


# ------------------------------------------------------------------------------------------------------------------
def test_tx1_forme_1px_et_tableau_reduit_hauteur_largeur_meme_slide(app):
    """T-X1 — P8-01 (B1) × P8-10A/B/D2 (B5)."""
    page, pid = app([{"rows": 2, "cols": 2, "values": [["a", 1], ["b", 2]], "style": STYLE,
                      "layout": {"x": .1, "y": .1, "width": .5, "height": .2, "rotation": 0}}])
    modifier(page, pid, "p.slides[0].elements.push(" + forme("px", .7, .7, **{"w": PX["width"], "h": PX["height"]}) + ")")
    p0 = save(page, pid)
    t0, px0 = els(p0)["t0"], els(p0)["px"]
    assert (px0["layout"]["width"], px0["layout"]["height"]) == (PX["width"], PX["height"])
    cadre(page, pid, 1.905)                                                          # hauteur réduite de moitié
    p1 = project(page, pid)
    assert lignes(page, pid) == (4, 10) and els(p1)["t0"]["style"]["rowStyles"]["r1"]["heightRefPt"] == 2.5
    assert els(p1)["px"] == px0                                                       # la forme de 1 px n'a pas bougé
    cadre(page, pid, 2.5, "Largeur")                                                  # largeur réduite (hx puis polices)
    p2 = project(page, pid)
    k = page.evaluate(FACTEUR, els(p2)["t0"])
    taille = page.evaluate("([e]) => e.style.fontSizePt || 11", [els(p2)["t0"]])
    assert page.evaluate("([v, k]) => DeckMaker.workspace.tables.fitSize(v, k)", [taille, k]) >= 2   # plancher 2 pt
    assert els(p2)["px"] == px0
    fond(page)
    page.keyboard.press("Control+z")                                                  # UN Undo = la largeur seule
    p3 = save(page, pid)
    assert els(p3)["t0"]["layout"] == els(p1)["t0"]["layout"] and els(p3)["px"] == px0
    cadre(page, pid, 16.93, "Largeur")
    cadre(page, pid, 3.81)
    p4 = project(page, pid)
    assert lignes(page, pid) == (5, 20) and "heightRefPt" not in els(p4)["t0"]["style"]["rowStyles"]["r1"]   # réversible
    assert els(p4)["t0"]["style"]["columnStyles"] == t0["style"]["columnStyles"] and els(p4)["px"] == px0
    assert abs(els(p4)["t0"]["layout"]["width"] - t0["layout"]["width"]) < 1e-3 and abs(els(p4)["t0"]["layout"]["height"] - t0["layout"]["height"]) < 1e-3


def test_tx2_cadenas_groupe_et_references_mode_calcul(app):
    """T-X2 — P8-03 (B1) × P8-04/P8-06 (B4) × P8-07/P8-08 références par clic (B5)."""
    page, pid = app([{"rows": 3, "cols": 3, "values": [[1, 2, None], [3, 4, None], [None, None, None]],
                      "layout": {"x": .05, "y": .1, "width": .4, "height": .3, "rotation": 0}}])
    modifier(page, pid, "p.slides[0].elements.push(" + forme("ga", .6, .1, gid="grp-l", nom="Verrou", locked=True) + ", "
             + forme("gb", .6, .3, gid="grp-l", nom="Verrou", locked=True) + ")")
    calc = page.locator("[data-ref=btnCalc]")
    if calc.get_attribute("aria-checked") != "true":
        calc.click()
    expect(calc).to_have_attribute("aria-checked", "true")
    cell(page, 3, 3).click()
    page.keyboard.type("=")
    cell(page, 1, 1).click()                                                          # référence par clic (bindCellRefPick)
    page.keyboard.type("+")
    cell(page, 2, 2).click()
    expect(fx(page)).to_have_value("=A1+B2")
    page.keyboard.press("Enter")
    expect(cell(page, 3, 3)).to_have_text("5")
    p = save(page, pid)
    assert els(p)["t0"]["content"]["rows"][2]["cells"]["c3"]["formula"]["expr"] == "=A1+B2"
    assert els(p)["ga"]["locked"] is True and els(p)["gb"]["locked"] is True             # aucun déverrouillage involontaire
    clic(page, "ga")                                                                  # le groupe est sélectionné
    assert page.locator(".dm-workspace-slide .dm-workspace-el--selected").count() == 2
    noeud(page, "ga").locator(".dm-workspace-el__lock").click()                       # cadenas P8-03 sur un membre
    page.wait_for_function("!document.querySelector('.dm-workspace-slide .dm-workspace-el--selected.dm-workspace-el--locked')")
    q = save(page, pid)
    assert els(q)["ga"] == dict(els(p)["ga"], locked=False) and els(q)["gb"] == dict(els(p)["gb"], locked=False)
    assert els(q)["t0"] == els(p)["t0"]                                               # formule et tableau intacts
    fond(page)
    page.keyboard.press("Control+z")                                                  # un seul pas pour le groupe
    assert els(save(page, pid))["ga"]["locked"] is True


def test_tx3_objets_1px_collages_classique_plans_groupe_toutes_slides(app):
    """T-X3 — P8-01 (B1) × P8-02/P8-05/P8-05.5 (B4) : 1 px conservé, jamais le plancher générique de 2 %."""
    page, pid = app([{"rows": 2, "cols": 2, "layout": {"x": .05, "y": .05, "width": .3, "height": .2, "rotation": 0}}])
    modifier(page, pid, slides_vides(1) + "; p.slides[0].elements.push("
             + forme("px", .5, .5, PX["width"], PX["height"]) + ", "
             + forme("gp1", .7, .5, PX["width"], PX["height"], gid="grp-px", nom="Pixels") + ", "
             + forme("gp2", .72, .52, PX["width"], PX["height"], gid="grp-px", nom="Pixels", kind="text") + ")")
    p0 = save(page, pid)
    n0 = len(p0["slides"][0]["elements"])

    def un_px(e):
        return abs(e["layout"]["width"] - PX["width"]) < 1e-9 and abs(e["layout"]["height"] - PX["height"]) < 1e-9

    clic(page, "px")
    page.keyboard.press("Control+c")
    page.keyboard.press("Control+v")                                                  # classique (pasteElement : C2)
    compte(page, n0 + 1)
    ruban_coller(page, "Coller au premier plan")
    compte(page, n0 + 2)
    ruban_coller(page, "Coller à l’arrière-plan")
    compte(page, n0 + 3)
    p1 = save(page, pid)
    neufs = [e for e in p1["slides"][0]["elements"] if e["elementId"] not in els(p0)]
    assert len(neufs) == 3 and all(un_px(e) for e in neufs), [e["layout"] for e in neufs]
    assert p1["slides"][0]["elements"][0] in neufs and p1["slides"][0]["elements"][-1] in neufs   # arrière / premier plan
    fond(page)
    clic(page, "gp1")                                                                 # groupe de deux objets de 1 px
    page.keyboard.press("Control+c")
    toutes(page, "classique")
    compte(page, n0 + 5)
    p2 = save(page, pid)
    for s in (0, 1):
        g = [e for e in p2["slides"][s]["elements"] if e.get("groupName") == "Pixels" and e["elementId"] not in ("gp1", "gp2")]
        assert len(g) == 2 and all(un_px(e) for e in g) and g[0]["groupId"] == g[1]["groupId"] != "grp-px"
        assert [e["kind"] for e in g] == ["shape", "text"]
    for e in p2["slides"][0]["elements"]:
        if e["elementId"] in ("px", "gp1", "gp2"):
            assert un_px(e)


def test_tx4_groupe_renomme_volet_entree_echap_f5_toutes_slides(app):
    """T-X4 — P8-06 volet (B4) × P8-08 Entrée/Échap (B5) × P8-05.5 (B4)."""
    page, pid = app([{"rows": 2, "cols": 2, "values": [["x", 1], ["y", 2]],
                      "layout": {"x": .05, "y": .05, "width": .3, "height": .2, "rotation": 0}}])
    modifier(page, pid, slides_vides(2) + "; p.slides[0].elements.push(" + forme("g1", .5, .5, gid="grp-n") + ", "
             + forme("g2", .7, .5, gid="grp-n") + ")")
    t_avant = els(save(page, pid))["t0"]
    pane, _ = volet(page)
    row = pane.locator(".dm-selpane__item--group")
    row.locator(".dm-selpane__name").dblclick()
    pane.locator(".dm-selpane__rename").fill("Bandeau P8")
    pane.locator(".dm-selpane__rename").press("Enter")                                 # Entrée valide le nom (pas l'édition de cellule)
    expect(row.locator(".dm-selpane__name")).to_have_text("Bandeau P8")
    row.locator(".dm-selpane__name").dblclick()
    pane.locator(".dm-selpane__rename").fill("Nom abandonné")
    pane.locator(".dm-selpane__rename").press("Escape")                                # Échap annule
    expect(row.locator(".dm-selpane__name")).to_have_text("Bandeau P8")
    p = save(page, pid)
    assert els(p)["g1"]["groupName"] == els(p)["g2"]["groupName"] == "Bandeau P8" and els(p)["t0"] == t_avant
    page.reload()
    page.wait_for_selector("[data-dm-element-id='g1']")
    assert els(project(page, pid))["g1"]["groupName"] == "Bandeau P8"                  # F5
    clic(page, "g1")
    page.keyboard.press("Control+c")
    toutes(page, "classique")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === 5")
    q = save(page, pid)
    gids = set()
    for s in range(3):
        g = [e for e in q["slides"][s]["elements"] if e.get("groupName") == "Bandeau P8" and e["elementId"] not in ("g1", "g2")]
        assert len(g) == 2 and g[0]["groupId"] == g[1]["groupId"]
        gids.add(g[0]["groupId"])
    assert len(gids) == 3 and "grp-n" not in gids                                     # noms identiques, groupes indépendants
    assert els(q)["t0"] == t_avant


def test_tx5_tableau_compacte_formules_dataloader_copie_sur_cinq_slides(app):
    """T-X5 — scénario prioritaire : P8-10 (B5, hauteurs personnalisées, compactage, heightRefPt) × P8-07 (B5, formules)
    × liaison DataLoader × P8-05.5 (B4, toutes les slides). 1 original + 5 copies = 6 tableaux natifs à l'export."""
    style = {"rowStyles": {"r1": {"heightPt": 5}, "r2": {"heightPt": 20}, "r3": {"heightPt": 20}},
             "cellStyles": {"r2": {"c1": {"format": {"kind": "percent", "decimals": 1, "currency": None}}}}}
    page, pid = app([{"rows": 3, "cols": 3, "values": [[1, None, None], [0.025, None, None], [None, None, None]], "link": True,
                      "style": style, "layout": {"x": .1, "y": .1, "width": .5, "height": .3, "rotation": 0}}])
    modifier(page, pid, slides_vides(4))
    cell(page, 3, 3).click(); fx(page).fill("=A1+B1"); page.keyboard.press("Enter")
    cell(page, 2, 3).click(); fx(page).fill("=SOMME(A1:A2)"); page.keyboard.press("Enter")
    base = save(page, pid)
    t = els(base)["t0"]
    assert t["bindings"] and t["bindings"][0]["seriesId"] and t["content"]["rows"][0]["cells"]["c2"]["bindingId"] == "financial-0"
    lie = t["content"]["rows"][0]["cells"]["c2"]["value"]
    assert abs(t["content"]["rows"][2]["cells"]["c3"]["value"] - (1 + lie)) < 1e-9 and abs(t["content"]["rows"][1]["cells"]["c3"]["value"] - 1.025) < 1e-9
    cadre(page, pid, 1.0)                                                            # réduction jusqu'au compactage
    red = project(page, pid)
    tr = els(red)["t0"]
    k = page.evaluate(FACTEUR, tr)
    assert k < 1 and tr["style"]["rowStyles"]["r1"].get("heightRefPt"), (k, tr["style"]["rowStyles"])
    eff = page.evaluate("([v, k]) => DeckMaker.workspace.tables.fitSize(v, k)", [tr["style"].get("fontSizePt") or 11, k])
    assert eff >= 2
    entier(page)
    page.keyboard.press("Control+c")
    fond(page)
    toutes(page, "classique")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide .dm-workspace-el--table').length === 2")
    apres = save(page, pid)
    copies = [e for s in apres["slides"] for e in s["elements"] if e["kind"] == "table" and e["elementId"] != "t0"]
    assert len(copies) == 5 and len({e["elementId"] for e in copies}) == 5
    tous_bid = [ids_bindings(e) for e in copies] + [ids_bindings(tr)]
    assert all(b for b in tous_bid) and len(set().union(*tous_bid)) == sum(len(b) for b in tous_bid)   # liaisons indépendantes
    for c in copies:
        assert [b["seriesId"] for b in c["bindings"]] == [b["seriesId"] for b in tr["bindings"]]
        assert c["style"] == tr["style"] and c["layout"] == tr["layout"]               # heightRefPt, formats, cadre
        assert c["content"]["rows"][2]["cells"]["c3"]["formula"]["expr"] == "=A1+B1"
        for r in (1, 2):
            fc, fo = c["content"]["rows"][r]["cells"]["c3"], tr["content"]["rows"][r]["cells"]["c3"]
            diff = {k: (fc["formula"].get(k), fo["formula"].get(k)) for k in set(fc["formula"]) | set(fo["formula"]) if fc["formula"].get(k) != fo["formula"].get(k)}
            # signature = clé du cache P7-12 (elementId + liaisons, calculation-model.js) : propre à chaque copie, par construction
            assert fc["value"] == fo["value"] and set(diff) == {"signature"}, diff                     # formule et résultat
        lien = c["content"]["rows"][0]["cells"]["c2"]
        assert lien["value"] == lie and lien["bindingId"] in ids_bindings(c), c["elementId"]         # valeur reliée, liaison propre
        assert page.evaluate(FACTEUR, c) == k, c["elementId"]                                       # compactage de CETTE copie
    for r in (1, 2):
        sig = [e["content"]["rows"][r]["cells"]["c3"]["formula"]["signature"] for e in copies + [tr]]
        assert len(set(sig)) == 6                                                                        # copies indépendantes
    undo_redo(page, pid, red["slides"], apres["slides"])
    page.reload()
    page.wait_for_selector("[data-dm-element-id='t0'] td")
    assert project(page, pid)["slides"] == apres["slides"]                             # F5
    z = exporter(page, pid)
    natifs, images, tailles = 0, 0, set()
    for i in range(5):
        xml = z.read(f"ppt/slides/slide{i + 1}.xml").decode("utf-8")
        natifs += xml.count("<a:tbl>")
        images += xml.count("<p:pic>")
        tailles |= set(re.findall(r'<a:rPr[^>]* sz="(\d+)"', xml))
    assert natifs == 6 and images == 0, (natifs, images)                              # 1 original + 5 copies
    assert tailles == {str(round(eff * 100))}, (tailles, eff)                          # même taille effective partout
    # agrandir une copie (slide 3) : retour aux hauteurs et proportions initiales
    page.locator("[data-ref=thumbList] .dm-workspace-thumb").nth(2).click()
    cid = apres["slides"][2]["elements"][0]["elementId"]
    noeud(page, cid).locator("td").first.click()
    noeud(page, cid).locator("td").first.click(modifiers=["Alt"])
    champ(page, "Hauteur").fill("5,715"); champ(page, "Hauteur").press("Enter")
    fin = save(page, pid)
    c3 = fin["slides"][2]["elements"][0]
    assert [c3["style"]["rowStyles"][r]["heightPt"] for r in ("r1", "r2", "r3")] == [5, 20, 20]
    assert "heightRefPt" not in c3["style"]["rowStyles"]["r1"] and page.evaluate(FACTEUR, c3) == 1
    assert fin["slides"][0] == apres["slides"][0]                                       # les autres copies inchangées


def test_tx6_clavier_entree_f2_echap_menus_et_saisie_police(app):
    """T-X6 — P8-08 (B5) × P8-05 menus en cascade (B4) × P8-10C saisie de la taille (B5)."""
    page, pid = app([{"rows": 2, "cols": 2, "values": [["a", 1], ["b", 2]],
                      "layout": {"x": .05, "y": .05, "width": .4, "height": .2, "rotation": 0}}])
    p0 = save(page, pid)
    n0 = len(p0["slides"][0]["elements"])
    cell(page, 1, 1).click()
    page.keyboard.press("Enter"); page.keyboard.type("XYZ"); page.keyboard.press("Escape")   # Entrée édite, Échap annule
    expect(cell(page, 1, 1)).to_have_text("a")
    page.keyboard.press("F2"); page.keyboard.type("b"); page.keyboard.press("Enter")         # F2 édite en fin de contenu
    expect(cell(page, 1, 1)).to_have_text("ab")
    expect(page.locator(".dm-fx__address")).to_have_text("A1")                              # sélection conservée
    page.keyboard.press("Enter"); page.keyboard.press("Enter")                              # Entrée sans modification : rien
    expect(cell(page, 1, 1)).to_have_text("ab")
    page.get_by_role("tab", name="Accueil", exact=True).click()
    s = page.get_by_role("textbox", name="Taille de police (saisie)")
    s.click(); page.keyboard.type("7"); page.keyboard.press("Enter")
    s.click(); s.fill("9"); page.keyboard.press("Escape")                                   # Échap : saisie abandonnée
    p1 = save(page, pid)
    assert els(p1)["t0"]["style"]["cellStyles"]["r1"]["c1"]["fontSizePt"] == 7
    assert els(p1)["t0"]["content"]["rows"][0]["cells"]["c1"]["value"] == "ab"
    # menu Coller en cascade : Échap ferme sans coller ; Ctrl+V sans objet copié : aucun collage fantôme
    page.locator(".dm-workspace-slide").click(button="right", position={"x": 600, "y": 450})
    menu = page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").last
    menu.locator(".dm-workspace-menu__item", has_text="Options de collage").click()
    page.keyboard.press("Escape"); page.keyboard.press("Escape")
    page.wait_for_timeout(300)
    p2 = save(page, pid)
    assert p2["slides"] == p1["slides"]                                                 # Échap : rien collé
    entier(page)
    page.keyboard.press("Control+c")
    fond(page)
    page.keyboard.press("Control+v")                                                    # UN Ctrl+V = UN tableau
    page.wait_for_timeout(800)
    p3 = save(page, pid)
    assert len(p3["slides"][0]["elements"]) == n0 + 1 and els(p3)["t0"] == els(p1)["t0"]


def test_tx7_tableau_compacte_dans_un_groupe_export_natif(app):
    """T-X7 — P8-04/P8-06 (B4, groupe nommé exporté en p:grpSp) × P8-10B (B5, compactage) : conflit C3."""
    spec = {"rows": 4, "cols": 2, "values": [["Actions", 1.5], ["Crédit", 2.25], ["Taux", 3.5], ["Total", 7.25]],
            "style": {"fontSizePt": 24}}
    page, pid = app([dict(spec, layout={"x": .05, "y": .1, "width": .35, "height": .12, "rotation": 0}),
                     dict(spec, layout={"x": .55, "y": .1, "width": .35, "height": .12, "rotation": 0})])
    modifier(page, pid, "const t0 = p.slides[0].elements[0], t1 = p.slides[0].elements[1]; t0.groupId = 'grp-t'; "
             "t0.groupName = 'Tableau groupé'; const g = " + forme("gs", .05, .5, gid="grp-t", nom="Tableau groupé")
             + "; p.slides[0].elements = [t0, g, t1]")
    p = save(page, pid)
    t0, t1 = els(p)["t0"], els(p)["t1"]
    k0, k1 = page.evaluate(FACTEUR, t0), page.evaluate(FACTEUR, t1)
    assert k0 == k1 < 1
    eff = page.evaluate("([v, k]) => DeckMaker.workspace.tables.fitSize(v, k)", [24, k0])
    z = exporter(page, pid)
    xml = z.read("ppt/slides/slide1.xml").decode("utf-8")
    assert "<p:pic>" not in xml and xml.count("<a:tbl>") == 2
    grp = re.search(r"<p:grpSp>.*?</p:grpSp>", xml, re.S).group(0)
    assert "<a:tbl>" in grp and 'name="Tableau groupé"' in grp                          # tableau natif DANS le groupe nommé
    hors = xml.replace(grp, "")
    tailles = lambda s: sorted(re.findall(r'<a:rPr[^>]* sz="(\d+)"', s.split("<a:tbl>", 1)[1].split("</a:tbl>", 1)[0]))  # noqa: E731
    assert tailles(grp) == tailles(hors) and set(tailles(grp)) == {str(round(eff * 100))}   # même rendu groupé ou non
    marges = lambda s: re.findall(r'<a:tcPr[^>]*marL="(\d+)"[^>]*marR="(\d+)"[^>]*marT="(\d+)"[^>]*marB="(\d+)"', s)  # noqa: E731
    assert marges(grp) == marges(hors)
    lignes_h = lambda s: re.findall(r'<a:tr h="(\d+)"', s)  # noqa: E731
    assert lignes_h(grp) == lignes_h(hors)


def test_tx8_contrat_combine_js_et_serveur_refus_sans_sauvegarde_partielle(app):
    """T-X8 — groupName (B4) + heightRefPt / 2 pt (B5) + formules (B5) + liaisons DataLoader, JS et Python."""
    page, pid = app([{"rows": 2, "cols": 2, "values": [[1, None], [None, None]], "link": True, "style": STYLE,
                      "layout": {"x": .1, "y": .1, "width": .4, "height": .1, "rotation": 0}}])
    cell(page, 2, 2).click(); fx(page).fill("=A1*2"); page.keyboard.press("Enter")
    save(page, pid)
    verdict = page.evaluate("""async ([id, frag]) => {
      const U = DeckMaker.utils, C = window.TRAME_CALCULATION_CAPABILITIES || {}, get = async () => (await fetch('api/projets/' + id)).json();
      const put = async q => { const r = await fetch('api/projets/' + id, {method: 'PUT', headers: {'Content-Type': 'application/json'},
                               body: JSON.stringify({projet: q, base: q.trame.revision, auteur: 'Test', calculationContract: C.contract, formulaSourceContract: C.formulaSources})}); return [r.status, await r.text()]; };
      const p = await get(), t = p.slides[0].elements[0];
      t.style.rowStyles.r1 = {heightPt: 4, heightRefPt: 2.5}; t.style.cellStyles = {r1: {c1: {fontSizePt: 2}}};
      t.groupId = 'grp-c'; t.groupName = 'Contrat combiné';
      const s = U.createElement('shape'); s.elementId = 'gc'; s.groupId = 'grp-c'; s.groupName = 'Contrat combiné';
      s.layout = {x: .6, y: .1, width: .1, height: .1, rotation: 0}; p.slides[0].elements.push(s);
      const v = U.validateProject(p), [st, txt] = await put(p);
      const ref = await get(), res = {valide: [v.ok, st, txt.slice(0, 300), v.ok ? '' : JSON.stringify(v.error).slice(0, 300)], invalides: {}};
      if (!v.ok || st !== 200) return res;
      const cas = {
        police_1pt: q => { q.slides[0].elements[0].style.cellStyles.r1.c1.fontSizePt = 1; },
        heightRefPt_0: q => { q.slides[0].elements[0].style.rowStyles.r1.heightRefPt = 0; },
        heightRefPt_texte: q => { q.slides[0].elements[0].style.rowStyles.r1.heightRefPt = 'abc'; },
        groupName_sans_groupId: q => { const e = q.slides[0].elements[1]; delete e.groupId; },
      };
      for (const [nom, f] of Object.entries(cas)) {
        const q = structuredClone(ref); f(q);
        const js = U.validateProject(q).ok, [st2, txt2] = await put(q), apres = await get();
        res.invalides[nom] = [js, st2, JSON.stringify(apres) === JSON.stringify(ref), txt2.slice(0, 160)];
      }
      res.ref = ref; return res; }""", [pid, None])
    assert verdict["valide"][0] is True and verdict["valide"][1] == 200, verdict["valide"]
    t = verdict["ref"]["slides"][0]["elements"][0]
    assert t["groupName"] == "Contrat combiné" and t["style"]["rowStyles"]["r1"]["heightRefPt"] == 2.5
    assert t["style"]["cellStyles"]["r1"]["c1"]["fontSizePt"] == 2 and t["bindings"]
    assert t["content"]["rows"][1]["cells"]["c2"]["formula"]["expr"] == "=A1*2"
    for nom, (js, st, inchange, txt) in verdict["invalides"].items():
        assert js is False and st == 422 and inchange, (nom, js, st, inchange, txt)        # refus cohérents, rien d'écrit


def test_tx9_toutes_slides_groupe_tableau_image_atomique_puis_refus_format(app):
    """T-X9 — P8-02/P8-04/P8-05.5 (B4) × tableau P8-10 (B5) : un Undo/Redo ; option A (format différent) intégrale."""
    page, pid = app([{"rows": 2, "cols": 2, "values": [["x", 1], ["y", 2]], "link": True,
                      "layout": {"x": .05, "y": .05, "width": .3, "height": .2, "rotation": 0}}])
    modifier(page, pid, slides_vides(2) + "; p.slides[0].elements.push(" + forme("ga", .5, .1, gid="grp-x", nom="Logo", locked=True)
             + ", " + forme("gb", .7, .1, gid="grp-x", nom="Logo") + ", " + forme("img", .5, .5, .1, .08, kind="image") + ")")
    base = save(page, pid)
    fond(page)
    page.keyboard.press("Control+a")                                                 # groupe + tableau + image
    assert page.locator(".dm-workspace-slide .dm-workspace-el--selected").count() == 4
    page.keyboard.press("Control+c")
    toutes(page, "classique")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === 8")
    apres = save(page, pid)
    for s0, s1 in zip(base["slides"], apres["slides"]):
        neufs = [e for e in s1["elements"] if e["elementId"] not in {x["elementId"] for x in s0["elements"]}]
        assert sorted(e["kind"] for e in neufs) == ["image", "shape", "shape", "table"]
        g = [e for e in neufs if e.get("groupName") == "Logo"]
        assert [e["locked"] for e in g] == [True, False] and g[0]["groupId"] == g[1]["groupId"] != "grp-x"
    undo_redo(page, pid, base["slides"], apres["slides"])
    # option A : une slide portrait → refus intégral, rien de modifié, historique inchangé
    page.keyboard.press("Control+m")
    page.wait_for_function("() => document.querySelectorAll('[data-ref=thumbList] .dm-workspace-thumb').length === 4")
    for onglet in ("Affichage", "Insertion", "Accueil", "Disposition"):
        tab = page.get_by_role("tab", name=onglet, exact=True)
        if not tab.count():
            continue
        tab.click()
        bouton = page.locator('.dm-workspace-ribbon [aria-label="Orientation de la slide"]')
        if bouton.count() and bouton.first.is_visible():
            break
    bouton.first.click()
    choisir(page, "Portrait")
    portrait = save(page, pid)
    page.locator("[data-ref=thumbList] .dm-workspace-thumb").nth(0).click()
    clic(page, "img")
    page.keyboard.press("Control+c")
    toutes(page, "classique")
    toast = page.locator(".dm-workspace-toast").last.inner_text()
    assert "refusé" in toast and "Aucune slide modifiée" in toast
    page.wait_for_timeout(300)
    assert save(page, pid)["slides"] == portrait["slides"]
    page.keyboard.press("Control+z")                                                 # annule l'orientation : le refus n'a rien empilé
    remis = save(page, pid)
    assert remis["slides"][1].get("orientation", "landscape") == "landscape"
    assert [s["elements"] for s in remis["slides"]] == [s["elements"] for s in portrait["slides"]]


def test_tx10_heightrefpt_cycles_copie_duplication_toutes_slides_groupe_f5(app):
    """T-X10 — heightRefPt (B5, D2) × P8-02/P8-04/P8-05.5 (B4) : la référence de hauteur suit l'objet partout."""
    page, pid = app([{"rows": 2, "cols": 2, "values": [["a", 1], ["b", 2]], "style": STYLE,
                      "layout": {"x": .05, "y": .1, "width": .4, "height": .2, "rotation": 0}}])
    modifier(page, pid, slides_vides(1) + "; p.slides[0].elements.push(" + forme("sh", .6, .6) + ")")
    for cm in (1.143, 2.5, 0.8, 1.905):
        cadre(page, pid, cm)
    t = tableau(page, pid)
    ref = t["style"]["rowStyles"]
    assert ref["r1"]["heightRefPt"] == 2.5 and lignes(page, pid) == (4, 10)
    entier(page); page.keyboard.press("Control+c"); fond(page); page.keyboard.press("Control+v")     # copie (pasteElement)
    page.wait_for_function(TABLES + " === 2")
    page.keyboard.press("Control+d")                                                               # duplication de la copie
    page.wait_for_function(TABLES + " === 3")
    page.keyboard.press("Control+c"); fond(page)                                                   # le duplicata
    toutes(page, "classique")                                                                       # + 2 (slides 1 et 2)
    page.wait_for_function(TABLES + " === 4")
    p = save(page, pid)
    tabs = [e for s in p["slides"] for e in s["elements"] if e["kind"] == "table"]
    assert len(tabs) == 5 and all(e["style"]["rowStyles"] == ref for e in tabs)
    modifier(page, pid, "p.slides[0].elements.forEach(e => { if (e.kind === 'table' && e.elementId !== 't0') e.layout.y = .62; })")   # copies écartées de t0
    noeud(page, "t0").locator("td").first.click(); noeud(page, "t0").locator("td").first.click(modifiers=["Alt"])
    clic(page, "sh", modifiers=["Control"])
    page.keyboard.press("Control+g")                                                                # groupement
    g = save(page, pid)
    assert els(g)["t0"]["groupId"] and els(g)["t0"]["style"]["rowStyles"] == ref
    clic(page, "sh")
    page.keyboard.press("Control+Shift+g")                                                          # dissociation
    d = save(page, pid)
    assert not els(d)["t0"].get("groupId") and els(d)["t0"]["style"]["rowStyles"] == ref
    undo_redo(page, pid, g["slides"], d["slides"])
    page.reload()
    page.wait_for_selector("[data-dm-element-id='t0'] td")
    assert project(page, pid)["slides"] == d["slides"]
    cadre(page, pid, 3.81)                                                                           # t0 : retour exact
    rs = els(project(page, pid))["t0"]["style"]["rowStyles"]
    assert (rs["r1"]["heightPt"], rs["r2"]["heightPt"]) == (5, 20)


def test_tx11_police_28_verrouille_cadenas_p803_puis_agrandi(app):
    """T-X11 — P8-10 D3/D5 (B5) × P8-03 cadenas (B1)."""
    valeurs = [["Actions", 1.5], ["Crédit", 2.25], ["Taux", 3.5], ["Total", 7.25]]
    page, pid = app([{"rows": 4, "cols": 2, "values": valeurs, "locked": True,
                      "layout": {"x": .1, "y": .1, "width": .4, "height": .2, "rotation": 0}}])
    e = save(page, pid)["slides"][0]["elements"][0]
    cell(page, 1, 1).click(); cell(page, 4, 2).click(modifiers=["Shift"])
    page.get_by_role("tab", name="Accueil", exact=True).click()
    s = page.get_by_role("textbox", name="Taille de police (saisie)")
    s.click(); page.keyboard.type("28"); page.keyboard.press("Enter")
    e1 = save(page, pid)["slides"][0]["elements"][0]
    assert e1["locked"] is True and e1["layout"] == e["layout"]
    k = page.evaluate(FACTEUR, e1)
    eff = page.evaluate("([v, k]) => DeckMaker.workspace.tables.fitSize(v, k)", [28, k])
    assert k < 1 and 2 <= eff < 28
    cell(page, 1, 1).click()
    expect(s).to_have_value(str(eff))                                                 # taille effective affichée
    entier(page)
    noeud(page, "t0").locator(".dm-workspace-el__lock").click()                       # cadenas P8-03
    page.wait_for_function("!document.querySelector(\".dm-workspace-slide [data-dm-element-id='t0'].dm-workspace-el--locked\")")
    e2 = save(page, pid)["slides"][0]["elements"][0]
    assert e2 == dict(e1, locked=False)                                               # seul le verrou change
    entier(page); champ(page, "Hauteur").fill("17,145"); champ(page, "Hauteur").press("Enter")
    e3 = save(page, pid)["slides"][0]["elements"][0]
    assert page.evaluate(FACTEUR, e3) == 1 and e3["style"]["cellStyles"] == e1["style"]["cellStyles"]   # 28 pt restaurés
