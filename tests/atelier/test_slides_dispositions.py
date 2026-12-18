"""T05.28 (lot D, dans le contrat POC-2 actuel) — nouvelle slide d'après un décor de la présentation et une disposition
Trame (vraie application, Edge).

Décor = éléments verrouillés non reliés à une série (ce que l'import écrit pour le masque PowerPoint), avec le fond de
la slide. Vérifié : aperçus, slide insérée après la slide active, nouvelles identités, slides sources et liaisons
inchangées, élément verrouillé RELIÉ jamais pris pour du décor, un pas d'annulation, enregistrement serveur 200,
rechargement. Aucune propriété JSON ajoutée. Données synthétiques (séries fictives « ZZ… XX »)."""
import re

import pytest

from test_panneau_donnees import GRAPHE, trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import enregistrer
from test_slides_lot_a import annuler, article, assert_uniques, mini, ordre, reliees, ruban, sans_identites, serveur

CREER = """async ([graphe]) => {
  const U = DeckMaker.utils;
  const cree = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'Décors', auteur: 'Test'})})).json();
  const p = await (await fetch('api/projets/' + cree.projectId)).json();
  const forme = (nom, box, fill) => { const e = U.createElement('shape'); Object.assign(e, {locked: true, name: nom,
    layout: {x: box[0], y: box[1], width: box[2], height: box[3], rotation: 0}}); e.style.fill = fill; return e; };
  const texte = (t, box, verrou) => { const e = U.createElement('text', {content: {text: t}}); e.locked = !!verrou;
    e.layout = {x: box[0], y: box[1], width: box[2], height: box[3], rotation: 0}; if (verrou) e.name = 'Masque — ' + t; return e; };
  const decorB = () => [forme('Masque — filet', [0, 0.92, 1, 0.02], '#24528F'), texte('Pied de page', [0.05, 0.94, 0.5, 0.05], true)];
  const s1 = {slideId: 'sld-1', name: 'Couverture', background: '#F2F4F7', elements: [forme('Masque — bandeau', [0, 0, 1, 0.3], '#1D4274'), texte('Titre couverture', [0.1, 0.4, 0.8, 0.2])]};
  const s2 = {slideId: 'sld-2', name: 'Contenu 1', background: '#FFFFFF', elements: [...decorB(), texte('Texte 1', [0.1, 0.2, 0.8, 0.5])]};
  const ch = U.createElement('chart');
  Object.assign(ch, {locked: true, layout: {x: 0.1, y: 0.2, width: 0.6, height: 0.6, rotation: 0}});
  Object.assign(ch.bindings[0], {label: 'Série graphe', seriesId: graphe, universeId: 'fixture_actions'});
  const s3 = {slideId: 'sld-3', name: 'Contenu 2', background: '#FFFFFF', elements: [...decorB(), ch]};
  const s4 = {slideId: 'sld-4', name: 'Libre', background: '#FFFFFF', elements: [texte('Sans décor', [0.1, 0.1, 0.5, 0.2])]};
  p.slides = [s1, s2, s3, s4];
  const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
  return p.projectId;
}"""


@pytest.fixture
def decors(navigateur, trame):  # noqa: F811
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER, [GRAPHE])
    page.goto(f"{trame}/projets/{pid}")
    page.wait_for_selector(".dm-workspace-thumb")
    yield page, pid
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def dialogue(page):
    return page.locator(".dm-slide-layouts")


def ouvrir_dialogue(page):
    ruban(page, "Insertion").get_by_role("button", name="Nouvelle slide avec disposition", exact=True).click()
    page.wait_for_selector(".dm-slide-layouts")
    return dialogue(page)


def choix(page, groupe, libelle):
    """Cadre d'un choix du dialogue (décor ou disposition), par le début exact de sa légende."""
    return dialogue(page).locator(f".dm-slide-layouts__{groupe} .dm-slide-reuse__item").filter(
        has=page.locator(".dm-slide-reuse__name", has_text=re.compile("^" + re.escape(libelle))))


