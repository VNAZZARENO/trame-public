"""D12 / D13 dans le véritable Workspace : légende automatique débordante signalée sans changer sa disposition ni le modèle,
message unique ; geste d'élargissement autorisé même depuis un état invalide, geste neutre ou aggravant refusé ;
Undo/Redo, F5 ; verrou ; données, couleurs et identifiants intacts."""
from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p10_01_composants_graphiques import creer, graphe, noeud, parts, cliquer, glisser, element, selection_part
from test_p6_batch02_textes import capture
from test_p10_01_correctifs_d1_d10 import modifier_el, boites, dedans, UNDO

DOUGHNUT12 = ("e.content.slices = Array.from({ length: 12 }, (_, i) => ({ sliceKey: 'p' + (i + 1), label: 'Part ' + (i + 1), value: 10 + i, bindingId: null }));"
              " e.style.sliceStyles = Object.fromEntries(e.content.slices.map((s, i) => [s.sliceKey, { color: '#' + (0x2A78D6 + i * 4096).toString(16) }]));"
              " e.style.fontSizePt = 18; ")
MARK = '[data-dm-element-id="ga"] [data-legend-overflow]'


def prepare(app, suffixe):
    page, pid = app()
    creer(page, pid, [graphe('ga', kind='doughnut', w=.25, h=.37)])
    modifier_el(page, pid, 'ga', DOUGHNUT12 + suffixe)
    return page, pid


def test_d12_automatique_debordante_signalee_sans_modifier(app):  # noqa: F811
    page, pid = prepare(app, "e.style.legendPosition = 'left';")
    avant = element(page, pid, 'ga')
    assert page.locator(MARK).count() == 1                                         # automatique ET débordante : signalée
    capture(page, 'D12-legende-automatique-debordante')
    assert page.locator(MARK + ' title').count() == 1 and 'layout' not in avant['style']   # infobulle ; disposition toujours automatique
    for _ in range(3):                                                             # sélections répétées : un seul message
        cliquer(page, 'ga', .5, .5)
        page.keyboard.press('Escape')
    assert page.locator('.dm-workspace-toast').filter(has_text='La légende ne peut pas tenir dans ce graphique : agrandissez-le').count() <= 1
    assert element(page, pid, 'ga') == avant                                       # rendu et sélections : modèle inchangé
    expect(page.locator(UNDO)).to_be_disabled()
    # P10-07 D1 : en bas, 12 parts en 18 pt dépassent 30 % de la hauteur → entrées non dessinées, SIGNALÉES ; cas valide = police réduite
    modifier_el(page, pid, 'ga', "e.style.legendPosition = 'bottom';")
    assert page.locator(MARK).count() == 1 and element(page, pid, 'ga')['style']['fontSizePt'] == avant['style']['fontSizePt']   # signalé, police intacte
    modifier_el(page, pid, 'ga', "e.style.fontSizePt = 7;")                         # automatique valide : aucun avertissement
    assert page.locator(MARK).count() == 0
    capture(page, 'D12-legende-automatique-valide')
    modifier_el(page, pid, 'ga', "e.style.fontSizePt = 18; e.style.layout = { legend: { x: 0, y: 0.1, w: 0.05, h: 0.3 } };")   # manuelle étroite (18 pt, comme au départ) : signalée
    assert page.locator(MARK).count() == 1
    modifier_el(page, pid, 'ga', "e.style.layout = { legend: { x: 0, y: 0.1, w: 1, h: 0.8 } };")      # manuelle élargie : valide
    assert page.locator(MARK).count() == 0


