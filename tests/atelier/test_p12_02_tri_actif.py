"""P12-02 — tri unique toujours actif, bouton scindé « Tri » et indicateurs de tri (12 - PHASE 12.md, BUG FEATURES N°2).

Vrai Workspace, serveur Trame réel avec le moteur de formules, données SYNTHÉTIQUES. Scénarios discriminants :
menu identique ruban / clic droit, re-tri après saisie / collage / formule, un seul Annuler, « Désactiver le tri » qui garde
l'ordre, ancien tri ponctuel jamais promu en tri permanent, indicateurs ON / OFF (toutes les tables, sans toucher au projet,
absents des vignettes), colonne de tri supprimée, formules qui suivent leurs lignes.
"""
import json
import re

import pytest
from playwright.sync_api import expect

from test_calc_mode import trame  # noqa: F401
from test_p5_batch3_clipboard import app, save, paste_current  # noqa: F401
from test_p6_batch03_return_trial import project
from test_calc_valeur import td, saisir

MENU = ".dm-workspace-menu:not(.dm-anim-sortie):not(.dm-workspace-menu--sub)"
SOUS = ".dm-workspace-menu--sub"
VALEURS = [["A", 30], ["B", 10], ["C", 20], ["D", 40]]


def une_table(app, valeurs=VALEURS, **plus):
    spec = {"rows": len(valeurs), "cols": 2, "values": valeurs, "layout": {"x": .05, "y": .2, "width": .4, "height": .4, "rotation": 0}}
    spec.update(plus)
    return app([spec])


def tableau(page, pid, i=0):
    return [e for e in project(page, pid)["slides"][0]["elements"] if e["kind"] == "table"][i]


def colonne(page, pid, c, i=0):
    t = tableau(page, pid, i)
    ck = t["content"]["columns"][c - 1]["columnKey"]
    return [r["cells"][ck]["value"] for r in t["content"]["rows"]]


def cellule(page, r, c, eid=None):
    if eid is None:
        return td(page, r, c)
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] tbody tr:nth-child({r}) td:nth-child({c})")


def menu_ruban(page, r, c, eid=None):
    cellule(page, r, c, eid).click()
    page.locator(".dm-sortsplit__arrow").click()
    expect(page.locator(MENU)).to_be_visible()


def choisir_ruban(page, r, c, libelle, eid=None):
    menu_ruban(page, r, c, eid)
    page.locator(MENU).locator(".dm-workspace-menu__label", has_text=re.compile("^" + re.escape(libelle) + "$")).click()


def menu_clic_droit(page, r, c):
    td(page, r, c).click(button="right")
    expect(page.locator(MENU)).to_be_visible()
    page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True).hover()
    expect(page.locator(SOUS)).to_be_visible()


def choisir_clic_droit(page, r, c, libelle):
    menu_clic_droit(page, r, c)
    page.locator(SOUS).locator(".dm-workspace-menu__label", has_text=re.compile("^" + re.escape(libelle) + "$")).click()


def lignes_menu(page, selecteur):
    return page.evaluate("""s=>[...document.querySelector(s).children].map(n=>({
      type:n.className.replace('dm-workspace-menu__','').split(' ')[0],
      texte:(n.querySelector('.dm-workspace-menu__label')||n).textContent.trim(),
      role:n.getAttribute('role'),checked:n.getAttribute('aria-checked'),disabled:!!n.disabled})).filter(x=>x.type!=='sep')""", selecteur)


def ecrire_tri(page, pid, sort):
    """Réécrit content.sort du tableau (configurations anciennes) puis recharge l'atelier."""
    page.evaluate("""async([id,sort])=>{
      const p=await(await fetch('api/projets/'+id)).json();
      const t=p.slides[0].elements.find(e=>e.kind==='table');
      const ck=t.content.columns.map(c=>c.columnKey);
      t.content.sort=JSON.parse(JSON.stringify(sort).replace(/@c(\\d)/g,(m,i)=>ck[i-1]));
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
      if(!r.ok)throw Error(await r.text());
    }""", [pid, sort])
    page.reload()
    page.wait_for_selector(".dm-workspace-slide table")


