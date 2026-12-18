"""T05.24 — rognage des images dans contrats.js (navigateur) : mêmes acceptations et mêmes refus que le serveur, et
géométrie pure d'image-crop.js (partie conservée, image entière, réinitialisation, proportions d'origine).

Chaque valeur est contrôlée par DeckMaker.utils.validateProject (Edge sans fenêtre) ET par trame.projets.erreurs : la
validation navigateur / serveur doit être identique (contrat § 11.4). Valeurs : tests/test_images_rognage_serveur.py.
"""
from __future__ import annotations

import copy
import math

import pytest

from conftest import fixture
from trame import projets

IMAGE = "el-p2-img-fichier"


def rognage(left=0, top=0, right=0, bottom=0):
    return {"left": left, "top": top, "right": right, "bottom": bottom}


# mêmes listes que le test serveur (parité)
VALIDES = [None, rognage(), rognage(left=0.1), rognage(top=0.25), rognage(right=0.5), rognage(bottom=0.75),
           rognage(0.1, 0.2, 0.3, 0.4), rognage(left=0.99), rognage(top=0.49, bottom=0.5),
           rognage(0.5, 0.5, 0.49, 0.49), {"left": 0, "top": 0, "right": 0, "bottom": 1e-9}]
INVALIDES = [
    rognage(left=-0.01), rognage(top=1.01), rognage(left=1), rognage(left=0.5, right=0.5), rognage(top=0.6, bottom=0.4),
    rognage(right=0.995), {"left": 0, "top": 0, "right": 0}, {"left": 0.1, "top": 0, "right": 0, "bottom": 0, "x": 1},
    {"left": "0.1", "top": 0, "right": 0, "bottom": 0}, {"left": True, "top": 0, "right": 0, "bottom": 0},
    {"left": None, "top": 0, "right": 0, "bottom": 0}, {"l": 0.1, "t": 0, "r": 0, "b": 0}, [0.1, 0, 0, 0], "0.1",
    0.1, True, {},
]


def projet_avec(valeur):
    projet = copy.deepcopy(fixture("poc2_complet.json"))
    image = next(e for s in projet["slides"] for e in s["elements"] if e["elementId"] == IMAGE)
    image["style"]["crop"] = valeur
    return projet


def valider(page, projet):
    return page.evaluate("p => DeckMaker.utils.validateProject(p)", projet)


@pytest.mark.parametrize("valeur", VALIDES)
def test_rognage_valide_des_deux_cotes(contrat, valeur):
    projet = projet_avec(valeur)
    assert valider(contrat, projet) == {"ok": True, "errors": []}
    assert projets.erreurs(projet) == []


@pytest.mark.parametrize("valeur", INVALIDES)
def test_rognage_invalide_refuse_des_deux_cotes(contrat, valeur):
    projet = projet_avec(valeur)
    js = valider(contrat, projet)
    assert not js["ok"] and all(IMAGE in e and "style.crop" in e for e in js["errors"]), js
    assert projets.erreurs(projet)


def test_rognage_non_fini_refuse_des_deux_cotes(contrat):
    r = contrat.evaluate("""p => { p.slides.forEach(s => s.elements.forEach(e => {
        if (e.elementId === 'el-p2-img-fichier') e.style.crop = {left: NaN, top: 0, right: 0, bottom: 0}; }));
      return DeckMaker.utils.validateProject(p); }""", fixture("poc2_complet.json"))
    assert not r["ok"] and any("non fini" in e or "style.crop" in e for e in r["errors"])
    assert projets.erreurs(projet_avec(rognage(left=math.nan)))


def test_ancien_projet_sans_rognage_valide_et_migration_sans_ajout(contrat):
    assert valider(contrat, fixture("poc2_complet.json")) == {"ok": True, "errors": []}
    migre = contrat.evaluate("p => DeckMaker.utils.migrateProject(p)", fixture("poc1_complet.json"))
    assert "'crop'" not in str(migre)


# -- géométrie pure (image-crop.js) -----------------------------------------------------------------------------

