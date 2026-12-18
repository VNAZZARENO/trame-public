"""Recherche du catalogue (TASK 06), dans Edge, sur le catalogue synthétique (données fictives)."""
RECHERCHE = "[data-dm-role=search]"


def monter(page, **options):
    return page.evaluate("o => monter(o)", options)


def recherches(page):
    return page.evaluate("window.__recherches")


def tickers(page):
    return page.locator(".dm-catalog-srow .dm-catalog-ticker").all_text_contents()


def compteur(page):
    return page.locator("[data-dm-role=result-count]").inner_text()


def saisir(page, texte):
    page.locator(RECHERCHE).click()
    page.keyboard.type(texte)


# -- PATCH 1 : temporisation ------------------------------------------------------------------

def test_montage_sans_recherche(ouvrir):
    page = ouvrir()
    assert monter(page) == 16
    assert "4 univers" in compteur(page) and "16 séries" in compteur(page)
    assert recherches(page) == []


def test_plusieurs_frappes_une_seule_recherche_500ms_apres_la_derniere(ouvrir):
    page = ouvrir(horloge=True)
    monter(page)
    saisir(page, "ZZ")
    page.clock.run_for(300)
    page.keyboard.type("TX")            # frappe à 300 ms : le délai repart de zéro
    page.clock.run_for(300)
    page.keyboard.type("1")
    assert recherches(page) == []
    assert page.locator("[data-dm-role=search-status]").is_visible()
    assert "dm-catalog-results--stale" in page.locator(".dm-catalog-results").get_attribute("class")
    page.clock.run_for(499)
    assert recherches(page) == []
    page.clock.run_for(2)
    assert [r["query"] for r in recherches(page)] == ["ZZTX1"]
    assert sorted(tickers(page)) == ["ZZTX10 XX"]
    assert not page.locator("[data-dm-role=search-status]").is_visible()
    assert "dm-catalog-results--stale" not in page.locator(".dm-catalog-results").get_attribute("class")


def test_entree_applique_tout_de_suite(ouvrir):
    page = ouvrir(horloge=True)
    monter(page)
    saisir(page, "ZZCRE")
    page.keyboard.press("Enter")
    assert [r["query"] for r in recherches(page)] == ["ZZCRE"]
    page.clock.run_for(1000)
    assert len(recherches(page)) == 1      # le minuteur annulé ne relance rien


def test_changement_de_filtre_pendant_la_temporisation_applique_la_saisie_visible(ouvrir):
    page = ouvrir(horloge=True)
    monter(page)
    saisir(page, "ZZTX")
    page.select_option("[data-dm-filter=universeId]", "fixture_taux")
    # la saisie visible est appliquée avec le filtre, une seule fois, sans résultat périmé
    assert [r["query"] for r in recherches(page)] == ["ZZTX"]
    assert sorted(tickers(page)) == ["ZZTX10 XX", "ZZTX2 XX", "ZZTX30 XX"]
    page.clock.run_for(1000)
    assert len(recherches(page)) == 1


def test_tri_pendant_la_temporisation_part_de_la_saisie_visible(ouvrir):
    page = ouvrir(horloge=True)
    monter(page)
    saisir(page, "ZZAQ")
    page.locator("[data-sort=seriesCount]").click()
    assert tickers(page) == ["ZZAQ XX"]
    assert len(recherches(page)) == 1


def test_echap_efface_et_annule_la_saisie_en_attente(ouvrir):
    page = ouvrir(horloge=True)
    monter(page)
    saisir(page, "ZZTX")
    page.keyboard.press("Escape")
    assert page.locator(RECHERCHE).input_value() == ""
    assert "16 séries" in compteur(page)
    page.clock.run_for(1000)
    assert [r["query"] for r in recherches(page)] == [""]


def test_chaine_vide_ou_espaces_ne_filtre_rien(ouvrir):
    page = ouvrir(horloge=True)
    monter(page)
    saisir(page, "   ")
    page.clock.run_for(500)
    assert len(recherches(page)) == 1
    assert "4 univers" in compteur(page) and "16 séries" in compteur(page)


