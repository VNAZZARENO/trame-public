"""T05.01 — presse-papiers, testé dans Edge sans interface sur le vrai serveur Trame (presse-papiers du navigateur).

Usage : python e2e_t0501.py <dossier data du serveur> <dossier data intact>
Projet « 6 - MODELE FUND_H » remis à l'état d'origine ; fixtures (copie de travail uniquement) : une cellule du tableau de
la slide 34 et la série s2 du graphique el-70c647362e02 reliées à une série fictive.
L'échange réel avec le presse-papiers Windows est testé à part (e2e_t0501_windows.py, navigateur avec fenêtre).
"""
import base64
import copy
import json
import sys
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:7031'
PID = 'prj-c77e3924454c'
DATA, INTACT = Path(sys.argv[1]), Path(sys.argv[2])
SERIE = {'seriesId': 'TEST|FICTIF|PX_LAST', 'universeId': 'TEST'}
fixture = json.loads((INTACT / 'projets' / f'{PID}.json').read_text(encoding='utf-8'))
par_id = {e['elementId']: (i, e) for i, s in enumerate(fixture['slides']) for e in s['elements']}
TB = par_id['el-21151e6d7e7f'][1]
TB['bindings'][0].update(SERIE)
lien_tb = TB['bindings'][0]['bindingId']
CH = par_id['el-70c647362e02'][1]
lien_ch = next(s['bindingId'] for s in CH['content']['series'] if s['seriesKey'] == 's2')
next(b for b in CH['bindings'] if b['bindingId'] == lien_ch).update(SERIE)
(DATA / 'projets' / f'{PID}.json').write_text(json.dumps(fixture, ensure_ascii=False), encoding='utf-8')
TA, C1 = 'el-2113c3cd8a10', 'el-b446c2af05b7'
resultats = []


def verifier(nom, condition, detail=''):
    resultats.append((nom, bool(condition)))
    print(('PASS ' if condition else 'FAIL ') + nom + (f'  [{detail}]' if detail else ''), flush=True)


def lire_projet():
    with urlopen(f'{BASE}/api/projets/{PID}') as r:
        return json.load(r)


def element(projet, eid):
    return next((e for s in projet['slides'] for e in s['elements'] if e['elementId'] == eid), None)


def slide_de(projet, i):
    return projet['slides'][i]['elements']


PNG = base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAQAAAAECAIAAAAmkwkpAAAAEklEQVR4nGP4z8CAB+GTG8HSALfKY52fTcuYAAAAAElFTkSuQmCC')

