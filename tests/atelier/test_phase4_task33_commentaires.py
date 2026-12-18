"""Commentaires ouverts : deux sessions réelles, fils conservés après suppression de cible.

P9-05 : mêmes vérifications sur la sidebar Commentaires (la fenêtre modale TASK 33 est remplacée) ; nom déclaré TRAME
de la session (« Recette finale synthétique »), champ « Votre nom » seulement pour une session qui n'en a pas.
"""
from playwright.sync_api import expect
from banc_final_phase4 import final_scene  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, td
from test_tableaux_excel import onglet
from test_personnalisation import annuler

PANE = 'aside.dm-comments'


def open_pane(page):
    onglet(page, 'Accueil')
    page.locator('.dm-workspace-ribbon').get_by_role('button', name='Commentaires', exact=True).click()
    d = page.locator(PANE)
    expect(d.get_by_role('button', name='Nouveau')).to_be_enabled()
    return d


def action(page, card, label):
    card.get_by_role('button', name='Autres actions', exact=True).first.click()
    page.locator('.dm-workspace-menu:not([aria-hidden=true]) .dm-workspace-menu__item').filter(
        has=page.locator('.dm-workspace-menu__label', has_text=label)).first.click()


def test_commentaires_partages_reponses_et_cible_supprimee(final_scene, navigateur):
    s, p = final_scene, final_scene.page
    pid = s.create([elements_de_test()[0]]); before = s.project(pid)
    td(p, 'r1', 'c1').click()
    d = open_pane(p)
    d.get_by_role('button', name='Nouveau').click()
    d.get_by_role('button', name='Publier', exact=True).click()
    expect(d.get_by_role('status')).to_contain_text('requis')
    d.get_by_role('textbox', name='Texte du commentaire', exact=True).fill('<b>Contrôler le rendement</b>')
    d.get_by_role('button', name='Publier', exact=True).dblclick()
    expect(d.locator('.dm-comment')).to_have_count(1)                     # double clic : une seule publication
    assert d.locator('.dm-comment-text b').count() == 0                   # texte jamais interprété en HTML
    expect(d).to_contain_text('Recette finale synthétique')
    thread = d.locator('.dm-comment-thread').first
    thread.get_by_role('textbox', name='Répondre').fill('Réponse synthétique')
    thread.get_by_role('textbox', name='Répondre').press('Enter')
    expect(d.locator('.dm-comment')).to_have_count(2)
    action(p, d.locator('.dm-comment').first, 'Résoudre le fil')
    expect(d.locator('.dm-comment-thread').first).to_contain_text('Résolu')
    assert s.project(pid) == before
    s.capture('task33_commentaires_partages')
    ctx = navigateur.new_context(viewport={'width': 1000, 'height': 800})
    q = ctx.new_page(); errors = []
    q.on('pageerror', lambda e: errors.append(str(e)))
    try:
        q.goto(s.url + '/projets/' + pid); td(q, 'r1', 'c1').click()
        other = open_pane(q)
        expect(other.locator('.dm-comment')).to_have_count(2)
        other.locator('.dm-comment').first.get_by_role('button', name='Modifier', exact=True).click()
        other.locator('.dm-comments__edit').get_by_role('textbox', name='Votre nom (déclaré)').fill('Bob déclaré')
        other.locator('.dm-comments__edit textarea').fill('Texte modifié par une autre personne')
        other.get_by_role('button', name='Enregistrer le commentaire', exact=True).click()
        expect(other).to_contain_text('modifié par Bob déclaré')
        action(q, other.locator('.dm-comment').first, 'Rouvrir le fil')
        expect(other.locator('.dm-comment-thread').first).not_to_contain_text('Résolu')
    finally:
        ctx.close()
    assert not errors
    d.get_by_role('button', name='Fermer', exact=True).click()
    d = open_pane(p)                                                          # rouverte : relue du serveur
    expect(d).to_contain_text('Texte modifié par une autre personne')
    action(p, d.locator('.dm-comment--reply'), 'Supprimer la réponse')
    expect(d.locator('.dm-comment')).to_have_count(1)
    d.get_by_role('button', name='Fermer', exact=True).click()
    p.locator('[data-dm-element-id="el-tab"] .dm-workspace-handle--move').click()
    p.keyboard.press('Delete')
    s.save(); assert s.project(pid)['slides'][0]['elements'] == []
    d = open_pane(p); expect(d).to_contain_text('Objet supprimé · commentaire conservé')
    s.capture('task33_cible_supprimee')
    d.get_by_role('button', name='Nouveau').click()
    d.get_by_role('textbox', name='Texte du commentaire', exact=True).fill('Discussion sur la slide vide')
    d.get_by_role('button', name='Publier', exact=True).click()
    expect(d.locator('.dm-comment')).to_have_count(2)
    saved = p.request.get(s.url + '/api/projets/' + pid + '/commentaires').json()
    assert saved['entries'][-1]['target']['elementId'] is None
    action(p, d.locator('.dm-comment-thread').filter(has_text='Discussion sur la slide vide').locator('.dm-comment'), 'Supprimer le fil et ses réponses')
    expect(d.locator('.dm-comment')).to_have_count(1)
    d.get_by_role('button', name='Fermer', exact=True).click()
    annuler(p); s.save(); assert s.element(pid)['bindings'] == before['slides'][0]['elements'][0]['bindings']
    p.reload(); td(p, 'r1', 'c1').click()
    d = open_pane(p); expect(d).not_to_contain_text('Objet supprimé')
    # Validation et concurrence : aucun faux contrôle d'identité, révision obligatoire.
    endpoint = s.url + '/api/projets/' + pid + '/commentaires'
    c = p.request.get(endpoint).json(); cid = c['entries'][0]['id']
    for invalid in [dict(base=True, action='delete', commentId=cid), dict(base=c['revision'], action='edit', commentId=cid, text='', authorName='X'),
                    dict(base=c['revision'], action='like', commentId=cid, authorName='', liked=True),
                    dict(base=c['revision'], action='like', commentId=cid, authorName='X', liked='oui')]:
        assert p.request.put(endpoint, data=invalid).status == 422
        assert p.request.get(endpoint).json() == c
    assert p.request.put(endpoint, data=dict(base=c['revision'] - 1, action='delete', commentId=cid)).status == 409
    action(p, d.locator('.dm-comment').first, 'Supprimer le fil et ses réponses')
    expect(d.locator('.dm-comment')).to_have_count(0)
    d.get_by_role('button', name='Fermer', exact=True).click()
    assert s.element(pid) == before['slides'][0]['elements'][0]
