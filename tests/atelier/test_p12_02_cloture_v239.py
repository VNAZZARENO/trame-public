"""P12-02 — micro-patch de clôture V239 : reprise automatique d'un tri actif temporairement inexécutable + indicateur d'avertissement.

Scénarios discriminants rejoués sur V237 (défaut) puis V239 (corrigé). Serveur Trame réel, données SYNTHÉTIQUES.
Tri actif = content.sort.auto. États d'un tri actif : appliqué (indicateur violet) · inexécutable ou à réappliquer (indicateur
orange + infobulle) · désactivé (aucun indicateur).
"""
import re

from playwright.sync_api import expect

from test_calc_mode import trame  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p6_batch03_return_trial import project
from test_calc_valeur import saisir
from test_p12_02_tri_actif import (MENU, SOUS, cellule, choisir_ruban, colonne, ecrire_tri, lignes_menu, menu_ruban, tableau, une_table)

BADGE = ".dm-workspace-slide .dm-sort-badge"
AVERT = ".dm-workspace-slide .dm-sort-badge--warn"
REGLE_ASC = {"originalOrder": ["r1", "r2", "r3"], "last": {"columnKey": "@c2", "direction": "asc"}, "auto": {"columnKey": "@c2", "direction": "asc"}}


def visualiser(page, eid=None):
    cellule(page, 1, 2, eid).click()                      # le bouton est dans l'onglet Accueil du tableau sélectionné
    if page.locator(".dm-sortsplit__main").get_attribute("aria-pressed") != "true":
        page.locator(".dm-sortsplit__main").click()


def valeurs_par_ligne(page, pid, i=0):
    """{rowKey: [valeurs…]} : identité financière des lignes, indépendante de leur position."""
    t = tableau(page, pid, i)
    ks = [c["columnKey"] for c in t["content"]["columns"]]
    return {r["rowKey"]: [r["cells"][k]["value"] for k in ks] for r in t["content"]["rows"]}


def test_reprise_apres_suppression_de_la_formule_incompatible_sans_toucher_la_colonne_triee(app):
    page, pid = app([{"rows": 3, "cols": 3, "values": [["A", 1, None], ["B", 2, None], ["C", 3, None]], "layout": {"x": .05, "y": .2, "width": .5, "height": .4, "rotation": 0}}])
    choisir_ruban(page, 1, 2, "Tri croissant")
    saisir(page, 3, 3, "=INDEX(B1:B3;1)")                 # formule sensible à l'ordre : le tri ne peut plus être appliqué
    visualiser(page)
    expect(page.locator(BADGE)).to_have_count(1)
    expect(page.locator(AVERT)).to_have_count(0)           # tri appliqué : indicateur violet normal
    saisir(page, 2, 2, "50")                              # modification légitime conservée, tri impossible : avertissement
    expect(page.locator(".dm-workspace-toast", has_text="non appliqué")).to_have_count(1)
    avant = save(page, pid) and valeurs_par_ligne(page, pid)
    assert colonne(page, pid, 2) == [1, 50, 3]
    visualiser(page)
    expect(page.locator(AVERT)).to_have_count(1)           # jamais présenté comme appliqué
    assert "ordre" in page.locator(AVERT).get_attribute("title")
    saisir(page, 1, 1, "AA")                              # même cause qui persiste : pas de nouvelle notification
    expect(page.locator(".dm-workspace-toast", has_text="non appliqué")).to_have_count(1)
    expect(page.locator(AVERT)).to_have_count(1)
    saisir(page, 3, 3, "7")                               # la formule disparaît ; la colonne triée n'est PAS modifiée
    save(page, pid)
    assert colonne(page, pid, 2) == [1, 3, 50] and colonne(page, pid, 1) == ["AA", "C", "B"]
    apres = valeurs_par_ligne(page, pid)
    assert apres["r1"][:2] == ["AA", 1] and apres["r2"][:2] == ["B", 50] and apres["r3"][:2] == ["C", 3] and set(apres) == set(avant)   # identités
    visualiser(page)
    expect(page.locator(BADGE)).to_have_count(1)
    expect(page.locator(AVERT)).to_have_count(0)           # retour automatique à l'apparence normale
    page.keyboard.press("Control+z")                      # Undo : état bloqué restauré, indicateur cohérent
    save(page, pid)
    assert colonne(page, pid, 2) == [1, 50, 3]
    visualiser(page)
    expect(page.locator(AVERT)).to_have_count(1)
    page.keyboard.press("Control+y")
    save(page, pid)
    assert colonne(page, pid, 2) == [1, 3, 50]
    page.reload(); page.wait_for_selector(".dm-workspace-slide table")   # F5 : état recalculé depuis les données, jamais mémorisé
    visualiser(page)
    expect(page.locator(BADGE)).to_have_count(1)
    expect(page.locator(AVERT)).to_have_count(0)


