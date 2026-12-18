"""Phase 10 — réunification complémentaire (batch 02 P10-18 / P10-19 / P10-20 sur V114) : croisements nouveaux, vrai Workspace.

A. Tri (P10-18) × thème de tableau appliqué (P10-21) : la trace appliedTheme reste valide (serveur), les styles suivent leur
   ligne comme les styles manuels, « Aucun thème » après tri retire exactement les styles du thème, données inchangées.
B. Tri × barre fx conditionnelle (PATCH 1, V113) × Undo / Redo × F5 : la barre affiche la formule RÉÉCRITE après tri,
   une saisie par la barre recalcule, un seul pas d'historique par geste.
C. Menu contextuel P10-20 × composants de graphique P10-05 : chaque entrée n'apparaît qu'une fois (crochet appelé une seule fois).
Données synthétiques uniquement.
"""
import re

from playwright.sync_api import expect

from banc_final_phase4 import final_scene  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import td as tdk
from test_personnalisation import noeud
from test_p10_21_application_themes import (TAB_A, appliquer, choisir_tableau, donnees, el, elements, enregistrer, maj,  # noqa: F401
                                            ouvrir_galerie, semer)
from test_calc_mode import trame as trame_calc  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_calc_valeur import td, valeur, vierge, saisir
from test_patch1_barre_formule import fx

MENU = ".dm-workspace-menu:not(.dm-anim-sortie):not(.dm-workspace-menu--sub)"
SOUS = ".dm-workspace-menu--sub"


def trier_cellule(page, cellule, libelle):
    cellule.click(button="right")
    expect(page.locator(MENU)).to_be_visible()
    page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True).hover()
    # P12-02 : sens de tri = choix exclusifs (menuitemradio), « Désactiver le tri » = menuitem
    page.locator(SOUS).locator("[role^=menuitem]", has=page.locator(".dm-workspace-menu__label", has_text=re.compile("^" + re.escape(libelle) + "$"))).click()


def ordre(t):
    return [r["rowKey"] for r in t["content"]["rows"]]


def donnees_par_ligne(t):
    """donnees() indépendamment de l'ordre des lignes (le tri change l'ordre, jamais le contenu d'une ligne)."""
    import copy
    u = copy.deepcopy(t)
    u["content"]["rows"] = sorted(u["content"]["rows"], key=lambda r: r["rowKey"])
    u["content"].pop("sort", None)
    return donnees(u)


def test_tri_apres_theme_de_tableau_trace_valide_et_retrait(final_scene):  # noqa: F811
    s = final_scene
    pid = s.create(elements())
    p = s.page
    semer(p, themes=(TAB_A,), graphiques=())
    maj(p, pid, """const t = p.slides[0].elements.find(e => e.elementId === 'el-tab');
      t.bindings = [];
      ['r1', 'r2', 'r3'].forEach((rk, i) => { const row = t.content.rows.find(r => r.rowKey === rk); row.cells.c1 = { value: 'L' + (i + 1), bindingId: null };
        row.cells.c2 = { value: [5, 9, 1][i], bindingId: null }; row.cells.c3 = { value: 'x', bindingId: null }; });
      t.style.cellStyles = { r3: { c1: { color: '#C00000' } } };   // personnalisation manuelle""")
    t0 = el(p, pid, "el-tab")
    choisir_tableau(p)
    appliquer(ouvrir_galerie(p), "tab-a")
    enregistrer(p)
    t1 = el(p, pid, "el-tab")
    assert t1["style"]["appliedTheme"]["id"] == "tab-a" and ordre(t1) == ["r1", "r2", "r3"]
    trier_cellule(p, tdk(p, "r2", "c2"), "Tri décroissant")
    enregistrer(p)                                                    # le serveur valide le contrat (trace + content.sort)
    t2 = el(p, pid, "el-tab")
    assert [next(r for r in t2["content"]["rows"] if r["rowKey"] == k)["cells"]["c2"]["value"] for k in ordre(t2)] == [9, 5, 1]
    assert ordre(t2) == ["r2", "r1", "r3"] and t2["content"]["sort"]["originalOrder"] == ["r1", "r2", "r3"]
    assert t2["style"]["appliedTheme"] == t1["style"]["appliedTheme"] and t2["style"]["cellStyles"] == t1["style"]["cellStyles"]   # styles liés à la ligne
    assert donnees_par_ligne(t2) == donnees_par_ligne(t0)
    p.reload(); tdk(p, "r1", "c1").wait_for()                       # F5
    assert el(p, pid, "el-tab") == t2
    choisir_tableau(p)
    ouvrir_galerie(p).locator("[data-dm-tg-base='base-aucun']").click()   # retrait du thème APRÈS le tri
    enregistrer(p)
    t3 = el(p, pid, "el-tab")
    assert t3["style"].get("cellStyles") == {"r3": {"c1": {"color": "#C00000"}}} and t3["style"].get("appliedTheme") is None
    assert ordre(t3) == ["r2", "r1", "r3"] and donnees_par_ligne(t3) == donnees_par_ligne(t0)
    trier_cellule(p, tdk(p, "r2", "c2"), "Désactiver le tri")      # P12-02 : l'ordre actuel est conservé
    enregistrer(p)
    t4 = el(p, pid, "el-tab")
    assert ordre(t4) == ["r2", "r1", "r3"] and "auto" not in (t4["content"].get("sort") or {}) and donnees_par_ligne(t4) == donnees_par_ligne(t0)


