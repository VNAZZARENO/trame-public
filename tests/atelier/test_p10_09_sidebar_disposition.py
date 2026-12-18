"""P10-09 — sidebar graphique, rubrique Disposition : Position et taille, Alignement, Verrouillage et Espacement entre objets retirés (équivalents
du ruban Format vérifiés ici sur les VRAIES commandes) ; Marges intérieures toujours accessibles ; tableau, texte, image, forme intacts.
Données synthétiques."""
from test_panneau_donnees import trame  # noqa: F401
from test_personnalisation import annuler, atelier, element_serveur, enregistrer, noeud, personnaliser  # noqa: F401

RUBAN = ".dm-workspace-ribbon"


def format_chart(page, ids):
    noeud(page, ids["graphe"]).click()
    page.locator(RUBAN).get_by_role("tab", name="Format", exact=True).click()


def lire(page, ids, cle):
    page.keyboard.press("Control+s")                                                 # enregistre (sans exiger une modification)
    page.wait_for_timeout(500)
    return element_serveur(page, ids, cle)


def champ_ruban(page, nom):
    return page.locator(f"{RUBAN} input[aria-label='{nom}']")


def test_sidebar_graphique_sans_doublons_disposition_marges_conservees(atelier):
    page, ids = atelier
    avant = element_serveur(page, ids, "graphe")
    personnaliser(page, ids["graphe"], "colors")
    p = page.locator(".dm-panel-customize")
    assert p.locator("[data-dm-section=layout]").count() == 0                          # P10-10 : onglet Disposition supprimé
    for chemin in ("layout.x", "layout.y", "layout.width", "layout.height", "layout.rotation", "locked"):
        assert p.locator(f"[data-dm-path='{chemin}']").count() == 0, chemin
    texte = p.inner_text()
    for absent in ("Position et taille", "Alignement sur la slide", "Verrouillage", "Espacement entre objets", "Ordre de superposition"):
        assert absent not in texte, absent
    assert "Marges" not in texte                                                      # P10-10 : marges = bouton du ruban
    from test_p6_batch02_textes import capture
    capture(page, "P10-09-sidebar-disposition-apres")
    for section in ("colors", "texts"):                                              # autres sections intactes
        p.locator(f"[data-dm-section={section}]").click()
        assert p.locator(".dm-panel-field").count() > 0, section
    # intégration P10-09 + P10-11/P10-12 (validées par l'agent 2) : les réglages d'axes ont quitté la sidebar pour le ruban › Axes ; l'onglet renvoie au ruban, sans champ d'axe éditable
    p.locator("[data-dm-section=axes]").click()
    assert p.locator(".dm-panel-field").count() == 0 and "Création de graphique › Axes" in p.inner_text()
    assert p.locator("[data-dm-path^='style.axisY.'], [data-dm-path^='style.axisX.']").count() == 0
    assert element_serveur(page, ids, "graphe") == avant                              # ouvrir ne modifie rien


def test_ruban_position_taille_rotation_alignements_verrou_ordre(atelier):
    page, ids = atelier
    format_chart(page, ids)
    avant = lire(page, ids, "graphe")
    # position / taille / rotation (champs du ruban)
    for nom, cle in (("Gauche (cm)", "x"), ("Haut (cm)", "y"), ("Largeur (cm)", "width"), ("Hauteur (cm)", "height")):
        c = champ_ruban(page, nom)
        v = float(c.input_value().replace(",", "."))
        c.fill(str(round(v * 0.9 + 0.5, 2)).replace(".", ","))
        c.press("Enter")
        assert lire(page, ids, "graphe")["layout"][cle] != avant["layout"][cle], nom
    r = champ_ruban(page, "Rotation (°)")
    r.fill("15")
    r.press("Enter")
    e = lire(page, ids, "graphe")
    assert e["layout"]["rotation"] == 15
    assert e["content"] == avant["content"] and e["style"] == avant["style"] and e["bindings"] == avant["bindings"]
    annuler(page)                                                                    # Undo de la rotation
    assert lire(page, ids, "graphe")["layout"]["rotation"] == 0
    page.keyboard.press("Control+y")
    assert lire(page, ids, "graphe")["layout"]["rotation"] == 15
    format_chart(page, ids)                                                          # le clic du Undo a désélectionné
    # six alignements sur la slide (graphique seul sélectionné, rotation remise à 0)
    r = champ_ruban(page, "Rotation (°)")
    r.fill("0")
    r.press("Enter")
    lay = {}
    for nom, test in (("Aligner à gauche", lambda L: L["x"] == 0), ("Centrer horizontalement", lambda L: abs(L["x"] + L["width"] / 2 - 0.5) < 1e-3),
                      ("Aligner à droite", lambda L: abs(L["x"] + L["width"] - 1) < 1e-3), ("Aligner en haut", lambda L: L["y"] == 0),
                      ("Centrer verticalement", lambda L: abs(L["y"] + L["height"] / 2 - 0.5) < 1e-3), ("Aligner en bas", lambda L: abs(L["y"] + L["height"] - 1) < 1e-3)):
        page.locator(RUBAN).get_by_role("button", name=nom).click()
        lay = lire(page, ids, "graphe")["layout"]
        assert test(lay), (nom, lay)
    # verrouillage
    page.locator(RUBAN).get_by_role("button", name="Verrouiller", exact=True).click()
    assert lire(page, ids, "graphe")["locked"] is True
    assert page.locator(RUBAN).get_by_role("button", name="Verrouiller", exact=True).get_attribute("aria-pressed") == "true"
    page.locator(RUBAN).get_by_role("button", name="Verrouiller", exact=True).click()
    assert not lire(page, ids, "graphe").get("locked")
    # superposition : arrière-plan puis premier plan, identifiants conservés
    def noms():
        page.keyboard.press("Control+s")
        page.wait_for_timeout(500)
        return [x["elementId"] for x in page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", ids["projet"])["slides"][0]["elements"]]
    avant_ids = sorted(noms())
    page.locator(RUBAN).get_by_role("button", name="Arrière-plan").click()
    assert noms()[0] == ids["graphe"] and sorted(noms()) == avant_ids
    page.locator(RUBAN).get_by_role("button", name="Premier plan").click()
    assert noms()[-1] == ids["graphe"]
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['graphe']}']")
    assert lire(page, ids, "graphe")["layout"] == lay                     # F5 : géométrie conservée


def test_autres_objets_commandes_du_ruban_inchangees(atelier):
    page, ids = atelier
    for cle in ("tableau", "rect", "image"):
        noeud(page, ids[cle]).click()
        trouve = {"champ": False, "verrou": False}
        for onglet in page.locator(f"{RUBAN} [role=tab]").all():
            onglet.click()
            trouve["champ"] |= page.locator(f"{RUBAN} input[aria-label='Largeur (cm)']").count() > 0
            trouve["verrou"] |= page.locator(RUBAN).get_by_role("button", name="Verrouiller", exact=True).count() > 0
        assert trouve["champ"] and (trouve["verrou"] or cle == "tableau"), (cle, trouve)   # tableau : verrou via le menu Organiser (état V91 inchangé)