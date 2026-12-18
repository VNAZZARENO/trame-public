"""TASK 01 / PATCH 1 — édition directe du texte, testée dans Edge sur le vrai serveur Trame.

Usage : python e2e_patch1.py <dossier data du serveur> <dossier data intact> [dossier captures]
Le projet testé est remis à son état d'origine avant chaque exécution.
"""
import copy
import json
import re
import shutil
import sys
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import sync_playwright

from comparaisons_poc2 import elements_differents, remplacer_premier

BASE = 'http://127.0.0.1:7031'
PID = 'prj-758241a2d47c'          # « 2 - MODELE FUND_A », importé d'un vrai .pptx
DATA, INTACT = Path(sys.argv[1]), Path(sys.argv[2])
CAPTURES = Path(sys.argv[3]) if len(sys.argv) > 3 else None
shutil.copy(INTACT / 'projets' / f'{PID}.json', DATA / 'projets' / f'{PID}.json')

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
diapo1 = ORIGINE['slides'][0]

JS_MOT = """([id, mot]) => {
  const inner = document.querySelector(`.dm-workspace-slide [data-dm-element-id="${id}"] .dm-workspace-text__inner`);
  if (!inner || !inner.firstChild) return null;
  const tn = inner.firstChild, i = tn.data.indexOf(mot);
  if (i < 0) return null;
  const r = document.createRange(); r.setStart(tn, i + 1); r.setEnd(tn, i + mot.length - 1);
  const b = r.getBoundingClientRect(), x = b.left + b.width / 2, y = b.top + b.height / 2;
  const hit = document.elementFromPoint(x, y);
  return {x, y, ok: !!hit && !!hit.closest(`[data-dm-element-id="${id}"]`)};
}"""
JS_ETAT = """(id) => {
  const node = document.querySelector(`.dm-workspace-slide [data-dm-element-id="${id}"]`);
  const inner = node && node.querySelector('.dm-workspace-text__inner');
  return {
    edition: !!inner && inner.isContentEditable,
    focus: !!inner && document.activeElement === inner,
    selection: String(getSelection()),
    texte: inner ? inner.innerText : null,
    balises: inner ? inner.querySelectorAll('*:not(br)').length : -1,
    // étape 5 : en édition, seuls les blocs de paragraphe et les passages du modèle ; aucune balise venue d'ailleurs
    etrangeres: inner ? inner.querySelectorAll('*:not(br):not(.dm-workspace-tp):not(.dm-workspace-tr)').length : -1,
    passages: inner ? [...inner.querySelectorAll('.dm-workspace-tr')].filter(n => n.textContent)
      .map(n => [getComputedStyle(n).fontWeight, getComputedStyle(n).fontStyle]) : [],
    cadre: !!node && node.classList.contains('dm-workspace-el--editing'),
    panneau: !document.querySelector('[data-ref=panel]').hidden,
    etat: document.querySelector('[data-ref=saveText]').textContent,
    annuler: !document.querySelector('[data-ref=btnUndo]').disabled,
    nbDiapos: document.querySelectorAll('[data-ref=thumbList] .dm-workspace-thumb').length,
    nbElements: document.querySelectorAll('.dm-workspace-slide .dm-workspace-el').length,
    toasts: [...document.querySelectorAll('.dm-workspace-toast')].map(t => t.textContent),
  };
}"""