def test_entree_tres_longue(ouvrir):
    page = ouvrir(horloge=True)
    monter(page)
    page.locator(RECHERCHE).fill("ZZ" * 200)
    page.clock.run_for(500)
    assert len(page.locator(RECHERCHE).input_value()) == 250     # maxlength du champ
    assert page.locator(".dm-catalog-results .dm-catalog-empty__title").inner_text() == "Aucun résultat"


def test_destruction_annule_la_recherche_en_attente(ouvrir):
    page = ouvrir(horloge=True)
    monter(page)
    saisir(page, "ZZTX")
    page.evaluate("window.__instance.destroy()")
    page.clock.run_for(1000)
    assert recherches(page) == []


# -- non-régression : sélection explicite, jamais automatique ---------------------------------

def test_selection_puis_confirmation_explicites(ouvrir):
    page = ouvrir()
    monter(page)
    saisir(page, "ZZTX10")
    page.keyboard.press("Enter")
    assert page.evaluate("window.__intentions") == []
    assert page.locator(".dm-catalog-srow--selected").count() == 0
    page.locator(".dm-catalog-select").first.click()
    page.locator("[data-dm-action=confirm]").click()
    assert page.evaluate("window.__intentions")[0]["seriesId"] == "fixture_taux|ZZTX10 XX|YIELD"


# -- PATCH 2 : expressions régulières ---------------------------------------------------------

def attendre_resultats(page, timeout=5000):
    page.wait_for_function("!document.querySelector('.dm-catalog-results').classList.contains('dm-catalog-results--stale')", timeout=timeout)


def regex(page, motif):
    if not page.locator("#dm-catalog-regex").is_checked():
        page.locator("label.dm-catalog-regex").click()
    page.locator(RECHERCHE).fill(motif)
    page.keyboard.press("Enter")


def etat_resultats(page):
    return page.locator(".dm-catalog-empty").get_attribute("data-dm-state") if page.locator(".dm-catalog-empty").is_visible() else "liste"


def test_regex_valide(ouvrir):
    page = ouvrir()
    monter(page)
    regex(page, "^ZZTX(2|10) ")
    attendre_resultats(page)
    assert sorted(tickers(page)) == ["ZZTX10 XX", "ZZTX2 XX"]
    assert page.locator(".dm-catalog-srow .dm-catalog-mark").count() >= 2


def test_regex_caracteres_speciaux_echappes(ouvrir):
    page = ouvrir()
    monter(page)
    regex(page, r"\^SPC/")
    attendre_resultats(page)
    assert tickers(page) == ["ZZ^SPC/B XX"]


def test_regex_invalide_affiche_une_erreur_et_pas_une_liste(ouvrir):
    page = ouvrir()
    monter(page)
    regex(page, "ZZ(")
    attendre_resultats(page)
    assert page.locator("#dm-catalog-search-error").is_visible()
    assert "Expression régulière invalide" in page.locator("#dm-catalog-search-error").inner_text()
    assert etat_resultats(page) == "error"
    assert "Recherche non appliquée" in compteur(page)
    assert page.locator(".dm-catalog-srow").count() == 0
    # l'interface reste utilisable : on corrige et la recherche repart
    page.locator(RECHERCHE).fill("ZZ(AQ)")
    page.keyboard.press("Enter")
    attendre_resultats(page)
    assert tickers(page) == ["ZZAQ XX"]
    assert not page.locator("#dm-catalog-search-error").is_visible()


def test_regex_quantificateurs_imbriques_refuses(ouvrir):
    page = ouvrir()
    monter(page)
    regex(page, "(a+)+$")
    assert "quantificateurs imbriqués" in page.locator("#dm-catalog-search-error").inner_text()
    assert etat_resultats(page) == "error"


def test_regex_trop_longue(ouvrir):
    page = ouvrir()
    monter(page)
    regex(page, "a" * 201)
    assert "Expression trop longue : 201" in page.locator("#dm-catalog-search-error").inner_text()
    assert etat_resultats(page) == "error"


