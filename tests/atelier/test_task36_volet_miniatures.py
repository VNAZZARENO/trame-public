"""Phase 3, TASK 36 — volet des miniatures fixe, redimensionnable et indépendant du zoom (P21b, T05.28, audit p. 18).

Vraie application Trame (Edge), banc du lot A (projets synthétiques, faux DataLoader) :
1. Dimensionnement et zoom : poignée, bornes, zooms 75 / 100 / 150 % avec et sans panneau de droite ; le volet ne bouge
   pas, ses miniatures ne changent pas d'échelle et rien ne chevauche.
2. Navigation et persistance : présentation de 30 slides, défilement, sélection multiple, déplacement d'un groupe,
   panneau ouvert puis fermé, enregistrement, F5 ; le projet reste identique hors de l'ordre voulu.
"""
from test_panneau_donnees import CELLULE, trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import enregistrer
from test_slides_lot_a import banc, choisies, mini, ordre, serveur  # noqa: F401
from test_volet_slides import BOITES, etat, glisser, ouvrir_panneau, poignee, sans_chevauchement

LONGUE = """async ([cellule]) => {
  const U = DeckMaker.utils;
  const cree = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'Longue', auteur: 'Test'})})).json();
  const p = await (await fetch('api/projets/' + cree.projectId)).json();
  p.slides = Array.from({length: 30}, (_, i) => {
    const tx = U.createElement('text');
    tx.layout = {x: 0.1, y: 0.1, width: 0.5, height: 0.2, rotation: 0};
    return {slideId: 'sld-' + (i + 1), name: 'Slide ' + (i + 1), background: '#FFFFFF', elements: [tx]};
  });
  const tb = U.createElement('table');
  tb.layout = {x: 0.5, y: 0.4, width: 0.42, height: 0.4, rotation: 0};
  tb.bindings = [{bindingId: 'binding-cellule', role: 'cell', label: 'Cellule taux', seriesId: cellule, universeId: 'fixture_taux'}];
  tb.content.rows[0].cells.c2 = {value: 1.5, bindingId: 'binding-cellule'};
  p.slides[27].elements.push(tb);
  const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
  return p.projectId;
}"""


def zoom(page, valeur):
    page.locator("select[aria-label='Niveau de zoom de la slide']").select_option(valeur)
    page.wait_for_timeout(300)


def volet_devant(page):
    """Le centre du volet appartient bien au volet (la slide zoomée ne passe jamais par-dessus)."""
    return page.evaluate("""() => { const r = document.querySelector('.dm-workspace-thumbs__list').getBoundingClientRect();
      const n = document.elementFromPoint(r.left + r.width / 2, r.top + 60); return !!(n && n.closest('.dm-workspace-thumbs')); }""")


def zoome_sans_chevauchement(page):
    """Slide zoomée plus grande que le canevas : le canevas défile, jamais par-dessus le volet ; bord gauche atteignable."""
    page.wait_for_function("document.getAnimations().every(a => a.playState !== 'running')")
    b = page.evaluate(BOITES)
    assert b["volet"]["right"] <= b["toile"]["left"] + 1 and volet_devant(page), "le canevas recouvre le volet"
    if b["panneau"]:
        assert b["toile"]["right"] <= b["panneau"]["left"] + 1
    bord = page.evaluate("""() => { const c = document.querySelector('.dm-workspace-canvas'), x = c.scrollLeft; c.scrollLeft = 0;
      const g = document.querySelector('.dm-workspace-slide').getBoundingClientRect().left - c.getBoundingClientRect().left; c.scrollLeft = x; return g; }""")
    assert bord >= 0, "bord gauche de la slide inaccessible"
    return b


