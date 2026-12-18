"""TASK 01 / PATCH 2 — vérifications demandées après validation :
  V1. Ouvrir puis quitter une cellule SANS modification ne change jamais sa valeur (même arrondie à l'affichage).
  V2. Enregistrer une cellule modifiée préserve toutes ses propriétés (métadonnées, liaison) et les liaisons financières.

Usage : python e2e_patch2_verif.py <dossier data du serveur> <dossier data intact>
Fixture (copie de travail uniquement) : valeur à 4 décimales dans une colonne à 2, texte à espaces doubles,
métadonnées ajoutées à des cellules, une cellule reliée à une série fictive (avec métadonnées).
"""
import copy
import json
import sys
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:7031'
PID = 'prj-c77e3924454c'
DATA, INTACT = Path(sys.argv[1]), Path(sys.argv[2])

fixture = json.loads((INTACT / 'projets' / f'{PID}.json').read_text(encoding='utf-8'))
tables = [(i, e) for i, s in enumerate(fixture['slides']) for e in s['elements'] if e['kind'] == 'table']
A = next(e for _, e in tables if e['elementId'] == 'el-2113c3cd8a10')
B = next(e for _, e in tables if e['elementId'] == 'el-21151e6d7e7f')
ra = {r['rowKey']: r for r in A['content']['rows']}
META = {'source': 'fixture', 'note': 'à garder', 'niveau': 2}
ra['r2']['cells']['c3'].update(value=1234.5678, meta=copy.deepcopy(META))           # affiché « 1 234,57 »
ra['r3']['cells']['c3'].update(value=0.125, meta=copy.deepcopy(META))               # affiché « 0,13 »
ra['r3']['cells']['c4'].update(value='Texte  avec  doubles  espaces ', meta=copy.deepcopy(META))
ra['r4']['cells']['c3']['meta'] = copy.deepcopy(META)                               # cellule à modifier (V2)
B['bindings'][0].update(seriesId='TEST|FICTIF|PX_LAST', universeId='TEST')
lien = B['bindings'][0]['bindingId']
cel_liee = next(c for r in B['content']['rows'] for c in r['cells'].values() if c['bindingId'] == lien)
cel_liee['meta'] = copy.deepcopy(META)
(DATA / 'projets' / f'{PID}.json').write_text(json.dumps(fixture, ensure_ascii=False), encoding='utf-8')

resultats = []


def verifier(nom, condition, detail=''):
    resultats.append((nom, bool(condition)))
    print(('PASS ' if condition else 'FAIL ') + nom + (f'  [{detail}]' if detail else ''), flush=True)


def lire_projet():
    with urlopen(f'{BASE}/api/projets/{PID}') as r:
        return json.load(r)


def element(projet, eid):
    return next(e for s in projet['slides'] for e in s['elements'] if e['elementId'] == eid)


def nb_modifiables(el):
    lies = {b['bindingId'] for b in el['bindings'] if b['seriesId']}
    n = len(el['content']['columns']) if el['style'].get('showHeader', True) else 0
    return n + sum(1 for r in el['content']['rows'] for c in r['cells'].values() if c['bindingId'] not in lies)


