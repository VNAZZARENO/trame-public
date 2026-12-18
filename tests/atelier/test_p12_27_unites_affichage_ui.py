"""P12-27 — unité d'AFFICHAGE des valeurs (×1, k, M, Md) dans Accueil › Nombre, parcours réel. Données synthétiques.

Convention : affichage seul ; la valeur enregistrée, les formules, tris et liaisons ne changent jamais ; décimales indépendantes ;
Nombre et Devise seulement ; état mixte ; édition en valeur brute ; Undo/Redo, enregistrement et F5.
Banc : tableau el-tab (c1 « Fonds », c2 « Perf. » reliée en r1, c3 « Note »), formats texte."""
import os
from pathlib import Path

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler
from test_task07_avance import atelier, el_serveur, td  # noqa: F401
from test_tableaux_dimensions_bordures import enregistrer
from test_tableaux_excel import onglet
from test_collage_formats_task03 import coller_dans, format_colonne
from aides_ruban import RUBAN

N, B = "\u202f", "\u00a0"
UNITE = "select[aria-label='Unité d’affichage']"
CAPTURES = Path(os.environ["TRAME_P12_27_CAPTURES"]) if os.environ.get("TRAME_P12_27_CAPTURES") else None


def capture(page, nom):
    if CAPTURES:
        CAPTURES.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(CAPTURES / nom))


def texte(page, row, col):
    return td(page, row, col).inner_text().replace(N, " ").replace(B, " ").strip()


def unite(page):
    return page.locator(RUBAN).locator(UNITE)


def fmt(page, pid, row, col):
    """Format EFFECTIF (cellule > colonne) lu dans le projet VIVANT du Workspace (pas dans la copie enregistrée)."""
    return page.evaluate("""([r, c]) => { const e = TrameAtelier.courant().getProject().slides[0].elements.find(x => x.elementId === 'el-tab');
      const own = (((e.style.cellStyles || {})[r] || {})[c] || {}).format; return own || e.style.columnStyles[c].format; }""", [row, col])


def valeur(page, pid, row, col):
    e = el_serveur(page, pid, "el-tab")
    return next(r for r in e["content"]["rows"] if r["rowKey"] == row)["cells"][col]["value"]


def preparer(page):
    onglet(page, "Accueil")
    format_colonne(page, "r3", "c3", "number")            # colonne c3 entière en Nombre (2 décimales)
    coller_dans(page, "r1", "c3", "16546914,03")
    coller_dans(page, "r2", "c3", "-2500000")
    coller_dans(page, "r3", "c3", "1234,5")
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})


def test_unite_au_ruban_selection_mixte_decimales_edition_undo_redo_f5(atelier):  # noqa: F811
    page, pid = atelier
    preparer(page)
    assert [texte(page, r, "c3") for r in ("r1", "r2", "r3")] == ["16 546 914,03", "-2 500 000,00", "1 234,50"]
    # bouton compact : ×1 par défaut, désactivé sur une cellule Texte
    td(page, "r1", "c1").click()
    assert unite(page).is_disabled()
    td(page, "r1", "c3").click()
    assert unite(page).is_enabled() and unite(page).input_value() == "x1"
    assert [o.text_content() for o in unite(page).locator("option:not([hidden])").all()] == ["×1", "k", "M", "Md"]
    capture(page, "p12_27_ruban_unite_x1.png")
    # M sur UNE cellule : affichage 16,55 ; valeurs et autres cellules intactes
    unite(page).select_option("M")
    assert texte(page, "r1", "c3") == "16,55" and texte(page, "r2", "c3") == "-2 500 000,00"
    assert unite(page).input_value() == "M"
    capture(page, "p12_27_ruban_unite_M.png")
    enregistrer(page)
    assert valeur(page, pid, "r1", "c3") == 16546914.03                             # valeur financière d'origine conservée
    assert fmt(page, pid, "r1", "c3")["displayUnit"] == "M" and "displayUnit" not in fmt(page, pid, "r2", "c3")
    # Undo / Redo : une entrée d'historique, texte et format restaurés
    annuler(page)
    assert texte(page, "r1", "c3") == "16 546 914,03" and "displayUnit" not in fmt(page, pid, "r1", "c3")
    annuler(page, "Control+y")
    assert texte(page, "r1", "c3") == "16,55"
    # sélection mixte (M et ×1) : état « mixte » affiché, aucune application tant qu'on ne choisit pas
    td(page, "r1", "c3").click()
    td(page, "r2", "c3").click(modifiers=["Shift"])
    assert unite(page).input_value() == "mixed" and "plusieurs unités" in (unite(page).get_attribute("title") or "")
    capture(page, "p12_27_ruban_unite_mixte.png")
    # colonne entière en milliers : chaque cellule (format propre ou de colonne) prend l'unité, décimales conservées (2)
    page.locator("[data-dm-element-id='el-tab'] td[data-dm-row='r0'][data-dm-col='c3']").click()
    td(page, "r3", "c3").click(modifiers=["Shift"])
    unite(page).select_option("k")
    assert [texte(page, r, "c3") for r in ("r1", "r2", "r3")] == ["16 546,91", "-2 500,00", "1,23"]
    # décimales indépendantes de l'unité
    td(page, "r1", "c3").click()
    page.locator(RUBAN).get_by_role("button", name="Ajouter une décimale", exact=True).click()
    assert texte(page, "r1", "c3") == "16 546,914" and unite(page).input_value() == "k"
    # édition : la valeur BRUTE est présentée, jamais le texte réduit ; Échap et Entrée sans changement n'altèrent rien
    td(page, "r1", "c3").click()
    page.keyboard.press("F2")
    page.wait_for_function("() => document.activeElement && document.activeElement.isContentEditable")
    assert page.evaluate("document.activeElement.textContent") == "16546914,03"
    page.keyboard.press("Escape")
    td(page, "r1", "c3").click()
    page.keyboard.press("F2")
    page.wait_for_function("() => document.activeElement && document.activeElement.isContentEditable")
    page.keyboard.press("Enter")
    assert texte(page, "r1", "c3") == "16 546,914"
    enregistrer(page)
    assert [valeur(page, pid, r, "c3") for r in ("r1", "r2", "r3")] == [16546914.03, -2500000, 1234.5]
    # F5 : unité et affichage conservés
    page.reload()
    page.wait_for_function("window.TrameAtelier && TrameAtelier.courant()")
    assert texte(page, "r1", "c3") == "16 546,914" and texte(page, "r2", "c3") == "-2 500,00"
    assert fmt(page, pid, "r2", "c3")["displayUnit"] == "k"


