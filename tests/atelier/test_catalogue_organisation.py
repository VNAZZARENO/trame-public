"""TASK 09 — organisation du catalogue dans le panneau du Workspace (mode ancré), sur le catalogue
synthétique (données FICTIVES, tickers « ZZ… XX » / « ZV… XX »)."""
RECHERCHE = "[data-dm-role=search]"
CONTEXTE = {"projectId": "p", "slideId": "s", "elementId": "e", "bindingId": "b",
            "currentSeriesId": "fixture_actions|ZZAP XX|PX_LAST", "currentUniverseId": "fixture_actions"}


def monter_panneau(page, **options):
    page.evaluate("document.getElementById('racine').classList.add('dm-catalog-root--dock')")
    return page.evaluate("o => monter(o)", options)


def chercher(page, texte):
    page.locator(RECHERCHE).fill(texte)
    page.keyboard.press("Enter")


def lignes(page):
    return page.eval_on_selector_all(".dm-catalog-srow", """rs => rs.map(r => [
        r.querySelector('.dm-catalog-ticker').innerText,
        (r.querySelector('.dm-catalog-field') || {}).innerText || null,
        r.querySelector('.dm-catalog-srow__name').innerText])""")


def test_series_d_un_meme_ticker_distinguees_par_le_champ_dans_le_panneau(ouvrir):
    page = ouvrir(largeur=560, hauteur=900)
    monter_panneau(page)
    chercher(page, "ZZCRE")
    assert lignes(page) == [["ZZCRE XX", "SPREAD", "Crédit fictif investment grade"],
                            ["ZZCRE XX", "YIELD", "Crédit fictif investment grade"]]
    assert page.locator(".dm-catalog-srow__label").first.is_visible()
    # statut de l'univers : sur la ligne de l'univers, plus répété sur chaque série
    assert not page.locator(".dm-catalog-stable td:nth-child(7)").first.is_visible()
    assert page.locator(".dm-catalog-urow .dm-catalog-status").first.is_visible()


def test_ticker_surligne_garde_son_espace(ouvrir):
    page = ouvrir(largeur=560, hauteur=900)
    monter_panneau(page)
    chercher(page, "ZZTX10")
    assert page.locator(".dm-catalog-srow .dm-catalog-mark").first.inner_text() == "ZZTX10"
    assert lignes(page)[0][0] == "ZZTX10 XX"                  # rendu à l'écran, pas seulement le texte


def test_description_affichee_seulement_si_elle_explique_la_correspondance(ouvrir):
    page = ouvrir(largeur=560, hauteur=900)
    monter_panneau(page)
    chercher(page, "rendement")                                # ne figure que dans la description de ZZBE
    assert page.locator(".dm-catalog-srow__desc--match").is_visible()
    chercher(page, "ZZBE")
    assert page.locator(".dm-catalog-srow__desc").count() == 1
    assert not page.locator(".dm-catalog-srow__desc").is_visible()


def test_pleine_page_conserve_ses_colonnes(ouvrir):
    page = ouvrir()                                            # page Données : pas de mode ancré
    page.evaluate("monter({})")
    chercher(page, "ZZCRE")
    assert page.locator(".dm-catalog-stable td:nth-child(7)").first.is_visible()   # statut
    assert page.locator(".dm-catalog-stable td:nth-child(3)").first.is_visible()   # fréquence MAJ
    assert [l[1] for l in lignes(page)] == ["SPREAD", "YIELD"]


def test_afficher_300_de_plus_puis_reinitialise_par_une_recherche(ouvrir):
    page = ouvrir(largeur=560, hauteur=900)
    assert monter_panneau(page, volume=[2, 400, ["PX_LAST"]]) == 800
    page.locator(".dm-catalog-urow").first.click()
    assert page.locator(".dm-catalog-srow").count() == 300
    plus = page.locator("[data-dm-action=show-more]")
    assert plus.inner_text() == "Afficher 100 de plus"
    assert "100 autres séries" in page.locator(".dm-catalog-more").inner_text()
    plus.click()
    assert page.locator(".dm-catalog-srow").count() == 400
    assert page.locator("[data-dm-action=show-more]").count() == 0
    chercher(page, "fictive")                                  # nouvelle recherche : retour à 300 par univers
    assert page.locator(".dm-catalog-srow").count() == 600


