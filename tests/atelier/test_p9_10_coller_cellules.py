"""P9-10 — bouton Coller scindé, options de cellules (9 - PHASE 9.md, BUG FEATURES N°11).

Banc du collage spécial P7 (serveur réel, contrat de calcul activé, tableaux t0 / t1 synthétiques). Le menu de la flèche
appelle les opérations P7 existantes (CELL_PASTE → pasteData) : vérifie la structure du ruban, l'adaptation au contenu
(presse-papiers vide, plage TRAME, cible absente), un collage de valeurs, Annuler / Rétablir, sauvegarde et F5.
D3 : le presse-papiers d'Edge sans interface est partagé par tous les contextes de la session de tests ; chaque test part
d'un presse-papiers vidé et vérifié. Une option relit le presse-papiers au clic (asynchrone) : on attend le message de fin
de CETTE opération avant d'enregistrer. Presse-papiers changé entre l'ouverture du menu et le clic : refus explicite.
"""
import os
from pathlib import Path

from playwright.sync_api import expect

from test_p7_collage_special import MENU, MODES, app, setup, trame, reload  # noqa: F401
from test_p5_batch3_clipboard import save, tables, values, cell, copy_range

ARROW = '.dm-workspace-ribbon [aria-label="Options de collage"]'


def capture(page, nom):
    dossier = os.environ.get("TRAME_P9_PREUVES")
    if dossier:
        chemin = Path(dossier) / "captures"
        chemin.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(chemin / f"{nom}.png"), animations="disabled")


def vider_presse_papiers(page):
    """Isolation (D3) : aucun contenu laissé par un test précédent ; vérifié par une vraie lecture."""
    reste = page.evaluate("""async () => { await navigator.clipboard.writeText('');
      const items = await navigator.clipboard.read(); const out = [];
      for (const it of items) for (const t of it.types) out.push((await (await it.getType(t)).text()).trim());
      return out.filter(Boolean); }""")
    assert reste == [], reste


def toast(page, texte):
    expect(page.locator('.dm-workspace-toast__msg', has_text=texte).last).to_be_visible()


def tuile(page, label):
    return page.locator(MENU + ' .dm-paste-menu__tile', has=page.locator('.dm-workspace-menu__label', has_text=label)).first


def test_p9_10_coller_cellules_menu_adapte_et_operations_p7(app):  # noqa: F811
    page, pid = setup(app)
    vider_presse_papiers(page)
    page.get_by_role('tab', name='Accueil', exact=True).click()
    # 1. Ruban : Coller scindé (bouton + flèche) dans Presse-papiers ; plus de petit bouton « Options de collage »
    groupe = page.locator(".dm-workspace-ribbon .dm-workspace-group[aria-label='Presse-papiers']")
    split = groupe.locator('.dm-workspace-paste')
    assert split.locator('[aria-label="Coller"]').count() == 1 and split.locator('[aria-label="Options de collage"]').count() == 1
    assert page.locator(ARROW).count() == 1                                     # aucun doublon dans le ruban
    # 2. Presse-papiers vide : tout désactivé, raison en infobulle
    page.locator(ARROW).click()
    for label in ['Coller'] + list(MODES.values()) + ['Coller au premier plan']:
        t = tuile(page, label)
        expect(t).to_be_disabled()
        assert 'vide' in t.get_attribute('title'), (label, t.get_attribute('title'))
    expect(page.locator(MENU + ' .dm-workspace-menu__item', has_text='Collage spécial')).to_be_disabled()
    capture(page, 'P9-10-menu-presse-papiers-vide')
    page.keyboard.press('Escape')
    # 3. Plage TRAME copiée, cellule de destination : options de cellules actives, objets désactivés
    avant = tables(page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid))   # rien modifié depuis l'ouverture
    copy_range(page, 't0', 'r1', 'c1', 'r2', 'c2')
    cell(page, 't1', 'r1', 'c1').click()
    page.get_by_role('tab', name='Accueil', exact=True).click()
    page.locator(ARROW).click()
    for label in ['Coller'] + list(MODES.values()) + ['Coller en texte seul']:
        expect(tuile(page, label)).to_be_enabled()
        assert tuile(page, label).get_attribute('title')                        # infobulle explicative
    for label in ('Coller au premier plan', 'Coller à l’arrière-plan', 'Toutes les slides — classique'):
        expect(tuile(page, label)).to_be_disabled()
        assert 'jamais des cellules' in tuile(page, label).get_attribute('title')
    capture(page, 'P9-10-menu-cellules')
    # 4. Valeurs uniquement (opération P7) ; Annuler / Rétablir ; F5
    tuile(page, 'Valeurs uniquement').click()
    toast(page, 'Valeurs collées : 2 × 2.')   # fin de l'opération (lecture asynchrone au clic), avant save()
    apres = tables(save(page, pid))
    assert [r[:2] for r in values(apres[1])[:2]] == [[100, 110], [200, 230]] and apres[0] == avant[0]
    page.keyboard.press('Control+z')
    assert tables(save(page, pid)) == avant
    page.keyboard.press('Control+y')
    assert tables(save(page, pid)) == apres
    reload(page)
    assert tables(save(page, pid)) == apres


def test_p9_10_presse_papiers_change_entre_menu_et_clic(app):  # noqa: F811
    """D3 : menu ouvert sur une plage TRAME, presse-papiers remplacé avant le clic → refus explicite, rien écrit ; le menu
    rouvert affiche le nouveau contenu et colle exactement celui-ci."""
    page, pid = setup(app)
    vider_presse_papiers(page)
    avant = tables(save(page, pid))
    copy_range(page, 't0', 'r1', 'c1', 'r2', 'c2')
    cell(page, 't1', 'r1', 'c1').click()
    page.get_by_role('tab', name='Accueil', exact=True).click()
    page.locator(ARROW).click()
    expect(tuile(page, 'Valeurs uniquement')).to_be_enabled()
    page.evaluate("t => navigator.clipboard.writeText(t)", "7" + chr(9) + "8" + chr(13) + chr(10) + "9" + chr(9) + "10")
    tuile(page, 'Valeurs uniquement').click()
    toast(page, 'Le presse-papiers a changé depuis l’ouverture du menu Coller : rien n’a été collé.')
    assert tables(save(page, pid)) == avant                                   # aucune écriture
    cell(page, 't1', 'r1', 'c1').click()
    page.get_by_role('tab', name='Accueil', exact=True).click()
    page.locator(ARROW).click()
    tuile(page, 'Valeurs uniquement').click()
    toast(page, 'Valeurs collées : 2 × 2.')
    apres = tables(save(page, pid))
    assert [r[:2] for r in values(apres[1])[:2]] == [[7, 8], [9, 10]] and apres[0] == avant[0]
