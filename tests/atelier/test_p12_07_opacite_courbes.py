"""P12-07 — opacité propre de chaque courbe (style.seriesStyles[k].lineOpacity, 0–1, absente = 100 %).

Workspace réel (Playwright), graphiques et exports SYNTHÉTIQUES. Curseur d'opacité d'Accueil › Police + champ numérique
synchronisé ; courbes indépendantes ; graphique combiné ; sauvegarde / F5 ; Undo / Redo ; duplication ; miniatures ;
export PPTX natif (a:alpha réellement écrit) ; contrat JS / Python ; opacité du fond inchangée.
"""
import io
import json
import re
import zipfile

from playwright.sync_api import expect

from test_calc_mode import trame  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p6_batch02_textes import capture
from test_p10_01_composants_graphiques import creer, graphe, noeud, sur, element, accueil

SLIDER = '.dm-workspace-opacity__range'
CHAMP = '.dm-workspace-opacity__value'


def courbe(page, eid, cle):
    return noeud(page, eid).locator(f'path[data-chart-part="series"][data-chart-key="{cle}"]')


def choisir(page, eid, cle):
    """Sélectionne la série (courbe) : 1er clic = graphique, clic sur le tracé = la série."""
    noeud(page, eid).click(position={'x': 4, 'y': 4})
    page.mouse.click(*sur(page, noeud(page, eid).locator(f'polyline[data-chart-part="series"][data-chart-key="{cle}"]')))


def style_serie(page, pid, eid, cle, reselect=True):
    """Style enregistré de la série ; save() désélectionne le graphique : on resélectionne la courbe ensuite."""
    st = element(page, pid, eid)['style']['seriesStyles'][cle]
    if reselect:
        accueil(page); choisir(page, eid, cle)
    return st


def alpha_stroke(page, eid, cle):
    return courbe(page, eid, cle).get_attribute('stroke-opacity')


def exporter_pptx(page, pid, tmp_path):
    """Export PowerPoint natif du projet synthétique (service d'export en processus : l'interrupteur HTTP TRAME_EXPORT_PPTX reste éteint)."""
    from config import Settings
    from trame import export_service
    projet = page.evaluate("id=>fetch('api/projets/'+id).then(r=>r.json())", pid)
    (tmp_path / 'images').mkdir(parents=True, exist_ok=True)
    reglages = Settings(data_dir=tmp_path, dataloader_url='http://127.0.0.1:9/api', export_pptx=True)
    plan, octets, ctx = export_service.preparer(reglages, projet, 'modern', None)
    assert octets, [a for a in plan.avertissements if a['niveau'] == 'bloquant']
    z = zipfile.ZipFile(io.BytesIO(octets))
    return {n: z.read(n).decode('utf8', 'ignore') for n in z.namelist() if re.match(r'ppt/charts/chart\d+\.xml', n)}


def alphas_series(xml):
    """{idx de série: [valeurs a:alpha du trait c:ser/c:spPr/a:ln]} lu dans le XML natif exporté."""
    out = {}
    for ser in re.findall(r'<c:ser>.*?</c:ser>', xml, re.S):
        idx = int(re.search(r'<c:idx val="(\d+)"', ser).group(1))
        sp = re.search(r'<c:spPr>(.*?)</c:spPr>', ser, re.S)
        out[idx] = re.findall(r'<a:alpha val="(\d+)"', re.search(r'<a:ln.*?</a:ln>', sp.group(1), re.S).group(0)) if sp and '<a:ln' in sp.group(1) else []
    return out


