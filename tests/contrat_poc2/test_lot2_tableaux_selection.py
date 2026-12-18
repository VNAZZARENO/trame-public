"""Opérations et interface du lot tableaux/sélection, sans données réelles ni presse-papiers Windows."""
import copy
import math
import json
import os
from pathlib import Path

import pytest

from conftest import fixture
from test_textes_riches import editer, element, projet, projet_texte, selectionner, valide


def choose(page, eid):
    page.evaluate("id => __ws.selectElement(id)", eid)


def menu_command(page, eid, label, cell=None):
    target = page.locator(f'.dm-workspace-slide [data-dm-element-id="{eid}"]')
    if cell:
        target = target.locator(cell)
    target.click(button="right")
    page.get_by_role("menuitem", name=label, exact=True).click()


def cycle(page, before, after):
    page.keyboard.press("Control+z")
    assert projet(page) == before
    page.keyboard.press("Control+y")
    assert projet(page) == after
    valide(page)


def shapes(locked=False):
    p = projet_texte("alpha beta")
    p["slides"][0]["elements"] = p["slides"][0]["elements"][-1:]
    proto = next(e for s in p["slides"] for e in s["elements"] if e["kind"] == "shape")
    for i, (x, y, w) in enumerate([(0.05, 0.1, 0.12), (0.38, 0.3, 0.18), (0.8, 0.5, 0.1)]):
        e = copy.deepcopy(proto)
        e.update(elementId=f"shape-{i}", name=f"Objet {i}", locked=locked and i == 1)
        e["layout"] = dict(x=x, y=y, width=w, height=0.12, rotation=0)
        p["slides"][0]["elements"].append(e)
    return p


@pytest.mark.parametrize("rows,cols,valid", [(1, 1, True), (50, 20, True), (0, 3, False), (51, 3, False),
    (3, 21, False), (1.5, 3, False), (3, 0, False)])
def test_dimensions_creation(workspace, rows, cols, valid):
    page = workspace(fixture("poc2_complet.json"))
    result = page.evaluate("a => {const r=DeckMaker.workspace.tableStructure.create(...a); if(r.ok){const p=__ws.getProject(); p.slides[0].elements.push(r.element); r.validation=DeckMaker.utils.validateProject(p);} return r;}", [rows, cols])
    assert result["ok"] is valid
    if valid:
        assert result["validation"] == {"ok": True, "errors": []}
        assert len(result["element"]["content"]["rows"]) == rows
        assert len(result["element"]["content"]["columns"]) == cols


def test_structure_positions_fusions_styles_et_absence_de_mutation(workspace):
    page = workspace(fixture("poc2_complet.json"))
    result = page.evaluate("""() => {
      const U=DeckMaker.utils, T=DeckMaker.workspace.tableStructure, p=__ws.getProject();
      const e=p.slides[0].elements.find(e=>e.kind==='table');
      e.layout.x=.05; e.layout.y=.05; // P5-09: room for growth; edge refusal has its own tests.
      const snapshot=JSON.stringify(e), out=[];
      for(const axis of ['row','column']) {
        const list=axis==='row'?e.content.rows:e.content.columns;
        for(let i=0;i<=list.length;i++) {
          const r=T.insert(e,axis,i), d=U.clone(p);
          d.slides[0].elements[d.slides[0].elements.indexOf(d.slides[0].elements.find(x=>x.elementId===e.elementId))]=r.element;
          out.push({axis,i,ok:r.ok,validation:U.validateProject(d),same:JSON.stringify(e)===snapshot,
            guard:DeckMaker.workspace.ops07.linkedDataPreserved(e,r.element)});
        }
      } return out;
    }""")
    assert len(result) >= 8
    for r in result:
        assert r["ok"] and r["same"] and r["guard"]["ok"]
        assert r["validation"]["ok"], r