def test_d13_gestes_elargir_autorise_neutre_refuse_et_retour_valide(app):  # noqa: F811
    page, pid = prepare(app, "e.style.legendPosition = 'bottom'; e.style.layout = { legend: { x: 0, y: 0.1, w: 0.05, h: 0.3 } };")
    avant = element(page, pid, 'ga')
    assert page.locator(MARK).count() == 1                    # étroite : ne tient pas maintenant, mais faisable
    cliquer(page, 'ga', .5, .5)
    lg = parts(page, 'ga')['legend']
    cliquer(page, 'ga', lg[0] + 0.08, lg[1] + lg[3] / 2)
    assert selection_part(page) == 'legend'
    b = noeud(page, 'ga').bounding_box()
    # geste NEUTRE (simple déplacement, ne réduit pas le manque) : refusé, un message, rien d'enregistré
    glisser(page, 'ga', lg[0] + 0.08, lg[1] + lg[3] / 2, 0.02 * b['width'], 0.02 * b['height'])
    expect(page.locator('.dm-workspace-toast').filter(has_text='Aucune modification enregistrée')).to_have_count(1)
    expect(page.locator(UNDO)).to_be_disabled()
    assert element(page, pid, 'ga') == avant
    # geste d'ÉLARGISSEMENT depuis l'état invalide : autorisé (le manque diminue)
    cliquer(page, 'ga', .5, .5)
    cliquer(page, 'ga', lg[0] + 0.08, lg[1] + lg[3] / 2)
    h = page.locator('.dm-chart-part__handle[data-dir="e"]').bounding_box()
    page.mouse.move(h['x'] + 3, h['y'] + 3); page.mouse.down(); page.mouse.move(h['x'] + 0.9 * b['width'], h['y'] + 3, steps=6); page.mouse.up()
    expect(page.locator(UNDO)).to_be_enabled()                # une entrée d'historique
    apres = element(page, pid, 'ga')
    assert apres['style']['layout']['legend']['w'] > 0.5
    assert apres['content'] == avant['content'] and apres['style']['sliceStyles'] == avant['style']['sliceStyles'] and apres['bindings'] == avant['bindings']
    assert page.locator(MARK).count() == 0                    # configuration redevenue valide : l'alerte disparaît
    r = boites(page, 'ga', '.dm-workspace-chart__legend text')
    assert len(r['boites']) == 12 and dedans(r['boites'], r['W'], r['H'])   # positions réelles de toutes les entrées
    page.keyboard.press('Control+z')                          # Undo / Redo puis F5
    assert page.locator(MARK).count() == 1
    page.keyboard.press('Control+y')
    assert page.locator(MARK).count() == 0
    sauve = element(page, pid, 'ga')
    page.reload(); page.wait_for_selector('[data-dm-element-id="ga"] svg')
    assert page.locator(MARK).count() == 0 and element(page, pid, 'ga')['style'] == sauve['style']


def test_d13_geste_aggravant_et_verrou(app):  # noqa: F811
    # légende élargie sur un graphique trop bas : la rétrécir aggrave le manque → refusé ; verrouillé : aucune poignée
    page, pid = prepare(app, "e.style.legendPosition = 'bottom'; e.layout.height = 0.15; e.style.layout = { legend: { x: 0, y: 0.05, w: 1, h: 0.9 } };")
    assert page.locator(MARK).count() == 1
    avant = element(page, pid, 'ga')
    cliquer(page, 'ga', .5, .5)
    lg = parts(page, 'ga')['legend']
    cliquer(page, 'ga', lg[0] + 0.08, lg[1] + lg[3] / 2)
    h = page.locator('.dm-chart-part__handle[data-dir="e"]').bounding_box()
    b = noeud(page, 'ga').bounding_box()
    page.mouse.move(h['x'] + 3, h['y'] + 3); page.mouse.down(); page.mouse.move(h['x'] - 0.8 * b['width'], h['y'] + 3, steps=6); page.mouse.up()
    expect(page.locator(UNDO)).to_be_disabled()
    assert element(page, pid, 'ga') == avant
    modifier_el(page, pid, 'ga', "e.locked = true;")
    cliquer(page, 'ga', .5, .5)
    cliquer(page, 'ga', lg[0] + 0.08, lg[1] + lg[3] / 2)
    assert page.locator('.dm-chart-part__handle').count() == 0
