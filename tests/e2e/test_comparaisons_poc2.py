"""Tests de mutation des comparaisons poc-2 des scripts e2e (T6, T9, S8) : une modification voulue passe, toute
modification non autorisée (autre passage, style, niveau, liste, paragraphe en trop, autre élément, couleur) est détectée.
Python seul, sans navigateur ni serveur ; fixtures synthétiques du contrat (tests/contrat_poc2/fixtures)."""
import copy
import json
from pathlib import Path

import pytest

from comparaisons_poc2 import elements_differents, migrer_elements, paragraphes_depuis_texte, projection, remplacer_premier

LF, CR = chr(10), chr(13)
FIXTURES = Path(__file__).resolve().parents[1] / 'contrat_poc2' / 'fixtures'


def fixture(nom):
    return json.loads((FIXTURES / nom).read_text(encoding='utf-8'))


def zone():
    return {'elementId': 'el-t', 'kind': 'text', 'content': {'text': 'Un mot ici' + LF + 'mot deux', 'paragraphs': [
        {'runs': [{'text': 'Un ', 'style': {}}, {'text': 'mot', 'style': {'bold': True}}, {'text': ' ici', 'style': {}}], 'level': 0, 'list': None},
        {'runs': [{'text': 'mot deux', 'style': {'italic': True}}], 'level': 1, 'list': {'type': 'bullet'}}]}}


# --- remplacer_premier (T6) ------------------------------------------------------------------------------------------

def test_remplacement_dans_le_seul_passage_vise():
    p = remplacer_premier(zone()['content']['paragraphs'], 'mot', 'ESSAI')
    assert [r['text'] for r in p[0]['runs']] == ['Un ', 'ESSAI', ' ici']
    assert p[0]['runs'][1]['style'] == {'bold': True}               # le style du passage est conservé
    assert p[1] == zone()['content']['paragraphs'][1]               # 2e occurrence intacte
    with pytest.raises(ValueError):
        remplacer_premier(zone()['content']['paragraphs'], 'absent', 'x')


def _attendu_t6():
    e = zone()
    paras = remplacer_premier(e['content']['paragraphs'], 'mot', 'ESSAI')
    nouveau = {k: copy.deepcopy(v) for k, v in paras[-1].items() if k != 'runs'}
    nouveau['runs'] = [{'text': 'Ligne 2', 'style': copy.deepcopy(paras[-1]['runs'][-1]['style'])}]
    e['content']['paragraphs'] = paras + [nouveau]
    e['content']['text'] = projection(e['content']['paragraphs'])
    return e


MUTATIONS_CIBLE = {
    'style d\'un autre passage': lambda e: e['content']['paragraphs'][0]['runs'][0]['style'].update(bold=True),
    'style du passage modifié perdu': lambda e: e['content']['paragraphs'][0]['runs'][1].update(style={}),
    'niveau changé': lambda e: e['content']['paragraphs'][1].update(level=0),
    'liste retirée': lambda e: e['content']['paragraphs'][1].update(list=None),
    'paragraphe en trop': lambda e: e['content']['paragraphs'].append({'runs': [{'text': '', 'style': {}}], 'level': 0, 'list': None}),
    'passages fusionnés (mise en forme perdue)': lambda e: e['content']['paragraphs'][0].update(runs=[{'text': 'Un ESSAI ici', 'style': {}}]),
    'style de la zone': lambda e: e.setdefault('style', {}).update(color='#FF0000'),
    'texte seul (projection fausse)': lambda e: e['content'].update(text='autre'),
}


@pytest.mark.parametrize('nom', MUTATIONS_CIBLE)
def test_t6_detecte_une_modification_non_autorisee_de_la_cible(nom):
    attendu, autre = _attendu_t6(), {'elementId': 'el-autre', 'kind': 'shape', 'style': {'fill': '#000000'}}
    enregistre = copy.deepcopy(attendu)
    assert not elements_differents({'el-t': attendu, 'el-autre': autre}, {'el-t': enregistre, 'el-autre': autre})   # le cas voulu passe
    MUTATIONS_CIBLE[nom](enregistre)
    assert elements_differents({'el-t': attendu, 'el-autre': autre}, {'el-t': enregistre, 'el-autre': autre}) == ['el-t']


def test_t6_detecte_un_autre_element_modifie_ou_supprime():
    ref = {'el-t': _attendu_t6(), 'el-autre': {'elementId': 'el-autre', 'kind': 'shape', 'style': {'fill': '#000000'}}}
    modifie = copy.deepcopy(ref)
    modifie['el-autre']['style']['fill'] = '#000001'
    assert elements_differents(ref, modifie) == ['el-autre']
    assert elements_differents(ref, {'el-t': ref['el-t']}) == ['el-autre']


# --- migrer_elements (T9) --------------------------------------------------------------------------------------------

def test_t9_reference_migree_egale_a_l_attendu_du_contrat_hors_valeurs_corrigees():
    """La référence locale = migration M3 seule. Sur la fixture, les éléments corrigés par M4/M6 (couleurs, image)
    DIFFÈRENT : un serveur qui changerait une valeur serait donc signalé par T0/T9."""
    ref = migrer_elements(fixture('poc1_complet.json'))
    attendu = {e['elementId']: e for s in fixture('poc1_complet.migre.json')['slides'] for e in s['elements']}
    assert sorted(elements_differents(ref, attendu)) == ['el-p1-couleurs', 'el-p1-forme', 'el-p1-image-ext']


def test_t9_detecte_une_modification_d_un_texte_ou_d_un_graphique():
    ref = migrer_elements(fixture('poc1_complet.json'))
    for eid, muter in [('el-p1-titre', lambda e: e['content']['paragraphs'][0]['runs'][0]['style'].update(bold=True)),
                       ('el-p1-multi', lambda e: e['content']['paragraphs'].pop()),
                       ('el-p1-graph', lambda e: e['content']['series'][0]['cachedPoints'][0].update(y=0)),
                       ('el-p1-tab', lambda e: e['bindings'][0].update(seriesId=None))]:
        enr = copy.deepcopy(ref)
        muter(enr[eid])
        assert elements_differents(ref, enr) == [eid], eid


# --- paragraphes_depuis_texte (S8) ------------------------------------------------------------------------------------

def test_s8_paragraphes_de_la_migration():
    assert paragraphes_depuis_texte('a' + CR + LF + 'b' + CR + LF) == [
        {'runs': [{'text': t, 'style': {}}], 'level': 0, 'list': None} for t in ('a', 'b', '')]
    assert paragraphes_depuis_texte('') == [{'runs': [{'text': '', 'style': {}}], 'level': 0, 'list': None}]
    assert projection(paragraphes_depuis_texte('x' + LF + LF + 'y')) == 'x' + LF + LF + 'y'


def test_s8_detecte_des_paragraphes_differents_de_la_migration():
    attendu = paragraphes_depuis_texte('Titre' + LF + 'suite')
    for muter in [lambda p: p[0]['runs'][0]['style'].update(color='#000000'), lambda p: p[1].update(level=2),
                  lambda p: p.pop(), lambda p: p[0].update(list={'type': 'bullet'})]:
        p = copy.deepcopy(attendu)
        muter(p)
        assert p != attendu
