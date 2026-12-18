"""Formatage individuel des cellules (recette phase 3, contrat v1.5 proposée) — vrais gestes dans Edge, données synthétiques.

Format effectif d'une cellule : le sien (`style.cellStyles[r][c].format`) > celui de sa colonne > Texte. Une cellule ou
une plage sélectionnée ne change qu'elle-même ; une colonne entière (en-tête et toutes ses lignes) ou le tableau entier
reçoit le format de colonne, qui remplace les formats propres de ses cellules. Règles : D2 (premier passage
Texte / Date → numérique : % 1, pb 0, € 2, Nombre 2 ; un format numérique garde sa précision), EUR par défaut, nombres
ambigus (« 00123 », « 1.234 », « 1,234 »…) gardés en texte et signalés, à la saisie comme au formatage. Valeurs brutes,
liaisons et cellules non visées ne changent jamais.
"""
import re

from playwright.sync_api import expect

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, noeud
from test_task07_avance import CREER, el_serveur, elements_de_test, serveur, td
from test_tableaux_dimensions_bordures import enregistrer
from test_tableaux_excel import bouton, onglet

import pytest

FMT = ".dm-workspace-ribbon select[aria-label='Format de nombre']"
DEVISE = ".dm-workspace-ribbon select[aria-label='Devise']"


def tableau_vide():
    """Tableau 3 × 3 aux colonnes Texte, cellules vides sauf r1/c2, reliée à une série du faux DataLoader (4,2)."""
    elements = elements_de_test()
    elements[0]["style"].update(showHeader=False, zebra=False)
    elements[0]["content"]["rows"].insert(0, {"rowKey": "r0", "cells": {c["columnKey"]: {"value": "", "bindingId": None} for c in elements[0]["content"]["columns"]}})
    for row in elements[0]["content"]["rows"]:
        for c, cell in row["cells"].items():
            if (row["rowKey"], c) != ("r1", "c2"):
                cell["value"] = ""
    return elements


def ouvrir(navigateur, trame, elements):  # noqa: F811
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER, elements)
    page.goto(f"{trame}/projets/{pid}")
    page.wait_for_selector("[data-dm-element-id='el-courbe']")
    onglet(page, "Accueil")
    return contexte, page, pid, erreurs


@pytest.fixture
def tableau(navigateur, trame):  # noqa: F811
    contexte, page, pid, erreurs = ouvrir(navigateur, trame, tableau_vide())
    yield page, pid
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def saisir(page, r, c, texte, valider=True):
    td(page, r, c).dblclick()
    page.keyboard.press("Control+a")
    page.keyboard.type(texte)
    if valider:
        page.keyboard.press("Enter")


def formater(page, r, c, kind):
    td(page, r, c).click()
    page.locator(FMT).select_option(kind)


def colonne_entiere(page, col):
    """Sélection explicite d'une colonne entière : en-tête, puis Maj + clic sur la dernière ligne."""
    noeud(page, "el-tab").locator(f"td[data-dm-row='r0'][data-dm-col='{col}']").click()
    td(page, "r3", col).click(modifiers=["Shift"])


def vu(page, r, c):
    return td(page, r, c).inner_text().replace(" ", " ").replace(" ", " ")


def valeurs(e):
    return {(row["rowKey"], c): v["value"] for row in e["content"]["rows"] for c, v in row["cells"].items()}


def formats_colonnes(e):
    return {k: s["format"] for k, s in e["style"]["columnStyles"].items()}


def formats_cellules(e):
    return {(r, c): s["format"] for r, cols in (e["style"].get("cellStyles") or {}).items() for c, s in cols.items() if "format" in s}


def instantane(page, pid):
    enregistrer(page)
    return el_serveur(page, pid, "el-tab")


def fmt(kind, decimals, currency=None):
    return {"kind": kind, "decimals": decimals, "currency": currency}


# --- Saisie ouverte (phase A) et rétrocompatibilité --------------------------------------------------------------

