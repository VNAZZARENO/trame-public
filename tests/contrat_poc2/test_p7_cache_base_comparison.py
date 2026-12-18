"""Comparaison en lecture seule avec les sources Git AVANT ; aucune intégration."""
import math
import subprocess
from test_p7_batch10a_finance import engine  # noqa: F401

BASE='27607027e4bb0c9cdfca048890e462424f572f76'


def test_base_float_parser_and_full_table_recalculation(engine):
    page=engine.context.new_page()
    try:
        page.goto(engine.url)
        for name in ['formula-preview','formula-functions','formula-preview-graph','calculation-contract','calculation-model','table-data','period-return-preview','date-selection','period-performance','formula-source']:
            source=subprocess.check_output(['git','show',BASE+':static/js/atelier/'+name+'.js']).decode('utf8')
            page.add_script_tag(content=source)
        page.evaluate("window.TRAME_CALCULATION_CAPABILITIES={contract:'trame-calc-1',formulaSources:'trame-source-1'}")
        r=page.evaluate("""()=>{
          const D=DeckMaker;let calls=0;const calculate=D.formulaPreview.calculate;
          D.formulaPreview.calculate=function(){calls++;return calculate.apply(this,arguments)};
          const a=D.formulaPreview.calculate('=PERF(105;100)',()=>undefined,{functions:true});
          const code=D.formulaPreview.calculate('=window.alert(1)',()=>undefined,{functions:true});
          const formulas={B1:'=A1+1',C1:'=B1*2',D1:'=7'};
          calls=0;D.formulaPreviewGraph.calculate(formulas,()=>100,{functions:true});const first=calls;
          calls=0;D.formulaPreviewGraph.calculate(formulas,()=>100,{functions:true});
          return {raw:a.value.number,security:code.error.kind,first,second:calls,cache:!!D.calculationCache};
        }""")
        assert r['raw']==0.050000000000000044
        assert math.isclose(r['raw'],.05,rel_tol=0,abs_tol=8*math.ulp(.05))
        assert r['security']=='NAME' and r['first']==r['second']==3 and not r['cache']
        print('BASE comparison:',r)
    finally:page.close()
