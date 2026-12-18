"""P12-12 — graphique relié à un tableau TRAME : parcours réel (ruban Insertion, dialogue, mise à jour dynamique, Undo/Redo,
Modifier la source, enregistrement et F5). Données synthétiques ; tableau el-tab (c1 Fonds, c2 Perf., c3 Note).
Les valeurs de c2 sont des NOMBRES dans une colonne au format Texte : le graphique lit la valeur, jamais le texte affiché."""
import os
from pathlib import Path

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler
from test_task07_avance import atelier, el_serveur, td  # noqa: F401
from test_tableaux_dimensions_bordures import enregistrer
from test_tableaux_excel import onglet
from test_collage_formats_task03 import coller_dans, format_colonne
from aides_ruban import RUBAN

CAPTURES = Path(os.environ["TRAME_P12_12_CAPTURES"]) if os.environ.get("TRAME_P12_12_CAPTURES") else None


def capture(page, nom):
    if CAPTURES:
        CAPTURES.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(CAPTURES / nom))


def graphique(page):
    """Graphique relié du projet VIVANT du Workspace (ou None)."""
    return page.evaluate("""() => { const p = TrameAtelier.courant().getProject();
      for (const s of p.slides) for (const e of s.elements) if (e.kind === 'chart' && e.tableLink) return e; return null; }""")


def points(chart, cle):
    s = next(x for x in chart["content"]["series"] if x["seriesKey"] == cle)
    return [(p["x"], p["y"]) for p in s["cachedPoints"]]


def preparer(page):
    onglet(page, "Accueil")
    format_colonne(page, "r3", "c3", "number")
    coller_dans(page, "r3", "c1", "ZZ Autre")
    for row, v in (("r1", "10"), ("r2", "20"), ("r3", "30")):
        coller_dans(page, row, "c3", v)
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})


def creer(page):
    td(page, "r1", "c1").click()
    onglet(page, "Insertion")
    page.locator(RUBAN).get_by_role("button", name="Depuis un tableau", exact=True).click()
    page.wait_for_selector(".dm-tcd")
    page.wait_for_selector(".dm-tcd-preview svg, .dm-tcd-preview canvas, .dm-tcd-preview .dm-workspace-chart, .dm-tcd-preview > *")
    page.locator(".dm-tcd-foot .dm-ui-btn--primary").click()
    page.wait_for_selector(".dm-tcd", state="detached")


def test_creation_depuis_le_ruban_mise_a_jour_dynamique_undo_redo_f5(atelier):  # noqa: F811
    page, pid = atelier
    preparer(page)
    assert graphique(page) is None
    creer(page)
    ch = graphique(page)
    assert ch and ch["tableLink"]["tableElementId"] == "el-tab" and ch["tableLink"]["orientation"] == "columns"
    assert [s["label"] for s in ch["content"]["series"]] == ["Perf.", "Note"], ("noms = en-têtes du tableau", ch["tableLink"])
    # valeurs réelles : c2 est une colonne au format Texte mais ses cellules sont des nombres ; la cellule vide reste absente (jamais 0)
    assert points(ch, "s1") == [("ZZ Actions", 4.2), ("ZZ Crédit", 1.1), ("ZZ Autre", None)]
    assert points(ch, "s2") == [("ZZ Actions", 10), ("ZZ Crédit", 20), ("ZZ Autre", 30)]
    capture(page, "p12_12_graphique_cree.png")
    # actualisation dynamique : une saisie dans le tableau met à jour le graphique dans la MÊME transaction
    coller_dans(page, "r2", "c3", "25")
    assert points(graphique(page), "s2")[1] == ("ZZ Crédit", 25)
    # Annuler : le tableau ET le graphique reviennent ensemble (un seul pas d'historique)
    annuler(page)
    assert points(graphique(page), "s2")[1] == ("ZZ Crédit", 20)
    annuler(page, "Control+y")
    assert points(graphique(page), "s2")[1] == ("ZZ Crédit", 25)
    # enregistrement et rechargement : liaison, identités de séries et valeurs conservées
    enregistrer(page)
    serveur = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    sauve = next(e for d in serveur["slides"] for e in d["elements"] if e["kind"] == "chart" and e.get("tableLink"))
    assert sauve["tableLink"]["keys"] == {"c2": "s1", "c3": "s2"}
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab']")
    apres = graphique(page)
    assert apres and points(apres, "s2") == [("ZZ Actions", 10), ("ZZ Crédit", 25), ("ZZ Autre", 30)]


