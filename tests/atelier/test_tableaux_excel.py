"""Tableaux « comme Excel » — sélection de cellules sur la slide et mise en forme par le ruban (Edge, vraie application).

Un clic sélectionne une cellule, Maj + clic ou glisser une plage, Ctrl + clic une plage de plus ; le double-clic édite.
Le ruban (Accueil, Accueil, Disposition) vise la sélection ; Échap ou la poignée de déplacement : tout le
tableau. Chaque scénario vérifie le rendu, le JSON enregistré, l'annulation et que valeurs, identifiants et liaisons
financières restent intacts. Données synthétiques du banc TASK 07 : la cellule r1/c2 (4,2) est reliée à une série
fictive du faux DataLoader.
"""
import pytest

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import enregistrer, noeud
from test_task07_avance import atelier, el_serveur, relier, serveur, td, valeurs_et_liaisons  # noqa: F401
from aides_ruban import choisir_couleur

RUBAN = ".dm-workspace-ribbon"


def th(page, col):
    return noeud(page, "el-tab").locator(f"td[data-dm-row='r0'][data-dm-col='{col}']")


def selection(page):
    """(row, col) des cellules marquées sélectionnées sur la slide, et la cellule active."""
    return page.evaluate("""() => {
      const n = document.querySelector(".dm-workspace-slide [data-dm-element-id='el-tab']");
      const ref = c => (c.getAttribute('data-dm-row') || 'h') + '/' + c.getAttribute('data-dm-col');
      const act = n.querySelector('.dm-workspace-cell--active');
      return {cells: [...n.querySelectorAll('.dm-workspace-cell--selected')].map(ref).sort(), active: act ? ref(act) : null};
    }""")


def statut(page):
    return page.locator(".dm-workspace-statusbar__sel").inner_text()


def onglet(page, nom):
    page.locator(RUBAN).get_by_role("tab", name=nom, exact=True).click()   # le panneau a aussi un onglet « Disposition »


def bouton(page, nom):
    return page.locator(RUBAN).get_by_role("button", name=nom, exact=True)


def menu(page, libelle):
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name=libelle, exact=True).click()


def styles_cellules(e):
    return e["style"].get("cellStyles", {})


def plage_r1c1_r2c2(page):
    td(page, "r1", "c1").click()
    td(page, "r2", "c2").click(modifiers=["Shift"])


# -- 1. Un clic = une cellule ; double-clic = édition ---------------------------------------------------

def test_clic_selectionne_une_cellule_double_clic_edite(atelier):
    page, pid = atelier
    td(page, "r2", "c1").click()
    assert selection(page) == {"cells": ["r2/c1"], "active": "r2/c1"}
    assert "Cellules A3 (1)" in statut(page)
    td(page, "r3", "c3").click()
    assert selection(page) == {"cells": ["r3/c3"], "active": "r3/c3"}, "un nouveau clic remplace la sélection"
    td(page, "r2", "c1").dblclick()
    assert td(page, "r2", "c1").get_attribute("contenteditable") in ("true", "plaintext-only")
    page.keyboard.press("Control+a")
    page.keyboard.type("ZZ Monétaire")
    page.keyboard.press("Enter")
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab")["content"]["rows"][2]["cells"]["c1"]["value"] == "ZZ Monétaire"
    assert selection(page)["active"] == "r2/c1", "la cellule reste sélectionnée après la saisie"


# -- 2. Plages : Maj + clic, glisser, Ctrl + clic -----------------------------------------------------

def test_plages_maj_clic_glisser_et_ctrl_clic(atelier):
    page, _ = atelier
    plage_r1c1_r2c2(page)
    assert selection(page)["cells"] == ["r1/c1", "r1/c2", "r2/c1", "r2/c2"]
    assert selection(page)["active"] == "r1/c1", "comme Excel : la cellule active reste l'ancre"
    assert "Cellules A2:B3 (4)" in statut(page)
    # glisser de l'en-tête « Perf. » jusqu'à r3/c3
    a, b = th(page, "c2").bounding_box(), td(page, "r3", "c3").bounding_box()
    page.mouse.move(a["x"] + a["width"] / 2, a["y"] + a["height"] / 2)
    page.mouse.down()
    page.mouse.move(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2, steps=8)
    page.mouse.up()
    assert selection(page)["cells"] == sorted(["r0/c2", "r0/c3", "r1/c2", "r1/c3", "r2/c2", "r2/c3", "r3/c2", "r3/c3"])
    # Ctrl + clic : une plage de plus, sans perdre la première
    td(page, "r3", "c1").click(modifiers=["Control"])
    sel = selection(page)
    assert "r3/c1" in sel["cells"] and len(sel["cells"]) == 9 and sel["active"] == "r3/c1"
    assert "B1:C4 ; A4" in statut(page)