def coche(page, groupe):
    return dialogue(page).locator(f".dm-slide-layouts__{groupe} input:checked").get_attribute("value")


def decor_de(slide):
    return [e for e in slide["elements"] if e["locked"] and not any(b["seriesId"] for b in e["bindings"])]


def test_dialogue_decor_et_disposition_insere_une_slide_annulable(decors):
    page, pid = decors
    avant = serveur(page, pid)
    mini(page, 0).click()
    ouvrir_dialogue(page)
    legendes = dialogue(page).locator(".dm-slide-layouts__decors .dm-slide-reuse__name").all_inner_texts()
    assert legendes == ["Aucun (fond blanc)", "Slide 1 — Couverture", "Slide 2 — Contenu 1 (2 slides)"], "slides 2 et 3 : même décor"
    assert coche(page, "decors") == "sld-1", "décor de la slide active choisi d'emblée"
    noms = dialogue(page).locator(".dm-slide-layouts__grid .dm-slide-reuse__name").all_inner_texts()
    assert noms == ["Vierge", "Diapositive de titre", "Titre et contenu", "Deux contenus", "Comparaison", "Titre seul", "En-tête de section"]
    assert dialogue(page).locator(".dm-slide-layouts__grid .dm-slide-reuse__frame").first.locator(".dm-workspace-el").count() == 1, "aperçu : décor de la slide 1"
    choix(page, "decors", "Slide 2").locator("label").click()
    assert coche(page, "decors") == "sld-2"
    apercu = choix(page, "grid", "Deux contenus").locator(".dm-workspace-el")
    assert apercu.count() == 2 + 3, "aperçu fidèle : 2 éléments de décor + 3 zones"
    choix(page, "grid", "Deux contenus").locator("label").click()
    dialogue(page).get_by_role("button", name="Insérer la slide").click()
    page.wait_for_selector(".dm-slide-layouts", state="detached")
    assert len(ordre(page)) == 5
    nouvelle = ordre(page)[1]                                 # après la slide active (1)
    assert nouvelle not in ("sld-1", "sld-2", "sld-3", "sld-4")
    assert page.locator(".dm-workspace-thumb--active").get_attribute("data-dm-slide-id") == nouvelle
    assert page.locator(".dm-workspace-thumbs__count").inner_text() == "(5)"
    enregistrer(page)
    p = serveur(page, pid)
    assert_uniques(p)
    s = p["slides"][1]
    assert s["background"] == "#FFFFFF" and s["name"] is None
    assert [e["name"] for e in s["elements"]] == ["Masque — filet", "Masque — Pied de page", "Titre", "Contenu (gauche)", "Contenu (droite)"]
    source = avant["slides"][1]
    copies = decor_de(s)
    assert all(e.pop("decor") is True for e in copies), "contrat v1.4 : le décor copié est marqué decor"
    assert sans_identites({"slideId": "x", "elements": copies}) == sans_identites({"slideId": "x", "elements": decor_de(source)})
    assert all(not e["locked"] and e["kind"] == "text" for e in s["elements"][2:])
    # contrat v1.4 : disposition Trame enregistrée dans la présentation, zones rattachées à ses emplacements
    lay = next(l for l in p["layouts"] if l["layoutId"] == s["layoutId"])
    assert lay["origin"] == "trame" and lay["name"] == "Deux contenus" and lay["decor"] == []
    assert [e.get("placeholderKey") for e in s["elements"]] == [None, None, "title-0", "body-1", "body-2"]
    assert [e["layout"] for e in s["elements"][2:]] == [pl["layout"] for pl in lay["placeholders"]]
    assert {k: v for k, v in s["elements"][2]["style"].items() if k in ("fontSizePt", "bold")} == {"fontSizePt": 32, "bold": True}
    # sources intactes, liaison du graphique conservée et jamais copiée avec le décor
    autres = [d for d in p["slides"] if d["slideId"] != s["slideId"]]
    assert [sans_identites(d) for d in autres] == [sans_identites(d) for d in avant["slides"]]
    assert [d["slideId"] for d in autres] == ["sld-1", "sld-2", "sld-3", "sld-4"]
    assert reliees(p["slides"][3]) == [(GRAPHE, "fixture_actions")] and reliees(s) == []
    annuler(page)                                             # un seul pas
    assert ordre(page) == ["sld-1", "sld-2", "sld-3", "sld-4"]
    annuler(page, "Control+y")
    assert ordre(page)[1] == nouvelle
    page.reload()
    page.wait_for_selector(".dm-workspace-thumb")
    assert ordre(page)[1] == nouvelle


