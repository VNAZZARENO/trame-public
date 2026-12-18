"""Raccords du ruban et du lot 2, sur le code combiné uniquement."""
import pytest
from conftest import fixture
from test_lot2_tableaux_selection import shapes, cycle
from test_textes_riches import element, projet, valide


def tab(page, label):
    page.locator('.dm-workspace-ribbon').get_by_role("tab", name=label, exact=True).click()


def button(page, label):
    return page.locator('.dm-workspace-ribbon').get_by_role("button", name=label, exact=True)


def test_commandes_lot2_visibles_dans_ruban(workspace):
    page = workspace(shapes())
    assert page.locator('.dm-workspace-lot2-tools').count() == 0
    button(page, "Sélectionner tout").click()
    assert len(page.evaluate("() => __ws.getSelection().elementIds")) == 4
    button(page, "Volet de sélection").click()
    page.get_by_role("complementary", name="Volet de sélection", exact=True).get_by_role("button", name="Fermer le volet de sélection").click()
    button(page, "Rechercher").click()
    page.get_by_label("Rechercher dans les slides", exact=True).fill("alpha")
    assert "résultat" in page.get_by_role("complementary", name="Rechercher et remplacer").inner_text()
    page.get_by_role("button", name="Fermer la recherche", exact=True).click()


def test_structure_par_ruban_reference_cellule_et_historique(workspace):
    page = workspace(fixture("poc2_complet.json"))
    page.locator('.dm-workspace-slide [data-dm-element-id="el-p2-tab"] [data-dm-row="r1"][data-dm-col="c2"]').click()
    tab(page, "Disposition")
    assert button(page, "Supprimer la ligne").is_disabled()
    assert "financière" in button(page, "Supprimer la ligne").get_attribute("title")
    before = projet(page)
    button(page, "Insérer une ligne en dessous").click()
    after = projet(page)
    assert [r["rowKey"] for r in element(page, "el-p2-tab")["content"]["rows"]] == ["r1", "r4", "r2", "r3"]
    assert element(page, "el-p2-tab")["bindings"] == next(e for e in before["slides"][0]["elements"] if e["kind"] == "table")["bindings"]
    cycle(page, before, after)


def test_distribution_rotation_ruban_et_verrouillage(workspace):
    page = workspace(shapes())
    page.evaluate("() => __ws.selectElements(['shape-0','shape-1'])")
    tab(page, "Format de la forme")
    assert button(page, "Distribuer horizontalement").is_disabled()
    page.evaluate("() => __ws.selectElements(['shape-0','shape-1','shape-2'])")
    before = projet(page)
    button(page, "Distribuer horizontalement").click()
    assert projet(page) != before
    cycle(page, before, projet(page))
    before = projet(page)
    button(page, "Pivoter de 90° à droite").click()
    assert all(element(page, f"shape-{i}")["layout"]["rotation"] == 90 for i in range(3))
    cycle(page, before, projet(page))
    page2 = workspace(shapes(locked=True))
    page2.evaluate("() => __ws.selectElements(['shape-1','shape-0'])")
    tab(page2, "Format de la forme")
    for label in ["Aligner en haut", "Premier plan", "Pivoter de 90° à droite"]:
        assert button(page2, label).is_disabled()
        assert "verrouillé" in button(page2, label).get_attribute("title")


def test_insertion_table_registre(workspace):
    page = workspace(shapes())
    tab(page, "Insertion")
    before = projet(page)
    button(page, "Tableau").click()
    page.get_by_role("menuitem", name="Insérer un tableau…", exact=True).click()   # TASK 13 : la grille 7 × 7 s'ouvre d'abord
    page.get_by_label("Nombre de lignes", exact=True).fill("2")
    page.get_by_label("Nombre de colonnes", exact=True).fill("7")
    page.get_by_role("button", name="Insérer", exact=True).click()
    t = projet(page)["slides"][0]["elements"][-1]
    assert len(t["content"]["rows"]) == 2 and len(t["content"]["columns"]) == 7
    cycle(page, before, projet(page))
    valide(page)


