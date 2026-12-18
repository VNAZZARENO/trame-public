"""T05.6 (contrat poc-2 v1.4) — espacement des caractères, ombre et orientation du texte, de bout en bout dans Edge (sans
fenêtre) sur le vrai serveur Trame, puis par appels directs au point d'enregistrement PUT /api/projets/{id}.

Usage : python e2e_t05_6_v14.py <dossier data du serveur> <dossier data intact>
Port : variable TRAME_PORT (7031 par défaut, comme lancer_tests.ps1).
Projet « 2 - MODELE FUND_A » (copie de travail, remise à l'état d'origine avant et après). Aucune réponse HTTP 500 n'est
tolérée (ni masquée par une nouvelle tentative) : chaque réponse ≥ 500 vue par la page ou par le script fait échouer.
"""
import copy
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from playwright.sync_api import TimeoutError as DelaiDepasse, sync_playwright

BASE = f"http://127.0.0.1:{os.environ.get('TRAME_PORT', '7031')}"
PID = 'prj-758241a2d47c'
DATA, INTACT = Path(sys.argv[1]), Path(sys.argv[2])
FICHIER = DATA / 'projets' / f'{PID}.json'
shutil.copy(INTACT / 'projets' / f'{PID}.json', FICHIER)
LF = chr(10)
resultats, erreurs_500 = [], []


def verifier(nom, condition, detail=''):
    resultats.append((nom, bool(condition)))
    print(('PASS ' if condition else 'FAIL ') + nom + (f'  [{detail}]' if detail else ''), flush=True)


def lire_projet():
    with urlopen(f'{BASE}/api/projets/{PID}') as r:
        return json.load(r)


def envoyer(projet):
    """PUT réel ; renvoie (statut, corps). Une seule tentative."""
    corps = json.dumps({'projet': projet, 'auteur': 'Agent 2 (e2e v1.4)', 'base': projet['trame']['revision']}).encode('utf-8')
    req = Request(f'{BASE}/api/projets/{PID}', data=corps, method='PUT', headers={'Content-Type': 'application/json'})
    try:
        with urlopen(req) as r:
            return r.status, json.load(r)
    except HTTPError as exc:
        if exc.code >= 500:
            erreurs_500.append((exc.code, 'PUT direct'))
        return exc.code, json.loads(exc.read().decode('utf-8') or '{}')


def empreinte():
    return hashlib.sha256(FICHIER.read_bytes()).hexdigest()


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
    page.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Agent 2 (test v1.4)'))")
    erreurs = []
    page.on('pageerror', lambda e: erreurs.append(str(e)))
    page.on('console', lambda m: m.type == 'error' and erreurs.append(m.text))
    page.on('response', lambda r: r.status >= 500 and '/api/donnees' not in r.url and erreurs_500.append((r.status, r.url)))
    zone = f'.dm-workspace-slide [data-dm-element-id="{ID}"]'

    def ouvrir():
        page.goto(f'{BASE}/projets/{PID}')
        page.wait_for_selector('.dm-workspace-slide .dm-workspace-el--text')

    def bouton(nom):
        page.click(f".dm-workspace-ribbon button[aria-label='{nom}']")

    def menu(nom):
        page.get_by_role('menuitem', name=nom, exact=True).click()

    def etat():
        return page.evaluate("() => document.querySelector('[data-ref=saveText]').textContent")

    def selectionner_zone():
        page.focus(zone)
        page.wait_for_selector(zone + '.dm-workspace-el--selected', timeout=5000)

    def rendu():
        return page.evaluate("""z => { const w = document.querySelector(z), b = w.querySelector('.dm-workspace-text'), q = w.getBoundingClientRect();
          return { cadre: [q.x, q.y, q.width, q.height], wm: getComputedStyle(b).writingMode,
                   runs: [...w.querySelectorAll('.dm-workspace-tr')].map(s => [s.textContent, getComputedStyle(s).letterSpacing, getComputedStyle(s).textShadow]) }; }""", zone)

    ouvrir()
    cadre0 = rendu()['cadre']
    for essai in range(3):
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
    bouton('Ombre du texte')
    bouton('Espacement des caractères')
    menu('Autres espacements…')
    page.fill('#dm-workspace-dialog-input', '2')
    page.press('#dm-workspace-dialog-input', 'Enter')
    page.keyboard.press('Escape')
    selectionner_zone()
    bouton('Orientation du texte')
    menu('Faire pivoter tout le texte de 90°')
    page.keyboard.press('Control+s')
    try:
        page.wait_for_function("() => document.querySelector('[data-ref=saveText]').textContent.startsWith('Enregistré')", timeout=15000)
    except DelaiDepasse:
        pass
    verifier('V1 enregistrement par le ruban accepté par le serveur (PUT réel)', etat().startswith('Enregistré'), etat())
    enr = lire_projet()
    e = elements(enr)[ID]
    premier = e['content']['paragraphs'][0]['runs'][0]
    attendu = dict(CIBLE['content']['paragraphs'][0]['runs'][0]['style'], shadow=True, letterSpacingPt=2)
    verifier('V2 premier mot seul : ombre et espacement 2 pt, autres clés conservées', premier['text'] == MOT and premier['style'] == attendu
             and all(not ({'shadow', 'letterSpacingPt'} & set(r['style'])) for r in e['content']['paragraphs'][0]['runs'][1:]), e['content']['paragraphs'][0]['runs'][:2])
    verifier('V3 orientation 90° sur la zone, géométrie et rotation inchangées', e['style'].get('textDirection') == 'rotate90'
             and e['layout'] == CIBLE['layout'] and {k: v for k, v in e['style'].items() if k != 'textDirection'} == CIBLE['style'], e['style'])
    verifier('V4 texte inchangé', e['content']['text'] == TEXTE0, repr(e['content']['text']))
    autres = [k for k, v in elements(ORIGINE).items() if k != ID and elements(enr).get(k) != v]
    verifier('V5 aucun autre élément modifié (tableaux, graphiques, liaisons)', not autres, autres[:5])
    verifier('V6 identifiants de slides et d\'éléments, liaisons de la zone conservés',
             [[x['elementId'] for x in s['elements']] for s in enr['slides']] == [[x['elementId'] for x in s['elements']] for s in ORIGINE['slides']]
             and e['bindings'] == CIBLE['bindings'])

    ouvrir()
    r = rendu()
    k = page.evaluate(f"() => parseFloat(getComputedStyle(document.querySelector('{zone}')).getPropertyValue('--dm-workspace-scale'))")
    verifier('V7 rechargement : écriture verticale, cadre de la zone identique', r['wm'] == 'vertical-rl' and r['cadre'] == cadre0, [r['wm'], r['cadre'], cadre0])
    verifier('V8 rechargement : ombre et espacement sur le premier mot seulement',
             r['runs'][0][0] == MOT and abs(float(r['runs'][0][1][:-2]) - 2 * k) < 0.05 and r['runs'][0][2].startswith('rgba(0, 0, 0, 0.43)')
             and all(x[1] == 'normal' and x[2] == 'none' for x in r['runs'][1:]), r['runs'][:2])
    erreurs = [x for x in erreurs if '502 (Bad Gateway)' not in x]   # DataLoader absent en local
    verifier('V9 aucune erreur JavaScript', not erreurs, erreurs[:3])
    nav.close()

