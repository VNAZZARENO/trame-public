"""TASK 02 — menu contextuel des miniatures : tests de souris dans Edge, sur le vrai serveur Trame.

Usage : python e2e_task02.py <dossier data du serveur> <dossier data intact>
Projet « 2 - MODELE FUND_A » (38 slides importées), remis à l'état d'origine avant l'exécution.

T05.28 (exigence confirmée) : le volet des slides reste FIXE, panneau de droite ouvert ou non ; plus de colonne
compacte dépliée au survol ni d'épinglage pendant le menu. Les contrôles B et C vérifient donc que le volet garde
sa largeur pendant tout le trajet vers la commande, et que le menu reste ouvert et utilisable (objet de TASK 02).
"""
import shutil
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:7031'
PID = 'prj-758241a2d47c'
DATA, INTACT = Path(sys.argv[1]), Path(sys.argv[2])
shutil.copy(INTACT / 'projets' / f'{PID}.json', DATA / 'projets' / f'{PID}.json')
resultats = []


def verifier(nom, condition, detail=''):
    resultats.append((nom, bool(condition)))
    print(('PASS ' if condition else 'FAIL ') + nom + (f'  [{detail}]' if detail else ''), flush=True)


ETAT = """() => { const t = document.querySelector('.dm-workspace-thumbs');
  const menus = [...document.querySelectorAll('.dm-workspace-menu')].filter(m => !m.classList.contains('dm-anim-sortie'));
  return {rail: Math.round(t.getBoundingClientRect().width), epingle: t.classList.contains('dm-workspace-thumbs--menu'),
          menus: menus.length, slides: document.querySelectorAll('[data-ref=thumbList] .dm-workspace-thumb').length,
          panneau: document.querySelector('.dm-workspace-main').classList.contains('dm-workspace-main--panel')}; }"""