def test_menu_identique_ruban_et_clic_droit(app):
    page, pid = une_table(app)
    menu_ruban(page, 2, 2)
    ruban = lignes_menu(page, MENU)
    page.keyboard.press("Escape")
    menu_clic_droit(page, 2, 2)
    droit = lignes_menu(page, SOUS)
    assert ruban == droit, (ruban, droit)
    libelles = [x["texte"] for x in ruban]
    assert libelles == ["Colonne B · Col 2", "Tri croissant", "Tri décroissant", "Désactiver le tri", "1re ligne = en-tête (fixe)", "Aucun tri actif"], libelles
    off = next(x for x in ruban if x["texte"] == "Désactiver le tri")
    assert off["disabled"] is True                                   # aucun tri actif : rien à désactiver
    assert not any(x["texte"] in ("Annuler le tri", "Aucun", "Croissant", "Décroissant", "Tri automatique") for x in ruban)
    page.keyboard.press("Escape")
    choisir_clic_droit(page, 2, 2, "Tri décroissant")                # activé au clic droit : le ruban l'indique aussitôt
    menu_ruban(page, 2, 2)
    ruban = lignes_menu(page, MENU)
    assert [x["checked"] for x in ruban if x["texte"] in ("Tri croissant", "Tri décroissant")] == ["false", "true"]
    assert ruban[-1]["texte"] == "Tri actif : B · Col 2 · décroissant" and not next(x for x in ruban if x["texte"] == "Désactiver le tri")["disabled"]


def test_tri_actif_reapplique_apres_saisie_collage_et_un_seul_annuler(app):
    page, pid = une_table(app)
    choisir_ruban(page, 1, 2, "Tri croissant")
    save(page, pid)
    assert colonne(page, pid, 2) == [10, 20, 30, 40] and colonne(page, pid, 1) == ["B", "C", "A", "D"]
    t = tableau(page, pid)
    assert t["content"]["sort"]["auto"]["direction"] == "asc"
    saisir(page, 1, 2, "35")                                         # saisie manuelle : la ligne rejoint sa place
    save(page, pid)
    assert colonne(page, pid, 2) == [20, 30, 35, 40] and colonne(page, pid, 1) == ["C", "A", "B", "D"]
    page.keyboard.press("Control+z")                                 # UNE entrée : valeur ET ordre reviennent ensemble
    save(page, pid)
    assert colonne(page, pid, 2) == [10, 20, 30, 40] and colonne(page, pid, 1) == ["B", "C", "A", "D"]
    page.keyboard.press("Control+y")
    save(page, pid)
    assert colonne(page, pid, 2) == [20, 30, 35, 40]
    td(page, 1, 2).click(); page.keyboard.press("Control+c")          # collage interne d'une cellule (20) sur la dernière ligne (40)
    td(page, 4, 2).click()
    paste_current(page)
    save(page, pid)
    assert colonne(page, pid, 2) == [20, 20, 30, 35] and colonne(page, pid, 1) == ["C", "D", "A", "B"]   # égalité : ordre relatif conservé
    choisir_ruban(page, 1, 2, "Tri décroissant")                     # changement de sens : tri immédiat, une règle
    save(page, pid)
    assert colonne(page, pid, 2) == [35, 30, 20, 20]
    choisir_ruban(page, 1, 2, "Désactiver le tri")                   # l'ordre ACTUEL est conservé (aucune restauration)
    save(page, pid)
    assert colonne(page, pid, 2) == [35, 30, 20, 20] and "auto" not in (tableau(page, pid)["content"].get("sort") or {})
    saisir(page, 1, 2, "1")                                          # plus de tri actif : la ligne ne bouge plus
    save(page, pid)
    assert colonne(page, pid, 2) == [1, 30, 20, 20]


def test_ancien_tri_ponctuel_n_est_pas_promu_et_ancien_tri_auto_reste_actif(app):
    page, pid = une_table(app, [["A", 10], ["B", 20], ["C", 30]])
    ecrire_tri(page, pid, {"originalOrder": ["r2", "r1", "r3"], "last": {"columnKey": "@c2", "direction": "asc"}})   # ancien tri ponctuel
    menu_ruban(page, 1, 2)
    assert lignes_menu(page, MENU)[-1]["texte"] == "Aucun tri actif"
    page.keyboard.press("Escape")
    saisir(page, 1, 2, "99")                                         # jamais de tri permanent silencieux
    save(page, pid)
    assert colonne(page, pid, 2) == [99, 20, 30]
    ecrire_tri(page, pid, {"originalOrder": ["r1", "r2", "r3"], "last": {"columnKey": "@c2", "direction": "desc"}, "auto": {"columnKey": "@c2", "direction": "desc"}})
    menu_ruban(page, 1, 2)
    note = lignes_menu(page, MENU)[-1]["texte"]                      # V239 : ancien tri actif sur des lignes hors ordre = jamais présenté comme appliqué
    assert note.startswith("Tri actif non appliqué") and note.endswith("(B · Col 2 · décroissant)"), note
    page.keyboard.press("Escape")
    saisir(page, 3, 2, "500")                                        # ancien tri automatique : toujours réappliqué
    save(page, pid)
    assert colonne(page, pid, 2) == [500, 99, 20]


