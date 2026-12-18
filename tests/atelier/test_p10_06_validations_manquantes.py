"""P10-06 contre-audit — validations manquantes du Batch 3 : création depuis la galerie, DataLoader (faux DataLoader à la
frontière HTTP), graphiques regroupés, duplication, commandes réelles du ruban. Données synthétiques."""
from playwright.sync_api import expect

from test_p10_06_correctifs_d1_d3 import JS_STYLE
from test_panneau_donnees import trame  # noqa: F401
from test_personnalisation import enregistrer, noeud
from test_task07_avance import relier
from test_task26_personnaliser import atelier  # noqa: F401

RUBAN = '.dm-workspace-ribbon'
TEXTE = "e.style.title = 'Titre perso'; e.style.showTitle = true; e.style.titleStyle = { color: '#AA0000', italic: true };" \
        " e.style.description = { show: true, text: 'Desc perso', position: 'bottom', style: { fontSizePt: 9, bold: true } };"


def serveur(page, pid):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)


def el_serveur(page, pid, eid):
    return next(e for s in serveur(page, pid)['slides'] for e in s['elements'] if e['elementId'] == eid)


def personnaliser(page, eid):
    page.evaluate("""async ([id, eid, js]) => {
      const p = await (await fetch('api/projets/' + id)).json();
      const e = p.slides.flatMap(s => s.elements).find(x => x.elementId === eid);
      new Function('e', js)(e);
      const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
      if (!r.ok) throw Error(await r.text()); }""", [page.url.rstrip('/').split('/')[-1], eid, TEXTE])
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] svg")


def test_galerie_description_par_defaut_et_anciens_graphiques_intacts(atelier):  # noqa: F811
    page, ids = atelier
    pid = ids['projet']
    avant = {k: el_serveur(page, pid, ids[k]) for k in ('libre', 'lie', 'tableau')}
    for nom in ('Secteurs — Camembert', 'Nuage X / Y'):
        page.get_by_role('tab', name='Insertion').click()
        page.locator(RUBAN).get_by_role('button', name='Graphique').click()
        page.get_by_role('dialog', name='Insérer un graphique').get_by_role('button', name=nom, exact=True).click()
        page.keyboard.press('Escape')
    enregistrer(page)
    elements = serveur(page, pid)['slides'][0]['elements']
    nouveaux = [e for e in elements if e['kind'] == 'chart' and e['elementId'] not in (ids['libre'], ids['lie'])]
    assert len(nouveaux) == 2
    for e in nouveaux:
        assert e['style']['description'] == {'show': True, 'text': 'Description du graphique'} and e['style']['title'] == 'Nouveau graphique'
        assert page.locator(f"[data-dm-element-id='{e['elementId']}'] [data-chart-part='description']").count() == 1
        assert e['style']['title'] != e['style']['description']['text']                                    # titre indépendant
    for k in ('libre', 'lie', 'tableau'):                                                                  # anciens objets : aucune mutation
        assert el_serveur(page, pid, ids[k]) == avant[k], k
        assert 'description' not in (avant[k].get('style') or {}) or k == 'tableau'


def test_dataloader_liaison_et_actualisation_conservent_textes_et_styles(atelier):  # noqa: F811
    page, ids = atelier
    pid, eid = ids['projet'], ids['lie']
    personnaliser(page, eid)
    avant = el_serveur(page, pid, eid)
    relier(page, eid, 0, 'ZZAP XX')                                                                         # réponses synthétiques du faux DataLoader
    enregistrer(page)
    apres = el_serveur(page, pid, eid)
    liees = [b for b in apres['bindings'] if b['seriesId']]
    assert len(liees) == 1                                                                                  # liaison DataLoader posée
    for cle in ('title', 'showTitle', 'titleStyle', 'description', 'layout', 'seriesStyles', 'legendPosition'):
        assert apres['style'].get(cle) == avant['style'].get(cle), cle
    assert apres['elementId'] == avant['elementId'] and apres['layout'] == avant['layout']
    assert [s['seriesKey'] for s in apres['content']['series']] == [s['seriesKey'] for s in avant['content']['series']]
    page.reload()                                                                                           # F5 : la liaison est ré-appliquée
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] svg")
    f5 = el_serveur(page, pid, eid)
    assert f5['style']['description'] == avant['style']['description'] and f5['style']['titleStyle'] == avant['style']['titleStyle']
    assert [b['seriesId'] for b in f5['bindings']] == [b['seriesId'] for b in apres['bindings']]


