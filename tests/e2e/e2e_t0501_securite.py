"""T05.01 — sécurité : couleurs d'un élément collé depuis le presse-papiers (fixture synthétique).

Une page web malveillante peut déposer dans le presse-papiers un faux élément Deck Maker dont les « couleurs » sont des
valeurs CSS chargeant une adresse externe (url(), image-set()…). Le test colle de tels éléments et vérifie qu'aucune
requête ne part vers l'adresse « espion », que les valeurs dangereuses sont neutralisées dans le modèle enregistré, et
que les couleurs légitimes (#RRGGBB, minuscules comprises, null) sont conservées.

Usage : python e2e_t0501_securite.py <dossier data du serveur> <dossier data intact>
"""
import base64
import copy
import json
import shutil
import sys
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import TimeoutError as DelaiDepasse, sync_playwright

from comparaisons_poc2 import paragraphes_depuis_texte

BASE = 'http://127.0.0.1:7031'
ESPION = 'http://127.0.0.1:7999/espion/'      # adresse surveillée : aucune requête ne doit l'atteindre
PID = 'prj-c77e3924454c'
DATA, INTACT = Path(sys.argv[1]), Path(sys.argv[2])
shutil.copy(INTACT / 'projets' / f'{PID}.json', DATA / 'projets' / f'{PID}.json')
projet0 = json.loads((INTACT / 'projets' / f'{PID}.json').read_text(encoding='utf-8'))
tous = [e for s in projet0['slides'] for e in s['elements']]
par_id = {e['elementId']: e for e in tous}

forme = copy.deepcopy(next(e for e in tous if e['kind'] == 'shape' and e['content'].get('shapeType') != 'line'))
forme['style'].update(fill='url(' + ESPION + 'forme-remplissage.png)', stroke='red url(' + ESPION + 'forme-contour.png)', strokeWidthPt=2)
forme2 = copy.deepcopy(forme)
forme2['style'].update(fill='-webkit-image-set(url(' + ESPION + 'webkit-image-set.png) 1x)', stroke='#24528F')
texte = copy.deepcopy(next(e for e in tous if e['kind'] == 'text' and e['content']['text'].strip()))
texte['style'].update(background='URL("' + ESPION + 'texte-fond.png")', color='red;background-image:url(' + ESPION + 'injection.png)')
tableau = copy.deepcopy(par_id['el-21151e6d7e7f'])
tableau['style'].update(headerBackground='image-set("' + ESPION + 'image-set.png" 1x)', borderColor='var(--x, url(' + ESPION + 'var.png))',
                        bodyColor='#12345G', headerColor='#ffffff')
graphe = copy.deepcopy(par_id['el-b446c2af05b7'])
graphe['style']['background'] = 'url(' + ESPION + 'graphe-fond.png)'
graphe['style']['seriesStyles']['s1']['color'] = 'url(' + ESPION + 'serie.svg#p)'
graphe['style']['seriesStyles']['s2']['color'] = '#0f2340'
PIEGES = [forme, forme2, texte, tableau, graphe]
DANGEREUX = {(0, 'fill'), (0, 'stroke'), (1, 'fill'), (2, 'background'), (2, 'color'),
             (3, 'headerBackground'), (3, 'borderColor'), (3, 'bodyColor'), (4, 'background'), (4, 's1.color')}
resultats = []


def verifier(nom, condition, detail=''):
    resultats.append((nom, bool(condition)))
    print(('PASS ' if condition else 'FAIL ') + nom + (f'  [{detail}]' if detail else ''), flush=True)


def lire_projet():
    with urlopen(f'{BASE}/api/projets/{PID}') as r:
        return json.load(r)


def attendre_enregistre(page):
    """État réel « Enregistré » plutôt qu'un délai fixe (l'enregistrement poc-2 de ce projet dépasse parfois 1,5 s)."""
    try:
        page.wait_for_function("() => document.querySelector('[data-ref=saveText]').textContent.startsWith('Enregistré')", timeout=15000)
    except DelaiDepasse:
        pass   # les vérifications sur le JSON relu échouent alors


def valeur(st, cle):
    return st['seriesStyles'][cle.split('.')[0]]['color'] if '.' in cle else st[cle]