def test_curseur_champ_0_40_100_synchronises_series_independantes_et_apercu_temps_reel(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('g1', kind='line')])
    avant = element(page, pid, 'g1')
    accueil(page)
    choisir(page, 'g1', 's1')
    expect(page.locator(SLIDER)).to_be_enabled(); expect(page.locator(CHAMP)).to_be_enabled()
    expect(page.locator(CHAMP)).to_have_value('100')                       # défaut : 100 %, aucune clé écrite
    assert 'lineOpacity' not in style_serie(page, pid, 'g1', 's1')
    # aperçu en temps réel : le curseur bouge (événement input) → la courbe change AVANT la validation, rien n'est écrit
    page.locator(SLIDER).evaluate("n => { n.value = '25'; n.dispatchEvent(new Event('input', { bubbles: true })); }")   # input seul = aperçu (fill() enverrait aussi change)
    expect(page.locator(CHAMP)).to_have_value('25')
    assert alpha_stroke(page, 'g1', 's1') == '0.25'
    assert alpha_stroke(page, 'g1', 's2') is None
    expect(page.locator('[data-ref="btnUndo"]')).to_be_disabled()     # l'aperçu n'écrit rien dans le projet ni dans l'historique
    page.locator(SLIDER).dispatch_event('change')                          # validation : une modification
    assert style_serie(page, pid, 'g1', 's1')['lineOpacity'] == 0.25
    # champ numérique → curseur synchronisé : 40 %
    page.locator(CHAMP).fill('40'); page.locator(CHAMP).press('Enter')
    expect(page.locator(SLIDER)).to_have_value('40')
    assert style_serie(page, pid, 'g1', 's1')['lineOpacity'] == 0.4 and alpha_stroke(page, 'g1', 's1') == '0.4'
    # 0 % : courbe transparente mais sélectionnable (la zone de clic reste)
    page.locator(CHAMP).fill('0'); page.locator(CHAMP).press('Enter')
    assert style_serie(page, pid, 'g1', 's1')['lineOpacity'] == 0 and alpha_stroke(page, 'g1', 's1') == '0'
    assert noeud(page, 'g1').locator('polyline[data-chart-part="series"][data-chart-key="s1"]').count() == 1
    # valeurs hors bornes : bornées à 0–100
    page.locator(CHAMP).fill('250'); page.locator(CHAMP).press('Enter')
    assert 'lineOpacity' not in style_serie(page, pid, 'g1', 's1') and alpha_stroke(page, 'g1', 's1') is None     # 100 % = clé retirée (rétrocompatible)
    # série 2 indépendante
    page.locator(CHAMP).fill('40'); page.locator(CHAMP).press('Enter')
    choisir(page, 'g1', 's2')
    expect(page.locator(CHAMP)).to_have_value('100')
    page.locator(CHAMP).fill('70'); page.locator(CHAMP).press('Enter')
    s1, s2 = (style_serie(page, pid, 'g1', k) for k in ('s1', 's2'))
    assert s1['lineOpacity'] == 0.4 and s2['lineOpacity'] == 0.7
    # couleurs, épaisseurs, marqueurs, données et fond : inchangés
    apres = element(page, pid, 'g1')
    for k in ('s1', 's2'):
        a, b = avant['style']['seriesStyles'][k], apres['style']['seriesStyles'][k]
        assert {c: b[c] for c in ('color', 'lineWidthPt', 'showMarkers')} == {c: a[c] for c in ('color', 'lineWidthPt', 'showMarkers')}
    assert apres['content'] == avant['content'] and apres['style'].get('background') == avant['style'].get('background') and 'backgroundOpacity' not in apres['style']
    accueil(page); choisir(page, 'g1', 's2')     # element() a désélectionné
    # champ vide / invalide : valeur précédente conservée, aucune écriture
    page.locator(CHAMP).fill(''); page.locator(CHAMP).press('Enter')
    expect(page.locator(CHAMP)).to_have_value('70')
    assert style_serie(page, pid, 'g1', 's2')['lineOpacity'] == 0.7


def test_graphique_combine_colonnes_et_courbe(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('g1', kind='column')])
    page.evaluate("""async id=>{const p=await(await fetch('api/projets/'+id)).json(), e=p.slides[0].elements[0];
      e.style.seriesStyles.s2.chartType='line'; e.style.seriesStyles.s2.axis='primary';
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})}); if(!r.ok)throw Error(await r.text());}""", pid)
    page.reload(); page.wait_for_selector('.dm-workspace-slide [data-dm-element-id]')
    accueil(page)
    choisir(page, 'g1', 's2')                                              # la courbe du combiné
    expect(page.locator(SLIDER)).to_be_enabled()
    page.locator(CHAMP).fill('30'); page.locator(CHAMP).press('Enter')
    assert style_serie(page, pid, 'g1', 's2')['lineOpacity'] == 0.3 and alpha_stroke(page, 'g1', 's2') == '0.3'
    assert noeud(page, 'g1').locator('rect[data-chart-part="series"][data-chart-key="s1"][opacity], rect[data-chart-part="series"][data-chart-key="s1"][fill-opacity]').count() == 0   # colonnes intactes
    # une série en colonnes n'a pas d'opacité de courbe : réglage désactivé, rien d'écrit
    noeud(page, 'g1').click(position={'x': 4, 'y': 4})
    page.mouse.click(*sur(page, noeud(page, 'g1').locator('rect[data-chart-part="series"][data-chart-key="s1"]').nth(2)))
    expect(page.locator(SLIDER)).to_be_disabled(); expect(page.locator(CHAMP)).to_be_disabled()
    assert 'lineOpacity' not in style_serie(page, pid, 'g1', 's1', reselect=False)