def test_groupe_copie_et_duplication_independantes(atelier):  # noqa: F811
    page, ids = atelier
    pid, eid = ids['projet'], ids['libre']
    personnaliser(page, eid)
    # groupe : libre + lie ; déplacement du groupe, redimensionnement du graphique seul impossible → la description suit
    noeud(page, eid).click()
    noeud(page, ids['lie']).click(modifiers=['Shift'])
    page.keyboard.press('Control+g')
    avant = el_serveur(page, pid, eid)
    page.keyboard.press('ArrowRight')
    page.keyboard.press('ArrowRight')
    enregistrer(page)
    g = el_serveur(page, pid, eid)
    assert g['style']['description'] == avant['style']['description'] and g['style']['titleStyle'] == avant['style']['titleStyle']
    assert page.locator(f"[data-dm-element-id='{eid}'] [data-chart-part='description']").count() == 1
    # duplication (Ctrl+D ; il n'existe pas de duplication par glisser dans l'application) : copie indépendante
    page.keyboard.press('Escape')
    page.goto(page.url)
    page.wait_for_selector(f"[data-dm-element-id='{ids['lie']}'] svg")
    noeud(page, ids['lie']).click()
    page.keyboard.press('Control+d')
    enregistrer(page)
    graphes = [e for e in serveur(page, pid)['slides'][0]['elements'] if e['kind'] == 'chart']
    assert len(graphes) == 3
    copie = next(e for e in graphes if e['elementId'] not in (ids['libre'], ids['lie']))
    assert copie['style'].get('description') is None or copie['style']['description'] == el_serveur(page, pid, ids['lie'])['style'].get('description')
    assert copie['elementId'] != ids['lie']
    copie_id = copie['elementId']
    page.evaluate("""async ([id, cid]) => {
      const p = await (await fetch('api/projets/' + id)).json();
      const e = p.slides.flatMap(s => s.elements).find(x => x.elementId === cid);
      e.style.description = { show: true, text: 'Copie modifiée' };
      const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
      if (!r.ok) throw Error(await r.text()); }""", [pid, copie_id])
    assert el_serveur(page, pid, ids['lie'])['style'].get('description') != {'show': True, 'text': 'Copie modifiée'}   # l'original n'est pas touché
    assert el_serveur(page, pid, eid)['style']['description']['text'] == 'Desc perso'


def test_ruban_police_taille_couleur_surlignage_alignement_et_on_off(atelier):  # noqa: F811
    page, ids = atelier
    pid, eid = ids['projet'], ids['libre']
    personnaliser(page, eid)
    cible = f"[data-dm-element-id='{eid}']"
    desc = f"{cible} [data-chart-part='description']"
    noeud(page, eid).click(position={'x': 40, 'y': 150})
    page.locator(desc).click()
    page.get_by_role('tab', name='Accueil', exact=True).click()
    # police (liste déroulante du ruban), taille (champ), alignement, couleur, surlignage
    police = page.locator(f"{RUBAN} select:has(option[value='Arial'])").first
    police.select_option('Arial')
    taille = page.locator(RUBAN).get_by_label('Taille de police (saisie)', exact=True).first
    taille.fill('16')
    taille.press('Enter')
    page.locator(RUBAN).get_by_role('button', name='Centrer', exact=True).click()
    page.locator(f"{RUBAN} [aria-label='Couleur du texte'] .dm-workspace-color__main").first.click()
    page.locator(f"{RUBAN} [aria-label='Surlignage'] .dm-workspace-color__main").first.click()
    enregistrer(page)
    d = el_serveur(page, pid, eid)['style']['description']
    assert d['style']['fontFamily'] == 'Arial' and d['style']['fontSizePt'] == 16 and d['style']['align'] == 'center', d
    assert d['style'].get('color') and d['style'].get('highlightColor'), d
    assert d['text'] == 'Desc perso' and d['position'] == 'bottom' and d['style']['bold'] is True      # le reste est conservé
    css = page.evaluate(JS_STYLE, [f"{desc} text", ['fill', 'font-size', 'font-family', 'font-weight']])
    assert css['font-size'] == '16px' and 'Arial' in css['font-family'] and css['font-weight'] == '700'
    assert page.locator(f"{desc} rect[fill='{d['style']['highlightColor']}']").count() >= 1             # surlignage visible
    # le titre n'est pas touché
    assert el_serveur(page, pid, eid)['style']['titleStyle'] == {'color': '#AA0000', 'italic': True}
    # ON / OFF puis ré-affichage : texte et mise en forme conservés ; titre idem
    noeud(page, eid).click(position={'x': 40, 'y': 150})
    page.get_by_role('tab', name='Format', exact=True).click()
    for nom, cle in (('Description', 'description'), ('Titre', 'titre')):
        page.locator(RUBAN).get_by_role('button', name=nom, exact=True).click()
        enregistrer(page)
        st = el_serveur(page, pid, eid)['style']
        assert (st['description']['show'] is False) if cle == 'description' else (st['showTitle'] is False)
        assert page.locator(f"{cible} [data-chart-part='{'description' if cle == 'description' else 'title'}']").count() == 0
        page.locator(RUBAN).get_by_role('button', name=nom, exact=True).click()
        enregistrer(page)
    st = el_serveur(page, pid, eid)['style']
    assert st['description']['text'] == 'Desc perso' and st['description']['style'] == d['style'] and st['titleStyle'] == {'color': '#AA0000', 'italic': True}
    assert st['title'] == 'Titre perso' and st['showTitle'] is True and st['description']['show'] is True
    # Undo / Redo
    page.keyboard.press('Control+z')
    page.keyboard.press('Control+y')
    expect(page.locator(f"{cible} [data-chart-part='description']")).to_have_count(1)