def test_formats_sans_unite_devise_et_retour_au_format_precedent(atelier):  # noqa: F811
    page, pid = atelier
    preparer(page)
    td(page, "r2", "c3").click()
    unite(page).select_option("M")
    assert texte(page, "r2", "c3") == "-2,50"
    # Devise : l'unité s'applique, la devise reste, aucune conversion
    page.locator(RUBAN).locator("select[aria-label='Format de nombre']").select_option("currency")
    assert unite(page).is_enabled() and unite(page).input_value() == "M"
    assert texte(page, "r2", "c3") == "-2,50 €"
    # Pourcentage : l'unité n'existe pas ; le bouton est désactivé et la valeur reste brute
    page.locator(RUBAN).locator("select[aria-label='Format de nombre']").select_option("percent")
    assert unite(page).is_disabled() and "displayUnit" not in fmt(page, pid, "r2", "c3")
    assert texte(page, "r2", "c3").endswith("%") and "2 500 000" in texte(page, "r2", "c3")
    # Texte : idem
    page.locator(RUBAN).locator("select[aria-label='Format de nombre']").select_option("text")
    assert unite(page).is_disabled()
    enregistrer(page)
    assert valeur(page, pid, "r2", "c3") == -2500000


def test_actualisation_conserve_l_unite_sur_une_cellule_reliee(atelier):  # noqa: F811
    """Une cellule reliée (r1/c2, série DataLoader fictive) garde son unité quand sa valeur est réécrite par le chemin d'actualisation."""
    page, pid = atelier
    onglet(page, "Accueil")
    format_colonne(page, "r3", "c2", "number")
    td(page, "r1", "c2").click()
    unite(page).select_option("k")
    resultat = page.evaluate("""() => { const ws = TrameAtelier.courant(), p = ws.getProject(), e = p.slides[0].elements.find(x => x.elementId === 'el-tab');
      return ws.applyTableAutomation({ slideId: p.slides[0].slideId, elementId: 'el-tab', cells: [{ row: 'r1', col: 'c2', seriesId: 'fixture_taux|ZZTX10 XX|YIELD', universeId: 'fixture_taux',   // série fictive du banc (LIEE)
        dateRule: { kind: 'report' }, observation: { requested: '2026-10-30', observed: '2026-10-30' }, value: 4321000 }] }); }""")
    assert resultat.get("ok") is not False, resultat
    assert texte(page, "r1", "c2") == "4 321,00"                                     # 4 321 000 en milliers, 2 décimales
    assert fmt(page, pid, "r1", "c2")["displayUnit"] == "k"                          # l'unité survit à l'actualisation
    enregistrer(page)
    assert valeur(page, pid, "r1", "c2") == 4321000                                  # valeur brute écrite, jamais divisée
