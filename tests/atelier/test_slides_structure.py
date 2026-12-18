"""T05.28 (lots B, C, D, contrat poc-2 v1.4) — sections, slides masquées, dispositions persistantes et réinitialisation,
dans la vraie application Trame (Edge). Chaque commande : rendu, JSON enregistré (PUT 200 exigé), un pas d'annulation,
rechargement. Liaison financière réelle du faux DataLoader (séries fictives « ZZ… XX ») ; aucune donnée réelle.

Projet « Structure » : disposition PowerPoint « Titre et contenu » (titre, contenu, image ; décor : bandeau et numéro de
page) ; slides 1 à 4 rattachées (la 3 porte un graphique RELIÉ dans l'emplacement de contenu), slide 5 ancienne (sans
disposition), slide 6 masquée ; sections « Introduction » (1-2), « Marchés » (3-4), « Annexes » (5-6).
"""
import json
import re

import pytest

from test_panneau_donnees import GRAPHE, trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import enregistrer
from test_slides_lot_a import annuler, article, assert_uniques, champ_dialogue, mini, ordre, ruban, serveur

CREER = """async ([graphe, nom, avecStructure]) => {
  const U = DeckMaker.utils;
  const cree = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom, auteur: 'Test'})})).json();
  const p = await (await fetch('api/projets/' + cree.projectId)).json();
  const cadre = (x, y, w, h) => ({x, y, width: w, height: h, rotation: 0});
  const texte = (t, box, extra) => { const e = U.createElement('text', {content: {text: t}}); e.layout = cadre(...box); return Object.assign(e, extra || {}); };
  const bandeau = () => { const e = U.createElement('shape'); Object.assign(e, {locked: true, name: 'Masque — bandeau', decor: true, layout: cadre(0, 0.92, 1, 0.08)});
    e.style.fill = '#1D4274'; return e; };
  const numero = (n) => texte(String(n), [0.9, 0.93, 0.06, 0.05], {locked: true, name: 'Masque — numéro', decor: true, slideNumber: true});
  const TITRE = {placeholderKey: 'title-0', kind: 'text', layout: cadre(0.05, 0.05, 0.9, 0.13),
    style: {fontSizePt: 32, bold: true, color: '#101828', align: 'left', verticalAlign: 'middle'}, prompt: 'Cliquez pour ajouter un titre'};
  const CORPS = {placeholderKey: 'object-1', kind: 'object', layout: cadre(0.05, 0.22, 0.9, 0.66),
    style: {fontSizePt: 18}, prompt: 'Cliquez pour ajouter du texte'};
  const IMAGE = {placeholderKey: 'picture-2', kind: 'object', layout: cadre(0.6, 0.6, 0.3, 0.25), style: {}, prompt: ''};
  const lay = {layoutId: 'lay-tc', name: 'Titre et contenu', origin: 'pptx', background: '#FFFFFF',
    placeholders: [TITRE, CORPS, IMAGE], decor: [bandeau(), numero(1)]};
  const s = [1, 2, 3, 4, 5, 6].map(i => ({slideId: 'sld-' + i, name: 'S' + i, background: '#FFFFFF', elements: []}));
  if (avecStructure) {
    for (let i = 0; i < 4; i++) {
      s[i].layoutId = 'lay-tc';
      s[i].elements.push(bandeau(), numero(i + 1), texte('Titre ' + (i + 1), [0.05, 0.05, 0.9, 0.13], {name: 'Titre', placeholderKey: 'title-0'}));
      Object.assign(s[i].elements[2].style, {fontSizePt: 32, bold: true, verticalAlign: 'middle'});
    }
    s[0].elements.push(texte('Corps 1', [0.05, 0.22, 0.9, 0.66], {name: 'Contenu', placeholderKey: 'object-1'}));
    const ch = U.createElement('chart');
    Object.assign(ch, {placeholderKey: 'object-1', layout: cadre(0.05, 0.22, 0.9, 0.66)});
    Object.assign(ch.bindings[0], {label: 'Série graphe', seriesId: graphe, universeId: 'fixture_actions'});
    s[2].elements.push(ch);
    s[4].elements.push(texte('Ancienne slide', [0.1, 0.1, 0.5, 0.2], {name: 'Libre'}));
    s[5].hidden = true;
    s[5].elements.push(texte('Contenu masqué', [0.1, 0.3, 0.5, 0.2], {name: 'Masqué'}));
    p.layouts = [lay];
    p.sections = [{sectionId: 'sec-i', name: 'Introduction', startSlideId: 'sld-1'}, {sectionId: 'sec-m', name: 'Marchés', startSlideId: 'sld-3'},
                  {sectionId: 'sec-a', name: 'Annexes', startSlideId: 'sld-5'}];
  }
  p.slides = s;
  const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
  return p.projectId;
}"""