@pytest.fixture(scope="module")
def geometrie(contrat):
    contrat.add_script_tag(url="/static/js/atelier/image-crop.js")
    contrat.wait_for_function("() => DeckMaker.workspace && DeckMaker.workspace.imageCrop")
    return contrat


def calc(page, expr, *args):
    return page.evaluate(f"a => {{ const IC = DeckMaker.workspace.imageCrop; return {expr}; }}", list(args))


def proche(a, b, tol=1e-9):
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(proche(a[k], b[k], tol) for k in a)
    return abs(a - b) <= tol


@pytest.mark.parametrize("fit, attendu", [
    ("fill", {"x": 0, "y": 0, "w": 400, "h": 100}),
    ("contain", {"x": 100, "y": 0, "w": 200, "h": 100}),      # image 2:1 dans un cadre 4:1 : bandes à gauche et à droite
    ("cover", {"x": 0, "y": -50, "w": 400, "h": 200}),
    ("none", {"x": 0, "y": 0, "w": 400, "h": 100}),           # valeur hors liste : comme le navigateur (« fill »)
])
def test_partie_conservee_selon_l_ajustement(geometrie, fit, attendu):
    assert proche(calc(geometrie, "IC.keptRect(400, 100, a[0], null, 2)", fit), attendu)


def test_partie_conservee_rognee_et_image_entiere(geometrie):
    c = rognage(0.25, 0, 0.25, 0.5)                          # partie conservée 200 × 50 px d'une image 400 × 100
    k = calc(geometrie, "IC.keptRect(300, 300, 'contain', a[0], 4)", c)
    assert proche(k, {"x": 0, "y": 112.5, "w": 300, "h": 75})   # rapport conservé 4:1, centré
    f = calc(geometrie, "IC.fullRect(a[0], a[1])", k, c)
    assert proche(f, {"x": -150, "y": 112.5, "w": 600, "h": 150})
    assert calc(geometrie, "IC.keptRect(10, 10, 'contain', null, null)") == {"x": 0, "y": 0, "w": 10, "h": 10}   # rapport inconnu


def element(layout, crop=None, fit="fill"):
    st = {"objectFit": fit}
    if crop is not None:
        st["crop"] = crop
    return {"elementId": "el-x", "kind": "image", "layout": layout, "content": {"src": "data:image/png;base64,AA"}, "style": st}


def test_rognage_lu_seulement_s_il_respecte_le_contrat(geometrie):
    lire = lambda c: calc(geometrie, "IC.cropOf(a[0])", element({"x": 0, "y": 0, "width": 1, "height": 1}, c))   # noqa: E731
    assert lire(None) is None and lire(rognage()) is None
    assert lire(rognage(0.1, 0, 0, 0)) == rognage(0.1, 0, 0, 0)
    assert lire(rognage(0.6, 0, 0.6, 0)) is None and lire({"left": 2}) is None   # invalide : image entière affichée


def test_reinitialiser_redonne_l_image_entiere_au_meme_endroit(geometrie):
    # slide 1000 × 500 pt ; cadre 200 × 100 pt en (300, 200) ; image coupée de 50 % à gauche, 50 % en haut
    e = element({"x": 0.3, "y": 0.4, "width": 0.2, "height": 0.2, "rotation": 0}, rognage(0.5, 0.5, 0, 0))
    r = calc(geometrie, "IC.uncroppedLayout(a[0], 1000, 500, 2)", e)
    assert proche(r["layout"], {"x": 0.1, "y": 0.2, "width": 0.4, "height": 0.4, "rotation": 0}, 1e-4)
    assert r["scaled"] is False and r["moved"] is False


def test_reinitialiser_pivote_garde_le_centre_de_l_image(geometrie):
    e = element({"x": 0.4, "y": 0.4, "width": 0.1, "height": 0.2, "rotation": 90}, rognage(0, 0, 0.5, 0))
    r = calc(geometrie, "IC.uncroppedLayout(a[0], 1000, 500, null)", e)["layout"]
    # cadre 100 × 100 pt, centre (450, 250) ; image entière 200 × 100 pt dont le centre est à +50 pt sur l'axe x du
    # cadre, qui pointe vers le bas après 90° : centre (450, 300)
    assert proche(r, {"x": 0.35, "y": 0.5, "width": 0.2, "height": 0.2, "rotation": 90}, 1e-4)