def test_regex_catastrophique_interrompue_sans_bloquer_la_page(ouvrir):
    page = ouvrir()
    monter(page, extra={"regexTimeBudgetMs": 500})
    regex(page, "^(a|aa)+$")
    # pendant l'évaluation, la page répond et signale le calcul en cours
    assert page.evaluate("1 + 1") == 2
    assert "en cours" in page.locator("[data-dm-role=search-status]").inner_text()
    page.wait_for_selector("#dm-catalog-search-error:not([hidden])", timeout=5000)
    assert "Expression trop coûteuse" in page.locator("#dm-catalog-search-error").inner_text()
    assert etat_resultats(page) == "error"
    # le Worker terminé est recréé pour la recherche suivante
    regex(page, "^ZZCRE")
    attendre_resultats(page)
    assert tickers(page) == ["ZZCRE XX", "ZZCRE XX"]


def test_regex_remplacee_avant_la_fin_reponse_obsolete_ignoree(ouvrir):
    page = ouvrir()
    monter(page, extra={"regexTimeBudgetMs": 500})
    regex(page, "^(a|aa)+$")
    regex(page, "^ZZAQ")
    attendre_resultats(page)
    page.wait_for_timeout(900)          # au-delà du budget de la première : aucune erreur ne doit surgir
    assert tickers(page) == ["ZZAQ XX"]
    assert not page.locator("#dm-catalog-search-error").is_visible()


def test_regex_sans_worker_repli_synchrone(ouvrir):
    page = ouvrir()
    page.evaluate("window.Worker = undefined")
    monter(page)
    regex(page, "^ZZTX30")
    assert tickers(page) == ["ZZTX30 XX"]
    assert "limitée" in page.locator("#dm-catalog-search-hint").inner_text()


def test_regex_respecte_les_champs_choisis(ouvrir):
    page = ouvrir()
    monter(page)
    regex(page, "souverain")
    attendre_resultats(page)
    assert len(tickers(page)) == 3
    page.locator("[data-field=description]").click()
    attendre_resultats(page)
    assert etat_resultats(page) == "empty"     # aucun résultat, présenté comme tel (pas comme une erreur)


# -- PATCH 3 : filtres ------------------------------------------------------------------------

def options(page, filtre):
    return page.eval_on_selector_all(f"[data-dm-filter={filtre}] option",
                                     "os => os.map(o => [o.value, o.textContent, o.disabled])")


def test_filtre_champ(ouvrir):
    page = ouvrir()
    monter(page)
    page.select_option("[data-dm-filter=field]", "YIELD")
    assert sorted(tickers(page)) == ["ZZCRE XX", "ZZTX10 XX", "ZZTX2 XX", "ZZTX30 XX"]
    assert page.locator("[data-dm-active-filter=field]").text_content() == "Champ : YIELD"
    assert "1 filtre actif" in compteur(page)


def test_filtres_cumulables_et_retirables_un_par_un(ouvrir):
    page = ouvrir()
    monter(page)
    page.select_option("[data-dm-filter=universeId]", "fixture_taux")
    page.select_option("[data-dm-filter=field]", "YIELD")
    page.locator("[data-status=stale]").click()
    assert len(tickers(page)) == 4
    assert "3 filtres cumulés" in page.locator("[data-dm-role=active-filters]").inner_text()
    page.locator("[data-dm-action=clear-filter][data-filter=field]").click()
    assert len(tickers(page)) == 5                       # univers + statut restent appliqués
    assert page.locator("[data-dm-filter=field]").input_value() == ""
    assert page.locator("[data-dm-active-filter=universeId]").is_visible()
    page.locator("[data-dm-role=active-filters] [data-dm-action=reset-filters]").click()
    assert not page.locator("[data-dm-role=active-filters]").is_visible()
    assert "16 séries" in compteur(page)