# -- 3. Ruban Accueil sur une plage : police, couleurs, remplissage, alignement -----------------------------

def test_ruban_accueil_sur_la_plage_sans_toucher_valeurs_ni_liaisons(atelier):
    page, pid = atelier
    avant = valeurs_et_liaisons(el_serveur(page, pid, "el-tab"))
    ids_avant = [b["bindingId"] for b in el_serveur(page, pid, "el-tab")["bindings"]]
    plage_r1c1_r2c2(page)   # contient la cellule reliée r1/c2
    onglet(page, "Accueil")
    bouton(page, "Gras").click()
    bouton(page, "Italique").click()
    page.locator(f"{RUBAN} select[aria-label='Taille (pt)']").select_option("14")
    choisir_couleur(page, "Couleur du texte", "#96174b")
    choisir_couleur(page, "Remplissage", "#ffeeaa")
    bouton(page, "Centrer").click()
    # rendu : seules les 4 cellules changent
    assert td(page, "r1", "c2").evaluate("n => getComputedStyle(n).fontWeight") == "700"
    assert td(page, "r3", "c3").evaluate("n => getComputedStyle(n).fontWeight") in ("400", "normal")
    assert td(page, "r2", "c2").evaluate("n => n.style.background").startswith("rgb(255, 238, 170)")
    assert bouton(page, "Gras").get_attribute("aria-pressed") == "true"
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    attendu = {"bold": True, "italic": True, "fontSizePt": 14, "color": "#96174B", "background": "#FFEEAA", "align": "center"}
    for r in ("r1", "r2"):
        for c in ("c1", "c2"):
            assert styles_cellules(e)[r][c] == attendu
    assert "r3" not in styles_cellules(e) and "c3" not in styles_cellules(e)["r1"]
    assert valeurs_et_liaisons(e) == avant, "valeurs et liaisons financières intactes"
    assert [b["bindingId"] for b in e["bindings"]] == ids_avant, "identifiants des liaisons intacts"
    assert e["style"]["fontSizePt"] == 11 and e["style"]["bodyColor"] == "#101828", "le style du tableau ne change pas"


# -- 4. Annuler / Rétablir, enregistrement et rechargement ---------------------------------------------------

def test_annuler_retablir_et_rechargement(atelier):
    page, pid = atelier
    plage_r1c1_r2c2(page)
    onglet(page, "Accueil")
    choisir_couleur(page, "Remplissage", "#dce6f5")
    bouton(page, "Souligné").click()
    page.keyboard.press("Control+z")   # le ruban garde le focus : Ctrl+Z vient du document
    td(page, "r1", "c1").click()
    page.keyboard.press("Control+z")
    assert td(page, "r1", "c1").evaluate("n => n.style.background") == "", "deux pas d'annulation : tout est revenu"
    page.keyboard.press("Control+y")
    assert td(page, "r1", "c1").evaluate("n => n.style.background").startswith("rgb(220, 230, 245)")
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab']")
    assert td(page, "r2", "c2").evaluate("n => n.style.background").startswith("rgb(220, 230, 245)")
    assert el_serveur(page, pid, "el-tab")["style"]["cellStyles"]["r1"]["c1"] == {"background": "#DCE6F5"}


# -- 5. Bordures et casse sur la plage ---------------------------------------------------------------------