def test_suppression_liee_refusee_et_confirmation(workspace):
    page = workspace(fixture("poc2_complet.json"))
    result = page.evaluate("""() => {
      const T=DeckMaker.workspace.tableStructure, e=__ws.getProject().slides[0].elements.find(e=>e.kind==='table');
      return {row:T.remove(e,'row',0,true), col:T.remove(e,'column',1,true), ask:T.remove(e,'row',1,false),
        allowed:T.remove(e,'row',1,true), one:T.remove(T.create(1,1).element,'row',0,true)};
    }""")
    assert not result["row"]["ok"] and "financière" in result["row"]["message"]
    assert not result["col"]["ok"]
    assert result["ask"]["needsConfirmation"]
    assert result["allowed"]["ok"]
    assert not result["one"]["ok"]


def test_insertion_dialogue_interface_et_historique(workspace):
    page = workspace(shapes(), serveur=True)
    before = projet(page)
    page.get_by_role("tab", name="Insertion", exact=True).click()
    page.locator('.dm-workspace-ribbon button[aria-label=Tableau]').click()
    page.get_by_role("menuitem", name="Insérer un tableau…", exact=True).click()   # TASK 13 : la grille 7 × 7 s'ouvre d'abord
    page.get_by_label("Nombre de lignes", exact=True).fill("5")
    page.get_by_label("Nombre de colonnes", exact=True).fill("4")
    page.get_by_role("button", name="Insérer", exact=True).click()
    tab = projet(page)["slides"][0]["elements"][-1]
    assert len(tab["content"]["rows"]) == 5 and len(tab["content"]["columns"]) == 4
    cycle(page, before, projet(page))
    page.keyboard.press("Control+s")
    page.wait_for_function("() => __envois.length===1")
    p2 = workspace(page.evaluate("() => __envois[0]"))
    assert element(p2, tab["elementId"])["bindings"] == tab["bindings"]
    valide(p2)


def test_ligne_reference_menu_protection_et_undo(workspace):
    page = workspace(fixture("poc2_complet.json"))
    choose(page, "el-p2-tab")
    before = projet(page)
    menu_command(page, "el-p2-tab", "Insérer une ligne en dessous", '[data-dm-row="r1"][data-dm-col="c2"]')
    after = projet(page)
    old = element_from(before, "el-p2-tab")
    new = element(page, "el-p2-tab")
    assert len(new["content"]["rows"]) == len(old["content"]["rows"]) + 1
    assert new["bindings"] == old["bindings"]
    cycle(page, before, after)
    before = projet(page)
    page.locator('.dm-workspace-slide [data-dm-element-id="el-p2-tab"] [data-dm-row="r1"][data-dm-col="c2"]').click(button="right")
    action = page.get_by_role("menuitem", name="Supprimer la ligne", exact=True)
    assert action.is_disabled()
    assert "liaison financière" in action.get_attribute("title")
    page.keyboard.press("Escape")
    assert projet(page) == before


def test_ctrl_clic_ctrl_a_contexte_et_objets_verrouilles(workspace):
    page = workspace(shapes(locked=True))
    node = lambda eid: page.locator(f'.dm-workspace-slide [data-dm-element-id="{eid}"]')
    node("shape-0").click()
    node("shape-1").click(modifiers=["Control"])
    assert set(page.evaluate("() => __ws.getSelection().elementIds")) == {"shape-0", "shape-1"}
    assert page.locator('.dm-workspace-slide .dm-workspace-el--selected').count() == 2
    before = projet(page)
    page.keyboard.press("ArrowRight")
    assert projet(page) == before
    page.keyboard.press("Control+a")
    assert len(page.evaluate("() => __ws.getSelection().elementIds")) == 4
    page.keyboard.press("Escape")
    assert page.evaluate("() => __ws.getSelection().elementIds") == []
    editer(page, "el-t")
    page.keyboard.press("Control+a")
    assert page.evaluate("() => __ws.getSelection().elementIds") == ["el-t"]
    page.keyboard.press("Escape")


