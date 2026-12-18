"""T05.22 — nouvelles formes, texte dans une forme, connecteurs : contrats.js (navigateur) prend les mêmes décisions que
le serveur (trame/projets.erreurs), sur les mêmes cas (tests/cas_formes_t05_22.py). La géométrie des sites d'ancrage
du navigateur (workspace-render.js) est comparée à celle du serveur (trame/formes.py), qui sert à l'import.
"""
from __future__ import annotations

import copy
import itertools

import pytest

from tests.cas_formes_t05_22 import CAS, NOUVEAUX_TYPES, base, el, projet
from trame import formes, projets


def valider(page, p):
    return page.evaluate("p => DeckMaker.utils.validateProject(p)", p)


@pytest.mark.parametrize("nom, mutation, valide", CAS, ids=[c[0] for c in CAS])
def test_meme_decision_que_le_serveur(contrat, nom, mutation, valide):
    p = projet(mutation)
    js = valider(contrat, p)
    assert js["ok"] is valide, (nom, js["errors"][:3])
    assert (projets.erreurs(p) == []) is valide, nom


def test_duplication_de_slide_garde_les_connexions_et_element_copie_seul_detache(contrat):
    r = contrat.evaluate("""p => { const U = DeckMaker.utils, s = p.slides[2], d = U.duplicateSlide(s);
      const lien = d.slide.elements.find(e => e.name === 'el-t22-lien'), k = lien.content.connector;
      const ids = d.slide.elements.map(e => e.elementId);
      const seul = U.duplicateElement(s.elements.find(e => e.elementId === 'el-t22-lien')).element;
      return { attache: ids.includes(k.start.elementId) && ids.includes(k.end.elementId) && k.start.elementId !== 'el-p2-forme',
               sites: [k.start.site, k.end.site], seul: seul.content.connector, valide: U.validateProject(
                 Object.assign({}, p, { slides: p.slides.concat([d.slide]) })).ok }; }""", base())
    assert r["attache"] and r["sites"] == ["bottom", "top"] and r["valide"]
    assert r["seul"]["start"] == {"elementId": None, "site": None, "exit": None, "x": 0.5, "y": 0}
    assert r["seul"]["end"]["elementId"] is None and r["seul"]["route"] == "elbow"


def test_texte_d_une_forme_projection_tenue_par_le_modele(contrat):
    r = contrat.evaluate("""p => { const U = DeckMaker.utils, e = U.findElement(p, 'el-t22-rect').element;
      const res = U.applyElementChange(e, 'content.paragraphs', U.text.fromPlainText('Un\\nDeux'));
      return { ok: res.ok, text: res.value.content.text, n: res.value.content.paragraphs.length }; }""", base())
    assert r == {"ok": True, "text": "Un\nDeux", "n": 2}


@pytest.fixture(scope="module")
def rendu(navigateur, adresse):
    contexte = navigateur.new_context()
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{adresse}/tests/contrat_poc2/page_contrat.html")
    for nom in ("table-render.js", "chart-render.js", "workspace-render.js"):
        page.add_script_tag(url=f"{adresse}/static/js/atelier/{nom}")
    page.evaluate("() => DeckMaker.workspace.render.setSlideSize({ widthPt: 960, heightPt: 540 })")
    yield page
    contexte.close()
    assert not erreurs, erreurs


@pytest.mark.parametrize("genre", ["rect", "ellipse", "roundRect"] + NOUVEAUX_TYPES)
def test_sites_d_ancrage_identiques_navigateur_et_import(rendu, genre):
    """Pour chaque forme, chaque site et plusieurs rotations : même point (au millième de pt) et même sortie."""
    for site, rotation in itertools.product(("top", "right", "bottom", "left"), (0, 30, 90, -135)):
        element = {"kind": "shape", "content": {"shapeType": genre},
                   "layout": {"x": 0.2, "y": 0.15, "width": 0.25, "height": 0.4, "rotation": rotation}}
        js = rendu.evaluate("a => DeckMaker.workspace.render.connectors.anchor(a[0], a[1])", [element, site])
        (x, y), sortie = formes.ancre(element, site, 960, 540)
        assert abs(js["point"][0] - x) < 1e-3 and abs(js["point"][1] - y) < 1e-3 and js["exit"] == sortie, (genre, site, rotation, js, (x, y, sortie))


