"""T05.17 / T05.18 / T05.19 — volet de sélection, multisélection, aligner et répartir, dans la vraie application Trame (Edge).

Projet synthétique : formes, texte, tableau avec une cellule reliée et graphique relié (séries fictives « ZZ… XX » du
faux DataLoader), deux objets superposés, un objet tourné, une deuxième slide. Chaque opération est vérifiée sur la
slide, dans le JSON enregistré sur le serveur, à l'annulation / au rétablissement et après rechargement.
"""
import copy
import math

import pytest

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, noeud
from test_task07_avance import LIEE, elements_de_test, serveur

CREER = """async elements => {
  const U = DeckMaker.utils;
  const cree = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'Test sélection', auteur: 'Test'})})).json();
  const p = await (await fetch('api/projets/' + cree.projectId)).json();
  const forme = (id, x, y, w, h, rot) => Object.assign(U.createElement('shape'), {elementId: id, name: 'Forme ' + id.slice(6),
    layout: {x, y, width: w, height: h, rotation: rot || 0}});
  const texte = Object.assign(U.createElement('text'), {elementId: 'el-txt', name: 'Texte', layout: {x: 0.40, y: 0.80, width: 0.25, height: 0.10, rotation: 0}});
  p.slides[0].elements = elements.concat([
    forme('shape-a', 0.05, 0.40, 0.10, 0.10), forme('shape-b', 0.30, 0.55, 0.15, 0.10), forme('shape-c', 0.70, 0.75, 0.08, 0.12),
    forme('shape-rot', 0.45, 0.40, 0.12, 0.06, 90), forme('shape-dessous', 0.20, 0.75, 0.10, 0.10), forme('shape-dessus', 0.20, 0.75, 0.10, 0.10),
    texte]);
  const s2 = U.createBlankSlide();
  s2.elements = [forme('shape-s2', 0.4, 0.4, 0.2, 0.2)];
  p.slides.push(s2);
  const put = () => fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  let r = await put();
  if (r.status === 500) { await new Promise(ok => setTimeout(ok, 300)); r = await put(); }   // défaut serveur Windows (§ 6)
  if (!r.ok) throw new Error(r.status + ' ' + await r.text());
  return p.projectId;
}"""


def enregistrer(page):
    """Ctrl+S, puis attente de la réponse du serveur ET de l'état « enregistré » de l'atelier (révision à jour) :
    deux enregistrements rapprochés ne partent jamais avec une révision périmée."""
    for essai in range(2):
        with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url) as rep:
            page.keyboard.press("Control+s")
        # Défaut serveur préexistant, hors de ce lot (rapport § 6) : sous Windows, l'écriture du fichier projet échoue
        # (PermissionError, HTTP 500) si une lecture du même fichier est en cours. L'atelier reste « non enregistré » :
        # une seconde tentative suffit. Tout autre refus fait échouer le test.
        if rep.value.status != 500 or essai:
            break
        page.wait_for_timeout(300)
    assert rep.value.ok, (rep.value.status, rep.value.text()[:300])
    page.wait_for_function("() => !/non enregistr/i.test((document.querySelector('[data-ref=saveText]') || {}).textContent || '')")


def elements_de_base():
    tab, courbe = copy.deepcopy(elements_de_test()[0]), copy.deepcopy(elements_de_test()[4])
    tab["layout"].update(x=0.02, y=0.03, width=0.30, height=0.22)
    courbe["layout"].update(x=0.62, y=0.03, width=0.35, height=0.30)
    courbe["bindings"][0].update(LIEE)                                   # graphique relié au faux DataLoader
    return [tab, courbe]


@pytest.fixture
def atelier(navigateur, trame):  # noqa: F811
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER, elements_de_base())
    page.goto(f"{trame}/projets/{pid}")
    page.wait_for_selector("[data-dm-element-id='shape-dessus']")
    yield page, pid
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def selection(page):
    return sorted(page.evaluate("() => [...document.querySelectorAll('.dm-workspace-slide .dm-workspace-el--selected')].map(n => n.dataset.dmElementId)"))