def test_poignee_bornes_et_zoom_sans_chevauchement(banc):
    page, ids, ouvrir = banc
    avant = serveur(page, ids["cible"])
    e0 = etat(page)
    glisser(page, 100)                                                   # poignée : volet élargi, slide repositionnée
    e1 = etat(page)
    assert abs(e1["rail"] - (e0["rail"] + 100)) <= 2 and e1["toile"] < e0["toile"] - 80
    sans_chevauchement(page)
    glisser(page, 900)                                                   # borne haute : 420 px ou la place laissée à la slide
    haut = etat(page)["rail"]
    assert haut == int(poignee(page).get_attribute("aria-valuemax")) and haut <= 420
    glisser(page, -(haut - 150))                                         # borne basse : 140 px (au-dessus du seuil de réduction)
    assert abs(etat(page)["rail"] - 150) <= 2 and not etat(page)["reduit"]
    glisser(page, -40)
    assert etat(page)["rail"] == 140 and not etat(page)["reduit"]
    glisser(page, 160)
    reference = sans_chevauchement(page)
    largeurs = {}
    for z in ("0.75", "1", "1.5"):                                       # zoom : seul le canevas change
        zoom(page, z)
        b = zoome_sans_chevauchement(page)
        assert b["volet"] == reference["volet"] and b["echelle"] == reference["echelle"], f"volet modifié au zoom {z}"
        assert abs(b["slide"]["width"] / b["slide"]["height"] - 960 / 540) < 0.02 and volet_devant(page)
        largeurs[z] = b["slide"]["width"]
    assert abs(largeurs["1.5"] / largeurs["0.75"] - 2) < 0.02 and abs(largeurs["1"] / largeurs["0.75"] - 4 / 3) < 0.02
    ouvrir_panneau(page)                                                 # panneau de droite au zoom 150 %
    b = zoome_sans_chevauchement(page)
    assert b["volet"]["width"] == reference["volet"]["width"] and volet_devant(page)
    zoom(page, "fit")
    sans_chevauchement(page)
    page.keyboard.press("Escape")
    page.keyboard.press("Escape")                                        # panneau fermé, désélection
    assert serveur(page, ids["cible"]) == avant, "réglages d'affichage : projet inchangé"


def test_presentation_longue_defilement_selection_reorganisation_panneau_et_f5(banc):
    page, ids, ouvrir = banc
    pid = page.evaluate(LONGUE, [CELLULE])
    page.goto(page.url.rsplit("/projets/", 1)[0] + f"/projets/{pid}")
    page.wait_for_selector(".dm-workspace-thumb")
    avant = serveur(page, pid)
    glisser(page, 60)
    largeur = etat(page)["rail"]
    liste = page.locator(".dm-workspace-thumbs__list")
    assert liste.evaluate("n => n.scrollHeight > n.clientHeight * 3"), "présentation longue : le volet défile"
    mini(page, 27).scroll_into_view_if_needed()                          # défilement jusqu'à la slide 28 (tableau relié)
    mini(page, 26).click()
    mini(page, 28).click(modifiers=["Control"])
    assert choisies(page) == ["sld-27", "sld-29"] and liste.evaluate("n => n.scrollTop") > 0
    page.keyboard.press("Alt+ArrowUp")                                   # groupe remonté en bloc (règle du lot A)
    attendu = [f"sld-{i}" for i in range(1, 26)] + ["sld-27", "sld-29", "sld-26", "sld-28", "sld-30"]
    assert ordre(page) == attendu and choisies(page) == ["sld-27", "sld-29"], "sélection gardée"
    visible = page.evaluate("""() => { const l = document.querySelector('.dm-workspace-thumbs__list').getBoundingClientRect();
      const a = document.querySelector('.dm-workspace-thumb--active').getBoundingClientRect(); return a.top >= l.top - 1 && a.bottom <= l.bottom + 1; }""")
    assert visible, "la slide active reste visible dans le volet"
    mini(page, 28).click()                                               # slide 28 : tableau relié
    ouvrir_panneau(page)
    sans_chevauchement(page)
    assert etat(page)["rail"] == largeur
    page.keyboard.press("Escape")                                        # panneau fermé
    page.wait_for_function("!document.querySelector('.dm-workspace-main--panel')")
    sans_chevauchement(page)
    enregistrer(page)
    page.reload()                                                        # F5
    page.wait_for_selector(".dm-workspace-thumb")
    assert ordre(page) == attendu and etat(page)["rail"] == largeur
    sans_chevauchement(page)
    apres = serveur(page, pid)
    assert [d["slideId"] for d in apres["slides"]] == attendu
    par_id = lambda p: {d["slideId"]: d for d in p["slides"]}
    assert par_id(apres) == par_id(avant), "contenus, objets, identifiants et liaisons des slides intacts"
    meta = lambda p: {k: v for k, v in p.items() if k not in ("slides", "trame", "updatedAt")}   # updatedAt : enregistrement
    assert meta(apres) == meta(avant)