def test_bordures_et_casse_sur_la_plage(atelier):
    page, pid = atelier
    plage_r1c1_r2c2(page)
    onglet(page, "Accueil")
    bouton(page, "Style des bordures").click()
    menu(page, "Épaisseur : 2 pt")
    bouton(page, "Bordures").click()
    menu(page, "Bordure extérieure")
    enregistrer(page)
    cs = styles_cellules(el_serveur(page, pid, "el-tab"))
    trait = {"widthPt": 2, "dash": "solid", "color": "#1D2939"}
    assert cs["r1"]["c1"]["borders"] == {"top": trait, "left": trait}
    assert cs["r2"]["c2"]["borders"] == {"right": trait, "bottom": trait}
    td(page, "r1", "c1").click()
    bouton(page, "Modifier la casse").click()
    menu(page, "MAJUSCULES")
    enregistrer(page)
    rows = el_serveur(page, pid, "el-tab")["content"]["rows"]
    assert rows[1]["cells"]["c1"]["value"] == "ZZ ACTIONS" and rows[2]["cells"]["c1"]["value"] == "ZZ Crédit", "seule la cellule active change"


# -- 6. Formats de nombre (colonnes de la sélection) ---------------------------------------------------------

def test_format_de_nombre_sur_les_colonnes_de_la_selection(atelier):
    page, pid = atelier
    avant = valeurs_et_liaisons(el_serveur(page, pid, "el-tab"))
    th(page, "c2").click()                                                   # colonne entière (contrat v1.5)
    td(page, "r3", "c2").click(modifiers=["Shift"])
    onglet(page, "Accueil")
    page.locator(f"{RUBAN} select[aria-label='Format de nombre']").select_option("percent")
    bouton(page, "Ajouter une décimale").click()
    bouton(page, "Ajouter une décimale").click()
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert e["style"]["columnStyles"]["c2"]["format"] == {"kind": "percent", "decimals": 3, "currency": None}   # D2 : 1 + 2 clics
    assert e["style"]["columnStyles"]["c1"]["format"]["kind"] == "text", "les autres colonnes ne changent pas"
    assert valeurs_et_liaisons(e) == avant
    assert "%" in td(page, "r2", "c2").inner_text()
    page.locator(f"{RUBAN} select[aria-label='Format de nombre']").select_option("currency")
    page.locator(f"{RUBAN} select[aria-label='Devise']").select_option("USD")
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab")["style"]["columnStyles"]["c2"]["format"] == {"kind": "currency", "decimals": 3, "currency": "USD"}   # D2 : précision numérique conservée


# -- 7. Disposition : structure, fusion, hauteur et largeur sur la sélection -------------------------------------

def test_disposition_fusion_hauteur_largeur_et_structure(atelier):
    page, pid = atelier
    td(page, "r3", "c1").click()
    td(page, "r3", "c3").click(modifiers=["Shift"])
    onglet(page, "Disposition")
    bouton(page, "Fusionner les cellules").click()
    hauteur = page.locator(f"{RUBAN} input[aria-label='Hauteur (pt)']")
    hauteur.fill("30")
    hauteur.press("Enter")
    td(page, "r1", "c3").click()
    largeur = page.locator(f"{RUBAN} input[aria-label='Largeur (%)']")
    largeur.fill("40")
    largeur.press("Enter")
    td(page, "r2", "c2").click()
    page.locator(RUBAN).get_by_role("button", name="Insérer une ligne en dessous").click()
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert e["content"]["merges"] == [{"rowKey": "r3", "columnKey": "c1", "rowSpan": 1, "colSpan": 3}]
    assert e["style"]["rowStyles"]["r3"]["heightPt"] == 30
    assert e["style"]["columnStyles"]["c3"]["widthRatio"] == 0.4
    assert [r["rowKey"] for r in e["content"]["rows"]] == ["r0", "r1", "r2", "r4", "r3"], "ligne insérée sous la cellule active"
    assert any(b["seriesId"] for b in e["bindings"]), "la liaison reliée est conservée"


# -- 8. Clavier : flèches, Maj + flèches, frappe, Suppr ------------------------------------------------------------

