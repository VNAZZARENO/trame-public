"""TASK 29 (P09a, T05.23) — style des formes entièrement réglable par le ruban « Format de la forme ».

Huit scénarios ciblés, dans la vraie application Trame (Edge) : chaque commande est vérifiée dans le rendu, le JSON
enregistré, l'affichage du ruban, l'annulation et le rechargement. Projet de test créé par l'API ; la forme « importée »
reproduit le style type des formes importées des projets réels (fill, stroke null, strokeWidthPt 0, fillOpacity libre).
"""
import pytest

from aides_ruban import choisir_couleur, ouvrir_palette
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, enregistrer, noeud

CREER = """async () => {
  const U = DeckMaker.utils;
  const cree = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'Test TASK 29', auteur: 'Test'})})).json();
  const p = await (await fetch('api/projets/' + cree.projectId)).json();
  const forme = (type, x, y) => { const s = U.createElement('shape'); s.content.shapeType = type;
    s.layout = {x: x, y: y, width: 0.14, height: 0.18, rotation: 0}; return s; };
  const rect = forme('rect', 0.03, 0.05), ellipse = forme('rect', 0.22, 0.05), chevron = forme('chevron', 0.41, 0.05);
  const ligne = forme('line', 0.6, 0.1); ligne.layout.height = 0.05;
  const importee = forme('roundRect', 0.79, 0.05);
  importee.name = 'Rectangle à coins arrondis 12';
  importee.detection = {detected: false, origin: 'pptx-import'};
  importee.style = {fill: '#FFFFFF', stroke: null, strokeWidthPt: 0, fillOpacity: 0.09};
  const ch = U.createElement('chart'); ch.layout = {x: 0.03, y: 0.4, width: 0.5, height: 0.5, rotation: 0};
  p.slides[0].background = '#C8D3E6';
  p.slides[0].elements.push(rect, ellipse, chevron, ligne, importee, ch);
  const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
  return {projet: p.projectId, rect: rect.elementId, ellipse: ellipse.elementId, chevron: chevron.elementId,
          ligne: ligne.elementId, importee: importee.elementId, graphe: ch.elementId};
}"""
RUBAN = ".dm-workspace-ribbon"


@pytest.fixture
def atelier(navigateur, trame):  # noqa: F811
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    ids = page.evaluate(CREER)
    page.goto(f"{trame}/projets/{ids['projet']}")
    page.wait_for_selector(f"[data-dm-element-id='{ids['graphe']}']")
    yield page, ids
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def style(page, ids, cle):
    projet = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", ids["projet"])
    return next(e for d in projet["slides"] for e in d["elements"] if e["elementId"] == ids[cle])["style"]


def format_forme(page, ids, cle):
    noeud(page, ids[cle]).click()
    page.locator(RUBAN).get_by_role("tab", name="Format de la forme", exact=True).click()


def liste(page, nom):
    return page.locator(f"{RUBAN} select[aria-label='{nom}']")


def affiche(page, nom):
    """Libellé affiché par une liste du ruban (ce que l'utilisateur lit)."""
    return liste(page, nom).evaluate("s => s.selectedIndex < 0 ? '' : s.options[s.selectedIndex].textContent")


def autre(page, nom, valeur):
    liste(page, nom).select_option("autre")
    page.wait_for_selector("#dm-workspace-dialog-input")
    page.fill("#dm-workspace-dialog-input", valeur)
    page.press("#dm-workspace-dialog-input", "Enter")
    page.wait_for_selector("#dm-workspace-dialog-input", state="detached")


def dessin(page, ids, cle):
    """Remplissage, opacité, trait et pointillés réellement dessinés (élément de rendu de la forme)."""
    return noeud(page, ids[cle]).evaluate("""el => {
      const l = el.querySelector('svg line, svg path[stroke], svg polyline');   // ligne et connecteur : SVG direct
      const n = el.querySelector('.dm-workspace-shape') || el;                    // autres formes : CSS
      return {fond: n.style.background, trait: l ? l.getAttribute('stroke') : n.style.borderColor,
              tirets: l ? l.style.strokeDasharray : n.style.borderStyle};
    }""")


def recharger(page, ids):
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['graphe']}']")


