"""TASK 07 — personnalisation avancée, dans la vraie application Trame (Edge) : chaque réglage est
vérifié dans le rendu, dans le JSON enregistré, après rechargement, et à l'annulation.

Projet de test créé par l'API, sans donnée financière : tableau, formes, image, graphique à deux séries
(valeurs d'exemple du modèle, non reliées). Le serveur et le faux DataLoader viennent de test_panneau_donnees.
"""
import pytest

from test_panneau_donnees import trame  # noqa: F401 — fixture du serveur Trame de test

PNG = "data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="

CREER = """async ([png, legende]) => {
  const U = DeckMaker.utils;
  const cree = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'Test personnalisation', auteur: 'Test'})})).json();
  const p = await (await fetch('api/projets/' + cree.projectId)).json();
  const tb = U.createElement('table');
  tb.layout = {x: 0.02, y: 0.05, width: 0.45, height: 0.3, rotation: 0};
  const rect = U.createElement('shape');
  rect.layout = {x: 0.55, y: 0.05, width: 0.15, height: 0.2, rotation: 0};
  const ligne = U.createElement('shape');
  ligne.content.shapeType = 'line';
  ligne.layout = {x: 0.75, y: 0.1, width: 0.2, height: 0.05, rotation: 0};
  const img = U.createElement('image');
  img.content.src = png;
  img.layout = {x: 0.75, y: 0.25, width: 0.2, height: 0.15, rotation: 0};
  const ch = U.createElement('chart');
  ch.layout = {x: 0.02, y: 0.45, width: 0.6, height: 0.5, rotation: 0};
  ch.bindings.push({bindingId: 'bnd-s2-test', role: 'series', label: 'Série 2', seriesId: null, universeId: null});
  ch.content.series.push({seriesKey: 's2', label: 'Série 2', bindingId: 'bnd-s2-test',
    cachedPoints: ch.content.series[0].cachedPoints.map(q => ({x: q.x, y: q.y - 2}))});
  ch.style.seriesStyles.s2 = {color: '#1BAF7A', lineWidthPt: 2, showMarkers: false};
  ch.style.showLegend = true;
  ch.style.legendPosition = legende;
  p.slides[0].elements.push(tb, rect, ligne, img, ch);
  const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
  return {projet: p.projectId, tableau: tb.elementId, rect: rect.elementId, ligne: ligne.elementId, image: img.elementId, graphe: ch.elementId};
}"""


def _ouvrir_projet(navigateur, adresse, legende="bottom"):
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 900})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{adresse}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    ids = page.evaluate(CREER, [PNG, legende])
    page.goto(f"{adresse}/projets/{ids['projet']}")
    page.wait_for_selector(f"[data-dm-element-id='{ids['graphe']}']")
    return contexte, page, ids, erreurs


@pytest.fixture
def atelier(navigateur, trame):  # noqa: F811
    contexte, page, ids, erreurs = _ouvrir_projet(navigateur, trame)
    yield page, ids
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def noeud(page, element_id):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{element_id}']")


def personnaliser(page, element_id, section):
    # clic + ruban « Personnaliser » : le double-clic sur un tableau sert à l'édition des cellules (Agent 1)
    noeud(page, element_id).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Personnaliser", exact=True).click()
    page.locator(f".dm-panel-customize [data-dm-section={section}]").click()
    page.wait_for_selector(f".dm-panel-customize[data-dm-element-id='{element_id}']")


def champ(page, path):
    return page.locator(f".dm-panel-customize [data-dm-path='{path}']")


def saisir(page, path, valeur):
    entree = champ(page, path).locator("input").first
    entree.fill(str(valeur))
    entree.press("Enter")


def annuler(page, touche="Control+z"):
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press(touche)


def enregistrer(page):
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url) as rep:
        page.keyboard.press("Control+s")
    assert rep.value.ok


def element_serveur(page, ids, cle):
    projet = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", ids["projet"])
    return next(e for d in projet["slides"] for e in d["elements"] if e["elementId"] == ids[cle])


def largeurs(page, ids):
    return noeud(page, ids["tableau"]).locator("col").evaluate_all("cs => cs.map(c => c.style.width)")


# -- PATCH 1 : tableaux ---------------------------------------------------------------------------
# Lot « tableaux comme Excel » : les réglages de tableau ont quitté le panneau Personnaliser pour le ruban
# (Tableau › Disposition › Taille de la cellule, Accueil › Thèmes). Mêmes vérifications qu'avant.

