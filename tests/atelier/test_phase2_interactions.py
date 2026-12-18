"""Phase 2 — scénarios croisés entre lots dans la vraie application Trame réunifiée (Edge), réunification du 23/10/2026.

A. Slides × connecteurs (T05.28 × T05.22) : slide dupliquée, copiée-collée, collée dans une autre présentation ; les
   connecteurs relient les COPIES ; enregistrement, rechargement, la copie suit ses formes.
B. Formes × texte avancé (T05.22 × T05.6) : texte dans une forme, barré, ombre, espacement des caractères, interligne ;
   orientation refusée avec le motif ; rotation, taille, annuler / rétablir, rechargement.
C. Image × slides (T05.24 × T05.28) : image rognée, copiée sur une autre slide, rognage repris (zone masquée récupérée).
D. Graphique relié × séries (T05.27 × DataLoader) : série ajoutée à un graphique relié au faux DataLoader ; liaisons et
   valeurs réelles intactes.
E. Tableaux × sélection (T05.14 × T05.17-19) : multisélection alignée, ligne insérée, tableau copié ; modèle cohérent.
Chaque scénario vérifie les invariants : identifiants uniques dans tout le projet, connecteurs reliés dans leur slide,
liaisons DataLoader inchangées.
"""
import re

from test_formes_rotation_styles import atelier, choisir, enregistrer, organiser  # noqa: F401
from test_formes_styles_avances import format_forme
from test_formes_t05_22 import (RUBAN, centre, choisir_focus, glisser, inserer, nouveaux, proche, relier, saisir, site_ecran,
                                trace)
from test_images_rognage_serveur_reel import tirer_poignee
from test_panneau_donnees import trame  # noqa: F401
from test_personnalisation import annuler, noeud
from test_series_graphiques import FEUILLE, appliquer, legende, ruban_graphique
from test_slides_lot_a import coller_systeme, copie_systeme, mini
from test_task07_avance import LIEE, serveur, td
from test_task24_menu_miniatures import commande


def invariants(projet):
    """Identifiants uniques dans tout le projet ; chaque extrémité attachée désigne un objet de SA slide."""
    ids = [e["elementId"] for s in projet["slides"] for e in s["elements"]]
    liaisons = [b["bindingId"] for s in projet["slides"] for e in s["elements"] for b in e["bindings"]]
    assert len(ids) == len(set(ids)) and len(liaisons) == len(set(liaisons))
    for s in projet["slides"]:
        locaux = {e["elementId"] for e in s["elements"]}
        for e in s["elements"]:
            k = e["content"].get("connector") if e["kind"] == "shape" else None
            for bout in (k["start"], k["end"]) if k else ():
                assert bout["elementId"] is None or bout["elementId"] in locaux, (s["slideId"], e["elementId"], bout)


def reliees(projet):
    """Liaisons DataLoader réelles (série et univers) de tout le projet, par nom d'élément."""
    return sorted((e["name"], b["seriesId"], b["universeId"]) for s in projet["slides"] for e in s["elements"]
                  for b in e["bindings"] if b["seriesId"])


def connecteurs(slide):
    return [e for e in slide["elements"] if e["kind"] == "shape" and e["content"]["shapeType"] == "connector"]


def par_nom(slide):
    return {e["name"]: e for e in slide["elements"]}


def bouts_ok(page, slide, cnx):
    """Tracé dessiné sur la slide affichée : ses extrémités sont sur les sites des objets reliés (≤ 2 px)."""
    objets = {e["elementId"]: e for e in slide["elements"]}
    t = trace(page, cnx["elementId"])
    k = cnx["content"]["connector"]
    for bout, point in (("start", t["debut"]), ("end", t["fin"])):
        if k[bout]["elementId"]:
            s = site_ecran(page, objets[k[bout]["elementId"]], k[bout]["site"])
            assert proche(point, s), (bout, point, s)


def aller_slide(page, i):
    mini(page, i).click()
    page.wait_for_timeout(150)


# -- A. Slides × connecteurs ------------------------------------------------------------------------------------------