def test_comptes_a_facettes_suivent_la_recherche_et_les_autres_filtres(ouvrir):
    page = ouvrir()
    monter(page)
    saisir(page, "ZZTX")
    page.keyboard.press("Enter")
    champs = {v: (t, d) for v, t, d in options(page, "field")}
    assert champs["YIELD"] == ("YIELD (3)", False)
    assert champs["PX_LAST"] == ("PX_LAST (0)", True)       # choix menant à zéro résultat : désactivé
    statuts = page.locator("[data-status=stale] .dm-catalog-chip__count").inner_text()
    assert statuts == "3"
    # le filtre lui-même ne réduit pas ses propres options
    page.select_option("[data-dm-filter=universeId]", "fixture_taux")
    univers = {v: t for v, t, _ in options(page, "universeId")}
    assert univers["fixture_actions"] == "fixture_actions (0)"
    assert univers["fixture_taux"] == "fixture_taux (3)"


def test_listes_sans_valeur_renseignee_masquees(ouvrir):
    page = ouvrir()
    monter(page, sansUnite=True)
    assert page.locator("[data-dm-filter=unit]").count() == 0
    assert page.locator("[data-dm-filter=observation]").count() == 0   # fréquence d'observation absente des fixtures
    assert page.locator("[data-dm-filter=field]").count() == 1


def test_filtre_unite_si_renseignee(ouvrir):
    page = ouvrir()
    monter(page)
    page.select_option("[data-dm-filter=unit]", "bps")
    assert tickers(page) == ["ZZCRE XX"]


def test_recherche_plus_filtres_sans_resultat(ouvrir):
    page = ouvrir()
    monter(page)
    page.select_option("[data-dm-filter=field]", "VOLUME")
    saisir(page, "ZZTX")
    page.keyboard.press("Enter")
    assert etat_resultats(page) == "empty"
    texte = page.locator(".dm-catalog-results .dm-catalog-empty").inner_text()
    assert "avec les filtres actifs" in texte and "Réinitialiser les filtres" in texte and "Effacer la recherche" in texte


# -- PATCH 4 : classement, synonymes, mots proches --------------------------------------------
# Les synonymes ci-dessous sont des CONFIGURATIONS DE TEST : la liste de production est vide
# tant que le métier n'a pas validé d'équivalences.

SYNONYMES_TEST = [["ventes", "chiffre d'affaires"]]


def chercher(page, texte):
    page.locator(RECHERCHE).fill(texte)
    page.keyboard.press("Enter")


def badges(page):
    return page.eval_on_selector_all(".dm-catalog-srow", """rs => rs.map(r => [
        r.querySelector('.dm-catalog-ticker').textContent,
        (r.querySelector('.dm-catalog-kind') || {}).textContent || null])""")


def test_classement_ticker_exact_puis_partiel_sans_ticker_voisin(ouvrir):
    page = ouvrir()
    monter(page)
    chercher(page, "zzap xx")
    assert badges(page) == [["ZZAP XX", "Ticker exact"], ["ZZAP XX", "Ticker exact"], ["ZZAPL XX", None]]
    assert "2 exactes, 1 partielle" in compteur(page)
    chercher(page, "ZZAQ")
    assert badges(page) == [["ZZAQ XX", "Exacte"]]          # ni ZZAP ni ZZAPL : aucun ticker voisin


def test_synonyme_valide_trouve_et_signale(ouvrir):
    page = ouvrir()
    monter(page, extra={"synonyms": SYNONYMES_TEST})
    assert "synonymes validés (1 groupe)" in page.locator("#dm-catalog-search-hint").inner_text()
    chercher(page, "Ventes")
    assert badges(page) == [["ZZREV XX", "Synonyme"]]
    assert "1 par synonyme" in compteur(page)
    titre = page.locator(".dm-catalog-kind").get_attribute("title")
    assert titre == "Synonyme validé : « ventes » ↔ « chiffre d'affaires »"
    assert page.locator(".dm-catalog-srow__desc .dm-catalog-mark").all_inner_texts() == ["Chiffre", "d'affaires"]
    # sélection : avertissement explicite, aucune confirmation automatique
    page.locator(".dm-catalog-select").first.click()
    assert "pas une correspondance exacte" in page.locator("[data-dm-role=match-note]").inner_text()
    assert page.evaluate("window.__intentions") == []


