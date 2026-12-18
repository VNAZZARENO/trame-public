"""Étape 5 — textes multistyles et listes, de bout en bout dans Edge (sans fenêtre) sur le vrai serveur Trame poc-2.

Usage : python e2e_etape5_textes.py <dossier data du serveur> <dossier data intact>
Projet « 2 - MODELE FUND_A » (copie de travail, remise à l'état d'origine avant l'exécution). Une zone de texte réelle de la
slide 1 reçoit : gras sur un mot, couleur et surlignage, puis trois paragraphes en liste numérotée sur deux niveaux.
Ctrl+S → le serveur valide et enregistre ; le JSON relu sur le serveur et le rendu après rechargement sont comparés.
"""
import copy
import json
import shutil
import sys
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import TimeoutError as DelaiDepasse, sync_playwright

BASE = 'http://127.0.0.1:7031'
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
# cible : texte non verrouillé, non pivoté, d'une seule ligne d'au moins deux mots, sur la slide 1
CIBLE = next(e for e in ORIGINE['slides'][0]['elements']
             if e['kind'] == 'text' and not e['locked'] and not (e['layout'].get('rotation') or 0)
             and LF not in e['content']['text'] and len(e['content']['text'].split()) >= 2)
ID, TEXTE0 = CIBLE['elementId'], CIBLE['content']['text']
MOT = TEXTE0.split()[0]
print(f'Cible : {ID} — « {TEXTE0} » — premier mot « {MOT} »')

with sync_playwright() as p:
    nav = p.chromium.launch(channel='msedge', headless=True)
    page = nav.new_page(viewport={'width': 1600, 'height': 1000})
    page.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Agent 1 (test)'))")
    erreurs = []
    page.on('pageerror', lambda e: erreurs.append(str(e)))
    page.on('console', lambda m: m.type == 'error' and erreurs.append(m.text))

    def ouvrir():
        page.goto(f'{BASE}/projets/{PID}')
        page.wait_for_selector('.dm-workspace-slide .dm-workspace-el--text')

    def bouton(nom):
        page.click(f".dm-workspace-ribbon button[aria-label='{nom}']")

    def etat():
        return page.evaluate("() => document.querySelector('[data-ref=saveText]').textContent")

    def couleur(libelle, hexa):   # palette intégrée du ruban (retour du 20/10)
        page.click(f".dm-workspace-ribbon button[aria-label='{libelle} : choisir une couleur']")
        page.click('.dm-palette .dm-palette__more')
        page.fill('.dm-palette .dm-palette__hex', hexa)
        page.press('.dm-palette .dm-palette__hex', 'Enter')

    ouvrir()
    for essai in range(3):   # le rendu initial peut reprendre le focus : on attend que la zone soit sélectionnée
        page.focus(f'.dm-workspace-slide [data-dm-element-id="{ID}"]')
        page.wait_for_selector(f'.dm-workspace-slide [data-dm-element-id="{ID}"].dm-workspace-el--selected', timeout=5000)
        page.keyboard.press('F2')
        try:
            page.wait_for_selector(f'[data-dm-element-id="{ID}"] [contenteditable=true]', timeout=5000)
            break
        except DelaiDepasse:
            print(f'  (F2 sans effet, essai {essai + 1})')
    page.keyboard.press('Control+Home')
    for _ in MOT:
        page.keyboard.press('Shift+ArrowRight')
    page.keyboard.press('Control+b')                                     # gras sur le premier mot (bascule)
    couleur('Couleur du texte', '#b42318')                               # couleur et surlignage du même mot
    couleur('Surlignage', '#fff4cc')
    page.keyboard.press('Control+End')
    page.keyboard.press('Enter')
    page.keyboard.type('Point A')
    page.keyboard.press('Enter')
    page.keyboard.type('Détail A1')
    page.keyboard.press('Control+a')
    bouton('Numérotation')                                               # 3 paragraphes numérotés
    page.keyboard.press('Control+End')
    page.keyboard.press('Home')
    page.keyboard.press('Tab')                                           # « Détail A1 » au niveau 1
    page.keyboard.press('Control+s')
    try:
        page.wait_for_function("() => document.querySelector('[data-ref=saveText]').textContent.startsWith('Enregistré')", timeout=15000)
    except DelaiDepasse:
        pass
    verifier('E1 enregistrement accepté par le serveur poc-2', etat().startswith('Enregistré'), etat())

    enr = lire_projet()
    e = elements(enr)[ID]
    q = e['content']['paragraphs']
    zone_gras = CIBLE['style'].get('bold') is True
    premier = q[0]['runs'][0]
    verifier('E2 premier mot : seul passage mis en forme (gras basculé, couleur, surlignage)',
             premier['text'] == MOT and premier['style'].get('color') == '#B42318' and premier['style'].get('highlightColor') == '#FFF4CC'
             and premier['style'].get('bold', zone_gras) is (not zone_gras)
             and all('color' not in r['style'] for r in q[0]['runs'][1:]), q[0]['runs'][:3])
    verifier('E3 trois paragraphes numérotés, niveaux 0, 0, 1',
             [(x['level'], (x['list'] or {}).get('type')) for x in q] == [(0, 'number'), (0, 'number'), (1, 'number')], [(x['level'], x['list']) for x in q])
    verifier('E4 texte projeté (content.text) = paragraphes', e['content']['text'] == TEXTE0 + LF + 'Point A' + LF + 'Détail A1', repr(e['content']['text']))
    autres = [k for k, v in elements(ORIGINE).items() if k != ID and elements(enr).get(k) != v]
    verifier('E5 aucun autre élément modifié', not autres, autres[:5])

    ouvrir()                                                             # rechargement : relu sur le serveur
    rendu = page.eval_on_selector_all(f'.dm-workspace-slide [data-dm-element-id="{ID}"] .dm-workspace-tp',
                                      "ns => ns.map(n => n.getAttribute('data-dm-marker'))")
    verifier('E6 rechargement : numéros 1. 2. puis 1. au niveau 1', rendu == ['1.', '2.', '1.'], rendu)
    span = page.eval_on_selector(f'.dm-workspace-slide [data-dm-element-id="{ID}"] .dm-workspace-tr',
                                 "n => [n.textContent, getComputedStyle(n).color, getComputedStyle(n).backgroundColor]")
    verifier('E7 rechargement : mise en forme du premier mot affichée', span == [MOT, 'rgb(180, 35, 24)', 'rgb(255, 244, 204)'], span)
    # Accueil : l'aperçu de la 1re slide (workspace-render.js seul, sans l'éditeur) dessine la zone enrichie
    page.goto(f'{BASE}/')
    try:
        page.wait_for_selector(f'[data-apercu="{PID}"] .dm-workspace-tp', timeout=15000)
    except DelaiDepasse:
        pass
    apercu = page.eval_on_selector_all(f'[data-apercu="{PID}"] .dm-workspace-tp', "ns => ns.map(n => n.getAttribute('data-dm-marker'))")
    verifier('E9 accueil : aperçu du projet avec la liste numérotée', apercu == ['1.', '2.', '1.'], apercu)
    erreurs = [x for x in erreurs if '502 (Bad Gateway)' not in x]   # DataLoader absent en local
    verifier('E8 aucune erreur JavaScript (atelier et accueil)', not erreurs, erreurs[:3])
    nav.close()

shutil.copy(INTACT / 'projets' / f'{PID}.json', DATA / 'projets' / f'{PID}.json')   # copie de travail remise en état
echec = [n for n, ok in resultats if not ok]
print(f'\n{len(resultats) - len(echec)}/{len(resultats)} vérifications réussies')
sys.exit(1 if echec else 0)
