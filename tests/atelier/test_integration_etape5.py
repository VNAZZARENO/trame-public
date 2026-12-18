"""Intégration de l'étape 5 (TASK 01 / T05.5 de l'Agent 1 + TASK 07 de l'Agent 2), dans la vraie application (Edge).

- Panneau Personnaliser sur un texte multistyle : mêmes opérations et même portée que le ruban (text-model.js),
  aucune perte de mise en forme, champ Texte verrouillé sur une zone mise en forme, état « mixte » affiché.
- Ruban sur un tableau entier : toutes les cellules (sans jamais toucher aux valeurs ni aux liaisons).
- Opérations combinées texte + tableau + graphique : JSON comparé avant / après enregistrement et rechargement.
Données synthétiques ; séries fictives « ZZ… XX » du faux DataLoader.
"""
import copy

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, champ, enregistrer, noeud, personnaliser
from test_task07_avance import CREER, _el, elements_de_test

import pytest

TEXTE_RICHE = {
    "paragraphs": [
        {"runs": [{"text": "Chiffre ", "style": {"bold": True, "color": "#B42318"}},
                  {"text": "clé", "style": {"italic": True, "fontFamily": "Arial"}}], "level": 0, "list": None},
        {"runs": [{"text": "Point de liste", "style": {}}], "level": 1, "list": {"type": "bullet"}, "align": "right"},
        {"runs": [{"text": "Fin", "style": {}}], "level": 0, "list": None}],
    "text": "Chiffre clé\nPoint de liste\nFin"}
STYLE_TEXTE = {"fontFamily": "Calibri", "fontSizePt": 16, "bold": False, "italic": False, "underline": False,
               "color": "#101828", "align": "left", "verticalAlign": "top", "background": None}


def elements():
    els = [e for e in elements_de_test() if e["elementId"] != "el-courbe"]
    els.append(_el("el-riche", "text", (0.52, 0.5, 0.45, 0.45), copy.deepcopy(TEXTE_RICHE), dict(STYLE_TEXTE), []))
    els.append(_el("el-simple", "text", (0.45, 0.44, 0.25, 0.05),
                   {"paragraphs": [{"runs": [{"text": "Titre simple", "style": {}}], "level": 0, "list": None}], "text": "Titre simple"},
                   dict(STYLE_TEXTE), []))
    return els


@pytest.fixture
def atelier(navigateur, trame):  # noqa: F811
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER, elements())
    page.goto(f"{trame}/projets/{pid}")
    page.wait_for_selector("[data-dm-element-id='el-riche']")
    yield page, pid
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def serveur(page, pid):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)


def els_serveur(page, pid):
    return {e["elementId"]: e for d in serveur(page, pid)["slides"] for e in d["elements"]}


def panneau(page):
    return page.locator(".dm-panel-customize")


def ruban_bouton(page, nom):
    page.get_by_role("tab", name="Accueil").click()
    return page.locator(".dm-workspace-ribbon").get_by_role("button", name=nom, exact=True)


def tableau_entier(page):
    """Lot « tableaux comme Excel » : un clic sélectionne une cellule ; Alt + clic vise le tableau entier (TASK 12)."""
    noeud(page, "el-tab").locator("td").first.click()
    noeud(page, "el-tab").locator("td").first.click(modifiers=["Alt"])


def td(page, row, col):
    return noeud(page, "el-tab").locator(f"td[data-dm-row='{row}'][data-dm-col='{col}']")


def effectif(paras, zone, cle):
    """Valeur effective d'une clé sur chaque passage non vide (passage > zone)."""
    return [r["style"].get(cle, zone.get(cle)) for p in paras for r in p["runs"] if r["text"]]


# -- A. Panneau Personnaliser et textes multistyles ------------------------------------------------------

def test_panneau_texte_multistyle_sans_perte_meme_operation_que_le_ruban(atelier):
    # TASK 26 : le panneau Personnaliser est réservé aux graphiques ; pour une zone de texte, la même opération (gras de
    # toute la zone, alignement de la zone) passe par le ruban Accueil. Vérifications du JSON et de l'historique inchangées.
    page, pid = atelier
    noeud(page, "el-riche").click()
    assert ruban_bouton(page, "Personnaliser").count() == 0
    # passages en gras mixte : le ruban les montre « non enfoncé » et un clic met toute la zone en gras (convention du
    # ruban, comme PowerPoint, déjà vérifiée par T05.6) ; l'ancien panneau affichait « mixte »
    gras = ruban_bouton(page, "Gras")
    assert gras.get_attribute("aria-pressed") == "false"
    gras.click()
    assert gras.get_attribute("aria-pressed") == "true"
    enregistrer(page)
    e = els_serveur(page, pid)["el-riche"]
    paras = e["content"]["paragraphs"]
    assert all(effectif(paras, e["style"], "bold"))                                      # toute la zone en gras
    assert [r["text"] for p in paras for r in p["runs"]] == ["Chiffre ", "clé", "Point de liste", "Fin"]
    assert paras[0]["runs"][0]["style"]["color"] == "#B42318" and paras[0]["runs"][1]["style"]["italic"] is True
    assert paras[0]["runs"][1]["style"]["fontFamily"] == "Arial"                          # autres styles conservés
    assert paras[1]["list"] == {"type": "bullet"} and paras[1]["level"] == 1             # liste conservée
    assert e["content"]["text"] == TEXTE_RICHE["text"]
    # Ctrl+Z : retour exact ; Ctrl+Y : réappliqué
    annuler(page)
    enregistrer(page)
    assert els_serveur(page, pid)["el-riche"]["content"] == TEXTE_RICHE
    annuler(page, "Control+y")
    # alignement de la zone (alignements par paragraphe retirés), par le ruban
    noeud(page, "el-riche").click()
    ruban_bouton(page, "Centrer").click()
    enregistrer(page)
    e = els_serveur(page, pid)["el-riche"]
    assert e["style"]["align"] == "center" and all("align" not in p for p in e["content"]["paragraphs"])
    assert all(effectif(e["content"]["paragraphs"], e["style"], "bold"))
    # rechargement : rendu des passages en gras, liste dessinée
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-riche']")
    poids = noeud(page, "el-riche").locator(".dm-workspace-text__inner span").evaluate_all(
        "ns => ns.filter(n => n.textContent.trim()).map(n => getComputedStyle(n).fontWeight)")
    assert poids and all(int(w) >= 700 for w in poids)