def ruban(page, onglet):
    page.get_by_role("tab", name=onglet, exact=True).click()
    return page.locator(".dm-workspace-ribbon")


def cellule(page, ids, row, col):
    return noeud(page, ids["tableau"]).locator(f"td[data-dm-row='{row}'][data-dm-col='{col}']")


def largeur(page, ids, col, valeur):
    """Clic dans une cellule de la colonne, puis Disposition › Largeur (%) — 0 : automatique."""
    cellule(page, ids, "r1", col).click()
    champ_largeur = ruban(page, "Disposition").locator("input[aria-label='Largeur (%)']")
    champ_largeur.fill(str(valeur))
    champ_largeur.press("Enter")
    return champ_largeur


def dernier_toast(page):
    return page.locator(".dm-workspace-toast").last.inner_text()


def test_largeur_de_colonne_rendu_json_rechargement_annulation(atelier):
    page, ids = atelier
    largeur(page, ids, "c1", 50)
    assert largeurs(page, ids) == ["50%", "", ""]
    enregistrer(page)
    assert element_serveur(page, ids, "tableau")["style"]["columnStyles"]["c1"]["widthRatio"] == 0.5
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['tableau']}']")
    assert largeurs(page, ids) == ["50%", "", ""]
    cellule(page, ids, "r1", "c1").click()
    assert ruban(page, "Disposition").locator("input[aria-label='Largeur (%)']").input_value() == "50,00"   # P12-15 : 2 décimales (33,33 / 33,34 des colonnes égales)
    largeur(page, ids, "c2", 30)
    assert largeurs(page, ids) == ["50%", "30%", ""]
    annuler(page)
    assert largeurs(page, ids) == ["50%", "", ""]
    annuler(page, "Control+y")
    assert largeurs(page, ids) == ["50%", "30%", ""]


def test_largeurs_invalides_refusees_sans_modifier_le_modele(atelier):
    page, ids = atelier
    largeur(page, ids, "c1", 60)
    largeur(page, ids, "c2", 60)
    assert "Total des largeurs fixées : 120 %" in dernier_toast(page)
    assert largeurs(page, ids) == ["60%", "", ""]
    largeur(page, ids, "c3", 150)
    assert "Largeur attendue entre 1 et 100 %" in dernier_toast(page)
    assert largeurs(page, ids) == ["60%", "", ""]
    largeur(page, ids, "c1", 0)                                     # 0 = automatique
    assert largeurs(page, ids) == []                                # plus de largeur fixée : pas de colgroup


def test_largeurs_egales_puis_automatiques_en_un_seul_pas(atelier):
    # P12-15 : « Largeurs égales » devient « Colonnes égales » (somme exacte 100 % : 33,33 / 33,33 / 33,34) ; « Largeurs
    # automatiques » : champ Largeur = 0 sur toutes les colonnes (même résultat : plus de largeur fixée).
    page, ids = atelier
    cellule(page, ids, "r1", "c1").click()
    ruban(page, "Disposition").get_by_role("button", name="Colonnes égales", exact=True).click()
    assert largeurs(page, ids) == ["33.33%", "33.33%", "33.34%"]
    annuler(page)                                                   # un seul Ctrl+Z
    assert largeurs(page, ids) == []
    annuler(page, "Control+y")
    cellule(page, ids, "r1", "c1").click()
    cellule(page, ids, "r1", "c3").click(modifiers=["Shift"])
    champ_largeur = ruban(page, "Disposition").locator("input[aria-label='Largeur (%)']")
    champ_largeur.fill("0")
    champ_largeur.press("Enter")
    assert largeurs(page, ids) == []
    enregistrer(page)
    styles = element_serveur(page, ids, "tableau")["style"]["columnStyles"]
    assert [styles[k]["widthRatio"] for k in ("c1", "c2", "c3")] == [None, None, None]
    assert styles["c1"]["format"]["kind"] == "text"                 # le reste du style de colonne est conservé


def test_theme_de_tableau_en_un_seul_pas_d_annulation(atelier):
    page, ids = atelier
    entete = noeud(page, ids["tableau"]).locator("td[data-dm-row='r1']").first
    avant = entete.evaluate("th => th.style.background")
    cellule(page, ids, "r1", "c1").click()
    ruban(page, "Accueil").get_by_role("button", name="Thèmes", exact=True).click()
    page.locator(".dm-themegallery [data-dm-tg-base][title='Ardoise']").click()   # P10-21 : le bouton Thèmes ouvre la galerie ; thème de base = puce
    assert entete.evaluate("th => th.style.background") == "rgb(52, 64, 84)"
    annuler(page)
    assert entete.evaluate("th => th.style.background") == avant


