"""Phase 3 — intégration : scénarios de COHABITATION de TASK développées séparément (vraie application, Edge).

Chaque scénario combine plusieurs TASK et surveille la console JavaScript (erreurs) et les réponses HTTP ≥ 400 (seules
les réponses attendues par le scénario sont admises). Serveur Trame de test, dossiers temporaires, faux DataLoader.
1. Tableau importé avec fusions et hauteurs (TASK 10) + format financier (TASK 05) + édition + Annuler / Rétablir.
2. Graphique relié + multisélection et alignement (TASK 43) + panneaux (TASK 26) + enregistrement et rechargement.
3. Formes et connecteur importés aux couleurs du thème (TASK 30) + poignée recouverte (poignées) + attaches (TASK 32).
4. Modèle créé (TASK 19) + ouverture + navigation + téléchargement du PPTX d'origine (TASK 21).
5. Renommage par la Configuration + atelier obsolète : 409 explicite, aucune perte (TASK 18).
6. Import dont l'écriture finale du manifeste échoue : état rétabli, projet présent (TASK 18 + import).
"""
import io
import re

import pytest
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.util import Emu

from test_formes_t05_22 import bouts_sur_les_sites
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, enregistrer, noeud
from test_selection_alignement import atelier, els_serveur, multi, organiser  # noqa: F401
from test_slides_masquees_import import importer  # noqa: F401 — import réel d'un .pptx, faux rendu
from test_task10_import_dimensions import COUVERTES, FUSIONS, pptx_tableau
from trame import magasin

RUBAN = ".dm-workspace-ribbon"
LIRE = "id => fetch('api/projets/' + id).then(r => r.json())"


@pytest.fixture
def surveillance():
    """Fabrique : surveiller(page, attendus) ; en fin de test, aucune erreur console ni HTTP ≥ 400 non attendue."""
    suivis = []

    def surveiller(page, attendus=()):
        etat = {"console": [], "http": [], "attendus": set(attendus)}
        page.on("console", lambda m: etat["console"].append(m.text) if m.type == "error" else None)
        page.on("response", lambda r: etat["http"].append((r.status, r.request.method, r.url)) if r.status >= 400 else None)
        suivis.append(etat)
        return etat
    yield surveiller
    for etat in suivis:
        inattendus = [h for h in etat["http"] if h[0] not in etat["attendus"]]
        console = [c for c in etat["console"] if not any(str(s) in c for s in etat["attendus"])]
        assert not inattendus, f"HTTP inattendu : {inattendus}"
        assert not console, f"Console JavaScript : {console}"


def projet(page, pid):
    return page.evaluate(LIRE, pid)


def tableau(p):
    return next(x for x in p["slides"][0]["elements"] if x["kind"] == "table")


