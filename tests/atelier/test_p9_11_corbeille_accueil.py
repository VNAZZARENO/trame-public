"""P9-11 — Corbeille sur la vraie page d'accueil TRAME (barre de gauche, cartes existantes, bouton Restaurer).

Vrai serveur Trame (banc_phase4), données synthétiques. Suppression en deux clics (inchangée) → la présentation quitte
les listes et entre dans la Corbeille (lien sous Historique) ; Restaurer la remet, même identifiant ; favoris gardés
(masqués de la barre tant que la présentation est à la corbeille) ; F5 ; état vide ; réouverture dans le Workspace.
"""
import os
from pathlib import Path

from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur


def capture(page, nom):
    dossier = os.environ.get("TRAME_P9_PREUVES")
    if dossier:
        chemin = Path(dossier) / "captures"
        chemin.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(chemin / f"{nom}.png"), animations="disabled")


def carte(page, conteneur, pid):
    return page.locator(f"{conteneur} [data-id='{pid}']").first


def favoris(page):
    return page.evaluate("() => JSON.parse(localStorage.getItem('trame-favoris') || '{\"favoris\":[]}').favoris")


def test_p9_11_corbeille_accueil_restaurer_favoris(ws):  # noqa: F811
    page, pid = ws()
    base = page.url.split("/projets/")[0]
    avant = serveur(page, pid)
    temoin = page.request.post(base + "/api/projets", data={"nom": "Témoin corbeille", "auteur": "Test"}).json()["projectId"]
    page.goto(base + "/"); page.wait_for_selector(f"#recentes [data-id='{pid}']")
    # 1. Accueil : « Corbeille » sous Historique dans la barre de gauche ; favori posé sur la présentation
    nav = page.locator(".sidebar-nav .nav-item")
    libelles = [t.strip() for t in nav.locator(".nav-label").all_inner_texts()]
    assert libelles.index("Corbeille") == libelles.index("Historique") + 1
    carte(page, "#recentes", pid).locator("[data-favori]").click()
    expect(page.locator("#favoris-rapides")).to_contain_text(avant["name"])
    capture(page, "P9-11-accueil-onglet-corbeille")
    # 2. Suppression (deux clics, inchangée) → hors des listes, dans la corbeille ; favori gardé mais masqué
    b = carte(page, "#recentes", pid).locator("[data-supprimer]")
    b.click(); b.click()
    expect(page.locator(f"#recentes [data-id='{pid}']")).to_have_count(0)
    expect(page.locator("#favoris-rapides")).not_to_contain_text(avant["name"])
    assert [f["projectId"] for f in favoris(page)] == [pid] and favoris(page)[0]["corbeille"] is True
    t = carte(page, "#recentes", temoin).locator("[data-supprimer]")
    t.click(); t.click()
    expect(page.locator(f"#recentes [data-id='{temoin}']")).to_have_count(0)
    # 3. Corbeille (barre de gauche) : cartes existantes, aperçu, bouton Restaurer ; F5 : toujours là
    page.locator(".sidebar-nav .nav-item", has_text="Corbeille").click()
    page.wait_for_selector(f"#corbeille [data-id='{pid}']")
    expect(page.locator("#vue-corbeille")).to_be_visible()
    expect(page.locator("#corbeille .carte-projet")).to_have_count(2)
    expect(carte(page, "#corbeille", pid).get_by_role("button", name="Restaurer")).to_be_visible()
    assert carte(page, "#corbeille", pid).locator("[data-supprimer], [data-dupliquer], a[href*='/projets/']").count() == 0   # aucune autre action
    page.wait_for_function(f"() => document.querySelector(\"#corbeille [data-id='{pid}'] .apercu\").classList.contains('apercu-pret')")
    capture(page, "P9-11-corbeille-avec-presentations")
    page.reload(); page.wait_for_selector(f"#corbeille [data-id='{pid}']")
    # 4. Restaurer : la présentation d'origine revient (même identifiant), favori de nouveau visible
    carte(page, "#corbeille", pid).get_by_role("button", name="Restaurer").click()
    expect(page.locator(f"#corbeille [data-id='{pid}']")).to_have_count(0)
    expect(page.locator("#favoris-rapides")).to_contain_text(avant["name"])
    assert "corbeille" not in favoris(page)[0]
    apres = serveur(page, pid)
    assert {k: v for k, v in apres.items() if k != "trame"} == {k: v for k, v in avant.items() if k != "trame"}
    assert apres["trame"]["revision"] == avant["trame"]["revision"] + 2
    # 5. Dernière restauration : état vide
    carte(page, "#corbeille", temoin).get_by_role("button", name="Restaurer").click()
    expect(page.locator("#corbeille")).to_contain_text("La corbeille est vide.")
    capture(page, "P9-11-corbeille-vide")
    # 6. Réouverture dans le Workspace
    page.goto(base + f"/projets/{pid}"); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    capture(page, "P9-11-presentation-restauree-workspace")
    assert serveur(page, pid) == apres