def test_indicateurs_tri_on_off_toutes_les_tables_sans_effet_sur_le_projet(app):
    page, pid = app([
        {"rows": 3, "cols": 2, "values": [["A", 3], ["B", 1], ["C", 2]], "layout": {"x": .05, "y": .2, "width": .4, "height": .3, "rotation": 0}},
        {"rows": 3, "cols": 2, "values": [["X", 9], ["Y", 7], ["Z", 8]], "layout": {"x": .55, "y": .2, "width": .4, "height": .3, "rotation": 0}}])
    badge = page.locator(".dm-workspace-slide .dm-sort-badge")
    choisir_ruban(page, 1, 2, "Tri décroissant", "t0")
    expect(badge).to_have_count(0)                                   # OFF par défaut : aucun indicateur
    avant = json.dumps(save(page, pid)["slides"], sort_keys=True)
    boite = page.locator(".dm-workspace-slide [data-dm-element-id='t0']").bounding_box()
    cellule(page, 1, 2, "t0").click()                                # le bouton est dans l'onglet Accueil du tableau sélectionné
    page.locator(".dm-sortsplit__main").click()
    expect(badge).to_have_count(1)
    expect(badge).to_have_text("Tri ↓ · B · Col 2")
    assert badge.get_attribute("data-dm-ui-only") is not None
    assert badge.evaluate("n=>getComputedStyle(n).pointerEvents") == "none"
    assert page.locator(".dm-sortsplit__main").get_attribute("aria-pressed") == "true"
    b = badge.bounding_box()
    assert b["y"] + b["height"] <= boite["y"] + 1                    # au-dessus du tableau
    assert page.locator(".dm-workspace-slide [data-dm-element-id='t0']").bounding_box() == boite   # taille et position inchangées
    page.locator(".dm-workspace-slide [data-dm-element-id='t1'] td").first.click()   # autre tableau (non trié) sélectionné
    expect(badge).to_have_count(1)                                   # l'indicateur reste sur le tableau trié non sélectionné
    assert page.locator(".dm-workspace-thumb .dm-sort-badge, .dm-workspace-thumbs .dm-sort-badge").count() == 0
    assert json.dumps(save(page, pid)["slides"], sort_keys=True) == avant      # le projet n'a pas changé d'un octet
    choisir_ruban(page, 1, 2, "Tri croissant", "t1")
    expect(badge).to_have_count(2)                                   # tous les tris actifs de la slide
    page.locator(".dm-sortsplit__main").click()
    expect(badge).to_have_count(0)
    page.locator(".dm-workspace-slide [data-dm-element-id='t0'] tbody tr:nth-child(1) td:nth-child(2)").click()
    page.keyboard.type("0"); page.keyboard.press("Enter")           # OFF : les tris restent actifs (0 rejoint la fin du tri décroissant)
    save(page, pid)
    assert colonne(page, pid, 2, 0)[-1] == 0


def test_colonne_de_tri_supprimee_desactive_le_tri_ordre_conserve(app):
    page, pid = app([{"rows": 3, "cols": 3, "values": [["A", 3, 1], ["B", 1, 2], ["C", 2, 3]], "layout": {"x": .05, "y": .2, "width": .5, "height": .3, "rotation": 0}}])
    choisir_ruban(page, 1, 3, "Tri décroissant")                     # colonne C : 3, 2, 1
    save(page, pid)
    assert colonne(page, pid, 1) == ["C", "B", "A"]
    td(page, 1, 3).click(button="right")
    page.locator(MENU).get_by_role("menuitem", name="Lignes et colonnes", exact=True).hover()
    page.locator(SOUS).locator(".dm-workspace-menu__label", has_text=re.compile("^Supprimer la colonne$")).click()
    page.get_by_role("button", name="Supprimer les valeurs").click()
    expect(page.locator(".dm-workspace-toast").last).to_contain_text("colonne de tri a été supprimée")
    save(page, pid)
    t = tableau(page, pid)
    assert len(t["content"]["columns"]) == 2 and colonne(page, pid, 1) == ["C", "B", "A"]
    assert "auto" not in (t["content"].get("sort") or {})


