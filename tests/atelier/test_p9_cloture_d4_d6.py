"""Phase 9 batch 01, dernière clôture — D4 (restauration individuelle des contours en sélection multiple) et D6 côté
JavaScript (contrats.js : style.restoreStroke), sur le vrai Workspace (serveur Trame réel, Edge, données synthétiques).

Les propriétés ENREGISTRÉES de chaque forme sont vérifiées (pas seulement l'apparence).
"""
from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, serveur
from test_selection_alignement import enregistrer
from test_p9_03_bordures_cadres import bordures, capture, choisir
from aides_ruban import choisir_couleur

FORMES = """[['sh-a', .05, '#C00000', 2, 'dotted'], ['sh-b', .25, '#24528F', 1, null], ['sh-c', .45, '#12B76A', 3, 'dashed'],
  ['sh-d', .65, '#1D2939', 1.5, null]].map(([id, x, stroke, w, dash]) => { const e = U.createElement('shape');
    Object.assign(e, {elementId: id, name: id, layout: {x, y: .62, width: .14, height: .14, rotation: 0}});
    e.style = Object.assign({fill: '#DCE6F5', stroke, strokeWidthPt: w}, dash ? {strokeDash: dash} : {}); return e; })
  .concat([(() => { const l = U.createElement('shape'); Object.assign(l, {elementId: 'ln-1', name: 'ln-1',
    layout: {x: .82, y: .68, width: .14, height: .01, rotation: 0}}); l.content.shapeType = 'line';
    l.style = {fill: null, stroke: '#344054', strokeWidthPt: 1}; return l; })()])"""
ROUGE = {"fill": "#DCE6F5", "stroke": "#C00000", "strokeWidthPt": 2, "strokeDash": "dotted"}
BLEU = {"fill": "#DCE6F5", "stroke": "#24528F", "strokeWidthPt": 1}
VERT = {"fill": "#DCE6F5", "stroke": "#12B76A", "strokeWidthPt": 3, "strokeDash": "dashed"}


def styles(page, pid, *ids):
    els = {e["elementId"]: e for e in serveur(page, pid)["slides"][0]["elements"]}
    return [els[i]["style"] for i in ids]


def off(st):
    return dict(st, stroke=None, restoreStroke=st["stroke"])


def interrupteur(page):
    m = bordures(page)
    m.locator(".dm-workspace-frame-picker__switch").click()
    page.keyboard.press("Escape")


def clic(page, eid, ctrl=False):
    if eid == "ln-1":
        b = page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']").bounding_box()
        if ctrl: page.keyboard.down("Control")
        page.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
        if ctrl: page.keyboard.up("Control")
    else:
        page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']").click(position={"x": 12, "y": 12}, modifiers=["Control"] if ctrl else None)


def selection(page, *ids):
    page.keyboard.press("Escape")
    for i, eid in enumerate(ids):
        clic(page, eid, ctrl=bool(i))
    page.get_by_role("tab", name="Accueil", exact=True).click()