def test_format_choisi_pendant_la_saisie_ne_vise_que_la_cellule_saisie(tableau):
    page, pid = tableau
    avant = instantane(page, pid)
    saisir(page, "r3", "c3", "7", valider=False)                             # saisie encore ouverte
    page.locator(FMT).select_option("number")                                # change sans perte de focus préalable
    e = instantane(page, pid)
    assert formats_colonnes(e) == formats_colonnes(avant), "jamais tout le tableau, ni la colonne"
    assert formats_cellules(e) == {("r3", "c3"): fmt("number", 2)}
    assert valeurs(e) == {**valeurs(avant), ("r3", "c3"): "7"}, "P5-11 : la saisie Texte garde son type au changement de format"
    assert e["bindings"] == avant["bindings"]
    saisir(page, "r3", "c3", "5", valider=False)                             # décimales pendant une saisie : même cible
    bouton(page, "Ajouter une décimale").click()
    e = instantane(page, pid)
    assert formats_cellules(e) == {("r3", "c3"): fmt("number", 3)} and valeurs(e)[("r3", "c3")] == 5
    annuler(page)
    assert formats_cellules(instantane(page, pid)) == {("r3", "c3"): fmt("number", 2)}


def test_projet_existant_formats_de_colonne_inchanges(navigateur, trame):  # noqa: F811
    """Rétrocompatibilité : un projet de l'ancien contrat (format de colonne seul) s'affiche, s'enregistre et se recharge
    à l'identique ; formater une autre cellule ne touche ni sa colonne ni ses voisines."""
    elements = tableau_vide()
    elements[0]["style"]["columnStyles"]["c2"]["format"] = fmt("percent", 0)
    contexte, page, pid, erreurs = ouvrir(navigateur, trame, elements)
    avant = instantane(page, pid)
    assert formats_cellules(avant) == {} and avant["content"]["rows"][1]["cells"]["c2"]["value"] == 4.2
    expect(td(page, "r1", "c2")).to_have_text(re.compile(r"^4\s%$"))
    saisir(page, "r2", "c2", "3")
    formater(page, "r2", "c2", "bps")
    e = instantane(page, pid)
    assert formats_colonnes(e) == formats_colonnes(avant) and formats_cellules(e) == {("r2", "c2"): fmt("bps", 0)}
    page.reload()
    expect(td(page, "r1", "c2")).to_have_text(re.compile(r"^4\s%$"))
    expect(td(page, "r2", "c2")).to_have_text(re.compile(r"^3\spb$"))
    contexte.close()
    assert not erreurs, erreurs

# --- Spécification (phase B), vrais gestes -------------------------------------------------------------------------------------------

def test_1_une_cellule_selectionnee_seule_modifiee(tableau):
    page, pid = tableau
    saisir(page, "r1", "c1", "125")
    saisir(page, "r2", "c1", "00123")
    avant = instantane(page, pid)
    formater(page, "r1", "c1", "bps")
    e = instantane(page, pid)
    assert vu(page, "r1", "c1") == "125" and valeurs(e)["r1", "c1"] == "125"
    assert vu(page, "r2", "c1") == "00123" and valeurs(e)["r2", "c1"] == "00123", "B3 strictement inchangée (texte)"
    assert valeurs(e) == valeurs(avant), "Le format seul ne convertit pas une chaîne en nombre"
    assert formats_colonnes(e) == formats_colonnes(avant), "aucun format de colonne modifié"
    assert formats_cellules(e) == {("r1", "c1"): {"kind": "bps", "decimals": 0, "currency": None}}


def test_2_format_apres_saisie_preserve_le_type_source(tableau):
    page, pid = tableau
    formater(page, "r1", "c1", "percent")
    saisir(page, "r1", "c1", "12.5")
    saisir(page, "r1", "c3", "12.5")
    formater(page, "r1", "c3", "percent")
    assert vu(page, "r1", "c1") == "12,5 %" and vu(page, "r1", "c3") == "12.5"
    e = instantane(page, pid)
    assert valeurs(e)["r1", "c1"] == 12.5 and valeurs(e)["r1", "c3"] == "12.5"