def test_clavier_comme_excel(atelier):
    page, pid = atelier
    td(page, "r1", "c1").click()
    page.keyboard.press("ArrowRight")
    page.keyboard.press("ArrowDown")
    assert selection(page)["active"] == "r2/c2"
    page.keyboard.press("Shift+ArrowUp")
    page.keyboard.press("Shift+ArrowLeft")
    assert selection(page)["cells"] == ["r1/c1", "r1/c2", "r2/c1", "r2/c2"]
    page.keyboard.press("Delete")   # r1/c2 est reliée : conservée
    enregistrer(page)
    rows = el_serveur(page, pid, "el-tab")["content"]["rows"]
    assert rows[1]["cells"]["c2"]["value"] == 4.2, "la cellule reliée n'est jamais vidée"
    assert rows[1]["cells"]["c1"]["value"] == "" and rows[2]["cells"]["c2"]["value"] == ""
    page.keyboard.press("Tab")   # de r2/c2 (cellule active) vers r2/c3
    page.keyboard.type("Note A")   # la frappe ouvre la saisie, comme Excel
    page.keyboard.press("Enter")
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab")["content"]["rows"][2]["cells"]["c3"]["value"] == "Note A"
    page.keyboard.press("Escape")
    assert "Aucune sélection" in statut(page)   # TASK 12 : Échap désélectionne, il ne vise plus le tableau entier


# -- 9. Tableau entier : Échap et poignée de déplacement ------------------------------------------------------------

def test_tableau_entier_par_echap_et_poignee_de_deplacement(atelier):
    page, pid = atelier
    x0 = el_serveur(page, pid, "el-tab")["layout"]["x"]
    td(page, "r2", "c1").click()
    td(page, "r2", "c1").click(modifiers=["Alt"])   # TASK 12 : Alt + clic (Échap ne vise plus le tableau entier)
    assert selection(page)["cells"] == []
    onglet(page, "Accueil")
    bouton(page, "Gras").click()   # tout le tableau, comme avant ce lot
    poignee = noeud(page, "el-tab").locator(".dm-workspace-handle--move")
    b = poignee.bounding_box()
    page.mouse.move(b["x"] + 9, b["y"] + 9)
    page.mouse.down()
    page.mouse.move(b["x"] + 89, b["y"] + 9, steps=6)
    page.mouse.up()
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert e["layout"]["x"] > x0 + 0.02, "le tableau a été déplacé par sa poignée"
    corps = [e["style"]["cellStyles"][r][c]["bold"] for r in ("r1", "r2", "r3") for c in ("c1", "c2", "c3")]
    assert all(corps), "Gras sur tout le tableau"


# -- 10. Panneau droit : données uniquement pour les tableaux ----------------------------------------------------

def test_panneau_donnees_unique_pour_un_tableau(atelier):
    """Retour utilisateur du 20/10 : pour un tableau, panneau Données SEUL (ni onglet ni bouton Personnaliser, aucun
    « Non applicable »), nom et description modifiables dans Données ; les autres objets gardent leur interface."""
    page, pid = atelier
    avant = valeurs_et_liaisons(el_serveur(page, pid, "el-tab"))
    td(page, "r1", "c1").click()
    onglet(page, "Accueil")
    assert bouton(page, "Personnaliser").count() == 0, "pas de bouton Personnaliser pour un tableau"
    bouton(page, "Données").click()
    panneau = page.locator(".dm-workspace-panel")
    assert not page.locator("[data-ref=panelTabs]").is_visible(), "pas d'onglets Données / Personnaliser"
    assert page.locator(".dm-panel-customize").count() == 0
    assert "Non applicable" not in panneau.inner_text() and "se fait dans le ruban" not in panneau.inner_text()
    assert panneau.locator(".dm-tdp .dm-tdp-cell[data-cell]").count() >= 1, "liaisons toujours gérées (sidebar V3, phase 5)"
    nom = panneau.locator("[data-dm-ident=name]")
    nom.fill("Tableau des fonds")
    nom.press("Tab")
    panneau.locator(".dm-tdp-identity summary").click()            # phase 5 : description repliable
    desc = panneau.locator("[data-dm-ident=description]")
    desc.fill("Performance mensuelle (test)")
    desc.press("Tab")
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert e["name"] == "Tableau des fonds" and e["description"] == "Performance mensuelle (test)"
    assert valeurs_et_liaisons(e) == avant, "valeurs et liaisons intactes"
    # Personnaliser demandé par le clavier ou un menu : le panneau reste Données
    noeud(page, "el-tab").click(button="right")
    assert page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name="Ouvrir Personnaliser").count() == 0
    page.keyboard.press("Escape")
    # un graphique garde son interface : onglets et bouton Personnaliser
    noeud(page, "el-courbe").click()
    onglet(page, "Accueil")
    bouton(page, "Personnaliser").click()
    assert page.locator("[data-ref=panelTabs]").is_visible() and page.locator(".dm-panel-customize").count() == 1
    td(page, "r2", "c2").click()                        # retour au tableau : Données seul, de nouveau
    assert not page.locator("[data-ref=panelTabs]").is_visible() and page.locator(".dm-panel-customize").count() == 0