with sync_playwright() as p:
    nav = p.chromium.launch(channel='msedge', headless=True)
    page = nav.new_page(viewport={'width': 1600, 'height': 1000})
    page.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Agent 1 (test)'))")
    erreurs = []
    page.on('pageerror', lambda e: erreurs.append(str(e)))
    page.on('console', lambda m: m.type == 'error' and erreurs.append(m.text))
    page.goto(f'{BASE}/projets/{PID}')
    page.wait_for_selector('.dm-workspace-slide .dm-workspace-el')
    etat = lambda: page.evaluate(ETAT)
    thumb = lambda i: page.locator('[data-ref=thumbList] .dm-workspace-thumb').nth(i)
    item = lambda texte: page.locator('.dm-workspace-menu:not(.dm-anim-sortie) .dm-workspace-menu__item', has_text=texte)

    def sur_canevas():
        page.mouse.move(900, 600)
        page.wait_for_timeout(700)

    def clic_droit_miniature(i):
        b = thumb(i).bounding_box()
        page.mouse.move(b['x'] + 20, b['y'] + b['height'] / 2)      # survol (T05.28 : sans effet sur la largeur)
        page.wait_for_timeout(700)
        b = thumb(i).bounding_box()
        x, y = b['x'] + b['width'] * 0.6, b['y'] + b['height'] / 2
        page.mouse.move(x, y)
        page.mouse.click(x, y, button='right')
        page.wait_for_timeout(250)
        return x, y

    def aller_vers(x0, y0, texte, pas=12):
        """Déplacement progressif vers le BOUT DROIT d'une commande (hors de la colonne), largeur relevée à chaque pas."""
        b = item(texte).bounding_box()
        tx, ty = b['x'] + b['width'] - 8, b['y'] + b['height'] / 2
        largeurs = []
        for k in range(1, pas + 1):
            page.mouse.move(x0 + (tx - x0) * k / pas, y0 + (ty - y0) * k / pas)
            page.wait_for_timeout(50)
            largeurs.append(etat()['rail'])
        page.wait_for_timeout(500)
        largeurs.append(etat()['rail'])
        return tx, ty, largeurs

    # --- A. panneau FERMÉ : colonne pleine largeur, comportement inchangé -------------------------------
    s0 = etat()
    x, y = clic_droit_miniature(1)
    tx, ty, larg = aller_vers(x, y, 'Dupliquer la slide')
    verifier('A1 panneau fermé : menu ouvert pendant tout le trajet, colonne inchangée', etat()['menus'] == 1 and set(larg) == {s0['rail']}, larg[-3:])
    page.mouse.click(tx, ty)
    page.wait_for_timeout(400)
    s = etat()
    verifier('A2 « Dupliquer » exécuté, menu fermé, rien d\'épinglé', s['slides'] == s0['slides'] + 1 and s['menus'] == 0 and not s['epingle'], s)

    # --- B. panneau OUVERT : volet fixe (T05.28), même largeur que panneau fermé ------------------------
    page.focus('.dm-workspace-slide .dm-workspace-el--image')
    page.keyboard.press('Enter')                                         # image : ouvre le panneau
    page.wait_for_timeout(500)
    sur_canevas()
    s = etat()
    FIXE = s0['rail']
    verifier('B0 panneau ouvert : volet fixe, même largeur que panneau fermé', s['panneau'] and s['rail'] == FIXE and not s['epingle'], s)
    b = thumb(3).bounding_box()
    page.mouse.move(b['x'] + 20, b['y'] + 10)
    page.wait_for_timeout(700)
    verifier('B1 survol : ni dépliage ni recouvrement de la slide', etat()['rail'] == FIXE and not etat()['epingle'], etat()['rail'])
    sur_canevas()
    verifier('B2 souris sortie : largeur inchangée', etat()['rail'] == FIXE)

    x, y = clic_droit_miniature(4)
    s = etat()
    verifier('B3 clic droit : menu ouvert, volet inchangé', s['menus'] == 1 and not s['epingle'] and s['rail'] == FIXE, s)
    tx, ty, larg = aller_vers(x, y, 'Dupliquer la slide')
    verifier('B4 trajet vers la commande : largeur du volet inchangée à chaque pas', set(larg) == {FIXE}, larg)
    sous = page.evaluate("([x, y]) => { const n = document.elementFromPoint(x, y); return !!(n && n.closest('.dm-workspace-menu__item')); }", [tx, ty])
    verifier('B5 la commande est sous le pointeur, menu ouvert', sous and etat()['menus'] == 1)
    n0 = etat()['slides']
    page.mouse.click(tx, ty)
    page.wait_for_timeout(100)
    s = etat()
    verifier('B6 « Dupliquer » exécuté, menu fermé, rien d\'épinglé', s['slides'] == n0 + 1 and s['menus'] == 0 and not s['epingle'], s)
    page.wait_for_timeout(600)
    verifier('B7 souris hors du volet : largeur inchangée', etat()['rail'] == FIXE, etat()['rail'])

    # B8 — « Nouvelle slide après » et « Descendre » par le même trajet
    x, y = clic_droit_miniature(2)
    tx, ty, larg = aller_vers(x, y, 'Nouvelle slide après')
    n0 = etat()['slides']
    page.mouse.click(tx, ty)
    page.wait_for_timeout(300)
    verifier('B8 « Nouvelle slide après » exécuté, volet inchangé', etat()['slides'] == n0 + 1 and set(larg) == {FIXE}, larg[-2:])
    sur_canevas()
    ids = page.evaluate("() => [...document.querySelectorAll('[data-ref=thumbList] .dm-workspace-thumb')].map(t => t.getAttribute('data-dm-slide-id'))")
    x, y = clic_droit_miniature(5)
    tx, ty, larg = aller_vers(x, y, 'Descendre')
    page.mouse.click(tx, ty)
    page.wait_for_timeout(300)
    ids2 = page.evaluate("() => [...document.querySelectorAll('[data-ref=thumbList] .dm-workspace-thumb')].map(t => t.getAttribute('data-dm-slide-id'))")
    verifier('B9 « Descendre » exécuté (slide 6 ↔ 7)', ids2[5] == ids[6] and ids2[6] == ids[5] and set(larg) == {FIXE})
    sur_canevas()

    # C — toutes les autres façons d'ouvrir et de fermer le menu laissent le volet tel quel
    x, y = clic_droit_miniature(3)
    page.mouse.move(x + 150, y + 40)
    page.keyboard.press('Escape')
    page.wait_for_timeout(100)
    s = etat()
    verifier('C1 Échap : menu fermé, rien d\'épinglé', s['menus'] == 0 and not s['epingle'], s)
    page.wait_for_timeout(600)
    verifier('C1 puis volet inchangé (souris hors du volet)', etat()['rail'] == FIXE)

    x, y = clic_droit_miniature(3)
    page.mouse.click(900, 600)                                           # clic ailleurs (canevas)
    page.wait_for_timeout(700)
    s = etat()
    verifier('C2 clic ailleurs : menu fermé, volet inchangé', s['menus'] == 0 and not s['epingle'] and s['rail'] == FIXE, s)

    x, y = clic_droit_miniature(3)
    page.mouse.click(900, 600, button='right')                           # autre menu (slide) à la place
    page.wait_for_timeout(700)
    s = etat()
    verifier('C3 autre menu ouvert : un seul menu, volet inchangé', s['menus'] == 1 and not s['epingle'] and s['rail'] == FIXE, s)
    page.keyboard.press('Escape')

    verifier('C4 bouton trois points absent', page.locator('.dm-workspace-thumb__more').count() == 0)
    x, y = clic_droit_miniature(3)
    page.wait_for_timeout(250)
    s = etat()
    verifier('C4 clic droit : menu ouvert, volet inchangé', s['menus'] == 1 and not s['epingle'] and s['rail'] == FIXE, s)
    tx, ty, larg = aller_vers(x, y, 'Dupliquer la slide')
    n0 = etat()['slides']
    page.mouse.click(tx, ty)
    page.wait_for_timeout(700)
    s = etat()
    verifier('C4 « Dupliquer » par clic droit, volet inchangé', s['slides'] == n0 + 1 and not s['epingle'] and set(larg) == {FIXE} and s['rail'] == FIXE, (larg[-2:], s))

    page.focus('[data-ref=thumbList] .dm-workspace-thumb--active')
    page.keyboard.press('Shift+F10')
    page.wait_for_timeout(600)
    s = etat()
    verifier('C5 clavier (Maj+F10) : menu ouvert, volet inchangé', s['menus'] == 1 and not s['epingle'] and s['rail'] == FIXE, s)
    page.keyboard.press('Escape')
    page.wait_for_timeout(700)
    s = etat()
    verifier('C5 Échap : menu fermé, volet inchangé', s['menus'] == 0 and not s['epingle'] and s['rail'] == FIXE, s)

    # D — rien ne reste ouvert
    s = etat()
    verifier('D1 fin : aucun menu, rien d\'épinglé, volet à sa largeur',
             s['menus'] == 0 and not s['epingle'] and s['rail'] == FIXE and page.locator('.dm-workspace-menu').count() == 0, s)
    erreurs = [x for x in erreurs if '502 (Bad Gateway)' not in x]   # DataLoader absent en local
    verifier('D2 aucune erreur JavaScript', not erreurs, erreurs[:3])
    nav.close()

echec = [n for n, ok in resultats if not ok]
print(f'\n{len(resultats) - len(echec)}/{len(resultats)} vérifications réussies')
sys.exit(1 if echec else 0)