def test_normalisation_suit_l_objet_et_detache_sans_orpheline(rendu):
    p = base()
    s = p["slides"][2]
    r = rendu.evaluate("""s => { const C = DeckMaker.workspace.render.connectors, U = DeckMaker.utils;
      const avant = U.clone(s), apres = U.clone(s);
      C.normalizeSlide(null, apres);                                     // mise en place : extrémités sur les sites
      const lien = () => apres.elements.find(e => e.elementId === 'el-t22-lien');
      const rect = apres.elements.find(e => e.elementId === 'el-t22-rect');
      const p0 = C.endPoint(lien(), lien().content.connector.end), a0 = C.anchor(rect, 'top').point;
      const prev = U.clone(apres); rect.layout.x -= 0.2; rect.layout.rotation = 90;   // objet déplacé et pivoté
      const n1 = C.normalizeSlide(prev, apres);
      const p1 = C.endPoint(lien(), lien().content.connector.end), a1 = C.anchor(rect, 'top'), e1 = lien().content.connector.end.exit;
      const prev2 = U.clone(apres); apres.elements = apres.elements.filter(e => e.elementId !== 'el-t22-rect');   // objet supprimé
      const n2 = C.normalizeSlide(prev2, apres);
      return { d0: Math.hypot(p0[0] - a0[0], p0[1] - a0[1]), d1: Math.hypot(p1[0] - a1.point[0], p1[1] - a1.point[1]),
               exit1: e1, sortie: a1.exit, n1: n1, n2: n2, fin: lien().content.connector.end,
               libreA: C.endPoint(lien(), lien().content.connector.end) }; }""", s)
    assert r["d0"] < 0.01 and r["d1"] < 0.01 and r["exit1"] == r["sortie"] == "right" and r["n1"] == 0
    assert r["n2"] == 1 and r["fin"]["elementId"] is None and r["fin"]["site"] is None and r["fin"]["exit"] is None


# -- Phase 2 : placement d'un connecteur identique à l'import (trame/formes.py) et dans le navigateur ------------------

PLACEMENTS = [(route, p1, s1, p2, s2) for route in ("straight", "elbow", "curved")
              for (p1, s1, p2, s2) in [((100.0, 80.0), "right", (400.0, 300.0), "left"), ((100.0, 80.0), "bottom", (400.0, 300.0), "top"),
                                       ((400.0, 300.0), "right", (100.0, 80.0), "right"), ((120.5, 200.25), None, (130.75, 420.0), None),
                                       ((500.0, 100.0), "top", (200.0, 400.0), "left"), ((300.0, 250.0), None, (600.0, 250.0), "left")]]


@pytest.mark.parametrize("route, p1, s1, p2, s2", PLACEMENTS)
def test_placement_connecteur_identique_import_et_navigateur(rendu, route, p1, s1, p2, s2):
    """Un connecteur importé est déjà en cohérence : le Workspace ne le réécrit pas au premier enregistrement (constaté sur
    un .pptx réel pendant la réunification : 3 connecteurs coudés recalculés sans action de l'utilisateur)."""
    bout = lambda s: {"elementId": "el-x" if s else None, "site": s, "exit": s, "x": 0, "y": 0}   # noqa: E731
    el = {"elementId": "el-c", "kind": "shape", "layout": {}, "content": {"shapeType": "connector",
          "connector": {"route": route, "start": bout(s1), "end": bout(s2)}}, "style": {}}
    py = copy.deepcopy(el)
    formes.placer(py, p1, p2, 960, 540)
    js = rendu.evaluate("a => DeckMaker.workspace.render.connectors.place(a[0], a[1], a[2])", [el, list(p1), list(p2)])
    assert js["layout"] == py["layout"], (route, js["layout"], py["layout"])
    assert js["content"]["connector"] == py["content"]["connector"], route