# 1. Rectangle : couleur et absence de remplissage --------------------------------------------------------------
def test_rectangle_remplissage_couleur_puis_aucun(atelier):
    page, ids = atelier
    format_forme(page, ids, "rect")
    choisir_couleur(page, "Remplissage", "#AA3366")
    assert style(page, ids, "rect")["fill"] != "#AA3366"                                  # pas encore enregistré
    enregistrer(page)
    assert style(page, ids, "rect")["fill"] == "#AA3366"
    assert "170, 51, 102" in dessin(page, ids, "rect")["fond"]
    palette = ouvrir_palette(page, "Remplissage")
    palette.locator(".dm-palette__none").click()                                           # Aucun remplissage
    enregistrer(page)
    assert style(page, ids, "rect")["fill"] is None
    assert liste(page, "Transparence du remplissage").is_disabled()                       # sans remplissage : sans objet
    recharger(page, ids)
    format_forme(page, ids, "rect")
    assert style(page, ids, "rect")["fill"] is None and liste(page, "Transparence du remplissage").is_disabled()


# 2. Ellipse : opacité par la liste et valeur personnalisée --------------------------------------------------
def test_ellipse_opacite_liste_et_valeur_libre_affichage_coherent(atelier):
    page, ids = atelier
    format_forme(page, ids, "ellipse")
    liste(page, "Type de forme").select_option("ellipse")
    liste(page, "Transparence du remplissage").select_option("0.5")
    assert affiche(page, "Transparence du remplissage") == "50 %"
    autre(page, "Transparence du remplissage", "33")
    enregistrer(page)
    st = style(page, ids, "ellipse")
    assert st["fillOpacity"] == 0.67
    assert affiche(page, "Transparence du remplissage") == "33 %"                         # même unité que la liste
    recharger(page, ids)
    format_forme(page, ids, "ellipse")
    assert affiche(page, "Transparence du remplissage") == "33 %"
    assert noeud(page, ids["ellipse"]).locator(".dm-workspace-shape--ellipse").count() == 1


# 3. Ligne : couleur, épaisseur et types de traits ----------------------------------------------------------------
def test_ligne_couleur_epaisseur_et_traits(atelier):
    page, ids = atelier
    format_forme(page, ids, "ligne")
    choisir_couleur(page, "Couleur du contour", "#2266AA")
    autre(page, "Épaisseur du contour", "2,5")
    assert affiche(page, "Épaisseur du contour") == "2,5 pt"
    for trait in ("dashed", "dotted", "solid", "dotted"):
        liste(page, "Style du trait").select_option(trait)
        assert liste(page, "Style du trait").input_value() == trait
    liste(page, "Transparence du contour").select_option("0.5")
    assert page.locator(RUBAN).get_by_role("button", name="Remplissage", exact=True).is_disabled()   # une ligne n'a pas de remplissage
    enregistrer(page)
    st = style(page, ids, "ligne")
    assert (st["stroke"], st["strokeWidthPt"], st["strokeDash"], st["strokeOpacity"]) == ("#2266AA", 2.5, "dotted", 0.5)
    d = dessin(page, ids, "ligne")
    assert d["trait"].upper() == "#2266AA" and d["tirets"] not in (None, "", "none")
    recharger(page, ids)
    format_forme(page, ids, "ligne")
    assert liste(page, "Style du trait").input_value() == "dotted" and affiche(page, "Épaisseur du contour") == "2,5 pt"


# 4. Forme supplémentaire : style prédéfini ----------------------------------------------------------------------
def test_chevron_style_rapide(atelier):
    page, ids = atelier
    format_forme(page, ids, "chevron")
    page.locator(RUBAN).get_by_role("button", name="Styles rapides", exact=True).click()
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name="Sarcelle translucide").click()
    enregistrer(page)
    st = style(page, ids, "chevron")
    assert (st["fill"], st.get("fillOpacity"), st["stroke"]) == ("#028282", 0.25, "#01605F")
    assert affiche(page, "Transparence du remplissage") == "75 %"
    # une ligne ne reçoit pas de style rapide (remplissage) : refus motivé dans le menu
    format_forme(page, ids, "ligne")
    page.locator(RUBAN).get_by_role("button", name="Styles rapides", exact=True).click()
    item = page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name="Marine plein")
    assert item.is_disabled()
    page.keyboard.press("Escape")