def test_synonyme_inconnu_ou_non_configure(ouvrir):
    page = ouvrir()
    monter(page)                                             # configuration de production : aucune
    assert "synonymes (aucun configuré)" in page.locator("#dm-catalog-search-hint").inner_text()
    chercher(page, "ventes")
    assert etat_resultats(page) == "empty"


def test_groupes_de_synonymes_incoherents_ecartes(ouvrir):
    page = ouvrir()
    avertissements = []
    page.on("console", lambda m: avertissements.append(m.text) if m.type == "warning" else None)
    monter(page, extra={"synonyms": [["ventes"], ["a", "b"], ["b", "c"], "x", ["ventes", "chiffre d'affaires"]]})
    assert "synonymes validés (2 groupes)" in page.locator("#dm-catalog-search-hint").inner_text()
    assert any("Groupes de synonymes écartés" in a for a in avertissements)


def test_mot_proche_pluriel_signale_et_desactivable(ouvrir):
    page = ouvrir()
    monter(page)
    chercher(page, "bonds")
    assert badges(page) == [["ZZBND XX", "Mot proche"]]
    page.locator("label.dm-catalog-broad").click()
    assert etat_resultats(page) == "empty"


def test_accents_casse_et_ligatures(ouvrir):
    page = ouvrir()
    monter(page)
    chercher(page, "SOCIETE")
    assert [t for t, _ in badges(page)] == ["ZZAP XX", "ZZAP XX"]
    assert page.locator(".dm-catalog-srow__name .dm-catalog-mark").first.inner_text() == "Société"
    chercher(page, "oeuvres")
    assert page.locator(".dm-catalog-srow__name .dm-catalog-mark").first.inner_text() == "Œuvres"
    chercher(page, "BÊTA")
    assert [t for t, _ in badges(page)] == ["ZZBE XX"]


def test_caracteres_speciaux_en_recherche_simple(ouvrir):
    page = ouvrir()
    monter(page)
    chercher(page, "S&P")
    assert [t for t, _ in badges(page)] == ["ZZ^SPC/B XX"]
    chercher(page, "zz^spc/b")
    assert [t for t, _ in badges(page)] == ["ZZ^SPC/B XX"]
    chercher(page, "(caractères")
    assert [t for t, _ in badges(page)] == ["ZZ^SPC/B XX"]


def test_resultats_multiples_classes_par_univers(ouvrir):
    page = ouvrir()
    monter(page)
    chercher(page, "fictif")
    assert page.locator(".dm-catalog-urow").count() == 3
    # 13 séries : « Société Alpha Fictive » (PX_LAST) et « Fictive Inflation » ne contiennent que « fictive »
    assert len(badges(page)) == 13
    assert {b for _, b in badges(page)} == {"Exacte"}


# -- PATCH 5 : tolérance orthographique --------------------------------------------------------

def test_faute_de_frappe_trouvee_comme_approchee(ouvrir):
    page = ouvrir()
    monter(page)
    chercher(page, "alpah")                                  # transposition de « alpha »
    assert badges(page) == [["ZZAP XX", "Approchée"], ["ZZAP XX", "Approchée"]]
    assert page.locator(".dm-catalog-kind").first.get_attribute("title") == "Approchée : « alpah » ≈ « alpha »"
    assert page.locator(".dm-catalog-srow__name .dm-catalog-mark").first.inner_text() == "Alpha"
    assert "2 approchées" in compteur(page)


def test_classement_exacte_puis_approchee(ouvrir):
    page = ouvrir()
    monter(page)
    chercher(page, "aquila")
    assert badges(page) == [["ZZAQ XX", "Exacte"], ["ZZQU XX", "Approchée"]]
    assert "1 exacte, 1 approchée" in compteur(page)


def test_mot_exact_et_faute_combines(ouvrir):
    page = ouvrir()
    monter(page)
    chercher(page, "taux fictf")
    assert sorted(badges(page)) == [["ZZTX10 XX", "Approchée"], ["ZZTX2 XX", "Approchée"], ["ZZTX30 XX", "Approchée"]]


