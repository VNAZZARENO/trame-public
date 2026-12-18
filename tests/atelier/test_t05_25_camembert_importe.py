"""T05.25 — camemberts et anneaux importés d'un PowerPoint, édités dans la vraie application Trame (Edge).

Le .pptx est déposé par le vrai point `/api/depots` du serveur de test (rendu LibreOffice simulé : les graphes n'en
ont pas besoin), puis ouvert dans le Workspace. On vérifie que l'objet importé est un graphique dessiné (et non une
image), qu'il se modifie, s'enregistre, se recharge, se déplace, se duplique et se relie au faux DataLoader.
Données synthétiques ; les valeurs « 0.2304… » reprennent la forme d'un vrai camembert ACME (fractions au format %).
"""
import io
import time

import httpx
import pytest
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.util import Emu

from PIL import Image

from trame import lecture
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, champ, enregistrer, noeud, personnaliser
from test_task07_avance import modifier_donnees, relier


def _faux_rendu(chemin, dossier, resolution=110, delai=600):
    """Rendu LibreOffice simulé : une image unie par diapositive visible (les graphes importés n'en ont pas besoin)."""
    visibles = [d for d in lecture.inventaire(chemin)["diapositives"] if not d["masquee"]]
    dossier.mkdir(parents=True, exist_ok=True)
    for rang in range(1, len(visibles) + 1):
        Image.new("RGB", (160, 90), (200, 30, 30)).save(dossier / f"{rang:03d}.png")
    return len(visibles)

NNBSP = " "
ALLOCATION = (0.230395958459, 0.176554882635, 0.359266129413, 0.174672125279, 0.043936219257)
THEMES = ["Énergie", "Technologies", "Efficacité", "Circulaire", "Autre"]
COULEURS = ["062406", "43A150", "BCDABC", "0C500C", "DFEDDF"]