# -- 11. Le ruban ne déborde pas, tableau sélectionné, aux trois résolutions --------------------------------------

@pytest.mark.parametrize("largeur", [1366, 1440, 1920])   # résolutions de référence du ruban (lot Codex)
def test_ruban_sans_debordement_avec_un_tableau(atelier, largeur):
    page, _ = atelier
    page.set_viewport_size({"width": largeur, "height": 900})
    td(page, "r1", "c1").click()
    for nom in ("Accueil", "Disposition"):
        onglet(page, nom)
        deborde = page.evaluate("""() => { const b = document.querySelector('.dm-workspace-ribbon__body');
          return b.scrollWidth - b.clientWidth; }""")
        assert deborde <= 1, f"{nom} : {deborde} px de débordement à {largeur} px"


# -- 12. Cellules fusionnées : unité logique, jamais de demi-fusion ------------------------------------------------

def test_plage_qui_traverse_une_fusion_est_elargie_sans_double_application(atelier):
    page, pid = atelier
    td(page, "r3", "c2").click()
    td(page, "r3", "c3").click(modifiers=["Shift"])
    onglet(page, "Disposition")
    bouton(page, "Fusionner les cellules").click()   # r3/c2:c3 fusionnées (cellules vides)
    td(page, "r2", "c2").click()
    td(page, "r3", "c2").click(modifiers=["Shift"])   # la plage touche la fusion : elle s'étend à la colonne c3
    assert selection(page)["cells"] == ["r2/c2", "r2/c3", "r3/c2"]
    assert "Cellules B3:C4 (3)" in statut(page)
    onglet(page, "Accueil")
    bouton(page, "Gras").click()
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert e["content"]["merges"] == [{"rowKey": "r3", "columnKey": "c2", "rowSpan": 1, "colSpan": 2}], "fusion intacte"
    assert e["style"]["cellStyles"]["r3"] == {"c2": {"bold": True}}, "la cellule couverte ne reçoit rien"
    assert e["style"]["cellStyles"]["r2"] == {"c2": {"bold": True}, "c3": {"bold": True}}
    page.keyboard.press("Escape")
    td(page, "r3", "c1").click()
    page.keyboard.press("ArrowRight")   # flèche vers la fusion : sa cellule d'origine
    assert selection(page)["active"] == "r3/c2"
    page.keyboard.press("ArrowRight")   # bord droit : la fusion occupe c2:c3, rien au-delà
    assert selection(page)["active"] == "r3/c2"


# -- 13. Niveaux de sélection : clic hors tableau, ruban, plusieurs objets ---------------------------------------------

def test_niveaux_de_selection_sans_ambiguite(atelier):
    page, _ = atelier
    plage_r1c1_r2c2(page)
    onglet(page, "Accueil")   # le focus quitte la slide : la plage reste
    page.locator(f"{RUBAN} select[aria-label='Taille (pt)']").focus()
    assert len(selection(page)["cells"]) == 4, "clic sur le ruban : sélection conservée"
    noeud(page, "el-pie").click()
    assert selection(page)["cells"] == [] and "Cellules" not in statut(page), "autre objet : plus de cellules"
    td(page, "r1", "c1").click(modifiers=["Control"])   # Ctrl + clic sur le tableau : sélection de plusieurs OBJETS
    assert "2 objets sélectionnés" in statut(page) and selection(page)["cells"] == []
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    assert "Aucune sélection" in statut(page)


# -- 14. États mixtes, et une propriété sans toucher aux autres --------------------------------------------------------

