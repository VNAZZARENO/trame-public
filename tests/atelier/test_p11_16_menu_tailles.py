"""P11-16 — menu des tailles (80 à 300 pt) et saisie libre de 1 à 4 000 pt dans le vrai Workspace (cellule, zone de texte).

Données synthétiques ; tailles lues dans le projet ENREGISTRÉ ; refus explicites sans modification ; Undo/Redo et F5.
"""
import json
from playwright.sync_api import expect
from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p6_batch02_fx import cell


def style(page, pid, r, c):
    t = save(page, pid)['slides'][0]['elements'][0]
    return ((t['style'].get('cellStyles') or {}).get('r%d' % r) or {}).get('c%d' % c, {}).get('fontSizePt')


def test_menu_etendu_saisie_libre_refus_undo_redo_f5(app):
    page, pid = app([{'rows': 2, 'cols': 2, 'values': [['a', 1], ['b', 2]], 'layout': {'x': .05, 'y': .05, 'width': .4, 'height': .2, 'rotation': 0}}])
    menu = page.locator(".dm-workspace-ribbon select[aria-label='Taille (pt)']")
    saisie = page.get_by_role('textbox', name='Taille de police (saisie)')
    page.get_by_role('tab', name='Accueil', exact=True).click()
    cell(page, 1, 1).click()
    options = menu.locator('option').all_text_contents()
    assert options[-10:] == ['48', '60', '72', '80', '88', '96', '120', '144', '200', '300'] and '2' in options and '11' in options
    menu.select_option('300'); assert style(page, pid, 1, 1) == 300                       # menu : 300 pt
    for texte, attendu in (('12,5', 12.5), ('100', 100), ('700', 700), ('4000', 4000), ('1', 1)):
        cell(page, 1, 2).click(); saisie.click(); page.keyboard.type(texte); page.keyboard.press('Enter')
        assert style(page, pid, 1, 2) == attendu, (texte, style(page, pid, 1, 2))
    cell(page, 1, 2).click(); saisie.click(); page.keyboard.type('12,5'); page.keyboard.press('Enter')
    for texte, message in (('0', 'Taille attendue de 1 à 4000 pt'), ('4001', 'Taille attendue de 1 à 4000 pt'), ('abc', 'taille attendue en points'), ('12,55', 'une décimale au plus')):
        cell(page, 1, 2).click(); saisie.click(); page.keyboard.type(texte); page.keyboard.press('Enter')
        expect(page.locator('.dm-workspace-toast').last).to_contain_text(message)
        assert style(page, pid, 1, 2) == 12.5                                                # rien n'est appliqué
        page.keyboard.press('Escape')
    assert style(page, pid, 1, 1) == 300                                                      # taille existante conservée
    page.keyboard.press('Control+z'); assert style(page, pid, 1, 2) == 1                  # dernière valeur avant 12,5
    page.keyboard.press('Control+y'); assert style(page, pid, 1, 2) == 12.5
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='t0'] td")
    assert style(page, pid, 1, 2) == 12.5 and style(page, pid, 1, 1) == 300
    # zone de texte : 700 pt enregistrés tels quels
    page.get_by_role('tab', name='Insertion').click()
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Zone de texte', exact=True).click()
    page.keyboard.press('Escape')
    zone = next(e for e in save(page, pid)['slides'][0]['elements'] if e['kind'] == 'text')
    page.locator(f"[data-dm-element-id='{zone['elementId']}']").click()
    page.get_by_role('tab', name='Accueil', exact=True).click()
    saisie.click(); page.keyboard.type('700'); page.keyboard.press('Enter')
    apres = next(e for e in save(page, pid)['slides'][0]['elements'] if e['elementId'] == zone['elementId'])
    assert '"fontSizePt": 700' in json.dumps(apres)
