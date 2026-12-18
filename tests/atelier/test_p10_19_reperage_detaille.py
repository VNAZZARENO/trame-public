"""P10-19 — Repérage classique sans bandes violettes internes, Repérage détaillé volontaire (10 - PHASE 10.md, N°11).

Vrai serveur Trame (banc_phase4.ws), données synthétiques. Vérifie : bandes absentes en Repérage classique, présentes
seulement en détaillé, détaillé OFF par défaut / après F5 / après Repérage OFF, bouton désactivé sans Repérage,
contours conservés, aucune donnée ni enregistrement modifié.
"""
from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur

INTERRUPTEUR = "[data-ref=btnDetect]"
RUBAN = ".dm-workspace-ribbon [aria-label='Repérage'][aria-pressed]"
DETAIL = ".dm-workspace-ribbon [aria-label='Repérage détaillé'][aria-pressed]"
CELLULE_LIEE = ".dm-workspace-slide .dm-workspace-table td[data-dm-binding-id]"


def bande(page):
    """box-shadow de la première cellule reliée (bande violette) ; 'none' si absente."""
    return page.evaluate("(s) => getComputedStyle(document.querySelector(s)).boxShadow", CELLULE_LIEE)


def ouvrir_affichage(page):
    page.get_by_role("tab", name="Affichage", exact=True).click()


def test_bandes_seulement_en_detaille(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    avant = serveur(page, pid)
    puts = lambda: [h for h in page.http if h[0] == "PUT" and "/api/projets/" in h[1]]
    n0 = len(puts())
    assert page.locator(CELLULE_LIEE).count() > 0                      # le tableau de test est bien relié
    ouvrir_affichage(page)
    assert page.locator(DETAIL).get_attribute("aria-pressed") == "false"
    assert page.locator(DETAIL).is_disabled()                          # sans Repérage : option indisponible
    assert bande(page) == "none"

    page.locator(RUBAN).first.click()                                  # Repérage classique
    assert bande(page) == "none"                                       # plus de bande violette interne
    assert page.locator(".dm-workspace-slide .dm-workspace-el--detected").count() > 0   # contours conservés
    outline = page.evaluate("() => getComputedStyle(document.querySelector('.dm-workspace-slide .dm-workspace-el--detected')).outlineStyle")
    assert outline == "dashed"
    assert page.locator(DETAIL).is_enabled()

    page.locator(DETAIL).click()                                       # détaillé : bandes de retour
    assert page.locator(DETAIL).get_attribute("aria-pressed") == "true"
    assert bande(page) != "none"
    page.locator(INTERRUPTEUR).click()                                 # Repérage OFF : détaillé retiré aussi
    assert bande(page) == "none"
    page.locator(INTERRUPTEUR).click()                                 # ON de nouveau : classique, jamais détaillé seul
    assert page.locator(DETAIL).get_attribute("aria-pressed") == "false" and bande(page) == "none"

    page.locator(DETAIL).click()
    assert bande(page) != "none"
    page.reload()                                                      # F5 : ni Repérage ni détaillé conservés
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    ouvrir_affichage(page)
    assert page.locator(DETAIL).get_attribute("aria-pressed") == "false" and bande(page) == "none"

    assert serveur(page, pid)["slides"] == avant["slides"]            # purement visuel
    assert len(puts()) == n0


def test_detaille_changement_de_slide_f5_et_indicateurs_conserves(ws):  # noqa: F811
    """Correctif D6 (contrôles P10-19 complétés) : le réglage détaillé suit l'utilisateur d'une slide à l'autre (mémoire du
    Workspace), les indicateurs (contours pointillés, pastilles de statut P9-08) sont identiques en classique et en
    détaillé ; F5 : détaillé OFF ; aucune écriture."""
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    page.evaluate("""async pid => { const p = await (await fetch('api/projets/' + pid)).json(); p.slides.push(DeckMaker.utils.createBlankSlide());
      const r = await fetch('api/projets/' + pid, {method: 'PUT', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})}); if (!r.ok) throw new Error(await r.text()); }""", pid)
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    avant = serveur(page, pid)
    vignettes = page.locator(".dm-workspace-thumbs [data-dm-slide-id]")
    assert vignettes.count() == 2
    ouvrir_affichage(page)
    page.locator(RUBAN).first.click()
    page.wait_for_timeout(400)
    indicateurs = lambda: page.evaluate("""() => [document.querySelectorAll('.dm-workspace-slide .dm-workspace-el--detected').length,
        document.querySelectorAll('.dm-workspace-slide .dm-status-dot--corner').length]""")  # noqa: E731
    classique = indicateurs()
    assert classique[0] > 0 and classique[1] > 0, classique
    page.locator(DETAIL).click()
    assert bande(page) != "none" and indicateurs() == classique         # mêmes contours et pastilles en détaillé
    vignettes.nth(1).click()                                           # slide 2 (vide) puis retour : réglage conservé
    page.wait_for_timeout(200)
    assert page.locator(DETAIL).get_attribute("aria-pressed") == "true"
    vignettes.nth(0).click()
    page.wait_for_selector(CELLULE_LIEE)
    assert page.locator(DETAIL).get_attribute("aria-pressed") == "true" and bande(page) != "none" and indicateurs() == classique
    page.locator(DETAIL).click()                                       # retour au classique : bandes retirées, indicateurs gardés
    assert bande(page) == "none" and indicateurs() == classique
    page.locator(DETAIL).click()
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    ouvrir_affichage(page)
    assert page.locator(DETAIL).get_attribute("aria-pressed") == "false" and bande(page) == "none"
    assert serveur(page, pid)["slides"] == avant["slides"]