@pytest.fixture
def banc(navigateur, trame):  # noqa: F811
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    # exception absorbée par l'enveloppe safe() du Workspace : journalisée « DM_E_UNKNOWN », elle fait échouer le test
    page.on("console", lambda m: m.type == "error" and "DM_E_UNKNOWN" in m.text and erreurs.append(m.text))
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    ids = {"structure": page.evaluate(CREER, [GRAPHE, "Structure", True]), "simple": page.evaluate(CREER, [GRAPHE, "Simple", False])}

    def ouvrir(cle):
        page.goto(f"{trame}/projets/{ids[cle]}")
        page.wait_for_selector(".dm-workspace-thumb")
        return page

    ouvrir("structure")
    yield page, ids, ouvrir
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


# -- aides -------------------------------------------------------------------------------------------------

def entetes(page):
    return page.eval_on_selector_all(".dm-workspace-section", "l => l.map(n => [n.querySelector('.dm-workspace-section__name').textContent, "
                                     "+n.querySelector('.dm-workspace-section__count').textContent])")


def entete(page, nom):
    return page.locator(".dm-workspace-section").filter(has=page.locator(".dm-workspace-section__name", has_text=re.compile("^" + re.escape(nom) + "$")))


def visibles(page):
    """Miniatures réellement affichées (boîte non vide), pas seulement sans attribut hidden."""
    return page.eval_on_selector_all(".dm-workspace-thumbs__list .dm-workspace-thumb",
                                     "l => l.filter(n => n.getBoundingClientRect().height > 0).map(n => n.getAttribute('data-dm-slide-id'))")


def sections_serveur(page, pid):
    p = serveur(page, pid)
    ordre_ = [s["slideId"] for s in p["slides"]]
    return [(s["name"], ordre_.index(s["startSlideId"])) for s in p.get("sections", [])]


def menu_section(page, nom, libelle):
    entete(page, nom).locator(".dm-workspace-section__toggle").click(button="right")
    article(page, libelle).click()


def dialogue_saisie(page, valeur, bouton):
    champ = champ_dialogue(page)
    champ.fill(valeur)
    page.locator(".dm-workspace-overlay:not(.dm-anim-sortie) .dm-workspace-dialog").get_by_role("button", name=bouton, exact=True).click()


def element(page, pid, slide, eid=None, cle=None):
    s = next(d for d in serveur(page, pid)["slides"] if d["slideId"] == slide)
    return next(e for e in s["elements"] if (eid and e["elementId"] == eid) or (cle and e.get("placeholderKey") == cle))


def clic_element(page, eid):
    page.locator(f'.dm-workspace-slide [data-dm-element-id="{eid}"]').click()


# -- B. sections ---------------------------------------------------------------------------------------------

def test_sections_affichage_reduire_developper_preference_hors_projet(banc):
    page, ids, ouvrir = banc
    assert entetes(page) == [["Introduction", 2], ["Marchés", 2], ["Annexes", 2]]
    avant = serveur(page, ids["structure"])
    entete(page, "Marchés").locator(".dm-workspace-section__toggle").click()
    assert visibles(page) == ["sld-1", "sld-2", "sld-5", "sld-6"] and entete(page, "Marchés").get_attribute("class").endswith("--collapsed")
    assert entete(page, "Marchés").locator("button").first.get_attribute("aria-expanded") == "false"
    page.reload()
    page.wait_for_selector(".dm-workspace-thumb")
    assert visibles(page) == ["sld-1", "sld-2", "sld-5", "sld-6"], "préférence du navigateur gardée"
    assert serveur(page, ids["structure"]) == avant and page.locator("[data-ref=btnUndo]").is_disabled(), "projet et historique inchangés"
    mini(page, 1).click()
    page.keyboard.press("ArrowDown")                          # vers une slide d'une section réduite : elle se développe
    assert visibles(page) == ["sld-1", "sld-2", "sld-3", "sld-4", "sld-5", "sld-6"]
    assert page.locator(".dm-workspace-thumb--active").get_attribute("data-dm-slide-id") == "sld-3"
    menu_section(page, "Annexes", "Tout réduire")
    assert visibles(page) == []
    menu_section(page, "Annexes", "Tout développer")
    assert len(visibles(page)) == 6


