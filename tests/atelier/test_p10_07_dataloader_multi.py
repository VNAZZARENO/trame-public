"""P10-07 final — DataLoader MULTI-SÉRIES : deux sources aux données distinctes, renommage direct de la 1re série depuis la légende, couleur,
VRAIE actualisation (« Actualiser les valeurs ») des deux séries avec un 2e jeu de données ; nom personnalisé conservé, 2e série inchangée dans son
nom, identifiants et liaisons intacts, F5. Faux DataLoader à la frontière HTTP. Données synthétiques."""
import json
import os
from pathlib import Path

from playwright.sync_api import expect

import test_panneau_donnees as TPD
from test_panneau_donnees import trame  # noqa: F401
from test_personnalisation import enregistrer
from test_task07_avance import relier
from test_task26_personnaliser import atelier  # noqa: F401

PUT = """async ([id, eid, js]) => {
  const p = await (await fetch('api/projets/' + id)).json();
  const e = p.slides.flatMap(s => s.elements).find(x => x.elementId === eid);
  new Function('e', js)(e);
  const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
  if (!r.ok) throw Error(await r.text()); }"""


def el(page, pid, eid):
    p = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    return next(e for s in p['slides'] for e in s['elements'] if e['elementId'] == eid)


def modifier(page, pid, eid, js):
    page.evaluate(PUT, [pid, eid, js])
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] svg")


def valeurs(e):
    return [[p['y'] for p in s['cachedPoints']] for s in e['content']['series']]


def test_deux_series_liees_nom_personnalise_conserve_apres_actualisation(atelier):  # noqa: F811
    page, ids = atelier
    pid, eid = ids['projet'], ids['lie']
    phase = {'n': 1}
    original = TPD._FauxDataLoader.do_GET

    def patche(self):   # deux sources aux données DISTINCTES ; 2e jeu différent pour chacune
        if self.path.split('?')[0].rstrip('/').endswith('/series'):
            url = TPD.urlparse(self.path)
            ticker = TPD.parse_qs(url.query)['tickers'][0]
            if phase['n'] == 1:
                vals = [float(m) for m in range(1, 13)] if ticker == 'ZZAP XX' else [100.0 + m for m in range(1, 13)]
            else:
                vals = [float(m * 10 + 5) for m in range(1, 13)] if ticker == 'ZZAP XX' else [200.0 + 3 * m for m in range(1, 13)]
            donnee = json.dumps({'dates': [f'2025-{m:02d}-28' for m in range(1, 13)], 'tickers': [ticker], ticker: vals}).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(donnee)
            return
        original(self)

    TPD._FauxDataLoader.do_GET = patche
    try:
        modifier(page, pid, eid,
                 "const b = { bindingId: 'binding-test-s2', role: 'series', label: 'Série 2', seriesId: null, universeId: null };"
                 " e.bindings.push(b); e.content.series.push({ seriesKey: 's2', label: 'Série 2', bindingId: b.bindingId, cachedPoints: [{ x: '2025-01-28', y: 1 }] });"
                 " e.style.seriesStyles = e.style.seriesStyles || {}; e.style.seriesStyles.s2 = { color: '#1BAF7A' }; e.style.showLegend = true; e.style.legendPosition = 'bottom';")
        relier(page, eid, 0, 'ZZAP XX')
        enregistrer(page)
        relier(page, eid, 1, 'ZZAQ XX')
        enregistrer(page)
        base = el(page, pid, eid)
        assert [s['seriesKey'] for s in base['content']['series']] == ['s1', 's2']
        assert [b.get('seriesId') is not None for b in base['bindings']] == [True, True]
        # renommage DIRECT de la 1re série depuis la légende (aucune sidebar), puis couleur
        page.locator(f"[data-dm-element-id='{eid}'] [data-legend-key='s1']").dblclick()
        champ = page.locator(f"[data-dm-element-id='{eid}'] .dm-chart-text-edit")
        expect(champ).to_be_visible()
        champ.fill('Actions françaises')
        champ.press('Enter')
        enregistrer(page)
        assert el(page, pid, eid)['content']['series'][0]['label'] == 'Actions françaises'
        modifier(page, pid, eid, "e.style.seriesStyles.s1 = Object.assign({}, e.style.seriesStyles.s1, { color: '#AA3300' });")
        avant = el(page, pid, eid)
        v1 = valeurs(avant)
        assert v1[0] != v1[1] and v1[0][-1] == 12.0 and v1[1][-1] == 112.0, v1
        phase['n'] = 2                                                                                     # 2e jeu : actualisation des DEUX séries
        relier(page, eid, 0, 'ZZAP XX')
        enregistrer(page)
        relier(page, eid, 1, 'ZZAQ XX')
        enregistrer(page)
        apres = el(page, pid, eid)
        v2 = valeurs(apres)
        try:   # preuve : JSON avant / après avec les deux séries complètes
            (Path(os.environ.get('TRAME_P6_AUDIT_DIR', '.')) / 'dataloader_multi_series.json').write_text(json.dumps(
                {k: {'series': e['content']['series'], 'bindings': e['bindings'], 'seriesStyles': e['style']['seriesStyles']} for k, e in (('avant', avant), ('apres', apres))},
                ensure_ascii=False, indent=1), encoding='utf-8')
        except OSError:
            pass
        assert v2[0][-1] == 125.0 and v2[1][-1] == 236.0 and v2 != v1, (v1, v2)                            # les DEUX séries ont de nouvelles valeurs, distinctes
        assert [s['label'] for s in apres['content']['series']] == ['Actions françaises', 'Série 2']        # nom perso conservé ; la 2e garde le sien
        assert [s['seriesKey'] for s in apres['content']['series']] == ['s1', 's2']
        assert [b['bindingId'] for b in apres['bindings']] == [b['bindingId'] for b in avant['bindings']]
        assert [b.get('seriesId') for b in apres['bindings']] == [b.get('seriesId') for b in avant['bindings']]
        assert [s['bindingId'] for s in apres['content']['series']] == [s['bindingId'] for s in avant['content']['series']]
        assert apres['style']['seriesStyles'] == avant['style']['seriesStyles'] and apres['style']['seriesStyles']['s1']['color'] == '#AA3300'
        page.reload()
        page.wait_for_selector(f"[data-dm-element-id='{eid}'] svg")
        f5 = el(page, pid, eid)
        assert valeurs(f5) == v2                                                                           # données associées à la bonne série après F5
        assert [s['label'] for s in f5['content']['series']] == ['Actions françaises', 'Série 2']
        txt = page.locator(f"[data-dm-element-id='{eid}'] [data-legend-key]").all_text_contents()
        assert txt[0].startswith('Actions fran') and txt[1].startswith('S')
    finally:
        TPD._FauxDataLoader.do_GET = original
