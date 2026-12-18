"""P12-19 — règle de mise en évidence par POSITION : tests unitaires du moteur (port Python strict) et PARITÉ avec le moteur
JavaScript (conditional-format.js exécuté dans node sur les MÊMES vecteurs). Aucune donnée réelle ; aucun navigateur.

Position 1 = première ligne de données (hors en-têtes). La règle suit la position courante (tri, insertion, suppression…),
jamais la donnée ; position absente = règle conservée mais inactive ; elle l'emporte sur les règles permanentes par
identifiant ou par nom pour une même propriété, les autres propriétés coexistent."""
from __future__ import annotations

import copy
import json
import pathlib
import subprocess

import pytest

from trame import mise_en_forme_conditionnelle as M
import sys

JS = pathlib.Path(__file__).resolve().parents[2] / "static" / "js" / "atelier" / "conditional-format.js"
ROUGE, JAUNE, BLEU = "#FF0000", "#FFFF00", "#0000FF"


def tableau(lignes, regles, entetes=None):
    """lignes : [(rowKey, nom, valeur)] ; colonnes : nom (c1), valeur (c2)."""
    el = {"elementId": "t1", "kind": "table",
          "content": {"columns": [{"columnKey": "c1", "header": "Nom"}, {"columnKey": "c2", "header": "Valeur"}],
                      "rows": [{"rowKey": rk, "cells": {"c1": {"value": nom, "bindingId": None}, "c2": {"value": v, "bindingId": None}}} for rk, nom, v in lignes]},
          "style": {"columnStyles": {"c1": {"format": {"kind": "text"}}, "c2": {"format": {"kind": "number", "decimals": 2}}}, "conditionalRules": regles},
          "bindings": []}
    if entetes:
        el["content"]["sort"] = {"headerRows": entetes}
    return el


def st(fill=None, color=None, bold=False):
    return {"fill": fill, "color": color, "bold": bold}


def position(n, style, rid="p1", scope="row", enabled=True):
    return {"id": rid, "type": "permanent", "enabled": enabled, "match": "position", "position": n, "scope": scope, "columnKey": None, "style": style}


def nom(texte, style, rid="n1", scope="row"):
    return {"id": rid, "type": "permanent", "enabled": True, "match": "text", "text": texte, "refColumnKey": "c1", "scope": scope, "columnKey": None, "style": style}


def ligne(rk, nm, v=1.0):
    return (rk, nm, v)


LIGNES = [ligne("r1", "Alpha"), ligne("r2", "Acme AM Global Fund"), ligne("r3", "Gamma"), ligne("r4", "Delta")]


def fond(res, rk, ck="c1"):
    return res["cells"].get(rk, {}).get(ck, {}).get("fill")


# ---------------------------------------------------------------------------------------------- validation
def test_validation_position_valide_et_invalide():
    bon = [position(1, st(fill=ROUGE))]
    erreurs = []
    M.valider(bon, erreurs.append)
    assert erreurs == []
    for mauvais in (0, -1, 1.5, "2", None, True, 100001):
        r = position(1, st(fill=ROUGE)); r["position"] = mauvais
        e = []
        M.valider([r], e.append)
        assert e, mauvais
    r = position(1, st(fill=ROUGE)); del r["position"]
    e = []; M.valider([r], e.append); assert any("obligatoire" in x for x in e)
    r = position(1, st(fill=ROUGE)); r["refColumnKey"] = "c1"
    e = []; M.valider([r], e.append); assert any("sans objet" in x for x in e)
    r = nom("x", st(fill=ROUGE)); r["position"] = 2
    e = []; M.valider([r], e.append); assert any("sans objet" in x for x in e)


# ---------------------------------------------------------------------------------------------- comportement
def test_la_premiere_ligne_reste_rouge_apres_tri():
    regles = [position(1, st(fill=ROUGE))]
    avant = M.resoudre(tableau(LIGNES, regles))
    assert fond(avant, "r1") == ROUGE and fond(avant, "r2") is None
    tri = [LIGNES[3], LIGNES[1], LIGNES[0], LIGNES[2]]            # tri décroissant : Delta en tête
    apres = M.resoudre(tableau(tri, regles))
    assert fond(apres, "r4") == ROUGE and fond(apres, "r1") is None   # la nouvelle première ligne devient rouge
    assert apres["status"]["p1"] == "ok"


def test_position_quelconque_cellule_ou_ligne():
    res = M.resoudre(tableau(LIGNES, [position(3, st(fill=BLEU), scope="cell") | {"columnKey": "c2"}]))
    assert fond(res, "r3", "c2") == BLEU and fond(res, "r3", "c1") is None
    res = M.resoudre(tableau(LIGNES, [position(3, st(fill=BLEU))]))
    assert fond(res, "r3", "c1") == BLEU and fond(res, "r3", "c2") == BLEU


def test_entetes_exclus_de_la_numerotation():
    el = tableau([ligne("h1", "Titre"), *LIGNES], [position(1, st(fill=ROUGE))], entetes=["h1"])
    res = M.resoudre(el)
    assert fond(res, "r1") == ROUGE and fond(res, "h1") is None