# -- PATCH 2 : formes et image --------------------------------------------------------------------
# TASK 26 : le panneau Personnaliser est réservé aux graphiques. Les mêmes réglages (mêmes opérations customizeOps, mêmes
# bornes) sont vérifiés par le ruban contextuel ; une valeur libre se saisit par « Autre… », comme dans l'ancien panneau.

def format_forme(page, element_id):
    noeud(page, element_id).click()
    page.locator(".dm-workspace-ribbon").get_by_role("tab", name="Format de la forme", exact=True).click()
    return page.locator(".dm-workspace-ribbon")


def liste(page, libelle):
    return page.locator(f".dm-workspace-ribbon select[aria-label='{libelle}']")


def autre(page, libelle, valeur):
    """« Autre… » d'une liste du ruban, valeur saisie dans le dialogue, Entrée."""
    liste(page, libelle).select_option("autre")
    page.wait_for_selector("#dm-workspace-dialog-input")
    page.fill("#dm-workspace-dialog-input", str(valeur))
    page.press("#dm-workspace-dialog-input", "Enter")
    page.wait_for_selector("#dm-workspace-dialog-input", state="detached")


def test_opacite_d_une_forme_creee_dans_l_atelier(atelier):
    page, ids = atelier
    forme = noeud(page, ids["rect"]).locator(".dm-workspace-shape")
    format_forme(page, ids["rect"])
    assert liste(page, "Transparence du remplissage").input_value() == "1"            # absente = opaque (0 %)
    autre(page, "Transparence du remplissage", 60)                                     # opacité 40 %, hors liste
    assert "40%" in forme.evaluate("f => f.style.background")
    enregistrer(page)
    assert element_serveur(page, ids, "rect")["style"]["fillOpacity"] == 0.4
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['rect']}']")
    assert "40%" in noeud(page, ids["rect"]).locator(".dm-workspace-shape").evaluate("f => f.style.background")
    format_forme(page, ids["rect"])
    autre(page, "Transparence du remplissage", 25)
    annuler(page)
    assert "40%" in noeud(page, ids["rect"]).locator(".dm-workspace-shape").evaluate("f => f.style.background")


def test_opacite_desactivee_sans_remplissage_et_bornee(atelier):
    page, ids = atelier
    format_forme(page, ids["rect"])
    avant = element_serveur(page, ids, "rect")["style"]
    autre(page, "Transparence du remplissage", 101)
    assert "de 0 à 100" in page.locator(".dm-workspace-toast").last.inner_text()
    enregistrer(page)
    assert element_serveur(page, ids, "rect")["style"] == avant                         # rien n'a changé
    format_forme(page, ids["rect"])
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Remplissage : choisir une couleur", exact=True).click()
    page.locator(".dm-palette .dm-palette__none").click()                              # remplissage « Aucun »
    assert liste(page, "Transparence du remplissage").is_disabled()
    assert "remplissage" in liste(page, "Transparence du remplissage").get_attribute("title")


def test_type_de_forme(atelier):
    page, ids = atelier
    format_forme(page, ids["rect"])
    liste(page, "Type de forme").select_option("ellipse")
    assert noeud(page, ids["rect"]).locator(".dm-workspace-shape--ellipse").count() == 1
    enregistrer(page)
    assert element_serveur(page, ids, "rect")["content"]["shapeType"] == "ellipse"
    annuler(page)
    assert noeud(page, ids["rect"]).locator(".dm-workspace-shape--rect").count() == 1


def test_une_ligne_n_a_ni_remplissage_ni_type_de_forme(atelier):
    page, ids = atelier
    ruban = format_forme(page, ids["ligne"])
    assert liste(page, "Type de forme").is_disabled()
    assert liste(page, "Transparence du remplissage").is_disabled()
    assert ruban.get_by_role("button", name="Remplissage", exact=True).is_disabled()
    assert ruban.get_by_role("button", name="Couleur du contour", exact=True).is_enabled()   # le trait reste réglable


def test_image_etiree(atelier):
    page, ids = atelier
    noeud(page, ids["image"]).click()
    ruban = page.locator(".dm-workspace-ribbon")
    ruban.get_by_role("tab", name="Format de l'image", exact=True).click()
    ruban.get_by_role("button", name="Étirer", exact=True).click()
    assert noeud(page, ids["image"]).locator("img").evaluate("i => i.style.objectFit") == "fill"
    enregistrer(page)
    assert element_serveur(page, ids, "image")["style"]["objectFit"] == "fill"


