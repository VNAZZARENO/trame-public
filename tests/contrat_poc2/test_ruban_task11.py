"""Ruban réel : commandes, historique, styles et liaisons (presse-papiers synthétique)."""
import pytest

from conftest import fixture
from test_textes_riches import bouton, editer, element, paras, projet, projet_texte, selectionner, valide


def choisir(page, eid):
    page.evaluate("id => __ws.selectElement(id)", eid)


def onglet(page, name):
    page.get_by_role("tab", name=name, exact=True).click()


def menu(page, name):
    page.get_by_role("menuitem", name=name, exact=True).click()


def historique(page, avant, apres):
    page.keyboard.press("Control+z")
    assert projet(page) == avant
    page.keyboard.press("Control+y")
    assert projet(page) == apres
    valide(page)


def coller(page, text, html="", special=False):
    page.evaluate("""a => {
      const dt = new DataTransfer(); dt.setData('text/plain', a[0]); dt.setData('text/html', a[1]);
      document.querySelector('.dm-workspace-slide').dispatchEvent(new ClipboardEvent('paste',
        {clipboardData: dt, bubbles: true, cancelable: true}));
    }""", [text, html])


@pytest.mark.parametrize("mode,attendu", [("minuscules", "été bonjour"), ("MAJUSCULES", "ÉTÉ BONJOUR"),
    ("Majuscule En Début De Mot", "Été Bonjour"), ("iNVERSER lA cASSE", "été bONJOUR"),
    ("Majuscule en début de phrase.", "Été bonjour")])
def test_casse_zone_historique(workspace, mode, attendu):
    p = projet_texte("ÉTÉ Bonjour")
    p["slides"][0]["elements"][-1]["content"]["paragraphs"][0]["list"] = {"type": "bullet"}
    page = workspace(p)
    choisir(page, "el-t")
    avant = projet(page)
    bouton(page, "Modifier la casse")
    menu(page, mode)
    assert element(page, "el-t")["content"]["text"] == attendu
    assert paras(page, "el-t")[0]["list"] == {"type": "bullet"}
    historique(page, avant, projet(page))


def test_casse_et_effacer_selection_sans_perdre_styles_voisins(workspace):
    page = workspace(projet_texte("alpha beta"))
    editer(page, "el-t")
    selectionner(page, 0, 5)
    bouton(page, "Gras")
    selectionner(page, 6, 4)
    bouton(page, "Italique")
    bouton(page, "Modifier la casse")
    menu(page, "MAJUSCULES")
    bouton(page, "Effacer la mise en forme")
    page.keyboard.press("Escape")
    assert paras(page, "el-t")[0]["runs"] == [{"text": "alpha", "style": {"bold": True}}, {"text": " BETA", "style": {}}]
    valide(page)


def test_pinceau_element_et_continu(workspace):
    page = workspace(projet_texte("cible", zone={"fontFamily": "Georgia", "fontSizePt": 12}))
    choisir(page, "el-p2-simple")
    avant = projet(page)
    bouton(page, "Reproduire la mise en forme")
    page.locator('.dm-workspace-slide [data-dm-element-id=el-t]').dispatch_event("pointerdown", {"button": 0})
    cible = element(page, "el-t")
    assert cible["style"]["fontSizePt"] == 24 and cible["style"]["bold"] is True
    assert cible["content"]["text"] == "cible" and cible["elementId"] == "el-t"
    assert page.locator('button[aria-label="Reproduire la mise en forme"]').get_attribute("aria-pressed") == "false"
    historique(page, avant, projet(page))
    page.locator('button[aria-label="Reproduire la mise en forme"]').dblclick()
    page.locator('.dm-workspace-slide [data-dm-element-id=el-t]').dispatch_event("pointerdown", {"button": 0})
    assert page.locator('button[aria-label="Reproduire la mise en forme"]').get_attribute("aria-pressed") == "true"
    page.keyboard.press("Escape")
    assert page.locator('button[aria-label="Reproduire la mise en forme"]').get_attribute("aria-pressed") == "false"


def test_police_remplacement_global_une_annulation(workspace):
    page = workspace(fixture("poc2_complet.json"))
    avant = projet(page)
    bouton(page, "Remplacer les polices")
    page.get_by_role("menuitem", name="Calibri (", exact=False).click()
    menu(page, "Remplacer « Calibri » par « Georgia »")
    apres = projet(page)
    assert "Calibri" not in str(apres)
    for s, t in zip(avant["slides"], apres["slides"]):
        for a, b in zip(s["elements"], t["elements"]):
            assert a["bindings"] == b["bindings"]
            if a["kind"] != "text":
                assert a["content"] == b["content"]
    historique(page, avant, apres)


