"""P10-04 (D9-A) — couleurs personnalisées conservées après des actualisations DataLoader réelles.

Banc de test_panneau_donnees : serveur TRAME réel, faux DataLoader déterministe à la frontière HTTP (fixtures ZZ*), vrais
moteurs de liaison et de relecture (Données › Relier / remplacer › Dates › Valider). Données synthétiques uniquement.
"""
from test_panneau_donnees import atelier, trame, ouvrir_donnees, remplacer, choisir, valider, projet_serveur  # noqa: F401
from test_p10_01_composants_graphiques import noeud, sur, couleur, accueil

AQ = 'fixture_actions|ZZAQ XX|PX_LAST'


def ajouter(page, ids, js):
    page.evaluate("""async ([id, js]) => { const p = await (await fetch('api/projets/' + id)).json();
      new Function('p', 'U', js)(p, DeckMaker.utils);
      const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
      if (!r.ok) throw Error(await r.text()); }""", [ids['projet'], js])
    page.reload()
    page.wait_for_selector('.dm-workspace-slide [data-dm-element-id] svg')


def enregistrer(page, ids):
    page.keyboard.press('Escape')
    page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    with page.expect_response(lambda r: r.request.method == 'PUT' and '/api/projets/' in r.url) as rep:
        page.keyboard.press('Control+s')
    assert rep.value.ok
    return projet_serveur(page, ids)


def graphe_de(projet, eid):
    return next(e for s in projet['slides'] for e in s['elements'] if e['elementId'] == eid)


def test_d9a_couleur_d_une_serie_suit_son_identite_apres_actualisations(atelier):  # noqa: F811
    page, ids = atelier
    gid = ids['graphe']
    # deuxième série RELIÉE (ZZAQ), points provisoires : l'actualisation relira les vraies valeurs du DataLoader
    ajouter(page, ids, """const g = p.slides.flatMap(s => s.elements).find(e => e.kind === 'chart'), s1 = g.content.series[0];
      g.bindings.push({ bindingId: 'bnd-zzaq', role: 'series', label: 'Série ZZAQ', seriesId: '%s', universeId: 'fixture_actions' });
      g.content.series.push({ seriesKey: 's2', label: 'ZZAQ', bindingId: 'bnd-zzaq', cachedPoints: s1.cachedPoints.map(q => ({ x: q.x, y: 1 })) });
      g.style.seriesStyles.s2 = Object.assign({}, g.style.seriesStyles[s1.seriesKey], { color: '#1BAF7A' }); g.style.showLegend = true;""" % AQ)
    # couleur propre à la série 2, depuis Accueil après sélection directe dans le graphique
    accueil(page)
    noeud(page, gid).click()
    cible = noeud(page, gid).locator('polyline[data-chart-key="s2"]')   # courbe : zone de clic du tracé ; sinon une barre
    page.mouse.click(*sur(page, cible if cible.count() else noeud(page, gid).locator('rect[data-chart-key="s2"]').first))
    couleur(page, 30)
    p0 = enregistrer(page, ids)
    g0 = graphe_de(p0, gid)
    perso, k1 = g0['style']['seriesStyles']['s2']['color'], g0['content']['series'][0]['seriesKey']
    assert perso != '#1BAF7A'
    c1 = g0['style']['seriesStyles'][k1]['color']
    lectures = []
    for tour, (rang, cle, serie) in enumerate([(1, 's2', AQ), (0, k1, g0['bindings'][0]['seriesId']), (1, 's2', AQ)]):
        if tour == 2:   # sauvegarde puis F5 avant la troisième actualisation
            page.reload()
            page.wait_for_selector('.dm-workspace-slide [data-dm-element-id] svg')
        ouvrir_donnees(page, gid)
        remplacer(page, rang)
        choisir(page, serie.split('|')[1], serie)
        valider(page)
        g = graphe_de(enregistrer(page, ids), gid)
        lectures.append(g)
        assert [s['seriesKey'] for s in g['content']['series']] == [k1, 's2'], tour
        assert g['style']['seriesStyles']['s2']['color'] == perso and g['style']['seriesStyles'][k1]['color'] == c1, tour
        b = {x['bindingId']: x for x in g['bindings']}
        assert b['bnd-zzaq']['seriesId'] == AQ and next(s for s in g['content']['series'] if s['seriesKey'] == 's2')['bindingId'] == 'bnd-zzaq'
    s2 = next(s for s in lectures[0]['content']['series'] if s['seriesKey'] == 's2')
    assert s2['cachedPoints'] and any(q['y'] != 1 for q in s2['cachedPoints'])   # valeurs réellement relues
    # le rendu suit l'identité : les barres de s2 portent la couleur personnalisée
    noeud(page, gid).click()
    marque = noeud(page, gid).locator('path[data-chart-key="s2"], rect[data-chart-key="s2"]').first
    teinte = marque.get_attribute('fill') if marque.get_attribute('fill') not in (None, 'none') else marque.get_attribute('stroke')
    assert teinte.upper() == perso.upper()