def test_sections_creer_renommer_supprimer_sans_perte(banc):
    page, ids, ouvrir = banc
    pid = ids["structure"]
    mini(page, 1).click(button="right")
    article(page, "Ajouter une section ici…").click()
    dialogue_saisie(page, "  Contexte \t macro ", "Ajouter")
    assert entetes(page) == [["Introduction", 1], ["Contexte macro", 1], ["Marchés", 2], ["Annexes", 2]]
    enregistrer(page)
    assert sections_serveur(page, pid) == [("Introduction", 0), ("Contexte macro", 1), ("Marchés", 2), ("Annexes", 4)]
    entete(page, "Contexte macro").locator(".dm-workspace-section__toggle").dblclick()
    dialogue_saisie(page, "Macro", "Renommer")
    assert [e[0] for e in entetes(page)] == ["Introduction", "Macro", "Marchés", "Annexes"]
    assert len(visibles(page)) == 6, "le double-clic de renommage ne laisse pas la section réduite"
    menu_section(page, "Marchés", "Supprimer la section (garder les slides)")
    assert entetes(page) == [["Introduction", 1], ["Macro", 3], ["Annexes", 2]], "les slides rejoignent la section précédente"
    assert ordre(page) == ["sld-1", "sld-2", "sld-3", "sld-4", "sld-5", "sld-6"]
    menu_section(page, "Introduction", "Supprimer la section (garder les slides)")
    assert entetes(page) == [["Macro", 4], ["Annexes", 2]], "première section supprimée : la suivante commence à la slide 1"
    enregistrer(page)
    p = serveur(page, pid)
    assert sections_serveur(page, pid) == [("Macro", 0), ("Annexes", 4)] and len(p["slides"]) == 6
    annuler(page)
    annuler(page)
    annuler(page)                                            # trois pas : suppression, suppression, renommage
    assert [e[0] for e in entetes(page)] == ["Introduction", "Contexte macro", "Marchés", "Annexes"]
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+y")
    assert [e[0] for e in entetes(page)] == ["Introduction", "Macro", "Marchés", "Annexes"]


def test_sections_deplacer_et_slides_entre_sections(banc):
    page, ids, ouvrir = banc
    pid = ids["structure"]
    menu_section(page, "Introduction", "Descendre la section")
    assert ordre(page) == ["sld-3", "sld-4", "sld-1", "sld-2", "sld-5", "sld-6"]
    assert [e[0] for e in entetes(page)] == ["Marchés", "Introduction", "Annexes"]
    annuler(page)
    assert ordre(page) == ["sld-1", "sld-2", "sld-3", "sld-4", "sld-5", "sld-6"]
    mini(page, 1).click()
    page.keyboard.press("Alt+ArrowDown")                     # dernière slide d'« Introduction » → dans « Marchés »
    assert ordre(page) == ["sld-1", "sld-3", "sld-2", "sld-4", "sld-5", "sld-6"]
    assert entetes(page) == [["Introduction", 1], ["Marchés", 3], ["Annexes", 2]]
    # glisser-déposer sur l'en-tête « Annexes » : la slide rejoint cette section, en tête
    mini(page, 0).drag_to(entete(page, "Annexes"))
    assert ordre(page)[3] == "sld-1" and entetes(page) == [["Marchés", 3], ["Annexes", 3]], "« Introduction » vidée : retirée"
    assert any("Section « Introduction » retirée" in x for x in page.locator(".dm-workspace-toast").all_inner_texts())
    # duplication et collage : la copie rejoint la section du point d'insertion
    mini(page, 0).click()
    page.keyboard.press("Control+d")
    assert entetes(page) == [["Marchés", 4], ["Annexes", 3]]
    enregistrer(page)
    p = serveur(page, pid)
    assert_uniques(p)
    assert sections_serveur(page, pid) == [("Marchés", 0), ("Annexes", 4)] and len(p["slides"]) == 7
    # supprimer une section et ses slides : confirmation, puis section retirée avec elles
    menu_section(page, "Annexes", "Supprimer la section et ses slides…")
    page.locator(".dm-workspace-overlay:not(.dm-anim-sortie) .dm-workspace-dialog").get_by_role("button", name="Supprimer", exact=True).click()
    assert len(ordre(page)) == 4 and entetes(page) == [["Marchés", 4]]
    annuler(page)
    assert len(ordre(page)) == 7 and [e[0] for e in entetes(page)] == ["Marchés", "Annexes"]


