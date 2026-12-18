"""V131, attentes actualisées par P12-14 : maintien sans sélection (données synthétiques, faux DataLoader).

P12-14 remplace la fermeture V131 par la conservation de la cible du panneau lors d'un clic dans le fond.
"""
from __future__ import annotations

import os
from pathlib import Path

from test_p9_06_sidebar_graphiques import app, element  # noqa: F401
from test_phase5_sidebar_donnees import etat_historique, trame  # noqa: F401

PREUVES = Path(__file__).resolve().parents[2] / "docs" / "verification" / "p10_5_v131"
SUFFIXE = os.environ.get("TRAME_V131_CAPTURE", "apres")

AJOUT = """async (pid) => {
  const U = DeckMaker.utils, p = await (await fetch(TRAME_BASE_URL + '/api/projets/' + pid)).json(), ids = {};
  const t2 = U.createElement('table'); t2.name = 'Tableau2'; t2.layout = {x: 0.5, y: 0.7, width: 0.2, height: 0.22, rotation: 0};
  const tx = U.createElement('text'); tx.name = 'Texte'; tx.layout = {x: 0.74, y: 0.72, width: 0.22, height: 0.12, rotation: 0};
  p.slides[0].elements.push(t2, tx); ids.Tableau2 = t2.elementId; ids.Texte = tx.elementId;
  const r = await fetch(TRAME_BASE_URL + '/api/projets/' + pid, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
  return ids;
}"""
OBSERVER = """() => { window.__fermetures = 0; new MutationObserver(() => { if (!document.querySelector('.dm-workspace-main--panel')) window.__fermetures++; })
  .observe(document.querySelector('.dm-workspace-root'), {attributes: true, subtree: true, attributeFilter: ['class', 'hidden']}); }"""


def ouvert(page):
    return page.locator(".dm-workspace-main--panel").count() == 1 and page.locator(".dm-workspace-panel").is_visible()


def ferme(page):
    page.wait_for_timeout(400)   # fin de l'animation de sortie existante (260 ms)
    return page.locator(".dm-workspace-main--panel").count() == 0 and not page.locator(".dm-workspace-panel").is_visible()


def ouvrir_donnees_ruban(page, eid):
    element(page, eid).locator("td").first.click() if element(page, eid).locator("td").count() else element(page, eid).click()
    page.get_by_role("button", name="Données", exact=True).click()
    page.wait_for_timeout(300)
    assert ouvert(page)


def fond(page):
    page.locator(".dm-workspace-slide").click(position={"x": 5, "y": 5})


def preparer(app):
    PREUVES.mkdir(parents=True, exist_ok=True)
    page, pid, ids = app()
    ids.update(page.evaluate(AJOUT, pid))
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['Texte']}']")
    return page, pid, ids


def test_deselection_garde_la_sidebar_et_son_espace(app):
    page, pid, ids = preparer(app)
    hist = etat_historique(page)
    ouvrir_donnees_ruban(page, ids["Tableau"])
    largeur_panneau = page.locator(".dm-workspace-panel").bounding_box()["width"]
    fond(page)
    page.wait_for_timeout(400)
    page.screenshot(path=str(PREUVES / f"deselection_{SUFFIXE}.png"))
    assert ouvert(page)
    assert largeur_panneau > 100 and page.locator(".dm-workspace-panel").is_visible()
    assert not page.get_by_text("Aucun élément sélectionné").first.is_visible() if page.get_by_text("Aucun élément sélectionné").count() else True
    assert etat_historique(page) == hist                                                       # aucune modification du projet


def test_transitions_directes_sans_fermeture(app):
    page, pid, ids = preparer(app)
    ouvrir_donnees_ruban(page, ids["Tableau"])
    page.evaluate(OBSERVER)
    element(page, ids["Tableau2"]).locator("td").first.click()          # tableau → tableau
    page.wait_for_timeout(300); assert ouvert(page)
    element(page, ids["Combiné"]).click()                               # tableau → graphique
    page.wait_for_timeout(300); assert ouvert(page)
    element(page, ids["Texte"]).click()                                 # graphique → texte
    page.wait_for_timeout(300); assert ouvert(page)
    element(page, ids["Tableau"]).locator("td").first.click()           # texte → tableau
    page.wait_for_timeout(300); assert ouvert(page)
    assert page.evaluate("window.__fermetures") == 0                    # ni fermeture ni réouverture visible
    page.locator(".dm-workspace-panel").click(position={"x": 30, "y": 300})   # interaction dans la sidebar
    page.wait_for_timeout(300); assert ouvert(page)


def test_fermeture_manuelle_changement_de_slide_et_brouillon(app):
    page, pid, ids = preparer(app)
    ouvrir_donnees_ruban(page, ids["Tableau"])
    page.locator(".dm-tdp [data-act=close]").first.click()              # fermeture manuelle (« Fermer l’onglet ») : comportement existant
    assert ferme(page)
    element(page, ids["Tableau2"]).locator("td").first.click()          # sélection ultérieure : pas d'ouverture automatique
    page.wait_for_timeout(300); assert ferme(page)
    hist = etat_historique(page)
    ouvrir_donnees_ruban(page, ids["Tableau"])
    acte = page.locator(".dm-tdp [data-act=link]")
    if acte.count():                                                    # brouillon : opération de liaison commencée, non validée
        acte.first.click(); page.wait_for_timeout(300)
    page.locator("[data-ref=btnAddSlide]").click()                      # changement de slide : plus de sélection
    assert ouvert(page)
    assert page.locator(".dm-tdp").count() == 0  # nouvelle slide : brouillon abandonné, panneau neutre
    page.keyboard.press("Control+z")                                    # retire uniquement la slide ajoutée
    page.wait_for_timeout(300)
    assert etat_historique(page)["annuler"] == hist["annuler"]           # le brouillon n'a rien écrit (aucune validation implicite)


def test_mode_sombre(app):
    page, pid, ids = preparer(app)
    page.evaluate("() => { document.documentElement.setAttribute('data-theme', 'dark'); document.dispatchEvent(new Event('trame-theme-change')); }")
    ouvrir_donnees_ruban(page, ids["Tableau"])
    page.screenshot(path=str(PREUVES / f"ouvert_sombre_{SUFFIXE}.png"))
    fond(page)
    page.wait_for_timeout(400)
    page.screenshot(path=str(PREUVES / f"deselection_sombre_{SUFFIXE}.png"))
    assert ouvert(page)