def test_position_inexistante_regle_conservee_et_inactive_puis_reactivee():
    regles = [position(6, st(fill=ROUGE))]
    court = tableau(LIGNES, regles)
    res = M.resoudre(court)
    assert res["status"]["p1"] == "missing-row" and res["cells"] == {}
    assert court["style"]["conditionalRules"] == regles               # la règle n'est jamais supprimée
    long = tableau(LIGNES + [ligne("r5", "E"), ligne("r6", "F")], regles)
    assert fond(M.resoudre(long), "r6") == ROUGE and M.resoudre(long)["status"]["p1"] == "ok"


def test_insertion_et_suppression_de_lignes():
    regles = [position(2, st(fill=ROUGE))]
    assert fond(M.resoudre(tableau(LIGNES, regles)), "r2") == ROUGE
    ins = tableau([LIGNES[0], ligne("rN", "Nouvelle"), *LIGNES[1:]], regles)
    assert fond(M.resoudre(ins), "rN") == ROUGE and fond(M.resoudre(ins), "r2") is None
    sup = tableau([LIGNES[0], *LIGNES[2:]], regles)
    assert fond(M.resoudre(sup), "r3") == ROUGE


def test_superposition_position_l_emporte_puis_couleur_permanente_restauree():
    regles = [nom("Acme AM Global Fund", st(fill=JAUNE)), position(1, st(fill=ROUGE))]   # la position est DERNIÈRE dans la liste
    en_tete = [ligne("r2", "Acme AM Global Fund"), LIGNES[0], LIGNES[2], LIGNES[3]]
    res = M.resoudre(tableau(en_tete, regles))
    assert fond(res, "r2") == ROUGE                                      # rouge malgré le jaune permanent
    parti = [LIGNES[0], ligne("r2", "Acme AM Global Fund"), LIGNES[2], LIGNES[3]]
    res = M.resoudre(tableau(parti, regles))
    assert fond(res, "r2") == JAUNE and fond(res, "r1") == ROUGE         # retrouve sa couleur ; la nouvelle première ligne est rouge
    assert [r["id"] for r in regles] == ["n1", "p1"]                     # aucune règle supprimée ni réordonnée dans le modèle


def test_proprietes_non_conflictuelles_coexistent():
    regles = [nom("Alpha", st(fill=JAUNE, bold=True)), position(1, st(color="#FFFFFF"))]
    res = M.resoudre(tableau(LIGNES, regles))
    cell = res["cells"]["r1"]["c1"]
    assert cell == {"fill": JAUNE, "bold": True, "color": "#FFFFFF"}


def test_noms_identiques_sur_plusieurs_lignes_la_position_vise_une_seule():
    lignes = [ligne("r1", "Dup"), ligne("r2", "Dup"), ligne("r3", "Dup")]
    res = M.resoudre(tableau(lignes, [nom("Dup", st(fill=JAUNE)), position(2, st(fill=ROUGE), rid="p2")]))
    assert [fond(res, rk) for rk in ("r1", "r2", "r3")] == [JAUNE, ROUGE, JAUNE]


def test_regle_desactivee_et_autres_types_gardent_leur_rang():
    seuil = {"id": "t1", "type": "threshold", "enabled": True, "columnKey": "c2", "op": "gt", "a": 0, "b": None, "unit": "plain",
             "scope": "row", "style": st(fill="#00FF00")}
    regles = [nom("Alpha", st(fill=JAUNE)), seuil, position(1, st(fill=ROUGE), enabled=False)]
    res = M.resoudre(tableau(LIGNES, regles))
    assert res["status"]["p1"] == "disabled" and fond(res, "r1") == JAUNE


VERT = "#00FF00"
SEUIL = {"id": "t1", "type": "threshold", "enabled": True, "columnKey": "c2", "op": "gt", "a": 0, "b": None, "unit": "plain",
         "scope": "row", "style": st(fill=VERT)}
PRIORITES = {   # C2 : la position ne remplace que ce qu'une règle par donnée / par nom a RÉELLEMENT posé
    "nom_absent": ([nom("Absent", st(fill=JAUNE)), SEUIL, position(1, st(fill=ROUGE))], VERT),
    "nom_autre_ligne": ([nom("Gamma", st(fill=JAUNE)), SEUIL, position(1, st(fill=ROUGE))], VERT),
    "nom_applicable": ([nom("Alpha", st(fill=JAUNE)), SEUIL, position(1, st(fill=ROUGE))], ROUGE),
    "seuil_avant_nom": ([SEUIL, nom("Alpha", st(fill=JAUNE)), position(1, st(fill=ROUGE))], VERT),
    "position_en_tete": ([position(1, st(fill=ROUGE)), nom("Alpha", st(fill=JAUNE)), SEUIL], ROUGE),
    "deux_positions": ([nom("Alpha", st(fill=JAUNE)), position(1, st(fill=ROUGE)), position(1, st(fill=BLEU), rid="p2")], ROUGE),
}


