"""P12-17, micro-batch après contre-audit (C1, C2, C3) : insertion et croissance de tableaux hors slide.
Moteur réel (table-structure.js) dans le Workspace réel ; cas reproduits par le contre-audit indépendant, plus un balayage
de cohérence avec le validateur de projet (layoutInWorkspace, même règle que trame/projets.py)."""
import pytest

from test_p12_17_hors_slide_workspace import controle_js, ws  # noqa: F401
from test_phase5_sidebar_donnees import trame  # noqa: F401   (fixture « trame » requise par ws)

DEUX_LIGNES_100PT = """(layout, opts) => { const T = DeckMaker.workspace.tableStructure;
  const e = DeckMaker.utils.createElement('table'); e.layout = layout;
  e.content.rows = e.content.rows.slice(0, 2);
  e.style.rowStyles = e.style.rowStyles || {};
  e.content.rows.forEach(r => { e.style.rowStyles[r.rowKey] = {heightPt: 100}; });
  return e; }"""


def table(page, layout):
    return page.evaluate("(l) => (" + DEUX_LIGNES_100PT + ")(l)", layout)


def test_c1_insertion_dans_un_tableau_hors_slide_et_garde_historique_dans_la_slide(ws):
    page, pid = ws()
    r = page.evaluate("""([mk]) => { const T = DeckMaker.workspace.tableStructure, g = {slideWidthPt: 960, slideHeightPt: 540};
      const make = new Function('return ' + mk)()
      const res = {};
      const cas = {
        gauche:  {x: -0.2, y: 0.2, width: 0.4, height: 0.4, rotation: 0},     // dépasse à gauche
        dessous: {x: 0.2, y: 0.8, width: 0.4, height: 0.4, rotation: 0},      // dépasse en bas
        dehors:  {x: -2, y: 0.2, width: 0.4, height: 0.4, rotation: 0},       // entièrement dehors
        dedans:  {x: 0.2, y: 0.8, width: 0.4, height: 0.19, rotation: 0},     // entièrement dans la slide : refus historique
      };
      for (const [nom, l] of Object.entries(cas)) {
        const e = make(l); const ligne = T.insert(e, 'row', 1, g), col = T.insert(e, 'column', 1, g);
        res[nom] = {ligne: ligne.ok, colonne: col.ok, msg: ligne.message || col.message || null,
                    valide: ligne.ok ? DeckMaker.utils.layoutInWorkspace(ligne.element.layout) : null,
                    y: ligne.ok ? ligne.element.layout.y : null};
      }
      return res; }""", [DEUX_LIGNES_100PT.replace("(layout, opts) =>", "layout =>")])
    for nom in ("gauche", "dessous", "dehors"):
        assert r[nom]["ligne"] and r[nom]["colonne"], (nom, r[nom])           # avant le correctif : « dépasserait les limites de la slide »
        assert r[nom]["valide"] is True, (nom, r[nom])
    assert r["gauche"]["y"] == 0.2 and r["dessous"]["y"] == 0.8, r           # jamais déplacé
    assert not r["dedans"]["ligne"] and "limites de la slide" in r["dedans"]["msg"], r["dedans"]   # comportement historique conservé
    controle_js(page)


def test_c2_aucun_repositionnement_sur_les_quatre_cotes_et_rotation(ws):
    page, pid = ws()
    r = page.evaluate("""([mk]) => { const T = DeckMaker.workspace.tableStructure;
      const make = new Function('return ' + mk)();
      const out = {};
      const cas = {
        gauche:   {x: -0.2, y: 0.95, width: 0.3, height: 0.04, rotation: 0},   // cas du contre-audit : dépasse à gauche, bas de slide
        droite:   {x: 0.85, y: 0.5, width: 0.3, height: 0.04, rotation: 0},
        haut:     {x: 0.3, y: -0.02, width: 0.3, height: 0.04, rotation: 0},
        pivote:   {x: 0.35, y: 0.5, width: 0.3, height: 0.04, rotation: 90},   // largeur 0,3 pivotée : boîte plus haute que large
        dedans:   {x: 0.3, y: 0.9, width: 0.3, height: 0.04, rotation: 0},     // entièrement dans la slide : remonté (historique)
      };
      for (const [nom, l] of Object.entries(cas)) {
        const e = make(l), f = T.fitFrame(e, 540);
        out[nom] = {y0: l.y, x0: l.x, y: f.layout.y, x: f.layout.x, h0: l.height, h: f.layout.height, refus: T.growthRefusal ? T.growthRefusal() : null};
      }
      return out; }""", [DEUX_LIGNES_100PT.replace("(layout, opts) =>", "layout =>")])
    for nom in ("gauche", "droite", "haut", "pivote"):
        assert r[nom]["y"] == r[nom]["y0"] and r[nom]["x"] == r[nom]["x0"], (nom, r[nom])   # jamais repositionné
        assert r[nom]["h"] > r[nom]["h0"], (nom, r[nom])                                    # le cadre a bien grandi
    assert r["dedans"]["y"] < r["dedans"]["y0"] and r["dedans"]["y"] + r["dedans"]["h"] <= 1 + 1e-9, r["dedans"]   # règle historique
    controle_js(page)