def test_etat_mixte_puis_taille_imposee_a_toute_la_plage(atelier):
    page, pid = atelier
    tailles = {("r1", "c1"): "9", ("r1", "c2"): "12", ("r2", "c1"): "16", ("r2", "c2"): "20"}
    onglet(page, "Accueil")
    for (r, c), t in tailles.items():
        td(page, r, c).click()
        page.locator(f"{RUBAN} select[aria-label='Taille (pt)']").select_option(t)
    td(page, "r1", "c1").click()
    bouton(page, "Gras").click()
    choisir_couleur(page, "Couleur du texte", "#028282")
    plage_r1c1_r2c2(page)
    assert bouton(page, "Gras").get_attribute("aria-pressed") == "mixed", "gras sur une seule cellule sur quatre"
    assert page.locator(f"{RUBAN} select[aria-label='Taille (pt)']").input_value() == "", "quatre tailles : aucune affichée"
    page.locator(f"{RUBAN} select[aria-label='Taille (pt)']").select_option("14")
    enregistrer(page)
    cs = el_serveur(page, pid, "el-tab")["style"]["cellStyles"]
    assert [cs[r][c]["fontSizePt"] for (r, c) in tailles] == [14, 14, 14, 14]
    assert cs["r1"]["c1"] == {"fontSizePt": 14, "bold": True, "color": "#028282"}, "gras et couleur conservés"
    assert cs["r2"]["c2"] == {"fontSizePt": 14}
    bouton(page, "Gras").click()   # état mixte + clic : gras imposé à toute la plage
    enregistrer(page)
    cs = el_serveur(page, pid, "el-tab")["style"]["cellStyles"]
    assert all(cs[r][c]["bold"] is True for (r, c) in tailles)


# -- 15. Police PAR CELLULE (contrat v1.3) ; tableau entier : police du tableau, surcharges retirées -----------------------

def test_police_par_cellule_puis_police_du_tableau(atelier):
    page, pid = atelier
    avant = valeurs_et_liaisons(el_serveur(page, pid, "el-tab"))
    td(page, "r1", "c2").click()                       # cellule RELIÉE
    td(page, "r2", "c2").click(modifiers=["Shift"])
    onglet(page, "Accueil")
    police = page.locator(f"{RUBAN} select[aria-label='Police']")
    police.select_option("Georgia")
    assert "Georgia" in td(page, "r1", "c2").evaluate("n => n.style.fontFamily")
    assert "Georgia" not in td(page, "r1", "c1").evaluate("n => getComputedStyle(n).fontFamily"), "hors sélection : inchangée"
    td(page, "r1", "c1").click()
    td(page, "r1", "c2").click(modifiers=["Shift"])
    assert police.input_value() == "", "deux polices dans la plage : aucune affichée (état mixte)"
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert e["style"]["cellStyles"]["r1"]["c2"] == {"fontFamily": "Georgia"} and e["style"]["cellStyles"]["r2"]["c2"] == {"fontFamily": "Georgia"}
    assert e["style"]["fontFamily"] == "Calibri", "la police du tableau ne change pas"
    assert valeurs_et_liaisons(e) == avant, "cellule reliée : valeur et liaison intactes"
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab'] td")
    assert "Georgia" in td(page, "r2", "c2").evaluate("n => n.style.fontFamily"), "rendu après rechargement"
    td(page, "r1", "c1").click()
    td(page, "r1", "c1").click(modifiers=["Alt"])      # tableau entier : police du tableau, surcharges retirées
    onglet(page, "Accueil")
    page.locator(f"{RUBAN} select[aria-label='Police']").select_option("Verdana")
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert e["style"]["fontFamily"] == "Verdana" and e["style"]["cellStyles"] == {"r0": {c: {"format": {"kind": "text", "decimals": 0, "currency": None}} for c in ("c1", "c2", "c3")}}
    assert valeurs_et_liaisons(e) == avant


# -- 19. Style de LIGNE entière (restauré) : fond, texte, gras des lignes de la sélection -----------------------------------

