"""P12-32 : commentaires communs à toutes les slides, slide d'origine indiquée et cliquable (identifiant persistant, jamais le numéro).
Vrai serveur Trame, magasin de commentaires du serveur, données synthétiques. Réutilise les helpers de test_p9_05_commentaires."""
import copy
import re

from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, serveur
from test_p9_05_commentaires import PANE, bouton_commentaires, ecrire, filtre, magasin

B, C = "sld-p1232-b", "sld-p1232-c"


def modifier_projet(page, pid, script):
    """Applique `script(projet)` (JS) puis enregistre ; renvoie le projet relu."""
    page.evaluate("""async ([id, src]) => { const p = await (await fetch('api/projets/' + id)).json(); (new Function('p', src))(p);
      const r = await fetch('api/projets/' + id, {method: 'PUT', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})}); if (!r.ok) throw Error(await r.text()); }""", [pid, script])
    return serveur(page, pid)


AJOUTER_B_C = f"""
  const base = p.slides[0];
  [['{B}', 'Slide B'], ['{C}', 'Slide C']].forEach(([id, nom]) => {{ const s = JSON.parse(JSON.stringify(base)); s.slideId = id; s.name = nom; s.elements = []; p.slides.push(s); }});
"""


def preparer(page, pid):
    projet = modifier_projet(page, pid, AJOUTER_B_C)
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-tab']")
    a = projet["slides"][0]["slideId"]
    for sid, texte, elt in ((a, "Sur A", None), (B, "Sur B", None), (C, "Sur C", None), (a, "Sur tableau de A", "el-tab")):
        ecrire(page, pid, {"action": "create", "parentId": None, "target": {"slideId": sid, "elementId": elt}, "authorName": "Test", "text": texte})
    return a


def etiquette(projet, slide_id):
    i = next(k for k, s in enumerate(projet["slides"]) if s["slideId"] == slide_id)
    nom = projet["slides"][i].get("name")
    return f"Slide {i + 1}" + (f" · {nom}" if nom else "")


def carte(page, texte):
    return page.locator(PANE + " .dm-comment-thread").filter(has=page.locator(".dm-comment-text", has_text=texte)).first


def test_commun_par_defaut_origine_cliquable_et_navigation(ws):  # noqa: F811
    page, pid = ws(elements_de_test())
    a = preparer(page, pid)
    projet = serveur(page, pid)
    bouton_commentaires(page).click()
    pane = page.locator(PANE)
    # défaut : TOUS les commentaires de la présentation, indépendamment de la slide active, sans doublon
    expect(pane.locator(".dm-comment-thread")).to_have_count(4)
    entrees = [e for e in magasin(page, pid)["entries"] if e["parentId"] is None]
    assert len(entrees) == 4 and len({e["id"] for e in entrees}) == 4
    for texte, sid in (("Sur A", a), ("Sur B", B), ("Sur C", C), ("Sur tableau de A", a)):
        lien = carte(page, texte).locator(".dm-comments__slidelink")
        expect(lien).to_have_text(etiquette(projet, sid))
    # clic sur la slide d'origine : la slide s'ouvre, tous les commentaires restent affichés
    carte(page, "Sur C").locator(".dm-comments__slidelink").click()
    expect(page.locator(".dm-workspace-thumb--active")).to_have_attribute("data-dm-slide-id", C)
    expect(pane.locator(".dm-comment-thread")).to_have_count(4)
    carte(page, "Sur B").locator(".dm-comments__slidelink").click()
    expect(page.locator(".dm-workspace-thumb--active")).to_have_attribute("data-dm-slide-id", B)
    # le filtre « slide active » reste disponible
    filtre(page, "Commentaires de la slide active")
    expect(pane.locator(".dm-comment-thread")).to_have_count(1)
    expect(pane).to_contain_text("Sur B")
    filtre(page, "Commentaires de toutes les slides")
    expect(pane.locator(".dm-comment-thread")).to_have_count(4)


def test_creation_depuis_plusieurs_slides_f5_sans_doublon(ws):  # noqa: F811
    page, pid = ws(elements_de_test())
    a = preparer(page, pid)
    bouton_commentaires(page).click()
    pane = page.locator(PANE)
    for rang, texte, sid in ((1, "Créé depuis B", B), (2, "Créé depuis C", C)):
        page.locator(".dm-workspace-thumb").nth(rang).click()
        pane.get_by_role("button", name="Nouveau").click()
        expect(pane).to_contain_text("Slide d’origine : " + etiquette(serveur(page, pid), sid))   # annoncée avant publication
        pane.get_by_role("textbox", name="Texte du commentaire").fill(texte)
        pane.get_by_role("button", name="Publier", exact=True).click()
        expect(carte(page, texte)).to_be_visible()
    cibles = {e["target"]["slideId"] for e in magasin(page, pid)["entries"] if e["parentId"] is None and e["text"].startswith("Créé depuis")}
    assert cibles == {B, C}
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-tab']")
    bouton_commentaires(page).click()
    expect(page.locator(PANE + " .dm-comment-thread")).to_have_count(6)            # 4 + 2, aucun doublon après F5
    assert len([e for e in magasin(page, pid)["entries"] if e["parentId"] is None]) == 6


