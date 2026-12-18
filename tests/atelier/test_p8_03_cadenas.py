"""P8-03 — un clic sur le cadenas d'un objet verrouillé le déverrouille directement (8 - PHASE 8.md, BUG FEATURES N°3).

Vrai serveur Trame (banc_phase4.ws), données synthétiques : forme, zone de texte, tableau relié, graphique et ligne.
Vérifie : déverrouillage, aucune autre propriété modifiée (position, taille, contenu, styles, liaisons), bouton
Verrouiller du ruban synchronisé, Undo/Redo, sauvegarde puis rechargement.
"""
from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, serveur
from test_selection_alignement import enregistrer

AJOUTS = """[['sh-1', 'shape', {shapeType: 'rect'}, .05, .60, .15, .12], ['tx-1', 'text', null, .25, .60, .20, .10],
  ['ln-1', 'shape', {shapeType: 'line'}, .50, .65, .15, .01]].map(([id, kind, content, x, y, width, height]) => {
  const e = U.createElement(kind); Object.assign(e, {elementId: id, name: id, locked: true, layout: {x, y, width, height, rotation: 0}});
  if (content) Object.assign(e.content, content); return e; })"""
IDS = ['sh-1', 'tx-1', 'el-tab', 'el-pie', 'ln-1']


def elements(page, pid):
    return {e["elementId"]: e for s in serveur(page, pid)["slides"] for e in s["elements"]}


CONTEXTUELS = ".dm-workspace-ribbon__tabs [role=tab]:not([data-tab=home]):not([data-tab=insert]):not([data-tab=view])"
BOUTON = ".dm-workspace-ribbon [aria-label='Verrouiller'][aria-pressed]"


def bouton_verrouiller(page):
    """État affiché par le ruban : bouton Verrouiller de l'onglet contextuel (formes, textes, graphiques, images) et,
    pour tous les objets, l'entrée Verrouiller / Déverrouiller du menu Accueil › Organiser (seule commande des tableaux)."""
    etats = set()
    onglets = page.locator(CONTEXTUELS)
    for i in range(onglets.count()):
        onglets.nth(i).click()
        if page.locator(BOUTON).count():
            etats.add(page.locator(BOUTON).first.get_attribute('aria-pressed')); break
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Organiser").click()
    menu = page.locator(".dm-workspace-menu:not(.dm-anim-sortie):not([aria-hidden=true])")
    etats.add('true' if menu.get_by_role("menuitem", name="Déverrouiller", exact=True).count() else 'false')
    assert menu.get_by_role("menuitem", name="Verrouiller la position et la taille", exact=True).count() == (0 if 'true' in etats else 1)
    page.keyboard.press("Escape")
    return etats


def selectionner(page, eid):
    noeud = page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']")
    if eid == 'ln-1':   # une ligne ne se clique que sur son tracé
        b = noeud.bounding_box(); page.mouse.click(b["x"] + b["width"] / 2, b["y"] + b["height"] / 2)
    else:
        noeud.click(position={"x": 30, "y": 30})
    return noeud


def test_cadenas_deverrouille_sans_rien_modifier_undo_redo_rechargement(ws):  # noqa: F811
    base = elements_de_test()[:2]
    for e in base: e["locked"] = True
    page, pid = ws(base, ajouts=AJOUTS)
    enregistrer(page)
    avant = elements(page, pid)
    assert all(avant[i]["locked"] is True for i in IDS)
    for eid in IDS:
        noeud = selectionner(page, eid)
        cadenas = noeud.locator(".dm-workspace-el__lock")
        assert cadenas.is_visible(), eid
        assert bouton_verrouiller(page) == {'true'}, eid
        cadenas.click()
        page.wait_for_function(f"!document.querySelector(\".dm-workspace-slide [data-dm-element-id='{eid}']\").classList.contains('dm-workspace-el--locked')")
        assert not cadenas.is_visible(), eid
        assert bouton_verrouiller(page) == {'false'}, eid   # ruban synchronisé
        enregistrer(page)
        apres = elements(page, pid)
        attendu = dict(avant[eid], locked=False)
        assert apres[eid] == attendu, eid                         # seule la propriété locked change
        assert {k: v for k, v in apres.items() if k != eid} == {k: v for k, v in avant.items() if k != eid}
        avant = apres
    # Undo / Redo : un pas par objet, dans l'ordre inverse
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")
    enregistrer(page)
    assert elements(page, pid)['ln-1']["locked"] is True and elements(page, pid)['el-pie']["locked"] is False
    page.keyboard.press("Control+y")
    enregistrer(page)
    assert elements(page, pid) == avant
    # Rechargement : état conservé, aucun cadenas affiché
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='sh-1']")
    assert elements(page, pid) == avant
    assert page.locator(".dm-workspace-slide .dm-workspace-el--locked").count() == 0


# Groupe synthétique de deux objets verrouillés (grp-1) et un objet verrouillé hors groupe (hors-1).
AJOUTS_GROUPE = """[['ga', 'shape', .05, .55, .15, .12, 'grp-1'], ['gb', 'text', .25, .55, .20, .10, 'grp-1'],
  ['hors-1', 'shape', .60, .55, .15, .12, null]].map(([id, kind, x, y, width, height, groupId]) => {
  const e = U.createElement(kind); Object.assign(e, {elementId: id, name: id, locked: true, groupId, layout: {x, y, width, height, rotation: 0}});
  return e; })"""
MEMBRES = ['ga', 'gb']


def test_cadenas_membre_groupe_comme_le_ruban(ws):  # noqa: F811
    """Contre-audit P8-03 : groupe sélectionné, clic sur le cadenas d'UN membre. Comportement conservé : même commande
    que le ruban (changeSelected → 'group-lock'), tout le groupe est déverrouillé en un seul pas d'historique ; rien
    d'autre ne change (hors groupe, tableau relié, graphique)."""
    page, pid = ws(elements_de_test()[:2], ajouts=AJOUTS_GROUPE)
    enregistrer(page)
    avant = elements(page, pid)
    assert all(avant[i]["locked"] is True and avant[i]["groupId"] == 'grp-1' for i in MEMBRES)
    selectionner(page, 'ga')
    selection = page.locator(".dm-workspace-slide .dm-workspace-el--selected")
    assert selection.count() == 2                                   # le clic sur un membre sélectionne le groupe
    page.locator(".dm-workspace-slide [data-dm-element-id='ga'] .dm-workspace-el__lock").click()
    page.wait_for_function("!document.querySelector('.dm-workspace-slide .dm-workspace-el--selected.dm-workspace-el--locked')")
    enregistrer(page)
    apres = elements(page, pid)
    for eid in MEMBRES:
        assert apres[eid] == dict(avant[eid], locked=False), eid    # les deux membres, et seulement locked
    assert {k: v for k, v in apres.items() if k not in MEMBRES} == {k: v for k, v in avant.items() if k not in MEMBRES}
    assert apres['hors-1']["locked"] is True
    # Undo / Redo : un seul pas pour le groupe
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z"); enregistrer(page)
    assert elements(page, pid) == avant
    page.keyboard.press("Control+y"); enregistrer(page)
    assert elements(page, pid) == apres
    # Même résultat que la commande du ruban (Accueil › Organiser › Déverrouiller) sur le même groupe
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z"); enregistrer(page)
    assert elements(page, pid) == avant
    selectionner(page, 'ga')
    assert selection.count() == 2
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Organiser").click()
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie):not([aria-hidden=true])").get_by_role("menuitem", name="Déverrouiller", exact=True).click()
    enregistrer(page)
    assert elements(page, pid) == apres
