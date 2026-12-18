"""P9-05 — sidebar Commentaires (9 - PHASE 9.md, BUG FEATURES N°7, captures 1793615588874 / 1793616649132).

Vrai serveur Trame (banc_phase4.ws), données synthétiques, nom déclaré « Test » (banc). Vérifie, sur le vrai Workspace
et dans le magasin de commentaires du serveur : ouverture / fermeture par le ruban, création, réponse, réaction
(pouce, persistante, réversible), modification, résolution, suppression, Annuler / Rétablir du magasin, défilement,
changement de slide, commentaire d'objet, fils orphelins (« Sans diapositive », réaffectation), exclusion mutuelle
avec Données, fermeture sans publication, F5.
"""
import os
from pathlib import Path

from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, serveur

PANE = "aside.dm-comments"
RUBAN = ".dm-workspace-ribbon"


def capture(page, nom):
    dossier = os.environ.get("TRAME_P9_PREUVES")
    if dossier:
        chemin = Path(dossier) / "captures"
        chemin.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(chemin / f"{nom}.png"), animations="disabled")


def magasin(page, pid):
    return page.request.get(page.url.split("/projets/")[0] + f"/api/projets/{pid}/commentaires").json()


def ecrire(page, pid, action):
    url = page.url.split("/projets/")[0] + f"/api/projets/{pid}/commentaires"
    r = page.request.put(url, data=dict(action, base=magasin(page, pid)["revision"]))
    assert r.ok, r.text()
    return r.json()


def bouton_commentaires(page):
    page.locator(RUBAN).get_by_role("tab", name="Accueil", exact=True).click()
    return page.locator(RUBAN).get_by_role("button", name="Commentaires", exact=True)


def fil(page, texte):
    return page.locator(PANE + " .dm-comment-thread").filter(has=page.locator(".dm-comment-text", has_text=texte)).first


def menu_choix(page, libelle):
    page.locator(".dm-workspace-menu:not([aria-hidden=true]) .dm-workspace-menu__item").filter(
        has=page.locator(".dm-workspace-menu__label", has_text=libelle)).first.click()


def filtre(page, libelle):
    """Menu d'en-tête des commentaires : « slide active » ou « toutes les slides » (P12-32 : le défaut est désormais « toutes »)."""
    page.locator(PANE).get_by_role("button", name="Autres actions sur les commentaires").click()
    menu_choix(page, libelle)


