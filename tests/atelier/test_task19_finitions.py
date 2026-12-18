"""Compléments TASK 19 (TM-003) — galerie des modèles : aperçu honnête, erreurs compréhensibles, reprise après échec.

Banc de test_task19_creation_modele (agent 1) : serveur Trame de test sur un dossier temporaire, fichier des modèles
relu, faux DataLoader. Ne refait pas ses contrôles (copie indépendante, deux créations, modèle supprimé).
1. Galerie : aucun modèle, puis plusieurs (dont un de trois slides) ; vignette sans faux aperçu ; choix à la souris et
   au clavier ; Échap.
2. Modèle incompatible : message clair (modèle nommé, détail du serveur gardé), rien de créé, interface rétablie ;
   nouvel essai sur un modèle valide de trois slides : identités neuves, liaisons gardées, rechargement, modèle intact.
"""
import copy
import json

from test_task19_creation_modele import LIRE, MODELE, accueil, galerie, identites, serveur, snapshot  # noqa: F401
from test_task07_avance import CREER, elements_de_test

TROIS_SLIDES = """async pid => {
  const p = await (await fetch('api/projets/' + pid)).json();
  for (const n of [2, 3]) p.slides.push({slideId: 'sld-x' + n, name: 'Slide ' + n, background: '#FFFFFF', elements: []});
  const r = await fetch('api/projets/' + pid, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
}"""


def projets(page):
    return len(page.evaluate("() => fetch('api/projets').then(r => r.json())"))


def test_galerie_aucun_puis_plusieurs_modeles_apercu_honnete_et_choix(accueil):
    page, url, fichier, source, _ = accueil
    g = galerie(page, url)                                                     # aucun modèle enregistré
    assert "Aucun modèle disponible" in g.text_content() and page.locator("#creer-depuis-modele").is_disabled()
    page.keyboard.press("Escape")
    page.wait_for_selector("#modale-modeles", state="hidden")
    page.locator("#nouvelle").click()
    assert "Aucun modèle enregistré" in page.get_by_role("menuitem", name="Depuis un modèle de présentation…").text_content()
    page.keyboard.press("Escape")
    page.evaluate(TROIS_SLIDES, source)
    a = page.evaluate(MODELE, [source, "Allocation trois slides"])
    b = page.evaluate(MODELE, [page.evaluate(CREER, elements_de_test()), "Brochure"])
    g = galerie(page, url)
    cartes = g.locator("[data-choisir-modele]")
    assert [c.locator("b").text_content() for c in cartes.all()] == ["Allocation trois slides", "Brochure"]
    # aperçu : l'API des modèles n'expose pas leur contenu ; aucune image inventée, la vignette le dit
    assert g.locator(".modele-vignette img, .modele-vignette svg").count() == 0
    assert all(v.get_attribute("title") == "Aperçu non disponible pour les modèles" for v in g.locator(".modele-vignette").all())
    assert len(snapshot(fichier, a)["slides"]) == 3                            # le modèle garde ses trois slides
    cartes.nth(1).focus()
    page.keyboard.press("Space")                                               # clavier : choix sans création
    assert cartes.nth(1).get_attribute("aria-selected") == "true" and page.locator("#creer-depuis-modele").is_enabled()
    cartes.nth(0).click()                                                      # souris : le choix change
    assert [c.get_attribute("aria-selected") for c in cartes.all()] == ["true", "false"]
    assert page.url.rstrip("/") == url, "choisir ne crée rien"
    page.keyboard.press("Escape")
    page.wait_for_selector("#modale-modeles", state="hidden")
    assert {m["templateId"] for m in page.evaluate("() => fetch('api/modeles').then(r => r.json())")} >= {a, b}


def test_modele_incompatible_message_clair_reprise_et_creation_valide(accueil):
    page, url, fichier, source, creations = accueil
    page.evaluate(TROIS_SLIDES, source)
    tid = page.evaluate(MODELE, [source, "Modèle trois slides"])
    modeles = json.loads(fichier.read_text(encoding="utf-8"))
    casse = copy.deepcopy(next(m for m in modeles if m["templateId"] == tid))
    casse.update(templateId="tpl-zzzzzzzzzzzz", name="Modèle endommagé")
    casse["snapshot"].pop("slides")                                            # contenu enregistré illisible
    fichier.write_text(json.dumps(modeles + [casse]), encoding="utf-8")
    octets = fichier.read_bytes()
    nb = projets(page)
    g = galerie(page, url)
    g.locator("[data-choisir-modele='tpl-zzzzzzzzzzzz']").click()
    with page.expect_response(lambda r: r.url.endswith("/api/projets") and r.request.method == "POST") as rep:
        page.locator("#creer-depuis-modele").click()
    assert rep.value.status == 422
    etat = page.locator("#modeles-etat")
    etat.filter(has_text="endommagé ou incompatible").wait_for()
    texte = etat.text_content()
    assert "« Modèle endommagé »" in texte and "aucune présentation n'a été créée" in texte and "Détail du serveur" in texte
    assert "slides" in texte, "le détail du serveur n'est pas masqué"
    assert "erreur" in etat.get_attribute("class") and page.locator("#modale-modeles").is_visible()
    assert page.locator("#creer-depuis-modele").is_enabled() and page.url.rstrip("/") == url and projets(page) == nb
    # reprise : un autre modèle se crée normalement, sans recharger la page
    creations.clear()
    g.locator(f"[data-choisir-modele='{tid}']").click()
    assert etat.text_content() == ""                                           # l'erreur précédente s'efface au nouveau choix
    page.locator("#creer-depuis-modele").click()
    page.wait_for_url(f"{url}/projets/prj-*")
    page.wait_for_selector("[data-dm-element-id]")
    assert len(creations) == 1 and projets(page) == nb + 1
    copie = page.evaluate(LIRE, page.url.rsplit("/", 1)[1])
    modele = snapshot(fichier, tid)
    assert len(copie["slides"]) == 3 and all(not (x & y) for x, y in zip(identites(copie), identites(modele)))
    reliee = next(b for b in copie["slides"][0]["elements"][0]["bindings"] if b["seriesId"])
    assert (reliee["seriesId"], reliee["universeId"]) == ("fixture_taux|ZZTX10 XX|YIELD", "fixture_taux")
    page.reload()
    page.wait_for_selector("[data-dm-element-id]")
    assert len(page.locator(".dm-workspace-thumbs__list .dm-workspace-thumb").all()) == 3
    assert fichier.read_bytes() == octets, "ni le modèle valide ni le modèle endommagé n'ont été réécrits"