def test_A_slide_dupliquee_copiee_et_collee_ailleurs_connecteurs_relies_aux_copies(atelier):
    page, pid = atelier
    cid = relier(page, pid, "sh-rect", "sh-ell")
    avant = serveur(page, pid)
    liens_avant = reliees(avant)
    # 1. dupliquer la slide (ruban)
    commande(page, 0, "Dupliquer la slide")   # TASK 27 : menu des miniatures (bouton du ruban retiré)
    enregistrer(page)
    p = serveur(page, pid)
    assert len(p["slides"]) == 2
    copie = par_nom(p["slides"][1])
    k = connecteurs(p["slides"][1])[0]["content"]["connector"]
    assert (k["start"]["elementId"], k["end"]["elementId"]) == (copie["sh-rect"]["elementId"], copie["sh-ell"]["elementId"])
    assert copie["sh-rect"]["elementId"] != "sh-rect"
    assert p["slides"][0] == avant["slides"][0]                                              # l'original n'a pas bougé
    # 2. sur la copie, déplacer l'ellipse copiée : SON connecteur suit, l'original ne change pas
    aller_slide(page, 1)
    x, y = centre(page, copie["sh-ell"]["elementId"])
    glisser(page, (x, y), (x + 70, y + 90))
    enregistrer(page)
    p = serveur(page, pid)
    bouts_ok(page, p["slides"][1], connecteurs(p["slides"][1])[0])
    assert p["slides"][0] == avant["slides"][0]
    # 3. copier-coller la slide d'origine par les miniatures
    aller_slide(page, 0)
    page.keyboard.press("Control+c")
    page.keyboard.press("Control+v")
    enregistrer(page)
    p = serveur(page, pid)
    assert len(p["slides"]) == 3 and sum(len(connecteurs(s)) for s in p["slides"]) == 3
    invariants(p)
    # 4. rechargement : tout reste relié, la copie collée suit encore ses formes
    page.reload()
    page.wait_for_selector("[data-dm-element-id='sh-rect']")
    p = serveur(page, pid)
    invariants(p)
    i = next(i for i in range(1, len(p["slides"])) if connecteurs(p["slides"][i]))
    aller_slide(page, i)
    s = p["slides"][i]
    x, y = centre(page, par_nom(s)["sh-rect"]["elementId"])
    glisser(page, (x, y), (x + 40, y - 50))
    enregistrer(page)
    p = serveur(page, pid)
    bouts_ok(page, p["slides"][i], connecteurs(p["slides"][i])[0])
    invariants(p)
    assert all(reliees(p).count(lien) == 3 for lien in liens_avant)                           # liaisons réelles gardées (×3)
    # 5. coller la slide dans une AUTRE présentation (presse-papiers système)
    aller_slide(page, 0)
    html = copie_systeme(page)["html"]
    base = re.match(r"(https?://[^/]+)", page.url).group(1)
    pid2 = page.evaluate("""() => fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({nom: 'Autre présentation', auteur: 'Test'})}).then(r => r.json()).then(p => p.projectId)""")
    page.goto(f"{base}/projets/{pid2}")
    page.wait_for_selector(".dm-workspace-thumb--active")
    coller_systeme(page, html)
    enregistrer(page)
    p2 = serveur(page, pid2)
    invariants(p2)
    s = next(s for s in p2["slides"] if connecteurs(s))
    k = connecteurs(s)[0]["content"]["connector"]
    assert {k["start"]["elementId"], k["end"]["elementId"]} == {par_nom(s)["sh-rect"]["elementId"], par_nom(s)["sh-ell"]["elementId"]}
    assert not ({e["elementId"] for e in s["elements"]} & {e["elementId"] for d in p["slides"] for e in d["elements"]})


# -- B. Formes × texte avancé ----------------------------------------------------------------------------------------

