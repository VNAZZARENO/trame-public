"""P8-08 — aide contextuelle des fonctions et touche Entrée (8 - PHASE 8.md, BUG FEATURES N°8).

Vrai Workspace, vrai moteur (capacité trame-calc-1), serveur réel, DataLoader factice, données synthétiques.
Aide : affichée dès « =SOMME( », nom + syntaxe + argument courant mis en évidence, suit la saisie et le curseur, sous la
zone de saisie (jamais dessus), ne modifie jamais la formule, couvre toutes les fonctions du moteur.
Entrée : sélection → édition ; édition → validation, même cellule ; Échap : annule ; flèches : navigation hors édition.
"""
import re

from playwright.sync_api import expect

from test_calc_mode import trame, calc  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p6_batch02_fx import fx
from test_p6_batch03_return_trial import project
from test_calc_valeur import td, valeur
from test_p8_07_formules_cellule import grille, taper

TIP = '.dm-fx__tip'


def en_edition(page):
    return page.locator('.dm-workspace-slide [contenteditable]').count() > 0


def adresse(page):
    return page.locator('.dm-fx__address')


def courant(page):
    return page.locator(TIP + ' .dm-fx__tip-arg--on')


def test_p8_08_aide_contextuelle_des_fonctions(app):
    page, pid = grille(app)
    taper(page, 2, 5, '10'); taper(page, 3, 5, '10')
    tip = page.locator(TIP)
    # Saisie directe dans la cellule (Calcul OFF)
    td(page, 1, 1).click(); page.keyboard.type('=SOMME')
    expect(tip).to_be_hidden()                                                          # pas encore de « ( »
    page.keyboard.type('(')
    expect(tip).to_be_visible(); expect(tip.locator('.dm-fx__tip-name')).to_have_text('SOMME')
    expect(tip).to_contain_text('SOMME(nombre ou plage;…)'); expect(courant(page)).to_have_text('nombre ou plage')
    box, cel = tip.bounding_box(), td(page, 1, 1).bounding_box()
    assert box['y'] >= cel['y'] + cel['height'] - 1                                     # sous la cellule, jamais dessus
    page.keyboard.type('E2:E3;'); expect(courant(page)).to_have_text('…')               # argument suivant
    expect(fx(page)).to_have_value('=SOMME(E2:E3;'); expect(td(page, 1, 1)).to_have_text('=SOMME(E2:E3;')   # rien de réécrit
    page.keyboard.press('Escape'); expect(tip).to_be_hidden()
    # Arguments fixes, imbrication, retour du curseur
    td(page, 1, 1).click(); page.keyboard.type('=SI(')
    expect(tip).to_contain_text('SI(condition;si vrai;si faux)'); expect(courant(page)).to_have_text('condition')
    page.keyboard.type('E2>1;'); expect(courant(page)).to_have_text('si vrai')
    page.keyboard.type('MOYENNE('); expect(tip.locator('.dm-fx__tip-name')).to_have_text('MOYENNE')
    page.keyboard.type('E2:E3)'); expect(tip.locator('.dm-fx__tip-name')).to_have_text('SI'); expect(courant(page)).to_have_text('si vrai')
    page.keyboard.type(';0'); expect(courant(page)).to_have_text('si faux')
    for _ in range(3): page.keyboard.press('ArrowLeft')                                 # curseur dans MOYENNE(...)
    expect(tip.locator('.dm-fx__tip-name')).to_have_text('MOYENNE')
    page.keyboard.press('Control+End'); page.keyboard.type(')')                         # fin du texte (cellule sur 2 lignes)
    expect(fx(page)).to_have_value('=SI(E2>1;MOYENNE(E2:E3);0)')
    page.keyboard.press('Enter'); expect(tip).to_be_hidden(); expect(td(page, 1, 1)).to_have_text('10')
    save(page, pid); assert valeur(page, pid, 1, 1)['formula']['expr'] == '=SI(E2>1;MOYENNE(E2:E3);0)'
    # Fonction inconnue, texte entre guillemets : pas d'aide
    td(page, 1, 2).click(); page.keyboard.type('=INCONNUE('); expect(tip).to_be_hidden()
    page.keyboard.press('Escape')
    td(page, 1, 2).click(); page.keyboard.type('=NB.SI(E2:E3;"a;b'); expect(courant(page)).to_have_text('critère')
    page.keyboard.press('Escape')
    # Barre fx (Calcul ON) : même aide, sous la barre ; toutes les fonctions du moteur ont leur signature
    calc(page, True)
    td(page, 4, 1).click(); page.keyboard.press('='); page.keyboard.type('MOYENNE(')     # décision finale : « = » édite dans la cellule
    expect(tip.locator('.dm-fx__tip-name')).to_have_text('MOYENNE')
    cel = td(page, 4, 1).bounding_box(); assert tip.bounding_box()['y'] >= cel['y'] + cel['height'] - 1
    page.keyboard.press('Escape')
    td(page, 4, 1).click(); fx(page).click(); page.keyboard.type('=MOYENNE(')           # barre fx éditée volontairement
    expect(tip.locator('.dm-fx__tip-name')).to_have_text('MOYENNE')
    assert tip.bounding_box()['y'] >= fx(page).bounding_box()['y'] + fx(page).bounding_box()['height'] - 1
    noms = page.evaluate('DeckMaker.formulaFunctions.names')
    assert len(noms) == 35
    for nom in noms:
        fx(page).fill('=' + nom + '(')
        expect(tip.locator('.dm-fx__tip-name')).to_have_text(nom)
    page.keyboard.press('Escape'); expect(tip).to_be_hidden(); expect(fx(page)).to_have_value('')