def test_style_de_ligne_entiere_sur_ligne_reliee(atelier):
    page, pid = atelier
    initial = el_serveur(page, pid, "el-tab")
    avant = valeurs_et_liaisons(initial)
    td(page, "r1", "c2").click()                       # ligne r1 : contient la cellule reliée
    onglet(page, "Disposition")
    choisir_couleur(page, "Remplissage de la ligne", "#f2f4f7")
    choisir_couleur(page, "Texte de la ligne", "#1d4274")
    bouton(page, "Ligne en gras").click()
    for col in ("c1", "c2", "c3"):                     # toute la ligne, pas seulement la cellule cliquée
        assert td(page, "r1", col).evaluate("n => n.style.background").startswith("rgb(242, 244, 247)"), col
        assert td(page, "r1", col).evaluate("n => n.style.fontWeight") == "700", col
    assert td(page, "r2", "c1").evaluate("n => n.style.background") == "", "les autres lignes ne changent pas"
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert e["style"]["rowStyles"] == {"r0": {"background": "#1D4274", "color": "#FFFFFF", "bold": True, "heightPt": 17.95}, "r1": {"background": "#F2F4F7", "color": "#1D4274", "bold": True}}
    assert e["style"]["cellStyles"] == initial["style"]["cellStyles"], "aucun style de cellule écrit"
    assert valeurs_et_liaisons(e) == avant
    page.keyboard.press("Control+z")                   # un pas par commande
    assert td(page, "r1", "c1").evaluate("n => n.style.fontWeight") in ("", "400")
    page.keyboard.press("Control+y")
    td(page, "r1", "c1").click()
    td(page, "r2", "c1").click(modifiers=["Shift"])    # deux lignes : r2 sans style, r1 stylée → état mixte
    assert bouton(page, "Ligne en gras").get_attribute("aria-pressed") == "mixed"
    bouton(page, "Effacer le style de la ligne").click()
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab")["style"]["rowStyles"] == initial["style"]["rowStyles"]


# -- 20. Alignement par DÉFAUT d'une colonne (restauré) ----------------------------------------------------------------------

def test_alignement_par_defaut_de_colonne(atelier):
    page, pid = atelier
    avant = valeurs_et_liaisons(el_serveur(page, pid, "el-tab"))
    td(page, "r2", "c2").click()
    onglet(page, "Disposition")
    bouton(page, "Colonne alignée à droite").click()
    for row in ("r1", "r2", "r3"):
        assert td(page, row, "c2").evaluate("n => n.style.textAlign") == "right", row
    assert td(page, "r1", "c1").evaluate("n => n.style.textAlign") == "left", "autre colonne inchangée"
    assert bouton(page, "Colonne alignée à droite").get_attribute("aria-pressed") == "true"
    onglet(page, "Accueil")                            # une cellule alignée à part garde son alignement (priorité § 6.3)
    td(page, "r3", "c2").click()
    bouton(page, "Centrer").click()
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert e["style"]["columnStyles"]["c2"]["align"] == "right" and e["style"]["columnStyles"]["c1"]["align"] == "left"
    assert e["style"]["columnStyles"]["c2"]["format"] == {"kind": "text", "decimals": 0, "currency": None}, "format conservé"
    assert e["style"]["cellStyles"] == {"r0": {c: {"format": {"kind": "text", "decimals": 0, "currency": None}} for c in ("c1", "c2", "c3")}, "r3": {"c2": {"align": "center"}}}
    assert valeurs_et_liaisons(e) == avant
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab'] td")
    assert td(page, "r1", "c2").evaluate("n => n.style.textAlign") == "right" and td(page, "r3", "c2").evaluate("n => n.style.textAlign") == "center"


# -- 16. Cellule reliée : style conservé quand la donnée est actualisée, éléments voisins intacts --------------------------

