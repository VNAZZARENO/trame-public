"""P8-07 / P8-08 — clôture : décisions D1, E1, E5 et E2 (10/11/2026).

Serveur réel lancé SANS aucun réglage de calcul (configuration de déploiement : moteur actif par défaut), DataLoader factice,
données synthétiques, un seul Chromium.
D1 : « = » initial = formule, en Calcul ON comme en OFF ; sans « = » : texte ; erreurs explicites ; dépendances ; F5.
E1 : menu « Insérer une fonction » visible = les 35 fonctions du moteur ; signatures cohérentes avec les arités du moteur ;
     insertions réelles SOMME et BETA.
E5 / E2 : Entrée ouvre la cellule elle-même (Calcul ON et OFF), curseur en fin ; frappe ajoutée ; Entrée valide sur place ;
     Échap annule ; barre fx synchronisée ; Undo/Redo ; F5.
"""
from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401 — serveur sans TRAME_PHASE6_* (défaut de déploiement)
from test_calc_mode import calc
from test_p6_batch02_fx import fx, cell
from test_p6_batch03_return_trial import project
from test_calc_valeur import td, valeur
from test_p8_07_formules_cellule import grille, taper

CAPACITES = {'contract': 'trame-calc-1', 'formulaSources': 'trame-source-1'}
CAS = (('salut', 'salut'), ('E2+E3', 'E2+E3'), ('=E2+E3', '20'), ('=SOMME(E2:E3)', '20'), ('=E2/0', '#DIV/0!'))
CASES = {False: ((1, 1), (2, 1), (3, 1), (4, 1), (1, 4)), True: ((1, 2), (2, 2), (3, 2), (4, 2), (2, 4))}
CURSEUR = """() => { const s = getSelection(), n = document.querySelector('.dm-workspace-slide [contenteditable]');
  const r = document.createRange(); r.selectNodeContents(n); r.setEnd(s.focusNode, s.focusOffset);
  return [s.isCollapsed, r.toString().length, n.textContent.length]; }"""


def en_edition(page):
    return page.locator('.dm-workspace-slide [contenteditable]').count() > 0


def test_d1_formules_libres_calcul_on_et_off_sans_reglage_serveur(app):
    page, pid = grille(app)
    assert page.evaluate('window.TRAME_CALCULATION_CAPABILITIES') == CAPACITES          # actif sans variable d'environnement
    taper(page, 2, 5, '10'); taper(page, 3, 5, '10')
    for mode in (False, True):
        calc(page, mode)
        for (texte, attendu), (r, c) in zip(CAS, CASES[mode]):
            taper(page, r, c, texte); expect(td(page, r, c)).to_have_text(attendu)
    save(page, pid)
    for mode in (False, True):
        for (texte, _), (r, c) in zip(CAS, CASES[mode]):
            v = valeur(page, pid, r, c)
            if texte[0] == '=': assert v['formula']['expr'] == texte, (mode, texte)
            else: assert v['value'] == texte and 'formula' not in v, (mode, texte)
        assert valeur(page, pid, *CASES[mode][4])['formula']['error'] == '#DIV/0!'
    taper(page, 2, 5, '15')                                                              # dépendances, ON et OFF
    for mode in (False, True):
        expect(td(page, *CASES[mode][2])).to_have_text('25'); expect(td(page, *CASES[mode][3])).to_have_text('25')
    saved = save(page, pid); page.reload(); page.wait_for_selector('.dm-workspace-slide table')
    expect(td(page, 3, 2)).to_have_text('25'); td(page, 3, 2).click(); expect(fx(page)).to_have_value('=E2+E3')
    assert project(page, pid)['slides'] == saved['slides']


