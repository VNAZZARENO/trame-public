"""P12-11 — visibilité des écarts de dates (étape Dates, visuel seul, données synthétiques).

ZZF01 : jours ouvrés, valeur = 100 + mois + jour/100. Horloge Paris = 31/08/2026 (lundi).
Le calcul des écarts n'est pas modifié : le texte affiché reste celui de dateSelection.
"""
from pathlib import Path

from playwright.sync_api import expect

from test_phase5_sidebar_donnees import trame, ouvrir, sidebar, ouvrir_sidebar_clic_droit  # noqa: F401
from test_p10_26_sidebar_dates import horloge, attendre_lecture, lier_niveau, resultat

CAPTURES = Path(__file__).resolve().parents[2] / "docs" / "verification" / "p12_11_captures"


def _style(page):
    return page.evaluate(
        """() => {
          const root = document.querySelector('.dm-ds');
          const gaps = [...document.querySelectorAll('.dm-ds .boundcard .gap')];
          const probe = gaps[0] ? getComputedStyle(gaps[0]) : null;
          const hex = root ? getComputedStyle(root).getPropertyValue('--ds-red').trim() : '';
          const rgb = hex.startsWith('#') && hex.length === 7
            ? 'rgb(' + [1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16)).join(', ') + ')'
            : '';
          return {
            theme: document.documentElement.getAttribute('data-theme'),
            n: gaps.length,
            texts: gaps.map(g => g.textContent),
            size: probe ? probe.fontSize : '',
            weight: probe ? probe.fontWeight : '',
            color: probe ? probe.color : '',
            attendu: rgb,
            small: getComputedStyle(root).fontSize ? getComputedStyle(document.querySelector('.dm-ds .small') || root).fontSize : ''
          };
        }"""
    )


def _basculer_theme(page, sombre):
    bouton = page.get_by_role("button", name="Mode sombre", exact=True)
    pressed = bouton.get_attribute("aria-pressed") == "true"
    if pressed != sombre:
        bouton.click()
    page.wait_for_function(
        "sombre => (document.documentElement.getAttribute('data-theme') === 'dark') === sombre",
        arg=sombre,
    )


def _capture(page, nom):
    cible = sidebar(page).locator("[data-ds=bounds]")
    cible.scroll_into_view_if_needed()
    cible.screenshot(path=str(CAPTURES / nom))


def _ecarts_visibles(page, textes, theme):
    st = _style(page)
    assert st["texts"] == textes, st
    assert st["size"] == "14px", st
    assert st["weight"] in ("700", "bold"), st
    assert st["color"] == st["attendu"], st
    assert st["size"] != "11px"
    if theme == "dark":
        assert st["theme"] == "dark" and st["attendu"] == "rgb(255, 116, 134)"
    else:
        assert st["theme"] != "dark" and st["attendu"] == "rgb(200, 50, 74)"
    return st


def test_ecarts_niveau_performances_themes_clair_sombre(ouvrir):
    CAPTURES.mkdir(parents=True, exist_ok=True)
    page, _projet, ids = ouvrir([{"nom": "T", "lignes": 2, "colonnes": 2}])
    horloge(page)
    ouvrir_sidebar_clic_droit(page, ids[0])
    lier_niveau(page, "L1C1", "ZZF01 XX")
    d = sidebar(page)

    # Sans écart : 5J tombe un mercredi ouvré (26/08/2026), observation = date demandée.
    d.locator("[data-ds-preset='5d']").click()
    attendre_lecture(page)
    assert resultat(page) == "108,26"
    assert d.locator(".boundcard .gap").count() == 0
    assert "26/08/2026" in d.locator("[data-ds=bounds]").inner_text()
    _capture(page, "01_niveau_sans_ecart_clair.png")

    # Écart simple (mode Niveau) : dimanche 30/08 → vendredi 28/08, 2 jours calendaires. Valeur inchangée = 108,28.
    d.locator("[data-ds=fixed]").click()
    d.locator("[data-ds-preset='custom']").click()
    d.locator("[data-ds-date='fixedStart']").fill("2026-08-30")
    d.locator("[data-ds-date='fixedStart']").press("Tab")
    attendre_lecture(page)
    assert resultat(page) == "108,28"
    assert "28/08/2026" in d.locator("[data-ds=bounds]").inner_text()
    _ecarts_visibles(page, ["Écart : 2 j"], "light")
    assert d.locator(".boundcard").count() == 1
    _capture(page, "02_niveau_ecart_simple_clair.png")

    # Écarts multiples (mode Performances) : samedi 22/08 (1 j, obs. 21/08) et dimanche 30/08 (2 j, obs. 28/08).
    d.locator("[data-ds=perf]").click()
    attendre_lecture(page)
    d.locator("[data-ds=fixed]").click()
    d.locator("[data-ds-date='fixedStart']").fill("2026-08-22")
    d.locator("[data-ds-date='fixedStart']").press("Tab")
    d.locator("[data-ds-date='fixedEnd']").fill("2026-08-30")
    d.locator("[data-ds-date='fixedEnd']").press("Tab")
    attendre_lecture(page)
    assert resultat(page) == "+0,06 %"
    assert d.locator(".boundcard").count() == 2
    _ecarts_visibles(page, ["Écart : 1 j", "Écart : 2 j"], "light")
    _capture(page, "03_performances_ecarts_multiples_clair.png")

    _basculer_theme(page, True)
    _ecarts_visibles(page, ["Écart : 1 j", "Écart : 2 j"], "dark")
    assert resultat(page) == "+0,06 %"
    _capture(page, "04_performances_ecarts_multiples_sombre.png")

    # Retour Niveau, date exacte : l'écart disparaît, le niveau du lundi 31/08 reste 108,31.
    d.locator("[data-ds=perf]").click()
    attendre_lecture(page)
    d.locator("[data-ds-date='fixedStart']").fill("2026-08-31")
    d.locator("[data-ds-date='fixedStart']").press("Tab")
    attendre_lecture(page)
    assert resultat(page) == "108,31"
    assert d.locator(".boundcard .gap").count() == 0
    _capture(page, "05_niveau_sans_ecart_sombre.png")

    _basculer_theme(page, False)
    d.locator("[data-ds-date='fixedStart']").fill("2026-08-30")
    d.locator("[data-ds-date='fixedStart']").press("Tab")
    attendre_lecture(page)
    _ecarts_visibles(page, ["Écart : 2 j"], "light")
    assert resultat(page) == "108,28"
    expect(d.locator("[data-act=apply]")).to_be_enabled()
    _capture(page, "06_niveau_ecart_simple_retour_clair.png")