def test_menu_nouvelle_slide_avec_ce_decor_exclut_le_graphique_relie(decors):
    page, pid = decors
    mini(page, 2).click(button="right")
    item = article(page, "Nouvelle slide avec ce décor")
    assert item.get_attribute("aria-disabled") != "true"
    item.click()
    assert len(ordre(page)) == 5 and ordre(page)[:3] == ["sld-1", "sld-2", "sld-3"]
    enregistrer(page)
    p = serveur(page, pid)
    assert_uniques(p)
    s = p["slides"][3]
    assert [e["name"] for e in s["elements"]] == ["Masque — filet", "Masque — Pied de page"], "décor seul : le graphique verrouillé relié n'en fait pas partie"
    assert reliees(p["slides"][2]) == [(GRAPHE, "fixture_actions")]
    # slide sans élément verrouillé : commande désactivée, avec son motif
    page.keyboard.press("Escape")
    mini(page, 4).click(button="right")
    item = article(page, "Nouvelle slide avec ce décor")
    assert item.get_attribute("aria-disabled") == "true" or item.is_disabled()
    page.keyboard.press("Escape")
    assert len(ordre(page)) == 5


def test_sans_decor_clavier_echap_et_double_clic(decors):
    page, pid = decors
    mini(page, 3).click()                                     # slide sans décor
    ouvrir_dialogue(page)
    assert coche(page, "decors") == ""
    assert coche(page, "grid") == "title-content"
    page.keyboard.press("Escape")                             # Échap : rien n'est modifié
    page.wait_for_selector(".dm-slide-layouts", state="detached")
    assert len(ordre(page)) == 4 and page.locator("[data-ref=btnUndo]").is_disabled()
    ouvrir_dialogue(page)
    focus = dialogue(page).locator(".dm-slide-layouts__grid input:checked")
    assert focus.evaluate("n => n === document.activeElement")
    page.keyboard.press("ArrowRight")                         # radios : la flèche passe à « Deux contenus »
    assert coche(page, "grid") == "two-content"
    page.keyboard.press("Enter")
    page.wait_for_selector(".dm-slide-layouts", state="detached")
    assert len(ordre(page)) == 5
    ouvrir_dialogue(page)
    choix(page, "grid", "Diapositive de titre").dblclick()   # double-clic : insertion directe
    page.wait_for_selector(".dm-slide-layouts", state="detached")
    enregistrer(page)
    p = serveur(page, pid)
    assert_uniques(p)
    assert [d["slideId"] for d in p["slides"]][:4] == ["sld-1", "sld-2", "sld-3", "sld-4"]
    deux, titre = p["slides"][4], p["slides"][5]              # chaque insertion devient active ; la suivante va après elle
    assert [e["name"] for e in deux["elements"]] == ["Titre", "Contenu (gauche)", "Contenu (droite)"] and deux["background"] == "#FFFFFF"
    assert [e["name"] for e in titre["elements"]] == ["Titre", "Sous-titre"]
    annuler(page)
    annuler(page)
    assert ordre(page) == ["sld-1", "sld-2", "sld-3", "sld-4"]


