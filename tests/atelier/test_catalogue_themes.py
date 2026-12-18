"""Filtre « Thème » du catalogue : étiquettes des univers (DataLoader, config/labels.yaml), données fictives."""
THEME = "[data-dm-filter=label]"


def monter(page, **options):
    return page.evaluate("o => monter(o)", options)


def tickers(page):
    return page.locator(".dm-catalog-srow .dm-catalog-ticker").all_text_contents()


def options(page):
    return page.eval_on_selector_all(f"{THEME} option", "os => os.map(o => [o.value, o.textContent])")


def test_filtre_theme_liste_les_etiquettes_avec_leurs_libelles(ouvrir):
    page = ouvrir()
    monter(page)
    vus = options(page)
    assert [v for v, _ in vus] == ["", "actions", "credit", "taux", "__none"]
    textes = dict(vus)
    assert textes["credit"].startswith("Crédit (") and textes["__none"].startswith("Sans thème (")


def test_filtre_theme_garde_les_series_des_univers_etiquetes(ouvrir):
    page = ouvrir()
    monter(page)
    page.select_option(THEME, "credit")
    page.locator("[data-dm-action=expand-all]").first.click()
    vus = set(tickers(page))
    assert "ZZCRE XX" in vus and not any(t.startswith("ZZAP") for t in vus)
    assert "Thème" in page.locator("[data-dm-role=active-filters]").inner_text()


def test_sans_etiquettes_pas_de_filtre_theme(ouvrir):
    page = ouvrir()
    page.evaluate("""() => {
        CATALOGUE_SYNTHETIQUE.series.forEach(s => { s.universeLabels = []; });
        CATALOGUE_SYNTHETIQUE.universes.forEach(u => { u.labels = []; });
    }""")
    monter(page)
    assert page.locator(THEME).count() == 0
