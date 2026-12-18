"""TASK 01 / PATCH 2 — édition des tableaux sur la slide, testée dans Edge sur le vrai serveur Trame.

Usage : python e2e_patch2.py <dossier data du serveur> <dossier data intact>
Le projet « 6 - MODELE FUND_H » (importé d'un vrai .pptx) est remis à l'état d'origine avant chaque exécution,
puis UNE cellule du tableau de la slide 34 est reliée à une série fictive (fixture : aucune n'est reliée à l'import).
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
SERIE = {'seriesId': 'TEST|FICTIF|PX_LAST', 'universeId': 'TEST'}

projet0 = json.loads((INTACT / 'projets' / f'{PID}.json').read_text(encoding='utf-8'))
tb = next(e for s in projet0['slides'] for e in s['elements'] if e['elementId'] == 'el-21151e6d7e7f')
tb['bindings'][0].update(SERIE)                                   # fixture : cellule reliée
(DATA / 'projets' / f'{PID}.json').write_text(json.dumps(projet0, ensure_ascii=False), encoding='utf-8')

resultats = []


def verifier(nom, condition, detail=''):
    resultats.append((nom, bool(condition)))
    print(('PASS ' if condition else 'FAIL ') + nom + (f'  [{detail}]' if detail else ''), flush=True)


def lire_projet():
    with urlopen(f'{BASE}/api/projets/{PID}') as r:
        return json.load(r)


def element(projet, eid):
    return next(e for s in projet['slides'] for e in s['elements'] if e['elementId'] == eid)


ORIGINE = lire_projet()
# Tableau A : slide 23, 23 lignes × 7 colonnes (c3, c6, c7 numériques ; c1, c2, c4, c5 texte, avec des nombres mêlés)
A_ID = 'el-2113c3cd8a10'
A_SLIDE = next(i for i, s in enumerate(ORIGINE['slides']) if any(e['elementId'] == A_ID for e in s['elements']))
A0 = element(ORIGINE, A_ID)
rows = A0['content']['rows']
cel_num = next(r['rowKey'] for r in rows if isinstance(r['cells']['c3']['value'], (int, float)))
cel_txt_num = next(((r['rowKey'], k) for r in rows for k in ('c1', 'c2', 'c4', 'c5')
                    if isinstance(r['cells'][k]['value'], (int, float))), None)
cel_txt = next(r['rowKey'] for r in rows if isinstance(r['cells']['c4']['value'], str) and r['cells']['c4']['value'])
# Tableau B : slide 34, cellule reliée par la fixture
B_ID = tb['elementId']
B_SLIDE = next(i for i, s in enumerate(ORIGINE['slides']) if any(e['elementId'] == B_ID for e in s['elements']))
B0 = element(ORIGINE, B_ID)
lien = B0['bindings'][0]['bindingId']
b_ref = next((r['rowKey'], k) for r in B0['content']['rows'] for k, c in r['cells'].items() if c['bindingId'] == lien)
ordre = ([(None, c['columnKey']) for c in B0['content']['columns']] if B0['style'].get('showHeader', True) else []) + \
        [(r['rowKey'], c['columnKey']) for r in B0['content']['rows'] for c in B0['content']['columns']]
avant_lien, apres_lien = ordre[ordre.index(b_ref) - 1], ordre[ordre.index(b_ref) + 1]
print(f'A={A_ID} (slide {A_SLIDE + 1}) num={cel_num}/c3 txt={cel_txt}/c4 txt_num={cel_txt_num} ; B={B_ID} (slide {B_SLIDE + 1}) reliée={b_ref}')


def sel_cellule(eid, row, col):
    base = f'.dm-workspace-slide [data-dm-element-id="{eid}"]'
    return f'{base} th[data-dm-col="{col}"]' if row is None else f'{base} td[data-dm-row="{row}"][data-dm-col="{col}"]'


JS_ETAT = """() => {
  const a = document.activeElement;
  return {
    edite: !!a && a.isContentEditable, row: a && a.getAttribute('data-dm-row'), col: a && a.getAttribute('data-dm-col'),
    texte: a && a.isContentEditable ? a.innerText : null,
    panneau: !document.querySelector('[data-ref=panel]').hidden,
    etat: document.querySelector('[data-ref=saveText]').textContent,
    toasts: [...document.querySelectorAll('.dm-workspace-toast')].map(t => t.textContent),
    nbElements: document.querySelectorAll('.dm-workspace-slide .dm-workspace-el').length,
    nbDiapos: document.querySelectorAll('[data-ref=thumbList] .dm-workspace-thumb').length,
  };
}"""

with sync_playwright() as p:
    nav = p.chromium.launch(channel='msedge', headless=True)
    page = nav.new_page(viewport={'width': 1600, 'height': 1000})
    page.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Agent 1 (test)'))")
    erreurs, envois = [], []
    page.on('pageerror', lambda e: erreurs.append(str(e)))
    page.on('console', lambda m: m.type == 'error' and erreurs.append(m.text))
    page.on('request', lambda r: r.method == 'PUT' and r.url.endswith(f'/api/projets/{PID}') and envois.append(r))

    def ouvrir():
        page.goto(f'{BASE}/projets/{PID}')
        page.wait_for_selector('.dm-workspace-slide .dm-workspace-el')

    def aller(i):
        page.locator('[data-ref=thumbList] .dm-workspace-thumb').nth(i).click()
        page.wait_for_timeout(250)

    def etat():
        return page.evaluate(JS_ETAT)

    def texte_cellule(eid, row, col):
        return page.locator(sel_cellule(eid, row, col)).text_content()

    def rect(eid, row, col):
        return page.evaluate("s => { const r = document.querySelector(s).getBoundingClientRect(); return [r.left, r.top, r.width, r.height].map(v => Math.round(v)); }",
                             sel_cellule(eid, row, col))

    ouvrir()
    aller(A_SLIDE)

    # T1 — double-clic sur une cellule numérique : édition de CETTE cellule, géométrie inchangée
    r_avant = rect(A_ID, cel_num, 'c3')
    affiche0 = texte_cellule(A_ID, cel_num, 'c3')
    page.locator(sel_cellule(A_ID, cel_num, 'c3')).dblclick()
    s = etat()
    verifier('T1 double-clic -> édition de la cellule', s['edite'] and s['row'] == cel_num and s['col'] == 'c3', s)
    verifier('T1 texte modifiable = texte affiché', s['texte'] == affiche0, repr(s['texte']))
    verifier('T1 panneau non ouvert', not s['panneau'])
    verifier('T1 géométrie de la cellule inchangée', rect(A_ID, cel_num, 'c3') == r_avant, (r_avant, rect(A_ID, cel_num, 'c3')))

    # T2 — saisie française « 1 234,5 » : nombre 1234.5 dans le modèle, affiché au format de la colonne
    page.keyboard.press('Control+a')
    page.keyboard.type('1 234,5')
    page.keyboard.press('Enter')
    s = etat()
    verifier('T2 Entrée valide la cellule', not s['edite'] and s['etat'] == 'Modifications non enregistrées', s['etat'])
    verifier('T2 affichage au format de la colonne', texte_cellule(A_ID, cel_num, 'c3').replace(' ', ' ') == '1 234,50',
             repr(texte_cellule(A_ID, cel_num, 'c3')))

    # T3 — annuler / rétablir
    page.keyboard.press('Control+z')
    verifier('T3 Ctrl+Z restaure la cellule', texte_cellule(A_ID, cel_num, 'c3') == affiche0)
    page.keyboard.press('Control+y')
    verifier('T3 Ctrl+Y rétablit', texte_cellule(A_ID, cel_num, 'c3').replace(' ', ' ') == '1 234,50')

    # T4 — texte dans une colonne numérique : refusé, valeur conservée, rien ajouté à l'historique
    page.locator(sel_cellule(A_ID, cel_num, 'c3')).dblclick()
    page.keyboard.press('Control+a')
    page.keyboard.type('abc')
    page.keyboard.press('Enter')
    s = etat()
    verifier('T4 saisie non numérique refusée avec message', any('nombre attendu' in t for t in s['toasts']), s['toasts'][-1:])
    verifier('T4 valeur précédente conservée', texte_cellule(A_ID, cel_num, 'c3').replace(' ', ' ') == '1 234,50')

    # T5 — Tab : cellule suivante ; Maj+Tab : précédente ; saisie de texte dans une colonne texte
    page.locator(sel_cellule(A_ID, cel_txt, 'c4')).dblclick()
    page.keyboard.press('Shift+Tab')
    s = etat()
    verifier('T5 Maj+Tab -> cellule précédente', s['edite'] and s['row'] == cel_txt and s['col'] == 'c3', s)
    page.keyboard.press('Tab')
    s = etat()
    verifier('T5 Tab -> cellule suivante', s['edite'] and s['row'] == cel_txt and s['col'] == 'c4', s)
    page.keyboard.press('Control+a')
    page.keyboard.type('Texte modifié')
    page.keyboard.press('Tab')
    s = etat()
    verifier('T5 Tab valide puis passe à c5', s['edite'] and s['col'] == 'c5' and texte_cellule(A_ID, cel_txt, 'c4') == 'Texte modifié', s)
    page.keyboard.press('Escape')

    # T6 — colonne texte contenant un nombre importé : la saisie reste un nombre
    if cel_txt_num:
        page.locator(sel_cellule(A_ID, *cel_txt_num)).dblclick()
        page.keyboard.press('Control+a')
        page.keyboard.type('7,5')
        page.keyboard.press('Enter')

    # T4b — modifier un nombre affiché (séparateur de milliers = espace fine insécable U+202F)
    r3 = next(r['rowKey'] for r in rows if r['rowKey'] != cel_num and isinstance(r['cells']['c3']['value'], (int, float))
              and abs(r['cells']['c3']['value']) >= 1000)
    v3 = next(r for r in rows if r['rowKey'] == r3)['cells']['c3']['value']
    page.locator(sel_cellule(A_ID, r3, 'c3')).dblclick()
    page.keyboard.press('End')
    page.keyboard.type('9')
    page.keyboard.press('Enter')

    # T7 — vider une cellule : '' (cellule volontairement vide), pas « Non renseigné »
    r2 = next(r['rowKey'] for r in rows if r['rowKey'] != cel_num and isinstance(r['cells']['c6']['value'], (int, float)))
    page.locator(sel_cellule(A_ID, r2, 'c6')).dblclick()
    page.keyboard.press('Control+a')
    page.keyboard.press('Delete')
    page.keyboard.press('Enter')
    verifier('T7 cellule vidée', texte_cellule(A_ID, r2, 'c6') == '')

    # T8 — en-tête de colonne
    if A0['style'].get('showHeader', True):
        page.locator(sel_cellule(A_ID, None, 'c1')).dblclick()
        page.keyboard.press('Control+a')
        page.keyboard.type('En-tête test')
        page.keyboard.press('Enter')
        verifier('T8 en-tête modifié', texte_cellule(A_ID, None, 'c1') == 'En-tête test')

    # T9 — collage multiligne : une seule ligne dans la cellule
    page.locator(sel_cellule(A_ID, cel_txt, 'c5')).dblclick()
    page.keyboard.press('Control+a')
    page.evaluate("""() => { const dt = new DataTransfer(); dt.setData('text/plain', 'ligne A\\nligne B');
      document.activeElement.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true})); }""")
    s = etat()
    verifier('T9 collage multiligne -> une ligne', s['texte'] == 'ligne A ligne B', repr(s['texte']))

    # T10 — raccourcis isolés pendant l'édition d'une cellule
    s0 = etat()
    for touche in ['Delete', 'Control+d', 'Control+m', 'ArrowLeft']:
        page.keyboard.press(touche)
    s = etat()
    verifier('T10 Suppr/Ctrl+D/Ctrl+M/flèches ne touchent pas la slide',
             s['edite'] and s['nbElements'] == s0['nbElements'] and s['nbDiapos'] == s0['nbDiapos'], s)
    page.keyboard.press('Escape')

    # T11 — lot « tableaux comme Excel » : F2 rouvre la CELLULE ACTIVE (celle qui vient d'être saisie) ; sur le TABLEAU
    # ENTIER (Alt + clic depuis TASK 12), F2 ouvre la première cellule modifiable, comme avant
    active = tuple(page.evaluate("() => { const c = document.querySelector('.dm-workspace-cell--active'); "
                                 "return c ? [c.getAttribute('data-dm-row'), c.getAttribute('data-dm-col')] : [null, null]; }"))
    page.keyboard.press('F2')
    s = etat()
    verifier('T11a F2 -> cellule active', s['edite'] and (s['row'], s['col']) == active, s)
    page.keyboard.press('Escape')
    page.locator(f".dm-workspace-slide [data-dm-element-id='{A_ID}'] td").first.click(modifiers=['Alt'])   # tableau entier
    page.keyboard.press('F2')
    s = etat()
    premier = (None, 'c1') if A0['style'].get('showHeader', True) else (rows[0]['rowKey'], 'c1')
    verifier('T11 F2 -> première cellule', s['edite'] and (s['row'], s['col']) == premier, s)
    page.keyboard.press('Escape')

    # T12 — Ctrl+S pendant l'édition d'une cellule : enregistré sur le serveur
    page.locator(sel_cellule(A_ID, cel_num, 'c7')).dblclick()
    page.keyboard.press('Control+a')
    page.keyboard.type('42')
    n = len(envois)
    page.keyboard.press('Control+s')
    page.wait_for_timeout(1500)
    verifier('T12 Ctrl+S en édition enregistre', len(envois) > n and not etat()['edite'])

    # T13 — JSON serveur : valeurs, types, liaisons intactes, rien d'autre modifié
    enr = lire_projet()
    A1 = element(enr, A_ID)
    cel = lambda r, k: next(x for x in A1['content']['rows'] if x['rowKey'] == r)['cells'][k]
    verifier('T13 nombre français -> 1234.5', cel(cel_num, 'c3')['value'] == 1234.5, cel(cel_num, 'c3'))
    verifier('T13 texte -> chaîne', cel(cel_txt, 'c4')['value'] == 'Texte modifié')
    verifier('T13 collage multiligne enregistré sur une ligne', cel(cel_txt, 'c5')['value'] == 'ligne A ligne B', cel(cel_txt, 'c5'))
    if cel_txt_num:
        verifier('T13 colonne texte : nombre gardé numérique', cel(*cel_txt_num)['value'] == 7.5, cel(*cel_txt_num))
    verifier('T13 nombre affiché modifié (U+202F) -> valeur exacte', abs(cel(r3, 'c3')['value'] - (v3 + 0.009)) < 1e-9, (v3, cel(r3, 'c3')))
    verifier('T13 cellule vidée -> ""', cel(r2, 'c6')['value'] == '', cel(r2, 'c6'))
    verifier('T13 Ctrl+S -> 42', cel(cel_num, 'c7')['value'] == 42, cel(cel_num, 'c7'))
    verifier('T13 liaisons des cellules conservées',
             all(cel(r['rowKey'], k)['bindingId'] == c['bindingId'] for r in rows for k, c in r['cells'].items()))
    verifier('T13 liste des liaisons inchangée', A1['bindings'] == A0['bindings'])
    attendus = {(cel_num, 'c3'), (r3, 'c3'), (cel_txt, 'c4'), (cel_txt, 'c5'), (r2, 'c6'), (cel_num, 'c7')} | ({cel_txt_num} if cel_txt_num else set())
    autres = [(r['rowKey'], k) for r in rows for k, c in r['cells'].items()
              if (r['rowKey'], k) not in attendus and cel(r['rowKey'], k) != c]
    verifier('T13 aucune autre cellule modifiée', not autres, autres[:5])
    a0, a1 = copy.deepcopy(A0), copy.deepcopy(A1)
    for x in (a0, a1):
        x['content']['rows'] = None
        for c in x['content']['columns']:
            c['header'] = None if c['columnKey'] == 'c1' else c['header']
    verifier('T13 reste du tableau inchangé (style, position, colonnes)', a0 == a1)
    autres_el = [e['elementId'] for s_ in ORIGINE['slides'] for e in s_['elements']
                 if e['elementId'] != A_ID and element(enr, e['elementId']) != e]
    verifier('T13 aucun autre élément du projet modifié', not autres_el, autres_el[:5])

    # T14 — cellule reliée à une série : jamais modifiée à la main, Tab la saute
    aller(B_SLIDE)
    b_texte = texte_cellule(B_ID, *b_ref)
    page.locator(sel_cellule(B_ID, *b_ref)).dblclick()
    s = etat()
    verifier('T14 cellule reliée : pas d\'édition', not s['edite'], s)
    verifier('T14 message + panneau Données', any('reliée à une donnée' in t for t in s['toasts']) and s['panneau'], s['toasts'][-1:])
    page.locator('[data-ref=btnPanelClose]').click()
    page.locator(sel_cellule(B_ID, *avant_lien)).dblclick()
    page.keyboard.press('Tab')
    s = etat()
    verifier('T14 Tab saute la cellule reliée', s['edite'] and (s['row'], s['col']) == apres_lien, (s['row'], s['col'], apres_lien))
    page.keyboard.press('Escape')
    verifier('T14 valeur reliée inchangée', texte_cellule(B_ID, *b_ref) == b_texte)

    # T6 — colonne texte contenant un nombre importé (autre tableau) : la saisie reste un nombre
    C = next(((i, e, r['rowKey'], k) for i, s_ in enumerate(ORIGINE['slides']) for e in s_['elements'] if e['kind'] == 'table'
              for r in e['content']['rows'] for k, c in r['cells'].items()
              if e['style']['columnStyles'][k]['format']['kind'] == 'text' and isinstance(c['value'], (int, float))), None)
    verifier('T6 tableau importé avec nombre en colonne texte trouvé', C)
    if C:
        aller(C[0])
        page.locator(sel_cellule(C[1]['elementId'], C[2], C[3])).dblclick()
        page.keyboard.press('Control+a')
        page.keyboard.type('7,5')
        page.keyboard.press('Enter')
        page.keyboard.press('Control+s')
        page.wait_for_timeout(1000)
        c1 = next(r for r in element(lire_projet(), C[1]['elementId'])['content']['rows'] if r['rowKey'] == C[2])['cells'][C[3]]
        verifier('T6 colonne texte : nombre gardé numérique (7.5)', c1['value'] == 7.5, (C[0] + 1, C[1]['elementId'], C[2], C[3], c1))

    # T15 — rechargement
    page.keyboard.press('Control+s')
    page.wait_for_timeout(1000)
    ouvrir()
    aller(A_SLIDE)
    verifier('T15 rechargement : valeurs persistantes',
             texte_cellule(A_ID, cel_num, 'c3').replace(' ', ' ') == '1 234,50' and texte_cellule(A_ID, cel_txt, 'c4') == 'Texte modifié')
    verifier('T15 liaison fictive toujours en place', element(lire_projet(), B_ID)['bindings'][0]['seriesId'] == SERIE['seriesId'])
    erreurs = [x for x in erreurs if '502 (Bad Gateway)' not in x]   # DataLoader absent en local
    verifier('T16 aucune erreur JavaScript', not erreurs, erreurs[:3])
    nav.close()

echec = [n for n, ok in resultats if not ok]
print(f'\n{len(resultats) - len(echec)}/{len(resultats)} vérifications réussies')
sys.exit(1 if echec else 0)