def test_reorganisation_association_par_identifiant(ws):  # noqa: F811
    page, pid = ws(elements_de_test())
    a = preparer(page, pid)
    avant = {e["id"]: e["target"] for e in magasin(page, pid)["entries"]}
    projet = modifier_projet(page, pid, f"const i = p.slides.findIndex(s => s.slideId === '{C}'); const [s] = p.slides.splice(i, 1); p.slides.unshift(s);")
    assert projet["slides"][0]["slideId"] == C
    page.reload()
    page.wait_for_selector(".dm-workspace-slide")
    bouton_commentaires(page).click()
    lien = carte(page, "Sur C").locator(".dm-comments__slidelink")
    expect(lien).to_have_text(etiquette(projet, C))
    assert etiquette(projet, C).startswith("Slide 1")                              # le numéro suit la réorganisation
    assert {e["id"]: e["target"] for e in magasin(page, pid)["entries"]} == avant    # l'association (slideId) n'a pas bougé
    lien.click()
    expect(page.locator(".dm-workspace-thumb--active")).to_have_attribute("data-dm-slide-id", C)


def test_suppression_de_slide_commentaire_conserve_et_signale(ws):  # noqa: F811
    page, pid = ws(elements_de_test())
    a = preparer(page, pid)
    avant = copy.deepcopy(magasin(page, pid)["entries"])
    modifier_projet(page, pid, f"p.slides = p.slides.filter(s => s.slideId !== '{B}');")
    page.reload()
    page.wait_for_selector(".dm-workspace-slide")
    bouton_commentaires(page).click()
    pane = page.locator(PANE)
    expect(pane.locator(".dm-comments__section")).to_have_text("Sans diapositive")
    expect(carte(page, "Sur B")).to_contain_text("Sans diapositive")
    expect(carte(page, "Sur B").locator(".dm-comments__slidelink")).to_have_count(0)    # pas de lien vers une slide inexistante
    apres = magasin(page, pid)["entries"]
    assert len(apres) == len(avant)                                                    # aucun commentaire perdu
    cible_b = next(e for e in apres if e["text"] == "Sur B")["target"]
    assert cible_b["slideId"] == B                                                     # jamais réaffecté en silence
    expect(pane.locator(".dm-comment-thread")).to_have_count(4)


def test_ancien_projet_sans_commentaire_et_creation(ws):  # noqa: F811
    page, pid = ws(elements_de_test())
    bouton_commentaires(page).click()
    pane = page.locator(PANE)
    expect(pane).to_contain_text("Aucun commentaire.")
    pane.get_by_role("button", name="Nouveau").click()
    pane.get_by_role("textbox", name="Texte du commentaire").fill("Premier")
    pane.get_by_role("button", name="Publier", exact=True).click()
    projet = serveur(page, pid)
    expect(carte(page, "Premier").locator(".dm-comments__slidelink")).to_have_text(etiquette(projet, projet["slides"][0]["slideId"]))
    assert re.match(r"Slide 1", carte(page, "Premier").locator(".dm-comments__slidelink").inner_text())


def test_c1_cible_figee_a_l_ouverture_brouillon_conserve(ws):  # noqa: F811
    """C1 : Nouveau sur A, navigation vers B par le lien d'un commentaire de B, Publier -> le commentaire reste sur A."""
    page, pid = ws(elements_de_test())
    a = preparer(page, pid)
    projet = serveur(page, pid)
    bouton_commentaires(page).click()
    pane = page.locator(PANE)
    pane.get_by_role("button", name="Nouveau").click()
    expect(pane).to_contain_text("Slide d’origine : " + etiquette(projet, a))
    pane.get_by_role("textbox", name="Texte du commentaire").fill("Brouillon A")
    carte(page, "Sur B").locator(".dm-comments__slidelink").click()
    expect(page.locator(".dm-workspace-thumb--active")).to_have_attribute("data-dm-slide-id", B)
    expect(pane).to_contain_text("Slide d’origine : " + etiquette(projet, a))       # l'annonce n'a pas suivi la navigation
    expect(pane.get_by_role("textbox", name="Texte du commentaire")).to_have_value("Brouillon A")   # brouillon conservé
    pane.get_by_role("button", name="Publier", exact=True).click()
    expect(carte(page, "Brouillon A")).to_be_visible()
    cible = next(e for e in magasin(page, pid)["entries"] if e["text"] == "Brouillon A")["target"]
    assert cible["slideId"] == a                                                    # jamais B
    expect(carte(page, "Brouillon A").locator(".dm-comments__slidelink")).to_have_text(etiquette(projet, a))
    page.reload()
    page.wait_for_selector(".dm-workspace-slide")
    bouton_commentaires(page).click()
    assert next(e for e in magasin(page, pid)["entries"] if e["text"] == "Brouillon A")["target"]["slideId"] == a