def test_e1_menu_les_35_fonctions_signatures_coherentes_insertions_reelles(app):
    a = [0.01, -0.02, 0.03, 0.0, 0.015]
    page, pid = app([{'rows': 5, 'cols': 4, 'values': [[x, 2 * x, None, None] for x in a]}])
    cell(page, 1, 3).click()
    menu = page.get_by_role('combobox', name='Insérer une fonction')
    expect(menu).to_be_visible()
    noms = page.evaluate('DeckMaker.formulaFunctions.names')
    options = menu.locator('option').all_text_contents()[1:]
    assert len(noms) == 35 and sorted(options) == sorted(noms)
    tip, verifs = page.locator('.dm-fx__tip'), []
    for nom in options:
        menu.select_option(nom)
        expect(fx(page)).to_have_value('=' + nom + '('); expect(tip.locator('.dm-fx__tip-name')).to_have_text(nom)
        params = [p for p in tip.locator('.dm-fx__tip-arg').all_text_contents() if p]
        optionnel = next((i for i, p in enumerate(params) if p.startswith('[')), len(params))
        variadique = '…' in params
        requis = len([p for p in params[:optionnel] if p != '…'])
        total = len([p for p in params if p != '…'])
        verifs.append([nom, requis, total, variadique])
        fx(page).press('Escape'); expect(fx(page)).to_have_value('')
    # Arités du moteur (aucun recalcul de règle ici) : requis et total acceptés ; un argument de trop refusé sauf « … »
    arite = page.evaluate("""v => v.map(([nom, requis, total, variadique]) => {
      const msg = n => { const r = DeckMaker.formulaPreview.calculate('=' + nom + '(' + Array(n).fill('1').join(';') + ')',
        () => 1, {functions: true, source: () => 0.01}); return r.ok ? '' : r.error.message; };
      const bad = m => /nombre de paramètres invalide/.test(m);
      return [nom, bad(msg(requis)), bad(msg(total)), variadique ? true : bad(msg(total + 1))]; })""", verifs)
    assert [x for x in arite if x[1] or x[2] or not x[3]] == [], arite
    # Insertions réelles : fonction simple et fonction financière complexe
    cell(page, 1, 3).click(); menu.select_option('SOMME'); page.keyboard.type('A1:A2)'); page.keyboard.press('Enter')
    cell(page, 2, 3).click(); menu.select_option('BETA')
    expect(tip.locator('.dm-fx__tip-arg--on')).to_have_text('rendements actif')
    page.keyboard.type('B1:B5;'); expect(tip.locator('.dm-fx__tip-arg--on')).to_have_text('rendements benchmark')
    page.keyboard.type('A1:A5)'); page.keyboard.press('Enter')
    s = save(page, pid)['slides'][0]['elements'][0]['content']['rows']
    assert s[0]['cells']['c3']['formula']['expr'] == '=SOMME(A1:A2)' and abs(s[0]['cells']['c3']['value'] + 0.01) < 1e-12
    beta = s[1]['cells']['c3']
    assert beta['formula']['expr'] == '=BETA(B1:B5;A1:A5)' and beta['formula']['error'] is None and abs(beta['value'] - 2) < 1e-9


def test_e5_e2_entree_edite_dans_la_cellule_curseur_en_fin_calcul_on_et_off(app):
    page, pid = grille(app)
    taper(page, 2, 5, '10'); taper(page, 3, 5, '10'); taper(page, 2, 6, '=E2+E3'); taper(page, 1, 1, 'Bonjour'); taper(page, 1, 2, '5')
    for mode, ajout in ((False, '+1'), (True, '+2')):
        calc(page, mode)
        td(page, 2, 6).click(); page.keyboard.press('Enter')
        assert en_edition(page); expect(fx(page)).not_to_be_focused()                    # E2 : dans la cellule, ON comme OFF
        expect(td(page, 2, 6)).to_have_text(fx(page).input_value())
        sel = page.evaluate(CURSEUR); assert sel[0] and sel[1] == sel[2], sel            # E5 : curseur en fin, rien de sélectionné
        page.keyboard.type(ajout); expect(fx(page)).to_have_value(td(page, 2, 6).text_content())   # frappe ajoutée, fx synchronisée
        page.keyboard.press('Enter'); assert not en_edition(page)
        expect(page.locator('.dm-fx__address')).to_have_text('F2')
        td(page, 1, 1).click(); page.keyboard.press('Enter'); page.keyboard.type('!'); page.keyboard.press('Enter')
    expect(td(page, 2, 6)).to_have_text('23'); expect(fx(page)).not_to_have_value('')
    td(page, 2, 6).click(); expect(fx(page)).to_have_value('=E2+E3+1+2')                 # formule d'origine conservée
    expect(td(page, 1, 1)).to_have_text('Bonjour!!')
    page.keyboard.press('Enter'); page.keyboard.type('+100'); page.keyboard.press('Escape')   # Échap annule
    assert not en_edition(page); expect(td(page, 2, 6)).to_have_text('23'); expect(fx(page)).to_have_value('=E2+E3+1+2')
    td(page, 1, 1).click(); page.keyboard.press('Enter'); page.keyboard.press('Control+a'); page.keyboard.type('salut')
    page.keyboard.press('Enter'); expect(td(page, 1, 1)).to_have_text('salut')           # remplacement manuel possible
    td(page, 1, 2).click(); page.keyboard.press('Enter'); page.keyboard.type('0'); page.keyboard.press('Enter')
    expect(td(page, 1, 2)).to_have_text('50')
    save(page, pid)
    assert valeur(page, pid, 1, 2)['value'] == 50 and valeur(page, pid, 1, 1)['value'] == 'salut'
    assert valeur(page, pid, 2, 6)['formula']['expr'] == '=E2+E3+1+2'
    page.keyboard.press('Control+z'); expect(td(page, 1, 2)).to_have_text('5')
    page.keyboard.press('Control+y'); expect(td(page, 1, 2)).to_have_text('50')
    saved = save(page, pid); page.reload(); page.wait_for_selector('.dm-workspace-slide table')
    expect(td(page, 2, 6)).to_have_text('23'); assert project(page, pid)['slides'] == saved['slides']