def test_modifier_la_source_conserve_les_personnalisations(atelier):  # noqa: F811
    page, pid = atelier
    preparer(page)
    creer(page)
    ch = graphique(page)
    couleur_avant = ch["style"]["seriesStyles"]["s2"]["color"]
    page.locator(f"[data-dm-element-id='{ch['elementId']}']").click(position={"x": 10, "y": 10})
    onglet(page, "Création de graphique")
    page.locator(RUBAN).get_by_role("button", name="Modifier la source", exact=True).click()
    page.wait_for_selector(".dm-tcd")
    assert "Modifier la source" in page.locator(".dm-tcd-title").inner_text()
    capture(page, "p12_12_modifier_la_source.png")
    page.locator(".dm-tcd-series input[type=checkbox][data-series='c2']").uncheck()          # retire la série « Perf. »
    page.locator(".dm-tcd-foot .dm-ui-btn--primary").click()
    page.wait_for_selector(".dm-tcd", state="detached")
    apres = graphique(page)
    assert [s["seriesKey"] for s in apres["content"]["series"]] == ["s2"], "identité de la série conservée"
    assert apres["style"]["seriesStyles"]["s2"]["color"] == couleur_avant, "personnalisation conservée"
    assert "s1" not in apres["style"]["seriesStyles"]
    annuler(page)
    assert [s["seriesKey"] for s in graphique(page)["content"]["series"]] == ["s1", "s2"], "Annuler rétablit la source"


def test_acces_par_le_menu_du_tableau(atelier):  # noqa: F811
    page, pid = atelier
    preparer(page)
    td(page, "r1", "c1").click(button="right")
    page.get_by_role("menuitem", name="Insérer un graphique").click()
    page.wait_for_selector(".dm-tcd")
    page.locator(".dm-tcd-foot .dm-ui-btn:not(.dm-ui-btn--primary)").click()                # Annuler : rien n'est créé
    page.wait_for_selector(".dm-tcd", state="detached")
    assert graphique(page) is None


def test_c1_source_supprimee_sans_ancienne_valeur_puis_restauree(atelier):  # noqa: F811
    page, pid = atelier
    preparer(page)
    creer(page)
    ch = graphique(page)
    noeud = f"[data-dm-element-id='{ch['elementId']}']"
    for theme in ("clair", "sombre"):   # thème réel de l'application (bouton « Thème »)
        if theme == "sombre":
            page.evaluate("() => document.documentElement.setAttribute('data-theme', 'dark')")
        page.locator(noeud).first.click(position={"x": 10, "y": 10})
        onglet(page, "Création de graphique")
        page.locator(RUBAN).get_by_role("button", name="Modifier la source", exact=True).click()
        page.wait_for_selector(".dm-tcd")
        page.wait_for_timeout(700)   # fin de l'animation d'ouverture
        capture(page, f"p12_12_dialogue_{theme}.png")
        page.locator(".dm-tcd-foot .dm-ui-btn:not(.dm-ui-btn--primary)").click()
        page.wait_for_selector(".dm-tcd", state="detached")
    page.evaluate("() => document.documentElement.removeAttribute('data-theme')")
    td(page, "r1", "c1").click()
    onglet(page, "Accueil")
    page.locator(RUBAN).get_by_role("button", name="Supprimer", exact=True).click()          # supprime l'objet tableau
    page.wait_for_selector("[data-dm-element-id='el-tab']", state="detached")
    rompu = graphique(page)
    assert [s["cachedPoints"] for s in rompu["content"]["series"]] == [[], []], "aucune ancienne valeur"
    assert rompu["tableLink"]["status"]["state"] == "broken"
    assert "indisponibles" in page.locator(noeud).first.text_content()
    capture(page, "p12_12_source_supprimee.png")
    annuler(page)
    assert points(graphique(page), "s2") == [("ZZ Actions", 10), ("ZZ Crédit", 20), ("ZZ Autre", 30)]
