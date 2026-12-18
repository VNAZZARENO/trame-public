"""T05.6 — barré, surlignage et interligne, de bout en bout dans Edge (sans fenêtre) sur le vrai serveur Trame poc-2.

Usage : python e2e_t05_6_texte.py <dossier data du serveur> <dossier data intact>
Port : variable TRAME_PORT (7031 par défaut, comme lancer_tests.ps1).
Projet « 2 - MODELE FUND_A » (copie de travail, remise à l'état d'origine avant et après). Une zone de texte réelle de la
slide 1 reçoit : barré et surlignage sur son premier mot (édition), puis un interligne exact de 14 pt sur toute la zone
(Options d'interligne…). Ctrl+S → le serveur valide et enregistre ; le JSON relu sur le serveur, le rendu après
rechargement, l'historique et l'intégrité du reste du projet (liaisons, identifiants, tableaux, graphiques) sont vérifiés.
"""
import json
import os
import shutil
import sys
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import TimeoutError as DelaiDepasse, sync_playwright

BASE = f"http://127.0.0.1:{os.environ.get('TRAME_PORT', '7031')}"
PID = 'prj-758241a2d47c'
DATA, INTACT = Path(sys.argv[1]), Path(sys.argv[2])
shutil.copy(INTACT / 'projets' / f'{PID}.json', DATA / 'projets' / f'{PID}.json')
LF = chr(10)
resultats = []


def verifier(nom, condition, detail=''):
    resultats.append((nom, bool(condition)))
    print(('PASS ' if condition else 'FAIL ') + nom + (f'  [{detail}]' if detail else ''), flush=True)


def lire_projet():
    with urlopen(f'{BASE}/api/projets/{PID}') as r:
        return json.load(r)


def elements(projet):
    return {e['elementId']: e for s in projet['slides'] for e in s['elements']}


ORIGINE = lire_projet()
CIBLE = next(e for e in ORIGINE['slides'][0]['elements']
             if e['kind'] == 'text' and not e['locked'] and not (e['layout'].get('rotation') or 0)
             and LF not in e['content']['text'] and len(e['content']['text'].split()) >= 2)
ID, TEXTE0 = CIBLE['elementId'], CIBLE['content']['text']
MOT = TEXTE0.split()[0]
print(f'Cible : {ID} — « {TEXTE0} » — premier mot « {MOT} »')