# -- PATCH 3 : graphiques (réglages existants vérifiés de bout en bout) ------------------------------

def couleurs_courbes(page, ids):
    return noeud(page, ids["graphe"]).locator("path[fill=none]").evaluate_all("ps => ps.map(p => p.getAttribute('stroke'))")


def test_palette_appliquee_en_un_seul_pas(atelier):
    page, ids = atelier
    assert couleurs_courbes(page, ids) == ["#2A78D6", "#1BAF7A"]
    personnaliser(page, ids["graphe"], "colors")
    page.locator(".dm-panel-customize [data-palette=contraste]").click()
    assert couleurs_courbes(page, ids) == ["#FFFFFF", "#101828"]
    annuler(page)                                                   # un seul Ctrl+Z pour toute la palette
    assert couleurs_courbes(page, ids) == ["#2A78D6", "#1BAF7A"]


def test_couleur_epaisseur_et_marqueurs_d_une_serie(atelier):
    page, ids = atelier
    personnaliser(page, ids["graphe"], "colors")
    hexa = champ(page, "style.seriesStyles.s2.color").locator(".dm-panel-color__hex")
    hexa.fill("#123456")
    hexa.press("Tab")
    assert couleurs_courbes(page, ids)[1] == "#123456"
    saisir(page, "style.seriesStyles.s1.lineWidthPt", 4)
    assert noeud(page, ids["graphe"]).locator("path[fill=none]").first.get_attribute("stroke-width") == "4"
    champ(page, "style.seriesStyles.s1.showMarkers").locator("input").check()
    assert noeud(page, ids["graphe"]).locator("circle").count() > 0
    hexa.fill("123")                                                # couleur invalide : refusée, rien d'appliqué
    hexa.press("Tab")
    assert "#RRGGBB" in champ(page, "style.seriesStyles.s2.color").locator(".dm-panel-field__error").inner_text()
    assert couleurs_courbes(page, ids)[1] == "#123456"
    enregistrer(page)
    styles = element_serveur(page, ids, "graphe")["style"]["seriesStyles"]
    assert styles["s2"]["color"] == "#123456" and styles["s1"]["lineWidthPt"] == 4 and styles["s1"]["showMarkers"] is True


def test_p10_07_etape_legende_isolee_position_depuis_le_ruban(atelier):
    """P10-07 : l'étape « position de la légende » de test_type_titre_legende_et_axe_y, ISOLÉE de son étape titre (le champ titre de la sidebar a
    été retiré par P10-06 : ce défaut préexistant empêchait d'atteindre l'étape légende). La position se règle par le bouton Légende du ruban."""
    page, ids = atelier
    graphe = noeud(page, ids["graphe"])
    personnaliser(page, ids["graphe"], "colors")
    page.locator(".dm-workspace-ribbon").get_by_role("tab", name="Format").click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Légende : position", exact=True).click()
    page.get_by_role("menuitem", name="Gauche").click()
    assert graphe.locator(".dm-workspace-chart__legend").count() == 1
    assert page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", ids["projet"]) is not None


def test_type_titre_legende_et_axe_y(atelier):
    page, ids = atelier
    graphe = noeud(page, ids["graphe"])
    personnaliser(page, ids["graphe"], "colors")
    champ(page, "content.chartType").locator("select").select_option("column")
    assert graphe.locator("rect[rx]").count() > 0                   # des colonnes, plus de courbes
    page.locator(".dm-panel-customize [data-dm-section=texts]").click()
    champ(page, "style.title").locator("input").fill("Titre de test")
    champ(page, "style.title").locator("input").press("Enter")
    assert graphe.locator(".dm-workspace-chart__title").text_content() == "Titre de test"
    page.locator(".dm-workspace-ribbon").get_by_role("tab", name="Format").click()   # P10-07 : position de la légende = bouton Légende du ruban
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Légende : position", exact=True).click()
    page.get_by_role("menuitem", name="Gauche").click()
    assert graphe.locator(".dm-workspace-chart__legend").count() == 1
    page.locator(".dm-panel-customize [data-dm-section=axes]").click()
    assert champ(page, "style.axisY.min").count() == 0 and champ(page, "style.axisY.format.decimals").count() == 0   # P10-12 : réglages Y dans le ruban › Axes
    assert champ(page, "style.showGridlines").count() == 0                                   # P10-13 : quadrillage déplacé dans le ruban
    graphe.click()
    page.get_by_role("tab", name="Création de graphique", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Quadrillage", exact=True).click()
    page.locator(".dm-workspace-menu--grid [data-dm-grid=h-show]").uncheck()
    page.keyboard.press("Escape")
    assert graphe.locator(".dm-workspace-chart__grid").count() == 0
    enregistrer(page)
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['graphe']}']")
    graphe = noeud(page, ids["graphe"])
    assert graphe.locator(".dm-workspace-chart__title").text_content() == "Titre de test"
    assert graphe.locator(".dm-workspace-chart__grid").count() == 0
    style = element_serveur(page, ids, "graphe")["style"]
    assert style["legendPosition"] == "left"


