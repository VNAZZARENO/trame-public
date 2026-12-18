import json,os
from pathlib import Path
import pytest
from test_p7_batch10a_finance import engine  # noqa: F401
from p7_14_oracles import CONFIG,GRID,NAMES,MAX_ARGS,cells,changed,oracle,close


@pytest.mark.parametrize('name,expr,address,replacement',CONFIG)
def test_each_function_against_independent_oracle(engine,name,expr,address,replacement):
    assert set(engine.evaluate('DeckMaker.formulaFunctions.names'))==set(NAMES)
    evidence=[]
    for stage,grid in [('initial',GRID),('modified',changed(GRID,address,replacement) if address else GRID)]:
        want=oracle(name,grid)
        result=engine.evaluate("""([expr,values,source])=>DeckMaker.formulaPreview.calculate(expr,r=>values[r.address],
          {functions:true,source:()=>source})""",[expr,cells(grid),want if name in ['PERF_SOURCE','PERF_YTD'] else None])
        assert result['ok'],result;close(result['value']['number'],want)
        evidence.append({'stage':stage,'inputs':cells(grid),'expression':expr,'expected':want,'actual':result})
    if os.environ.get('TRAME_P714_AUDIT'):
        out=Path(os.environ['TRAME_P714_AUDIT'])/'matrix';out.mkdir(parents=True,exist_ok=True)
        (out/(name+'.json')).write_text(json.dumps(evidence,indent=2),encoding='utf8')


@pytest.mark.parametrize('name',NAMES)
def test_each_function_rejects_invalid_arity(engine,name):
    n=MAX_ARGS[name]+1;expr='='+name+'('+(';'.join(['1']*n))+')'
    result=engine.evaluate('e=>DeckMaker.formulaPreview.calculate(e,()=>1,{functions:true})',expr)
    assert not result['ok'] and result['error']['kind']==('LIMIT' if n==129 else 'TYPE'),result