def test_p8_08_entree_echap_fleches_valeur_texte_formule_vide(app):
    page, pid = grille(app)
    taper(page, 2, 5, '10'); taper(page, 3, 5, '10')
    actif = re.compile(r'\bdm-workspace-cell--active\b')
    # Situation 1 : Entrée sur une cellule sélectionnée = édition, ni déplacement ni modification
    save(page, pid); a1 = valeur(page, pid, 1, 1)                                        # save() désélectionne (Échap + clic)
    td(page, 1, 1).click(); page.keyboard.press('Enter')
    assert en_edition(page); expect(adresse(page)).to_have_text('A1'); expect(td(page, 1, 1)).to_have_text('')
    assert project(page, pid)['slides'][0]['elements'][0]['content']['rows'][0]['cells']['c1'] == a1   # contenu intact
    # Situation 2 : texte, puis Entrée = validation, même cellule
    page.keyboard.type('Bonjour'); expect(fx(page)).to_have_value('Bonjour'); page.keyboard.press('Enter')
    assert not en_edition(page); expect(adresse(page)).to_have_text('A1'); expect(td(page, 1, 1)).to_have_class(actif)
    expect(td(page, 1, 1)).to_have_text('Bonjour')
    # valeur numérique
    page.keyboard.press('Enter'); assert en_edition(page); page.keyboard.press('Control+a')   # E5 : curseur en fin ; remplacement = sélection manuelle
    page.keyboard.type('42'); page.keyboard.press('Enter')
    expect(td(page, 1, 1)).to_have_text('42'); expect(adresse(page)).to_have_text('A1')
    # formule
    td(page, 2, 6).click(); page.keyboard.press('Enter'); page.keyboard.type('=E2+E3'); page.keyboard.press('Enter')
    expect(td(page, 2, 6)).to_have_text('20'); expect(adresse(page)).to_have_text('F2'); expect(fx(page)).to_have_value('=E2+E3')
    # formule existante rééditée
    page.keyboard.press('Enter'); expect(td(page, 2, 6)).to_have_text('=E2+E3')
    page.keyboard.press('Control+End'); page.keyboard.type('+5'); page.keyboard.press('Enter')
    expect(td(page, 2, 6)).to_have_text('25'); expect(adresse(page)).to_have_text('F2'); expect(td(page, 2, 6)).to_have_class(actif)
    # Situation 3 : Échap annule, restaure et quitte l'édition
    page.keyboard.press('Enter'); page.keyboard.press('Control+End'); page.keyboard.type('+100')
    expect(fx(page)).to_have_value('=E2+E3+5+100'); page.keyboard.press('Escape')
    assert not en_edition(page); expect(td(page, 2, 6)).to_have_text('25'); expect(fx(page)).to_have_value('=E2+E3+5')
    expect(adresse(page)).to_have_text('F2')
    # cellule vide
    td(page, 4, 1).click(); page.keyboard.press('Enter'); assert en_edition(page)
    page.keyboard.press('Enter'); assert not en_edition(page); expect(adresse(page)).to_have_text('A4')
    # Situation 4 : flèches = navigation hors édition ; curseur pendant l'édition
    page.keyboard.press('ArrowRight'); expect(adresse(page)).to_have_text('B4')
    page.keyboard.press('ArrowUp'); expect(adresse(page)).to_have_text('B3')
    page.keyboard.press('Enter'); page.keyboard.type('ab'); page.keyboard.press('ArrowLeft'); page.keyboard.type('X')
    assert en_edition(page); expect(fx(page)).to_have_value('aXb'); expect(adresse(page)).to_have_text('B3')
    page.keyboard.press('Escape'); assert not en_edition(page)
    save(page, pid)
    assert valeur(page, pid, 1, 1)['value'] == 42 and 'formula' not in valeur(page, pid, 1, 1)
    f2 = valeur(page, pid, 2, 6); assert f2['formula']['expr'] == '=E2+E3+5' and f2['value'] == 25
    assert valeur(page, pid, 3, 2)['value'] in (None, '')                              # « aXb » annulé
    # Undo / Redo, puis F5
    page.keyboard.press('Escape'); page.locator('.dm-workspace-canvas').click(position={'x': 5, 'y': 5})
    page.keyboard.press('Control+z'); expect(td(page, 2, 6)).to_have_text('20')
    page.keyboard.press('Control+y'); expect(td(page, 2, 6)).to_have_text('25')
    saved = save(page, pid); page.reload(); page.wait_for_selector('.dm-workspace-slide table')
    expect(td(page, 2, 6)).to_have_text('25'); assert project(page, pid)['slides'] == saved['slides']
