"""P9-05 — sidebar Commentaires × aperçu DataLoader temporaire de la sidebar Données (exclusion mutuelle, rien appliqué).

Banc de la Phase 6 (table reliée synthétique, faux DataLoader), mêmes imports que test_p6_batch01_sidebar.
"""
from playwright.sync_api import expect

from test_p6_batch01_sidebar import p6app, sidebar  # noqa: F401
from test_p5_batch3_clipboard import app, trame, save  # noqa: F401

PANE = "aside.dm-comments"
RUBAN = ".dm-workspace-ribbon"


def test_p9_05_commentaires_annulent_l_apercu_dataloader_temporaire(p6app):  # noqa: F811
    """Données ouvert avec un aperçu DataLoader temporaire (date 1 mois) : ouvrir Commentaires ferme Données par le
    chemin habituel — aperçu abandonné, rien enregistré ; puis Données referme Commentaires."""
    page, pid, avant = p6app
    sidebar(page)
    page.locator('[data-act=dates]').click(); page.locator('[data-preset="1m"]').click()
    page.wait_for_function("document.querySelector('[data-result]').textContent.includes('107,31')")
    page.locator('[data-act=preview]').click()
    assert page.locator('.dm-workspace-el--apercu').count() == 1
    page.locator(RUBAN).get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(RUBAN).get_by_role("button", name="Commentaires", exact=True).click()
    expect(page.locator(PANE)).to_be_visible()
    assert page.evaluate("() => [...document.querySelectorAll('.dm-workspace-slide .dm-workspace-el--selected')].map(n => n.dataset.dmElementId)") == ['t0']   # sélection gardée
    expect(page.locator('.dm-workspace-el--apercu')).to_have_count(0)            # aperçu abandonné
    page.wait_for_function("() => document.querySelector('[data-ref=panel]').hidden")
    assert save(page, pid)['slides'] == avant['slides']                           # rien appliqué ni enregistré
    page.locator(".dm-workspace-slide [data-dm-element-id=t0]").click(position={"x": 4, "y": 4})   # save() a vidé la sélection
    page.locator(RUBAN).get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(RUBAN).get_by_role("button", name="Données", exact=True).click()
    expect(page.locator(PANE)).to_be_hidden()
    expect(page.locator('[data-ref=panel]')).to_be_visible()