def test_final_entree_f2_egal_dans_la_cellule_references_par_clic_barre_fx_editable(app):
    """Décision finale : Entrée, F2 et « = » éditent DANS la cellule, Calcul ON comme OFF ; références par clic (et plage
    par glisser) pendant cette édition en Calcul ON ; barre fx toujours éditable au clic ; menu des fonctions intact."""
    page, pid = grille(app)
    taper(page, 2, 5, '10'); taper(page, 3, 5, '10'); taper(page, 2, 6, '=E2+E3')
    adresse = page.locator('.dm-fx__address')
    for mode, (r, c), texte in ((False, (1, 2), (4, 1)), (True, (1, 3), (4, 2))):
        calc(page, mode)
        for touche in ('Enter', 'F2'):
            td(page, 2, 6).click(); page.keyboard.press(touche)
            assert en_edition(page), (mode, touche); expect(fx(page)).not_to_be_focused()
            expect(td(page, 2, 6)).to_have_text('=E2+E3'); expect(fx(page)).to_have_value('=E2+E3')   # contenu intact
            sel = page.evaluate(CURSEUR); assert sel[0] and sel[1] == sel[2], (mode, touche, sel)   # curseur en fin
            page.keyboard.press('Escape'); assert not en_edition(page); expect(td(page, 2, 6)).to_have_text('20')
        td(page, r, c).click(); page.keyboard.press('=')                                 # « = » : un seul caractère, dans la cellule
        assert en_edition(page); expect(td(page, r, c)).to_have_text('='); expect(fx(page)).to_have_value('=')
        page.keyboard.type('E2+E3'); expect(fx(page)).to_have_value('=E2+E3'); page.keyboard.press('Enter')
        assert not en_edition(page); expect(td(page, r, c)).to_have_text('20'); expect(fx(page)).to_have_value('=E2+E3')
        taper(page, *texte, 'salut'); expect(td(page, *texte)).to_have_text('salut')    # sans « = » : texte
    # Calcul ON : références par clic et plage par glisser pendant l'édition dans la cellule
    td(page, 3, 6).click(); page.keyboard.press('='); td(page, 2, 5).click()
    expect(fx(page)).to_have_value('=E2'); assert en_edition(page)                     # l'édition continue
    page.keyboard.type('+'); td(page, 3, 5).click(); expect(td(page, 3, 6)).to_have_text('=E2+E3')
    expect(adresse).to_have_text('F3')                                                   # la cible n'a pas bougé
    assert page.locator('.dm-workspace-slide .dm-fx-ref').count() == 2 and page.locator('.dm-workspace-slide .dm-fx-target').count() == 1
    page.keyboard.type('+SOMME(')
    a, b = td(page, 2, 5).bounding_box(), td(page, 3, 5).bounding_box()
    page.mouse.move(a['x'] + 8, a['y'] + 8); page.mouse.down(); page.mouse.move(b['x'] + 8, b['y'] + 8, steps=5); page.mouse.up()
    expect(fx(page)).to_have_value('=E2+E3+SOMME(E2:E3'); page.keyboard.type(')'); page.keyboard.press('Enter')
    expect(td(page, 3, 6)).to_have_text('40'); assert page.locator('.dm-workspace-slide .dm-fx-ref').count() == 0
    # Barre fx éditée volontairement : saisie, référence par clic, validation sur place
    td(page, 4, 6).click(); fx(page).click(); page.keyboard.type('=E2*'); td(page, 3, 5).click()
    expect(fx(page)).to_have_value('=E2*E3'); expect(td(page, 4, 6)).to_have_text('=E2*E3')   # fx → cellule
    page.keyboard.press('Enter'); expect(td(page, 4, 6)).to_have_text('100'); expect(adresse).to_have_text('F4')
    # Menu « Insérer une fonction » et aide intacts
    td(page, 4, 5).click(); page.get_by_role('combobox', name='Insérer une fonction').select_option('SOMME')
    expect(page.locator('.dm-fx__tip .dm-fx__tip-name')).to_have_text('SOMME')
    page.keyboard.type('E2:E3)'); page.keyboard.press('Enter'); expect(td(page, 4, 5)).to_have_text('20')
    save(page, pid)
    assert valeur(page, pid, 3, 6)['formula']['expr'] == '=E2+E3+SOMME(E2:E3)' and valeur(page, pid, 4, 6)['formula']['expr'] == '=E2*E3'
    assert valeur(page, pid, 1, 2)['formula']['expr'] == valeur(page, pid, 1, 3)['formula']['expr'] == '=E2+E3'
    page.keyboard.press('Control+z'); expect(td(page, 4, 5)).not_to_have_text('20')
    page.keyboard.press('Control+y'); expect(td(page, 4, 5)).to_have_text('20')
    saved = save(page, pid); page.reload(); page.wait_for_selector('.dm-workspace-slide table')
    expect(td(page, 3, 6)).to_have_text('40'); td(page, 3, 6).click(); expect(fx(page)).to_have_value('=E2+E3+SOMME(E2:E3)')
    assert project(page, pid)['slides'] == saved['slides']