def test_tri_barre_fx_formule_reecrite_undo_redo_f5(app):  # noqa: F811
    page, pid = vierge(app)
    for r, (nom, perf) in enumerate((("CAC 40", "2"), ("Nasdaq", "8"), ("MSCI World", "4")), start=1):
        saisir(page, r, 1, nom); saisir(page, r, 2, perf)
    saisir(page, 1, 4, "=B1+B2")
    trier_cellule(page, td(page, 1, 2), "Tri décroissant")
    save(page, pid)
    assert [valeur(page, pid, r, 1)["value"] for r in (1, 2, 3)] == ["Nasdaq", "MSCI World", "CAC 40"]
    assert valeur(page, pid, 3, 4)["formula"]["expr"] == "=B3+B1" and valeur(page, pid, 3, 4)["value"] == 10
    page.keyboard.press("Escape")
    td(page, 3, 4).click()
    expect(fx(page)).to_be_visible()
    expect(fx(page)).to_have_value("=B3+B1")                          # la barre lit la formule réécrite par le tri
    fx(page).click(); fx(page).press("Control+a"); fx(page).type("=B3*10"); fx(page).press("Enter")
    save(page, pid)
    assert valeur(page, pid, 3, 4)["formula"]["expr"] == "=B3*10" and valeur(page, pid, 3, 4)["value"] == 20
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")                                  # un pas : la saisie par la barre
    save(page, pid)
    assert valeur(page, pid, 3, 4)["formula"]["expr"] == "=B3+B1" and valeur(page, pid, 1, 1)["value"] == "Nasdaq"
    page.keyboard.press("Control+z")                                  # un pas : le tri
    save(page, pid)
    assert [valeur(page, pid, r, 1)["value"] for r in (1, 2, 3)] == ["CAC 40", "Nasdaq", "MSCI World"]
    assert valeur(page, pid, 1, 4)["formula"]["expr"] == "=B1+B2" and valeur(page, pid, 1, 4)["value"] == 10
    page.keyboard.press("Control+y")
    save(page, pid)
    page.reload(); page.wait_for_selector(".dm-workspace-slide table")
    assert valeur(page, pid, 3, 4)["formula"]["expr"] == "=B3+B1" and valeur(page, pid, 1, 1)["value"] == "Nasdaq"
    td(page, 3, 4).click()
    expect(fx(page)).to_have_value("=B3+B1")


def test_menu_contextuel_graphique_sans_entree_en_double(final_scene):  # noqa: F811
    s = final_scene
    s.create(elements())
    p = s.page
    b = noeud(p, "el-combi").bounding_box()
    p.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    p.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, button="right")
    menu = p.locator(MENU)
    expect(menu).to_be_visible()
    textes = [t.strip() for t in menu.locator(".dm-workspace-menu__label").all_inner_texts() if t.strip()]
    assert textes and len(textes) == len(set(textes)), textes
    assert p.evaluate("() => (DeckMaker.workspace.contextMenuHooks || []).filter(h => h.dmChartParts).length") == 1
    p.keyboard.press("Escape")
