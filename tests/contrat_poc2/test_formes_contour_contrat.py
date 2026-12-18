"""T05.23 — contour d'une forme dans contrats.js (navigateur) : mêmes acceptations et mêmes refus que le serveur.

Chaque valeur est contrôlée par DeckMaker.utils.validateProject (Edge sans fenêtre) ET par trame.projets.erreurs : la
validation navigateur / serveur doit être identique (contrat § 11.4). Valeurs : tests/test_formes_contour_serveur.py.
"""
from __future__ import annotations

import copy
import math

import pytest

from conftest import fixture
from trame import projets

TIRETS = [("solid", True), ("dashed", True), ("dotted", True), (None, True), ("Dashed", False), ("double", False),
          ("", False), ("dash", False), (1, False), (True, False), (["dashed"], False), ({"dash": "dashed"}, False)]
OPACITES = [(0, True), (0.25, True), (0.5, True), (1, True), (None, True), (-0.01, False), (1.01, False), (2, False),
            ("0.5", False), (True, False), (False, False), ([0.5], False)]


def projet_avec(**cles):
    projet = copy.deepcopy(fixture("poc2_complet.json"))
    forme = next(e for s in projet["slides"] for e in s["elements"] if e["elementId"] == "el-p2-forme")
    forme["style"].update(cles)
    return projet


def valider(page, projet):
    return page.evaluate("p => DeckMaker.utils.validateProject(p)", projet)


@pytest.mark.parametrize("valeur, valide", TIRETS)
def test_style_du_trait_meme_regle_que_le_serveur(contrat, valeur, valide):
    projet = projet_avec(strokeDash=valeur)
    js = valider(contrat, projet)
    assert js["ok"] is valide, (valeur, js)
    assert (projets.erreurs(projet) == []) is valide, valeur
    if not valide:
        assert any("el-p2-forme" in e and "strokeDash" in e for e in js["errors"]), js["errors"]


@pytest.mark.parametrize("valeur, valide", OPACITES)
def test_transparence_du_contour_meme_regle_que_le_serveur(contrat, valeur, valide):
    projet = projet_avec(strokeOpacity=valeur)
    js = valider(contrat, projet)
    assert js["ok"] is valide, (valeur, js)
    assert (projets.erreurs(projet) == []) is valide, valeur
    if not valide:
        assert any("strokeOpacity" in e for e in js["errors"]), js["errors"]


def test_nombre_non_fini_refuse_des_deux_cotes(contrat):
    r = contrat.evaluate("""p => { p.slides.forEach(s => s.elements.forEach(e => { if (e.elementId === 'el-p2-forme') e.style.strokeOpacity = NaN; }));
      return DeckMaker.utils.validateProject(p); }""", fixture("poc2_complet.json"))
    assert not r["ok"] and any("non fini" in e for e in r["errors"])
    assert projets.erreurs(projet_avec(strokeOpacity=math.nan))


def test_ancien_projet_sans_les_cles_valide_et_migration_sans_ajout(contrat):
    assert valider(contrat, fixture("poc2_complet.json"))["ok"]
    m = contrat.evaluate("p => DeckMaker.utils.migrateProject(p)", fixture("poc1_complet.json"))
    formes = [e for s in m["value"]["slides"] for e in s["elements"] if e["kind"] == "shape"]
    assert formes and all("strokeDash" not in e["style"] and "strokeOpacity" not in e["style"] for e in formes)


def test_modification_invalide_refusee_par_le_modele(contrat):
    """Écriture d'un chemin de style invalide : refusée par la validation du projet (le Workspace valide chaque commit)."""
    r = contrat.evaluate("""p => { const U = DeckMaker.utils;
      const loc = U.findElement(p, 'el-p2-forme');
      const ok = U.applyElementChange(loc.element, 'style', Object.assign({}, loc.element.style, {strokeDash: 'dashed', strokeOpacity: 0.3}));
      const ko = U.applyElementChange(loc.element, 'style', Object.assign({}, loc.element.style, {strokeDash: 'zigzag'}));
      const appliquer = el => { const q = JSON.parse(JSON.stringify(p)); const l = U.findElement(q, 'el-p2-forme');
        l.slide.elements[l.elementIndex] = el; return U.validateProject(q).ok; };
      return { ok: ok.ok && appliquer(ok.value), ko: !ko.ok || appliquer(ko.value) }; }""", fixture("poc2_complet.json"))
    assert r == {"ok": True, "ko": False}