def els_serveur(page, pid, slide=0):
    return {e["elementId"]: e for e in serveur(page, pid)["slides"][slide]["elements"]}


def donnees_protegees(els):
    """Ce qu'aucune opération de sélection ou d'organisation ne doit toucher : contenu, styles, liaisons, identifiants."""
    return {k: (e["kind"], e["content"], e["style"], e["bindings"]) for k, e in els.items()}


def volet(page):
    page.get_by_role("tab", name="Accueil", exact=True).click()
    bouton = page.locator(".dm-workspace-ribbon").get_by_role("button", name="Volet de sélection")
    bouton.click()
    return page.locator(".dm-workspace-panel .dm-selpane"), bouton


def organiser(page, libelle):
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Organiser").click()
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name=libelle, exact=True).click()


def vider(page):
    """Clic dans une zone vide de la slide (entre le tableau et le graphique) : plus aucune sélection."""
    b = page.locator(".dm-workspace-slide").bounding_box()
    page.mouse.click(b["x"] + b["width"] * 0.47, b["y"] + b["height"] * 0.18)


def multi(page, *ids):
    vider(page)
    noeud(page, ids[0]).click()
    for i in ids[1:]:
        noeud(page, i).click(modifiers=["Control"])
    assert selection(page) == sorted(ids)


# -- T05.17 : volet de sélection --------------------------------------------------------------------------------

def test_volet_ancre_liste_types_et_objet_recouvert(atelier):
    page, pid = atelier
    pane, bouton = volet(page)
    assert bouton.get_attribute("aria-pressed") == "true"
    assert page.locator(".dm-workspace-panel").is_visible()
    # ancré dans la colonne de droite : il ne recouvre pas la slide
    page.wait_for_function("""() => { const s = document.querySelector('.dm-workspace-slide').getBoundingClientRect(),
      v = document.querySelector('.dm-workspace-panel .dm-selpane').getBoundingClientRect(); return v.left >= s.right - 1; }""")
    ids = pane.locator("[data-selection-id]").evaluate_all("ns => ns.map(n => n.dataset.selectionId)")
    assert ids == ["el-txt", "shape-dessus", "shape-dessous", "shape-rot", "shape-c", "shape-b", "shape-a", "el-courbe", "el-tab"]
    assert "Graphique (courbes)" in pane.locator("[data-selection-id='el-courbe']").inner_text()
    assert "données reliées" in pane.locator("[data-selection-id='el-tab']").inner_text()
    assert "Tableau" in pane.locator("[data-selection-id='el-tab']").inner_text()
    assert pane.locator(".dm-selpane__count").inner_text() == "9 objets sur la slide · aucune sélection"
    # l'objet du dessous, inaccessible à la souris, se sélectionne dans la liste
    noeud(page, "shape-dessus").click()
    assert selection(page) == ["shape-dessus"]
    pane.locator("[data-selection-id='shape-dessous']").click()
    assert selection(page) == ["shape-dessous"]
    assert pane.locator("[data-selection-id='shape-dessous']").get_attribute("aria-current") == "true"
    pane.locator("[data-selection-id='shape-a']").click(modifiers=["Control"])
    assert selection(page) == ["shape-a", "shape-dessous"]
    assert pane.locator(".dm-selpane__count").inner_text() == "9 objets sur la slide · 2 sélectionnés"
    # flèches dans la liste : le focus se déplace, rien ne bouge sur la slide ; Suppr n'y supprime rien
    avant = els_serveur(page, pid)
    pane.locator("[data-selection-id='shape-a']").focus()
    page.keyboard.press("ArrowUp")
    assert page.evaluate("() => document.activeElement.dataset.selectionId") == "shape-b"   # vers le premier plan
    page.keyboard.press("Delete")
    assert page.locator(".dm-workspace-slide [data-dm-element-id]").count() == 9
    enregistrer(page)
    assert {k: e["layout"] for k, e in els_serveur(page, pid).items()} == {k: e["layout"] for k, e in avant.items()}
    # Échap ferme le volet ; le panneau, ouvert par lui, se referme aussi
    page.keyboard.press("Escape")
    assert pane.count() == 0
    page.locator(".dm-workspace-panel").wait_for(state="hidden")


