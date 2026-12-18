"""Correctif du Batch 1 (Phase 9 batch 03) — P9-04 × copies : une copie garde EXACTEMENT les dimensions de l'original.

Origine : défaut de P9-04 (Batch 1, présent dès 4c32cb4) révélé par test_p8_integration_croisee::test_tx3 — une zone
de texte de 1 px collée sur toutes les slides était réagrandie, contre la règle P8-01. Règle validée
(16/11) : copier-coller simple et multiple, Ctrl+D, slide dupliquée, collage sur toutes les slides, groupes, objet
verrouillé gardent les dimensions (1 px compris) ; l'agrandissement automatique ne suit qu'une modification effective
du contenu ou de la typographie. Vrai serveur Trame (banc_phase4.ws), données synthétiques.
"""
from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur
from test_selection_alignement import enregistrer

H1 = 0.0014   # 1 px de haut (960 × 540 pt), règle P8-01
LONG = "Texte long qui ne tient pas dans une zone de un pixel de haut, recopié tel quel."
AJOUTS = """[['tx-px', .05, .55, false, null], ['tx-k', .40, .55, true, null], ['tx-g', .05, .80, false, 'grp-c']]
  .map(([id, x, y, locked, g]) => { const e = U.createElement('text');
    Object.assign(e, {elementId: id, name: id, locked, layout: {x, y, width: .3, height: %s, rotation: 0}});
    e.content = {text: '%s', paragraphs: [{runs: [{text: '%s', style: {}}], level: 0, list: null}]};
    if (g) Object.assign(e, {groupId: g, groupName: 'Copies'}); return e; })
  .concat([Object.assign(U.createElement('shape'), {elementId: 'sh-g', name: 'sh-g', groupId: 'grp-c', groupName: 'Copies',
    layout: {x: .40, y: .78, width: .1, height: .06, rotation: 0}})])""" % (H1, LONG, LONG)


def textes(page, pid):
    """(slide, elementId, hauteur) de chaque zone de texte copiée de tx-* (même texte)."""
    return [(i, e["elementId"], e["layout"]["height"]) for i, s in enumerate(serveur(page, pid)["slides"])
            for e in s["elements"] if e["kind"] == "text" and e["content"]["text"] == LONG]


def clic(page, eid, **kw):
    b = page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']").bounding_box()
    page.mouse.click(b["x"] + 20, b["y"] + b["height"] / 2, **kw)


def coller_toutes_les_slides(page):
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator('[aria-label="Options de collage"]').first.click()
    page.locator(".dm-workspace-menu:not([aria-hidden=true]) .dm-paste-menu__tile[aria-label='Toutes les slides — classique']").click()


def test_copies_gardent_les_dimensions_de_l_original(ws):  # noqa: F811
    page, pid = ws([], ajouts=AJOUTS)
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tx-px']")
    toutes = lambda: textes(page, pid)
    assert {h for _, _, h in toutes()} == {H1}
    # 1. Copier-coller simple, puis Ctrl+D
    clic(page, "tx-px"); page.keyboard.press("Control+c")
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5}); page.keyboard.press("Control+v")
    clic(page, "tx-px"); page.keyboard.press("Control+d")
    enregistrer(page)
    t = toutes()
    assert len(t) == 5 and {h for _, _, h in t} == {H1}, t
    # 2. Objet verrouillé copié
    clic(page, "tx-k"); page.keyboard.press("Control+c")
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5}); page.keyboard.press("Control+v")
    # 3. Groupe (texte de 1 px + forme) copié-collé : groupe recréé, dimensions gardées
    clic(page, "tx-g"); page.keyboard.press("Control+c")
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5}); page.keyboard.press("Control+v")
    enregistrer(page)
    t = toutes()
    assert len(t) == 7 and {h for _, _, h in t} == {H1}, t
    # 4. Undo / Redo
    page.keyboard.press("Escape"); page.keyboard.press("Control+z"); enregistrer(page)
    assert len(toutes()) == 6
    page.keyboard.press("Control+y"); enregistrer(page)
    assert len(toutes()) == 7 and {h for _, _, h in toutes()} == {H1}
    # 5. Slide dupliquée (Ctrl+D dans les miniatures)
    page.locator(".dm-workspace-thumb").first.click(); page.keyboard.press("Control+d")
    enregistrer(page)
    t = toutes()
    assert len(t) == 14 and {s for s, _, _ in t} == {0, 1} and {h for _, _, h in t} == {H1}, t
    # 6. Collage sur toutes les slides (P8-05.5, via la flèche de Coller)
    page.locator(".dm-workspace-thumb").first.click()
    clic(page, "tx-px"); page.keyboard.press("Control+c")
    coller_toutes_les_slides(page)
    enregistrer(page)
    t = toutes()
    assert len(t) == 16 and {h for _, _, h in t} == {H1}, t
    # 7. F5 : dimensions conservées
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tx-px']")
    assert {h for _, _, h in toutes()} == {H1}
    # 8. Le vrai agrandissement automatique reste actif : une modification du texte d'une copie l'agrandit
    copie = next(eid for s, eid, _ in toutes() if s == 0 and eid not in ("tx-px", "tx-k", "tx-g"))
    clic(page, copie); page.keyboard.press("F2"); page.keyboard.press("End"); page.keyboard.type(" Ajout.")
    page.keyboard.press("Escape")
    enregistrer(page)
    h = next(e["layout"]["height"] for e in serveur(page, pid)["slides"][0]["elements"] if e["elementId"] == copie)
    assert h > H1 * 10, h
