"""Expiration et relance explicite dans le Workspace, Repérage désactivé."""
from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame  # noqa: F401
from test_p6_batch03_statuts import creer, lien, reperage


def test_p1210_expiration_et_nouveau_controle(app):
    page, pid = app()

    def short_cache(route):
        resp = route.fetch()
        route.fulfill(content_type="application/javascript", body=resp.text() + """
          ;(() => {
            const api = DeckMaker.automationStatus;
            DeckMaker.automationStatus = {...api, create: opts => api.create({...opts, maxAge: 2500})};
          })();
        """)

    page.route("**/automation-status.js*", short_cache)
    creer(page, pid, table=[["Valeur", 108.31, lien("test", "ZZF01", {"kind": "report"})]])
    page.evaluate("TrameAtelier.chargerCatalogue(false).then(() => null)")
    reperage(page, False)
    reads = []
    page.route("**/api/donnees/points?*", lambda route: reads.append(route))
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(".dm-ac-ribbon-btn").click()
    box = page.locator(".dm-ac-dialog")
    total = box.locator(".dm-ac-total [data-count=ok] b")
    button = box.get_by_role("button", name="Vérifier à nouveau")
    time = box.locator("[data-last-check] time")

    def release_read(n, status=200):
        with page.expect_event("response", lambda r: "/api/donnees/points?" in r.url):
            page.wait_for_function("() => !!document.querySelector('.dm-ac-busy[data-busy]')")
            # Playwright distribue les événements réseau pendant les appels synchrones.
            for _ in range(20):
                if len(reads) >= n:
                    break
                page.wait_for_timeout(25)
            assert len(reads) == n
            reads[-1].fulfill(status=status, json={
                "points": [{"date": "2026-08-31", "value": 108.31}]
            } if status == 200 else {"detail": "Panne synthétique"})

    release_read(1)
    expect(total).to_have_text("1")
    initial = time.get_attribute("datetime")
    expect(box.locator("[data-busy]")).to_be_visible(timeout=5000)
    expect(total).to_have_text("0")
    expect(time).to_have_attribute("datetime", initial)
    expect(button).to_have_attribute("aria-disabled", "true")
    button.dispatch_event("click")  # même en forçant l’événement, aucune lecture concurrente
    release_read(2, 500)
    expect(box.locator(".dm-ac-total [data-count=error] b")).to_have_text("1")
    assert len(reads) == 2
    assert time.get_attribute("datetime") > initial
    button.click()
    expect(total).to_have_text("0")
    release_read(3)
    expect(total).to_have_text("1")
    expect(box.locator("[data-busy]")).to_have_count(0)