def test_volet_synchronise_creation_suppression_slide_annulation(atelier):
    page, pid = atelier
    pane, bouton = volet(page)
    compte = lambda: pane.locator("[data-selection-id]").count()
    assert compte() == 9
    noeud(page, "shape-a").click()
    page.keyboard.press("Control+d")                                     # création (duplication)
    assert compte() == 10
    page.keyboard.press("Delete")                                        # suppression de la copie
    assert compte() == 9
    annuler(page)
    assert compte() == 10
    annuler(page, "Control+y")
    assert compte() == 9
    page.locator("[data-ref=thumbList] .dm-workspace-thumb").nth(1).click()   # autre slide
    assert pane.locator("[data-selection-id]").evaluate_all("ns => ns.map(n => n.dataset.selectionId)") == ["shape-s2"]
    page.locator("[data-ref=thumbList] .dm-workspace-thumb").nth(0).click()
    assert compte() == 9
    # Données remplace le volet dans le panneau ; le ruban rouvre le volet ; le bouton le referme
    noeud(page, "el-tab").click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Données", exact=True).click()
    assert pane.count() == 0 and page.locator(".dm-panel-data").is_visible()
    bouton.click()
    assert page.locator(".dm-workspace-panel .dm-selpane").is_visible() and not page.locator(".dm-panel-data").is_visible()
    bouton.click()
    assert page.locator(".dm-selpane").count() == 0


# -- T05.18 : multisélection --------------------------------------------------------------------------------------

def test_ctrl_clic_ctrl_a_echap_types_mixtes_et_clic_hors_selection(atelier):
    page, pid = atelier
    multi(page, "shape-a", "el-txt", "el-tab", "el-courbe")             # forme, texte, tableau (Ctrl + clic sur une cellule), graphique
    noeud(page, "el-txt").click(modifiers=["Control"])                   # Ctrl + clic retire
    assert selection(page) == ["el-courbe", "el-tab", "shape-a"]
    assert "3 objets sélectionnés" in page.locator("[data-ref=status]").inner_text()
    page.keyboard.press("Escape")
    assert selection(page) == []
    noeud(page, "shape-b").click()
    page.keyboard.press("Control+a")
    assert len(selection(page)) == 9
    vider(page)                                                          # clic dans une zone vide de la slide
    assert selection(page) == []
    multi(page, "shape-a", "shape-b")
    noeud(page, "shape-c").click()                                       # clic simple sur un autre objet : lui seul
    assert selection(page) == ["shape-c"]


def test_ctrl_a_reste_natif_dans_les_editeurs(atelier):
    page, pid = atelier
    noeud(page, "el-txt").dblclick()                                     # édition du texte
    page.wait_for_selector(".dm-workspace-el--editing")
    page.keyboard.press("Control+a")
    assert page.evaluate("() => String(getSelection())").strip() == "Saisissez votre texte"
    assert selection(page) == ["el-txt"]
    page.keyboard.press("Escape")
    # cellules d'un tableau : Ctrl+A sélectionne toutes les cellules (Excel), pas les objets de la slide
    noeud(page, "el-tab").locator("td").first.click()
    page.keyboard.press("Control+a")
    assert selection(page) == ["el-tab"]
    assert "Cellules A1:C4" in page.locator("[data-ref=status]").inner_text()
    # champ du ruban : sélection native de son texte
    page.keyboard.press("Escape")
    vider(page)
    noeud(page, "shape-a").click()
    page.get_by_role("tab", name="Format de la forme", exact=True).click()
    champ = page.locator(".dm-workspace-ribbon input").first
    champ.click()
    page.keyboard.press("Control+a")
    assert selection(page) == ["shape-a"]
    assert page.evaluate("() => { const a = document.activeElement; return a.selectionEnd - a.selectionStart === a.value.length; }")