def test_3_decimales_de_6_a_0_puis_0_a_6_valeur_intacte(tableau):
    page, pid = tableau
    formater(page, "r1", "c1", "number")
    saisir(page, "r1", "c1", "12.345678")
    while not bouton(page, "Ajouter une décimale").is_disabled():
        bouton(page, "Ajouter une décimale").click()
    assert vu(page, "r1", "c1") == "12,345678"
    for _ in range(6):
        bouton(page, "Réduire les décimales").click()
    assert vu(page, "r1", "c1") == "12"
    for _ in range(6):
        bouton(page, "Ajouter une décimale").click()
    assert vu(page, "r1", "c1") == "12,345678"
    for kind in ("percent", "bps", "currency", "number"):
        page.locator(FMT).select_option(kind)
        assert valeurs(instantane(page, pid))["r1", "c1"] == 12.345678, kind


def test_4_textes_ambigus_jamais_convertis(tableau):
    page, pid = tableau
    for r, t in (("r1", "00123"), ("r2", "1.234"), ("r3", "1,234")):
        saisir(page, r, "c1", t)
    saisir(page, "r1", "c3", "ID-42")
    avant = instantane(page, pid)
    td(page, "r1", "c1").click()
    td(page, "r3", "c1").click(modifiers=["Shift"])
    page.locator(FMT).select_option("number")
    formater(page, "r1", "c3", "number")
    e = instantane(page, pid)
    assert valeurs(e) == valeurs(avant), "aucune conversion ambiguë ni silencieuse"
    assert [vu(page, r, "c1") for r in ("r1", "r2", "r3")] + [vu(page, "r1", "c3")] == ["00123", "1.234", "1,234", "ID-42"]
    assert all(isinstance(valeurs(e)[r,c],str) for r,c in [('r1','c1'),('r2','c1'),('r3','c1'),('r1','c3')]), "type Texte conservé"
    assert set(formats_cellules(e)) == {("r1", "c1"), ("r2", "c1"), ("r3", "c1"), ("r1", "c3")}


def test_5_portee_cellule_plage_colonne_tableau(tableau):
    page, pid = tableau
    avant = instantane(page, pid)
    formater(page, "r2", "c1", "percent")                                    # cellule
    e = instantane(page, pid)
    assert set(formats_cellules(e)) == {("r2", "c1")} and formats_colonnes(e) == formats_colonnes(avant)
    td(page, "r2", "c2").click()                                             # plage r2/c2 → r3/c3
    td(page, "r3", "c3").click(modifiers=["Shift"])
    page.locator(FMT).select_option("bps")
    e = instantane(page, pid)
    assert set(formats_cellules(e)) == {("r2", "c1"), ("r2", "c2"), ("r2", "c3"), ("r3", "c2"), ("r3", "c3")}
    assert formats_colonnes(e) == formats_colonnes(avant)
    colonne_entiere(page, "c2")                                              # colonne entière : en-tête → dernière ligne
    page.locator(FMT).select_option("number")
    e = instantane(page, pid)
    assert formats_colonnes(e)["c2"]["kind"] == "number" and formats_colonnes(e)["c1"] == formats_colonnes(avant)["c1"]
    assert not any(c == "c2" for _, c in formats_cellules(e)), "formats individuels de la colonne remplacés (décision V3)"
    td(page, "r1", "c1").click()                                             # tableau entier (Alt + clic, TASK 12)
    td(page, "r1", "c1").click(modifiers=["Alt"])
    page.locator(FMT).select_option("currency")
    e = instantane(page, pid)
    assert {f["kind"] for f in formats_colonnes(e).values()} == {"currency"} and formats_cellules(e) == {}
    assert valeurs(e) == valeurs(avant) and e["bindings"] == avant["bindings"]