with sync_playwright() as p:
    nav = p.chromium.launch(channel='msedge', headless=True)
    ctx = nav.new_context(viewport={'width': 1600, 'height': 1000})
    ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Agent 1 (test)'))")
    page = ctx.new_page()
    autre = ctx.new_page()                 # « autre application » : une page avec une zone de texte
    autre.set_content('<textarea id=t style="width:400px;height:200px"></textarea>')
    erreurs = []
    page.on('pageerror', lambda e: erreurs.append(str(e)))
    page.on('console', lambda m: m.type == 'error' and erreurs.append(m.text))
    page.goto(f'{BASE}/projets/{PID}')
    page.wait_for_selector('.dm-workspace-slide .dm-workspace-el')
    page.bring_to_front()

    def etat():
        return page.evaluate("() => ({n: document.querySelectorAll('.dm-workspace-slide .dm-workspace-el').length, "
                             "sel: (document.querySelector('.dm-workspace-el--selected') || {getAttribute: () => null}).getAttribute('data-dm-element-id'), "
                             "etat: document.querySelector('[data-ref=saveText]').textContent, "
                             "toasts: [...document.querySelectorAll('.dm-workspace-toast')].map(t => t.textContent)})")

    def aller(i):
        page.locator('[data-ref=thumbList] .dm-workspace-thumb').nth(i).click()
        page.wait_for_timeout(200)

    def choisir(eid):
        page.focus(f'.dm-workspace-slide [data-dm-element-id="{eid}"]')

    def copier_ailleurs(texte):
        """Texte copié depuis une autre page (comme depuis Excel / Word) : vraie copie par Ctrl+C."""
        autre.bring_to_front()
        autre.fill('#t', texte)
        autre.focus('#t')
        autre.keyboard.press('Control+a')
        autre.keyboard.press('Control+c')
        page.bring_to_front()

    def enregistrer():
        page.keyboard.press('Control+s')
        page.wait_for_timeout(1500)
        return lire_projet()

    # --- X1 Ctrl+C / Ctrl+V d'un élément (texte) -------------------------------------------------------------
    aller(0)
    texte = next(e for e in slide_de(fixture, 0) if e['kind'] == 'text' and not e['locked'] and e['content']['text'].strip())
    choisir(texte['elementId'])
    n0 = etat()['n']
    page.keyboard.press('Control+c')
    page.wait_for_timeout(150)
    verifier('X1 Ctrl+C : copié dans le presse-papiers (système)', any('presse-papiers Windows' in t for t in etat()['toasts']), etat()['toasts'][-1:])
    page.keyboard.press('Control+v')
    page.wait_for_timeout(250)
    s = etat()
    verifier('X1 Ctrl+V : élément collé (nouvel identifiant), sélectionné', s['n'] == n0 + 1 and s['sel'] not in (None, texte['elementId']), s['sel'])
    colle1 = s['sel']
    page.keyboard.press('Control+z')
    page.wait_for_timeout(150)
    verifier('X1 Ctrl+Z annule le collage en une fois', etat()['n'] == n0)

    # --- X2 Ctrl+X : couper = copie + suppression annulable en une fois ; puis Ctrl+V -----------------------
    choisir(texte['elementId'])
    page.keyboard.press('Control+x')
    page.wait_for_timeout(250)
    s = etat()
    verifier('X2 Ctrl+X : élément retiré, message « coupé »', s['n'] == n0 - 1 and any('coupé' in t for t in s['toasts']), s['toasts'][-1:])
    page.keyboard.press('Control+z')
    page.wait_for_timeout(150)
    verifier('X2 Ctrl+Z restaure l\'élément coupé (même identifiant)', etat()['n'] == n0 and page.locator(f'[data-dm-element-id="{texte["elementId"]}"]').count() == 1)
    page.keyboard.press('Control+y')
    page.wait_for_timeout(150)
    page.keyboard.press('Control+v')
    page.wait_for_timeout(250)
    verifier('X2 puis Ctrl+V : l\'élément coupé est collé', etat()['n'] == n0)

    # --- X3 Ctrl+D inchangé ; X4 collage sur une autre slide -------------------------------------------------
    page.keyboard.press('Control+z')    # annule le collage
    page.keyboard.press('Control+z')    # annule la coupe
    page.wait_for_timeout(150)
    choisir(texte['elementId'])
    page.keyboard.press('Control+d')
    page.wait_for_timeout(200)
    verifier('X3 Ctrl+D duplique toujours', etat()['n'] == n0 + 1)
    page.keyboard.press('Control+z')
    choisir(texte['elementId'])
    page.keyboard.press('Control+c')
    aller(1)
    n1 = etat()['n']
    page.keyboard.press('Control+v')
    page.wait_for_timeout(250)
    verifier('X4 collage sur une autre slide', etat()['n'] == n1 + 1)
    page.keyboard.press('Control+z')

    # --- X5 texte venu d'une autre application → nouvelle zone de texte -------------------------------------
    copier_ailleurs('Ligne collée 1\nLigne collée 2')
    aller(1)
    page.keyboard.press('Control+v')
    page.wait_for_timeout(250)
    s = etat()
    t5 = page.evaluate("id => document.querySelector(`[data-dm-element-id='${id}'] .dm-workspace-text__inner`).innerText", s['sel']) if s['sel'] else None
    verifier('X5 texte d\'une autre application : nouvelle zone de texte', s['n'] == n1 + 1 and t5 == 'Ligne collée 1\nLigne collée 2', repr(t5))
    ID_TEXTE_COLLE = s['sel']

    # --- X6 Ctrl+Maj+V : texte seul d'un tableau copié ; X7 options de collage ------------------------------
    i_ta = par_id[TA][0]
    aller(i_ta)
    choisir(TA)
    page.keyboard.press('Control+c')
    n2 = etat()['n']
    page.keyboard.press('Control+Shift+v')
    page.wait_for_timeout(250)
    s = etat()
    t6 = page.evaluate("id => document.querySelector(`[data-dm-element-id='${id}'] .dm-workspace-text__inner`).innerText", s['sel']) if s['sel'] else ''
    verifier('X6 Ctrl+Maj+V : texte seul (zone de texte, colonnes séparées par tabulation)', s['n'] == n2 + 1 and t6.split('\n')[0].count('\t') == 6, repr(t6[:60]))
    page.keyboard.press('Control+z')
    page.wait_for_timeout(150)
    choisir(TA)
    page.keyboard.press('Control+c')
    page.keyboard.press('Control+v')
    page.wait_for_timeout(250)
    page.locator('.dm-workspace-toast button', has_text='Options de collage').last.click()
    page.locator('.dm-workspace-menu__item', has_text='Texte seul').click()
    page.wait_for_timeout(250)
    s = etat()
    kinds = page.evaluate("() => [...document.querySelectorAll('.dm-workspace-slide .dm-workspace-el')].map(n => n.className.match(/--(\\w+)/)[1])")
    verifier('X7 options de collage : le tableau collé est remplacé par du texte (pas d\'ajout en double)', s['n'] == n2 + 1 and kinds.count('table') == 1, (s['n'], n2))
    page.keyboard.press('Control+z')
    page.wait_for_timeout(150)
    verifier('X7 un seul Ctrl+Z revient à l\'état d\'avant le collage', etat()['n'] == n2)

    # --- X8 image (presse-papiers du navigateur, format image/png) ------------------------------------------
    ctx.grant_permissions(['clipboard-read', 'clipboard-write'], origin=BASE)
    page.evaluate("""() => new Promise((ok, ko) => { const c = document.createElement('canvas'); c.width = 40; c.height = 20;
      const g = c.getContext('2d'); g.fillStyle = '#24528F'; g.fillRect(0, 0, 40, 20);
      c.toBlob(b => navigator.clipboard.write([new ClipboardItem({'image/png': b})]).then(ok, ko), 'image/png'); })""")
    aller(1)
    n3 = etat()['n']
    page.focus('.dm-workspace-slide')
    page.keyboard.press('Control+v')
    page.wait_for_timeout(800)
    s = etat()
    verifier('X8 image du presse-papiers : élément image collé', s['n'] == n3 + 1 and page.locator(f'[data-dm-element-id="{s["sel"]}"] img').count() == 1, s['toasts'][-1:])
    ID_IMAGE = s['sel']

    # --- X9 bloc Excel collé dans un tableau (cellule en édition) -------------------------------------------
    aller(i_ta)
    copier_ailleurs('11\tTEXTE A\n22,5\tTEXTE B')
    page.locator(f'.dm-workspace-slide [data-dm-element-id="{TA}"] td[data-dm-row="r2"][data-dm-col="c3"]').dblclick()
    page.keyboard.press('Control+v')
    page.wait_for_timeout(300)
    verifier('X9 bloc 2×2 collé dans le tableau', any('4 cellule(s) collée(s)' in t for t in etat()['toasts']), etat()['toasts'][-1:])
    copier_ailleurs('abc\t9')
    page.locator(f'.dm-workspace-slide [data-dm-element-id="{TA}"] td[data-dm-row="r4"][data-dm-col="c3"]').dblclick()
    page.keyboard.press('Control+v')
    page.wait_for_timeout(300)
    verifier('X9 texte dans une colonne numérique : refusé et compté', any('1 refusée(s)' in t for t in etat()['toasts']), etat()['toasts'][-1:])
    # cellule reliée protégée
    aller(par_id[TB['elementId']][0])
    b_row, b_col = next((r['rowKey'], k) for r in TB['content']['rows'] for k, c in r['cells'].items() if c['bindingId'] == lien_tb)
    cols = [c['columnKey'] for c in TB['content']['columns']]
    gauche = cols[cols.index(b_col) - 1]
    copier_ailleurs('Libellé collé\t999')
    page.locator(f'.dm-workspace-slide [data-dm-element-id="{TB["elementId"]}"] td[data-dm-row="{b_row}"][data-dm-col="{gauche}"]').dblclick()
    page.keyboard.press('Control+v')
    page.wait_for_timeout(300)
    verifier('X9 cellule reliée : protégée lors du collage', any('reliée(s) à une donnée, protégée(s)' in t for t in etat()['toasts']), etat()['toasts'][-1:])

    # X9c — une colonne copiée d'Excel (lignes sans tabulation, HTML <table>) se répartit aussi sur les cellules
    aller(i_ta)
    page.locator(f'.dm-workspace-slide [data-dm-element-id="{TA}"] td[data-dm-row="r6"][data-dm-col="c3"]').dblclick()
    page.evaluate(r"""() => { const dt = new DataTransfer(); dt.setData('text/plain', '5\r\n6\r\n');
      dt.setData('text/html', '<table><tr><td>5</td></tr><tr><td>6</td></tr></table>');
      document.activeElement.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true})); }""")
    page.wait_for_timeout(300)
    verifier('X9c colonne Excel (HTML <table>, sans tabulation) : 2 cellules', any('2 cellule(s) collée(s)' in t for t in etat()['toasts']), etat()['toasts'][-1:])

    # --- X10 bloc Excel collé dans la feuille de données d'un graphique -------------------------------------
    aller(par_id[C1][0])
    choisir(C1)
    page.keyboard.press('F2')
    page.wait_for_selector('.dm-workspace-dialog--sheet')
    copier_ailleurs('1,5\t2,5\n3,5\t4,5')
    page.bring_to_front()
    page.locator('.dm-workspace-sheet__table [data-r="0"][data-c="0"]').click()
    page.keyboard.press('Control+v')
    page.wait_for_timeout(300)
    statut = page.locator('.dm-workspace-sheet__status').text_content()
    verifier('X10 feuille : bloc 2×2 collé dans le brouillon', '4 case(s) collée(s)' in statut, statut)
    page.locator('.dm-workspace-dialog--sheet button', has_text='Appliquer').click()
    page.wait_for_selector('.dm-workspace-dialog--sheet', state='detached')
    aller(par_id[CH['elementId']][0])
    choisir(CH['elementId'])
    page.keyboard.press('F2')
    page.wait_for_selector('.dm-workspace-dialog--sheet')
    copier_ailleurs('7\t8')
    page.bring_to_front()
    page.locator('.dm-workspace-sheet__table [data-r="0"][data-c="0"]').click()
    page.keyboard.press('Control+v')
    page.wait_for_timeout(300)
    statut = page.locator('.dm-workspace-sheet__status').text_content()
    verifier('X10 feuille : série reliée protégée lors du collage', '1 case(s) collée(s)' in statut and '1 protégée(s)' in statut, statut)
    page.locator('.dm-workspace-dialog--sheet button', has_text='Appliquer').click()
    page.wait_for_selector('.dm-workspace-dialog--sheet', state='detached')

    # --- X11 ruban et menu : Copier, Couper, Coller -----------------------------------------------------------
    aller(0)
    choisir(texte['elementId'])
    n4 = etat()['n']
    page.locator('[data-ref=ribbonBody] button', has_text='Copier').click()
    page.locator('[data-ref=ribbonBody] button', has_text='Coller').first.click()
    page.wait_for_timeout(400)
    verifier('X11 ruban : Copier puis Coller', etat()['n'] == n4 + 1, etat()['toasts'][-1:])
    page.keyboard.press('Control+z')
    page.wait_for_timeout(150)
    node = page.locator(f'.dm-workspace-slide [data-dm-element-id="{texte["elementId"]}"]')
    node.click(button='right', force=True)
    page.locator('.dm-workspace-menu__item', has_text='Couper').click()
    page.wait_for_timeout(250)
    verifier('X11 menu clic droit : Couper', etat()['n'] == n4 - 1)
    vide = page.evaluate("""() => { const r = document.querySelector('[data-ref=slide]').getBoundingClientRect();
      for (let y = r.top + 10; y < r.bottom - 10; y += 15) for (let x = r.left + 10; x < r.right - 10; x += 15) {
        const n = document.elementFromPoint(x, y);
        if (n && n.closest('[data-ref=slide]') && !n.closest('.dm-workspace-el')) return [x, y]; }
      return null; }""")
    page.mouse.click(vide[0], vide[1], button='right')   # zone vide de la slide : menu de la slide
    page.locator('.dm-workspace-menu__item', has_text='Coller').click()
    page.wait_for_timeout(400)
    verifier('X11 menu de la slide : Coller', etat()['n'] == n4)

    # --- X12 copie native préservée : texte sélectionné pendant l'édition d'une zone ------------------------
    autre_elt = next(e for e in slide_de(fixture, 0) if e['kind'] == 'text' and not e['locked'] and e['content']['text'].strip() and e['elementId'] != texte['elementId'])
    choisir(autre_elt['elementId'])
    page.keyboard.press('F2')
    page.keyboard.press('Control+c')
    page.keyboard.press('Escape')
    autre.bring_to_front()
    autre.fill('#t', '')
    autre.focus('#t')
    autre.keyboard.press('Control+v')
    page.bring_to_front()
    colle = autre.input_value('#t')
    verifier('X12 en édition de texte, Ctrl+C copie le texte (copie native, pas l\'élément)', colle.replace('\r', '') == autre_elt['content']['text'].replace('\r', ''), repr(colle[:40]))

    # --- X13 contenu étranger : image externe écartée, autre version refusée ---------------------------------
    def coller_charge(charge):
        b64 = base64.b64encode(json.dumps(charge, ensure_ascii=False).encode()).decode()
        page.evaluate("""h => { const dt = new DataTransfer(); dt.setData('text/html', h); dt.setData('text/plain', 'x');
          document.activeElement.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true})); }""",
                      f'<div data-deckmaker-element="{b64}">x</div>')
        page.wait_for_timeout(250)
    img = copy.deepcopy(next(e for s_ in fixture['slides'] for e in s_['elements'] if e['kind'] == 'image'))
    img['content']['src'] = 'https://exemple.invalid/piste.png'
    aller(2)
    page.focus('.dm-workspace-slide')
    n5 = etat()['n']
    coller_charge({'deckmaker': 1, 'schemaVersion': 'poc-1', 'element': img})
    s = etat()
    src5 = page.evaluate("id => { const i = document.querySelector(`[data-dm-element-id='${id}'] img`); return i ? i.getAttribute('src') : null; }", s['sel'])
    verifier('X13 image d\'adresse externe : collée sans son adresse, message', s['n'] == n5 + 1 and src5 is None and any('externe non reprise' in t for t in s['toasts']), (src5, s['toasts'][-1:]))
    coller_charge({'deckmaker': 1, 'schemaVersion': 'poc-9', 'element': img})
    s = etat()
    verifier('X13 autre version du modèle : collage refusé', s['n'] == n5 + 1 and any('autre version' in t for t in s['toasts']), s['toasts'][-1:])

    # --- X14 enregistrement, JSON relu sur le serveur, rechargement ------------------------------------------
    enr = enregistrer()
    ta1 = element(enr, TA)
    cel = lambda e, r, k: next(x for x in e['content']['rows'] if x['rowKey'] == r)['cells'][k]
    ta0 = par_id[TA][1]
    verifier('X14 tableau : bloc collé (nombres en colonne numérique, texte en colonne texte)',
             cel(ta1, 'r2', 'c3')['value'] == 11 and cel(ta1, 'r2', 'c4')['value'] == 'TEXTE A' and cel(ta1, 'r3', 'c3')['value'] == 22.5 and cel(ta1, 'r3', 'c4')['value'] == 'TEXTE B',
             [cel(ta1, r, k)['value'] for r in ('r2', 'r3') for k in ('c3', 'c4')])
    verifier('X14 tableau : colonne Excel collée (5 puis 6)', cel(ta1, 'r6', 'c3')['value'] == 5 and cel(ta1, 'r7', 'c3')['value'] == 6)
    verifier('X14 tableau : saisie refusée sans effet, voisine collée', cel(ta1, 'r4', 'c3') == cel(ta0, 'r4', 'c3') and cel(ta1, 'r4', 'c4')['value'] == '9')
    verifier('X14 tableau : liaisons des cellules conservées', all(cel(ta1, r['rowKey'], k)['bindingId'] == c['bindingId'] for r in ta0['content']['rows'] for k, c in r['cells'].items()))
    tb1 = element(enr, TB['elementId'])
    verifier('X14 cellule reliée intacte, voisine collée', cel(tb1, b_row, b_col) == cel(TB, b_row, b_col) and cel(tb1, b_row, gauche)['value'] == 'Libellé collé' and tb1['bindings'] == TB['bindings'])
    c1 = element(enr, C1)
    s1, s2 = (copy.deepcopy(x['cachedPoints']) for x in par_id[C1][1]['content']['series'])
    s1[0]['y'], s2[0]['y'], s1[1]['y'], s2[1]['y'] = 1.5, 2.5, 3.5, 4.5
    verifier('X14 graphique : bloc collé dans les 2 séries', c1['content']['series'][0]['cachedPoints'] == s1 and c1['content']['series'][1]['cachedPoints'] == s2)
    ch1 = element(enr, CH['elementId'])
    a0 = copy.deepcopy(CH['content']['series'][0]['cachedPoints'])
    a0[0]['y'] = 7
    verifier('X14 graphique : série reliée intacte, série libre collée', ch1['content']['series'][1] == CH['content']['series'][1] and ch1['content']['series'][0]['cachedPoints'] == a0)
    im = element(enr, ID_IMAGE)
    srv = im and im['content']['src']
    ok_img = False
    if srv and not srv.startswith('data:'):   # adresse relative du serveur (« api/images/… »)
        try:
            with urlopen(BASE + '/' + srv.lstrip('/')) as r:
                ok_img = r.status == 200 and r.read()[1:4] == b'PNG'   # signature d'un fichier PNG
        except Exception:
            ok_img = False
    verifier('X14 image collée enregistrée comme fichier sur le serveur (circuit habituel)', ok_img, srv)
    verifier('X14 texte collé enregistré', element(enr, ID_TEXTE_COLLE)['content']['text'] == 'Ligne collée 1\nLigne collée 2')
    page.goto(f'{BASE}/projets/{PID}')
    page.wait_for_selector('.dm-workspace-slide .dm-workspace-el')
    aller(1)
    verifier('X14 rechargement : texte et image collés présents',
             page.locator(f'[data-dm-element-id="{ID_TEXTE_COLLE}"]').count() == 1 and page.locator(f'[data-dm-element-id="{ID_IMAGE}"] img').count() == 1)
    # X14b — une image déjà enregistrée (adresse du serveur), copiée puis collée, garde son image
    choisir(ID_IMAGE)
    page.keyboard.press('Control+c')
    page.keyboard.press('Control+v')
    page.wait_for_timeout(300)
    s = etat()
    src_b = page.evaluate("id => document.querySelector(`[data-dm-element-id='${id}'] img`).getAttribute('src')", s['sel'])
    charge = page.evaluate("id => document.querySelector(`[data-dm-element-id='${id}'] img`).naturalWidth", s['sel'])
    verifier('X14b image enregistrée copiée-collée : même fichier du serveur, affichée', s['sel'] != ID_IMAGE and src_b == srv and charge == 40, (src_b, charge))
    erreurs = [x for x in erreurs if '502 (Bad Gateway)' not in x]   # DataLoader absent en local
    verifier('X15 aucune erreur JavaScript', not erreurs, erreurs[:3])
    nav.close()

echec = [n for n, ok in resultats if not ok]
print(f'\n{len(resultats) - len(echec)}/{len(resultats)} vérifications réussies')
sys.exit(1 if echec else 0)