def test_regroupement_numero_de_page_et_images_recadrees(decors):
    """Import réel : même masque, mais numéro de page figé (« 23 », « 24 ») et image recadrée extraite par slide :
    même décor. Position, nom, type ou fond différents : décors distincts. Le décor inséré est celui de la slide
    représentante, à l'identique."""
    page, pid = decors
    r = page.evaluate("""() => {
      const SO = DeckMaker.workspace.slideOps, U = DeckMaker.utils;
      const num = (t, x) => { const e = U.createElement('text', {content: {text: t}}); Object.assign(e, {locked: true, name: 'Masque — ZoneTexte 5',
        layout: {x: x, y: 0.95, width: 0.04, height: 0.04, rotation: 0}}); return e; };
      const img = src => { const e = U.createElement('image'); Object.assign(e, {locked: true, name: 'Masque — Image 3',
        layout: {x: 0.8, y: 0.02, width: 0.15, height: 0.08, rotation: 0}}); e.content.src = src; return e; };
      const s = (id, els, bg) => ({slideId: id, name: id, background: bg || '#FFFFFF', elements: els});
      const p = {slideSize: {aspectRatio: '16:9', widthPt: 960, heightPt: 540}, slides: [
        s('a', [num('23', 0.95), img('api/images/aaaaaaaaaaaaaaaaaaaaaaaa.png')]),
        s('b', [num('24', 0.95), img('api/images/bbbbbbbbbbbbbbbbbbbbbbbb.png')]),
        s('c', [num('25', 0.90), img('api/images/cccccccccccccccccccccccc.png')]),
        s('d', [num('26', 0.95), img('api/images/dddddddddddddddddddddddd.png')], '#F2F4F7'),
        s('e', [])]};
      const d = SO.presentationDecors(p);
      const n = SO.layoutSlide(p, 'blank', 'b').value.slide;
      return {groupes: d.map(x => [x.slideId, x.slideCount]), decorDeB: n.elements.map(e => e.content.text || e.content.src),
              groupesDepuisB: SO.presentationDecors(p, 'b').map(x => [x.slideId, x.slideCount]),
              actif: SO.decorOf(p, 'b') && SO.decorOf(p, 'b').slideId, sansDecor: SO.decorOf(p, 'e')};
    }""")
    assert r["groupes"] == [["a", 2], ["c", 1], ["d", 1]]
    assert r["decorDeB"] == ["24", "api/images/bbbbbbbbbbbbbbbbbbbbbbbb.png"], "la slide choisie fournit son décor exact"
    assert r["groupesDepuisB"] == [["b", 2], ["c", 1], ["d", 1]], "slide active : elle représente son groupe"
    assert r["actif"] == "b" and r["sansDecor"] is None


def test_toutes_les_dispositions_valides_navigateur_et_serveur(decors):
    page, pid = decors
    r = page.evaluate("""async (pid) => {
      const SO = DeckMaker.workspace.slideOps, U = DeckMaker.utils;
      const p = await (await fetch('api/projets/' + pid)).json();
      const ajout = [];
      for (const l of SO.LAYOUTS) for (const d of [null, 'sld-1', 'sld-2']) {
        const r = SO.layoutSlide(p, l.key, d);
        if (!r.ok) return {erreur: l.key + ' ' + r.message};
        if (r.value.layoutIsNew) p.layouts = (p.layouts || []).concat(r.value.layout);   // v1.4 : enregistrée à la 1re utilisation
        ajout.push(r.value.slide);
      }
      const refus = [SO.layoutSlide(p, 'inconnue', null).ok, SO.layoutSlide(p, 'blank', 'sld-4').ok, SO.layoutSlide(p, 'blank', 'sld-x').ok];
      p.slides = p.slides.concat(ajout);
      const v = U.validateProject(p);
      const rep = await fetch('api/projets/' + pid, {method: 'PUT', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
      return {n: ajout.length, valide: v.ok, http: rep.status, refus};
    }""", pid)
    assert r == {"n": 21, "valide": True, "http": 200, "refus": [False, False, False]}
    p = serveur(page, pid)
    assert len(p["slides"]) == 25 and sorted(l["name"] for l in p["layouts"]) == sorted(l for l in [
        "Vierge", "Diapositive de titre", "Titre et contenu", "Deux contenus", "Comparaison", "Titre seul", "En-tête de section"])
    assert_uniques(p)
