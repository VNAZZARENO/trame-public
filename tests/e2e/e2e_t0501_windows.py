"""T05.01 — échange RÉEL avec le presse-papiers Windows (Edge avec fenêtre : le mode sans interface a son propre
presse-papiers). Le presse-papiers de l'utilisateur est sauvegardé avant le test et restauré après, même en cas d'échec.

Usage : python e2e_t0501_windows.py <dossier data du serveur> <dossier data intact>
"""
import json
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:7031'
FUND_H, FUND_A = 'prj-c77e3924454c', 'prj-758241a2d47c'
DATA, INTACT = Path(sys.argv[1]), Path(sys.argv[2])
TRAVAIL = DATA.parent
for pid in (FUND_H, FUND_A):
    shutil.copy(INTACT / 'projets' / f'{pid}.json', DATA / 'projets' / f'{pid}.json')
PP = str(Path(__file__).with_name('presse_papiers_windows.ps1'))
TA = 'el-2113c3cd8a10'
resultats = []


def pp(*args):
    return subprocess.run(['powershell', '-NoProfile', '-STA', '-ExecutionPolicy', 'Bypass', '-File', PP, *args],
                          capture_output=True).stdout.decode('utf-8', 'replace').strip()


def windows_texte(t):
    f = TRAVAIL / 'pp_in.txt'
    f.write_bytes(t.encode('utf-8'))   # pas write_text : sous Windows, il transformerait chaque CRLF en CR CR LF
    pp('texte', str(TRAVAIL), str(f))


def windows_lire():
    pp('lire', str(TRAVAIL))
    return json.loads((TRAVAIL / 'pp_lu.json').read_text(encoding='utf-8-sig'))


def verifier(nom, condition, detail=''):
    resultats.append((nom, bool(condition)))
    print(('PASS ' if condition else 'FAIL ') + nom + (f'  [{detail}]' if detail else ''), flush=True)


def lire_projet(pid):
    with urlopen(f'{BASE}/api/projets/{pid}') as r:
        return json.load(r)


fixture = json.loads((INTACT / 'projets' / f'{FUND_H}.json').read_text(encoding='utf-8'))
i_ta = next(i for i, s in enumerate(fixture['slides']) if any(e['elementId'] == TA for e in s['elements']))
TA0 = next(e for e in fixture['slides'][i_ta]['elements'] if e['elementId'] == TA)
sauve = pp('sauver', str(TRAVAIL))
print('presse-papiers de l\'utilisateur sauvegardé :', sauve)
if sauve.startswith('NON SAUVEGARDABLE'):   # fichiers, contenu Office… : on ne prend pas le risque de l'écraser
    sys.exit('Test annulé : le presse-papiers contient un format qui ne peut pas être sauvegardé puis restauré (' + sauve + ').')