def test_6_devise_eur_par_defaut_puis_usd_sans_conversion(tableau):
    page, pid = tableau
    formater(page, "r1", "c1", "currency")
    saisir(page, "r1", "c1", "1250.5")
    assert page.locator(DEVISE).input_value() == "EUR" and vu(page, "r1", "c1") == "1 250,50 €"
    page.locator(DEVISE).select_option("USD")
    e = instantane(page, pid)
    assert valeurs(e)["r1", "c1"] == 1250.5, "aucune conversion de change"
    assert formats_cellules(e)[("r1", "c1")] == {"kind": "currency", "decimals": 2, "currency": "USD"}


def test_7_cellule_reliee_historique_et_rechargement(tableau):
    page, pid = tableau
    avant = instantane(page, pid)
    formater(page, "r1", "c2", "percent")
    apres = instantane(page, pid)
    assert valeurs(apres) == valeurs(avant) and apres["bindings"] == avant["bindings"] and apres["content"] == avant["content"]
    assert set(formats_cellules(apres)) == {("r1", "c2")} and "%" in vu(page, "r1", "c2")
    annuler(page)
    assert instantane(page, pid) == avant
    annuler(page, "Control+y")
    assert instantane(page, pid) == apres
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab']")
    assert el_serveur(page, pid, "el-tab") == apres and "%" in vu(page, "r1", "c2")


def test_8_parite_contrat_navigateur(tableau):
    """Format de cellule : accepté par contrats.js s'il suit le schéma du format de colonne, refusé sinon."""
    page, _ = tableau
    r = page.evaluate("""() => {
      const U = DeckMaker.utils, p = U.createBlankProject(), e = DeckMaker.workspace.tableStructure.create(2, 2).element;
      p.slides[0].elements = [e];
      const essai = f => { const q = U.clone(p); q.slides[0].elements[0].style.cellStyles = {r1: {c1: {format: f}}}; return U.validateProject(q).ok; };
      const entete = f => { const q = U.clone(p); q.slides[0].elements[0].style.headerCellStyles = {c1: {format: f}}; return U.validateProject(q).ok; };
      return [essai({kind: 'bps', decimals: 0, currency: null}), essai({kind: 'currency', decimals: 2, currency: 'EUR'}),
              essai({kind: 'percent', decimals: 6, currency: null}), essai(null),
              essai({kind: 'inconnu', decimals: 0, currency: null}), essai({kind: 'number', decimals: 7, currency: null}),
              essai({kind: 'number', decimals: 2}), essai({kind: 'currency', decimals: 2, currency: 'eur'}),
              essai({kind: 'number', decimals: 2, currency: null, x: 1}), essai('percent'),
              entete({kind: 'bps', decimals: 0, currency: null}), entete(null)];
    }""")
    # mêmes listes que tests/test_contrat_format_cellule.py (parité Python / JavaScript)
    assert r == [True] * 4 + [False] * 8


def test_9_saisie_directe_protegee_signes_milliers_six_decimales(tableau):
    page, pid = tableau
    colonne_entiere(page, "c1")
    page.locator(FMT).select_option("number")                                # colonne Nombre (D2 : 2 décimales)
    saisir(page, "r1", "c1", "1.234")                                        # ambigu, même dans une cellule formatée
    page.locator(".dm-workspace-toast", has_text="gardé en texte").wait_for(timeout=3000)
    saisir(page, "r2", "c1", "-1 234,5")
    saisir(page, "r3", "c1", "−2,123456")                               # signe moins Unicode, 6 décimales
    saisir(page, "r1", "c3", "12 34")                                        # espaces hors groupes de 3 : ambigu
    saisir(page, "r2", "c3", "0,5")
    td(page, "r1", "c3").click()
    td(page, "r2", "c3").click(modifiers=["Shift"])
    page.locator(FMT).select_option("percent")
    e = instantane(page, pid)
    v = valeurs(e)
    assert (v["r1", "c1"], v["r2", "c1"], v["r3", "c1"]) == ("1.234", -1234.5, -2.123456)
    assert (v["r1", "c3"], v["r2", "c3"]) == ("12 34", "0,5"), "P5-11 : aucun texte converti par un format"
    assert [vu(page, r, "c1") for r in ("r1", "r2", "r3")] == ["1.234", "-1 234,50", "-2,12"]
    assert [vu(page, r, "c3") for r in ("r1", "r2")] == ["12 34", "0,5"]
    assert formats_colonnes(e)["c1"] == fmt("number", 2) and formats_cellules(e) == {("r1", "c3"): fmt("percent", 1), ("r2", "c3"): fmt("percent", 1)}