def test_d9a_couleur_d_une_part_et_ordre_des_parts(atelier):  # noqa: F811
    page, ids = atelier
    # anneau synthétique à trois parts ; la couleur suit sliceKey, y compris quand le tri change l'ordre affiché
    ajouter(page, ids, """const a = U.createElement('chart'); a.elementId = 'anneau'; a.layout = { x: 0.04, y: 0.62, width: 0.3, height: 0.34, rotation: 0 };
      a.content = { chartType: 'doughnut', xKind: 'category', series: [], slices: [['p1', 'Actions', 50], ['p2', 'Obligations', 30], ['p3', 'Monétaire', 20]].map(q => ({ sliceKey: q[0], label: q[1], value: q[2], bindingId: 'bs-' + q[0] })) };
      a.bindings = ['p1', 'p2', 'p3'].map((k, i) => ({ bindingId: 'bs-' + k, role: 'cell', label: 'Part ' + k, seriesId: ['fixture_actions|ZZAP XX|PX_LAST', 'fixture_actions|ZZAQ XX|PX_LAST', 'fixture_actions|ZZAP XX|PX_LAST'][i], universeId: 'fixture_actions' })); delete a.style.seriesStyles; a.style.sliceStyles = { p1: { color: '#2A78D6' }, p2: { color: '#1BAF7A' }, p3: { color: '#EDA100' } };
      a.style.pie = { holeRatio: 0.5, sort: 'none' }; p.slides[0].elements.push(a);""")
    accueil(page)
    noeud(page, 'anneau').click()
    page.mouse.click(*sur(page, noeud(page, 'anneau').locator('[data-chart-part="slice"][data-chart-key="p2"]')))
    couleur(page, 30)
    a = graphe_de(enregistrer(page, ids), 'anneau')
    perso = a['style']['sliceStyles']['p2']['color']
    assert perso != '#1BAF7A' and a['style']['sliceStyles']['p1']['color'] == '#2A78D6'
    # actualisation DataLoader réelle de la part p2 (même série relue) : couleur gardée par sliceKey, valeur relue
    ouvrir_donnees(page, 'anneau')
    remplacer(page, 1)
    choisir(page, 'ZZAQ XX', AQ)
    valider(page)
    a1 = graphe_de(enregistrer(page, ids), 'anneau')
    assert a1['style']['sliceStyles']['p2']['color'] == perso and [s['sliceKey'] for s in a1['content']['slices']] == ['p1', 'p2', 'p3']
    assert a1['content']['slices'][1]['value'] != 30 and a1['content']['slices'][1]['bindingId'] == 'bs-p2'
    # tri croissant (ordre affiché modifié) puis nouvelles valeurs : la couleur reste sur la part p2
    ajouter(page, ids, "const a = p.slides.flatMap(s => s.elements).find(e => e.elementId === 'anneau'); a.style.pie.sort = 'asc'; a.content.slices[1].value = 70;")
    rendu = noeud(page, 'anneau').locator('[data-chart-part="slice"]').evaluate_all("ps => ps.map(p => [p.getAttribute('data-chart-key'), p.getAttribute('fill')])")
    assert [k for k, _ in rendu] == ['p3', 'p1', 'p2'] and dict(rendu)['p2'].upper() == perso.upper() and dict(rendu)['p1'] == '#2A78D6'
    a2 = graphe_de(projet_serveur(page, ids), 'anneau')
    assert a2['style']['sliceStyles']['p2']['color'] == perso and [s['sliceKey'] for s in a2['content']['slices']] == ['p1', 'p2', 'p3']