def test_sauvegarde_f5_undo_redo_duplication_miniatures(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('g1', kind='line')])
    accueil(page)
    choisir(page, 'g1', 's1')
    page.locator(CHAMP).fill('40'); page.locator(CHAMP).press('Enter')
    save(page, pid)
    page.reload(); page.wait_for_selector('.dm-workspace-slide [data-dm-element-id]')       # F5 : opacité conservée
    assert style_serie(page, pid, 'g1', 's1')['lineOpacity'] == 0.4 and alpha_stroke(page, 'g1', 's1') == '0.4'
    accueil(page); choisir(page, 'g1', 's1')
    expect(page.locator(CHAMP)).to_have_value('40'); expect(page.locator(SLIDER)).to_have_value('40')
    # Undo / Redo : un seul pas (l'historique repart de zéro après F5)
    page.locator(CHAMP).fill('60'); page.locator(CHAMP).press('Enter')
    assert alpha_stroke(page, 'g1', 's1') == '0.6'
    page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    page.keyboard.press('Control+z')
    assert alpha_stroke(page, 'g1', 's1') == '0.4'
    page.keyboard.press('Control+y')
    assert alpha_stroke(page, 'g1', 's1') == '0.6'
    page.keyboard.press('Control+z')
    assert alpha_stroke(page, 'g1', 's1') == '0.4'
    # miniatures : la courbe y est restituée avec la même opacité (et sans l'autre série)
    vign = page.locator('.dm-workspace-thumbs')
    assert vign.locator('path[stroke-opacity="0.4"]').count() == 1, 'miniature sans opacité de courbe'
    # duplication de la slide : l'opacité est recopiée, la copie est indépendante
    save(page, pid)
    page.locator('.dm-workspace-thumbs [data-dm-slide-id]').first.click(button='right')
    page.get_by_role('menuitem', name=re.compile('^Dupliquer la slide')).click()
    p = save(page, pid)
    assert len(p['slides']) == 2
    ops = [s['elements'][0]['style']['seriesStyles']['s1'].get('lineOpacity') for s in p['slides']]
    assert ops == [0.4, 0.4]
    # copier-coller du graphique (slide active = la copie de la slide dupliquée)
    page.locator('.dm-workspace-slide [data-dm-element-id]').first.click(position={'x': 4, 'y': 4}); page.keyboard.press('Control+c'); page.keyboard.press('Control+v')
    p = save(page, pid)
    charts = [e for s in p['slides'] for e in s['elements'] if e['kind'] == 'chart']
    assert len(charts) == 3 and all(c['style']['seriesStyles']['s1'].get('lineOpacity') == 0.4 for c in charts)


def test_export_pptx_alpha_reel_par_serie_et_fond_independant(app, tmp_path):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('g1', kind='line')])
    page.evaluate("""async id=>{const p=await(await fetch('api/projets/'+id)).json(), e=p.slides[0].elements[0];
      e.style.seriesStyles.s1.lineOpacity=0.4; e.style.seriesStyles.s1.showMarkers=true; e.style.seriesStyles.s2.lineOpacity=0;
      e.style.background='#FFFFFF'; e.style.backgroundOpacity=0.8;
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})}); if(!r.ok)throw Error(await r.text());}""", pid)
    charts = exporter_pptx(page, pid, tmp_path)
    assert len(charts) == 1
    xml = next(iter(charts.values()))
    al = alphas_series(xml)
    assert al[0] == ['40000'] and al[1] == ['0']                            # s1 = 40 %, s2 = 0 % : alpha réellement écrit dans a:ln du c:ser
    s1 = re.findall(r'<c:ser>.*?</c:ser>', xml, re.S)[0]
    assert re.search(r'<c:marker>.*?<a:alpha val="40000"', s1, re.S)       # marqueurs de la série suivent
    assert 'a:alpha val="80000"' in xml                                     # fond (P10-05) : réglage distinct, inchangé
    # 100 % (clé absente) : aucun a:alpha sur le trait
    page.evaluate("""async id=>{const p=await(await fetch('api/projets/'+id)).json(), e=p.slides[0].elements[0];
      delete e.style.seriesStyles.s1.lineOpacity; delete e.style.seriesStyles.s2.lineOpacity;
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})}); if(!r.ok)throw Error(await r.text());}""", pid)
    al2 = alphas_series(next(iter(exporter_pptx(page, pid, tmp_path).values())))
    assert al2[0] == [] and al2[1] == []


