"""P10-06 — DataLoader : VRAIE actualisation d'une liaison avec de NOUVELLES observations (faux DataLoader à la frontière HTTP, deux
jeux de données différents). Le seul parcours d'actualisation d'un graphique relié est « Actualiser les valeurs » de la sidebar Données
(série déjà reliée → relit ses dernières valeurs) ; le menu « Recalcul » ne concerne que les formules. Données synthétiques."""
import json
import os
from pathlib import Path

import test_panneau_donnees as TPD
from test_panneau_donnees import trame  # noqa: F401
from test_personnalisation import enregistrer
from test_task07_avance import relier
from test_task26_personnaliser import atelier  # noqa: F401

PERSO = ("e.style.title = 'Titre fonds'; e.style.showTitle = true; e.style.titleStyle = { color: '#AA0000', fontSizePt: 20, italic: true };"
         " e.style.description = { show: true, text: 'Source : DataLoader synthétique', position: 'bottom', style: { color: '#007A33', bold: true, fontSizePt: 9, align: 'right' } };"
         " e.style.layout = { description: { x: 0.1, y: 0.88, w: 0.6, h: 0.08 } };")


def serveur(page, pid):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)


def el(page, pid, eid):
    return next(e for s in serveur(page, pid)['slides'] for e in s['elements'] if e['elementId'] == eid)


def serie(e):
    """Valeurs financières effectivement présentes dans le graphique (séries reliées uniquement)."""
    liees = {b['seriesKey'] if 'seriesKey' in b else None for b in e['bindings'] if b.get('seriesId')}
    out = []
    for s in e['content']['series']:
        out.append([p['y'] for p in s['cachedPoints']])
    return out


def personnaliser(page, pid, eid):
    page.evaluate("""async ([id, eid, js]) => {
      const p = await (await fetch('api/projets/' + id)).json();
      const e = p.slides.flatMap(s => s.elements).find(x => x.elementId === eid);
      new Function('e', js)(e);
      const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
      if (!r.ok) throw Error(await r.text()); }""", [pid, eid, PERSO])
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] svg")


def test_actualisation_reelle_nouvelles_valeurs_et_personnalisation_conservee(atelier):  # noqa: F811
    page, ids = atelier
    pid, eid = ids['projet'], ids['lie']
    deuxieme = {'actif': False}
    original = TPD._FauxDataLoader.do_GET

    def patche(self):   # 2e jeu : mêmes dates, valeurs ×10 + 5 (réellement différentes)
        if deuxieme['actif'] and self.path.split('?')[0].rstrip('/').endswith('/series'):
            url = TPD.urlparse(self.path)
            ticker = TPD.parse_qs(url.query)['tickers'][0]
            corps = {'dates': [f'2025-{m:02d}-28' for m in range(1, 13)], 'tickers': [ticker], ticker: [float(m * 10 + 5) for m in range(1, 13)]}
            donnee = json.dumps(corps).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json')
            self.end_headers()
            self.wfile.write(donnee)
            return
        original(self)

    TPD._FauxDataLoader.do_GET = patche
    try:
        relier(page, eid, 0, 'ZZAP XX')                                                                    # 1er jeu de données
        enregistrer(page)
        premier = el(page, pid, eid)
        v1 = serie(premier)[0]
        assert v1 and v1[-1] != 125.0
        personnaliser(page, pid, eid)
        avant = el(page, pid, eid)
        # le 2e jeu devient la source, puis VRAIE commande d'actualisation depuis l'interface (« Actualiser les valeurs »)
        deuxieme['actif'] = True
        relier(page, eid, 0, 'ZZAP XX')
        enregistrer(page)
        apres = el(page, pid, eid)
        v2 = serie(apres)[0]
        try:   # preuve : valeurs avant / après actualisation
            (Path(os.environ.get('TRAME_P6_AUDIT_DIR', '.')) / 'dataloader_valeurs.json').write_text(json.dumps({'avant': v1, 'apres': v2}), encoding='utf-8')
        except OSError:
            pass
        assert v2 != v1 and v2[-1] == 125.0, (v1, v2)                                                      # nouvelles valeurs réellement appliquées
        for cle in ('title', 'showTitle', 'titleStyle', 'description', 'layout', 'legendPosition', 'seriesStyles'):
            assert apres['style'].get(cle) == avant['style'].get(cle), cle                                  # personnalisation conservée
        assert apres['elementId'] == avant['elementId'] and apres['layout'] == avant['layout']
        assert [s['seriesKey'] for s in apres['content']['series']] == [s['seriesKey'] for s in avant['content']['series']]
        assert [b['bindingId'] for b in apres['bindings']] == [b['bindingId'] for b in avant['bindings']]
        liee = [b for b in apres['bindings'] if b.get('seriesId')]
        assert len(liee) == 1 and liee[0]['seriesId'] == [b for b in avant['bindings'] if b.get('seriesId')][0]['seriesId']   # liaison inchangée
        assert page.locator(f"[data-dm-element-id='{eid}'] [data-chart-part='description']").count() == 1
        # F5
        page.reload()
        page.wait_for_selector(f"[data-dm-element-id='{eid}'] svg")
        f5 = el(page, pid, eid)
        assert serie(f5)[0] == v2
        for cle in ('title', 'titleStyle', 'description', 'layout'):
            assert f5['style'].get(cle) == avant['style'].get(cle), cle
        assert page.locator(f"[data-dm-element-id='{eid}'] [data-chart-part='title']").count() == 1
    finally:
        TPD._FauxDataLoader.do_GET = original
