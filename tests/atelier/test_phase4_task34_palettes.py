"""Catalogue partagé : gestes Edge et refus atomiques, sans modifier les données du projet."""
import copy

from playwright.sync_api import expect
from banc_final_phase4 import final_scene  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, td
from test_tableaux_excel import onglet
from aides_ruban import ouvrir_palette, choisir_couleur, derniere_couleur
from trame import themes, projets


def test_palettes_partagees_et_projet_intact(final_scene, navigateur):
    s, p = final_scene, final_scene.page
    pid = s.create(elements_de_test())
    before = s.project(pid)
    td(p, 'r1', 'c1').click(); onglet(p, 'Accueil')
    palette = ouvrir_palette(p, 'Remplissage')
    expect(palette.get_by_role('button', name='Palette Actuelle', exact=True)).to_be_visible()
    for name in ['Contraste', 'Standard', 'Actuelle', 'Contraste']:
        b = palette.get_by_role('button', name='Palette ' + name, exact=True)
        b.click()
        expect(b).to_have_attribute('aria-pressed', 'true')
        expect(palette).to_be_visible()
    s.capture('task34_palettes')
    p.keyboard.press('Escape')
    assert s.project(pid) == before
    choisir_couleur(p, 'Remplissage', '#123456'); s.save()
    after = s.project(pid)
    assert after['slides'][0]['elements'][0]['content'] == before['slides'][0]['elements'][0]['content']
    assert after['slides'][0]['elements'][0]['bindings'] == before['slides'][0]['elements'][0]['bindings']
    assert derniere_couleur(p, 'Remplissage') == '#123456'
    palette = ouvrir_palette(p, 'Couleur du texte')
    expect(palette.get_by_role('button', name='Palette Contraste')).to_have_attribute('aria-pressed', 'true')
    palette.get_by_role('button', name='Autres couleurs…', exact=True).click()
    palette.locator('.dm-palette__hex').fill('invalid'); palette.locator('.dm-palette__hex').press('Enter')
    expect(palette.locator('.dm-palette__err')).to_contain_text('6 chiffres')
    p.keyboard.press('Escape')
    # Une autre session lit le même choix, sans dépendre du stockage local.
    ctx = navigateur.new_context(viewport={'width': 900, 'height': 700})
    q = ctx.new_page()
    try:
        q.goto(s.url + '/projets/' + pid)
        td(q, 'r1', 'c1').click(); onglet(q, 'Accueil')
        other = ouvrir_palette(q, 'Remplissage')
        expect(other.get_by_role('button', name='Palette Contraste')).to_have_attribute('aria-pressed', 'true')
        box = other.bounding_box(); assert box['y'] >= 0 and box['y'] + box['height'] <= 700
        q.keyboard.press('Escape')
        q.reload(); td(q, 'r1', 'c1').click(); onglet(q, 'Accueil')
        expect(ouvrir_palette(q, 'Couleur du texte').get_by_role('button', name='Palette Contraste')).to_have_attribute('aria-pressed', 'true')
    finally:
        ctx.close()
    p.reload(); td(p, 'r1', 'c1').click(); onglet(p, 'Accueil')
    assert derniere_couleur(p, 'Remplissage') == '#123456'
    assert s.project(pid) == after
    # Les requêtes volontairement refusées passent par APIRequestContext, pas par la console du navigateur.
    request = p.request
    current = request.get(s.url + '/api/themes').json()
    for bad in [dict(current, activePalette=[]), dict(current, revision=True), dict(current, extra=True)]:
        assert not p.evaluate('c=>DeckMaker.workspace.colorPalette.validCatalog(c)', bad)
        try:
            themes.validate(bad)
        except projets.ProjetInvalide:
            pass
        else:
            raise AssertionError('Catalogue invalide accepté en Python')
        assert request.put(s.url + '/api/themes', data={'catalog': bad, 'base': current['revision']}).status == 422
        assert request.get(s.url + '/api/themes').json() == current
    next_c = copy.deepcopy(current); next_c['activePalette'] = 'standard'
    assert request.put(s.url + '/api/themes', data={'catalog': next_c, 'base': current['revision']}).status == 200
    assert request.put(s.url + '/api/themes', data={'catalog': current, 'base': current['revision']}).status == 409
