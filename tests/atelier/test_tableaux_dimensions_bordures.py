"""T05.14 / T05.15 — dimensions des tableaux et bordures des cellules, dans la vraie application Trame (Edge).

Banc TASK 07 (données synthétiques) : tableau el-tab de 3 colonnes et 3 lignes, cellule r1/c2 reliée à une série
fictive du faux DataLoader. Chaque scénario vérifie le rendu, le JSON enregistré, l'annulation en un pas et que valeurs,
identifiants et liaisons financières restent intacts.
"""
import re

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, noeud
from test_task07_avance import atelier, el_serveur, td, valeurs_et_liaisons  # noqa: F401
from test_tableaux_excel import bouton, menu, onglet, styles_cellules
from aides_ruban import RUBAN

MESURE = """() => { const n = document.querySelector("[data-dm-element-id='el-tab']"), t = n.querySelector('table');
  const r = x => x.getBoundingClientRect();
  return {el: r(n).height, table: r(t).height, rows: [...t.rows].map(x => r(x).height),
          cols: [...t.rows[0].cells].map(x => r(x).width), scale: r(document.querySelector('.dm-workspace-slide')).width / 960,
          coupees: [...t.querySelectorAll('th, td')].filter(c => c.textContent && c.scrollHeight > c.clientHeight + 1).length}; }"""
NATUREL_PT = 11 * 1.2 + 4.75   # hauteur d'une ligne de texte 11 pt (table-structure.js › naturalHeights)


def enregistrer(page):
    """Ctrl+S puis attente de l'état « enregistré ». AUCUNE reprise : un refus du serveur (y compris le HTTP 500 du
    défaut Windows connu, rapport § 9) fait échouer le test et apparaît tel quel dans le journal."""
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url) as rep:
        page.keyboard.press("Control+s")
    assert rep.value.ok, ("HTTP", rep.value.status, rep.value.text()[:300])
    page.wait_for_function("() => !/non enregistr/i.test((document.querySelector('[data-ref=saveText]') || {}).textContent || '')")


def mesure(page):
    return page.evaluate(MESURE)


def sans_ligne_coupee(m):
    """Aucune cellule dont le texte dépasse de sa ligne, et le tableau tient dans son cadre (rien n'est caché)."""
    return m["coupees"] == 0 and m["table"] <= m["el"] + 1.5


def tableau_entier(page):
    td(page, "r1", "c1").click()
    td(page, "r1", "c1").click(modifiers=["Alt"])                        # cellules → tableau entier (Alt + clic, TASK 12)


def glisser(page, x, y, dx, dy):
    page.mouse.move(x - 6 if dx else x, y - 6 if dy else y)
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx, y + dy, steps=5)
    page.mouse.up()


def trait_colonne(page, col, row="r2"):
    b = td(page, row, col).bounding_box()
    return b["x"] + b["width"], b["y"] + b["height"] / 2


def trait_ligne(page, row, col="c3"):
    b = td(page, row, col).bounding_box()
    return b["x"] + b["width"] / 2, b["y"] + b["height"]


def intact(avant, apres):
    assert valeurs_et_liaisons(apres) == valeurs_et_liaisons(avant), "valeurs et liaisons financières intactes"
    assert [b["bindingId"] for b in apres["bindings"]] == [b["bindingId"] for b in avant["bindings"]]
    assert apres["elementId"] == avant["elementId"] and apres["content"] == avant["content"]


# -- T05.14 : hauteurs, cadre, traits ------------------------------------------------------------------------------