def test_panneau_texte_zone_simple_reste_modifiable(atelier):
    # TASK 26 : texte saisi sur la slide (double-clic), taille par le ruban ; mêmes vérifications qu'avec l'ancien panneau
    page, pid = atelier
    noeud(page, "el-simple").dblclick()
    page.wait_for_selector("[data-dm-element-id='el-simple'] [contenteditable=true]")
    page.keyboard.press("Control+a")
    page.keyboard.type("Ligne A")
    page.keyboard.press("Enter")
    page.keyboard.type("Ligne B")
    page.keyboard.press("Escape")
    page.locator(".dm-workspace-ribbon select[aria-label='Taille (pt)']").select_option("20")
    enregistrer(page)
    e = els_serveur(page, pid)["el-simple"]
    assert [p["runs"][0]["text"] for p in e["content"]["paragraphs"]] == ["Ligne A", "Ligne B"]
    assert e["style"]["fontSizePt"] == 20 and e["content"]["text"] == "Ligne A\nLigne B"


# -- B. Ruban sur un tableau entier -----------------------------------------------------------------------

def test_ruban_tableau_toutes_les_cellules_valeurs_intactes(atelier):
    page, pid = atelier
    avant = els_serveur(page, pid)["el-tab"]
    tableau_entier(page)
    gras = ruban_bouton(page, "Gras")
    assert gras.is_enabled() and "tout le tableau" in gras.get_attribute("title")
    assert gras.get_attribute("aria-pressed") == "false"
    gras.click()
    assert gras.get_attribute("aria-pressed") == "true"
    ruban_bouton(page, "Centrer").click()
    tds = noeud(page, "el-tab").locator("td, th")
    assert tds.evaluate_all("ns => ns.every(n => n.style.fontWeight === '700' && n.style.textAlign === 'center')")
    # taille : réglage par défaut du tableau, surcharges de cellule retirées (effet visible partout)
    td(page, "r1", "c1").click()                                    # une cellule à 9 pt (sélection sur la slide)
    page.locator(".dm-workspace-ribbon select[aria-label='Taille (pt)']").select_option("9")
    tableau_entier(page)
    ruban_bouton(page, "Augmenter la taille").click()
    enregistrer(page)
    apres = els_serveur(page, pid)["el-tab"]
    assert apres["content"] == avant["content"] and apres["bindings"] == avant["bindings"]   # valeurs et liaisons intactes
    assert apres["style"]["fontSizePt"] == 12
    cellules = list(apres["style"]["cellStyles"].values())
    assert all(cs.get("bold") is True and cs.get("align") == "center" and "fontSizePt" not in cs for r in cellules for cs in r.values())
    assert len([cs for r in cellules for cs in r.values()]) == 12 and "headerCellStyles" not in apres["style"]
    # annulation pas à pas : taille, taille de la cellule, centrage, gras
    for _ in range(4):
        annuler(page)
    enregistrer(page)
    assert els_serveur(page, pid)["el-tab"]["style"] == avant["style"]


# -- Opérations combinées : texte + tableau + graphique, JSON avant / après -----------------------------------

