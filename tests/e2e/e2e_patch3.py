"""TASK 01 / PATCH 3 — feuille de données des graphiques, testée dans Edge sur le vrai serveur Trame.

Usage : python e2e_patch3.py <dossier data du serveur> <dossier data intact>
Projet « 6 - MODELE FUND_H » (29 graphiques importés d'un vrai .pptx), remis à l'état d'origine avant l'exécution.
Fixture (copie de travail uniquement) : la série s2 du graphique el-70c647362e02 est reliée à une série fictive.
"""
import copy
import json
import sys
import time
from pathlib import Path
from urllib.request import urlopen

from playwright.sync_api import TimeoutError as DelaiDepasse, sync_playwright

from comparaisons_poc2 import elements_differents, migrer_elements

BASE = 'http://127.0.0.1:7031'
PID = 'prj-c77e3924454c'
DATA, INTACT = Path(sys.argv[1]), Path(sys.argv[2])
SERIE = {'seriesId': 'TEST|FICTIF|PX_LAST', 'universeId': 'TEST'}

fixture = json.loads((INTACT / 'projets' / f'{PID}.json').read_text(encoding='utf-8'))
charts = [(i, e) for i, s in enumerate(fixture['slides']) for e in s['elements'] if e['kind'] == 'chart']
par_id = {e['elementId']: (i, e) for i, e in charts}
LIE = par_id['el-70c647362e02'][1]
lien_s2 = next(s['bindingId'] for s in LIE['content']['series'] if s['seriesKey'] == 's2')
next(b for b in LIE['bindings'] if b['bindingId'] == lien_s2).update(SERIE)
(DATA / 'projets' / f'{PID}.json').write_text(json.dumps(fixture, ensure_ascii=False), encoding='utf-8')
ORIGINE = copy.deepcopy(fixture)

C1, GROS, DECALE, DOUBLON = 'el-b446c2af05b7', 'el-8f87236a8d2f', 'el-8994ce0380dc', 'el-d0d73f88786b'
resultats = []


def verifier(nom, condition, detail=''):
    resultats.append((nom, bool(condition)))
    print(('PASS ' if condition else 'FAIL ') + nom + (f'  [{detail}]' if detail else ''), flush=True)


def lire_projet():
    with urlopen(f'{BASE}/api/projets/{PID}') as r:
        return json.load(r)


def element(projet, eid):
    return next(e for s in projet['slides'] for e in s['elements'] if e['elementId'] == eid)


def sans_series(e):
    x = copy.deepcopy(e)
    x['content']['series'] = [{k: v for k, v in s.items() if k not in ('cachedPoints', 'label')} for s in x['content']['series']]
    return x


def ytxt(y):
    return repr(float(y)).rstrip('0').rstrip('.').replace('.', ',') if isinstance(y, float) else str(y)


# poc-2 : le serveur migre à la lecture. Référence de T9 = le fichier poc-1 migré par la règle du contrat (calculée ici,
# indépendamment du serveur) ; T0 vérifie que le serveur sert exactement cela avant toute action du test.
MIGRE = migrer_elements(ORIGINE)
SERVI = {e['elementId']: e for s_ in lire_projet()['slides'] for e in s_['elements']}
verifier('T0 projet servi = fichier poc-1 + paragraphes migrés, sans autre écart', set(SERVI) == set(MIGRE) and not elements_differents(MIGRE, SERVI),
         elements_differents(MIGRE, SERVI)[:5])