def test_hauteur_de_ligne_agrandit_le_cadre_sans_couper_les_autres_lignes(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    td(page, "r1", "c1").click()
    onglet(page, "Disposition")
    hauteur = page.locator(f"{RUBAN} input[aria-label='Hauteur (pt)']")
    hauteur.fill("60")
    hauteur.press("Enter")
    td(page, "r2", "c1").click()
    hauteur.fill("80")
    hauteur.press("Enter")
    m = mesure(page)
    assert sans_ligne_coupee(m), m
    assert abs(m["rows"][1] - 60 * m["scale"]) < 1.5 and abs(m["rows"][2] - 80 * m["scale"]) < 1.5   # hauteurs exactes à l'écran
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert e["style"]["rowStyles"] == {**avant["style"]["rowStyles"], "r1": {"heightPt": 60}, "r2": {"heightPt": 80}}
    assert e["layout"]["height"] > avant["layout"]["height"]              # le cadre a grandi juste assez
    assert abs(e["layout"]["height"] * 540 - (NATUREL_PT * 2 + 60 + 80)) < 1
    intact(avant, e)
    annuler(page)                                                        # un pas : hauteur ET cadre de r2
    enregistrer(page)
    e1 = el_serveur(page, pid, "el-tab")
    assert e1["style"]["rowStyles"] == {**avant["style"]["rowStyles"], "r1": {"heightPt": 60}} and e1["layout"] == avant["layout"]
    annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab']")
    assert el_serveur(page, pid, "el-tab") == e and sans_ligne_coupee(mesure(page))


def test_poignee_du_cadre_met_les_lignes_a_l_echelle_sans_jamais_couper(atelier):
    page, pid = atelier
    td(page, "r1", "c1").click()
    onglet(page, "Disposition")
    hauteur = page.locator(f"{RUBAN} input[aria-label='Hauteur (pt)']")
    hauteur.fill("60")
    hauteur.press("Enter")
    td(page, "r2", "c1").click()
    hauteur.fill("80")
    hauteur.press("Enter")
    enregistrer(page)
    avant = el_serveur(page, pid, "el-tab")
    tableau_entier(page)
    h = noeud(page, "el-tab").locator(".dm-workspace-handle[data-dir='se']").bounding_box()
    glisser(page, h["x"] + 3, h["y"] + 3, -150, -70)                     # réduction franche
    m = mesure(page)
    assert sans_ligne_coupee(m), m
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    f = e["style"]["rowStyles"]["r1"]["heightPt"] / 60
    assert f < 1 and abs(e["style"]["rowStyles"]["r2"]["heightPt"] / 80 - f) < 0.01   # même rapport pour les deux lignes
    intact(avant, e)
    glisser(page, *[v + 3 for v in (noeud(page, "el-tab").locator(".dm-workspace-handle[data-dir='s']").bounding_box()[k] for k in ("x", "y"))], 0, -400)
    m = mesure(page)                                                     # P8-10 : cadre gardé, contenu adapté (polices), rien de coupé
    assert sans_ligne_coupee(m), m
    enregistrer(page)
    e2 = el_serveur(page, pid, "el-tab")
    # P8-10 (8 - PHASE 8.md, N°10) : avant, le cadre s'arrêtait au texte (réagrandissement). Désormais, au plus petit
    # cadre (10,8 pt, limite physique selon la mesure du renvoi à la ligne) : soit cadre conservé avec contenu adapté
    # (lignes au même rapport), soit refus explicite sans rien modifier — jamais de réagrandissement silencieux
    if e2["layout"] == e["layout"]:
        assert e2 == e and page.locator(".dm-workspace-toast", has_text="Tableau trop petit").count() >= 1
    else:
        assert e2["layout"]["height"] < e["layout"]["height"]
        assert abs(e2["style"]["rowStyles"]["r2"]["heightPt"] / e2["style"]["rowStyles"]["r1"]["heightPt"] - 80 / 60) < 0.02
        intact(e, e2)
        annuler(page)                                                    # refus : aucun pas d'historique à annuler
        enregistrer(page)
    assert el_serveur(page, pid, "el-tab")["layout"] == e["layout"] and el_serveur(page, pid, "el-tab")["style"] == e["style"]


def test_glisser_le_trait_entre_deux_colonnes(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    tableau_entier(page)
    m0 = mesure(page)
    x, y = trait_colonne(page, "c1")
    page.mouse.move(x - 8, y)
    page.mouse.move(x, y)
    assert noeud(page, "el-tab").evaluate("n => n.style.cursor") == "col-resize"
    glisser(page, x, y, 40, 0)
    m = mesure(page)
    assert abs(m["cols"][0] - m0["cols"][0] - 40) < 1.5 and abs(m["cols"][1] - m0["cols"][1] + 40) < 1.5
    assert abs(m["cols"][2] - m0["cols"][2]) < 1 and abs(sum(m["cols"]) - sum(m0["cols"])) < 1   # largeur totale fixe
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    ratios = [e["style"]["columnStyles"][c]["widthRatio"] for c in ("c1", "c2", "c3")]
    assert sum(ratios) <= 1 and ratios[0] > ratios[2] > ratios[1]
    assert e["layout"] == avant["layout"]
    intact(avant, e)
    # trop loin : la colonne voisine garde au moins 5 % de la largeur
    x, y = trait_colonne(page, "c1")
    glisser(page, x, y, 600, 0)
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab")["style"]["columnStyles"]["c2"]["widthRatio"] >= 0.0499
    annuler(page)
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab")["style"]["columnStyles"] == e["style"]["columnStyles"]
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab']")
    assert abs(mesure(page)["cols"][0] - m["cols"][0]) < 1.5


def test_glisser_le_trait_sous_une_ligne_echap_et_clic_de_cellule(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    tableau_entier(page)
    m0 = mesure(page)
    x, y = trait_ligne(page, "r1")
    page.mouse.move(x, y - 8)
    page.mouse.move(x, y)
    assert noeud(page, "el-tab").evaluate("n => n.style.cursor") == "row-resize"
    glisser(page, x, y, 0, 30)
    m = mesure(page)
    assert abs(m["rows"][1] - m0["rows"][1] - 30) < 1.5 and abs(m["el"] - m0["el"] - 30) < 1.5   # le cadre suit
    assert sans_ligne_coupee(m)
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert abs(e["style"]["rowStyles"]["r1"]["heightPt"] - m["rows"][1] / m["scale"]) < 0.6
    intact(avant, e)
    x, y = trait_ligne(page, "r1")                                       # Échap pendant le glisser : rien ne change
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x, y + 80, steps=3)
    page.keyboard.press("Escape")
    page.mouse.up()
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab") == e
    td(page, "r2", "c2").click()                                         # un clic au milieu d'une cellule la sélectionne
    assert td(page, "r2", "c2").evaluate("n => n.classList.contains('dm-workspace-cell--active')")
    annuler(page)
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab")["layout"] == avant["layout"]
    assert el_serveur(page, pid, "el-tab")["style"].get("rowStyles") == avant["style"].get("rowStyles")


def test_traits_inactifs_sur_un_tableau_verrouille_ou_non_selectionne(atelier):
    page, pid = atelier
    x, y = trait_colonne(page, "c1")
    page.mouse.move(x, y)
    assert noeud(page, "el-tab").evaluate("n => n.style.cursor") == ""  # tableau non sélectionné
    tableau_entier(page)
    onglet(page, "Accueil")
    page.locator(RUBAN).get_by_role("button", name="Organiser").click()
    menu(page, "Verrouiller la position et la taille")
    avant = el_serveur(page, pid, "el-tab")
    page.mouse.move(x - 8, y)
    page.mouse.move(x, y)
    assert noeud(page, "el-tab").evaluate("n => n.style.cursor") != "col-resize"
    glisser(page, x, y, 40, 0)
    assert el_serveur(page, pid, "el-tab")["style"] == avant["style"]


def test_insertion_agrandit_suppression_preserve_donnees_et_undo_restaure_cadre(atelier):
    """P5-09 : l'insertion agrandit immédiatement ; Undo restaure le cadre initial."""
    page, pid = atelier
    td(page, "r1", "c1").click()
    onglet(page, "Disposition")
    hauteur = page.locator(f"{RUBAN} input[aria-label='Hauteur (pt)']")
    hauteur.fill("100")
    hauteur.press("Enter")
    enregistrer(page)
    avant = el_serveur(page, pid, "el-tab")
    dimensions_avant = mesure(page)
    td(page, "r3", "c1").click()
    page.locator(RUBAN).get_by_role("button", name="Insérer une ligne en dessous").click()
    enregistrer(page)
    insere = el_serveur(page, pid, "el-tab")
    assert len(insere["content"]["rows"]) == 5 and insere["layout"]["height"] > avant["layout"]["height"]
    assert all(abs(a-b)<1 for a,b in zip(mesure(page)["rows"][:4],dimensions_avant["rows"]))
    assert sans_ligne_coupee(mesure(page))
    nouvelle = insere["content"]["rows"][4]["rowKey"]
    td(page, nouvelle, "c1").click()
    page.locator(RUBAN).get_by_role("button", name="Supprimer la ligne").click()
    enregistrer(page)
    supprime = el_serveur(page, pid, "el-tab")
    assert supprime["content"] == avant["content"] and supprime["bindings"] == avant["bindings"]
    annuler(page)                                                       # suppression
    annuler(page)                                                       # insertion et géométrie en un pas
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab") == avant
    td(page, "r3", "c1").click()
    onglet(page, "Disposition")
    page.locator(RUBAN).get_by_role("button", name="Insérer une ligne en dessous").click()
    tableau_entier(page)
    h = noeud(page, "el-tab").locator(".dm-workspace-handle[data-dir='s']").bounding_box()
    glisser(page, h["x"] + 3, h["y"] + 3, 0, 2)                          # la poignée : le cadre s'ajuste
    m = mesure(page)
    assert len(m["rows"]) == 5 and sans_ligne_coupee(m), m
    enregistrer(page)
    assert valeurs_et_liaisons(el_serveur(page, pid, "el-tab"))[1] == valeurs_et_liaisons(avant)[1]


def test_glisser_un_trait_avec_une_fusion(atelier):
    page, pid = atelier
    td(page, "r3", "c1").click()
    td(page, "r3", "c3").click(modifiers=["Shift"])
    onglet(page, "Disposition")
    bouton(page, "Fusionner les cellules").click()
    tableau_entier(page)
    m0 = mesure(page)
    x, y = trait_colonne(page, "c2", row="r1")
    glisser(page, x, y, -30, 0)
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert e["content"]["merges"] == [{"rowKey": "r3", "columnKey": "c1", "rowSpan": 1, "colSpan": 3}]
    assert abs(mesure(page)["cols"][1] - m0["cols"][1] + 30) < 1.5


# -- T05.15 : bordures par côté, style, couleur, épaisseur ---------------------------------------------------------

def crayon(page, libelle):
    bouton(page, "Style des bordures").click()
    menu(page, libelle)


def bordures(page, libelle):
    bouton(page, "Bordures").click()
    menu(page, libelle)


def couleur_du_crayon(page, hexa):
    bouton(page, "Style des bordures").click()
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name=re.compile("^Couleur du trait")).click()
    palette = page.locator(".dm-palette")
    palette.get_by_role("button", name="Autres couleurs…", exact=True).click()
    palette.locator(".dm-palette__hex").fill(hexa)
    palette.locator(".dm-palette__hex").press("Enter")
    palette.wait_for(state="detached")


def bord(page, row, col, cote):
    return td(page, row, col).evaluate(f"""n => {{ const s = getComputedStyle(n);
      return [s.border{cote}Style, s.border{cote}Color, Math.round(parseFloat(s.border{cote}Width) * 10) / 10]; }}""")


def test_bordure_d_un_seul_cote_avec_epaisseur_tirets_et_couleur(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    td(page, "r2", "c3").click()
    onglet(page, "Accueil")
    crayon(page, "Épaisseur : 3 pt")
    crayon(page, "Tirets")
    couleur_du_crayon(page, "#96174b")
    bordures(page, "Bordure gauche")
    style, couleur, largeur = bord(page, "r2", "c3", "Left")
    assert style == "dashed" and couleur == "rgb(150, 23, 75)" and largeur >= 2
    assert bord(page, "r2", "c3", "Right")[0] != "dashed"
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    trait = {"widthPt": 3, "dash": "dashed", "color": "#96174B"}
    assert styles_cellules(e)["r2"]["c3"] == {"borders": {s:trait for s in ("top","bottom","left")}}  # crayon immédiat sur les horizontales existantes
    intact(avant, e)
    annuler(page)
    assert bord(page, "r2", "c3", "Left")[0] != "dashed"
    annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab']")
    assert bord(page, "r2", "c3", "Left")[0] == "dashed"


def test_bordures_interieures_pointillees_aucune_et_retablir_sur_plage_reliee(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    td(page, "r1", "c1").click()
    td(page, "r2", "c2").click(modifiers=["Shift"])                      # contient la cellule reliée r1/c2
    onglet(page, "Accueil")
    crayon(page, "Épaisseur : 1 pt")
    crayon(page, "Pointillés")
    bordures(page, "Bordures intérieures")
    enregistrer(page)
    cs = styles_cellules(el_serveur(page, pid, "el-tab"))
    trait = {"widthPt": 1, "dash": "dotted", "color": cs["r1"]["c1"]["borders"]["right"]["color"]}
    # TASK 07 : chaque arête intérieure porte le trait de ses DEUX côtés (sinon l'ancien trait de la voisine l'emportait)
    auto = {"widthPt":1,"dash":"dotted","color":None}  # P5-07 : crayon sur les horizontales déjà visibles
    assert cs["r1"]["c1"]["borders"] == {"top":auto,"bottom": trait, "right": trait}
    assert cs["r1"]["c2"]["borders"] == {"top":auto,"bottom": trait, "left": trait} and cs["r2"]["c1"]["borders"] == {"top": trait,"bottom":auto, "right": trait}
    assert cs["r2"]["c2"]["borders"] == {"top": trait,"bottom":auto, "left": trait}
    bordures(page, "Aucune bordure")
    enregistrer(page)
    aucun = {"widthPt": 0, "dash": "solid", "color": None}
    assert styles_cellules(el_serveur(page, pid, "el-tab"))["r2"]["c2"]["borders"] == {s: aucun for s in ("top", "right", "bottom", "left")}
    bordures(page, "Bordures du tableau (rétablir)")
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert all("borders" not in (styles_cellules(e).get(r, {}).get(c, {})) for r in ("r1", "r2") for c in ("c1", "c2"))
    intact(avant, e)


def test_bordure_et_remplissage_de_l_en_tete_et_d_une_cellule_fusionnee(atelier):
    page, pid = atelier
    th = noeud(page, "el-tab").locator("td[data-dm-row='r0'][data-dm-col='c2']")
    th.click()
    onglet(page, "Accueil")
    crayon(page, "Épaisseur : 2 pt")
    crayon(page, "Trait continu")
    bordures(page, "Bordure inférieure")
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert e["style"]["cellStyles"]["r0"]["c2"]["borders"]["bottom"]["widthPt"] == 2
    td(page, "r3", "c1").click()
    td(page, "r3", "c2").click(modifiers=["Shift"])
    onglet(page, "Disposition")
    bouton(page, "Fusionner les cellules").click()
    onglet(page, "Accueil")
    bordures(page, "Bordure extérieure")
    enregistrer(page)
    cs = styles_cellules(el_serveur(page, pid, "el-tab"))
    assert set(cs["r3"]["c1"]["borders"]) == {"top", "right", "bottom", "left"}    # la cellule d'origine porte tout le contour
    style, _, _ = bord(page, "r3", "c1", "Right")
    assert style == "solid"
