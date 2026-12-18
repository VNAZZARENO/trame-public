"""Un parcours Edge de création, application, modification et suppression d'un thème partagé (P10-14 : éditeur à grille d'aperçu ; fond et texte de base = valeurs
communes à toutes les cellules)."""
from playwright.sync_api import expect
from banc_final_phase4 import final_scene  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, td
from test_tableaux_excel import onglet
from test_personnalisation import annuler


def th(d, k):
    return d.locator(f"[data-dm-th='{k}']")


def champ(d, k, v):
    th(d, k).fill(v)
    th(d, k).press('Enter')


def test_theme_personnalise_partage_et_styles_proteges(final_scene):
    s, p = final_scene, final_scene.page
    e = elements_de_test()[0]
    e['style']['cellStyles'] = {'r1': {'c1': {'background': '#EEEEEE'}}}
    pid = s.create([e]); before = s.element(pid)

    def open_dialog():
        td(p, 'r1', 'c1').click(); onglet(p, 'Accueil')
        p.locator('.dm-workspace-ribbon').get_by_role('button', name='Thèmes', exact=True).click()
        p.locator('.dm-themegallery [data-dm-tg=manage]').click()   # P10-21 : éditeur ouvert par « Gérer mes thèmes » de la galerie
        d = p.get_by_role('dialog', name='Thèmes personnalisés', exact=True)
        expect(d.get_by_role('button', name='Sauvegarder le thème')).to_be_enabled()
        return d

    d = open_dialog()
    th(d, 'select-all').click()
    champ(d, 'bg-hex', '#FF0000')
    d.get_by_role('button', name='Sauvegarder le thème').click()
    expect(th(d, 'status')).to_contain_text('Nom attendu')
    d.get_by_role('textbox', name='Nom du thème', exact=True).fill('Thème partagé synthétique')
    champ(d, 'tcolor-hex', 'invalid')
    expect(th(d, 'status')).to_contain_text('Couleur invalide')
    champ(d, 'tcolor-hex', '#028282')
    champ(d, 'bg-hex', '#DDEEFF')
    d.get_by_role('button', name='Sauvegarder le thème').dblclick()
    expect(th(d, 'status')).to_contain_text('Modèle enregistré')
    assert s.element(pid) == before
    s.capture('task45_personnalisation')
    d.get_by_role('button', name='Appliquer au tableau').click(); s.save()
    after = s.element(pid)
    assert after['style']['bodyColor'] == '#028282'
    assert after['style']['bodyBackground'] == '#DDEEFF'
    # P10-21 : le thème a des styles individuels (fond / texte de toutes les cellules) : ils sont APPLIQUÉS (avant P10-21 : ignorés, bug) ;
    # la personnalisation manuelle reste prioritaire (fond de r1/c1), la propriété qu'elle ne fixe pas (texte) prend le thème
    cs, avant = after['style']['cellStyles'], before['style'].get('cellStyles') or {}
    assert cs['r1']['c1'] == {'background': '#EEEEEE', 'color': '#028282'}
    for r in after['content']['rows']:
        for c in after['content']['columns']:
            manuel, v = (avant.get(r['rowKey']) or {}).get(c['columnKey']) or {}, (cs.get(r['rowKey']) or {}).get(c['columnKey']) or {}
            ligne = (before['style'].get('rowStyles') or {}).get(r['rowKey']) or {}
            attendu = dict(manuel)
            for k, t in (('background', '#DDEEFF'), ('color', '#028282')):   # manuel (cellule, puis ligne) d'abord, sinon le thème
                if k not in manuel and ligne.get(k) is None:
                    attendu[k] = t
            assert v == attendu, (r['rowKey'], c['columnKey'], v, manuel)
    assert after['content'] == before['content'] and after['bindings'] == before['bindings']
    assert td(p, 'r1', 'c1').evaluate('n=>getComputedStyle(n).backgroundColor') == 'rgb(238, 238, 238)'
    annuler(p); s.save(); assert s.element(pid) == before
    annuler(p, 'Control+y'); s.save(); assert s.element(pid) == after
    p.reload(); td(p, 'r1', 'c1').wait_for(); assert s.element(pid) == after
    d = open_dialog()
    d.locator('[data-dm-th=lib-item][title="Thème partagé synthétique"]').click()   # P10-16 : panneau Mes thèmes
    assert th(d, 'grid').locator('td').first.evaluate('n=>getComputedStyle(n).backgroundColor') == 'rgb(221, 238, 255)'
    d.get_by_role('textbox', name='Nom du thème', exact=True).fill('Modèle renommé')
    d.get_by_role('button', name='Sauvegarder le thème').click()
    expect(th(d, 'status')).to_contain_text('Modèle enregistré')
    d.locator('[data-dm-th=lib-remove]').click()
    p.get_by_role('alertdialog').get_by_role('button', name='Supprimer le thème', exact=True).click()   # P10-16 : suppression confirmée
    expect(th(d, 'status')).to_contain_text('Modèle supprimé')
    assert s.element(pid) == after
    p.set_viewport_size({'width': 900, 'height': 700})
    s.capture('task45_petite_fenetre')
    box = d.bounding_box(); assert box['y'] >= 0 and box['y'] + box['height'] <= 700
    d.get_by_role('button', name='Fermer', exact=True).click()
    d = open_dialog(); assert d.get_by_role('option', name='Modèle renommé', exact=True).count() == 0
    p.keyboard.press('Escape'); expect(d).not_to_be_visible()