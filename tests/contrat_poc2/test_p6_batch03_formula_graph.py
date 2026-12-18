"""Graphe d'essais explicites, sans stockage dans les cellules du projet."""
import pytest


@pytest.fixture(scope='module')
def graph(contrat):
    contrat.add_script_tag(url='/static/js/atelier/formula-preview.js')
    contrat.add_script_tag(url='/static/js/atelier/formula-preview-graph.js')
    return contrat


def calculate(page, formulas, values=None):
    return page.evaluate('([formulas,values])=>DeckMaker.formulaPreviewGraph.calculate(formulas,r=>values[r.address])',[formulas,values or {}])


def test_chain_and_diamond_recompute_from_raw_cells(graph):
    formulas={'C1':'=B1/A1-1','D1':'=C1*100','E1':'=C1+D1'}
    r=calculate(graph,formulas,{'A1':100,'B1':110})
    assert r['ok'] and r['mode']=='preview'
    assert abs(r['results']['C1']['value']['number']-.1)<1e-14
    assert abs(r['results']['D1']['value']['number']-10)<1e-12
    assert abs(r['results']['E1']['value']['number']-10.1)<1e-12
    changed=calculate(graph,formulas,{'A1':100,'B1':120})
    assert abs(changed['results']['E1']['value']['number']-20.2)<1e-12


@pytest.mark.parametrize('formulas,cyclic',[({'C1':'=C1+1'},['C1']),
    ({'C1':'=D1+1','D1':'=C1+1'},['C1','D1']),
    ({'C1':'=D1+1','D1':'=E1+1','E1':'=D1+1','F1':'=7'},['C1','D1','E1']),
    ({'C1':'=A1:C1'},['C1'])])
def test_cycles_and_dependent_errors(graph,formulas,cyclic):
    r=calculate(graph,formulas)
    assert r['ok'] and r['cycles']
    assert all(r['results'][key]['error']['kind']=='CYCLE' for key in cyclic)
    if 'F1' in formulas:assert r['results']['F1']['value']['number']==7


@pytest.mark.parametrize('formula,kind',[('=A1/0','DIVISION'),('=A1+B1','EMPTY'),('=ZZ999+1','REFERENCE'),('=1+','SYNTAX'),('=SOMME(A1:A2)','SYNTAX')])
def test_errors_propagate_without_zero_or_execution(graph,formula,kind):
    r=calculate(graph,{'C1':formula,'D1':'=C1*2'},{'A1':10,'B1':None})
    assert r['results']['C1']['error']['kind']==kind
    assert r['results']['D1']['error']['kind']==kind


def test_source_text_is_never_interpreted_as_an_expression(graph):
    r=calculate(graph,{'C1':'=A1+1'},{'A1':'=1+1'})
    assert r['results']['C1']['error']['kind']=='TYPE'


def test_ranges_absolute_and_mixed_references_are_bounded(graph):
    r=graph.evaluate("()=>DeckMaker.formulaPreviewGraph.references('=$A1:B$2+A1')")
    assert r['ok'] and [x['address'] for x in r['value']]==['A1','B1','A2','B2']
    assert graph.evaluate("()=>DeckMaker.formulaPreviewGraph.references('=A1:XFD1048576')")['error']['kind']=='LIMIT'


def test_map_and_address_limits(graph):
    # JSON.parse conserve la clef propre __proto__ ; le transport d'objets Playwright la filtre.
    assert graph.evaluate('()=>DeckMaker.formulaPreviewGraph.calculate(JSON.parse(\'{"__proto__":"=1"}\'))')['error']['kind']=='REFERENCE'
    assert calculate(graph,{f'A{i}':'=1' for i in range(1,130)})['error']['kind']=='LIMIT'