# 5. Forme importée : affichage de son style et conservation --------------------------------------------------
def test_forme_importee_style_affiche_et_conserve(atelier):
    page, ids = atelier
    format_forme(page, ids, "importee")
    assert affiche(page, "Transparence du remplissage") == "91 %"                         # opacité importée 0,09
    choisir_couleur(page, "Couleur du contour", "#1D4274")                                 # contour ajouté : 1 pt (T05.23)
    liste(page, "Style du trait").select_option("dashed")
    enregistrer(page)
    st = style(page, ids, "importee")
    assert (st["fill"], st["fillOpacity"]) == ("#FFFFFF", 0.09)                            # style importé conservé
    assert (st["stroke"], st["strokeWidthPt"], st["strokeDash"]) == ("#1D4274", 1, "dashed")
    assert affiche(page, "Épaisseur du contour") == "1 pt"
    projet = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", ids["projet"])
    e = next(x for d in projet["slides"] for x in d["elements"] if x["elementId"] == ids["importee"])
    assert e["kind"] == "shape" and e["detection"]["origin"] == "pptx-import" and e["name"] == "Rectangle à coins arrondis 12"


# 6. Annuler / rétablir sur plusieurs modifications ----------------------------------------------------------
def test_annuler_retablir_plusieurs_modifications(atelier):
    page, ids = atelier
    depart = style(page, ids, "rect")
    format_forme(page, ids, "rect")
    choisir_couleur(page, "Remplissage", "#028282")
    autre(page, "Épaisseur du contour", "3,5")
    liste(page, "Style du trait").select_option("dotted")
    enregistrer(page)
    fin = style(page, ids, "rect")
    assert (fin["fill"], fin["strokeWidthPt"], fin["strokeDash"]) == ("#028282", 3.5, "dotted")
    for _ in range(3):
        annuler(page)
    enregistrer(page)
    assert style(page, ids, "rect") == depart
    for _ in range(3):
        annuler(page, "Control+y")
    enregistrer(page)
    assert style(page, ids, "rect") == fin


# 7. Sauvegarde, rechargement et JSON (toutes les clés de style du contrat) ----------------------------------
def test_sauvegarde_rechargement_json_complet(atelier):
    page, ids = atelier
    format_forme(page, ids, "rect")
    choisir_couleur(page, "Remplissage", "#96174B")
    autre(page, "Transparence du remplissage", "12,5")
    choisir_couleur(page, "Couleur du contour", "#344054")
    autre(page, "Épaisseur du contour", "0,25")
    liste(page, "Style du trait").select_option("dashed")
    liste(page, "Transparence du contour").select_option("0.25")
    enregistrer(page)
    attendu = {"fill": "#96174B", "fillOpacity": 0.875, "stroke": "#344054", "strokeWidthPt": 0.25, "strokeDash": "dashed",
               "strokeOpacity": 0.25}
    assert {k: style(page, ids, "rect").get(k) for k in attendu} == attendu
    recharger(page, ids)
    format_forme(page, ids, "rect")
    assert affiche(page, "Transparence du remplissage") == "12,5 %"
    assert affiche(page, "Épaisseur du contour") == "0,25 pt"
    assert affiche(page, "Transparence du contour") == "75 %"
    assert liste(page, "Style du trait").input_value() == "dashed"


# 8. Non-régression : graphiques (Personnaliser) et formes sans ancien panneau (TASK 26) ---------------------
def test_graphique_garde_personnaliser_forme_non(atelier):
    page, ids = atelier
    noeud(page, ids["graphe"]).click()
    page.locator(RUBAN).get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(RUBAN).get_by_role("button", name="Personnaliser", exact=True).click()
    page.wait_for_selector(f".dm-panel-customize[data-dm-element-id='{ids['graphe']}']")
    noeud(page, ids["rect"]).click()
    page.wait_for_function("() => !document.querySelector('.dm-panel-customize')")
    page.locator(RUBAN).get_by_role("tab", name="Accueil", exact=True).click()
    assert page.locator(RUBAN).get_by_role("button", name="Personnaliser", exact=True).count() == 0
    format_forme(page, ids, "rect")
    assert page.locator(RUBAN).get_by_role("button", name="Plus d'options", exact=True).count() == 0
    assert page.locator(RUBAN).get_by_role("button", name="Nom et description", exact=True).is_enabled()
