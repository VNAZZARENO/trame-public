"""D14 dans le véritable Workspace : une légende automatique qui tient devient débordante quand un titre la décale
(alerte, aucun changement automatique du modèle, un seul message) ; retirer le titre ou agrandir le graphique fait
disparaître l'alerte ; Undo/Redo et F5 cohérents ; données, couleurs, police et géométrie intactes."""
from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p10_01_composants_graphiques import creer, graphe, element, cliquer
from test_p10_01_correctifs_d1_d10 import modifier_el, UNDO
from test_p6_batch02_textes import capture

SETUP = ("e.content.slices = Array.from({ length: 7 }, (_, i) => ({ sliceKey: 'p' + (i + 1), label: 'Part ' + (i + 1), value: 10 + i, bindingId: null }));"
         " e.style.sliceStyles = Object.fromEntries(e.content.slices.map((s, i) => [s.sliceKey, { color: '#' + (0x2A78D6 + i * 4096).toString(16) }]));"
         " e.style.fontSizePt = 18; e.style.legendPosition = 'left'; e.style.showTitle = false; e.style.title = null;")
MARK = '[data-dm-element-id="ga"] [data-legend-overflow]'
MSG = 'La légende ne peut pas tenir dans ce graphique'


def test_d14_titre_decale_la_legende_alerte_puis_retour_valide(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe('ga', kind='doughnut', w=.25, h=.37)])
    modifier_el(page, pid, 'ga', SETUP)
    avant = element(page, pid, 'ga')
    assert page.locator(MARK).count() == 0                                          # 1. la légende tient (sans titre)
    capture(page, 'D14-legende-sans-titre-valide')
    # 2. ajout d'un titre (parcours réel : champ Titre du modèle via le projet puis rechargement, comme un import ou une édition)
    modifier_el(page, pid, 'ga', "e.style.showTitle = true; e.style.title = 'Titre';")
    assert page.locator(MARK).count() == 1                                          # 3. alerte
    capture(page, 'D14-legende-avec-titre-alerte')
    titre = element(page, pid, 'ga')
    assert titre['content'] == avant['content'] and titre['style']['sliceStyles'] == avant['style']['sliceStyles']
    assert titre['style']['fontSizePt'] == 18 and titre['style']['legendPosition'] == 'left' and 'layout' not in titre['style']   # 4. rien changé automatiquement
    for _ in range(3):                                                              # 5. pas de notification répétée
        cliquer(page, 'ga', .5, .5)
        page.keyboard.press('Escape')
    assert page.locator('.dm-workspace-toast').filter(has_text=MSG).count() <= 1
    expect(page.locator(UNDO)).to_be_disabled()
    # 6-7. retrait du titre (édition réelle du modèle) : l'alerte disparaît
    modifier_el(page, pid, 'ga', "e.style.showTitle = false; e.style.title = null;")
    assert page.locator(MARK).count() == 0
    # agrandissement manuel du graphique : l'alerte disparaît aussi
    modifier_el(page, pid, 'ga', "e.style.showTitle = true; e.style.title = 'Titre';")
    assert page.locator(MARK).count() == 1
    # agrandissement MANUEL du graphique (poignée basse) : l'alerte disparaît ; Undo / Redo cohérents ; F5
    cliquer(page, 'ga', .5, .5)
    h = page.locator('.dm-workspace-slide [data-dm-element-id="ga"] .dm-workspace-handle[data-dir="s"]').bounding_box()
    page.mouse.move(h['x'] + 4, h['y'] + 4); page.mouse.down(); page.mouse.move(h['x'] + 4, h['y'] + 150, steps=8); page.mouse.up()
    assert page.locator(MARK).count() == 0
    expect(page.locator(UNDO)).to_be_enabled()
    page.keyboard.press('Control+z')
    assert page.locator(MARK).count() == 1                                          # annulé : l'alerte revient
    page.keyboard.press('Control+y')
    assert page.locator(MARK).count() == 0                                          # rétabli : valide
    apres = element(page, pid, 'ga')
    assert apres['content'] == avant['content'] and apres['style']['sliceStyles'] == avant['style']['sliceStyles'] and apres['style']['fontSizePt'] == 18
    page.reload()
    page.wait_for_selector('[data-dm-element-id="ga"] svg')
    assert page.locator(MARK).count() == 0 and element(page, pid, 'ga')['layout'] == apres['layout']