def test_interligne_symbole_et_rechargement(workspace):
    page = workspace(projet_texte("alpha", "beta"), serveur=True)
    choisir(page, "el-t")
    bouton(page, "Interligne et espacement")
    menu(page, "1,5")
    assert all(p["lineSpacing"] == {"mode": "multiple", "value": 1.5} for p in paras(page, "el-t"))
    editer(page, "el-t")
    page.keyboard.press("Control+End")
    onglet(page, "Insertion")
    bouton(page, "Symbole")
    menu(page, "€")
    page.keyboard.press("Control+s")
    page.wait_for_function("() => __envois.length === 1")
    envoye = page.evaluate("() => __envois[0]")
    assert element(page, "el-t")["content"]["text"] == "alpha\nbeta€"
    page2 = workspace(envoye)
    assert projet(page2) == envoye
    valide(page2)


@pytest.mark.parametrize("eid,tab,label,path", [
    # P5-06 : onglet « Création de tableau » supprimé (lignes à bandes retirées)
    ("el-p2-combine", "Format", "Légende", "showLegend"),
])
def test_contextuels_undo(workspace, eid, tab, label, path):
    p = fixture("poc2_complet.json")
    # Identifiants pris dans la fixture, sans dépendre d'une copie du code du ruban.
    el = next((e for s in p["slides"] for e in s["elements"] if e["elementId"] == eid), None)
    assert el is not None
    page = workspace(p)
    choisir(page, eid)
    onglet(page, tab)
    avant = projet(page)
    bouton(page, label)
    assert element(page, eid)["style"][path] != el["style"][path]
    assert element(page, eid)["content"] == el["content"]
    assert element(page, eid)["bindings"] == el["bindings"]
    historique(page, avant, projet(page))


def test_registre_et_etats_sans_selection(workspace):
    page = workspace(projet_texte("alpha"))
    choisir(page, None)
    assert page.locator('button[aria-label="Gras"]').is_disabled()
    assert page.locator('button[aria-label="Gras"]').get_attribute("title")
    page.evaluate("""() => DeckMaker.workspace.ribbonCommands.register('find', {
      label:'Commande de test', state: api => ({disabled: !api.current(), reason:'Sélection requise'}),
      run: api => api.changeElement(api.current().elementId, 'name', 'commande exécutée')})""")
    onglet(page, "Insertion")
    onglet(page, "Accueil")
    assert page.locator('button[aria-label="Commande de test"]').is_disabled()
    choisir(page, "el-t")
    avant = projet(page)
    bouton(page, "Commande de test")
    assert element(page, "el-t")["name"] == "commande exécutée"
    historique(page, avant, projet(page))


def test_collage_options_table_sans_presse_papiers_windows(workspace):
    page = workspace(projet_texte("alpha"))
    choisir(page, "el-t")
    avant = projet(page)
    coller(page, "Fonds\tValeur\nZZ Exemple\t4,2")
    page.locator('.dm-workspace-toast__action').click()
    menu(page, "Tableau (une cellule par valeur)")
    inserted = projet(page)["slides"][0]["elements"][-1]
    assert inserted["kind"] == "table"
    # P5 : plus de ligne d'en-tête, chaque ligne du bloc devient une ligne du tableau
    assert [[c["value"] for c in r["cells"].values()] for r in inserted["content"]["rows"]] == [["Fonds", "Valeur"], ["ZZ Exemple", 4.2]]  # P5-12: nombre français reconnu
    historique(page, avant, projet(page))


def test_collage_special_interne_destination(workspace):
    page = workspace(projet_texte("alpha", zone={"fontFamily": "Georgia", "fontSizePt": 32}))
    choisir(page, "el-t")
    # Lecture système refusée volontairement : repli interne, aucun appel au presse-papiers Windows.
    page.evaluate("() => Object.defineProperty(navigator, 'clipboard', {value: undefined, configurable:true})")
    page.evaluate("() => document.execCommand = () => false")
    bouton(page, "Copier")
    avant = projet(page)
    bouton(page, "Options de collage")
    page.get_by_role("menuitem", name="Collage spécial…", exact=False).click()
    page.get_by_role("button", name="Utiliser la mise en forme de destination", exact=True).click()
    inserted = projet(page)["slides"][0]["elements"][-1]
    assert inserted["content"] == element(page, "el-t")["content"]
    assert inserted["style"]["fontFamily"] != "Georgia"
    historique(page, avant, projet(page))