def test_contrat_js_et_python_opacite_courbe(app):  # noqa: F811
    from trame import poc2
    contenu = {'chartType': 'line', 'xKind': 'category', 'series': [{'seriesKey': 's1', 'label': 'A', 'bindingId': None, 'cachedPoints': [{'x': 'T1', 'y': 1}, {'x': 'T2', 'y': 2}]}]}
    for valeur, attendu_ok in ((None, True), (0, True), (0.4, True), (1, True), (1.5, False), (-0.1, False), ('x', False)):
        style = {'seriesStyles': {'s1': {'color': '#2A78D6', 'lineWidthPt': 2, 'showMarkers': False}}}
        if valeur is not None:
            style['seriesStyles']['s1']['lineOpacity'] = valeur
        erreurs = []
        poc2._controler_graphe(contenu, style, erreurs.append)
        assert (not [e for e in erreurs if 'lineOpacity' in e]) == attendu_ok, (valeur, erreurs)
    # parité JS : même verdict côté navigateur
    page, pid = app()
    creer(page, pid, [graphe('g1', kind='line')])
    for valeur, attendu_ok in ((0.4, True), (1.5, False), (-0.1, False)):
        verdict = page.evaluate("""async ([id,v])=>{const p=await(await fetch('api/projets/'+id)).json(); p.slides[0].elements[0].style.seriesStyles.s1.lineOpacity=v;
          const r=DeckMaker.utils.validateProject(p); return JSON.stringify(r);}""", [pid, valeur])
        assert (('lineOpacity' not in verdict)) == attendu_ok, (valeur, verdict)


def test_captures_clair_et_sombre(app):  # noqa: F811
    """Captures de preuve (écrites seulement si TRAME_P6_AUDIT_DIR est défini) : curseur + champ, courbes 40 % / 100 %, combiné, clair et sombre."""
    page, pid = app()
    creer(page, pid, [graphe('g1', kind='line', x=.04, w=.45), graphe('g2', kind='column', x=.52, w=.45)])
    page.evaluate("""async id=>{const p=await(await fetch('api/projets/'+id)).json(), e=p.slides[0].elements[1];
      e.style.seriesStyles.s2.chartType='line'; e.style.seriesStyles.s2.axis='primary'; e.style.seriesStyles.s2.lineOpacity=0.4;
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})}); if(!r.ok)throw Error(await r.text());}""", pid)
    page.reload(); page.wait_for_selector('.dm-workspace-slide [data-dm-element-id]')
    for mode in ('clair', 'sombre'):
        if mode == 'sombre':
            page.get_by_role('button', name='Mode sombre').click(); page.wait_for_timeout(300)
        accueil(page)
        choisir(page, 'g1', 's1')
        page.locator(CHAMP).fill('40'); page.locator(CHAMP).press('Enter')
        capture(page, f'P12-07-{mode}-courbe1-40pct-curseur-et-champ')
        page.locator(CHAMP).fill('100'); page.locator(CHAMP).press('Enter')
        noeud(page, 'g2').click(position={'x': 4, 'y': 4})
        page.mouse.click(*sur(page, noeud(page, 'g2').locator('rect[data-chart-part="series"][data-chart-key="s1"]').nth(2)))
        capture(page, f'P12-07-{mode}-combine-colonne-selectionnee-reglage-desactive')
        page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
        capture(page, f'P12-07-{mode}-combine-courbe2-40pct')


def poser_70(page, pid):
    """Graphique de courbes, courbe 1 sélectionnée et réglée à 70 % (valeur enregistrée de référence)."""
    creer(page, pid, [graphe('g1', kind='line')])
    accueil(page); choisir(page, 'g1', 's1')
    page.locator(CHAMP).fill('70'); page.locator(CHAMP).press('Enter')
    assert alpha_stroke(page, 'g1', 's1') == '0.7'