def test_volet_objet_recouvert_et_ordre(workspace):
    p = shapes()
    p["slides"][0]["elements"][-1]["layout"] = copy.deepcopy(p["slides"][0]["elements"][-2]["layout"])
    page = workspace(p)
    page.get_by_role("button", name="Volet de sélection", exact=True).click()
    pane = page.get_by_role("complementary", name="Volet de sélection", exact=True)
    assert pane.locator('[data-selection-id]').first.get_attribute("data-selection-id") == "shape-2"
    pane.locator('[data-selection-id="shape-1"]').click()
    assert page.evaluate("() => __ws.getSelection().elementId") == "shape-1"
    pane.locator('[data-selection-id="shape-0"]').click(modifiers=["Control"])
    assert set(page.evaluate("() => __ws.getSelection().elementIds")) == {"shape-1", "shape-0"}


@pytest.mark.parametrize("zoom", [0.5, 1.5])
def test_distribution_rotation_et_deplacement_groupe(workspace, zoom):
    page = workspace(shapes())
    page.evaluate("() => __ws.selectElements(['shape-0','shape-1','shape-2'])")
    # Le menu contextuel conserve la sélection multiple.
    before = projet(page)
    menu_command(page, "shape-1", "Distribuer horizontalement")
    after = projet(page)
    els = [element(page, f"shape-{i}")["layout"] for i in range(3)]
    assert math.isclose(els[1]["x"] - els[0]["x"] - els[0]["width"], els[2]["x"] - els[1]["x"] - els[1]["width"], abs_tol=1e-7)
    cycle(page, before, after)
    menu_command(page, "shape-1", "Pivoter de 90° à droite")
    assert all(element(page, f"shape-{i}")["layout"]["rotation"] == 90 for i in range(3))
    # Le glisser utilise la dimension réellement affichée de la slide.
    page.evaluate("z => {const slide=document.querySelector('.dm-workspace-slide'); slide.style.width=(960*z)+'px'; slide.style.height=(540*z)+'px';}", zoom)
    n = page.locator('.dm-workspace-slide [data-dm-element-id="shape-1"]')
    box = n.bounding_box()
    before = projet(page)
    page.mouse.move(box["x"] + box["width"]/2, box["y"] + box["height"]/2)
    page.mouse.down()
    page.mouse.move(box["x"] + box["width"]/2 + 20, box["y"] + box["height"]/2 + 10, steps=4)
    page.mouse.up()
    deltas = [element(page, f"shape-{i}")["layout"]["x"] - element_from(before, f"shape-{i}")["layout"]["x"] for i in range(3)]
    assert all(math.isclose(x, 20/(960*zoom), abs_tol=1e-6) for x in deltas), deltas
    cycle(page, before, projet(page))


def element_from(p, eid):
    return next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == eid)


def test_recherche_remplacement_multistyle_et_cellule_liee(workspace):
    p = projet_texte("alpha beta alpha")
    e = p["slides"][0]["elements"][-1]
    e["content"]["paragraphs"][0]["runs"] = [{"text": "alpha ", "style": {"bold": True}}, {"text": "beta alpha", "style": {"italic": True}}]
    tab = next(e for e in p["slides"][0]["elements"] if e["kind"] == "table")
    tab["content"]["rows"][0]["cells"]["c2"]["value"] = "alpha"
    page = workspace(p, serveur=True)
    page.keyboard.press("Control+h")
    page.get_by_label("Rechercher dans les slides", exact=True).fill("ha be")
    page.get_by_label("Remplacer par", exact=True).fill("XYZ")
    before = projet(page)
    page.get_by_role("button", name="Remplacer tout", exact=True).click()
    assert element(page, "el-t")["content"]["text"] == "alpXYZta alpha"
    assert element(page, "el-t")["content"]["paragraphs"][0]["runs"] == [{"text": "alpXYZ", "style": {"bold": True}}, {"text": "ta alpha", "style": {"italic": True}}]
    # Historique depuis le bouton du panneau (les champs gardent Ctrl+Z natif).
    cycle(page, before, projet(page))
    page.get_by_label("Rechercher dans les slides", exact=True).fill("alpha")
    page.get_by_label("Remplacer par", exact=True).fill("OMEGA")
    page.get_by_role("button", name="Remplacer tout", exact=True).click()
    assert element(page, "el-p2-tab")["content"]["rows"][0]["cells"]["c2"]["value"] == "alpha"
    assert element(page, "el-p2-tab")["bindings"] == tab["bindings"]
    assert "protégé" in page.get_by_role("complementary", name="Rechercher et remplacer").inner_text()
    page.keyboard.press("Control+s")
    page.wait_for_function("() => __envois.length === 1")
    page2 = workspace(page.evaluate("() => __envois[0]"))
    assert element(page2, "el-t") == element(page, "el-t")
    valide(page2)