def test_c1_cible_supprimee_publication_refusee(ws):  # noqa: F811
    """Cible du brouillon disparue : refus explicite, texte conservé, aucune réaffectation silencieuse."""
    page, pid = ws(elements_de_test())
    a = preparer(page, pid)
    bouton_commentaires(page).click()
    pane = page.locator(PANE)
    page.locator(".dm-workspace-thumb").nth(1).click()                              # slide B active
    pane.get_by_role("button", name="Nouveau").click()
    pane.get_by_role("textbox", name="Texte du commentaire").fill("Brouillon B")
    page.locator(".dm-workspace-thumb").nth(1).click(button="right")
    page.get_by_role("menuitem", name=re.compile("Supprimer", re.I)).first.click()
    page.locator(".dm-ui-btn--danger", has_text="Supprimer").click()                      # confirmation
    expect(page.locator(".dm-workspace-thumb[data-dm-slide-id='%s']" % B)).to_have_count(0)
    expect(pane).to_contain_text("n’existe plus")
    pane.get_by_role("button", name="Publier", exact=True).click()
    expect(pane).to_contain_text("publication refusée")
    assert not [e for e in magasin(page, pid)["entries"] if e["text"] == "Brouillon B"]
    expect(pane.get_by_role("textbox", name="Texte du commentaire")).to_have_value("Brouillon B")


def test_c2_element_cible_supprime_publication_refusee(ws):  # noqa: F811
    """C2 : élément visé supprimé (slide conservée) : refus sans envoi, brouillon conservé, pas de repli sur la slide."""
    page, pid = ws(elements_de_test())
    preparer(page, pid)
    element = page.locator(".dm-workspace-slide [data-dm-element-id='el-pie']")      # pas le tableau : Suppr n'y efface que les cellules
    element.click()
    eid = element.get_attribute("data-dm-element-id")
    bouton_commentaires(page).click()
    pane = page.locator(PANE)
    pane.get_by_role("button", name="Nouveau").click()
    pane.get_by_role("textbox", name="Texte du commentaire").fill("Brouillon E")
    element.click()
    page.keyboard.press("Delete")
    expect(page.locator(".dm-workspace-slide [data-dm-element-id='%s']" % eid)).to_have_count(0)
    envois = []
    page.on("request", lambda r: envois.append(r.url) if r.method != "GET" and "commentaires" in r.url else None)
    pane.get_by_role("button", name="Publier", exact=True).click()
    expect(pane.get_by_role("status")).to_contain_text("publication refusée")
    assert not envois
    assert not [e for e in magasin(page, pid)["entries"] if e["text"] == "Brouillon E"]
    expect(pane.get_by_role("textbox", name="Texte du commentaire")).to_have_value("Brouillon E")


def test_c3_nouveau_ne_reaffecte_pas_le_brouillon(ws):  # noqa: F811
    """C3 : « Nouveau » avec un brouillon actif garde son texte et sa cible ; après « Annuler », la cible suit la slide active."""
    page, pid = ws(elements_de_test())
    a = preparer(page, pid)
    bouton_commentaires(page).click()
    pane = page.locator(PANE)
    nouveau = pane.get_by_role("button", name="Nouveau")
    nouveau.click()
    pane.get_by_role("textbox", name="Texte du commentaire").fill("Brouillon A")
    page.locator(".dm-workspace-thumb").nth(1).click()
    nouveau.click()
    expect(pane.get_by_role("textbox", name="Texte du commentaire")).to_have_value("Brouillon A")
    pane.get_by_role("button", name="Publier", exact=True).click()
    expect(carte(page, "Brouillon A")).to_be_visible()
    assert next(e for e in magasin(page, pid)["entries"] if e["text"] == "Brouillon A")["target"]["slideId"] == a
    nouveau.click()
    pane.get_by_role("button", name="Annuler", exact=True).click()
    nouveau.click()
    pane.get_by_role("textbox", name="Texte du commentaire").fill("Après abandon")
    pane.get_by_role("button", name="Publier", exact=True).click()
    expect(carte(page, "Après abandon")).to_be_visible()
    assert next(e for e in magasin(page, pid)["entries"] if e["text"] == "Après abandon")["target"]["slideId"] == B
