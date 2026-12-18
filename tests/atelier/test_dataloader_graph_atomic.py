"""A failed real-data replacement must retain all old graph bindings, points and styles."""
import json
import re
from urllib.parse import parse_qs, urlsplit

import pytest
from test_panneau_donnees import atelier, trame, ouvrir_donnees, remplacer, choisir, attendre_dates, projet_serveur  # noqa: F401


@pytest.mark.parametrize('failure', ['http502', 'empty', 'timeout'])
def test_failed_graph_replacement_preserves_complete_project(atelier, failure):
    page, ids = atelier
    before = projet_serveur(page, ids)

    def fail(route):
        if parse_qs(urlsplit(route.request.url).query).get('serie') != ['fixture_actions|ZZAQ XX|PX_LAST']:
            route.continue_()
        elif failure == 'http502':
            route.fulfill(status=502, content_type='application/json', body='{"detail":"Source indisponible"}')
        elif failure == 'empty':
            route.fulfill(status=200, content_type='application/json', body=json.dumps({'seriesId':'fixture_actions|ZZAQ XX|PX_LAST','points':[]}))
        else:
            route.abort('timedout')

    page.route(re.compile(r'/api/donnees/points(?:\?|$)'), fail)
    ouvrir_donnees(page, ids['graphe'])
    remplacer(page)
    choisir(page, 'ZZAQ XX', 'fixture_actions|ZZAQ XX|PX_LAST')   # P9-07 : Catalogue → Dates de la sidebar
    attendre_dates(page)
    # lecture en échec (ou sans observation) : erreur visible, validation impossible, aucune valeur inventée
    assert page.locator('.dm-cdp .dm-tdp-date__res').inner_text().startswith('⚠')
    assert page.locator('.dm-cdp [data-act=apply]').is_disabled()
    page.locator('.dm-cdp [data-act=cancel]').click()
    page.wait_for_selector('.dm-cdp[data-step=grid]')
    page.locator('.dm-workspace-canvas').click(position={'x':5,'y':5})
    with page.expect_response(lambda r:r.request.method=='PUT' and '/api/projets/' in r.url) as saved:
        page.keyboard.press('Control+s')
    assert saved.value.ok
    assert projet_serveur(page, ids)['slides'] == before['slides']
    page.reload()
    page.wait_for_selector('.dm-workspace-slide')
    assert projet_serveur(page, ids)['slides'] == before['slides']