def test_suppression_interface_confirmer_annuler_et_liaison(workspace):
    page = workspace(fixture("poc2_complet.json"))
    choose(page, "el-p2-tab")
    before = projet(page)
    cell = '[data-dm-row="r2"][data-dm-col="c2"]'
    menu_command(page, "el-p2-tab", "Supprimer la ligne", cell)
    page.get_by_role("dialog").get_by_role("button", name="Annuler", exact=True).click()
    assert projet(page) == before
    menu_command(page, "el-p2-tab", "Supprimer la ligne", cell)
    page.get_by_role("button", name="Supprimer les valeurs", exact=True).click()
    after = projet(page)
    assert [r["rowKey"] for r in element(page, "el-p2-tab")["content"]["rows"]] == ["r1", "r3"]
    cycle(page, before, after)


def test_reference_cellule_active_et_clic_droit(workspace):
    # Lot « tableaux comme Excel » : la référence est la cellule active sélectionnée sur la slide (l'ancienne grille du
    # panneau Personnaliser a disparu) ; un clic droit HORS de la sélection la déplace d'abord, comme Excel.
    p = fixture("poc2_complet.json")
    next(e for e in p["slides"][0]["elements"] if e["kind"] == "table")["layout"]["width"] = .25  # space for two P5-09 insertions
    page = workspace(p)
    tab = page.locator('.dm-workspace-slide [data-dm-element-id="el-p2-tab"]')
    tab.locator('td[data-dm-row="r3"][data-dm-col="c3"]').click()
    tab.locator('td[data-dm-row="r2"][data-dm-col="c2"]').click(modifiers=["Shift"])   # plage B3:C4, cellule active C4
    menu_command(page, "el-p2-tab", "Insérer une colonne à droite", '[data-dm-row="r2"][data-dm-col="c2"]')
    cols = [c["columnKey"] for c in element(page, "el-p2-tab")["content"]["columns"]]
    assert cols == ["c1", "c2", "c3", "c4"]  # clic droit DANS la plage : référence = cellule active (c3)
    menu_command(page, "el-p2-tab", "Insérer une colonne à droite", '[data-dm-row="r1"][data-dm-col="c1"]')
    cols = [c["columnKey"] for c in element(page, "el-p2-tab")["content"]["columns"]]
    assert cols == ["c1", "c5", "c2", "c3", "c4"]  # clic droit HORS de la plage : la sélection passe sur c1
    valide(page)


def test_poignee_rotation_reelle_et_annulation_glisser(workspace):
    page = workspace(shapes())
    choose(page, "shape-1")
    n = page.locator('.dm-workspace-slide [data-dm-element-id="shape-1"]')
    b = n.bounding_box()
    h = n.locator('.dm-workspace-handle--rotate').bounding_box()
    before = projet(page)
    page.mouse.move(h["x"] + h["width"]/2, h["y"] + h["height"]/2)
    page.mouse.down()
    page.mouse.move(b["x"] + b["width"] + 30, b["y"] + b["height"]/2, steps=8)
    page.mouse.up()
    angle = element(page, "shape-1")["layout"]["rotation"]
    assert 70 < angle < 110
    cycle(page, before, projet(page))
    n = page.locator('.dm-workspace-slide [data-dm-element-id="shape-1"]')
    b = n.bounding_box()
    before = projet(page)
    page.mouse.move(b["x"] + b["width"]/2, b["y"] + b["height"]/2)
    page.mouse.down()
    page.mouse.move(b["x"] + b["width"]/2 + 40, b["y"] + b["height"]/2 + 20, steps=4)
    page.keyboard.press("Escape")
    page.mouse.up()
    assert projet(page) == before


