"""Phase 2 — interactions entre lots dans le navigateur (contrats.js, slide-structure.js), mêmes décisions que le serveur.

Un projet combine texte avancé dans une forme (T05.6 × T05.22), image rognée reliée par un connecteur (T05.24 × T05.22),
contour en tirets (T05.23) et une disposition dont le DÉCOR contient deux formes reliées (T05.28 × T05.22). Copies :
slide dupliquée, projet dupliqué, nouvelle slide d'après la disposition — toujours reliées aux copies, jamais orphelines.
"""
from __future__ import annotations

import pytest

from tests.cas_phase2 import projet_complet
from trame import projets


@pytest.fixture(scope="module")
def page(navigateur, adresse):
    contexte = navigateur.new_context()
    p = contexte.new_page()
    erreurs = []
    p.on("pageerror", lambda e: erreurs.append(str(e)))
    p.goto(f"{adresse}/tests/contrat_poc2/page_contrat.html")
    p.add_script_tag(url=f"{adresse}/static/js/atelier/slide-structure.js")
    p.wait_for_function("() => window.DeckMaker && DeckMaker.workspace && DeckMaker.workspace.slideStructure")
    yield p
    contexte.close()
    assert not erreurs, erreurs


def valider(page, p):
    return page.evaluate("p => DeckMaker.utils.validateProject(p)", p)


def test_projet_complet_valide_des_deux_cotes(page):
    p = projet_complet()
    assert valider(page, p) == {"ok": True, "errors": []} and projets.erreurs(p) == []


@pytest.mark.parametrize("cible", ["el-absent", "el-t22-rect", "el-dL"])
def test_connecteur_du_decor_meme_decision_que_le_serveur(page, cible):
    p = projet_complet()
    p["layouts"][0]["decor"][2]["content"]["connector"]["end"]["elementId"] = cible
    js = valider(page, p)
    assert js["ok"] is False and projets.erreurs(p), cible
    assert any("el-dL" in e for e in js["errors"]), js["errors"]


def test_slide_dupliquee_reliee_aux_copies_rognage_et_texte_gardes(page):
    r = page.evaluate("""p => { const U = DeckMaker.utils, s = p.slides[2], d = U.duplicateSlide(s).slide;
      const parNom = {}; d.elements.forEach(e => parNom[e.name] = e);
      const ids = d.elements.map(e => e.elementId);
      const k1 = parNom['el-t22-lien'].content.connector, k2 = parNom['el-t22-libre'].content.connector;
      p.slides.push(d);
      return { relies: [k1.start.elementId, k1.end.elementId, k2.end.elementId].every(i => ids.includes(i)),
               pasOriginaux: k1.start.elementId !== 'el-p2-forme', crop: parNom['Pixel'].style.crop,
               texte: parNom['el-t22-rect'].content.paragraphs[0].runs[0].style, layoutId: d.layoutId,
               valide: U.validateProject(p) }; }""", projet_complet())
    assert r["relies"] and r["pasOriginaux"] and r["valide"]["ok"], r
    assert r["crop"] == {"left": 0.1, "top": 0, "right": 0.2, "bottom": 0.05} and r["layoutId"] == "lay-decor"
    assert r["texte"]["letterSpacingPt"] == 2 and r["texte"]["shadow"] is True and r["texte"]["strike"] is True


def test_projet_duplique_decor_et_slides_relies_aux_copies(page):
    r = page.evaluate("""p => { const U = DeckMaker.utils, c = U.duplicateProject(p, { name: 'Copie' });
      const decor = c.layouts[0].decor, k = decor[2].content.connector;
      return { decor: [k.start.elementId, k.end.elementId], ids: decor.slice(0, 2).map(e => e.elementId),
               anciens: p.layouts[0].decor.slice(0, 2).map(e => e.elementId), valide: U.validateProject(c) }; }""", projet_complet())
    assert r["decor"] == r["ids"] and r["ids"] != r["anciens"] and r["valide"]["ok"], r


def test_nouvelle_slide_d_apres_la_disposition_decor_relie_aux_copies(page):
    r = page.evaluate("""p => { const U = DeckMaker.utils, ST = DeckMaker.workspace.slideStructure;
      const res = ST.slideFromLayout(p, p.layouts[0], {});
      if (!res.ok) return { erreur: res.message || res.error };
      const s = res.value, cx = s.elements.find(e => e.content && e.content.shapeType === 'connector');
      const formes = s.elements.filter(e => e.content && e.content.shapeType === 'rect').map(e => e.elementId);
      p.slides.push(s);
      return { k: cx.content.connector, formes: formes, decor: s.elements.every(e => e.decor === true), valide: U.validateProject(p) }; }""",
                      projet_complet())
    assert "erreur" not in r, r
    assert [r["k"]["start"]["elementId"], r["k"]["end"]["elementId"]] == r["formes"], r
    assert r["decor"] and r["valide"]["ok"], r["valide"]