def test_v244_champ_efface_puis_valide_restaure_apercu_et_champs_sans_undo(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('g1', kind='line')])
    accueil(page); choisir(page, 'g1', 's1')
    # valeur enregistrée = 100 % (aucune clé) : saisir 25, effacer, valider → aperçu 25 % ne reste pas périmé
    page.locator(CHAMP).click(); page.locator(CHAMP).fill('25')
    assert alpha_stroke(page, 'g1', 's1') == '0.25'
    page.locator(CHAMP).fill('')
    assert alpha_stroke(page, 'g1', 's1') is None                      # restauré dès l'effacement (défaut V242 : restait 0.25)
    page.locator(CHAMP).press('Enter')
    assert alpha_stroke(page, 'g1', 's1') is None
    expect(page.locator(CHAMP)).to_have_value('100'); expect(page.locator(SLIDER)).to_have_value('100')
    expect(page.locator('[data-ref="btnUndo"]')).to_be_disabled()        # aucune entrée d'historique
    # valeur enregistrée = 70 % : même parcours, la valeur restaurée est celle du modèle (70), pas 100
    page.locator(CHAMP).fill('70'); page.locator(CHAMP).press('Enter')
    page.locator(CHAMP).click(); page.locator(CHAMP).fill('25'); page.locator(CHAMP).fill(''); page.locator(CHAMP).press('Enter')
    assert alpha_stroke(page, 'g1', 's1') == '0.7'
    expect(page.locator(CHAMP)).to_have_value('70'); expect(page.locator(SLIDER)).to_have_value('70')
    page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    page.keyboard.press('Control+z')                                     # un seul pas annulable : celui du 70 %
    assert alpha_stroke(page, 'g1', 's1') is None
    assert 'lineOpacity' not in element(page, pid, 'g1')['style']['seriesStyles']['s1']


def test_v244_echap_annule_sans_validation_ni_undo(app):  # noqa: F811
    page, pid = app()
    poser_70(page, pid)
    page.locator(CHAMP).click(); page.locator(CHAMP).fill('25')
    assert alpha_stroke(page, 'g1', 's1') == '0.25'
    page.locator(CHAMP).press('Escape')                                 # annulation : ni validation ni écriture
    assert alpha_stroke(page, 'g1', 's1') == '0.7'
    expect(page.locator(CHAMP)).to_have_value('70'); expect(page.locator(SLIDER)).to_have_value('70')
    assert style_serie(page, pid, 'g1', 's1')['lineOpacity'] == 0.7      # enregistré : inchangé (défaut V242 : 0.25 validé)
    # même chose depuis le curseur : aperçu puis Échap
    page.locator(SLIDER).focus()
    page.locator(SLIDER).evaluate("n => { n.value = '10'; n.dispatchEvent(new Event('input', { bubbles: true })); }")
    assert alpha_stroke(page, 'g1', 's1') == '0.1'
    page.locator(SLIDER).press('Escape')
    assert alpha_stroke(page, 'g1', 's1') == '0.7'
    expect(page.locator(SLIDER)).to_have_value('70')
    page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    page.keyboard.press('Control+z')                                     # le seul pas d'historique est la pose des 70 %
    assert alpha_stroke(page, 'g1', 's1') is None


def alphas_pdf(octets):
    """Alphas (/CA trait, /ca remplissage) déclarés dans les ExtGState du PDF, flux compressés inclus."""
    import zlib
    brut = octets
    for m in re.finditer(rb'stream\r?\n(.*?)\r?\nendstream', octets, re.S):
        try:
            brut += b'\n' + zlib.decompress(m.group(1))
        except zlib.error:
            pass
    return sorted({(k, float(v)) for k, v in re.findall(rb'/(CA|ca)\s+([0-9]*\.?[0-9]+)', brut) for k in [k.decode()]})