# 1. Tableau importé (fusions, hauteurs) + format financier + édition + Annuler / Rétablir + rechargement -------------
def test_tableau_importe_fusions_format_financier_edition_annulation(importer, surveillance):
    page, importe, _, _ = importer
    surveillance(page)
    m = importe(pptx_tableau(), "Tableau.pptx")
    pid = m["projet_id"]
    e0 = tableau(projet(page, pid))
    eid = e0["elementId"]
    cell = lambda r, c: noeud(page, eid).locator(f"td[data-dm-row='{r}'][data-dm-col='{c}']")  # noqa: E731
    brute = e0["content"]["rows"][0]["cells"]["c3"]["value"]                  # 1,5 dans le PPTX
    assert brute == 1.5 and e0["content"]["merges"] == FUSIONS
    cell("r1", "c3").click()                                                  # format Pourcentage sur la colonne Perf.
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(f"{RUBAN} select[aria-label='Format de nombre']").select_option("percent")
    assert re.fullmatch(r"1,50\s?%", cell("r1", "c3").inner_text().replace(" ", " ")), cell("r1", "c3").inner_text()
    cell("r2", "c5").dblclick()                                               # édition d'une cellule
    page.keyboard.press("Control+a")
    page.keyboard.type("Y2")
    page.keyboard.press("Enter")
    enregistrer(page)
    e1 = tableau(projet(page, pid))
    assert e1["content"]["rows"][0]["cells"]["c3"]["value"] == 1.5           # la mise en forme ne change pas la valeur
    assert e1["style"]["cellStyles"]["r1"]["c3"]["format"]["kind"] == "percent"            # cellule seule (v1.5)
    assert e1["style"]["columnStyles"]["c3"] == e0["style"]["columnStyles"]["c3"]
    assert e1["content"]["rows"][1]["cells"]["c5"]["value"] == "Y2"
    assert e1["content"]["merges"] == FUSIONS and e1["style"]["rowStyles"] == e0["style"]["rowStyles"]
    assert e1["bindings"] == e0["bindings"]
    annuler(page)                                                             # édition annulée
    annuler(page)                                                             # format annulé
    enregistrer(page)
    e2 = tableau(projet(page, pid))
    assert e2["content"] == e0["content"] and e2["style"] == e0["style"] and e2["bindings"] == e0["bindings"]
    annuler(page, "Control+y")
    annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}']")
    e3 = tableau(projet(page, pid))
    assert e3["content"] == e1["content"] and e3["style"] == e1["style"] and e3["bindings"] == e1["bindings"]
    assert noeud(page, eid).locator("td.dm-workspace-table__merged").count() == 3
    assert noeud(page, eid).locator("tbody td").count() == 6 * 5 - len(COUVERTES)


# 2. Graphique relié + multisélection, alignement, panneaux + enregistrement et rechargement --------------------------
def test_graphique_relie_selection_alignement_panneaux_rechargement(atelier, surveillance):
    page, pid = atelier
    surveillance(page)
    avant = els_serveur(page, pid)
    multi(page, "el-courbe", "shape-a", "el-txt")
    organiser(page, "Aligner en haut (sélection)")
    enregistrer(page)
    apres = els_serveur(page, pid)
    assert len({apres[i]["layout"]["y"] for i in ("el-courbe", "shape-a", "el-txt")}) == 1
    assert apres["el-courbe"]["bindings"] == avant["el-courbe"]["bindings"] and apres["el-tab"]["bindings"] == avant["el-tab"]["bindings"]
    assert apres["el-courbe"]["content"] == avant["el-courbe"]["content"]
    page.keyboard.press("Escape")
    noeud(page, "el-courbe").click()                                          # graphique : Données et Personnaliser
    page.get_by_role("tab", name="Accueil", exact=True).click()
    assert page.locator(RUBAN).get_by_role("button", name="Personnaliser", exact=True).count() == 1
    page.keyboard.press("Escape")
    noeud(page, "shape-b").click()                                            # forme : pas de Personnaliser (TASK 26)
    page.get_by_role("tab", name="Accueil", exact=True).click()
    assert page.locator(RUBAN).get_by_role("button", name="Personnaliser", exact=True).count() == 0
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-courbe']")
    assert els_serveur(page, pid) == apres