@pytest.mark.parametrize("eid,tab,commande,path,value", [
    ("el-p2-img-fichier", "Format de l'image", "Remplir", "objectFit", "cover"),
    ("el-p2-forme", "Format de la forme", "Styles rapides", "fill", "#028282"),
])
def test_image_forme_et_limites(workspace, eid, tab, commande, path, value):
    page = workspace(fixture("poc2_complet.json"))
    choisir(page, eid)
    onglet(page, tab)
    avant = projet(page)
    bouton(page, commande)
    if commande == "Styles rapides":
        menu(page, "Sarcelle")
    else:
        crop = page.locator('button[aria-label=Rogner]')   # T05.24 : le rognage est entré au contrat (style.crop)
        assert crop.is_enabled() and "poc-2" not in crop.get_attribute("title")
    assert element(page, eid)["style"][path] == value
    historique(page, avant, projet(page))


def test_table_casse_et_effacement_conservent_liaisons_et_dimensions(workspace):
    page = workspace(fixture("poc2_complet.json"))
    choisir(page, "el-p2-tab")
    avant = element(page, "el-p2-tab")
    bouton(page, "Modifier la casse")
    menu(page, "MAJUSCULES")
    liees = {b["bindingId"] for b in avant["bindings"] if b["seriesId"]}
    apres = element(page, "el-p2-tab")
    assert apres["bindings"] == avant["bindings"]
    for row in avant["content"]["rows"]:
        for ck, cell in row["cells"].items():
            if cell["bindingId"] in liees:
                assert next(r for r in apres["content"]["rows"] if r["rowKey"] == row["rowKey"])["cells"][ck] == cell
    avant_effacer = projet(page)
    bouton(page, "Effacer la mise en forme")
    apres = element(page, "el-p2-tab")
    assert apres["content"] == element_from(avant_effacer, "el-p2-tab")["content"]
    assert apres["layout"] == avant["layout"]
    for rk, style in avant["style"].get("rowStyles", {}).items():
        if style.get("heightPt") is not None:
            assert apres["style"]["rowStyles"][rk]["heightPt"] == style["heightPt"]
    historique(page, avant_effacer, projet(page))


def element_from(p, eid):
    return next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == eid)


def test_remplacer_police_pendant_edition_ne_perd_pas_la_frappe(workspace):
    page = workspace(projet_texte("alpha"))
    editer(page, "el-t")
    page.keyboard.press("Control+End")
    page.keyboard.type(" beta")
    bouton(page, "Remplacer les polices")
    page.get_by_role("menuitem", name="Calibri (", exact=False).click()
    menu(page, "Remplacer « Calibri » par « Georgia »")
    assert element(page, "el-t")["content"]["text"] == "alpha beta"
    assert element(page, "el-t")["style"]["fontFamily"] == "Georgia"
    page.keyboard.press("Control+z")
    assert element(page, "el-t")["content"]["text"] == "alpha beta"
    valide(page)


def test_pinceau_sur_selection_de_texte(workspace):
    page = workspace(projet_texte("alpha beta"))
    editer(page, "el-t")
    selectionner(page, 0, 5)
    bouton(page, "Gras")
    bouton(page, "Reproduire la mise en forme")
    selectionner(page, 6, 4)
    page.locator('.dm-workspace-slide [data-dm-element-id=el-t]').dispatch_event("pointerup")
    page.wait_for_function("() => document.querySelector('button[aria-label=\"Reproduire la mise en forme\"]').getAttribute('aria-pressed') === 'false'")
    page.keyboard.press("Escape")
    assert all(r["style"].get("bold") for r in paras(page, "el-t")[0]["runs"] if r["text"].strip())
    valide(page)


@pytest.mark.parametrize("largeur", [1366, 1440, 1920])
def test_ruban_visible_et_charte(workspace, largeur, tmp_path):
    page = workspace(projet_texte("alpha"), largeur=largeur)
    assert page.evaluate("() => document.querySelector('.dm-workspace-ribbon').getBoundingClientRect().right <= innerWidth")
    choisir(page, "el-t")
    onglet(page, "Format de la zone")
    assert page.evaluate("() => getComputedStyle(document.querySelector('.dm-workspace-tab--context')).color") != "rgba(0, 0, 0, 0)"
    page.screenshot(path=str(tmp_path / f"ruban-{largeur}.png"))