def test_export_pdf_reel_opacite_de_la_courbe(app, tmp_path):  # noqa: F811
    """VRAI PDF (Edge sans interface, moteur d'impression du produit) : l'alpha de trait de la courbe 1 y figure, pas celui de la courbe 2 ni 100 %."""
    from config import Settings
    from trame import export_pdf
    page, pid = app()
    creer(page, pid, [graphe('g1', kind='line')])
    reglages = Settings(data_dir=tmp_path, dataloader_url='http://127.0.0.1:9/api', export_pdf=True, export_pptx=False)
    (tmp_path / 'images').mkdir(parents=True, exist_ok=True)

    def pdf(opacites):
        page.evaluate("""async ([id, ops]) => { const p = await (await fetch('api/projets/' + id)).json(), ss = p.slides[0].elements[0].style.seriesStyles;
          Object.keys(ops).forEach(k => { if (ops[k] === null) delete ss[k].lineOpacity; else ss[k].lineOpacity = ops[k]; });
          const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
          if (!r.ok) throw Error(await r.text()); }""", [pid, opacites])
        projet = page.evaluate("id=>fetch('api/projets/'+id).then(r=>r.json())", pid)
        from concurrent.futures import ThreadPoolExecutor   # Playwright synchrone du moteur PDF : hors de la boucle asyncio du test
        with ThreadPoolExecutor(1) as ex:
            res = ex.submit(export_pdf.generer, reglages, projet, False).result(timeout=240)
        assert res.octets and not res.bloquant, res.avertissements
        return alphas_pdf(res.octets)

    base = pdf({'s1': None, 's2': None})
    avec = pdf({'s1': 0.4, 's2': None})
    zero = pdf({'s1': 0, 's2': None})
    assert ('CA', 0.4) not in base and ('CA', 0.4) in avec, (base, avec)   # alpha de trait réellement écrit dans le PDF
    assert ('CA', 0.0) not in avec and ('CA', 0.0) in zero, (avec, zero)   # 0 % : courbe réellement transparente


def test_opacite_conservee_apres_actualisation_des_donnees_synthetiques(app):  # noqa: F811
    """VRAIE écriture d'actualisation du produit (ws.applyChartAutomation, action « dates » : nouvelles valeurs cachedPoints sur série reliée,
    une opération d'historique). Le parcours HTTP du faux DataLoader (relier) échoue déjà sur la base V239 : il n'est pas utilisé ici."""
    page, pid = app()
    creer(page, pid, [graphe('g1', kind='line')])
    page.evaluate("""async id=>{const p=await(await fetch('api/projets/'+id)).json(), e=p.slides[0].elements[0];
      e.bindings=[{bindingId:'b1',role:'series',label:'Fonds A',seriesId:'SYN-A',universeId:'SYN'}]; e.content.series[0].bindingId='b1';
      e.style.seriesStyles.s1.lineOpacity=0.4; e.style.seriesStyles.s2.lineOpacity=0.7;
      const r=await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})}); if(!r.ok)throw Error(await r.text());}""", pid)
    page.reload(); page.wait_for_selector('.dm-workspace-slide [data-dm-element-id]')
    avant = element(page, pid, 'g1')
    ys = lambda e: [[p['y'] for p in s['cachedPoints']] for s in e['content']['series']]   # noqa: E731
    slide_id = page.evaluate("id=>fetch('api/projets/'+id).then(r=>r.json()).then(p=>p.slides[0].slideId)", pid)
    res = page.evaluate("""([sid]) => { const r = TrameAtelier.courant().applyChartAutomation({ slideId: sid, elementId: 'g1', action: 'dates',
      items: [{ bindingId: 'b1', seriesId: 'SYN-A', universeId: 'SYN', dateRule: { kind: 'fixed', date: '2025-12-31' },
                points: [{ x: 'T1', y: 110 }, { x: 'T2', y: 140 }, { x: 'T3', y: 120 }, { x: 'T4', y: 160 }] }] });
      return r && r.ok !== false ? 'ok' : JSON.stringify(r); }""", [slide_id])
    assert res == 'ok', res
    apres = element(page, pid, 'g1')
    assert ys(apres)[0] == [110, 140, 120, 160] and ys(apres) != ys(avant)          # données réellement actualisées (série reliée seulement)
    assert ys(apres)[1] == ys(avant)[1]                                            # série non reliée intacte
    assert apres['style']['seriesStyles']['s1']['lineOpacity'] == 0.4 and apres['style']['seriesStyles']['s2']['lineOpacity'] == 0.7
    assert apres['style']['seriesStyles']['s1']['color'] == avant['style']['seriesStyles']['s1']['color']
    assert alpha_stroke(page, 'g1', 's1') == '0.4' and alpha_stroke(page, 'g1', 's2') == '0.7'     # rendu
    page.reload(); page.wait_for_selector('.dm-workspace-slide [data-dm-element-id]')                # F5
    assert alpha_stroke(page, 'g1', 's1') == '0.4' and alpha_stroke(page, 'g1', 's2') == '0.7'
    assert ys(element(page, pid, 'g1'))[0] == [110, 140, 120, 160]