def pptx_formes_connecteur():
    pres = Presentation()
    pres.slide_width, pres.slide_height = Emu(12192000), Emu(6858000)
    d = pres.slides.add_slide(pres.slide_layouts[6])
    a = d.shapes.add_shape(MSO_SHAPE.RECTANGLE, Emu(800000), Emu(800000), Emu(3000000), Emu(1800000))
    b = d.shapes.add_shape(MSO_SHAPE.DIAMOND, Emu(7000000), Emu(3600000), Emu(2400000), Emu(1600000))
    a.name, b.name = "A thème", "B thème"                                     # couleurs du thème seul (p:style)
    for f in (a, b):   # style « aplat » du thème, comme PowerPoint (python-pptx vise idx 3, un dégradé, repris en image)
        f._element.find("{http://schemas.openxmlformats.org/presentationml/2006/main}style/"
                        "{http://schemas.openxmlformats.org/drawingml/2006/main}fillRef").set("idx", "1")
    k = d.shapes.add_connector(MSO_CONNECTOR.ELBOW, 0, 0, 0, 0)
    k.name = "Lien thème"
    k.begin_connect(a, 3)
    k.end_connect(b, 1)
    c = d.shapes.add_shape(MSO_SHAPE.OVAL, Emu(3300000), Emu(2200000), Emu(1600000), Emu(1200000))   # recouvre le coin de A
    c.name = "C dessus"
    c.fill.solid()
    c.fill.fore_color.rgb = RGBColor(0x96, 0x17, 0x4B)
    tampon = io.BytesIO()
    pres.save(tampon)
    return tampon.getvalue()


# 3. Formes et connecteur importés (thème) + poignée recouverte + attaches -------------------------------------------
def test_formes_connecteur_importes_poignee_recouverte_et_attaches(importer, surveillance):
    page, importe, _, _ = importer
    surveillance(page)
    m = importe(pptx_formes_connecteur(), "Formes.pptx")
    pid = m["projet_id"]
    p = projet(page, pid)
    par_nom = {e["name"]: e for e in p["slides"][0]["elements"]}
    a, b, k, c = (par_nom[n] for n in ("A thème", "B thème", "Lien thème", "C dessus"))
    assert (a["content"]["shapeType"], b["content"]["shapeType"]) == ("rect", "diamond")      # TASK 30 : formes modifiables
    assert a["style"]["fill"] == "#4F81BD" and k["style"]["stroke"] == "#4F81BD"             # couleurs du thème
    assert (k["content"]["connector"]["start"]["elementId"], k["content"]["connector"]["end"]["elementId"]) == (a["elementId"], b["elementId"])
    ordre = [e["elementId"] for e in p["slides"][0]["elements"]]
    page.keyboard.press("Escape")
    noeud(page, a["elementId"]).focus()                                       # A sélectionnée, son coin est sous C
    h = noeud(page, a["elementId"]).locator(".dm-workspace-handle[data-dir='se']").bounding_box()
    page.mouse.move(h["x"] + h["width"] / 2, h["y"] + h["height"] / 2)
    page.mouse.down()
    page.mouse.move(h["x"] + 60, h["y"] + 40, steps=6)
    page.mouse.up()
    enregistrer(page)
    p2 = projet(page, pid)
    par_nom2 = {e["name"]: e for e in p2["slides"][0]["elements"]}
    assert par_nom2["A thème"]["layout"]["width"] > a["layout"]["width"]      # la poignée de A a été prise
    assert par_nom2["C dessus"] == c                                          # l'objet du dessus n'a pas bougé
    assert [e["elementId"] for e in p2["slides"][0]["elements"]] == ordre     # ordre d'empilement inchangé
    kk = bouts_sur_les_sites(page, pid, k["elementId"])                       # le connecteur suit A (TASK 32)
    assert (kk["start"]["elementId"], kk["end"]["elementId"]) == (a["elementId"], b["elementId"])
    annuler(page)
    enregistrer(page)
    assert {e["name"]: e for e in projet(page, pid)["slides"][0]["elements"]}["A thème"]["layout"] == a["layout"]