def test_presentation_sans_section(banc):
    page, ids, ouvrir = banc
    ouvrir("simple")
    assert entetes(page) == [] and len(ordre(page)) == 6
    mini(page, 2).click(button="right")
    article(page, "Ajouter une section ici…").click()
    dialogue_saisie(page, "Résultats", "Ajouter")
    assert entetes(page) == [["Section par défaut", 2], ["Résultats", 4]]
    enregistrer(page)
    assert sections_serveur(page, ids["simple"]) == [("Section par défaut", 0), ("Résultats", 2)]
    annuler(page)
    assert entetes(page) == []
    enregistrer(page)
    assert "sections" not in serveur(page, ids["simple"])


# -- C. slides masquées ----------------------------------------------------------------------------------------

def test_masquer_afficher_compteurs_sauvegarde_annulation(banc):
    page, ids, ouvrir = banc
    pid = ids["structure"]
    assert page.locator(".dm-workspace-thumbs__count").inner_text() == "(6 · 1 masquée)"
    mini(page, 1).click()
    mini(page, 2).click(modifiers=["Control"])
    mini(page, 2).click(button="right")
    article(page, "Masquer les 2 slides").click()
    assert page.locator(".dm-workspace-thumbs__count").inner_text().startswith("(6 · 3 masquées)")
    for i in (1, 2, 5):
        assert "dm-workspace-thumb--hidden" in mini(page, i).get_attribute("class") and "(masquée)" in mini(page, i).get_attribute("aria-label")
    assert "(masquée)" in page.locator(".dm-workspace-statusbar__item").first.inner_text()
    enregistrer(page)
    p = serveur(page, pid)
    assert [s.get("hidden") for s in p["slides"]] == [None, True, True, None, None, True]
    assert [len(s["elements"]) for s in p["slides"]] == [4, 3, 4, 3, 1, 1], "contenu conservé"
    annuler(page)
    assert page.locator(".dm-workspace-thumbs__count").inner_text() == "(6 · 1 masquée) · 2 sélectionnées", "sélection rétablie avec l'annulation"
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+y")
    page.reload()
    page.wait_for_selector(".dm-workspace-thumb")
    assert "dm-workspace-thumb--hidden" in mini(page, 1).get_attribute("class")
    # ruban : bouton enfoncé pour une slide masquée ; il la réaffiche (clé retirée du JSON)
    mini(page, 5).click()
    bouton = ruban(page, "Insertion").get_by_role("button", name="Masquer la slide", exact=True)
    assert bouton.get_attribute("aria-pressed") == "true"
    bouton.click()
    enregistrer(page)
    assert "hidden" not in serveur(page, pid)["slides"][5]
    assert page.locator(".dm-workspace-thumbs__count").inner_text().startswith("(6 · 2 masquées)")


# -- D. dispositions ---------------------------------------------------------------------------------------------

