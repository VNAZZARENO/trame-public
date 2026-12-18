"""Orientation : vrai PowerPoint synthétique converti, deux slides, gestes Edge et refus explicite."""
import copy

from playwright.sync_api import expect
from pptx import Presentation
from pptx.util import Inches
from pptx.chart.data import CategoryChartData
from pptx.enum.chart import XL_CHART_TYPE

from config import Settings
from trame import conversion, projets
from banc_final_phase4 import final_scene  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_tableaux_excel import onglet
from test_personnalisation import annuler
from test_bordures_visibles_task07 import zoom


def test_orientation_vide_import_et_persistance(final_scene, tmp_path):
    s, p = final_scene, final_scene.page
    pres = Presentation(); pres.slide_width = Inches(10); pres.slide_height = Inches(7.5)
    a = pres.slides.add_slide(pres.slide_layouts[6]); pres.slides.add_slide(pres.slide_layouts[6])
    a.shapes.add_textbox(Inches(.3), Inches(.3), Inches(5), Inches(.8)).text = 'Import synthétique 4:3'
    a.shapes.add_table(2, 2, Inches(.3), Inches(1.5), Inches(4), Inches(1.5))
    chart = CategoryChartData(); chart.categories = ['A', 'B']; chart.add_series('Série fictive', [12, -3])
    a.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(5), Inches(1.5), Inches(4), Inches(3), chart)
    source = tmp_path / 'orientation.pptx'; pres.save(source)
    imported, _ = conversion.convertir(Settings(data_dir=tmp_path), source, None, source.name)
    imported['slides'][0]['elements'][0]['locked'] = True
    pid = s.create([]); original = s.project(pid)
    imported.update(projectId=pid, trame=original['trame'])
    r = p.request.put(s.url + '/api/projets/' + pid, data={'projet': imported, 'auteur': 'Test', 'base': original['trame']['revision']})
    assert r.status == 200, r.text()
    s.open(pid); before = s.project(pid)

    def orientation(label):
        onglet(p, 'Affichage')
        p.locator('.dm-workspace-ribbon').get_by_role('button', name='Orientation de la slide', exact=True).click()
        p.get_by_role('menuitem', name=label, exact=True).click()

    def ratio():
        b = p.locator('.dm-workspace-slide').bounding_box(); return b['width'] / b['height']

    assert abs(ratio() - 4 / 3) < .01
    orientation('Portrait'); expect(p.locator('.dm-workspace-toasts')).to_contain_text('Orientation refusée')
    s.save(); assert s.project(pid)['slides'] == before['slides']
    thumbs = p.locator('.dm-workspace-thumb')
    thumbs.nth(1).click(); orientation('Portrait'); s.save()
    portrait = s.project(pid)
    assert portrait['slides'][0] == before['slides'][0]
    assert portrait['slides'][1] == dict(before['slides'][1], orientation='portrait')
    assert portrait['slideSize'] == before['slideSize']
    assert abs(ratio() - .75) < .01
    frames = p.locator('.dm-workspace-thumb__frame')
    for i, wanted in enumerate([4 / 3, .75]):
        b = frames.nth(i).bounding_box(); assert abs(b['width'] / b['height'] - wanted) < .03
    s.capture('task37_orientations_mixtes')
    annuler(p); s.save(); assert s.project(pid)['slides'] == before['slides']
    annuler(p, 'Control+y'); s.save(); assert s.project(pid)['slides'] == portrait['slides']
    for level in [.75, 1, 1.5]:
        zoom(p, level); assert abs(ratio() - .75) < .01
    p.get_by_role('button', name='Exporter', exact=False).first.click()
    d = p.get_by_role('dialog', name='Export mixte refusé', exact=True)
    expect(d).to_contain_text('taille unique'); d.get_by_role('button', name='Compris').click()
    p.reload(); p.locator('.dm-workspace-slide').wait_for()
    thumbs.nth(1).click(); assert abs(ratio() - .75) < .01
    # Insertion après le changement : l'orientation devient immuable tant que l'objet est présent.
    onglet(p, 'Insertion'); p.locator('.dm-workspace-ribbon').get_by_role('button', name='Zone de texte', exact=True).click()
    s.save(); with_text = s.project(pid)
    assert len(with_text['slides'][1]['elements']) == 1
    orientation('Paysage'); s.save(); assert s.project(pid)['slides'] == with_text['slides']
    expect(p.locator('.dm-workspace-toasts')).to_contain_text('Orientation refusée')
    s.capture('task37_portrait_avec_texte')
    for value in [None, 'diagonal', {}, True, 'portrait', 'landscape']:
        candidate = copy.deepcopy(with_text); candidate['slides'][0]['orientation'] = value
        assert p.evaluate('p=>DeckMaker.utils.validateProject(p).ok', candidate) == (not projets.erreurs(candidate)) == (value in ['portrait', 'landscape'])


def test_collage_entre_orientations_garde_les_dimensions_physiques(final_scene):
    """Décision : paysage ↔ portrait, largeur et hauteur en points conservées ; trop grand : refusé, rien ne change."""
    s, p = final_scene, final_scene.page
    s.create([])
    shapes = p.evaluate("""() => [['rect', .70, .05, .20, .15], ['large', .05, .60, .90, .12]].map(([id, x, y, width, height]) =>
      Object.assign(DeckMaker.utils.createElement('shape'), {elementId: id, name: id, layout: {x, y, width, height, rotation: 30}}))""")
    pid = s.create(shapes)
    project = s.project(pid); blank = copy.deepcopy(project['slides'][0]); blank.update(slideId='sld-portrait-test', elements=[], orientation='portrait')
    project['slides'].append(blank)
    assert p.request.put(s.url + '/api/projets/' + pid, data={'projet': project, 'auteur': 'Test', 'base': project['trame']['revision']}).status == 200
    s.open(pid); thumbs = p.locator('.dm-workspace-thumb')
    W, H = project['slideSize']['widthPt'], project['slideSize']['heightPt']
    p.locator('.dm-workspace-slide [data-dm-element-id="rect"]').click(); p.keyboard.press('Control+c')
    thumbs.nth(1).click(); p.keyboard.press('Control+v'); s.save()
    pasted = s.project(pid)['slides'][1]['elements']; assert len(pasted) == 1
    l = pasted[0]['layout']
    assert abs(l['width'] * H - .20 * W) < .01 and abs(l['height'] * W - .15 * H) < .01 and l['rotation'] == 30
    assert 0 <= l['x'] and l['x'] + l['width'] <= 1 + 1e-9
    thumbs.nth(0).click(); p.locator('.dm-workspace-slide [data-dm-element-id="large"]').click(); p.keyboard.press('Control+c')
    before = s.project(pid); thumbs.nth(1).click(); p.keyboard.press('Control+v')
    expect(p.locator('.dm-workspace-toasts')).to_contain_text('ne tient pas dans cette slide')
    s.save(); assert s.project(pid)['slides'] == before['slides']