def test_B_texte_avance_dans_une_forme_rotation_annulation_rechargement(atelier):
    page, pid = atelier
    avant = serveur(page, pid)
    inserer(page, "Flèche droite")
    enregistrer(page)
    fid = nouveaux(page, pid, {e["elementId"] for e in avant["slides"][0]["elements"]})[0]
    saisir(page, fid, "Étape un", "Étape deux")
    page.keyboard.press("Control+a")
    page.get_by_role("tab", name="Accueil", exact=True).click()
    for bouton in ("Barré", "Ombre du texte"):                                               # T05.6, sur la sélection
        page.locator(RUBAN).get_by_role("button", name=bouton, exact=True).click()
    page.locator(RUBAN).get_by_role("button", name="Espacement des caractères", exact=True).click()
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name=re.compile(r"^Large")).click()
    page.keyboard.press("Escape")
    enregistrer(page)
    e = next(x for x in serveur(page, pid)["slides"][0]["elements"] if x["elementId"] == fid)
    runs = [r for p in e["content"]["paragraphs"] for r in p["runs"]]
    assert all(r["style"].get("strike") is True and r["style"].get("shadow") is True and r["style"].get("letterSpacingPt") == 3 for r in runs), runs
    assert e["content"]["text"] == "Étape un\nÉtape deux" and e["content"]["shapeType"] == "arrowRight"
    # interligne (toute la zone, forme sélectionnée) : un pas d'annulation
    choisir(page, fid)
    page.locator(RUBAN).get_by_role("button", name="Interligne et espacement", exact=True).click()
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name="1,5", exact=True).click()
    enregistrer(page)
    paras = next(x for x in serveur(page, pid)["slides"][0]["elements"] if x["elementId"] == fid)["content"]["paragraphs"]
    assert all(p.get("lineSpacing") == {"mode": "multiple", "value": 1.5} for p in paras)
    annuler(page)
    enregistrer(page)
    paras = next(x for x in serveur(page, pid)["slides"][0]["elements"] if x["elementId"] == fid)["content"]["paragraphs"]
    assert all("lineSpacing" not in p for p in paras)
    annuler(page, "Control+y")
    # orientation : réservée aux zones de texte, désactivée avec le motif pour une forme
    choisir(page, fid)
    page.get_by_role("tab", name="Accueil", exact=True).click()
    orientation = page.locator(RUBAN).get_by_role("button", name="Orientation du texte", exact=True)
    assert orientation.is_disabled() and "zones de texte uniquement" in (orientation.get_attribute("title") or "")
    # rotation et taille
    format_forme(page)
    champ = page.locator(f"{RUBAN} input[aria-label='Rotation (°)']")
    champ.fill("30")
    champ.press("Enter")
    h = noeud(page, fid).locator(".dm-workspace-handle[data-dir='e']").bounding_box()
    glisser(page, (h["x"] + 4, h["y"] + 4), (h["x"] + 44, h["y"] + 4))
    enregistrer(page)
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{fid}']")
    e = next(x for x in serveur(page, pid)["slides"][0]["elements"] if x["elementId"] == fid)
    assert e["layout"]["rotation"] == 30 and all(p.get("lineSpacing") == {"mode": "multiple", "value": 1.5} for p in e["content"]["paragraphs"])
    rendu = noeud(page, fid).locator(".dm-workspace-text__inner span").first.evaluate(
        "n => { const c = getComputedStyle(n); return { deco: c.textDecorationLine, espace: c.letterSpacing, ombre: c.textShadow }; }")
    assert "line-through" in rendu["deco"] and rendu["espace"] not in ("normal", "0px") and rendu["ombre"] != "none", rendu
    invariants(serveur(page, pid))
    assert reliees(serveur(page, pid)) == reliees(avant)


# -- C. Image rognée × slides ----------------------------------------------------------------------------------------

def rogner(page, eid, sens, part):
    page.keyboard.press("Escape")
    noeud(page, eid).click()
    page.get_by_role("tab", name="Format de l'image", exact=True).click()
    page.locator('.dm-workspace-ribbon button[aria-label="Rogner"]').click()
    page.wait_for_selector(".dm-crop")
    largeur = page.locator(".dm-crop__frame").bounding_box()["width"]
    tirer_poignee(page, sens, largeur * part)
    page.keyboard.press("Enter")


def test_C_image_rognee_copiee_sur_une_autre_slide_rognage_repris(atelier):
    page, pid = atelier
    # comme le banc de T05.24 : les messages, en bas à droite, recouvrent ici la poignée de l'image (en bas à droite) ;
    # un clic sur un message valide et ferme le rognage (hors de la slide, T05.24) — constat consigné au rapport
    page.add_style_tag(content=".dm-workspace-toasts { display: none !important; }")
    avant = serveur(page, pid)
    rogner(page, "el-img", "e", -0.3)
    enregistrer(page)
    c1 = next(x for x in serveur(page, pid)["slides"][0]["elements"] if x["elementId"] == "el-img")["style"]["crop"]
    assert 0.2 < c1["right"] < 0.4 and c1["left"] == 0
    choisir(page, "el-img")
    page.keyboard.press("Control+c")
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+m")                                                         # nouvelle slide
    page.keyboard.press("Control+v")
    enregistrer(page)
    p = serveur(page, pid)
    assert len(p["slides"]) == 2
    copie = next(x for x in p["slides"][1]["elements"] if x["kind"] == "image")
    assert copie["style"]["crop"] == c1 and copie["elementId"] != "el-img"
    assert copie["content"]["src"] == next(x for x in p["slides"][0]["elements"] if x["elementId"] == "el-img")["content"]["src"]
    rogner(page, copie["elementId"], "e", 0.6)                                               # zone masquée récupérée
    enregistrer(page)
    page.reload()
    page.wait_for_selector(".dm-workspace-thumb")
    p = serveur(page, pid)
    copie = next(x for x in p["slides"][1]["elements"] if x["kind"] == "image")
    assert "crop" not in copie["style"]
    assert next(x for x in p["slides"][0]["elements"] if x["elementId"] == "el-img")["style"]["crop"] == c1   # original gardé
    invariants(p)
    assert reliees(p) == reliees(avant)


# -- D. Graphique relié × séries -------------------------------------------------------------------------------------

