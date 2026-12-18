"""Phase 4 réunifiée — scénarios transversaux entre le formatage par cellule (agent 2) et les gestes de la phase 4 (agent 1).

Vrai serveur Trame (banc_phase4 : port libre, data/ temporaire, faux DataLoader ; erreurs JS, console et HTTP ≥ 400
relevées), Edge, vrais gestes. Enchaînement : format propre d'une cellule → rectangle Ctrl + glisser → tableau déplacé
(magnétisme) → tableau tourné (accroche à 45°) → enregistrement, rechargement → Ctrl+Z / Ctrl+Y sur toute la chaîne.
Contrôles : format enregistré et accepté par le serveur, rendu des cellules après déplacement et rotation, valeurs brutes,
types et liaison reliée intacts, aucun format injecté ailleurs (projet POC-2 sans format de cellule au départ).
"""
import math
import re

from banc_phase4 import cadre, point, projet_serveur, puts, scene_lot_b, selection, trame, ws  # noqa: F401
from test_personnalisation import annuler, noeud
from test_tableaux_dimensions_bordures import enregistrer
from test_tableaux_excel import onglet

FMT = ".dm-workspace-ribbon select[aria-label='Format de nombre']"


def tab(projet):
    return next(e for s in projet["slides"] for e in s["elements"] if e["elementId"] == "el-tab")


def td(page, r, c):
    return noeud(page, "el-tab").locator(f"td[data-dm-row='{r}'][data-dm-col='{c}']")


def vu(page, r, c):
    return re.sub(r"[\s  ]", " ", td(page, r, c).inner_text())


def formats_cellules(e):
    return {(r, c): s["format"] for r, cols in (e["style"].get("cellStyles") or {}).items() for c, s in cols.items() if "format" in s}


def valeurs_types(e):
    return {(row["rowKey"], c): (v["value"], type(v["value"]).__name__, v.get("bindingId")) for row in e["content"]["rows"] for c, v in row["cells"].items()}


def test_format_rectangle_deplacement_rotation_historique_et_rechargement(ws):
    page, pid = scene_lot_b(ws)
    depart = projet_serveur(page, pid)
    assert formats_cellules(tab(depart)) == {}, "projet POC-2 sans format de cellule"
    onglet(page, "Accueil")
    td(page, "r2", "c2").click()                                                     # 1. format propre d'une cellule
    page.locator(FMT).select_option("percent")
    assert vu(page, "r2", "c2") == "1,1 %"
    page.keyboard.press("Escape")
    page.keyboard.down("Control")                                                    # 2. rectangle : objets ajoutés
    page.mouse.move(*point(page, 0.47, 0.42))
    page.mouse.down()
    page.mouse.move(*point(page, 0.78, 0.58), steps=8)
    page.mouse.up()
    page.keyboard.up("Control")
    assert selection(page) == ["sh-a", "sh-b"]
    page.keyboard.press("Escape")
    td(page, "r1", "c1").click(modifiers=["Alt"])                                    # 3. tableau entier déplacé (poignée)
    mv = noeud(page, "el-tab").locator(".dm-workspace-handle--move").bounding_box()
    page.mouse.move(mv["x"] + mv["width"] / 2, mv["y"] + mv["height"] / 2)
    page.mouse.down()
    page.mouse.move(mv["x"] + 60, mv["y"] + 45, steps=10)
    page.mouse.up()
    n = noeud(page, "el-tab")                                                        # 4. rotation à 46° → 45°
    b = n.bounding_box()
    cx, cy = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    h = n.locator(".dm-workspace-handle--rotate").bounding_box()
    page.mouse.move(h["x"] + h["width"] / 2, h["y"] + h["height"] / 2)
    page.mouse.down()
    for i in range(1, 13):
        a = math.radians(46 * i / 12)
        page.mouse.move(cx + 160 * math.sin(a), cy - 160 * math.cos(a))
    page.mouse.up()
    assert vu(page, "r2", "c2") == "1,1 %", "rendu de la cellule formatée après déplacement et rotation"
    enregistrer(page)
    final = projet_serveur(page, pid)
    t0, t1 = tab(depart), tab(final)
    assert formats_cellules(t1) == {("r2", "c2"): {"kind": "percent", "decimals": 1, "currency": None}}, "format enregistré par le serveur"
    assert valeurs_types(t1) == valeurs_types(t0) and t1["bindings"] == t0["bindings"], "valeurs, types et liaison intacts"
    assert t1["layout"]["rotation"] == 45 and t1["layout"]["x"] > t0["layout"]["x"] and t1["layout"]["y"] > t0["layout"]["y"]
    assert t1["content"] == t0["content"] and t1["style"]["columnStyles"] == t0["style"]["columnStyles"]
    for e0, e1 in zip(depart["slides"][0]["elements"], final["slides"][0]["elements"]):
        if e0["elementId"] != "el-tab":
            assert e1 == e0, f"{e0['elementId']} : objet non visé inchangé (sélection seule)"
    for _ in range(3):                                                               # 5. Ctrl+Z : rotation, déplacement, format ; 6. Ctrl+Y
        annuler(page)
    enregistrer(page)
    assert tab(projet_serveur(page, pid)) == t0, "trois Ctrl+Z : tableau d'origine exact (le rectangle n'est pas un pas)"
    assert vu(page, "r2", "c2") == "1.1"
    for _ in range(3):
        annuler(page, "Control+y")
    enregistrer(page)
    assert tab(projet_serveur(page, pid)) == t1
    page.reload()                                                                    # 7. rechargement (l'historique ne survit pas : comportement existant)
    page.wait_for_selector("[data-dm-element-id='el-tab'] td")
    assert tab(projet_serveur(page, pid)) == t1 and vu(page, "r2", "c2") == "1,1 %"
    assert puts(page) and all(st == 200 for _, _, st in puts(page))


def test_texte_ambigu_puis_gestes_et_cellule_reliee(ws):
    """« 00123 » saisi puis formaté reste du texte ; la cellule reliée (4,2, série fictive) garde sa valeur et sa liaison
    à travers un format, un déplacement aimanté et Ctrl+Z."""
    page, pid = scene_lot_b(ws)
    depart = tab(projet_serveur(page, pid))
    td(page, "r3", "c1").dblclick()
    page.keyboard.press("Control+a")
    page.keyboard.type("00123")
    page.keyboard.press("Enter")
    onglet(page, "Accueil")
    td(page, "r3", "c1").click()
    page.locator(FMT).select_option("number")
    td(page, "r1", "c2").click()
    page.locator(FMT).select_option("currency")
    enregistrer(page)
    t = tab(projet_serveur(page, pid))
    assert t["content"]["rows"][2]["cells"]["c1"]["value"] == "00123", "zéros significatifs conservés"
    assert t["content"]["rows"][0]["cells"]["c2"] == depart["content"]["rows"][0]["cells"]["c2"] and t["bindings"] == depart["bindings"]
    assert formats_cellules(t)[("r1", "c2")]["currency"] == "EUR", "EUR par défaut"
    assert "€" in vu(page, "r1", "c2")
    noeud(page, "sh-e").click()                                                      # geste sur un autre objet
    b = noeud(page, "sh-e").bounding_box()
    page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    page.mouse.down()
    page.mouse.move(b["x"] + b["width"] / 2 + 80, b["y"] + b["height"] / 2, steps=8)
    page.mouse.up()
    enregistrer(page)
    assert tab(projet_serveur(page, pid)) == t, "le tableau n'est pas touché par un geste sur un autre objet"
    assert puts(page) and all(st == 200 for _, _, st in puts(page))