@pytest.mark.parametrize("where", ["left", "center", "right", "top", "middle", "bottom"])
def test_alignements_et_superposition_sans_changer_donnees(workspace, where):
    page = workspace(shapes())
    result = page.evaluate("""where => {
      const A=DeckMaker.workspace.arrangeOps, p=__ws.getProject(), els=p.slides[0].elements.filter(e=>e.kind==='shape');
      const r=A.align(els,where), order=A.reorder(els,['shape-0','shape-2'],'front');
      return {before:els, after:r.elements, order:order.elements.map(e=>e.elementId), single:A.align([els[0]],where).elements[0]};
    }""", where)
    horiz = where in ("left", "center", "right")
    pos, size = ("x", "width") if horiz else ("y", "height")
    layouts = [e["layout"] for e in result["after"]]
    values = [l[pos] + (0 if where in ("left", "top") else l[size] if where in ("right", "bottom") else l[size]/2) for l in layouts]
    assert max(values) - min(values) < 1e-7
    assert result["order"] == ["shape-1", "shape-0", "shape-2"]
    for old, new in zip(result["before"], result["after"]):
        assert old["content"] == new["content"] and old["style"] == new["style"] and old["elementId"] == new["elementId"]


def test_recherche_sans_match_ne_modifie_aucun_texte_et_casse_litterale(workspace):
    p = projet_texte("ALPHA alpha .*(")
    p["slides"][0]["elements"][-1]["content"]["paragraphs"][0]["runs"] = [{"text": "ALPHA ", "style": {}}, {"text": "alpha .*(", "style": {}}]
    page = workspace(p)
    result = page.evaluate("""() => {
      const S=DeckMaker.workspace.slideSearch, p=__ws.getProject();
      return {same:JSON.stringify(S.replace(p,'introuvable-938172','x').project)===JSON.stringify(p),
        sensitive:S.find(p,'ALPHA',{caseSensitive:true}).filter(h=>h.elementId==='el-t').length,
        insensitive:S.find(p,'ALPHA').filter(h=>h.elementId==='el-t').length, literal:S.find(p,'.*(').length};
    }""")
    assert result == {"same": True, "sensitive": 1, "insensitive": 2, "literal": 1}


def test_operations_successives_copies_projets_reels(workspace):
    dossier = os.environ.get("TRAME_PROJETS_REELS")
    if not dossier:
        pytest.skip("TRAME_PROJETS_REELS doit désigner un dossier de copies en lecture seule")
    page = workspace(fixture("poc2_complet.json"))
    count = 0
    for path in Path(dossier).glob("*.json"):
        p = json.loads(path.read_text(encoding="utf-8"))
        r = page.evaluate("""raw => {
          const U=DeckMaker.utils, T=DeckMaker.workspace.tableStructure, p=U.migrateProject(raw).value;
          const original=JSON.stringify(p); let n=0;
          for(const slide of p.slides) for(const el of slide.elements) if(el.kind==='table') {
            let next=U.clone(el);
            for(const axis of ['row','column']) {
              const list=axis==='row'?next.content.rows:next.content.columns;
              const i=Math.floor(list.length/2), inserted=T.insert(next,axis,i);
              if(!inserted.ok) throw Error(inserted.message);
              const valid=U.validateProject({...p,slides:p.slides.map(s=>({...s,elements:s.elements.map(e=>e.elementId===el.elementId?inserted.element:e)}))});
              if(!valid.ok) throw Error(valid.errors.join(';'));
              const removed=T.remove(inserted.element,axis,i,false);
              if(!removed.ok) throw Error(removed.message);
              next=removed.element;
            }
            if(JSON.stringify(next)!==JSON.stringify(el)) throw Error('Aller-retour différent : '+el.elementId);
            n++;
          }
          return {count:n,unchanged:JSON.stringify(p)===original};
        }""", p)
        assert r["unchanged"]
        count += r["count"]
    assert count >= 13