def test_reinitialiser_trop_grand_reduit_sans_deformer(geometrie):
    e = element({"x": 0.4, "y": 0.4, "width": 0.2, "height": 0.2, "rotation": 0}, rognage(0.45, 0.45, 0.45, 0.45))
    r = calc(geometrie, "IC.uncroppedLayout(a[0], 1000, 500, null)", e)
    lay = r["layout"]
    assert r["scaled"] is True and lay["width"] <= 1 and lay["height"] <= 1
    assert abs(lay["width"] / lay["height"] - 1) < 1e-3                       # mêmes proportions que l'image entière
    assert 0 <= lay["x"] and lay["x"] + lay["width"] <= 1 + 1e-9 and 0 <= lay["y"] and lay["y"] + lay["height"] <= 1 + 1e-9


def test_proportions_d_origine(geometrie):
    e = element({"x": 0.1, "y": 0.1, "width": 0.4, "height": 0.4, "rotation": 0}, rognage(0, 0, 0.5, 0))
    # cadre 400 × 200 pt ; partie conservée carrée → 400 × 400 pt, centre gardé (y = −0,1), puis ramené dans la slide
    lay = calc(geometrie, "IC.naturalLayout(a[0], 1000, 500, 2)", e)
    assert proche(lay, {"x": 0.1, "y": 0, "width": 0.4, "height": 0.8, "rotation": 0}, 1e-9)
    assert calc(geometrie, "IC.hasNaturalRatio(a[0], 1000, 500, 2)", dict(e, layout=lay)) is True
    assert calc(geometrie, "IC.naturalLayout(a[0], 1000, 500, null)", e) is None


def test_session_sans_geste_ne_produit_rien(geometrie):
    e = element({"x": 0.1, "y": 0.1, "width": 0.4, "height": 0.4, "rotation": 30}, rognage(0.1, 0.2, 0.3, 0.1), "contain")
    r = calc(geometrie, "IC.createSession({element: a[0], slideW: 960, slideH: 540, aspect: 1.5, minSize: 0.02}).result()", e)
    assert r is None


def test_bornes_du_contrat_garanties_malgre_les_arrondis(geometrie):
    """Partie conservée proche de 1 % : le resserrage flottant ne dépasse jamais 0,99 (cas relevé à la relecture)."""
    pire = geometrie.evaluate("""() => { const IC = DeckMaker.workspace.imageCrop; let pire = 0;
      for (let i = 0; i < 4000; i++) {
        const l = (i * 0.000737) % 0.99, droite = Math.min(0.9999, 0.99 + (i % 97) * 0.0001) - l;
        const c = IC.cropBetween({x: 0, y: 0, w: 1, h: 1}, {x: l, y: 0, w: Math.max(1e-9, 1 - l - droite), h: 1});
        if (c) pire = Math.max(pire, c.left + c.right);
      }
      const cas = IC.cropBetween({x: 0, y: 0, w: 1, h: 1}, {x: 0.007363, y: 0, w: 1 - 0.007363 - 0.987637, h: 1});
      return [pire, cas.left + cas.right]; }""")
    assert pire[0] <= 0.99 and pire[1] <= 0.99, pire


@pytest.mark.parametrize("x, largeur", [(0.66665, 0.33335), (0.70004, 0.29996), (0.12345, 0.87655), (0.00004, 0.5)])
def test_arrondi_du_cadre_reste_dans_la_slide(geometrie, x, largeur):
    o = calc(geometrie, "IC.round4Layout({x: a[0], y: 0.2, width: a[1], height: 0.3, rotation: 0})", x, largeur)
    assert 0 <= o["x"] and o["x"] + o["width"] <= 1 + 1e-9, o
