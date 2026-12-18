"""P11-10 PATCH V146 — parité JavaScript / Python (D6 vecteurs extrêmes, D7 identifiants spéciaux, corpus commun complet
V144 + V146, normalisations limites), dans le vrai navigateur (module chargé par TRAME). Résultats échangés en JSON texte
(aucune conversion implicite de NaN, Infinity ou de clés « __proto__ »)."""
from __future__ import annotations

import json
import os
from pathlib import Path

from test_p11_10_workspace import env, ouvrir  # noqa: F401
from test_p11_10_patch_v144 import CORPUS, VECTEURS_V144
from test_p11_10_patch_v146 import CORPUS_V146, MAXD, VECTEURS_V146
from test_p11_10_mise_en_forme_conditionnelle import VECTEURS, erreurs as erreurs_py
from trame import mise_en_forme_conditionnelle as M

PREUVES = os.environ.get("TRAME_P1110_V146_PREUVES")
NORMES = [[MAXD, 0], [MAXD, 2], [1.7e306, 2], [1.7e308, 2], [5e-324, 0], [5e-324, -2], [-5e-324, -2], [1e-322, -2], [-MAXD, 0],
          [1.79769313486231e308, 0], [9.999999999999999e307, 2], [0.07, 2], [700, -2], [1e15 + 1, 0], [123456789012345678, 0]]


def js_json(page, script, arg):
    return json.loads(page.evaluate(f"a => JSON.stringify(({script})(a))", arg))


def py_json(x):
    return json.loads(json.dumps(x, allow_nan=True).replace("NaN", "null").replace("Infinity", "null"))


def test_parite_v146(ouvrir):
    page, _ = ouvrir(scene=False)
    tous = {**VECTEURS, **VECTEURS_V144, **VECTEURS_V146}
    js = js_json(page, "v => Object.fromEntries(Object.entries(v).map(([k, el]) => [k, DeckMaker.conditionalFormat.resolve(el)]))", tous)
    py = {k: M.resoudre(el) for k, el in tous.items()}
    ecarts = [k for k in tous if js[k] != py_json(py[k])]
    assert not ecarts, {k: (js[k], py[k]) for k in ecarts}
    nj = js_json(page, "l => l.map(([v, s]) => { const r = DeckMaker.conditionalFormat.normalize(v, s); return isFinite(r) ? r : null; })", NORMES)
    npy = [r if r == r and abs(r) != float("inf") else None for r in (M.normaliser(v, s) for v, s in NORMES)]
    assert nj == npy, [(a, b, c) for a, b, c in zip(NORMES, nj, npy) if b != c]
    corpus = CORPUS + CORPUS_V146
    vj = js_json(page, "cas => cas.map(c => DeckMaker.conditionalFormat.validate(c).length === 0)", [c[1] for c in corpus])
    vp = [erreurs_py(c[1]) == [] for c in corpus]
    assert [(c[0], a, b) for c, a, b in zip(corpus, vj, vp) if a != b] == []
    assert vp == [c[2] for c in corpus]
    assert page.evaluate("() => ({}).constructor === Object && typeof ({}).toString === 'function' && Object.getPrototypeOf({}) === Object.prototype")
    if PREUVES:
        d = Path(PREUVES) / "donnees"
        d.mkdir(parents=True, exist_ok=True)
        (d / "parite_v146.json").write_text(json.dumps({"vecteurs": sorted(tous), "resolutions_js": js, "normalisations": [[v, s, r] for (v, s), r in zip(NORMES, nj)],
                                                       "corpus": [[c[0], c[2], a, b] for c, a, b in zip(corpus, vj, vp)]},
                                                      ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