def test_reinitialiser_sans_perte_de_contenu_ni_de_liaison(banc):
    page, ids, ouvrir = banc
    pid = ids["structure"]
    avant = serveur(page, pid)
    graphe = next(e for e in avant["slides"][2]["elements"] if e["kind"] == "chart")
    titre1 = next(e for e in avant["slides"][0]["elements"] if e.get("placeholderKey") == "title-0")
    corps1 = next(e for e in avant["slides"][0]["elements"] if e.get("placeholderKey") == "object-1")
    # slide 1 : titre déplacé, contenu supprimé, objet ajouté à la main
    mini(page, 0).click()
    clic_element(page, titre1["elementId"])
    for _ in range(4):
        page.keyboard.press("Shift+ArrowDown")
    clic_element(page, corps1["elementId"])
    page.keyboard.press("Delete")
    ruban(page, "Insertion").get_by_role("button", name="Zone de texte", exact=True).click()
    # slide 3 : graphique relié déplacé
    mini(page, 2).click()
    clic_element(page, graphe["elementId"])
    page.keyboard.press("Shift+ArrowRight")
    enregistrer(page)
    modifie = serveur(page, pid)
    ajout = next(e for e in modifie["slides"][0]["elements"] if e["name"] == "Zone de texte")
    assert "placeholderKey" not in ajout and "decor" not in ajout, "objet ajouté : jamais rattaché ni décor"
    mini(page, 0).click()
    mini(page, 2).click(modifiers=["Control"])
    mini(page, 2).click(button="right")
    article(page, "Réinitialiser les 2 slides").click()
    texte = page.locator(".dm-workspace-overlay:not(.dm-anim-sortie) .dm-workspace-dialog").inner_text()
    assert "Réinitialiser 2 slides ?" in texte and "recréé" in texte and "ne sont pas modifiés" in texte
    page.locator(".dm-workspace-overlay:not(.dm-anim-sortie) .dm-workspace-dialog").get_by_role("button", name="Réinitialiser", exact=True).click()
    enregistrer(page)
    apres = serveur(page, pid)
    assert_uniques(apres)
    s1 = apres["slides"][0]
    t = next(e for e in s1["elements"] if e["elementId"] == titre1["elementId"])
    assert t["layout"] == avant["layouts"][0]["placeholders"][0]["layout"] and t["content"] == titre1["content"], "position rétablie, texte gardé"
    recree = [e for e in s1["elements"] if e.get("placeholderKey") == "object-1"]
    assert len(recree) == 1 and recree[0]["content"]["text"] == "Cliquez pour ajouter du texte" and recree[0]["elementId"] != corps1["elementId"]
    assert next(e for e in s1["elements"] if e["elementId"] == ajout["elementId"]) == ajout, "objet ajouté à la main intact"
    g = next(e for e in apres["slides"][2]["elements"] if e["elementId"] == graphe["elementId"])
    assert g["layout"] == avant["layouts"][0]["placeholders"][1]["layout"]
    assert g["bindings"] == graphe["bindings"] and g["content"] == graphe["content"], "liaison financière et données intactes"
    assert [s["slideId"] for s in apres["slides"]] == [s["slideId"] for s in avant["slides"]]
    annuler(page)                                            # un seul pas
    enregistrer(page)
    assert serveur(page, pid)["slides"][0] == modifie["slides"][0]


def test_appliquer_une_disposition_et_ancienne_slide(banc):
    page, ids, ouvrir = banc
    pid = ids["structure"]
    mini(page, 4).click(button="right")                      # ancienne slide : réinitialisation impossible, motif donné
    item = article(page, "Réinitialiser la slide")
    assert item.get_attribute("aria-disabled") == "true" or item.is_disabled()
    page.keyboard.press("Escape")
    mini(page, 4).click(button="right")
    article(page, "Appliquer une disposition…").click()
    page.wait_for_selector(".dm-slide-layouts")
    assert page.locator(".dm-slide-layouts__project .dm-slide-reuse__name").all_inner_texts() == ["Titre et contenu (4 slides)"]
    page.locator(".dm-slide-layouts__project .dm-slide-reuse__item label").first.click()
    page.locator(".dm-slide-layouts").get_by_role("button", name="Appliquer", exact=True).click()
    page.wait_for_selector(".dm-slide-layouts", state="detached")
    enregistrer(page)
    s5 = serveur(page, pid)["slides"][4]
    assert s5["layoutId"] == "lay-tc"
    libre = next(e for e in s5["elements"] if e["name"] == "Libre")
    assert libre["content"]["text"] == "Ancienne slide" and "placeholderKey" not in libre, "contenu existant intact"
    assert sorted(e.get("placeholderKey") for e in s5["elements"] if e.get("placeholderKey")) == ["object-1", "title-0"]
    assert len([e for e in s5["elements"] if e.get("decor")]) == 2
    numero = next(e for e in s5["elements"] if e.get("slideNumber"))
    assert numero["content"]["text"] == "5", "numéro de page à jour"
    # disposition Trame « Deux contenus » sur la slide 1 : titre et contenu rattachés par rôle, décor gardé
    mini(page, 0).click()
    ruban(page, "Insertion").get_by_role("button", name="Appliquer une disposition", exact=True).click()
    page.wait_for_selector(".dm-slide-layouts")
    page.locator(".dm-slide-layouts__grid .dm-slide-reuse__item").filter(has=page.locator(".dm-slide-reuse__name", has_text=re.compile("^Deux contenus$"))).locator("label").click()
    page.locator(".dm-slide-layouts").get_by_role("button", name="Appliquer", exact=True).click()
    page.wait_for_selector(".dm-slide-layouts", state="detached")
    enregistrer(page)
    p = serveur(page, pid)
    s1 = p["slides"][0]
    lay = next(l for l in p["layouts"] if l["layoutId"] == s1["layoutId"])
    assert lay["origin"] == "trame" and lay["name"] == "Deux contenus"
    cles = {e.get("placeholderKey"): e for e in s1["elements"] if e.get("placeholderKey")}
    assert cles["title-0"]["content"]["text"] == "Titre 1" and cles["body-1"]["content"]["text"] == "Corps 1" and "body-2" in cles
    assert len([e for e in s1["elements"] if e.get("decor")]) == 2, "disposition Trame : le décor de la slide reste"