with sync_playwright() as p:
    nav = p.chromium.launch(channel='msedge', headless=True)
    page = nav.new_page(viewport={'width': 1600, 'height': 1000})
    page.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Agent 1 (test)'))")
    erreurs = []
    page.on('pageerror', lambda e: erreurs.append(str(e)))
    page.goto(f'{BASE}/projets/{PID}')
    page.wait_for_selector('.dm-workspace-slide .dm-workspace-el')
    etat = lambda: page.evaluate("() => ({etat: document.querySelector('[data-ref=saveText]').textContent, "
                                 "annuler: !document.querySelector('[data-ref=btnUndo]').disabled, "
                                 "edite: !!document.activeElement && document.activeElement.isContentEditable})")

    # V1 — chaque cellule modifiable de CHAQUE tableau du projet est ouverte puis quittée par Tab, sans frappe
    total = 0
    for i, el in tables:
        page.locator('[data-ref=thumbList] .dm-workspace-thumb').nth(i).click()
        page.wait_for_timeout(200)
        page.locator(f'.dm-workspace-slide [data-dm-element-id="{el["elementId"]}"]').click(position={'x': 3, 'y': 3}, force=True)
        page.keyboard.press('F2')
        n = nb_modifiables(el)
        for _ in range(n - 1):
            page.keyboard.press('Tab')
        ouverte = etat()['edite']
        page.keyboard.press('Escape')
        total += n
        if not ouverte:
            verifier(f'V1 parcours complet du tableau {el["elementId"]}', False, 'édition perdue en route')
    s = etat()
    verifier(f'V1 {total} cellules ouvertes/quittées sans frappe : aucune modification', s['etat'] == 'Aucune modification' and not s['annuler'], s)
    page.keyboard.press('Control+s')
    page.wait_for_timeout(1500)
    enr = lire_projet()
    diff_tables = [el['elementId'] for _, el in tables if element(enr, el['elementId']) != el]
    verifier('V1 JSON enregistré : les 13 tableaux identiques à la fixture (valeurs non arrondies, espaces, métadonnées)',
             not diff_tables, diff_tables)
    cA = {r['rowKey']: r for r in element(enr, A['elementId'])['content']['rows']}
    verifier('V1 1234.5678 (affiché 1 234,57) conservé', cA['r2']['cells']['c3']['value'] == 1234.5678, cA['r2']['cells']['c3'])
    verifier('V1 0.125 (affiché 0,13) conservé', cA['r3']['cells']['c3']['value'] == 0.125)
    verifier('V1 espaces doubles conservés', cA['r3']['cells']['c4']['value'] == 'Texte  avec  doubles  espaces ', repr(cA['r3']['cells']['c4']['value']))

    # V2 — modification d'une cellule : toutes ses autres propriétés et les liaisons financières préservées
    page.locator('[data-ref=thumbList] .dm-workspace-thumb').nth(next(i for i, e in tables if e is A)).click()
    page.wait_for_timeout(200)
    page.locator(f'.dm-workspace-slide [data-dm-element-id="{A["elementId"]}"] td[data-dm-row="r4"][data-dm-col="c3"]').dblclick()
    page.keyboard.press('Control+a')
    page.keyboard.type('321')
    page.keyboard.press('Enter')
    page.locator(f'.dm-workspace-slide [data-dm-element-id="{A["elementId"]}"] td[data-dm-row="r3"][data-dm-col="c4"]').dblclick()
    page.keyboard.press('End')
    page.keyboard.type('!')
    page.keyboard.press('Enter')
    page.keyboard.press('Control+s')
    page.wait_for_timeout(1500)
    enr = lire_projet()
    a1 = element(enr, A['elementId'])
    c1 = {r['rowKey']: r for r in a1['content']['rows']}
    avant4, apres4 = ra['r4']['cells']['c3'], c1['r4']['cells']['c3']
    verifier('V2 valeur modifiée', apres4['value'] == 321, apres4)
    verifier('V2 toutes les autres propriétés de la cellule identiques (bindingId, meta)',
             {k: v for k, v in apres4.items() if k != 'value'} == {k: v for k, v in avant4.items() if k != 'value'}, apres4)
    verifier('V2 cellule texte : métadonnées gardées', c1['r3']['cells']['c4'].get('meta') == META and
             # la valeur finit par une espace (masquée à l'affichage, visible en édition) : Fin place le curseur après elle
             c1['r3']['cells']['c4']['value'] == 'Texte  avec  doubles  espaces ' + '!', c1['r3']['cells']['c4'])
    verifier('V2 liste des liaisons du tableau identique', a1['bindings'] == A['bindings'])
    autres = [(r, k) for r, row in ra.items() for k, c in row['cells'].items()
              if (r, k) not in {('r4', 'c3'), ('r3', 'c4')} and c1[r]['cells'][k] != c]
    verifier('V2 aucune autre cellule touchée', not autres, autres[:5])
    b1 = element(enr, B['elementId'])
    verifier('V2 tableau à cellule reliée identique (valeur, liaison, métadonnées, seriesId)', b1 == B)
    verifier('V2 aucune erreur JavaScript', not erreurs, erreurs[:3])
    nav.close()

echec = [n for n, ok in resultats if not ok]
print(f'\n{len(resultats) - len(echec)}/{len(resultats)} vérifications réussies')
sys.exit(1 if echec else 0)