with sync_playwright() as p:
    nav = p.chromium.launch(channel='msedge', headless=True)
    page = nav.new_page(viewport={'width': 1600, 'height': 1000})
    page.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Agent 1 (test)'))")
    erreurs = []
    page.on('pageerror', lambda e: erreurs.append(str(e)))
    page.on('console', lambda m: m.type == 'error' and erreurs.append(m.text))

    def ouvrir_projet():
        page.goto(f'{BASE}/projets/{PID}')
        page.wait_for_selector('.dm-workspace-slide .dm-workspace-el')

    def etat():
        return page.evaluate("() => ({etat: document.querySelector('[data-ref=saveText]').textContent, "
                             "annuler: !document.querySelector('[data-ref=btnUndo]').disabled, "
                             "feuille: !!document.querySelector('.dm-workspace-dialog--sheet'), "
                             "statut: (document.querySelector('.dm-workspace-sheet__status') || {}).textContent || '', "
                             "nbElements: document.querySelectorAll('.dm-workspace-slide .dm-workspace-el').length, "
                             "nbDiapos: document.querySelectorAll('[data-ref=thumbList] .dm-workspace-thumb').length})")

    def attendre_enregistre(delai=15000):
        """Attend l'état réel « Enregistré » (le serveur a répondu) au lieu d'un délai fixe."""
        try:
            page.wait_for_function("() => document.querySelector('[data-ref=saveText]').textContent.startsWith('Enregistré')", timeout=delai)
        except DelaiDepasse:
            pass   # la vérification qui suit échoue avec l'état affiché

    def ouvrir_feuille(eid):
        i, _ = par_id[eid]
        page.locator('[data-ref=thumbList] .dm-workspace-thumb').nth(i).click()
        page.wait_for_timeout(150)
        page.focus(f'.dm-workspace-slide [data-dm-element-id="{eid}"]')   # le focus sélectionne (un clic peut toucher un élément au-dessus)
        t0 = time.time()
        page.keyboard.press('F2')
        page.wait_for_selector('.dm-workspace-dialog--sheet .dm-workspace-sheet__table tbody tr', timeout=20000)
        return time.time() - t0

    def fermee():
        try:   # la feuille se retire par un fondu de 180 ms
            page.wait_for_selector('.dm-workspace-dialog--sheet', state='detached', timeout=2000)
            return True
        except Exception:
            return False

    def case(r, c):
        return page.locator(f'.dm-workspace-sheet__table [data-r="{r}"][data-c="{c}"]')

    def appliquer():
        page.locator('.dm-workspace-dialog--sheet button', has_text='Appliquer').click()
        page.wait_for_selector('.dm-workspace-dialog--sheet', state='detached', timeout=5000)

    def saisir(r, c, texte):
        case(r, c).click()
        page.keyboard.type(texte)
        page.keyboard.press('Enter')

    ouvrir_projet()

    # T1 — ouvrir puis appliquer SANS modification les 29 graphiques : aucune écriture, aucune erreur
    durees = {}
    for i, el in charts:
        durees[el['elementId']] = ouvrir_feuille(el['elementId'])
        appliquer()
    s = etat()
    verifier(f'T1 {len(charts)} graphiques ouverts/appliqués sans modification : rien écrit', s['etat'] == 'Aucune modification' and not s['annuler'], s)
    lent = max(durees, key=durees.get)
    nb_pts = max(len(se['cachedPoints']) for se in par_id[lent][1]['content']['series'])
    verifier('T1 ouverture la plus lente < 5 s', durees[lent] < 5, f'{lent} : {durees[lent]:.2f} s pour {nb_pts} lignes')

    # T2 — grand graphique : 7301 lignes affichées
    ouvrir_feuille(GROS)
    n = page.locator('.dm-workspace-sheet__table tbody tr').count()
    verifier('T2 7301 lignes dans la feuille', n == 7301, n)
    page.keyboard.press('Escape')
    verifier('T2 Échap sans modification ferme la feuille', fermee())

    # T3 — C1 : affichage, saisies, erreurs, catégories, lignes, nom de série
    c1 = par_id[C1][1]
    s1, s2 = (copy.deepcopy(se['cachedPoints']) for se in c1['content']['series'])
    ouvrir_feuille(C1)
    verifier('T3 valeur affichée sans arrondi', case(0, 0).text_content() == ytxt(s1[0]['y']), (case(0, 0).text_content(), s1[0]['y']))
    saisir(0, 0, '5,5')
    case(1, 1).dblclick()
    page.keyboard.press('Control+a')
    page.keyboard.type('2,25')
    page.keyboard.press('Enter')
    case(5, 0).dblclick()
    page.keyboard.press('Control+a')
    page.keyboard.type('abc')
    page.keyboard.press('Enter')
    s = etat()
    verifier('T3 saisie non numérique refusée, case restée ouverte', 'nombre attendu' in s['statut'] and page.locator('.dm-workspace-sheet__input').count() == 1, s['statut'])
    page.keyboard.press('Escape')
    verifier('T3 Échap annule la case seule', case(5, 0).text_content() == ytxt(s1[5]['y']) and etat()['feuille'])
    case(4, 0).click()
    page.keyboard.press('Delete')
    verifier('T3 Suppr vide la case', case(4, 0).text_content() == '')
    for touche in ['Control+d', 'Control+m']:
        page.keyboard.press(touche)
    s = etat()
    verifier('T3 Ctrl+D / Ctrl+M sans effet sur la slide', s['feuille'] and s['nbDiapos'] == len(fixture['slides']), s)
    case(-1, 1).dblclick()
    page.keyboard.press('Control+a')
    page.keyboard.type('Série renommée')
    page.keyboard.press('Enter')
    case(3, -1).dblclick()
    page.keyboard.press('Control+a')
    page.keyboard.type('RENOMMÉ')
    page.keyboard.press('Enter')
    case(2, 0).click()
    page.locator('.dm-workspace-dialog--sheet button', has_text='Supprimer la ligne').click()
    case(16, 0).click()
    page.locator('.dm-workspace-dialog--sheet button', has_text='Ajouter une ligne').click()
    page.keyboard.type('NEW')
    page.keyboard.press('Tab')
    page.keyboard.type('7')
    page.keyboard.press('Enter')
    verifier('T3 ligne ajoutée', page.locator('.dm-workspace-sheet__table tbody tr').count() == 18)
    appliquer()
    verifier('T3 appliqué : une seule modification annulable', etat()['annuler'] and etat()['etat'] == 'Modifications non enregistrées')

    # attendu, calculé à part depuis les données d'origine (lignes communes aux 2 séries, sans doublon)
    lignes = [{'x': a['x'], 'v': [a['y'], b['y']]} for a, b in zip(s1, s2)]
    lignes[0]['v'][0] = 5.5
    lignes[1]['v'][1] = 2.25
    lignes[4]['v'][0] = None
    lignes[3]['x'] = 'RENOMMÉ'
    del lignes[2]
    lignes.append({'x': 'NEW', 'v': [7, None]})
    att1 = [{'x': l['x'], 'y': l['v'][0]} for l in lignes if l['v'][0] is not None]
    att2 = [{'x': l['x'], 'y': l['v'][1]} for l in lignes if l['v'][1] is not None]

    # T4 — annuler / rétablir (toute la feuille en une fois)
    page.keyboard.press('Control+z')
    ouvrir_feuille(C1)
    verifier('T4 Ctrl+Z : données d\'origine', case(0, 0).text_content() == ytxt(s1[0]['y']) and page.locator('.dm-workspace-sheet__table tbody tr').count() == 18)
    page.keyboard.press('Escape')
    page.keyboard.press('Control+y')
    ouvrir_feuille(C1)
    verifier('T4 Ctrl+Y : données modifiées', case(0, 0).text_content() == '5,5' and case(-1, 1).text_content() == 'Série renommée')
    page.keyboard.press('Escape')

    # T5 — série reliée (fixture) : lecture seule, catégories figées, l'autre série reste modifiable
    ouvrir_feuille(LIE['elementId'])
    gris = page.locator('.dm-workspace-sheet__table td[data-c="1"].dm-workspace-sheet__bound').count()
    verifier('T5 colonne reliée grisée + cadenas', gris == len(LIE['content']['series'][1]['cachedPoints']) and
             page.locator('.dm-workspace-sheet__table th[data-c="1"] svg').count() == 1, gris)
    verifier('T5 ajout / suppression de lignes désactivés',
             page.locator('.dm-workspace-dialog--sheet button', has_text='Ajouter une ligne').is_disabled() and
             page.locator('.dm-workspace-dialog--sheet button', has_text='Supprimer la ligne').is_disabled())
    (DATA.parent / 'captures').mkdir(exist_ok=True)
    page.screenshot(path=str(DATA.parent / 'captures' / 'p3_feuille_serie_reliee.png'))
    case(0, 1).dblclick()
    s = etat()
    verifier('T5 case reliée : pas de saisie, message', page.locator('.dm-workspace-sheet__input').count() == 0 and 'reliée' in s['statut'], s['statut'])
    case(0, -1).dblclick()
    verifier('T5 catégorie figée', page.locator('.dm-workspace-sheet__input').count() == 0 and 'Catégories fixées' in etat()['statut'])
    saisir(0, 0, '9')
    appliquer()

    # T6 — séries désalignées (72 / 73 points) : Échap deux fois abandonne, puis une modification ciblée
    ouvrir_feuille(DECALE)
    saisir(0, 0, '123')
    page.keyboard.press('Escape')
    s = etat()
    verifier('T6 1er Échap : avertissement, feuille ouverte', s['feuille'] and 'non appliquées' in s['statut'], s['statut'])
    page.keyboard.press('Escape')
    verifier('T6 2e Échap : abandon', fermee())
    ouvrir_feuille(DECALE)
    saisir(0, 0, '1,5')
    appliquer()

    # T7 — catégories en double : « Annuler » ne change rien ; la modification touche le bon point
    dbl = par_id[DOUBLON][1]['content']['series'][0]['cachedPoints']
    rang = [k for k, pt in enumerate(dbl) if pt['x'] == dbl[1]['x']][1]   # 2e occurrence d'une catégorie répétée
    ouvrir_feuille(DOUBLON)
    saisir(rang, 0, '42')
    page.locator('.dm-workspace-dialog--sheet button', has_text='Annuler').click()
    ouvrir_feuille(DOUBLON)
    verifier('T7 « Annuler » n\'a rien appliqué', case(rang, 0).text_content() == ytxt(dbl[rang]['y']))
    saisir(rang, 0, '99')
    # T8 — Ctrl+S dans la feuille : applique puis enregistre
    page.keyboard.press('Control+s')
    attendre_enregistre()
    verifier('T8 Ctrl+S : feuille appliquée et présentation enregistrée', fermee() and etat()['etat'].startswith('Enregistré'), etat()['etat'])

    # T9 — JSON relu sur le serveur
    enr = lire_projet()
    e1 = element(enr, C1)
    verifier('T9 C1 série 1 = attendu', e1['content']['series'][0]['cachedPoints'] == att1)
    verifier('T9 C1 série 2 = attendu', e1['content']['series'][1]['cachedPoints'] == att2)
    verifier('T9 C1 nom de série modifié', e1['content']['series'][1]['label'] == 'Série renommée' and e1['content']['series'][0]['label'] == c1['content']['series'][0]['label'])
    verifier('T9 C1 styles, axes, couleurs, liaisons, position inchangés', sans_series(e1) == sans_series(c1))
    el_lie = element(enr, LIE['elementId'])
    verifier('T9 série reliée intacte', el_lie['content']['series'][1] == LIE['content']['series'][1] and el_lie['bindings'] == LIE['bindings'])
    att_lie = copy.deepcopy(LIE['content']['series'][0]['cachedPoints'])
    att_lie[0]['y'] = 9
    verifier('T9 série non reliée du même graphique modifiée', el_lie['content']['series'][0]['cachedPoints'] == att_lie)
    ed = element(enr, DECALE)
    att_d = copy.deepcopy(par_id[DECALE][1]['content']['series'][0]['cachedPoints'])
    att_d[0]['y'] = 1.5
    verifier('T9 séries désalignées : seule la valeur visée change',
             ed['content']['series'][0]['cachedPoints'] == att_d and ed['content']['series'][1] == par_id[DECALE][1]['content']['series'][1])
    att_dbl = copy.deepcopy(dbl)
    att_dbl[rang]['y'] = 99
    verifier('T9 catégorie en double : le bon point modifié', element(enr, DOUBLON)['content']['series'][0]['cachedPoints'] == att_dbl)
    touches = {C1, LIE['elementId'], DECALE, DOUBLON}
    enr_elements = {e['elementId']: e for s_ in enr['slides'] for e in s_['elements']}
    autres = elements_differents(MIGRE, enr_elements, ignorer=touches)
    verifier('T9 aucun autre élément du projet modifié (référence : projet migré)', not autres and set(enr_elements) == set(MIGRE), autres[:5])
    for eid in touches:
        if sans_series(element(enr, eid)) != sans_series(par_id[eid][1]):
            verifier(f'T9 {eid} : style/axes/liaisons inchangés', False)

    # T10 — rechargement
    ouvrir_projet()
    ouvrir_feuille(C1)
    verifier('T10 rechargement : données persistantes', case(0, 0).text_content() == '5,5' and case(17, -1).text_content() == 'NEW')   # 17 lignes après suppression + la ligne ajoutée
    page.keyboard.press('Escape')
    fermee()

    # T12 — catégories datées (axe de dates) : saisie JJ/MM/AAAA, date impossible refusée
    DATE = 'el-05d07720d2d8'
    d0 = par_id[DATE][1]
    ouvrir_feuille(DATE)
    case(0, -1).dblclick()
    page.keyboard.press('Control+a')
    page.keyboard.type('32/01/2026')
    page.keyboard.press('Enter')
    verifier('T12 date impossible refusée', 'date attendue' in etat()['statut'] and page.locator('.dm-workspace-sheet__input').count() == 1, etat()['statut'])
    page.keyboard.press('Control+a')
    page.keyboard.type('15/01/2026')
    page.keyboard.press('Enter')
    verifier('T12 date affichée JJ/MM/AAAA', case(0, -1).text_content() == '15/01/2026', case(0, -1).text_content())
    appliquer()
    page.keyboard.press('Control+s')
    attendre_enregistre()
    ed = element(lire_projet(), DATE)
    att = [copy.deepcopy(se['cachedPoints']) for se in d0['content']['series']]
    for pts in att:
        pts[0]['x'] = '2026-01-15'
    verifier('T12 catégorie datée renommée dans les 2 séries (ISO)', [se['cachedPoints'] for se in ed['content']['series']] == att)
    verifier('T12 styles, axes, liaisons inchangés', sans_series(ed) == sans_series(d0))
    erreurs = [x for x in erreurs if '502 (Bad Gateway)' not in x]   # DataLoader absent en local
    verifier('T11 aucune erreur JavaScript', not erreurs, erreurs[:3])
    nav.close()

echec = [n for n, ok in resultats if not ok]
print(f'\n{len(resultats) - len(echec)}/{len(resultats)} vérifications réussies')
sys.exit(1 if echec else 0)
