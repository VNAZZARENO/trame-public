"""P10-26 : parité JS / Python du contrat de performance level-return-2 (bornes quelconques, ancre enregistrée). Anciens level-return-1 inchangés (voir test_p6_batch04_contract)."""
import copy

import pytest

from trame.calculations import errors


def sample():
    """Performance 5J au 05/01/2026 (2026-01-05 = ancre) : début 31/12/2025 (niveau 100), fin 05/01/2026 (niveau 110) -> +10 %."""
    return {'calculationContract': 'trame-calc-1', 'reportingDate': None, 'slides': [{'elements': [{
        'kind': 'table', 'content': {'rows': [{'cells': {'c1': {'value': 0.1, 'bindingId': None, 'formula': {
            'expr': '=PERF(110;100)', 'dialect': 'trame-fr-1', 'state': 'valid', 'error': None, 'signature': 'v1:0123abcd'}}}}]},
        'style': {'format': {'kind': 'percent', 'percentBasis': 'fraction'}}, 'bindings': [{
            'role': 'cell', 'seriesId': 'fixture|SYNTHETIC|IDX', 'dateRule': {'kind': 'report'},
            'observation': {'requested': '2026-01-05', 'observed': '2026-01-05'}, 'performance': {
                'version': 'level-return-2', 'startRule': {'kind': 'offset', 'n': 5, 'unit': 'days'}, 'maxAgeDays': 7, 'anchor': '2026-01-05',
                'source': {'kind': 'price_level', 'currency': 'UNKNOWN', 'distributions': 'unknown', 'sameSeries': True},
                'start': {'requested': '2025-12-31', 'observed': '2025-12-31', 'value': 100},
                'end': {'requested': '2026-01-05', 'observed': '2026-01-05', 'value': 110}}}]}]}]}


@pytest.fixture(scope='module')
def contract(contrat):
    contrat.add_script_tag(url='/static/js/atelier/calculation-contract.js')
    return contrat


CASES = [
    ([], None, True),
    (['performance', 'startRule'], {'kind': 'ytd'}, True),                                   # YTD : 31/12/2025 = début demandé
    (['performance', 'startRule'], {'kind': 'offset', 'n': 6, 'unit': 'days'}, False),       # règle incohérente avec la borne enregistrée (30/12)
    (['performance', 'startRule'], {'kind': 'offset', 'n': 5, 'unit': 'days', 'reference': '2026-01-05'}, False),   # ancrage manuel interdit
    (['performance', 'startRule'], {'kind': 'fixed', 'date': '2025-12-31'}, True),
    (['performance', 'startRule'], {'kind': 'bidon'}, False),
    (['performance', 'anchor'], '2026-01-06', False),                                         # ancre incohérente avec les bornes (06/01 - 5 j = 01/01)
    (['performance', 'anchor'], 'hier', False),
    (['performance', 'end', 'requested'], '2026-01-06', False),                               # borne future par rapport à l'ancre
    (['performance', 'start', 'value'], 0, False),                                            # dénominateur nul
    (['performance', 'start', 'value'], -100, True),                                        # seul le dénominateur nul est refusé (aucune qualification de série)
    (['performance', 'end', 'value'], 0, True),                                               # fin nulle : -100 % mathématiquement valide
    (['performance', 'end', 'observed'], '2025-12-30', False),                                # observation antérieure au début
    (['performance', 'end', 'observed'], '2026-01-06', False),                                # observation postérieure à la date demandée
    (['performance', 'maxAgeDays'], 401, False),
    (['performance', 'maxAgeDays'], 0, True),
    (['performance', 'extra'], 1, False),
    (['performance', 'source', 'sameSeries'], False, False),
    (['performance', 'version'], 'level-return-3', False),
]


@pytest.mark.parametrize('path,value,valid', CASES)
def test_contrat_v2_parite_acceptation_refus(contract, path, value, valid):
    p = sample()
    if path:
        target = p['slides'][0]['elements'][0]['bindings'][0]
        for k in path[:-1]:
            target = target[k]
        target[path[-1]] = value
    py = errors(copy.deepcopy(p))
    js = contract.evaluate('p=>DeckMaker.calculationContract.errors(p)', p)
    assert (not py) == valid, py
    assert (not js) == valid, js


def test_contrat_v2_borne_fixe_et_fin_fixe():
    p = sample()
    b = p['slides'][0]['elements'][0]['bindings'][0]
    b['dateRule'] = {'kind': 'fixed', 'date': '2026-01-02'}
    b['observation'] = {'requested': '2026-01-02', 'observed': '2026-01-02'}
    b['performance']['startRule'] = {'kind': 'fixed', 'date': '2025-12-31'}
    b['performance']['end'] = {'requested': '2026-01-02', 'observed': '2026-01-02', 'value': 105}
    p['slides'][0]['elements'][0]['content']['rows'][0]['cells']['c1']['value'] = 0.05
    assert not errors(copy.deepcopy(p)), errors(copy.deepcopy(p))