def test_slides_copiees_vers_une_autre_presentation_gardent_leur_disposition(banc):
    page, ids, ouvrir = banc
    mini(page, 2).click()
    mini(page, 5).click(modifiers=["Control"])
    charge = page.evaluate("""() => { const dt = new DataTransfer(); const t = document.querySelector('.dm-workspace-thumb--active');
        t.focus(); t.dispatchEvent(new ClipboardEvent('copy', { clipboardData: dt, bubbles: true, cancelable: true }));
        return dt.getData('text/html'); }""")
    ouvrir("simple")

    def coller(html):
        mini(page, 0).click()
        page.evaluate("""h => { const dt = new DataTransfer(); dt.setData('text/html', h); dt.setData('text/plain', 'x');
            const t = document.querySelector('.dm-workspace-thumb--active'); t.focus();
            t.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })); }""", html)

    coller(charge)
    coller(charge)                                           # 2e collage : même disposition réutilisée, pas de doublon
    enregistrer(page)
    p = serveur(page, ids["simple"])
    assert_uniques(p)
    assert len(p["slides"]) == 10 and len(p["layouts"]) == 1 and p["layouts"][0]["name"] == "Titre et contenu"
    collees = [s for s in p["slides"] if s.get("layoutId")]
    assert len(collees) == 2 and all(s["layoutId"] == p["layouts"][0]["layoutId"] for s in collees)
    assert sum(1 for s in p["slides"] if s.get("hidden")) == 2, "slide masquée collée : toujours masquée"
    g = next(e for s in collees for e in s["elements"] if e["kind"] == "chart")
    assert g["placeholderKey"] == "object-1" and g["bindings"][0]["seriesId"] == GRAPHE
    # ancienne charge (sans dispositions) : slides détachées, contenu intact, signalé
    import base64
    m = re.search(r'data-deckmaker-slides="([A-Za-z0-9+/=]+)"', charge)
    vieux = json.loads(base64.b64decode(m.group(1)).decode("utf-8"))
    del vieux["layouts"]
    coller('<div data-deckmaker-slides="' + base64.b64encode(json.dumps(vieux).encode("utf-8")).decode("ascii") + '"><p>x</p></div>')
    assert "détachée(s) de leur disposition" in page.locator(".dm-workspace-toast").last.inner_text()
    enregistrer(page)
    p = serveur(page, ids["simple"])
    assert len(p["slides"]) == 12 and len(p["layouts"]) == 1
    assert sum(1 for s in p["slides"] if not s.get("layoutId") and any(e["kind"] == "chart" for e in s["elements"])) == 1


def test_nouvelle_slide_meme_disposition_et_marqueurs_des_objets_dupliques(banc):
    page, ids, ouvrir = banc
    pid = ids["structure"]
    mini(page, 0).click(button="right")
    article(page, "Nouvelle slide avec cette disposition").click()
    enregistrer(page)
    p = serveur(page, pid)
    s = p["slides"][1]
    assert s["layoutId"] == "lay-tc" and [e.get("placeholderKey") for e in s["elements"] if e.get("placeholderKey")] == ["title-0", "object-1"]
    assert next(e for e in s["elements"] if e.get("slideNumber"))["content"]["text"] == "2"
    assert next(e for e in p["slides"][2]["elements"] if e.get("slideNumber"))["content"]["text"] == "3", "numéros suivants décalés"
    assert sections_serveur(page, pid)[:2] == [("Introduction", 0), ("Marchés", 3)], "insérée dans la section de la slide 1"
    # dupliquer un emplacement (Ctrl+D) : la copie est un objet de l'utilisateur, sans placeholderKey
    titre = next(e for e in p["slides"][0]["elements"] if e.get("placeholderKey") == "title-0")
    mini(page, 0).click()
    clic_element(page, titre["elementId"])
    page.keyboard.press("Control+d")
    enregistrer(page)
    s1 = serveur(page, pid)["slides"][0]
    assert [e.get("placeholderKey") for e in s1["elements"]].count("title-0") == 1
    assert len([e for e in s1["elements"] if e["name"] == titre["name"]]) == 2