def test_p9_05_sidebar_commentaires(ws):  # noqa: F811
    page, pid = ws(elements_de_test())
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-tab']")
    projet_avant = serveur(page, pid)
    sid = projet_avant["slides"][0]["slideId"]

    # 1. Ouverture par le ruban : sidebar à droite, bouton pressé, Données fermé ; état vide
    page.locator(".dm-workspace-slide [data-dm-element-id='el-tab']").click(position={"x": 4, "y": 4})
    bouton_commentaires(page).click()
    pane = page.locator(PANE)
    expect(pane).to_be_visible()
    assert bouton_commentaires(page).get_attribute("aria-pressed") == "true"
    assert page.locator("[data-ref=panel]").is_hidden()
    expect(pane.get_by_role("button", name="Fermer", exact=True)).to_be_visible()
    expect(pane).to_contain_text("Aucun commentaire.")   # P12-32 : défaut = commentaires de toutes les slides
    filtre(page, "Commentaires de la slide active")      # ce parcours historique vérifie le filtre « slide active », inchangé
    expect(pane).to_contain_text("Aucun commentaire sur cette slide.")

    # 2. Nouveau commentaire sur l'objet sélectionné, puis un second sur la slide
    pane.get_by_role("button", name="Nouveau").click()
    pane.get_by_role("textbox", name="Texte du commentaire").fill("Vérifier le tableau")
    pane.get_by_role("button", name="Publier", exact=True).click()
    expect(fil(page, "Vérifier le tableau")).to_be_visible()
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})   # plus d'objet sélectionné
    pane.get_by_role("button", name="Nouveau").click()
    pane.get_by_role("textbox", name="Texte du commentaire").fill("Commentaire de slide")
    pane.get_by_role("button", name="Publier", exact=True).click()
    expect(pane.locator(".dm-comment-thread")).to_have_count(2)
    m = magasin(page, pid)["entries"]
    assert [(c["text"], c["target"], c["authorName"]) for c in m] == [
        ("Vérifier le tableau", {"slideId": sid, "elementId": "el-tab"}, "Test"), ("Commentaire de slide", {"slideId": sid, "elementId": None}, "Test")]

    # 3. Réponse (Entrée), réaction pouce (ajout, retrait, ajout), modification par le crayon
    f1 = fil(page, "Vérifier le tableau")
    f1.get_by_role("textbox", name="Répondre").fill("Fait")
    f1.get_by_role("textbox", name="Répondre").press("Enter")
    expect(f1.locator(".dm-comment--reply")).to_have_count(1)
    pouce = f1.locator(".dm-comment").first.locator(".dm-comment__like")
    pouce.click()
    expect(pouce).to_have_attribute("aria-pressed", "true")
    expect(pouce.locator(".dm-comment__likes")).to_have_text("1")
    assert magasin(page, pid)["entries"][0]["likes"] == ["Test"]
    pouce = fil(page, "Vérifier le tableau").locator(".dm-comment").first.locator(".dm-comment__like")
    pouce.click()
    expect(pouce).to_have_attribute("aria-pressed", "false")
    assert "likes" not in magasin(page, pid)["entries"][0]                      # réversible : clé retirée
    fil(page, "Vérifier le tableau").locator(".dm-comment").first.locator(".dm-comment__like").click()
    fil(page, "Vérifier le tableau").locator(".dm-comment").first.get_by_role("button", name="Modifier", exact=True).click()
    zone = page.locator(PANE + " .dm-comments__edit textarea")
    zone.fill("Vérifier le tableau (modifié)")
    page.locator(PANE).get_by_role("button", name="Enregistrer le commentaire").click()
    expect(fil(page, "Vérifier le tableau (modifié)")).to_be_visible()
    capture(page, "P9-05-creation-reponse-reaction")
    e0 = magasin(page, pid)["entries"][0]
    assert e0["text"] == "Vérifier le tableau (modifié)" and e0["editedByName"] == "Test" and e0["likes"] == ["Test"]

    # 4. « … » : résoudre le second fil ; supprimer la réponse ; Annuler / Rétablir du magasin (« … » d'en-tête)
    f2 = fil(page, "Commentaire de slide")
    f2.locator(".dm-comment").first.get_by_role("button", name="Autres actions", exact=True).click()
    menu_choix(page, "Résoudre le fil")
    expect(fil(page, "Commentaire de slide")).to_contain_text("Résolu")
    reponse = fil(page, "(modifié)").locator(".dm-comment--reply")
    reponse.get_by_role("button", name="Autres actions", exact=True).click()
    menu_choix(page, "Supprimer la réponse")
    expect(fil(page, "(modifié)").locator(".dm-comment--reply")).to_have_count(0)
    pane.get_by_role("button", name="Autres actions sur les commentaires").click()
    menu_choix(page, "Annuler la dernière modification de commentaire")
    expect(fil(page, "(modifié)").locator(".dm-comment--reply")).to_have_count(1)
    pane.get_by_role("button", name="Autres actions sur les commentaires").click()
    menu_choix(page, "Rétablir la modification de commentaire")
    expect(fil(page, "(modifié)").locator(".dm-comment--reply")).to_have_count(0)
    assert serveur(page, pid) == projet_avant                                   # le projet n'est jamais modifié

    # 5. Beaucoup de commentaires : barre de défilement dans la sidebar
    for i in range(12):
        ecrire(page, pid, {"action": "create", "parentId": None, "target": {"slideId": sid, "elementId": None}, "authorName": "Auteur synthétique", "text": f"Commentaire n° {i + 1}"})
    bouton_commentaires(page).click(); bouton_commentaires(page).click()       # fermer / rouvrir : relu du serveur
    expect(pane.locator(".dm-comment-thread")).to_have_count(14)
    liste = pane.locator(".dm-comments__list")
    assert liste.evaluate("e => e.scrollHeight > e.clientHeight + 20 && getComputedStyle(e).overflowY === 'auto'")
    capture(page, "P9-05-sidebar-plusieurs-commentaires")

    # 6. Carte d'un objet : sélectionne l'objet ; mise en évidence quand l'objet est sélectionné
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    fil(page, "(modifié)").locator(".dm-comments__ctx").click()
    assert page.evaluate("() => [...document.querySelectorAll('.dm-workspace-slide .dm-workspace-el--selected')].map(n => n.dataset.dmElementId)") == ["el-tab"]
    assert "dm-comments__card--active" in fil(page, "(modifié)").get_attribute("class")

    # 7. Exclusion mutuelle : Données ferme Commentaires ; Commentaires ferme Données ; la saisie n'est pas publiée
    pane.get_by_role("button", name="Nouveau").click()
    pane.get_by_role("textbox", name="Texte du commentaire").fill("Brouillon non publié")
    n_avant = len(magasin(page, pid)["entries"])
    page.locator(RUBAN).get_by_role("button", name="Données", exact=True).click()
    expect(page.locator("[data-ref=panel]")).to_be_visible()
    expect(pane).to_be_hidden()
    assert bouton_commentaires(page).get_attribute("aria-pressed") == "false"
    bouton_commentaires(page).click()
    expect(pane).to_be_visible()
    page.wait_for_function("() => document.querySelector('[data-ref=panel]').hidden")
    assert len(magasin(page, pid)["entries"]) == n_avant                      # rien publié à la fermeture
    expect(pane.get_by_role("textbox", name="Texte du commentaire")).to_have_value("Brouillon non publié")
    pane.get_by_role("button", name="Annuler", exact=True).click()
    pane.get_by_role("button", name="Fermer", exact=True).click()
    expect(pane).to_be_hidden()

    # 8. Autre slide : la sidebar suit la slide active ; « toutes les slides » dans le menu d'en-tête
    page.evaluate("""async id => { const U = DeckMaker.utils; const p = await (await fetch('api/projets/' + id)).json();
      const s = JSON.parse(JSON.stringify(p.slides[0])); s.slideId = 'sld-p905-b'; s.name = 'Slide B'; s.elements = [];
      p.slides.push(s); const r = await fetch('api/projets/' + id, {method: 'PUT', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})}); if (!r.ok) throw Error(await r.text()); }""", pid)
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-tab']")
    ecrire(page, pid, {"action": "create", "parentId": None, "target": {"slideId": "sld-p905-b", "elementId": None}, "authorName": "Test", "text": "Sur la slide B"})
    page.locator(".dm-workspace-thumb").nth(1).click()
    bouton_commentaires(page).click()
    expect(pane.locator(".dm-comment-thread")).to_have_count(15)   # P12-32 : après F5 le défaut est « toutes les slides »
    filtre(page, "Commentaires de la slide active")
    expect(pane.locator(".dm-comment-thread")).to_have_count(1)
    expect(pane).to_contain_text("Sur la slide B")
    pane.get_by_role("button", name="Autres actions sur les commentaires").click()
    menu_choix(page, "Commentaires de toutes les slides")
    expect(pane.locator(".dm-comment-thread")).to_have_count(15)

    # 9. F5 : réaction, résolution et modification conservées
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-tab']")
    bouton_commentaires(page).click()
    expect(fil(page, "(modifié)").locator(".dm-comment").first.locator(".dm-comment__like")).to_have_attribute("aria-pressed", "true")
    expect(fil(page, "Commentaire de slide")).to_contain_text("Résolu")

    # 10. Fil orphelin (slide B supprimée) : section « Sans diapositive », réaffectation à la slide active
    page.evaluate("""async id => { const p = await (await fetch('api/projets/' + id)).json(); p.slides = p.slides.filter(s => s.slideId !== 'sld-p905-b');
      const r = await fetch('api/projets/' + id, {method: 'PUT', headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})}); if (!r.ok) throw Error(await r.text()); }""", pid)
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-tab']")
    bouton_commentaires(page).click()
    expect(pane.locator(".dm-comments__section")).to_have_text("Sans diapositive")
    orphelin = fil(page, "Sur la slide B")
    expect(orphelin).to_contain_text("Sans diapositive · Slide B")
    capture(page, "P9-05-fil-orphelin-sans-diapositive")
    orphelin.locator(".dm-comment").first.get_by_role("button", name="Autres actions", exact=True).click()
    menu_choix(page, "Réaffecter à la slide active")
    expect(pane.locator(".dm-comments__section")).to_have_count(0)
    assert next(c for c in magasin(page, pid)["entries"] if c["text"] == "Sur la slide B")["target"] == {"slideId": sid, "elementId": None}


    # 11. Mode sombre (thème existant du Workspace) : même sidebar, jetons de couleur du thème
    page.locator("[data-ref=btnTheme]").click()
    page.wait_for_function("() => document.documentElement.getAttribute('data-theme') === 'dark'")
    capture(page, "P9-05-sidebar-mode-sombre")
    page.locator("[data-ref=btnTheme]").click()