def test_reprise_apres_fractionnement_d_une_fusion_incompatible(app):
    page, pid = app([{"rows": 3, "cols": 2, "values": [["A", 30], ["", 10], ["C", 20]], "merges": [{"rowKey": "r1", "columnKey": "c1", "rowSpan": 2, "colSpan": 1}],
                      "layout": {"x": .05, "y": .2, "width": .4, "height": .4, "rotation": 0}}])
    ecrire_tri(page, pid, REGLE_ASC)                     # configuration ancienne : tri actif, lignes non triées, fusion verticale
    visualiser(page)
    expect(page.locator(AVERT)).to_have_count(1)
    assert "fusion" in page.locator(AVERT).get_attribute("title")
    cellule(page, 1, 1).click()
    page.get_by_role("tab", name="Disposition").click()
    page.get_by_role("button", name="Annuler la fusion").click()
    save(page, pid)
    assert colonne(page, pid, 2) == [10, 20, 30] and colonne(page, pid, 1) == ["", "C", "A"]   # la ligne « B » (cellule couverte vide) suit sa valeur 10
    page.get_by_role("tab", name="Accueil").click()
    visualiser(page)
    expect(page.locator(AVERT)).to_have_count(0)


def test_reprise_apres_correction_de_types_mixtes_et_etats_de_plusieurs_tableaux(app):
    page, pid = app([
        {"rows": 3, "cols": 2, "values": [["A", 3], ["B", "x"], ["C", 1]], "layout": {"x": .05, "y": .2, "width": .4, "height": .3, "rotation": 0}},
        {"rows": 3, "cols": 2, "values": [["X", 1], ["Y", 2], ["Z", 3]], "layout": {"x": .55, "y": .2, "width": .4, "height": .3, "rotation": 0}}])
    for eid, sort in (("t0", REGLE_ASC), ("t1", {"originalOrder": ["r1", "r2", "r3"], "last": {"columnKey": "@c2", "direction": "asc"}, "auto": {"columnKey": "@c2", "direction": "asc"}})):
        page.evaluate("""async([id,eid,sort])=>{
          const p=await(await fetch('api/projets/'+id)).json();
          const t=p.slides[0].elements.find(e=>e.elementId===eid), ck=t.content.columns.map(c=>c.columnKey);
          t.content.sort=JSON.parse(JSON.stringify(sort).replace(/@c(\\d)/g,(m,i)=>ck[i-1]));
          const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
          if(!r.ok)throw Error(await r.text());
        }""", [pid, eid, sort])
    page.reload(); page.wait_for_selector(".dm-workspace-slide table")
    visualiser(page, "t0")
    expect(page.locator(BADGE)).to_have_count(2)
    expect(page.locator(AVERT)).to_have_count(1)           # t0 (types mixtes) orange ; t1 (trié) violet normal
    assert "mélange" in page.locator(AVERT).get_attribute("title")
    expect(page.locator(".dm-workspace-slide [data-dm-element-id='t1'] .dm-sort-badge--warn")).to_have_count(0)
    cellule(page, 2, 2, "t0").click(); page.keyboard.type("2"); page.keyboard.press("Enter")   # texte corrigé en nombre
    save(page, pid)
    assert colonne(page, pid, 2, 0) == [1, 2, 3] and colonne(page, pid, 1, 0) == ["C", "B", "A"]
    expect(page.locator(AVERT)).to_have_count(0)


def test_ligne_vide_inseree_puis_renseignee(app):
    page, pid = une_table(app, [["A", 1], ["B", 2], ["C", 3]])
    choisir_ruban(page, 1, 2, "Tri croissant")
    cellule(page, 1, 2).click(button="right")
    page.locator(MENU).get_by_role("menuitem", name="Lignes et colonnes", exact=True).hover()
    page.locator(SOUS).locator(".dm-workspace-menu__label", has_text=re.compile("^Insérer une ligne en dessous$")).click()
    save(page, pid)
    assert colonne(page, pid, 1) == ["A", "", "B", "C"] or colonne(page, pid, 1)[1] in ("", None)   # vide : reste là où elle a été insérée
    saisir(page, 2, 2, "2.5")
    save(page, pid)
    assert colonne(page, pid, 2) == [1, 2, 2.5, 3] or colonne(page, pid, 2) == [1, 2, 2.5, 3.0]   # renseignée : rejoint sa place