def test_10_fusion_insertion_suppression_de_ligne_et_copie(tableau):
    page, pid = tableau
    formater(page, "r2", "c3", "bps")
    saisir(page, "r2", "c3", "125")
    formater(page, "r3", "c1", "percent")                                    # fusion : l'origine garde son format
    td(page, "r3", "c1").click()
    td(page, "r3", "c2").click(modifiers=["Shift"])
    onglet(page, "Disposition")
    bouton(page, "Fusionner les cellules").click()
    saisir(page, "r3", "c1", "12.5")
    assert vu(page, "r3", "c1") == "12,5 %"
    td(page, "r2", "c3").click()                                             # ligne insérée : reprend les styles de la ligne
    bouton(page, "Insérer une ligne en dessous").click()                     # qui la suit (r3, règle de table-structure.js)
    e = instantane(page, pid)
    nouvelle = [r["rowKey"] for r in e["content"]["rows"]][3]
    assert formats_cellules(e)[(nouvelle, "c1")] == fmt("percent", 1) == formats_cellules(e)[("r3", "c1")]
    assert formats_cellules(e)[("r2", "c3")] == fmt("bps", 0) and (nouvelle, "c3") not in formats_cellules(e)
    saisir(page, nouvelle, "c1", "40")
    assert vu(page, nouvelle, "c1") == "40,0 %" and valeurs(instantane(page, pid))[(nouvelle, "c1")] == 40
    td(page, nouvelle, "c3").click()                                         # suppression : ses styles partent avec elle
    bouton(page, "Supprimer la ligne").click()
    page.get_by_role("dialog", name="Confirmer la suppression").get_by_role("button", name="Supprimer les valeurs").click()   # ligne non vide
    e = instantane(page, pid)
    assert nouvelle not in (e["style"].get("cellStyles") or {}) and formats_cellules(e)[("r2", "c3")] == fmt("bps", 0)
    onglet(page, "Accueil")
    td(page, "r1", "c3").click()                                             # copie d'une plage : formats propres recopiés
    td(page, "r2", "c3").click(modifiers=["Shift"])
    clip = page.evaluate("""() => { const dt = new DataTransfer(), n = document.querySelector("[data-dm-element-id='el-tab']");
      n.dispatchEvent(new ClipboardEvent('copy', {clipboardData: dt, bubbles: true, cancelable: true}));
      return [dt.getData('text/html'), dt.getData('text/plain')]; }""")
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.evaluate("""([h, t]) => { const dt = new DataTransfer(); dt.setData('text/html', h); dt.setData('text/plain', t);
      document.querySelector('.dm-workspace-slide').dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true})); }""", clip)
    enregistrer(page)
    copie = next(x for x in serveur(page, pid)["slides"][0]["elements"] if x["kind"] == "table" and x["elementId"] != "el-tab")
    assert {f["kind"] for f in formats_cellules(copie).values()} == {"bps"} and 125 in [c["value"] for r in copie["content"]["rows"] for c in r["cells"].values()]
    assert instantane(page, pid) == e, "source inchangée"