@pytest.mark.parametrize("cas", list(PRIORITES))
def test_c2_priorite_position_limitee_aux_regles_par_donnee_ou_nom(cas):
    regles, attendu = PRIORITES[cas]
    el = tableau(LIGNES, copy.deepcopy(regles))
    assert fond(M.resoudre(el), "r1") == attendu
    assert resolu_js([el])[0]["r"]["cells"]["r1"]["c1"]["fill"] == attendu
    assert el["style"]["conditionalRules"] == regles                      # aucune règle modifiée ni réordonnée


def test_c1_position_entiere_ecrite_en_decimal_acceptee_des_deux_cotes():
    for valeur, attendu in ((1.0, "r1"), (3.0, "r3"), (1, "r1"), (100000.0, None)):
        r = position(1, st(fill=ROUGE)); r["position"] = valeur
        el = tableau(LIGNES, [r])
        e = []; M.valider([r], e.append)
        js = resolu_js([el])[0]
        assert e == [] and js["v"] == [], valeur
        res = M.resoudre(el)
        assert json.loads(json.dumps(res)) == js["r"] and [k for k in res["cells"]] == ([attendu] if attendu else []), valeur


def test_c1_valeurs_refusees_des_deux_cotes():
    mauvais = []
    for valeur in (0, -1, 0.0, -1.0, 1.5, "1", "1.0", "", True, False, None, [1], {}, 100001, 100001.0, 1e308):
        r = position(1, st(fill=ROUGE)); r["position"] = valeur; mauvais.append(r)
    for r, js in zip(mauvais, resolu_js([tableau(LIGNES, [r]) for r in mauvais])):
        e = []; M.valider([r], e.append)
        assert e and js["v"], r["position"]
        assert M.resoudre(tableau(LIGNES, [r]))["cells"] == {} == js["r"]["cells"], r["position"]


# ---------------------------------------------------------------------------------------------- parité JS / Python
VECTEURS = {
    "tri": (LIGNES[3:] + LIGNES[1:2] + LIGNES[:1] + LIGNES[2:3], [position(1, st(fill=ROUGE))]),
    "superposition": ([ligne("r2", "Acme AM Global Fund"), LIGNES[0], LIGNES[2]], [nom("Acme AM Global Fund", st(fill=JAUNE)), position(1, st(fill=ROUGE))]),
    "coexistence": (LIGNES, [nom("Alpha", st(fill=JAUNE, bold=True)), position(1, st(color="#FFFFFF"))]),
    "inexistante": (LIGNES, [position(9, st(fill=ROUGE))]),
    "cellule": (LIGNES, [position(3, st(fill=BLEU), scope="cell") | {"columnKey": "c2"}]),
    "doublons": ([ligne("r1", "Dup"), ligne("r2", "Dup"), ligne("r3", "Dup")], [nom("Dup", st(fill=JAUNE)), position(2, st(fill=ROUGE), rid="p2")]),
    "desactivee": (LIGNES, [position(1, st(fill=ROUGE), enabled=False), nom("Alpha", st(fill=JAUNE))]),
    "rang": (LIGNES, [nom("Alpha", st(fill=JAUNE)), {"id": "t1", "type": "threshold", "enabled": True, "columnKey": "c2", "op": "gt", "a": 0, "b": None,
                                                    "unit": "plain", "scope": "row", "style": st(fill="#00FF00")}, position(1, st(color="#FFFFFF"))]),
}


def resolu_js(elements):
    script = ("global.window = global; require(process.argv[1]); const els = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
              " process.stdout.write(JSON.stringify(els.map(e => ({r: DeckMaker.conditionalFormat.resolve(e), v: DeckMaker.conditionalFormat.validate(e.style.conditionalRules)}))));")
    import playwright
    node = pathlib.Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
    sortie = subprocess.run([str(node), "-e", script, str(JS)], input=json.dumps(elements), capture_output=True, text=True, timeout=120)
    assert sortie.returncode == 0, sortie.stderr[-800:]
    return json.loads(sortie.stdout)


def test_parite_moteur_js_python_sur_les_memes_vecteurs():
    noms = list(VECTEURS)
    elements = [tableau(l, copy.deepcopy(r)) for l, r in VECTEURS.values()]
    js = resolu_js(elements)
    for nm, el, sortie in zip(noms, elements, js):
        py = M.resoudre(copy.deepcopy(el))
        assert json.loads(json.dumps(py)) == sortie["r"], nm
        erreurs = []
        M.valider(el["style"]["conditionalRules"], erreurs.append)
        assert not erreurs and sortie["v"] == [], nm


def test_parite_validation_js_python():
    mauvais = []
    for valeur in (0, 1.5, "2", None, True, 100001):
        r = position(1, st(fill=ROUGE)); r["position"] = valeur; mauvais.append(r)
    r = position(1, st(fill=ROUGE)); r["refColumnKey"] = "c1"; mauvais.append(r)
    r = position(1, st(fill=ROUGE)); del r["position"]; mauvais.append(r)
    elements = [tableau(LIGNES, [r]) for r in mauvais]
    js = resolu_js(elements)
    for r, sortie in zip(mauvais, js):
        e = []
        M.valider([r], e.append)
        assert bool(e) == bool(sortie["v"]) and bool(e), r        # refus identique des deux côtés