def test_commandes_d_un_seul_objet_refusees_en_multiselection(atelier):
    page, pid = atelier
    avant = els_serveur(page, pid)
    multi(page, "shape-a", "shape-b")
    ruban = page.locator(".dm-workspace-ribbon")
    page.get_by_role("tab", name="Accueil", exact=True).click()
    for nom in ("Couper", "Dupliquer"):                                    # toujours un seul objet (T05.18)
        assert ruban.get_by_role("button", name=nom, exact=True).is_disabled(), nom
    for nom in ("Supprimer", "Copier"):                                    # suppression multiple existante ; Copier : P8-02
        assert ruban.get_by_role("button", name=nom, exact=True).is_enabled(), nom
    # TASK 35, option A validée le 28/10 : focus sur un onglet du ruban, Suppr n'agit pas sur la sélection
    page.keyboard.press("Delete")
    assert page.locator(".dm-workspace-slide [data-dm-element-id]").count() == 9
    assert selection(page) == ["shape-a", "shape-b"]
    noeud(page, "shape-b").focus()                                       # focus rendu à la slide, sélection inchangée
    assert selection(page) == ["shape-a", "shape-b"]
    for touche in ("Control+d", "Control+x"):                              # Ctrl+C multiple : P8-02
        page.keyboard.press(touche)
        assert "un seul objet" in page.locator(".dm-workspace-toast").last.inner_text(), touche
    assert page.locator(".dm-workspace-slide [data-dm-element-id]").count() == 9
    assert selection(page) == ["shape-a", "shape-b"]
    enregistrer(page)
    assert els_serveur(page, pid) == avant
    page.keyboard.press("Delete")                                        # suppression multiple autorisée
    assert page.locator(".dm-workspace-slide [data-dm-element-id]").count() == 7
    annuler(page)
    assert page.locator(".dm-workspace-slide [data-dm-element-id]").count() == 9
    vider(page)
    noeud(page, "shape-c").click()                                       # un seul objet : comportement inchangé
    assert ruban.get_by_role("button", name="Supprimer", exact=True).is_enabled()
    page.keyboard.press("Delete")
    assert page.locator(".dm-workspace-slide [data-dm-element-id]").count() == 8


# -- T05.19 : aligner et répartir ------------------------------------------------------------------------------------

ALIGNEMENTS = [("Aligner à gauche (sélection)", "x", lambda l: l["x"]),
               ("Centrer horizontalement (sélection)", "x", lambda l: l["x"] + l["width"] / 2),
               ("Aligner à droite (sélection)", "x", lambda l: l["x"] + l["width"]),
               ("Aligner en haut (sélection)", "y", lambda l: l["y"]),
               ("Centrer verticalement (sélection)", "y", lambda l: l["y"] + l["height"] / 2),
               ("Aligner en bas (sélection)", "y", lambda l: l["y"] + l["height"])]


@pytest.mark.parametrize("libelle,axe,repere", ALIGNEMENTS, ids=[a[0].split(" (")[0] for a in ALIGNEMENTS])
def test_alignement_six_directions_types_mixtes_donnees_intactes_annuler_recharger(atelier, libelle, axe, repere):
    page, pid = atelier
    ids = ["shape-a", "shape-c", "el-txt", "el-courbe"]
    avant = els_serveur(page, pid)
    multi(page, *ids)
    organiser(page, libelle)
    enregistrer(page)
    apres = els_serveur(page, pid)
    valeurs = [repere(apres[i]["layout"]) for i in ids]
    assert max(valeurs) - min(valeurs) < 1e-7, valeurs
    for i in ids:                                                        # tailles, rotation et autre axe conservés
        a, b = avant[i]["layout"], apres[i]["layout"]
        assert (a["width"], a["height"], a["rotation"]) == (b["width"], b["height"], b["rotation"])
        assert a["y" if axe == "x" else "x"] == b["y" if axe == "x" else "x"]
    assert donnees_protegees(apres) == donnees_protegees(avant)          # contenus, styles, liaisons reliées intacts
    assert {k: v["layout"] for k, v in apres.items() if k not in ids} == {k: v["layout"] for k, v in avant.items() if k not in ids}
    annuler(page)                                                        # une opération = un pas
    enregistrer(page)
    assert {k: v["layout"] for k, v in els_serveur(page, pid).items()} == {k: v["layout"] for k, v in avant.items()}
    annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='shape-a']")
    assert {k: v["layout"] for k, v in els_serveur(page, pid).items()} == {k: v["layout"] for k, v in apres.items()}