with sync_playwright() as p:
    nav = p.chromium.launch(channel='msedge', headless=True)
    page = nav.new_page(viewport={'width': 1600, 'height': 1000})
    page.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Agent 2 (test)'))")
    erreurs = []
    page.on('pageerror', lambda e: erreurs.append(str(e)))
    page.on('console', lambda m: m.type == 'error' and erreurs.append(m.text))
    zone = f'.dm-workspace-slide [data-dm-element-id="{ID}"]'

    def ouvrir():
        page.goto(f'{BASE}/projets/{PID}')
        page.wait_for_selector('.dm-workspace-slide .dm-workspace-el--text')

    def bouton(nom):
        page.click(f".dm-workspace-ribbon button[aria-label='{nom}']")

    def etat():
        return page.evaluate("() => document.querySelector('[data-ref=saveText]').textContent")

    def selectionner_zone():
        page.focus(zone)
        page.wait_for_selector(zone + '.dm-workspace-el--selected', timeout=5000)

    def rendu():
        return page.eval_on_selector_all(zone + ' .dm-workspace-tp', """ns => ns.map(p => ({ lh: getComputedStyle(p).lineHeight,
          runs: [...p.querySelectorAll('.dm-workspace-tr')].map(s => [s.textContent, getComputedStyle(s).textDecorationLine, getComputedStyle(s).backgroundColor]) }))""")

    def echelle():
        return page.evaluate(f"() => parseFloat(getComputedStyle(document.querySelector('{zone}')).getPropertyValue('--dm-workspace-scale'))")

    ouvrir()
    for essai in range(3):   # le rendu initial peut reprendre le focus : on attend que la zone soit sélectionnée
        selectionner_zone()
        page.keyboard.press('F2')
        try:
            page.wait_for_selector(f'[data-dm-element-id="{ID}"] [contenteditable=true]', timeout=5000)
            break
        except DelaiDepasse:
            print(f'  (F2 sans effet, essai {essai + 1})')
    page.keyboard.press('Control+Home')
    for _ in MOT:
        page.keyboard.press('Shift+ArrowRight')
    bouton('Barré')
    page.click(".dm-workspace-ribbon button[aria-label='Surlignage : choisir une couleur']")
    page.click('.dm-palette .dm-palette__more')
    page.fill('.dm-palette .dm-palette__hex', '#fff4cc')
    page.press('.dm-palette .dm-palette__hex', 'Enter')
    page.keyboard.press('Escape')                                        # fin de l'édition : une entrée d'historique
    selectionner_zone()
    bouton('Interligne et espacement')
    page.click(".dm-workspace-menu .dm-workspace-menu__item:has-text(\"Options d'interligne\")")
    page.fill('#dm-workspace-dialog-input', '14 pt')
    page.press('#dm-workspace-dialog-input', 'Enter')
    page.keyboard.press('Control+s')
    try:
        page.wait_for_function("() => document.querySelector('[data-ref=saveText]').textContent.startsWith('Enregistré')", timeout=15000)
    except DelaiDepasse:
        pass
    verifier('F1 enregistrement accepté par le serveur poc-2', etat().startswith('Enregistré'), etat())

    enr = lire_projet()
    e = elements(enr)[ID]
    q = e['content']['paragraphs']
    premier = q[0]['runs'][0]
    attendu_style = dict(CIBLE['content']['paragraphs'][0]['runs'][0]['style'], strike=True, highlightColor='#FFF4CC')
    verifier('F2 premier mot seul barré et surligné, autres clés du passage conservées',
             premier['text'] == MOT and premier['style'] == attendu_style
             and all('strike' not in r['style'] and 'highlightColor' not in r['style'] for r in q[0]['runs'][1:]), q[0]['runs'][:3])
    verifier('F3 interligne exact 14 pt sur tous les paragraphes', all(x.get('lineSpacing') == {'mode': 'exact', 'value': 14} for x in q),
             [x.get('lineSpacing') for x in q])
    verifier('F4 texte inchangé (content.text, niveaux, listes)', e['content']['text'] == TEXTE0
             and [(x['level'], x['list']) for x in q] == [(x['level'], x['list']) for x in CIBLE['content']['paragraphs']], repr(e['content']['text']))
    autres = [k for k, v in elements(ORIGINE).items() if k != ID and elements(enr).get(k) != v]
    verifier('F5 aucun autre élément modifié (tableaux, graphiques, liaisons)', not autres, autres[:5])
    verifier('F6 identifiants et liaisons de la zone conservés', e['elementId'] == ID and e['bindings'] == CIBLE['bindings']
             and {k: v for k, v in e.items() if k != 'content'} == {k: v for k, v in CIBLE.items() if k != 'content'})
    verifier('F7 mêmes identifiants de slides et d\'éléments', [[x['elementId'] for x in s['elements']] for s in enr['slides']] ==
             [[x['elementId'] for x in s['elements']] for s in ORIGINE['slides']])

    ouvrir()                                                             # rechargement : relu sur le serveur
    r = rendu()
    verifier('F8 rechargement : premier mot barré et surligné, le reste non',
             r[0]['runs'][0] == [MOT, 'line-through', 'rgb(255, 244, 204)'] and all(x[1] == 'none' for x in r[0]['runs'][1:]), r[0]['runs'][:2])
    k = echelle()
    verifier('F9 rechargement : lignes de 14 pt exactement', all(abs(float(x['lh'][:-2]) - 14 * k) < 0.1 for x in r), [x['lh'] for x in r] + [k])
    selectionner_zone()
    bouton('Interligne et espacement')
    coche = page.eval_on_selector_all('.dm-workspace-menu:not([aria-hidden=true]) .dm-workspace-menu__item--checked', 'ns => ns.length')
    page.keyboard.press('Escape')
    verifier('F10 menu Interligne : aucun multiple coché pour un interligne exact', coche == 0, coche)
    page.keyboard.press('Control+z')                                     # session rouverte : rien à annuler
    verifier('F11 après rechargement, aucun historique à annuler', lire_projet() == enr and 'Aucune modification' in etat(), etat())
    erreurs = [x for x in erreurs if '502 (Bad Gateway)' not in x]   # DataLoader absent en local
    verifier('F12 aucune erreur JavaScript', not erreurs, erreurs[:3])
    nav.close()

shutil.copy(INTACT / 'projets' / f'{PID}.json', DATA / 'projets' / f'{PID}.json')   # copie de travail remise en état
echec = [n for n, ok in resultats if not ok]
print(f'\n{len(resultats) - len(echec)}/{len(resultats)} vérifications réussies')
sys.exit(1 if echec else 0)