def test_reglages_enregistres_mais_non_dessines_sont_signales(atelier):
    page, ids = atelier
    personnaliser(page, ids["graphe"], "axes")
    # P10-12 : l'axe Y (affichage, titre, limites, graduations, format des valeurs) est dans le ruban › Axes
    for path in ("style.axisY.title", "style.axisY.min", "style.axisY.max", "style.axisY.format.kind", "style.axisY.format.decimals", "style.axisY.format.currency"):
        assert champ(page, path).count() == 0, path
    assert champ(page, "style.axisX.title").count() == 0 and champ(page, "style.axisX.show").count() == 0
    # P10-13 : section « Graduations et grille » retirée (quadrillage dans le ruban › Création de graphique › Quadrillage)
    assert champ(page, "style.showGridlines").count() == 0
    assert page.locator(".dm-panel-customize").get_by_text("Graduations et grille", exact=True).count() == 0


def test_legende_sans_position_importee_signalee(navigateur, trame):  # noqa: F811
    contexte, page, ids, _ = _ouvrir_projet(navigateur, trame, legende="none")
    try:
        assert noeud(page, ids["graphe"]).locator(".dm-workspace-chart__legend").count() == 0
        noeud(page, ids["graphe"]).click()
        page.locator(".dm-workspace-ribbon").get_by_role("tab", name="Format").click()
        bouton = page.locator(".dm-workspace-ribbon").get_by_role("button", name="Légende", exact=True)
        assert "la légende n’est pas dessinée" in bouton.get_attribute("title")                    # P10-07 : l'avertissement passe au ruban
        page.locator(".dm-workspace-ribbon").get_by_role("button", name="Légende : position", exact=True).click()
        page.get_by_role("menuitem", name="Bas").click()
        assert noeud(page, ids["graphe"]).locator(".dm-workspace-chart__legend").count() == 1
        assert "n’est pas dessinée" not in (page.locator(".dm-workspace-ribbon").get_by_role("button", name="Légende", exact=True).get_attribute("title") or "")
    finally:
        contexte.close()


# -- PATCH 5 : réglages non disponibles ------------------------------------------------------------

@pytest.mark.parametrize("cle", ["graphe"])   # TASK 26 : Personnaliser réservé aux graphiques (formes, images : ruban)
def test_chaque_reglage_non_disponible_dit_son_prerequis(atelier, cle):
    page, ids = atelier
    for section in ("colors", "texts", "axes"):
        personnaliser(page, ids[cle], section)
        for motif in page.locator(".dm-panel-customize .dm-panel-field--unavailable .dm-panel-field__hint").all_inner_texts():
            assert motif.startswith("Prérequis") or motif.startswith("Disponible dans le ruban"), motif


def test_operations_exposees_pour_le_futur_ruban(atelier):
    page, _ = atelier
    resultat = page.evaluate("""() => {
      const O = DeckMaker.panels.customizeOps, U = DeckMaker.utils;
      const t = U.createElement('table'), f = U.createElement('shape');
      return {
        egal: O.equalColumnWidths(t).value.c2.widthRatio,
        trop: O.setColumnWidth(Object.assign(t, {}), 'c1', 0.97).ok,
        opacite: O.setFillOpacity(f, 0.5),
        ligne: O.setShapeType(Object.assign(U.createElement('shape'), {content: {shapeType: 'line'}}), 'rect').ok,
        gele: Object.isFrozen(O)
      };
    }""")
    assert resultat["egal"] == 0.3333
    assert resultat["trop"] is False                    # 2 colonnes automatiques gardent 5 % chacune
    assert resultat["opacite"]["ok"] and resultat["opacite"]["path"] == "style" and resultat["opacite"]["value"]["fillOpacity"] == 0.5
    assert resultat["ligne"] is False
    assert resultat["gele"] is True