@pytest.mark.parametrize("libelle,pos,taille", [("Distribuer horizontalement", "x", "width"), ("Distribuer verticalement", "y", "height")])
def test_repartition_ecarts_egaux_extremites_fixes_et_annulation(atelier, libelle, pos, taille):
    page, pid = atelier
    ids = ["shape-a", "shape-b", "shape-c", "el-txt"]
    avant = els_serveur(page, pid)
    multi(page, *ids)
    organiser(page, libelle)
    enregistrer(page)
    apres = els_serveur(page, pid)
    l = sorted((apres[i]["layout"] for i in ids), key=lambda x: x[pos])
    ecarts = [l[k + 1][pos] - l[k][pos] - l[k][taille] for k in range(len(l) - 1)]
    assert max(ecarts) - min(ecarts) < 1e-7, ecarts
    l0 = sorted((avant[i]["layout"] for i in ids), key=lambda x: x[pos])
    assert math.isclose(l[0][pos], l0[0][pos]) and math.isclose(l[-1][pos], l0[-1][pos])   # extrémités inchangées
    assert all(apres[i]["layout"][taille] == avant[i]["layout"][taille] for i in ids)
    assert donnees_protegees(apres) == donnees_protegees(avant)
    annuler(page)
    enregistrer(page)
    assert {k: v["layout"] for k, v in els_serveur(page, pid).items()} == {k: v["layout"] for k, v in avant.items()}


def test_cas_limites_deux_objets_verrouille_objet_tourne_et_un_seul_objet(atelier):
    page, pid = atelier
    # 2 objets : répartition indisponible (3 au moins), alignement possible
    multi(page, "shape-a", "shape-b")
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Organiser").click()
    menu = page.locator(".dm-workspace-menu:not(.dm-anim-sortie)")
    assert menu.get_by_role("menuitem", name="Distribuer horizontalement", exact=True).is_disabled()
    assert menu.get_by_role("menuitem", name="Aligner à gauche (sélection)", exact=True).is_enabled()
    page.keyboard.press("Escape")
    # objet tourné : convention du contrat, cadre avant rotation ; rotation et taille conservées
    multi(page, "shape-a", "shape-rot")
    organiser(page, "Aligner à gauche (sélection)")
    enregistrer(page)
    e = els_serveur(page, pid)
    assert e["shape-rot"]["layout"]["x"] == e["shape-a"]["layout"]["x"] == 0.05
    assert e["shape-rot"]["layout"]["rotation"] == 90 and e["shape-rot"]["layout"]["width"] == 0.12
    # objet verrouillé dans la sélection : refus motivé, rien ne bouge
    vider(page)
    noeud(page, "shape-c").click()
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Organiser").click()
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name="Verrouiller la position et la taille").click()
    multi(page, "shape-b", "shape-c")
    avant = els_serveur(page, pid)
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Organiser").click()
    assert page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name="Aligner en haut (sélection)", exact=True).is_disabled()
    page.keyboard.press("Escape")
    # un seul objet : alignement sur la slide
    vider(page)
    noeud(page, "shape-b").click()
    organiser(page, "Aligner à droite (slide)")
    enregistrer(page)
    b = els_serveur(page, pid)["shape-b"]["layout"]
    assert math.isclose(b["x"] + b["width"], 1.0)
    assert els_serveur(page, pid)["shape-c"]["layout"] == avant["shape-c"]["layout"]