with sync_playwright() as p:
    nav = p.chromium.launch(channel='msedge', headless=True)
    ctx = nav.new_context(viewport={'width': 1600, 'height': 1000})
    ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Agent 1 (test)'))")
    espionnees = []
    ctx.route('http://127.0.0.1:7999/**', lambda route: (espionnees.append(route.request.url), route.fulfill(status=204)))
    page = ctx.new_page()
    erreurs = []
    page.on('pageerror', lambda e: erreurs.append(str(e)))
    page.goto(f'{BASE}/projets/{PID}')
    page.wait_for_selector('.dm-workspace-slide .dm-workspace-el')
    page.locator('[data-ref=thumbList] .dm-workspace-thumb').nth(2).click()
    page.wait_for_timeout(200)

    colles, messages = [], []
    for el in PIEGES:
        charge = base64.b64encode(json.dumps({'deckmaker': 1, 'schemaVersion': 'poc-1', 'element': el}, ensure_ascii=False).encode()).decode()
        page.focus('[data-ref=slide]')
        page.evaluate("""h => { const dt = new DataTransfer(); dt.setData('text/html', h); dt.setData('text/plain', 'x');
          document.activeElement.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true})); }""",
                      f'<div data-deckmaker-element="{charge}">x</div>')
        page.wait_for_timeout(250)
        s = page.evaluate("() => ({sel: (document.querySelector('.dm-workspace-el--selected') || {getAttribute: () => null}).getAttribute('data-dm-element-id'), "
                          "toasts: [...document.querySelectorAll('.dm-workspace-toast')].map(t => t.textContent)})")
        colles.append(s['sel'])
        messages.append(s['toasts'][-1] if s['toasts'] else '')
    page.wait_for_timeout(1500)   # rendu du canevas et des miniatures, chargements éventuels

    verifier('S1 les 5 éléments piégés sont collés', len(set(c for c in colles if c)) == 5, colles)
    verifier('S2 AUCUNE requête vers l\'adresse espion (canevas + miniatures)', not espionnees, sorted(set(espionnees))[:6])
    dom = page.evaluate("""() => [...document.querySelectorAll('[data-ref=slide] *, [data-ref=thumbList] *')]
        .map(n => (n.getAttribute('style') || '') + ' ' + (n.getAttribute('fill') || '') + ' ' + (n.getAttribute('stroke') || ''))
        .filter(t => /url\\(|image-set|espion/i.test(t)).length""")
    verifier('S3 aucune valeur url() / image-set / espion dans le DOM rendu', dom == 0, dom)
    verifier('S4 l\'utilisateur est prévenu des couleurs neutralisées', all('couleur' in m for m in messages), messages)

    page.keyboard.press('Control+s')
    attendre_enregistre(page)
    enr = lire_projet()
    elts = {e['elementId']: e for s_ in enr['slides'] for e in s_['elements']}
    sauves = [elts.get(c) for c in colles]
    texte_json = json.dumps([x for x in sauves if x], ensure_ascii=False)
    verifier('S5 JSON enregistré : aucune trace de url( / image-set / espion', not any(t in texte_json.lower() for t in ('url(', 'image-set', 'espion')))
    neutres = [(i, k) for i, k in DANGEREUX if sauves[i] and valeur(sauves[i]['style'], k) is not None]
    verifier('S6 chaque valeur dangereuse remplacée par null (valeur par défaut du rendu)', not neutres, neutres)
    legit = sauves[3] and sauves[4] and sauves[1] and sauves[3]['style']['headerColor'] == '#ffffff' and \
        sauves[4]['style']['seriesStyles']['s2']['color'] == '#0f2340' and sauves[1]['style']['stroke'] == '#24528F'
    verifier('S7 couleurs légitimes conservées (#RRGGBB, minuscules comprises)', legit)
    reste = []
    for i, (el, sv) in enumerate(zip(PIEGES, sauves)):
        a, b = copy.deepcopy(el), copy.deepcopy(sv)
        if a['kind'] == 'text':   # poc-2 : collage d'un élément poc-1 = migration défensive (contrat § 10) ; paragraphes ATTENDUS
            a['content']['paragraphs'] = paragraphes_depuis_texte(a['content']['text'])
        for x in (a, b):
            x.pop('elementId'); x['bindings'] = [{k: v for k, v in bd.items() if k != 'bindingId'} for bd in x['bindings']]
            for j, k in DANGEREUX:
                if j == i:
                    if '.' in k: x['style']['seriesStyles'][k.split('.')[0]]['color'] = None
                    else: x['style'][k] = None
            x['layout'] = None; x['locked'] = None
            for se in x['content'].get('series', []): se['bindingId'] = None
            for r in x['content'].get('rows', []):
                for c in r['cells'].values(): c['bindingId'] = None
        if a != b: reste.append(i)
    verifier('S8 tout le reste de l\'élément collé est intact', not reste, reste)

    # S9 — un élément légitime copié puis collé garde toutes ses couleurs
    page.focus('.dm-workspace-slide [data-dm-element-id="' + colles[4] + '"]')
    page.keyboard.press('Control+c')
    page.keyboard.press('Control+v')
    page.wait_for_timeout(300)
    page.keyboard.press('Control+s')
    attendre_enregistre(page)
    enr = lire_projet()
    sel = page.evaluate("() => document.querySelector('.dm-workspace-el--selected').getAttribute('data-dm-element-id')")
    copie = next(e for s_ in enr['slides'] for e in s_['elements'] if e['elementId'] == sel)
    orig = next(e for s_ in enr['slides'] for e in s_['elements'] if e['elementId'] == colles[4])
    verifier('S9 élément légitime recopié : styles et couleurs identiques', copie['style'] == orig['style'])

    # S10 — rechargement : toujours aucune requête
    espionnees.clear()
    page.goto(f'{BASE}/projets/{PID}')
    page.wait_for_selector('.dm-workspace-slide .dm-workspace-el')
    page.locator('[data-ref=thumbList] .dm-workspace-thumb').nth(2).click()
    page.wait_for_timeout(1500)
    verifier('S10 après rechargement : aucune requête vers l\'adresse espion', not espionnees, espionnees[:3])
    verifier('S11 aucune erreur JavaScript', not [x for x in erreurs if '502' not in x], erreurs[:3])
    nav.close()

echec = [n for n, ok in resultats if not ok]
print(f'\n{len(resultats) - len(echec)}/{len(resultats)} vérifications réussies')
sys.exit(1 if echec else 0)
