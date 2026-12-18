"""Parcours complet sur le vrai serveur, données synthétiques et DataLoader fictif."""
import copy

from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import CREER, elements_de_test


def test_lot2_enregistrement_rechargement_et_donnees(navigateur, trame, tmp_path):
    context = navigateur.new_context(viewport={"width": 1600, "height": 1000})
    context.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = context.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(trame + "/donnees")
    page.wait_for_function("() => window.DeckMaker && DeckMaker.utils")
    elements = elements_de_test()
    # Trois formes indépendantes des tableaux/graphiques pour des clics et un alignement réels.
    extra = page.evaluate("""() => {
      const U=DeckMaker.utils, out=[];
      const text=U.createElement('text'); text.elementId='lot2-texte'; text.content={text:'alpha beta',paragraphs:U.text.fromPlainText('alpha beta')};
      text.layout={x:.45,y:.48,width:.3,height:.1,rotation:0}; out.push(text);
      for(let i=0;i<3;i++){const e=U.createElement('shape');e.elementId='lot2-forme-'+i; e.name='Forme '+i;
        e.layout={x:.5+i*.15,y:.66+i*.09,width:.1,height:.08,rotation:0};out.push(e);}return out;
    }""")
    pid = page.evaluate(CREER, elements + extra)
    page.goto(f"{trame}/projets/{pid}")
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id="lot2-texte"]')
    node = lambda eid: page.locator(f'.dm-workspace-slide [data-dm-element-id="{eid}"]')
    def command(eid, label, cell=None):
        target = node(eid).locator(cell) if cell else node(eid)
        target.click(button="right")
        item = page.get_by_role("menuitem", name=label, exact=True)
        for categorie in ("Lignes et colonnes", "Organiser", "Sélection et outils"):   # P10-20 : commandes rangées en sous-menus
            if item.count():
                break
            if page.get_by_role("menuitem", name=categorie, exact=True).count():
                page.get_by_role("menuitem", name=categorie, exact=True).hover()
        item.click()

    node("lot2-texte").click()
    page.keyboard.press("F2")
    page.keyboard.press("Control+End")
    page.keyboard.type(" gamma")
    page.keyboard.press("Escape")
    cell = node("el-tab").locator('[data-dm-row="r2"][data-dm-col="c1"]')
    cell.dblclick()
    page.keyboard.press("Control+a")
    page.keyboard.type("ZZ Texte")
    page.keyboard.press("Escape")
    command("el-tab", "Insérer une ligne en dessous", '[data-dm-row="r2"][data-dm-col="c1"]')
    command("el-tab", "Insérer une colonne à droite", '[data-dm-row="r2"][data-dm-col="c3"]')
    node("el-pie").click()
    page.keyboard.press("F2")
    dlg = page.locator('.dm-cde')
    dlg.locator('input[aria-label="Valeur de la part 2"]').fill("36")
    dlg.get_by_role("button", name="Appliquer", exact=True).click()
    node("lot2-forme-0").click()
    node("lot2-forme-1").click(modifiers=["Control"])
    node("lot2-forme-2").click(modifiers=["Control"])
    command("lot2-forme-1", "Distribuer horizontalement")
    command("lot2-forme-1", "Pivoter de 90° à droite")
    # Commande d'alignement existante, maintenant raccordée à toute la sélection.
    page.get_by_role("tab", name="Accueil", exact=True).click()
    organise = page.locator('.dm-workspace-ribbon button[aria-label="Organiser"]')
    if organise.count():
        organise.click()
        page.get_by_role("menuitem", name="Aligner en haut (sélection)", exact=True).click()
    else:
        page.get_by_role("tab", name="Disposition", exact=True).click()
        page.locator('.dm-workspace-ribbon button[aria-label="Aligner en haut"]').click()
    page.keyboard.press("Control+h")
    page.get_by_label("Rechercher dans les slides", exact=True).fill("gamma")
    page.get_by_label("Remplacer par", exact=True).fill("delta")
    page.get_by_role("button", name="Remplacer tout", exact=True).click()
    page.get_by_role("button", name="Fermer la recherche", exact=True).click()
    command("lot2-forme-1", "Volet de sélection")
    page.screenshot(path=str(tmp_path / "lot2-serveur.png"))
    page.get_by_role("button", name="Fermer le volet de sélection", exact=True).click()
    with page.expect_response(lambda r: r.request.method == "PUT" and f"api/projets/{pid}" in r.url) as response:
        page.keyboard.press("Control+s")
    assert response.value.ok
    saved = page.evaluate("async pid => (await fetch('api/projets/' + pid)).json()", pid)
    assert page.evaluate("p => DeckMaker.utils.validateProject(p).ok", saved)
    byid = {e["elementId"]: e for s in saved["slides"] for e in s["elements"]}
    assert byid["lot2-texte"]["content"]["text"] == "alpha beta delta"
    table = byid["el-tab"]
    assert len(table["content"]["rows"]) == 4 and len(table["content"]["columns"]) == 4
    assert table["content"]["rows"][1]["cells"]["c1"]["value"] == "ZZ Texte"
    assert table["content"]["rows"][0]["cells"]["c2"] == elements[0]["content"]["rows"][0]["cells"]["c2"]
    assert table["bindings"] == elements[0]["bindings"]
    assert byid["el-pie"]["content"]["slices"][1]["value"] == 36
    assert len({byid[f"lot2-forme-{i}"]["layout"]["y"] for i in range(3)}) == 1
    assert all(byid[f"lot2-forme-{i}"]["layout"]["rotation"] == 90 for i in range(3))
    before_reload = copy.deepcopy(saved)
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id="lot2-texte"]')
    reloaded = page.evaluate("async pid => (await fetch('api/projets/' + pid)).json()", pid)
    assert reloaded == before_reload
    assert "alpha beta delta" in node("lot2-texte").inner_text()
    assert not errors
    context.close()