def test_d4_chaque_forme_retrouve_son_contour(ws):  # noqa: F811
    page, pid = ws(elements_de_test()[:1], ajouts=FORMES)
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='sh-a']")
    assert styles(page, pid, "sh-a", "sh-b", "sh-c") == [ROUGE, BLEU, VERT]
    # 1. OFF collectif : chaque forme mémorise SA couleur ; épaisseur et tirets propres conservés
    selection(page, "sh-a", "sh-b", "sh-c")
    interrupteur(page)
    enregistrer(page)
    assert styles(page, pid, "sh-a", "sh-b", "sh-c") == [off(ROUGE), off(BLEU), off(VERT)]
    # 2. ON collectif : restauration individuelle (jamais la couleur de l'objet principal)
    interrupteur(page)
    enregistrer(page)
    assert styles(page, pid, "sh-a", "sh-b", "sh-c") == [ROUGE, BLEU, VERT]
    capture(page, "D4-on-collectif-contours-individuels")
    # 3. Undo / Redo : un seul pas pour les trois formes
    page.keyboard.press("Escape")
    page.keyboard.press("Control+z")
    enregistrer(page)
    assert styles(page, pid, "sh-a", "sh-b", "sh-c") == [off(ROUGE), off(BLEU), off(VERT)]
    page.keyboard.press("Control+y")
    enregistrer(page)
    assert styles(page, pid, "sh-a", "sh-b", "sh-c") == [ROUGE, BLEU, VERT]
    # 4. Sélection mixte : sh-b désactivé seul ; ON sur sh-a (actif) + sh-b (principal, désactivé) + ligne
    selection(page, "sh-b")
    interrupteur(page)
    selection(page, "sh-a", "ln-1", "sh-b")
    interrupteur(page)
    enregistrer(page)
    a, b, ligne = styles(page, pid, "sh-a", "sh-b", "ln-1")
    assert a == ROUGE and b == BLEU and ligne == {"fill": None, "stroke": "#344054", "strokeWidthPt": 1}   # actif non écrasé
    # 5. Couleur commune volontaire : appliquée à toutes, mémoire effacée, épaisseurs propres gardées
    selection(page, "sh-a", "sh-b", "sh-c")
    interrupteur(page)                                                  # OFF (principal sh-c actif)
    choisir_couleur(page, "Couleur des bordures", "#000000")
    enregistrer(page)
    assert styles(page, pid, "sh-a", "sh-b", "sh-c") == [dict(ROUGE, stroke="#000000"), dict(BLEU, stroke="#000000"), dict(VERT, stroke="#000000")]
    page.keyboard.press("Escape")
    page.keyboard.press("Control+z")                                    # retour à OFF (mémoires propres)
    enregistrer(page)
    assert styles(page, pid, "sh-a", "sh-b", "sh-c") == [off(ROUGE), off(BLEU), off(VERT)]
    # 6. Copie / duplication pendant OFF : chaque copie garde SA mémoire (copier-coller multiple P8-02, Ctrl+D d'un
    #    objet seul) ; F5 puis ON
    selection(page, "sh-a", "sh-b")
    page.keyboard.press("Control+c")
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+v")
    selection(page, "sh-c")
    page.keyboard.press("Control+d")
    enregistrer(page)
    copies = [e["style"] for e in serveur(page, pid)["slides"][0]["elements"] if e["kind"] == "shape" and e["elementId"] not in ("sh-a", "sh-b", "sh-c", "sh-d", "ln-1")]
    assert sorted(copies, key=str) == sorted([off(ROUGE), off(BLEU), off(VERT)], key=str), copies
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='sh-a']")
    assert styles(page, pid, "sh-a", "sh-b", "sh-c") == [off(ROUGE), off(BLEU), off(VERT)]
    selection(page, "sh-a", "sh-b", "sh-c")
    interrupteur(page)
    enregistrer(page)
    assert styles(page, pid, "sh-a", "sh-b", "sh-c", "sh-d") == [ROUGE, BLEU, VERT, {"fill": "#DCE6F5", "stroke": "#1D2939", "strokeWidthPt": 1.5}]


VALEURS = [("absente", None, True), ("#FF0000", "#FF0000", True), ("#GG0000", "#GG0000", False), ("{}", {}, False),
           ("{a}", {"a": "#FF0000"}, False), ("[]", [], False), ("[#]", ["#FF0000"], False), ("5", 5, False),
           ("True", True, False), ("null", "NULL", False), ("vide", "", False), ("#FF00", "#FF00", False)]


def test_d6_restore_stroke_contrats_js(ws):  # noqa: F811
    """Mêmes valeurs que le test serveur (tests/test_p9_cloture_d5_d6.py) : contrats.js donne le même verdict."""
    page, pid = ws(elements_de_test()[:1], ajouts=FORMES)
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='sh-a']")
    verdict = lambda js: page.evaluate("""async js => { const p = await (await fetch('api/projets/""" + pid + """')).json();
      const e = Object.fromEntries(p.slides[0].elements.map(x => [x.elementId, x])); (new Function('e', js))(e);
      return DeckMaker.utils.validateProject(p).ok; }""", js)
    for cas, valeur, accepte in VALEURS:
        v = "null" if valeur == "NULL" else __import__("json").dumps(valeur)
        js = "e['sh-a'].style.stroke = null;" + ("" if cas == "absente" else f"e['sh-a'].style.restoreStroke = {v};")
        assert verdict(js) is accepte, cas
    assert verdict("e['el-tab'].style.restoreStroke = '#FF0000';") is False          # tableau : incompatible
    assert verdict("e['ln-1'].style.restoreStroke = '#FF0000';") is False            # ligne : incompatible
    assert verdict("e['sh-a'].style.restoreStroke = '#FF0000';") is False            # contour actif : incohérent