with sync_playwright() as p:
    nav = p.chromium.launch(channel='msedge', headless=True)
    page = nav.new_page(viewport={'width': 1600, 'height': 1000})
    page.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Agent 1 (test)'))")
    # modèle en mémoire : dernière valeur écrite par le Workspace pour chaque élément (événement dm:element:change)
    page.add_init_script("window.__ecrit = {}; document.addEventListener('dm:element:change', e => { "
                         "window.__ecrit[e.detail.elementId + ' ' + e.detail.path] = e.detail.value; });")
    erreurs, envois = [], []
    page.on('pageerror', lambda e: erreurs.append(str(e)))
    page.on('console', lambda m: m.type == 'error' and erreurs.append(m.text))
    page.on('request', lambda r: r.method == 'PUT' and r.url.endswith(f'/api/projets/{PID}') and envois.append(r))

    def ouvrir():
        page.goto(f'{BASE}/projets/{PID}')
        page.wait_for_selector('.dm-workspace-slide .dm-workspace-el--text')

    def etat(id_):
        return page.evaluate(JS_ETAT, id_)

    ouvrir()

    # cible : texte non verrouillé de la slide 1, dont un mot d'au moins 5 lettres est visible au premier plan
    cible = mot = point = None
    for e in diapo1['elements']:
        if e['kind'] != 'text' or e['locked'] or (e['layout'].get('rotation') or 0):
            continue
        for m in re.findall(r'[A-Za-zÀ-ÿ]{5,}', e['content']['text']):
            pt = page.evaluate(JS_MOT, [e['elementId'], m])
            if pt and pt['ok']:
                cible, mot, point = e, m, pt
                break
        if cible:
            break
    assert cible, 'aucun texte cliquable trouvé sur la slide 1'
    ID, TEXTE0 = cible['elementId'], cible['content']['text']
    print(f'Cible : {ID} — mot « {mot} » — texte « {TEXTE0[:60]} »')

    # T1 — double-clic sur un mot : édition sur place, mot sélectionné, pas de panneau
    page.mouse.dblclick(point['x'], point['y'])
    s = etat(ID)
    verifier('T1 double-clic -> édition sur place', s['edition'] and s['focus'], s)
    verifier('T1 mot cliqué sélectionné', s['selection'] == mot, repr(s['selection']))
    verifier('T1 panneau non ouvert', not s['panneau'])
    verifier('T1 cadre d\'édition', s['cadre'])
    if CAPTURES:
        page.screenshot(path=str(CAPTURES / 'p1_edition.png'))

    # T2 — frappe puis Échap : modèle et miniature à jour
    page.keyboard.type('ESSAI')
    page.keyboard.press('Escape')
    attendu = TEXTE0.replace(mot, 'ESSAI', 1)
    s = etat(ID)
    verifier('T2 Échap valide le texte', not s['edition'] and s['texte'] == attendu, repr(s['texte'][:60]))
    verifier('T2 modification signalée', s['etat'] == 'Modifications non enregistrées', s['etat'])
    vignette = page.evaluate("() => document.querySelector('[data-ref=thumbList] .dm-workspace-thumb').textContent")
    verifier('T2 miniature à jour', 'ESSAI' in vignette)

    # T3 — annuler / rétablir
    page.keyboard.press('Control+z')
    verifier('T3 Ctrl+Z restaure le texte', etat(ID)['texte'] == TEXTE0)
    page.keyboard.press('Control+y')
    verifier('T3 Ctrl+Y rétablit', etat(ID)['texte'] == attendu)

    # T4 — Entrée sur le texte sélectionné : édition, tout le texte sélectionné
    page.keyboard.press('Enter')
    s = etat(ID)
    verifier('T4 Entrée -> édition (texte)', s['edition'] and not s['panneau'], s)
    verifier('T4 tout le texte sélectionné', s['selection'].strip() == attendu.strip(), repr(s['selection'][:40]))

    # T5 — retour à la ligne dans le texte, puis Ctrl+S pendant l'édition
    page.keyboard.press('Control+End')
    page.keyboard.press('Enter')
    page.keyboard.type('Ligne 2')
    n_envois = len(envois)
    page.keyboard.press('Control+s')
    page.wait_for_timeout(1500)
    s = etat(ID)
    verifier('T5 Ctrl+S en édition enregistre sur le serveur', len(envois) > n_envois)
    verifier('T5 Ctrl+S termine l\'édition', not s['edition'])
    attendu = attendu + '\nLigne 2'
    enregistre = lire_projet()
    verifier('T5 JSON serveur : texte attendu', elements(enregistre)[ID]['content']['text'] == attendu,
             repr(elements(enregistre)[ID]['content']['text'][-30:]))

    # T6 — aucun autre élément ni aucun style modifié. poc-2 : content.paragraphs suit le texte ; on calcule les
    # paragraphes ATTENDUS (mot remplacé dans son passage, puis un paragraphe « Ligne 2 » qui reprend les réglages et le
    # style du dernier passage) au lieu de les ignorer : tout autre changement de la cible reste détecté.
    avant, apres = elements(ORIGINE), elements(enregistre)
    cible = copy.deepcopy(avant[ID])
    paras = remplacer_premier(cible['content']['paragraphs'], mot, 'ESSAI')
    nouveau = {k: copy.deepcopy(v) for k, v in paras[-1].items() if k != 'runs'}
    nouveau['runs'] = [{'text': 'Ligne 2', 'style': copy.deepcopy(paras[-1]['runs'][-1]['style'])}]
    cible['content']['paragraphs'] = paras + [nouveau]
    cible['content']['text'] = attendu
    difference = elements_differents({**avant, ID: cible}, apres)
    verifier('T6 seuls content.text et content.paragraphs de la cible ont changé, comme attendu',
             not difference and set(avant) == set(apres), difference[:5])
    verifier('T6 ordre et nombre de slides identiques',
             [s_['slideId'] for s_ in ORIGINE['slides']] == [s_['slideId'] for s_ in enregistre['slides']])

    # T7 — pendant l'édition, les raccourcis de l'atelier ne réagissent pas
    page.keyboard.press('F2')
    s0 = etat(ID)
    for touche in ['Control+d', 'Control+m', 'Shift+ArrowLeft', 'ArrowRight', 'Control+z']:
        page.keyboard.press(touche)
    s = etat(ID)
    verifier('T7 raccourcis isolés (Ctrl+D, Ctrl+M, flèches, Ctrl+Z)',
             s['edition'] and s['nbDiapos'] == s0['nbDiapos'] and s['nbElements'] == s0['nbElements'], s)
    page.keyboard.press('Escape')
    s = etat(ID)
    verifier('T7 édition sans changement : pas de modification', s['texte'] == attendu and s['etat'] != 'Modifications non enregistrées', s['etat'])

    # T8 — étape 5 (TASK 01) : Ctrl+B / Ctrl+I mettent en forme la sélection (F2 : tout le texte), sans autre balise ;
    # le modèle reçoit des passages en gras italique, le texte ne change pas, et Ctrl+Z rétablit exactement l'état d'avant.
    # (Avant l'étape 5, cette vérification attendait l'inverse : mise en forme partielle refusée avec un message.)
    # bascule comme PowerPoint : gras si tout le texte ne l'est pas déjà, sinon retiré (idem italique)
    zone, runs0 = elements(enregistre)[ID]['style'], [r for q in elements(enregistre)[ID]['content']['paragraphs'] for r in q['runs'] if r['text']]
    def effectif(r, cle):
        return r['style'].get(cle, zone.get(cle)) is True
    gras = not all(effectif(r, 'bold') for r in runs0)
    italique = not all(effectif(r, 'italic') for r in runs0)
    page.keyboard.press('F2')
    page.keyboard.press('Control+b')
    page.keyboard.press('Control+i')
    s = etat(ID)
    verifier("T8 Ctrl+B/I : tout le texte sélectionné basculé à l'écran (gras, italique)",
             s['passages'] and s['etrangeres'] == 0 and all(fw == ('700' if gras else '400') and fs == ('italic' if italique else 'normal')
                                                            for fw, fs in s['passages']), [gras, italique, s['passages'][:3]])
    page.keyboard.press('Escape')
    s = etat(ID)
    ecrit = page.evaluate("k => window.__ecrit[k]", ID + ' content.paragraphs')
    verifier('T8 modèle : passages basculés en gras et italique, texte inchangé',
             s['texte'] == attendu and ecrit and all(effectif(r, 'bold') == gras and effectif(r, 'italic') == italique
                                                    for q in ecrit for r in q['runs'] if r['text'])
             and chr(10).join(''.join(r['text'] for r in q['runs']) for q in ecrit) == attendu, s['etat'])
    verifier('T8 modification signalée', s['etat'] == 'Modifications non enregistrées', s['etat'])
    page.keyboard.press('Control+z')
    s = etat(ID)
    verifier("T8 Ctrl+Z : retour exact à l'état enregistré", s['etat'] != 'Modifications non enregistrées' and s['texte'] == attendu, s['etat'])

    # T9 — collage d'un contenu riche : seul le texte brut entre
    page.keyboard.press('F2')
    page.keyboard.press('Control+End')
    page.evaluate("""() => {
      const dt = new DataTransfer();
      dt.setData('text/html', '<b style="color:red">GRAS</b><img src="x">');
      dt.setData('text/plain', ' COLLÉ');
      document.activeElement.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true}));
    }""")
    s = etat(ID)
    verifier('T9 collage en texte brut', s['texte'].endswith(' COLLÉ') and 'GRAS' not in s['texte'] and s['etrangeres'] == 0,
             repr(s['texte'][-20:]))
    page.keyboard.press('Escape')
    page.keyboard.press('Control+z')
    verifier('T9 Ctrl+Z annule le collage en une fois', etat(ID)['texte'] == attendu)

    # T10 — texte verrouillé (masque) : édition possible comme avec F2 (verrou = position et taille)
    verrou = next((e for e in diapo1['elements'] if e['kind'] == 'text' and e['locked'] and e['content']['text'].strip()), None)
    if verrou:
        page.focus(f'.dm-workspace-slide [data-dm-element-id="{verrou["elementId"]}"]')
        box = page.locator(f'.dm-workspace-slide [data-dm-element-id="{verrou["elementId"]}"] .dm-workspace-text__inner').bounding_box()
        page.mouse.dblclick(box['x'] + 3, box['y'] + box['height'] / 2)
        s = etat(verrou['elementId'])
        verifier('T10 texte verrouillé : édition au double-clic', s['edition'], s['selection'][:20])
        page.keyboard.press('Escape')

    # T11 — graphique : le double-clic ouvre toujours le panneau (tableau : édition des cellules, voir e2e_patch2.py)
    for genre in ('chart',):
        diapo = next((i for i, s_ in enumerate(ORIGINE['slides']) if any(e['kind'] == genre for e in s_['elements'])), None)
        if diapo is None:
            continue
        el = next(e for e in ORIGINE['slides'][diapo]['elements'] if e['kind'] == genre)
        page.locator('[data-ref=thumbList] .dm-workspace-thumb').nth(diapo).click()
        page.locator('[data-ref=btnPanelClose]').click() if etat(ID)['panneau'] else None
        page.wait_for_timeout(300)
        sel = f'.dm-workspace-slide [data-dm-element-id="{el["elementId"]}"]'
        page.locator(sel).dblclick(position={'x': 5, 'y': 5}, force=True)
        page.wait_for_timeout(300)
        verifier(f'T11 double-clic {genre} -> panneau', page.evaluate("() => !document.querySelector('[data-ref=panel]').hidden"))
    page.locator('[data-ref=thumbList] .dm-workspace-thumb').nth(0).click()

    # T12 — rechargement : le texte enregistré revient
    ouvrir()
    page.wait_for_timeout(500)
    verifier('T12 rechargement : texte persistant', etat(ID)['texte'] == attendu)
    erreurs = [x for x in erreurs if '502 (Bad Gateway)' not in x]   # DataLoader absent en local
    verifier('T13 aucune erreur JavaScript', not erreurs, erreurs[:3])
    nav.close()

echec = [n for n, ok in resultats if not ok]
print(f'\n{len(resultats) - len(echec)}/{len(resultats)} vérifications réussies')
sys.exit(1 if echec else 0)