def test_formules_suivent_leurs_lignes_et_formule_sensible_a_l_ordre_refusee(app):
    page, pid = app([{"rows": 3, "cols": 3, "values": [["A", 3, None], ["B", 1, None], ["C", 2, None]],
                      "layout": {"x": .05, "y": .2, "width": .5, "height": .4, "rotation": 0}}])
    for r in (1, 2, 3):
        saisir(page, r, 3, f"=B{r}*10")
    choisir_ruban(page, 1, 2, "Tri croissant")
    save(page, pid)
    t = tableau(page, pid)
    assert colonne(page, pid, 1) == ["B", "C", "A"] and [r["cells"][t["content"]["columns"][2]["columnKey"]]["value"] for r in t["content"]["rows"][:3]] == [10, 20, 30]
    saisir(page, 1, 2, "7")                                          # B passe en dernier ; recalcul + re-tri : UNE entrée
    save(page, pid)
    t = tableau(page, pid)
    ck3 = t["content"]["columns"][2]["columnKey"]
    assert colonne(page, pid, 1)[:3] == ["C", "A", "B"] and colonne(page, pid, 2)[:3] == [2, 3, 7]
    assert [r["cells"][ck3]["value"] for r in t["content"]["rows"][:3]] == [20, 30, 70]     # chaque formule suit SA ligne
    page.keyboard.press("Control+z")
    save(page, pid)
    t = tableau(page, pid)
    assert colonne(page, pid, 1) == ["B", "C", "A"] and [r["cells"][ck3]["value"] for r in t["content"]["rows"][:3]] == [10, 20, 30]
    saisir(page, 3, 3, "=INDEX(B1:B3;1)")                            # sensible à l'ordre : la saisie reste, le re-tri est refusé
    saisir(page, 2, 2, "50")                                         # modifie la clé : re-tri impossible, avertissement, donnée conservée
    expect(page.locator(".dm-workspace-toast").last).to_contain_text("tri actif non appliqué")
    save(page, pid)
    assert colonne(page, pid, 2) == [1, 50, 3]


def test_vides_egalites_valeurs_extremes_dans_les_deux_sens(app):
    page, pid = une_table(app, [["a", 5], ["b", None], ["c", 5], ["d", -3], ["e", 1e12], ["f", 0]])
    choisir_ruban(page, 1, 2, "Tri croissant")
    save(page, pid)
    assert colonne(page, pid, 1) == ["d", "f", "a", "c", "e", "b"]      # vide en fin ; égalités a, c : ordre relatif conservé
    choisir_ruban(page, 1, 2, "Tri décroissant")
    save(page, pid)
    assert colonne(page, pid, 1) == ["e", "a", "c", "f", "d", "b"]      # vide toujours en fin, a avant c


def test_duplication_du_tableau_copie_independante_du_tri(app):
    page, pid = une_table(app, [["A", 3], ["B", 1], ["C", 2]])
    choisir_ruban(page, 1, 2, "Tri croissant")
    save(page, pid)
    cellule(page, 1, 2, "t0").click(button="right")
    page.locator(MENU).get_by_role("menuitem", name="Dupliquer").first.click()
    save(page, pid)
    assert len([e for e in project(page, pid)["slides"][0]["elements"] if e["kind"] == "table"]) == 2
    copie = tableau(page, pid, 1)
    assert copie["content"]["sort"]["auto"]["direction"] == "asc" and colonne(page, pid, 1, 1) == ["B", "C", "A"]   # ordre et tri recopiés
    cellule(page, 1, 2, copie["elementId"]).click(); page.keyboard.type("9"); page.keyboard.press("Enter")   # la copie (au-dessus) se re-trie…
    save(page, pid)
    assert colonne(page, pid, 1, 1) == ["C", "A", "B"] and colonne(page, pid, 1, 0) == ["B", "C", "A"]   # …l'original reste intact
