"""TASK 10 — boutons de la fenêtre « Gérer mes favoris » (catégories) : souris et clavier réels dans Edge.

Usage : python e2e_task10.py <dossier data du serveur> <dossier data intact>
Lecture seule côté serveur : seuls le localStorage du navigateur de test et la page d'accueil sont utilisés.
"""
import json
import sys

from playwright.sync_api import sync_playwright

BASE = 'http://127.0.0.1:7031'
resultats = []


def verifier(nom, condition, detail=''):
    resultats.append((nom, bool(condition)))
    print(('PASS ' if condition else 'FAIL ') + nom + (f'  [{detail}]' if detail else ''), flush=True)


with sync_playwright() as p:
    nav = p.chromium.launch(channel='msedge', headless=True)
    page = nav.new_page(viewport={'width': 1600, 'height': 1000})
    page.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Tuteur (test)'))")
    erreurs = []
    page.on('pageerror', lambda e: erreurs.append(str(e)))
    page.on('console', lambda m: m.type == 'error' and erreurs.append(m.text))
    page.goto(f'{BASE}/')
    projets = page.evaluate("() => api('GET', '/projets')")
    assert len(projets) >= 2, 'au moins deux présentations sont nécessaires'
    A, B = projets[0], projets[1]

    def etat():
        return page.evaluate("() => JSON.parse(localStorage.getItem('trame-favoris'))")

    def ouvrir(categories=()):
        """État de départ connu : A et B en favoris, catégories données ; fenêtre ouverte depuis la barre latérale."""
        e = {'favoris': [{'projectId': x['projectId'], 'nom': x['name'], 'alias': '', 'categorie': ''} for x in (A, B)],
             'categories': [{'id': f'cat-t{i}', 'libelle': l} for i, l in enumerate(categories)]}
        page.evaluate("e => localStorage.setItem('trame-favoris', JSON.stringify(e))", e)
        page.goto(f'{BASE}/')
        page.wait_for_selector('#favoris-gerer')
        page.click('#favoris-gerer')
        page.wait_for_selector('.favoris-modale [data-nouvelle-cat]')

    libelles = lambda: [c['libelle'] for c in etat()['categories']]
    nouvelle = '.favoris-modale [data-nouvelle-cat] input[name=libelle]'

    # --- 1. Créer une catégorie ------------------------------------------------------------------------
    ouvrir()
    page.click(nouvelle)
    page.keyboard.type('Clients')
    page.click('.favoris-modale [data-nouvelle-cat] button[type=submit]')
    page.wait_for_timeout(200)
    verifier('1a « Ajouter » à la souris crée la catégorie', libelles() == ['Clients'], libelles())
    verifier('1b la catégorie apparaît dans la liste et dans les menus',
             page.locator('.favoris-modale [data-cat] [data-libelle]').count() == 1
             and page.locator('.favoris-modale select[data-categorie] option', has_text='Clients').count() == 2)
    verifier('1c le champ « Nouvelle catégorie » est vidé et garde le focus',
             page.eval_on_selector(nouvelle, 'i => i.value === "" && document.activeElement === i'))

    ouvrir()
    page.click(nouvelle)
    page.keyboard.type('Interne')
    page.keyboard.press('Enter')
    page.wait_for_timeout(200)
    verifier('1d Entrée dans le champ crée la catégorie', libelles() == ['Interne'], libelles())
    page.keyboard.type('Fonds')
    page.keyboard.press('Enter')
    page.wait_for_timeout(200)
    verifier('1e enchaînement au clavier : deuxième catégorie créée sans recliquer', libelles() == ['Interne', 'Fonds'], libelles())

    ouvrir()
    page.click(nouvelle)
    page.keyboard.type('   ')
    page.click('.favoris-modale [data-nouvelle-cat] button[type=submit]')
    page.wait_for_timeout(200)
    verifier('1f libellé vide : aucune catégorie créée', libelles() == [], libelles())

    # --- 2. Classer un favori ---------------------------------------------------------------------------
    ouvrir(['Clients', 'Interne'])
    page.select_option(f'.favoris-modale tr[data-id="{A["projectId"]}"] select[data-categorie]', label='Interne')
    page.wait_for_timeout(200)
    verifier('2a le menu « Catégorie » classe le favori', etat()['favoris'][0]['categorie'] == 'cat-t1', etat()['favoris'][0])

    # --- 3. Renommer puis cliquer ailleurs : le premier clic doit agir ------------------------------------
    ouvrir(['Clients', 'Interne'])
    champ = page.locator('.favoris-modale [data-cat="cat-t0"] [data-libelle]')
    champ.click()
    champ.fill('Clients VIP')
    page.click('.favoris-modale [data-cat="cat-t1"] [data-supprimer-cat]')
    page.wait_for_timeout(200)
    verifier('3a renommage puis × : le renommage est gardé et la suppression faite au premier clic',
             libelles() == ['Clients VIP'], libelles())
    verifier('3b les menus des favoris affichent le nouveau libellé',
             page.locator('.favoris-modale select[data-categorie] option', has_text='Clients VIP').count() == 2)

    ouvrir(['Clients'])
    champ = page.locator('.favoris-modale [data-cat="cat-t0"] [data-libelle]')
    champ.click()
    champ.fill('')
    page.keyboard.press('Tab')
    page.wait_for_timeout(200)
    verifier('3c renommage vide refusé : libellé d\'origine affiché', libelles() == ['Clients']
             and champ.input_value() == 'Clients', champ.input_value())

    # --- 4. Les autres boutons de la ligne après une saisie -----------------------------------------------
    ouvrir()
    alias = page.locator(f'.favoris-modale tr[data-id="{A["projectId"]}"] [data-alias]')
    alias.click()
    alias.fill('Mon alias')
    page.click(f'.favoris-modale tr[data-id="{A["projectId"]}"] [data-descendre]')
    page.wait_for_timeout(200)
    f = etat()['favoris']
    verifier('4a alias puis ↓ : alias gardé et favori descendu au premier clic',
             [x['projectId'] for x in f] == [B['projectId'], A['projectId']] and f[1]['alias'] == 'Mon alias', f)

    ouvrir()
    alias = page.locator(f'.favoris-modale tr[data-id="{A["projectId"]}"] [data-alias]')
    alias.click()
    alias.fill('Autre')
    page.click(f'.favoris-modale tr[data-id="{B["projectId"]}"] [data-retirer]')
    page.wait_for_timeout(200)
    f = etat()['favoris']
    verifier('4b alias puis « Retirer » : retrait fait au premier clic', len(f) == 1 and f[0]['alias'] == 'Autre', f)

    ouvrir(['Clients'])
    page.click(nouvelle)
    page.keyboard.type('Brouillon')
    page.click('.favoris-modale [data-fermer]')
    page.wait_for_timeout(500)
    verifier('4c saisie non validée puis « Fermer » : la fenêtre se ferme au premier clic',
             page.locator('.favoris-modale').count() == 0 and libelles() == ['Clients'])

    verifier('5 aucune erreur JavaScript', not erreurs, erreurs[:3])
    nav.close()

echecs = [n for n, ok in resultats if not ok]
print(f'{len(resultats) - len(echecs)}/{len(resultats)} vérifications réussies')
sys.exit(1 if echecs else 0)