def test_etat_ruban_actualise_apres_cellule_selectionnee(workspace):
    # Lot « tableaux comme Excel » : la cellule de référence est choisie sur la slide (plus dans le panneau).
    page = workspace(fixture("poc2_complet.json"))
    page.evaluate("() => __ws.selectElement('el-p2-tab')")
    tab(page, "Disposition")
    assert button(page, "Supprimer la ligne").is_disabled()   # sans cellule : ligne 1, qui porte une liaison reliée
    cellules = page.locator('.dm-workspace-slide [data-dm-element-id="el-p2-tab"]')
    cellules.locator('td[data-dm-row="r3"][data-dm-col="c3"]').click()
    assert button(page, "Supprimer la ligne").is_enabled()
    cellules.locator('td[data-dm-row="r1"][data-dm-col="c2"]').click()
    assert button(page, "Supprimer la ligne").is_disabled()


def test_pinceau_toutes_paires_preserve_identifiants_donnees_et_contrat(workspace):
    page = workspace(fixture("poc2_complet.json"))
    result = page.evaluate("""() => {
      const U=DeckMaker.utils, F=DeckMaker.workspace.formatOps, p=__ws.getProject(), original=JSON.stringify(p), pairs=[];
      const els=p.slides.flatMap(s=>s.elements);
      for(const source of els) for(const target of els) {
        const r=F.applyFormat(target,F.extractFormat(source).format);
        if(!r.ok) continue;
        let changed=target;
        for(const change of r.changes) {const a=U.applyElementChange(changed,change.path,change.value);if(!a.ok)throw Error(a.error.message);changed=a.value;}
        const next=U.clone(p), loc=U.findElement(next,target.elementId);loc.slide.elements[loc.elementIndex]=changed;
        const validation=U.validateProject(next);
        pairs.push({source:source.elementId,target:target.elementId,valid:validation.ok,errors:validation.errors,
          identity:changed.elementId===target.elementId&&JSON.stringify(changed.bindings)===JSON.stringify(target.bindings)&&JSON.stringify(changed.layout)===JSON.stringify(target.layout),
          data:target.kind==='text'?changed.content.text===target.content.text:JSON.stringify(changed.content)===JSON.stringify(target.content)});
      }return {pairs,unchanged:original===JSON.stringify(p)};
    }""")
    assert result["unchanged"]
    assert len(result["pairs"]) >= 40
    for pair in result["pairs"]:
        assert pair["valid"] and pair["identity"] and pair["data"], pair


@pytest.mark.parametrize("width", [1366, 1440, 1920])
def test_ruban_combine_sans_defilement_avec_barre_laterale(workspace, width):
    page = workspace(fixture("poc2_complet.json"), largeur=width)
    # La vraie application réserve 64 px à la barre latérale, absente du banc.
    page.evaluate("() => {document.getElementById('racine').style.marginLeft='64px'; document.getElementById('racine').style.width='calc(100% - 64px)'; __ws.selectElement('el-p2-tab');}")
    for label in ["Accueil", "Disposition"]:
        tab(page, label)
        sizes = page.locator('.dm-workspace-ribbon__body').evaluate("n => [n.clientWidth,n.scrollWidth]")
        assert sizes[1] <= sizes[0] + 1, (width, label, sizes)


def test_poignee_rotation_clavier_conserve_focus_et_position(workspace):
    page = workspace(shapes())
    page.evaluate("() => __ws.selectElement('shape-0')")
    before = element(page, 'shape-0')
    handle = page.locator('.dm-workspace-slide [data-dm-element-id="shape-0"] .dm-workspace-handle--rotate')
    handle.focus()
    page.keyboard.press('ArrowRight')
    page.keyboard.press('ArrowRight')
    page.keyboard.press('Shift+ArrowRight')
    after = element(page, 'shape-0')
    assert after['layout']['rotation'] == 17
    assert {k: v for k, v in after['layout'].items() if k != 'rotation'} == {k: v for k, v in before['layout'].items() if k != 'rotation'}
    assert handle.evaluate('n => n === document.activeElement')
    page.keyboard.press('Control+z')
    assert element(page, 'shape-0')['layout']['rotation'] == 2
    page.keyboard.press('Control+y')
    assert element(page, 'shape-0')['layout']['rotation'] == 17
    valide(page)