def test_conservation_des_regles_conditionnelles_apres_deplacement_des_lignes(app):
    regle = {"id": "t1", "type": "threshold", "enabled": True, "columnKey": "c2", "op": "gt", "a": 5, "b": None, "unit": "plain", "scope": "cell",
             "style": {"fill": "#F7BFC4", "color": None, "bold": False}}
    page, pid = une_table(app, [["A", 9], ["B", 1], ["C", 7], ["D", 3]], style={"conditionalRules": [regle]})
    fond = lambda rk: page.locator(f".dm-workspace-slide [data-dm-element-id='t0'] td[data-dm-row='{rk}'][data-dm-col='c2']").evaluate("n => getComputedStyle(n).backgroundColor")
    avant = {rk: fond(rk) for rk in ("r1", "r2", "r3", "r4")}
    assert avant["r1"] == avant["r3"] != avant["r2"] == avant["r4"]
    choisir_ruban(page, 1, 2, "Tri croissant")
    save(page, pid)
    assert colonne(page, pid, 1) == ["B", "D", "C", "A"]
    assert tableau(page, pid)["style"]["conditionalRules"] == [regle]
    assert {rk: fond(rk) for rk in ("r1", "r2", "r3", "r4")} == avant      # la mise en forme suit chaque ligne


def test_duplication_de_slide_contenant_un_tableau_trie_et_bloque(app):
    page, pid = app([{"rows": 3, "cols": 2, "values": [["A", 3], ["B", "x"], ["C", 1]], "layout": {"x": .05, "y": .2, "width": .4, "height": .4, "rotation": 0}}])
    ecrire_tri(page, pid, REGLE_ASC)
    visualiser(page)
    expect(page.locator(AVERT)).to_have_count(1)
    page.locator(".dm-workspace-thumb").first.click(button="right")
    page.get_by_role("menuitem", name=re.compile("^Dupliquer la slide")).click()
    expect(page.locator(".dm-workspace-thumb")).to_have_count(2)
    page.locator(".dm-workspace-thumb").nth(1).click()
    visualiser(page)
    expect(page.locator(AVERT)).to_have_count(1)           # la copie porte le même état, recalculé (jamais présenté comme appliqué)
    save(page, pid)
    assert page.locator(".dm-workspace-thumb .dm-sort-badge").count() == 0
    sl = project(page, pid)["slides"]
    assert len(sl) == 2 and all(e["content"]["sort"]["auto"]["direction"] == "asc" for s in sl for e in s["elements"] if e["kind"] == "table")


def test_note_du_menu_indique_le_tri_non_applique(app):
    page, pid = app([{"rows": 3, "cols": 2, "values": [["A", 3], ["B", "x"], ["C", 1]], "layout": {"x": .05, "y": .2, "width": .4, "height": .4, "rotation": 0}}])
    ecrire_tri(page, pid, REGLE_ASC)
    menu_ruban(page, 1, 2)
    note = lignes_menu(page, MENU)[-1]["texte"]
    assert note.startswith("Tri actif non appliqué") and "mélange" in note, note


def test_reproduction_defaut_v237_ordre_seul_apres_suppression_de_la_formule(app):
    """Scénario exact du contre-audit, sans aucune assertion sur les indicateurs : V237 laisse 1, 50, 3 ; V239 doit donner 1, 3, 50."""
    page, pid = app([{"rows": 3, "cols": 3, "values": [["A", 1, None], ["B", 2, None], ["C", 3, None]], "layout": {"x": .05, "y": .2, "width": .5, "height": .4, "rotation": 0}}])
    choisir_ruban(page, 1, 2, "Tri croissant")
    saisir(page, 3, 3, "=INDEX(B1:B3;1)")
    saisir(page, 2, 2, "50")
    save(page, pid)
    assert colonne(page, pid, 2) == [1, 50, 3]            # tri impossible : données conservées
    saisir(page, 3, 3, "7")                               # la formule incompatible disparaît
    save(page, pid)
    assert colonne(page, pid, 2) == [1, 3, 50], colonne(page, pid, 2)
