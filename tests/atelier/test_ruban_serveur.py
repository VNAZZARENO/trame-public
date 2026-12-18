"""Ruban sur la page serveur, données synthétiques et dossier temporaire."""
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import CREER, elements_de_test


def test_ruban_edition_enregistrement_rechargement(navigateur, trame, tmp_path):
    contexte = navigateur.new_context(viewport={"width": 1440, "height": 900})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(trame + "/donnees")
    page.wait_for_function("() => window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER, elements_de_test())
    # CREER renvoie le projectId (aucune donnée réelle).
    page.goto(f"{trame}/projets/{pid}")
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id=el-tab]')
    # lot « tableaux comme Excel » : un clic sélectionne une cellule ; Alt + clic vise le tableau entier (TASK 12)
    page.locator('.dm-workspace-slide [data-dm-element-id=el-tab] td').first.click()
    page.locator('.dm-workspace-slide [data-dm-element-id=el-tab] td').first.click(modifiers=["Alt"])
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator('.dm-workspace-ribbon button[aria-label="Thèmes"]').click()
    page.locator(".dm-themegallery [data-dm-tg-base][title='Ardoise']").click()   # P10-21 : le bouton Thèmes ouvre la galerie ; thème de base = puce
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator('.dm-workspace-ribbon button[aria-label="Modifier la casse"]').click()
    page.get_by_role("menuitem", name="MAJUSCULES", exact=True).click()
    page.screenshot(path=str(tmp_path / "ruban-page-serveur.png"))
    with page.expect_response(lambda r: r.request.method == "PUT" and f"api/projets/{pid}" in r.url) as response:
        page.keyboard.press("Control+s")
    assert response.value.ok
    sauve = page.evaluate("async pid => (await fetch('api/projets/' + pid)).json()", pid)
    tableau = next(e for e in sauve["slides"][0]["elements"] if e["elementId"] == "el-tab")
    assert tableau["style"]["zebra"] is False and tableau["style"]["bodyBackground"] == "#344054"
    assert tableau["content"]["columns"][0]["header"] == "Fonds" and tableau["content"]["rows"][0]["cells"]["c1"]["value"] == "FONDS"
    assert tableau["bindings"] == elements_de_test()[0]["bindings"]
    assert tableau["content"]["rows"][1]["cells"]["c2"]["value"] == 4.2
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id=el-tab]')
    assert "ZZ ACTIONS" in page.locator('.dm-workspace-slide [data-dm-element-id=el-tab]').inner_text()
    assert not erreurs
    contexte.close()