def test_c3_croissance_a_la_limite_refusee_sans_etat_invalide(ws):
    page, pid = ws()
    r = page.evaluate("""([mk]) => { const T = DeckMaker.workspace.tableStructure, U = DeckMaker.utils;
      const make = new Function('return ' + mk)();
      const l = {x: 0.2, y: 19.95, width: 0.2, height: 0.03, rotation: 0};      // cas du contre-audit
      const e = make(l), f = T.fitFrame(e, 540), refus = T.growthRefusal ? T.growthRefusal() : null;
      const ins = T.insert(make(l), 'row', 1, {slideWidthPt: 960, slideHeightPt: 540});
      const e2 = make(l), ligne = T.setRowHeights(e2, [e2.content.rows[0].rowKey], 400, 540);
      // balayage : jamais d'état invalide, quelle que soit la position (y de -19,99 à 19,99)
      let invalides = 0, refus_n = 0, total = 0;
      for (let y = -19.99; y <= 19.99; y += 0.37) for (const x of [-19.9, -0.2, 0.3, 19.7]) {
        const g = make({x, y, width: 0.2, height: 0.03, rotation: 0}), r2 = T.fitFrame(g, 540), m = T.growthRefusal ? T.growthRefusal() : null;
        total++; if (m) refus_n++; if (!U.layoutInWorkspace(r2.layout)) invalides++;
      }
      return {layout: f.layout, refus, valide: U.layoutInWorkspace(f.layout), insOk: ins.ok, insMsg: ins.message || null,
              ligneOk: ligne ? ligne.ok : null, ligneMsg: ligne && ligne.message || null, invalides, refus_n, total}; }""", [DEUX_LIGNES_100PT.replace("(layout, opts) =>", "layout =>")])
    assert r["refus"] and "limites techniques" in r["refus"], r           # refus explicite
    assert r["layout"]["height"] == 0.03 and r["layout"]["y"] == 19.95, r   # cadre inchangé : ni déplacé ni compressé
    assert r["valide"] is True and r["insOk"] is False and "limites techniques" in r["insMsg"], r
    assert r["ligneOk"] is False, r
    assert r["invalides"] == 0 and r["refus_n"] > 0 and r["total"] > 200, r  # balayage : aucune géométrie invalide produite
    controle_js(page)


def test_c2_bis_rotation_au_format_reel_de_la_slide(ws):
    """Tableau pivoté entièrement dans une slide 4:3 (720 × 540) mais qui dépasserait d'une slide 16:9 : il garde la règle
    « dans la slide » (remonté), et le même cadre en 16:9 n'est pas déplacé."""
    page, pid = ws()
    r = page.evaluate("""([mk]) => { const T = DeckMaker.workspace.tableStructure, R = DeckMaker.workspace.render;
      const make = new Function('return ' + mk)(), avant = R.slideSize(), out = {};
      for (const [nom, w] of [['quatre_tiers', 720], ['seize_neuf', 960]]) {
        R.setSlideSize({widthPt: w, heightPt: 540});
        const f = T.fitFrame(make({x: 0.3, y: 0.74, width: 0.3, height: 0.04, rotation: 90}), 540);
        out[nom] = f.layout;
      }
      R.setSlideSize(avant);
      return out; }""", [DEUX_LIGNES_100PT.replace("(layout, opts) =>", "layout =>")])
    assert r["quatre_tiers"]["y"] < 0.74 and r["quatre_tiers"]["y"] + r["quatre_tiers"]["height"] <= 1 + 1e-9, r
    assert r["seize_neuf"]["y"] == 0.74, r
    controle_js(page)