def test_style_conserve_apres_actualisation_de_la_donnee_reliee(atelier):
    page, pid = atelier
    autres_avant = [e for d in serveur(page, pid)["slides"] for e in d["elements"] if e["elementId"] != "el-tab"]
    td(page, "r2", "c2").click()   # cellule libre (1,1), liaison b-r2-c2 non reliée
    onglet(page, "Accueil")
    choisir_couleur(page, "Remplissage", "#dce6f5")
    bouton(page, "Gras").click()
    td(page, "r1", "c2").click()   # cellule RELIÉE (4,2)
    choisir_couleur(page, "Couleur du texte", "#96174b")
    enregistrer(page)
    liee = next(b for b in el_serveur(page, pid, "el-tab")["bindings"] if b["bindingId"] == "b-r1-c2")
    relier(page, "el-tab", 4, "ZZAP XX")   # 5e liaison : b-r2-c2 → la cellule reçoit la dernière valeur de la série
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    cellule = e["content"]["rows"][2]["cells"]["c2"]
    assert cellule["bindingId"] == "b-r2-c2" and cellule["value"] != 1.1, "valeur actualisée depuis le faux DataLoader"
    assert next(b for b in e["bindings"] if b["bindingId"] == "b-r2-c2")["seriesId"], "liaison posée"
    assert e["style"]["cellStyles"]["r2"]["c2"] == {"background": "#DCE6F5", "bold": True}, "style utilisateur conservé"
    assert e["style"]["cellStyles"]["r1"]["c2"] == {"color": "#96174B"}
    assert next(b for b in e["bindings"] if b["bindingId"] == "b-r1-c2") == liee, "liaison reliée identique"
    assert e["content"]["rows"][1]["cells"]["c2"] == {"value": 4.2, "bindingId": "b-r1-c2"}
    autres = [x for d in serveur(page, pid)["slides"] for x in d["elements"] if x["elementId"] != "el-tab"]
    assert autres == autres_avant, "aucun autre élément modifié"


# -- 17. Panneau Données : il suit la cellule sélectionnée ------------------------------------------------------------------

def test_panneau_donnees_suit_la_cellule_selectionnee(atelier):
    page, _ = atelier
    td(page, "r1", "c2").click()
    onglet(page, "Accueil")
    bouton(page, "Données").click()
    focus = page.locator(".dm-workspace-panel .dm-tdp-cell.is-selected")   # phase 5 : grille de la sidebar V3
    assert focus.count() == 1 and focus.get_attribute("data-cell") == "r1|c2"
    td(page, "r2", "c3").click()
    page.wait_for_function("() => document.querySelector('.dm-tdp-cell.is-selected')?.dataset.cell === 'r2|c3'")
    assert focus.count() == 1
    td(page, "r3", "c3").click(modifiers=["Shift"])
    page.wait_for_function("() => document.querySelectorAll('.dm-tdp-cell.is-selected').length === 2")
    assert sorted(focus.evaluate_all("ns => ns.map(n => n.dataset.cell)")) == ["r2|c3", "r3|c3"]


# -- 18. Menus du ruban entièrement visibles (1366 × 768, la plus petite résolution de référence) -------------------------

def test_menus_bordures_non_coupes(atelier):
    page, _ = atelier
    page.set_viewport_size({"width": 1366, "height": 768})
    td(page, "r1", "c1").click()
    onglet(page, "Accueil")
    for nom in ("Bordures", "Style des bordures"):
        bouton(page, nom).click()
        boite = page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").bounding_box()
        assert boite["y"] >= 0 and boite["y"] + boite["height"] <= 768, f"{nom} : menu coupé {boite}"
        page.keyboard.press("Escape")


# -- 21. « Remplacer les polices » trouve aussi les polices de cellule (contrat v1.3) -----------------------------------------

def test_remplacer_les_polices_inclut_les_cellules(atelier):
    page, _ = atelier
    r = page.evaluate("""() => {
      const F = DeckMaker.workspace.formatOps, U = DeckMaker.utils;
      const t = U.createElement('table');
      t.style.cellStyles = { r1: { c1: { fontFamily: 'Georgia', bold: true } } };
      t.style.headerCellStyles = { c2: { fontFamily: 'Georgia' } };
      const p = { slides: [{ slideId: 's1', elements: [t] }] };
      const liste = F.listFonts(p), r = F.replaceFont(p, 'Georgia', 'Arial');
      const st = r.elements[0].element.style;
      return { liste: liste.map(x => x.font + ':' + x.uses), n: r.count, corps: st.cellStyles.r1.c1, entete: st.headerCellStyles.c2,
               intact: t.style.cellStyles.r1.c1.fontFamily };
    }""")
    assert "Georgia:2" in r["liste"] and r["n"] == 2
    assert r["corps"] == {"fontFamily": "Arial", "bold": True} and r["entete"] == {"fontFamily": "Arial"}
    assert r["intact"] == "Georgia", "opération pure : l'original n'est pas modifié"