# --- Appels directs au point d'enregistrement --------------------------------------------------------------------
courant = lire_projet()
avant = empreinte()
invalides = [('letterSpacingPt 60', ('content', 'paragraphs', 0, 'runs', 0, 'style', 'letterSpacingPt'), 60, 'letterSpacingPt'),
             ('letterSpacingPt "2"', ('content', 'paragraphs', 0, 'runs', 0, 'style', 'letterSpacingPt'), '2', 'letterSpacingPt'),
             ('shadow "oui"', ('content', 'paragraphs', 0, 'runs', 0, 'style', 'shadow'), 'oui', 'shadow'),
             ('textDirection "vertical"', ('style', 'textDirection'), 'vertical', 'textDirection'),
             ('clé de passage inconnue', ('content', 'paragraphs', 0, 'runs', 0, 'style', 'textDirection'), 'rotate90', 'textDirection')]
for nom, chemin, valeur, fragment in invalides:
    projet = copy.deepcopy(courant)
    noeud = elements(projet)[ID]
    for c in chemin[:-1]:
        noeud = noeud[c]
    noeud[chemin[-1]] = valeur
    statut, corps = envoyer(projet)
    verifier(f'V10 PUT {nom} : 422 explicite, rien écrit', statut == 422 and fragment in str(corps.get('detail')) and empreinte() == avant,
             (statut, str(corps.get('detail'))[:120]))
projet = copy.deepcopy(courant)                            # zone d'origine, sans aucune clé v1.4 (projet ancien)
for s in projet['slides']:
    s['elements'] = [copy.deepcopy(CIBLE) if x['elementId'] == ID else x for x in s['elements']]
statut, corps = envoyer(projet)
relu = lire_projet()
verifier('V11 PUT sans les clés v1.4 (projet ancien) : 200, zone relue identique à l\'origine',
         statut == 200 and elements(relu)[ID] == CIBLE and elements(relu) == elements(ORIGINE), statut)
for nom, valeur in [('stacked', 'stacked'), ('rotate270', 'rotate270'), ('null', None)]:
    projet = lire_projet()
    elements(projet)[ID]['style']['textDirection'] = valeur
    statut, _ = envoyer(projet)
    verifier(f'V12 PUT textDirection {nom} : 200 et relu tel quel', statut == 200 and elements(lire_projet())[ID]['style'].get('textDirection') == valeur, statut)
verifier('V13 aucune réponse HTTP 500 (page et appels directs)', not erreurs_500, erreurs_500[:3])

shutil.copy(INTACT / 'projets' / f'{PID}.json', FICHIER)   # copie de travail remise en état
echec = [n for n, ok in resultats if not ok]
print(f'\n{len(resultats) - len(echec)}/{len(resultats)} vérifications réussies')
sys.exit(1 if echec else 0)