def test_operations_combinees_json_avant_apres_rechargement(atelier):
    page, pid = atelier
    avant = els_serveur(page, pid)
    # texte : italique sur toute la zone (ruban ; TASK 26 : plus de panneau Personnaliser pour un texte)
    noeud(page, "el-riche").click()
    ruban_bouton(page, "Italique").click()
    # tableau : souligné (ruban) et fusion de la ligne vide (panneau)
    tableau_entier(page)
    ruban_bouton(page, "Souligné").click()
    td(page, "r3", "c1").click()                                    # fusion de la ligne vide : plage sur la slide, ruban
    td(page, "r3", "c3").click(modifiers=["Shift"])
    page.locator(".dm-workspace-ribbon").get_by_role("tab", name="Disposition", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Fusionner les cellules", exact=True).click()
    # graphique : étiquettes de données (P10-08 : bouton Étiquettes du ruban Format, section de la sidebar retirée)
    noeud(page, "el-combi").click()
    page.get_by_role("tab", name="Format", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Étiquettes", exact=True).click()
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-riche']")
    enregistrer_apres = els_serveur(page, pid)
    # éléments non touchés : strictement identiques
    for eid in ("el-pie", "el-nuage", "el-simple"):
        assert enregistrer_apres[eid] == avant[eid], eid
    # texte : seuls les styles ont changé (textes, listes, niveaux identiques)
    r_av, r_ap = avant["el-riche"]["content"], enregistrer_apres["el-riche"]["content"]
    assert r_ap["text"] == r_av["text"]
    assert [(p["level"], p["list"]) for p in r_ap["paragraphs"]] == [(p["level"], p["list"]) for p in r_av["paragraphs"]]
    assert all(effectif(r_ap["paragraphs"], enregistrer_apres["el-riche"]["style"], "italic"))
    # tableau : valeurs identiques, seule la liaison reliée (r1/c2) conservée telle quelle ; fusion sur la ligne vide
    t_av, t_ap = avant["el-tab"], enregistrer_apres["el-tab"]
    assert [[c["value"] for c in r["cells"].values()] for r in t_ap["content"]["rows"]] == [[c["value"] for c in r["cells"].values()] for r in t_av["content"]["rows"]]
    assert [b for b in t_ap["bindings"] if b["seriesId"]] == [b for b in t_av["bindings"] if b["seriesId"]]
    assert t_ap["content"]["merges"] == [{"rowKey": "r3", "columnKey": "c1", "rowSpan": 1, "colSpan": 3}]
    # graphique : séries, points et liaisons identiques, seul le style a changé
    c_av, c_ap = avant["el-combi"], enregistrer_apres["el-combi"]
    assert c_ap["content"] == c_av["content"] and c_ap["bindings"] == c_av["bindings"]
    assert c_ap["style"]["dataLabels"]["show"] is True
    assert page.evaluate("id => fetch('api/projets/' + id).then(r => r.json()).then(p => DeckMaker.utils.validateProject(p))", pid) == {"ok": True, "errors": []}


# -- Mutations : la garde des données reliées détecte chaque modification interdite -------------------------

GARDE = """els => {
  const O = DeckMaker.workspace.ops07, U = DeckMaker.utils;
  const tab = els.find(e => e.elementId === 'el-tab'), nuage = els.find(e => e.elementId === 'el-nuage'), pie = els.find(e => e.elementId === 'el-pie');
  const lier = (e, id) => { const c = U.clone(e); c.bindings.find(b => b.bindingId === id).seriesId = 'fixture_actions|ZZAP XX|PX_LAST';
                            c.bindings.find(b => b.bindingId === id).universeId = 'fixture_actions'; return c; };
  const pieLie = lier(pie, 'b-p1'), nuageLie = lier(nuage, 'b-y');
  const muter = (e, f) => { const c = U.clone(e); f(c); return c; };
  return {
    valeurCelluleReliee: O.linkedDataPreserved(tab, muter(tab, c => { c.content.rows[0].cells.c2.value = 99; })).ok,
    liaisonRelieeRetiree: O.linkedDataPreserved(tab, muter(tab, c => { c.bindings = c.bindings.filter(b => !b.seriesId); c.content.rows[0].cells.c2.bindingId = null; })).ok,
    liaisonRelieeChangee: O.linkedDataPreserved(tab, muter(tab, c => { c.bindings.find(b => b.seriesId).seriesId = 'fixture_taux|ZZTX2 XX|YIELD'; })).ok,
    pointsSerieReliee: O.linkedDataPreserved(nuageLie, muter(nuageLie, c => { c.content.series[0].cachedPoints[0].y = 0; })).ok,
    valeurPartReliee: O.linkedDataPreserved(pieLie, muter(pieLie, c => { c.content.slices[0].value = 1; })).ok,
    partRelieeRetiree: O.linkedDataPreserved(pieLie, muter(pieLie, c => { c.content.slices.shift(); c.bindings.shift(); })).ok,
    permis_valeurNonReliee: O.linkedDataPreserved(tab, muter(tab, c => { c.content.rows[1].cells.c2.value = 2.5; })).ok,
    permis_partNonReliee: O.linkedDataPreserved(pieLie, muter(pieLie, c => { c.content.slices[1].value = 10; })).ok,
    permis_style: O.linkedDataPreserved(tab, muter(tab, c => { c.style.zebra = true; })).ok
  };
}"""


def test_garde_des_donnees_reliees_detecte_chaque_mutation_interdite(atelier):
    page, pid = atelier
    r = page.evaluate(GARDE, elements())
    interdites = {k: v for k, v in r.items() if not k.startswith("permis_")}
    assert interdites and not any(interdites.values()), interdites           # toutes refusées
    assert all(v for k, v in r.items() if k.startswith("permis_")), r         # modifications permises acceptées