def test_navigation_clavier_selectionne_sans_confirmer(ouvrir):
    page = ouvrir(largeur=560, hauteur=900)
    monter_panneau(page, context=CONTEXTE)
    chercher(page, "ZZTX")
    premiere = page.locator(".dm-catalog-urow").first
    assert premiere.get_attribute("tabindex") == "0"          # une seule ligne dans l'ordre de tabulation
    assert page.locator(".dm-catalog-srow[tabindex='0']").count() == 0
    premiere.focus()
    page.keyboard.press("ArrowDown")
    assert page.evaluate("document.activeElement.getAttribute('data-dm-series-id')") == "fixture_taux|ZZTX2 XX|YIELD"
    page.keyboard.press("End")
    assert page.evaluate("document.activeElement.getAttribute('data-dm-series-id')") == "fixture_taux|ZZTX30 XX|YIELD"
    page.keyboard.press("ArrowUp")
    page.keyboard.press("Enter")
    assert page.locator(".dm-catalog-srow--selected").get_attribute("data-dm-series-id") == "fixture_taux|ZZTX10 XX|YIELD"
    assert page.evaluate("document.activeElement.getAttribute('data-dm-series-id')") == "fixture_taux|ZZTX10 XX|YIELD"
    assert page.evaluate("window.__intentions") == []          # sélection seulement : rien n'est confirmé
    page.keyboard.press("Home")
    page.keyboard.press(" ")                                   # Espace sur l'univers : repli
    assert page.locator(".dm-catalog-srow").count() == 0


def test_double_clic_selectionne_seulement(ouvrir):
    page = ouvrir(largeur=560, hauteur=900)
    monter_panneau(page, context=CONTEXTE)
    chercher(page, "ZZAQ")
    page.locator(".dm-catalog-srow").first.dblclick()
    assert page.locator(".dm-catalog-srow--selected").count() == 1
    assert page.evaluate("window.__intentions") == []


def test_voir_la_serie_actuelle_au_dela_des_300_premieres(ouvrir):
    page = ouvrir(largeur=560, hauteur=900)
    contexte = dict(CONTEXTE, currentSeriesId="fixture_volume_0|ZV000350 XX|PX_LAST", currentUniverseId="fixture_volume_0")
    monter_panneau(page, volume=[2, 400, ["PX_LAST"]], context=contexte)
    page.locator("[data-dm-action=show-current]").click()
    actuelle = page.locator(".dm-catalog-srow--current")
    assert actuelle.count() == 1 and actuelle.is_visible()
    assert "dm-catalog-srow--flash" in actuelle.get_attribute("class")
    assert page.evaluate("document.activeElement.getAttribute('data-dm-series-id')") == contexte["currentSeriesId"]
    assert page.locator(".dm-catalog-srow--selected").count() == 0      # rien n'est sélectionné
    assert page.evaluate("window.__intentions") == []
    assert page.locator(".dm-catalog-srow").count() == 400


def test_voir_la_serie_actuelle_masquee_par_la_recherche(ouvrir):
    page = ouvrir(largeur=560, hauteur=900)
    monter_panneau(page, context=CONTEXTE)
    chercher(page, "ZZTX")
    page.locator("[data-dm-action=show-current]").click()
    assert "masquée par la recherche ou les filtres" in page.locator(".dm-catalog-toast").inner_text()
    assert page.locator(RECHERCHE).input_value() == "ZZTX"    # la recherche n'est pas effacée d'office