# 4. Modèle créé + ouverture + navigation + téléchargement du PPTX d'origine ------------------------------------------
def test_modele_ouverture_navigation_et_telechargement_origine(importer, surveillance):
    page, importe, _, url = importer
    surveillance(page)
    contenu = pptx_tableau()
    m = importe(contenu, "Origine.pptx")
    source = m["projet_id"]
    tid = page.evaluate("""async pid => { const p = await (await fetch('api/projets/' + pid)).json();
      const r = await fetch('api/modeles', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({projet: p, nom: 'Modèle cohabitation', auteur: 'Test'})}); return (await r.json()).templateId; }""", source)
    page.goto(f"{url}/")
    page.locator("#nouvelle").click()
    page.get_by_role("menuitem", name="Depuis un modèle de présentation…").click()
    page.locator(f"#modeles-galerie [data-choisir-modele='{tid}']").click()
    page.locator("#creer-depuis-modele").click()
    page.wait_for_url(f"{url}/projets/prj-*")
    page.wait_for_selector(".dm-workspace-thumb")
    copie = page.url.rsplit("/", 1)[1]
    p = projet(page, copie)
    assert copie != source and p["sourceKind"] == "template" and tableau(p)["content"]["merges"] == FUSIONS
    page.locator(".dm-workspace-thumbs__list .dm-workspace-thumb").first.click()             # navigation dans la copie
    page.goto(f"{url}/")
    page.wait_for_selector("#recentes [data-id]")
    page.locator(f"#recentes [data-id='{copie}']").get_by_text("Exporter", exact=True).click()     # copie : aucun PPTX d'origine
    sync_fenetre = page.locator("#modale-export")
    sync_fenetre.wait_for(state="visible")
    assert sync_fenetre.get_by_text("Télécharger le PPTX d'origine", exact=True).count() == 0
    page.keyboard.press("Escape")
    page.locator(f"#recentes [data-id='{source}']").get_by_text("Exporter", exact=True).click()
    origine = sync_fenetre.get_by_text("Télécharger le PPTX d'origine", exact=True)
    assert origine.count() == 1
    with page.expect_download() as dl:
        origine.click()
    with open(dl.value.path(), "rb") as f:
        assert f.read() == contenu


# 5. Configuration renomme pendant qu'un atelier est ouvert : 409 explicite, aucune perte ---------------------------
def test_renommage_configuration_atelier_obsolete_409_sans_perte(atelier, surveillance):
    page, pid = atelier
    etat = surveillance(page, attendus=(409,))
    r = page.evaluate("""pid => fetch('api/projets/' + pid + '/registre', {method: 'PUT', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({nom: 'Nom fixé par la Configuration'})}).then(r => r.status)""", pid)
    assert r == 200
    noeud(page, "shape-a").click()                                            # modification dans l'atelier obsolète
    page.keyboard.press("ArrowRight")
    with page.expect_response(lambda x: x.request.method == "PUT" and "/api/projets/" in x.url) as rep:
        page.keyboard.press("Control+s")
    assert rep.value.status == 409
    page.locator(".dm-workspace-toast", has_text="rechargez").first.wait_for()
    assert projet(page, pid)["name"] == "Nom fixé par la Configuration"       # rien d'écrasé
    page.reload()
    page.wait_for_selector("[data-dm-element-id='shape-a']")
    noeud(page, "shape-a").click()
    page.keyboard.press("ArrowRight")
    enregistrer(page)
    p = projet(page, pid)
    assert p["name"] == "Nom fixé par la Configuration" and [s for s in etat["http"] if s[0] == 409]


# 6. Écriture finale du manifeste en échec : état rétabli à la lecture, présentation présente et utilisable ----------
def test_import_interrompu_etat_retabli(importer, surveillance, monkeypatch):
    page, importe, _, url = importer
    surveillance(page)
    monkeypatch.setattr(magasin, "_finaliser", lambda *a, **k: None)          # l'état final ne s'écrit pas
    m = importe(pptx_tableau(), "Interrompu.pptx")                            # le suivi rétablit « pret »
    assert m.get("reprise") and "rétabli" in m["avertissement"]
    p = projet(page, m["projet_id"])
    assert tableau(p)["content"]["merges"] == FUSIONS
    page.goto(f"{url}/")
    page.wait_for_selector(f"#recentes [data-id='{m['projet_id']}']")
    assert page.evaluate("id => fetch('api/depots/' + id).then(r => r.json())", m["id"])["etat"] == "pret"