def _pptx() -> bytes:
    pres = Presentation()
    pres.slide_width, pres.slide_height = Emu(12192000), Emu(6858000)
    diapo = pres.slides.add_slide(pres.slide_layouts[6])
    largeur, hauteur = pres.slide_width, pres.slide_height

    def graphe(genre, x, categories, valeurs, nom, format_nombre=None):
        donnees = CategoryChartData(number_format=format_nombre) if format_nombre else CategoryChartData()
        donnees.categories = categories
        donnees.add_series("Poids", valeurs)
        forme = diapo.shapes.add_chart(genre, x, hauteur // 4, largeur // 3, hauteur // 2, donnees)
        forme.name = nom
        return forme.chart

    allocation = graphe(XL_CHART_TYPE.PIE, largeur // 20, THEMES, ALLOCATION, "Allocation", "0.0%")
    for point, hexa in zip(allocation.plots[0].series[0].points, COULEURS):
        point.format.fill.solid()
        point.format.fill.fore_color.rgb = RGBColor.from_string(hexa)
    allocation.plots[0].has_data_labels = True
    allocation.plots[0].data_labels.show_value = True
    allocation.has_legend, allocation.legend.position = True, XL_LEGEND_POSITION.RIGHT
    devises = graphe(XL_CHART_TYPE.DOUGHNUT, largeur * 2 // 5, ["EUR", "USD", "GBP", "JPY"], (60, 25, 10, 5), "Devises")
    devises.plots[0].has_data_labels = True
    etiquettes = devises.plots[0].data_labels
    etiquettes.show_value, etiquettes.show_category_name, etiquettes.show_percentage = False, True, True
    etiquettes.number_format, etiquettes.number_format_is_linked = "0%", False
    graphe(XL_CHART_TYPE.LINE, largeur * 3 // 4 - largeur // 20, ["2024", "2025"], (1.0, 2.0), "Performance")
    sortie = io.BytesIO()
    pres.save(sortie)
    return sortie.getvalue()


@pytest.fixture(scope="module")
def projet_importe(trame):  # noqa: F811
    """Identifiant du projet créé par un vrai dépôt du .pptx ; le fichier envoyé n'est pas modifié."""
    contenu = _pptx()
    with pytest.MonkeyPatch.context() as mp:
        mp.setattr(lecture, "rendre", _faux_rendu)
        depot = httpx.post(f"{trame}/api/depots", files={"fichier": ("Allocation ACME.pptx", contenu)}, data={"auteur": "Test"}).json()
        for _ in range(200):
            manifeste = httpx.get(f"{trame}/api/depots/{depot['id']}").json()
            if manifeste["etat"] in ("pret", "echec"):
                break
            time.sleep(0.05)
    assert manifeste["etat"] == "pret", manifeste
    assert (manifeste["bilan"]["en_image"], manifeste["bilan"]["perdus"]) == (0, 0)   # T05.28 ajoute d'autres clés au bilan
    return manifeste["projet_id"]


@pytest.fixture
def page_import(navigateur, trame, projet_importe):  # noqa: F811
    """(page, pid, ids) : Workspace sur une copie neuve du projet importé (chaque test part du même état)."""
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    copie = httpx.post(f"{trame}/api/projets/{projet_importe}/dupliquer", json={"auteur": "Test"}).json()
    pid = copie["projectId"]
    projet = httpx.get(f"{trame}/api/projets/{pid}").json()
    ids = {e["name"]: e["elementId"] for d in projet["slides"] for e in d["elements"]}
    page.goto(f"{trame}/projets/{pid}")
    page.wait_for_selector(f"[data-dm-element-id='{ids['Allocation']}'] svg")
    yield page, pid, ids
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def serveur(page, pid):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)


def el_serveur(page, pid, eid):
    return next(e for d in serveur(page, pid)["slides"] for e in d["elements"] if e["elementId"] == eid)


def etiquettes(page, eid):
    return noeud(page, eid).locator(".dm-workspace-chart__datalabel").all_text_contents()


def legende(page, eid):
    return noeud(page, eid).locator(".dm-workspace-chart__legend text").all_text_contents()


def meme_legende(affichee, libelles):
    """Légende du rendu commun : un nom trop long pour la colonne est coupé par « … » (limite préexistante, hors T05.25)."""
    return len(affichee) == len(libelles) and all(a == l or (a.endswith("…") and l.startswith(a[:-1])) for a, l in zip(affichee, libelles))


def parts(page, eid):
    return noeud(page, eid).locator(".dm-workspace-chart__pie path").evaluate_all("ps => ps.map(p => p.getAttribute('fill'))")


def test_import_donne_des_graphiques_dessines_et_non_des_images(page_import):
    page, pid, ids = page_import
    for nom in ("Allocation", "Devises", "Performance"):
        assert noeud(page, ids[nom]).locator("img").count() == 0          # aucun objet « image » déguisé
        assert "dm-workspace-el--chart" in noeud(page, ids[nom]).get_attribute("class")
        assert noeud(page, ids[nom]).locator(".dm-workspace-chart__pie path, .dm-workspace-chart path").count() > 0
    assert parts(page, ids["Allocation"]) == ["#" + h for h in COULEURS]
    assert etiquettes(page, ids["Allocation"]) == [f"{v}{NNBSP}%" for v in ("23,0", "17,7", "35,9", "17,5", "4,4")]
    assert meme_legende(legende(page, ids["Allocation"]), THEMES)
    assert len(parts(page, ids["Devises"])) == 4
    assert etiquettes(page, ids["Devises"]) == [f"{c} {v}{NNBSP}%" for c, v in (("EUR", 60), ("USD", 25), ("GBP", 10), ("JPY", 5))]
    # validation du navigateur (contrats.js) identique à celle du serveur, qui a créé le projet
    assert page.evaluate("id => fetch('api/projets/' + id).then(r => r.json()).then(p => DeckMaker.utils.validateProject(p))", pid) == {"ok": True, "errors": []}
    # ruban : les commandes de graphique sont proposées pour l'objet importé
    noeud(page, ids["Allocation"]).click()
    page.get_by_role("tab", name="Accueil").click()
    assert page.locator(".dm-workspace-ribbon").get_by_role("button", name="Modifier les données").is_enabled()


def test_modifier_valeurs_et_categories_enregistrer_recharger(page_import):
    page, pid, ids = page_import
    eid = ids["Allocation"]
    avant = el_serveur(page, pid, eid)
    dlg = modifier_donnees(page, eid)
    assert dlg.locator("input[aria-label='Valeur de la part 1']").input_value() == "23,0395958459"   # valeur exacte, saisie à la française
    dlg.locator("input[aria-label='Valeur de la part 1']").fill("30")
    dlg.locator("input[aria-label='Nom de la part 5']").fill("Liquidités")
    dlg.get_by_role("button", name="Appliquer").click()
    page.locator(".dm-cde").wait_for(state="detached")
    assert etiquettes(page, eid)[0] == f"30,0{NNBSP}%" and meme_legende(legende(page, eid)[4:], ["Liquidités"])
    enregistrer(page)
    apres = el_serveur(page, pid, eid)
    assert [(p["label"], p["value"]) for p in apres["content"]["slices"]] == \
        [("Énergie", 30), ("Technologies", 17.6554882635), ("Efficacité", 35.9266129413), ("Circulaire", 17.4672125279), ("Liquidités", 4.3936219257)]
    assert apres["bindings"] == avant["bindings"] and apres["style"]["sliceStyles"] == avant["style"]["sliceStyles"]
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] svg")
    assert etiquettes(page, eid)[0] == f"30,0{NNBSP}%" and meme_legende(legende(page, eid)[4:], ["Liquidités"])
    # annuler / rétablir dans la session suivante : rien à annuler après rechargement, puis une modification = un pas
    dlg = modifier_donnees(page, eid)
    dlg.locator("input[aria-label='Valeur de la part 2']").fill("20")
    dlg.get_by_role("button", name="Appliquer").click()
    page.locator(".dm-cde").wait_for(state="detached")
    assert etiquettes(page, eid)[1] == f"20,0{NNBSP}%"
    annuler(page)
    assert etiquettes(page, eid)[1] == f"17,7{NNBSP}%"
    annuler(page, "Control+y")
    assert etiquettes(page, eid)[1] == f"20,0{NNBSP}%"


def test_couleur_forme_etiquettes_et_legende(page_import):
    page, pid, ids = page_import
    eid = ids["Devises"]
    personnaliser(page, eid, "colors")
    hexa = champ(page, "style.sliceStyles.p2.color").locator(".dm-panel-color__hex")
    hexa.fill("#AA0000")
    hexa.press("Tab")
    assert parts(page, eid)[1] == "#AA0000"
    trou = champ(page, "style.pie.holeRatio").locator("input")
    trou.fill("40")
    trou.press("Enter")
    champ(page, "content.chartType").locator("select").select_option("pie")    # anneau -> camembert : trou remis à 0
    enregistrer(page)
    e = el_serveur(page, pid, eid)
    assert e["content"]["chartType"] == "pie" and e["style"]["pie"]["holeRatio"] == 0
    assert e["style"]["sliceStyles"]["p2"] == {"color": "#AA0000"}
    assert [p["value"] for p in e["content"]["slices"]] == [60, 25, 10, 5]    # la forme ne touche pas aux valeurs
    annuler(page)                                              # un pas : retour à l'anneau, trou de 40 %
    personnaliser(page, eid, "colors")
    assert champ(page, "content.chartType").locator("select").input_value() == "doughnut"
    assert champ(page, "style.pie.holeRatio").locator("input").input_value() == "40"


def test_deplacer_redimensionner_dupliquer_annuler(page_import):
    page, pid, ids = page_import
    eid = ids["Allocation"]
    avant = el_serveur(page, pid, eid)
    position = lambda: noeud(page, eid).evaluate("n => [n.style.left, n.style.top, n.style.width, n.style.height]")
    depart = position()
    noeud(page, eid).click()
    page.keyboard.press("Shift+ArrowRight")
    page.keyboard.press("Shift+ArrowDown")
    poignee = noeud(page, eid).locator(".dm-workspace-handle[data-dir='se']").bounding_box()
    page.mouse.move(poignee["x"] + 3, poignee["y"] + 3)
    page.mouse.down()
    page.mouse.move(poignee["x"] + 60, poignee["y"] + 40, steps=5)
    page.mouse.up()
    page.keyboard.press("Control+d")
    enregistrer(page)
    els = serveur(page, pid)["slides"][0]["elements"]
    deplace = next(e for e in els if e["elementId"] == eid)
    assert deplace["layout"]["x"] == pytest.approx(avant["layout"]["x"] + 0.025)
    assert deplace["layout"]["y"] == pytest.approx(avant["layout"]["y"] + 0.025)
    assert deplace["layout"]["width"] > avant["layout"]["width"] and deplace["layout"]["height"] > avant["layout"]["height"]
    assert deplace["content"] == avant["content"] and deplace["bindings"] == avant["bindings"]
    copies = [e for e in els if e["elementId"] not in ids.values()]
    assert len(copies) == 1 and copies[0]["content"]["chartType"] == "pie"
    assert [p["value"] for p in copies[0]["content"]["slices"]] == [p["value"] for p in avant["content"]["slices"]]
    liaisons_copie = {b["bindingId"] for b in copies[0]["bindings"]}
    assert not liaisons_copie & {b["bindingId"] for b in avant["bindings"]}       # liaisons renouvelées, pas partagées
    assert [p["bindingId"] for p in copies[0]["content"]["slices"]] == [b["bindingId"] for b in copies[0]["bindings"]]
    for _ in range(6):                                        # copie, redimensionnement, déplacements (regroupés ou non)
        annuler(page)
    assert page.locator(".dm-workspace-slide .dm-workspace-el--chart").count() == 3 and position() == depart
    for _ in range(6):
        annuler(page, "Control+y")
    assert page.locator(".dm-workspace-slide .dm-workspace-el--chart").count() == 4 and position() != depart


def test_relier_une_part_importee_au_dataloader(page_import):
    page, pid, ids = page_import
    eid = ids["Devises"]
    relier(page, eid, 0, "ZZTX10 XX")                         # part 1 : dernière valeur de la série fictive (12)
    dlg = modifier_donnees(page, eid)
    valeur1 = dlg.locator("input[aria-label='Valeur de la part 1']")
    assert valeur1.is_disabled() and valeur1.input_value() == "12"
    dlg.get_by_role("button", name="Annuler").click()
    enregistrer(page)
    e = el_serveur(page, pid, eid)
    assert [p["value"] for p in e["content"]["slices"]] == [12, 25, 10, 5]
    reliees = [b for b in e["bindings"] if b["seriesId"]]
    assert len(reliees) == 1 and reliees[0]["bindingId"] == e["content"]["slices"][0]["bindingId"]