def test_jamais_d_approximation_sur_un_ticker(ouvrir):
    page = ouvrir()
    monter(page)
    chercher(page, "ZZAQ")                                   # ZZAP / ZZAPL : à une lettre, mais ce sont d'autres tickers
    assert badges(page) == [["ZZAQ XX", "Exacte"]]
    chercher(page, "ZZAX")                                   # ticker inexistant : aucun voisin proposé
    assert etat_resultats(page) == "empty"
    chercher(page, "zzaps")                                  # ni « mot proche » vers un ticker cité dans une description
    assert etat_resultats(page) == "empty"


def test_jamais_d_approximation_sur_les_nombres(ouvrir):
    page = ouvrir()
    monter(page)
    chercher(page, "taux fictif 20 ans")                     # ni 2, ni 10, ni 30 ans
    assert etat_resultats(page) == "empty"
    chercher(page, "10 ans")
    assert badges(page) == [["ZZTX10 XX", "Exacte"]]


def test_approximation_jamais_selectionnee_automatiquement(ouvrir):
    page = ouvrir()
    monter(page, context={"projectId": "p", "slideId": "s", "elementId": "e", "bindingId": "b",
                          "currentSeriesId": "fixture_taux|ZZTX2 XX|YIELD", "currentUniverseId": "fixture_taux"})
    chercher(page, "alpah")
    page.keyboard.press("Enter")
    assert page.locator(".dm-catalog-srow--selected").count() == 0
    assert page.evaluate("window.__intentions") == []
    page.locator(".dm-catalog-select").first.click()
    assert "Approchée : « alpah » ≈ « alpha »" in page.locator("[data-dm-role=match-note]").inner_text()
    assert page.evaluate("window.__intentions") == []        # seule « Confirmer » transmet le choix


def test_approximations_desactivables_et_absentes_en_regex(ouvrir):
    page = ouvrir()
    monter(page)
    page.locator("label.dm-catalog-broad").click()
    chercher(page, "alpah")
    assert etat_resultats(page) == "empty"
    page.locator("label.dm-catalog-broad").click()
    regex(page, "alpah")
    attendre_resultats(page)
    assert etat_resultats(page) == "empty"
    assert page.locator("#dm-catalog-broad").is_disabled()


def test_trop_de_mots_ni_mot_proche_ni_approximation(ouvrir):
    page = ouvrir()
    monter(page)
    chercher(page, "taux fictif 2 ans taux fictif souverain")
    assert badges(page) == [["ZZTX2 XX", None]]               # mots répartis sur nom et description : partielle
    assert "plus de 6 mots" in compteur(page)
    chercher(page, "taux fictif 2 ans taux fictif souverian")
    assert etat_resultats(page) == "empty"


def test_performance_gros_volume(ouvrir, capsys):
    page = ouvrir()
    n = monter(page, volume=[13, 1500, ["PX_LAST", "VOLUME", "YIELD"]])
    mesure = """t => { const i = document.querySelector('[data-dm-role=search]'); i.value = t;
        i.dispatchEvent(new Event('input', {bubbles: true}));
        const t0 = performance.now();
        i.dispatchEvent(new KeyboardEvent('keydown', {key: 'Enter', bubbles: true}));
        return [performance.now() - t0, window.__recherches[window.__recherches.length - 1].ms]; }"""
    temps = {t: page.evaluate(mesure, t) for t in ["holding", "holdnig", "ZV000123 XX", "transport banque", "zzzz"]}
    debut = page.evaluate("performance.now()")
    regex(page, "^ZV0001[0-9]{2} ")
    attendre_resultats(page, timeout=10000)
    temps["regex ^ZV0001[0-9]{2}"] = [page.evaluate("performance.now()") - debut, None]
    with capsys.disabled():
        print(f"\n  {n} series fictives - [total frappe->affichage ms, dont moteur ms]")
        for t, (total, moteur) in temps.items():
            print(f"    {t!r:>28} : {total:7.0f} ms  (moteur : {moteur if moteur is not None else '-'} ms)")
    assert n == 58500
    assert all(total < 3000 for total, _ in temps.values())