try:
    with sync_playwright() as p:
        nav = p.chromium.launch(channel='msedge', headless=False)
        ctx = nav.new_context(viewport={'width': 1500, 'height': 950})
        ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Agent 1 (test)'))")
        page = ctx.new_page()
        erreurs = []
        page.on('pageerror', lambda e: erreurs.append(str(e)))

        def ouvrir(pid):
            page.goto(f'{BASE}/projets/{pid}')
            page.wait_for_selector('.dm-workspace-slide .dm-workspace-el')
            page.bring_to_front()

        def etat():
            return page.evaluate("() => ({n: document.querySelectorAll('.dm-workspace-slide .dm-workspace-el').length, "
                                 "sel: (document.querySelector('.dm-workspace-el--selected') || {getAttribute: () => null}).getAttribute('data-dm-element-id'), "
                                 "toasts: [...document.querySelectorAll('.dm-workspace-toast')].map(t => t.textContent)})")

        def aller(i):
            page.locator('[data-ref=thumbList] .dm-workspace-thumb').nth(i).click()
            page.wait_for_timeout(200)

        ouvrir(FUND_H)
        # W1 — texte copié dans Windows (accents, deux lignes)
        windows_texte('Texte copié dans Windows — été, ½\r\nseconde ligne')
        aller(1)
        n = etat()['n']
        page.keyboard.press('Control+v')
        page.wait_for_timeout(400)
        s = etat()
        t = page.evaluate("id => document.querySelector(`[data-dm-element-id='${id}'] .dm-workspace-text__inner`).innerText", s['sel']) if s['n'] == n + 1 else None
        verifier('W1 texte Windows → nouvelle zone de texte (accents, retours à la ligne)', t == 'Texte copié dans Windows — été, ½\nseconde ligne', repr(t))
        id_texte = s['sel']

        # W2 — image copiée dans Windows (capture PNG) → élément image ; enregistrée comme fichier du serveur
        pp('image', str(TRAVAIL), str(TRAVAIL / 'captures' / 'p3_feuille.png'))
        n = etat()['n']
        page.focus('[data-ref=slide]')
        page.keyboard.press('Control+v')
        page.wait_for_timeout(1500)
        s = etat()
        verifier('W2 image Windows → élément image', s['n'] == n + 1 and page.locator(f'[data-dm-element-id="{s["sel"]}"] img').count() == 1, s['toasts'][-1:])
        id_image = s['sel']

        # W3 — un tableau copié dans le Workspace arrive dans Windows : texte à tabulations + HTML (avec l'élément)
        aller(i_ta)
        page.focus(f'.dm-workspace-slide [data-dm-element-id="{TA}"]')
        page.keyboard.press('Control+c')
        page.wait_for_timeout(400)
        w = windows_lire()
        lignes = (w['texte'] or '').split('\r\n')
        verifier('W3 Windows reçoit le texte du tableau (colonnes séparées par tabulation)', len(lignes) == 1 + len(TA0['content']['rows']) and lignes[0].count('\t') == 6, repr((w['texte'] or '')[:50]))
        verifier('W3 Windows reçoit le HTML (tableau lisible + élément Deck Maker caché)', w['html'] and '<table>' in w['html'] and 'data-deckmaker-element=' in w['html'])

        # W4 — rechargement de la page (presse-papiers interne perdu) puis Ctrl+V : collé depuis Windows
        page.keyboard.press('Control+s')
        page.wait_for_timeout(1500)
        ouvrir(FUND_H)
        aller(i_ta)
        n = etat()['n']
        page.keyboard.press('Control+v')
        page.wait_for_timeout(600)
        s = etat()
        kind = page.evaluate("id => document.querySelector(`[data-dm-element-id='${id}']`).className", s['sel']) if s['sel'] else ''
        verifier('W4 après rechargement : le tableau est recollé depuis Windows', s['n'] == n + 1 and 'dm-workspace-el--table' in kind and s['sel'] != TA, s['toasts'][-1:])
        page.keyboard.press('Control+z')

        # W5 — autre présentation : le tableau copié dans FUND_H se colle dans FUND_A
        ouvrir(FUND_A)
        aller(2)
        n = etat()['n']
        page.keyboard.press('Control+v')
        page.wait_for_timeout(600)
        s = etat()
        verifier('W5 collage dans une autre présentation', s['n'] == n + 1 and page.locator(f'[data-dm-element-id="{s["sel"]}"].dm-workspace-el--table').count() == 1)
        page.keyboard.press('Control+s')
        page.wait_for_timeout(1500)
        FUND_A = lire_projet(FUND_A)
        colle = next(e for e in FUND_A['slides'][2]['elements'] if e['elementId'] == s['sel'])
        verifier('W5 contenu identique au tableau d\'origine, nouveaux identifiants',
                 colle['content']['columns'] == TA0['content']['columns'] and len(colle['content']['rows']) == len(TA0['content']['rows'])
                 and colle['elementId'] != TA and not set(b['bindingId'] for b in colle['bindings']) & set(b['bindingId'] for b in TA0['bindings']))

        # W6 — bloc copié « depuis Excel » (texte à tabulations dans Windows) collé dans un tableau
        ouvrir(FUND_H)
        aller(i_ta)
        windows_texte('101\tEXCEL A\r\n202\tEXCEL B\r\n')
        page.locator(f'.dm-workspace-slide [data-dm-element-id="{TA}"] td[data-dm-row="r5"][data-dm-col="c3"]').dblclick()
        page.keyboard.press('Control+v')
        page.wait_for_timeout(500)
        verifier('W6 bloc Windows (Excel) collé dans le tableau', any('4 cellule(s) collée(s)' in x for x in etat()['toasts']), etat()['toasts'][-1:])
        page.keyboard.press('Control+s')
        page.wait_for_timeout(1500)
        FUND_H = lire_projet(FUND_H)
        ta1 = next(e for s_ in FUND_H['slides'] for e in s_['elements'] if e['elementId'] == TA)
        cel = lambda r, k: next(x for x in ta1['content']['rows'] if x['rowKey'] == r)['cells'][k]['value']
        verifier('W6 valeurs enregistrées', [cel('r5', 'c3'), cel('r5', 'c4'), cel('r6', 'c3'), cel('r6', 'c4')] == [101, 'EXCEL A', 202, 'EXCEL B'])
        img = next(e for s_ in FUND_H['slides'] for e in s_['elements'] if e['elementId'] == id_image)['content']['src']
        with urlopen(BASE + '/' + img.lstrip('/')) as r:
            verifier('W2 image Windows enregistrée comme fichier du serveur', r.status == 200 and r.read()[1:4] == b'PNG', img)
        verifier('W1 texte Windows enregistré', next(e for s_ in FUND_H['slides'] for e in s_['elements'] if e['elementId'] == id_texte)['content']['text'].startswith('Texte copié dans Windows'))
        verifier('W7 aucune erreur JavaScript', not erreurs, erreurs[:3])
        nav.close()
finally:
    print('presse-papiers de l\'utilisateur restauré :', pp('restaurer', str(TRAVAIL)))

echec = [n for n, ok in resultats if not ok]
print(f'\n{len(resultats) - len(echec)}/{len(resultats)} vérifications réussies')
sys.exit(1 if echec else 0)