def test_D_serie_ajoutee_a_un_graphique_relie_liaisons_et_valeurs_reelles_intactes(atelier):
    page, pid = atelier
    avant = serveur(page, pid)
    courbe0 = next(x for x in avant["slides"][0]["elements"] if x["elementId"] == "el-courbe")
    assert courbe0["bindings"][0]["seriesId"] == LIEE["seriesId"]
    ruban_graphique(page, "el-courbe").get_by_role("button", name="Ajouter une série").click()
    page.locator(FEUILLE).wait_for()
    entree = page.locator(f"{FEUILLE} .dm-workspace-sheet__input")
    entree.fill("Hypothèse")
    entree.press("Enter")
    for v in ["1", "2", "3"]:
        page.keyboard.type(v)
        page.keyboard.press("Enter")
    appliquer(page)
    enregistrer(page)
    p = serveur(page, pid)
    courbe = next(x for x in p["slides"][0]["elements"] if x["elementId"] == "el-courbe")
    assert [s["label"] for s in courbe["content"]["series"]][1] == "Hypothèse"
    assert courbe["content"]["series"][0] == courbe0["content"]["series"][0]                  # série reliée intacte
    assert courbe["bindings"][0] == courbe0["bindings"][0]                                    # liaison réelle intacte
    nouvelle = next(b for b in courbe["bindings"] if b["bindingId"] == courbe["content"]["series"][1]["bindingId"])
    assert nouvelle["seriesId"] is None and nouvelle["universeId"] is None                    # aucune donnée inventée
    invariants(p)
    assert reliees(p) == reliees(avant)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-courbe']")
    assert legende(page, "el-courbe")[-1] == "Hypothèse"


# -- E. Tableaux × sélection -----------------------------------------------------------------------------------------

def test_E_multiselection_alignee_ligne_inseree_tableau_copie(atelier):
    page, pid = atelier
    avant = serveur(page, pid)
    choisir(page, "el-txt")
    noeud(page, "sh-rect").click(modifiers=["Control"])
    noeud(page, "sh-ell").click(modifiers=["Control"])
    organiser(page, "Aligner à gauche (sélection)")
    enregistrer(page)
    e = {x["elementId"]: x for x in serveur(page, pid)["slides"][0]["elements"]}
    assert len({round(e[k]["layout"]["x"], 4) for k in ("el-txt", "sh-rect", "sh-ell")}) == 1
    page.keyboard.press("Escape")
    td(page, "r2", "c2").click()
    page.get_by_role("tab", name="Disposition", exact=True).click()                          # onglet du tableau
    page.locator(RUBAN).get_by_role("button", name="Insérer une ligne en dessous").click()
    enregistrer(page)
    tab = next(x for x in serveur(page, pid)["slides"][0]["elements"] if x["elementId"] == "el-tab")
    # Phase 5, option B définitive (décision du 28/10, A1) : l'en-tête affiché de la fixture est migré à la lecture
    # en vraie ligne r0 → 4 lignes AVANT l'insertion. On vérifie l'effet exact de la commande, pas un total figé.
    tab0 = next(x for x in avant["slides"][0]["elements"] if x["elementId"] == "el-tab")
    cles0, cles = [r["rowKey"] for r in tab0["content"]["rows"]], [r["rowKey"] for r in tab["content"]["rows"]]
    assert cles0 == ["r0", "r1", "r2", "r3"] and tab0["style"]["showHeader"] is False
    assert len(cles) == len(cles0) + 1                                                       # une seule ligne insérée
    neuve = [k for k in cles if k not in cles0]
    assert len(neuve) == 1 and cles.index(neuve[0]) == cles.index("r2") + 1                  # juste sous la ligne cliquée
    lignes = {r["rowKey"]: r for r in tab["content"]["rows"]}
    assert all(c["value"] in ("", None) for c in lignes[neuve[0]]["cells"].values())        # ligne vide
    assert [lignes[k] for k in cles0] == tab0["content"]["rows"]                              # autres lignes intactes
    choisir_focus(page, "el-tab")                                                           # le tableau entier (pas une cellule)
    page.keyboard.press("Control+c")
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})                    # rien de sélectionné : nouvel objet
    page.keyboard.press("Control+v")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide .dm-workspace-el--table').length === 2")   # collage asynchrone
    enregistrer(page)
    p = serveur(page, pid)
    tableaux = [x for x in p["slides"][0]["elements"] if x["kind"] == "table"]
    assert len(tableaux) == 2 and tableaux[1]["elementId"] != "el-tab"
    assert sorted(b["seriesId"] or "" for b in tableaux[1]["bindings"]) == sorted(b["seriesId"] or "" for b in tableaux[0]["bindings"])
    invariants(p)
    nom = next(x["name"] for x in avant["slides"][0]["elements"] if x["elementId"] == "el-tab")
    assert all(reliees(p).count(lien) == 2 for lien in reliees(avant) if lien[0] == nom)       # cellule reliée copiée
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab']")
    relu = serveur(page, pid)
    invariants(relu)
    assert reliees(relu) == reliees(p)                                                       # liaisons relues sans perte
