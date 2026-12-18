"""P10-08 — DataLoader MULTI-SÉRIES et étiquettes : deux séries reliées à deux sources aux données distinctes, étiquettes activées et
personnalisées depuis le ruban (bouton + menu compact), VRAIE actualisation des deux séries (2e jeu), puis ajout d'une observation (3e jeu),
sauvegarde, F5. Les étiquettes dessinées suivent les nouvelles valeurs ; réglages, noms, identifiants, liaisons et couleurs conservés.
Faux DataLoader à la frontière HTTP. Données synthétiques."""
import json
import os
from pathlib import Path

from playwright.sync_api import expect

import test_panneau_donnees as TPD
from test_panneau_donnees import trame  # noqa: F401
from test_personnalisation import enregistrer, noeud
from test_task07_avance import relier
from test_task26_personnaliser import atelier  # noqa: F401
from test_p10_07_dataloader_multi import el, modifier, valeurs


def etiquettes(page, eid):
    return [t.replace(' ', ' ').replace(' ', ' ') for t in noeud(page, eid).locator('.dm-workspace-chart__datalabel').all_text_contents()]


def euros(v):
    return f'{v:.1f}'.replace('.', ',') + ' €'


def test_etiquettes_suivent_l_actualisation_des_deux_series(atelier):  # noqa: F811
    page, ids = atelier
    pid, eid = ids['projet'], ids['lie']
    phase = {'n': 1}
    original = TPD._FauxDataLoader.do_GET

    def patche(self):
        if self.path.split('?')[0].rstrip('/').endswith('/series'):
            ticker = TPD.parse_qs(TPD.urlparse(self.path).query)['tickers'][0]
            mois = [f'2025-{m:02d}-28' for m in range(1, 13)]
            a = ticker == 'ZZAP XX'
            if phase['n'] == 1:
                vals = [float(m) for m in range(1, 13)] if a else [100.0 + m for m in range(1, 13)]
            else:
                vals = [float(m * 10 + 5) for m in range(1, 13)] if a else [200.0 + 3 * m for m in range(1, 13)]
                if phase['n'] == 3:
                    vals[-1] = -7.5 if a else 0.0                        # observation modifiée (la période enregistrée du graphique s'arrête en 12/2025) : négative et nulle
            donnee = json.dumps({'dates': mois, 'tickers': [ticker], ticker: vals}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(donnee)
            return
        original(self)

    def actualiser():
        page.locator('.dm-workspace-ribbon').get_by_role('tab', name='Accueil', exact=True).click()   # « Données » est dans Accueil
        relier(page, eid, 0, 'ZZAP XX')
        enregistrer(page)
        relier(page, eid, 1, 'ZZAQ XX')
        enregistrer(page)

    TPD._FauxDataLoader.do_GET = patche
    try:
        modifier(page, pid, eid,
                 "const b = { bindingId: 'binding-test-s2', role: 'series', label: 'Série 2', seriesId: null, universeId: null };"
                 " e.bindings.push(b); e.content.series.push({ seriesKey: 's2', label: 'Série 2', bindingId: b.bindingId, cachedPoints: [{ x: '2025-01-28', y: 1 }] });"
                 " e.style.seriesStyles = e.style.seriesStyles || {}; e.style.seriesStyles.s2 = { color: '#1BAF7A' }; e.style.showLegend = true; e.style.legendPosition = 'bottom';")
        actualiser()
        # étiquettes activées et personnalisées depuis le ruban (bouton + menu compact)
        noeud(page, eid).click()
        ruban = page.locator('.dm-workspace-ribbon')
        ruban.get_by_role('tab', name='Format', exact=True).click()
        ruban.get_by_role('button', name='Étiquettes', exact=True).click()
        ruban.get_by_role('button', name='Étiquettes : options', exact=True).click()
        menu = page.locator('.dm-workspace-labels-menu')
        expect(menu).to_be_visible()
        menu.get_by_label('Dernier point seulement', exact=True).click()
        menu.get_by_label('Format des valeurs', exact=True).select_option('currency')
        menu.get_by_label('Taille', exact=True).fill('11')
        menu.get_by_label('Taille', exact=True).press('Enter')
        menu.locator("select[aria-label$=' : position']").nth(1).select_option('below')
        page.keyboard.press('Escape')
        enregistrer(page)
        avant = el(page, pid, eid)
        reglages = {'dataLabels': avant['style']['dataLabels'], 's2': avant['style']['seriesStyles']['s2'].get('dataLabels')}
        assert reglages['dataLabels']['format'] == {'kind': 'currency', 'decimals': 1, 'currency': 'EUR'} and reglages['s2'] == {'position': 'below'}
        v1 = valeurs(avant)
        assert etiquettes(page, eid) == [euros(v1[0][-1]), euros(v1[1][-1])] == ['12,0 €', '112,0 €']
        phase['n'] = 2                                                                                # actualisation des DEUX séries
        actualiser()
        apres = el(page, pid, eid)
        v2 = valeurs(apres)
        assert v2[0][-1] == 125.0 and v2[1][-1] == 236.0
        assert etiquettes(page, eid) == ['125,0 €', '236,0 €']                                        # étiquettes = nouvelles valeurs
        phase['n'] = 3                                                                                # observation ajoutée (négative / nulle)
        actualiser()
        ajout = el(page, pid, eid)
        v3 = valeurs(ajout)
        assert v3[0][-1] == -7.5 and v3[1][-1] == 0.0 and v3[0][:-1] == v2[0][:-1] and v3[1][:-1] == v2[1][:-1]   # seule l'observation modifiée change
        assert etiquettes(page, eid) == ['-7,5 €', '0,0 €'], etiquettes(page, eid)
        for e in (apres, ajout):
            assert e['style']['dataLabels'] == reglages['dataLabels'] and e['style']['seriesStyles']['s2'].get('dataLabels') == reglages['s2']
            assert [s['seriesKey'] for s in e['content']['series']] == ['s1', 's2']
            assert [s['label'] for s in e['content']['series']] == [s['label'] for s in avant['content']['series']]
            assert [b['bindingId'] for b in e['bindings']] == [b['bindingId'] for b in avant['bindings']]
            assert [b.get('seriesId') for b in e['bindings']] == [b.get('seriesId') for b in avant['bindings']]
            assert {k: v.get('color') for k, v in e['style']['seriesStyles'].items()} == {k: v.get('color') for k, v in avant['style']['seriesStyles'].items()}
        page.reload()
        page.wait_for_selector(f"[data-dm-element-id='{eid}'] svg")
        f5 = el(page, pid, eid)
        assert valeurs(f5) == v3 and f5['style'] == ajout['style'] and etiquettes(page, eid) == ['-7,5 €', '0,0 €']
        # P10-08 D1 : OFF général puis nouvelle actualisation : aucune étiquette, valeurs actualisées, réglages (général et par série) intacts
        noeud(page, eid).click()
        ruban.get_by_role('tab', name='Format', exact=True).click()
        ruban.get_by_role('button', name='Étiquettes', exact=True).click()
        phase['n'] = 2
        actualiser()
        off = el(page, pid, eid)
        assert etiquettes(page, eid) == [] and valeurs(off) == v2
        assert off['style']['dataLabels'] == dict(reglages['dataLabels'], hideAll=True) and off['style']['seriesStyles']['s2'].get('dataLabels') == reglages['s2']
        try:
            (Path(os.environ.get('TRAME_P6_AUDIT_DIR', '.')) / 'dataloader_multi_series_etiquettes.json').write_text(json.dumps(
                {k: {'series': e['content']['series'], 'bindings': e['bindings'], 'style': {'dataLabels': e['style'].get('dataLabels'), 'seriesStyles': e['style'].get('seriesStyles')}}
                 for k, e in (('avant', avant), ('apres_actualisation', apres), ('apres_ajout_observation', ajout), ('apres_f5', f5))}
                | {'etiquettes_rendues': {'avant': ['12,0 €', '112,0 €'], 'apres_actualisation': ['125,0 €', '236,0 €'], 'apres_ajout_et_f5': etiquettes(page, eid)}},
                ensure_ascii=False, indent=1), encoding='utf-8')
        except OSError:
            pass
    finally:
        TPD._FauxDataLoader.do_GET = original
