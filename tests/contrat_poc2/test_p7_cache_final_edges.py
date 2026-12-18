"""Cas limites ajoutés à la clôture ; reproduits sur e602707 avant correctif."""
import os,subprocess
import pytest
from test_p7_cache_recalculation import runtime,engine,SETUP  # noqa: F401


@pytest.fixture(scope='module',autouse=True)
def selected_version(runtime):
    if os.environ.get('TRAME_FINAL_COMPARE_BASE')=='1':
        for name in ['formula-preview-graph','calculation-cache','recalculation']:
            source=subprocess.check_output(['git','show','e6027072012e47ceae9fe50245766c7312ed293b:static/js/atelier/'+name+'.js']).decode('utf8')
            runtime.add_script_tag(content=source)


@pytest.mark.parametrize('bound',['count','bytes'])
def test_hydration_keeps_global_memory_bounded(runtime,bound):
    result=runtime.evaluate("""async bound=>{
      const D=DeckMaker,o={synthetic:true,context:'synthetic:final-'+bound,projectIds:['a','b'],persistResults:true};
      const original=D.calculationCache.create(o);await original.purge();
      const entry=(i)=>({signature:bound==='bytes'?'x'.repeat(Math.floor(D.calculationCache.maxBytes*0.33)):'s'+i,result:{ok:true,value:{number:i}}});
      const n=bound==='count'?200:1,entries={};for(let i=1;i<=n;i++)entries['A'+i]=entry(i);
      const writer=D.calculationCache.create(o);await writer.remember('a','t',entries,[]);await original.hydrate('a');
      const first=original.get('a','t','A1',entry(1).signature);await writer.remember('b','t',entries,[]);await original.hydrate('b');
      const old=bound==='count'?original.get('a','t','A2',entry(2).signature):original.get('a','t','A1',entry(1).signature),fresh=original.get('b','t','A1',entry(1).signature);
      await writer.purge();return {first,old,fresh};
    }""",bound)
    assert result['first']['value']['number']==1 and result['fresh']['value']['number']==1
    assert result['old'] is None,'La mémoire doit respecter les bornes après plusieurs hydrate()'


def test_purging_one_project_preserves_other_project_memory(runtime):
    result=runtime.evaluate("""async()=>{
      const c=DeckMaker.calculationCache.create(),entry={A1:{signature:'s',result:{ok:true,value:{number:7}}}};
      await c.remember('a','t',entry,[]);await c.remember('b','t',entry,[]);await c.purge('a');
      return {a:c.get('a','t','A1','s'),b:c.get('b','t','A1','s')};
    }""")
    assert result['a'] is None and result['b']['value']['number']==7


def test_silent_indexeddb_open_cannot_block_workspace_indefinitely(runtime):
    result=runtime.evaluate("""async()=>{
      const old=IDBFactory.prototype.open;IDBFactory.prototype.open=()=>({});
      try{
        const c=DeckMaker.calculationCache.create({synthetic:true,context:'synthetic:never-opens',projectIds:['p']});
        const finished=await Promise.race([c.hydrate('p').then(()=>true),new Promise(r=>setTimeout(()=>r(false),3500))]);
        return {finished,status:c.status()};
      }finally{IDBFactory.prototype.open=old;}
    }""")
    assert result=={'finished':True,'status':'unavailable'}


def test_synchronous_second_read_failure_does_not_leave_unhandled_rejection(runtime):
    result=runtime.evaluate("""async()=>{
      const D=DeckMaker,t=D.utils.createElement('table');let applies=0,unhandled=[];
      const listener=e=>{unhandled.push(String(e.reason));e.preventDefault()};window.addEventListener('unhandledrejection',listener);
      t.bindings=['a','b'].map(id=>({bindingId:id,role:'cell',seriesId:id,dateRule:{kind:'report'}}));
      t.content.rows[0].cells.c1={value:10,bindingId:'a'};t.content.rows[0].cells.c2={value:20,bindingId:'b'};
      const project={reportingDate:'2026-08-31',slides:[{slideId:'s',elements:[t]}]};
      const c=D.recalculation.create({getProject:()=>structuredClone(project),points:id=>{
        if(id==='a')return Promise.reject(Error('first async failure'));throw Error('second synchronous failure');
      },apply:()=>{applies++;return {ok:true}}});
      const result=await c.run(true);await new Promise(r=>setTimeout(r,50));window.removeEventListener('unhandledrejection',listener);
      return {result,applies,unhandled,state:c.state()};
    }""")
    assert not result['result']['ok'] and result['applies']==0 and result['state']['kind']=='failure'
    assert result['unhandled']==[]


@pytest.mark.parametrize('old_response',['success','failure'])
def test_older_concurrent_refresh_never_replaces_new_success(runtime,old_response):
    result=runtime.evaluate("""async kind=>{
      const D=DeckMaker,t=D.utils.createElement('table');let pending=[],applies=0;
      t.bindings=[{bindingId:'a',role:'cell',seriesId:'a',dateRule:{kind:'report'}}];t.content.rows[0].cells.c1={value:10,bindingId:'a'};
      window.TRAME_PARIS_TODAY='2026-08-31';/* P11-08 : horloge Paris injectée */
      const project={reportingDate:'2026-08-31',slides:[{slideId:'s',elements:[t]}]};
      const c=D.recalculation.create({getProject:()=>structuredClone(project),points:()=>new Promise((resolve,reject)=>pending.push({resolve,reject})),
        apply:(before,updates)=>{applies++;t.content.rows[0].cells.c1.value=updates[0].value;return {ok:true}}});
      const first=c.run(true);await new Promise(r=>setTimeout(r,0));const second=c.run(true);await new Promise(r=>setTimeout(r,0));
      pending[1].resolve([{date:'2026-08-31',value:105}]);await second;
      if(kind==='success')pending[0].resolve([{date:'2026-08-31',value:999}]);else pending[0].reject(Error('old failure'));
      const old=await first;return {old,applies,value:t.content.rows[0].cells.c1.value,state:c.state()};
    }""",old_response)
    assert not result['old']['ok'] and result['applies']==1 and result['value']==105 and result['state']['kind']=='fresh'


def test_valid_text_and_boolean_results_also_reuse_unchanged_dependencies(runtime):
    runtime.evaluate(SETUP)
    first=runtime.evaluate("""()=>{
      table.content.rows[0].cells.b.formula.expr='=SI(A1>0;"haut";"bas")';
      table.content.rows[0].cells.c.formula.expr='=SIERREUR(B1*2;3)';
      table.content.rows[0].cells.d.formula.expr='=SI(1=1;VRAI;FAUX)';return compute();
    }""")
    assert first['results']['B1']['value']['number']=='haut'
    assert first['results']['D1']['value']['number'] is True
    assert first['results']['C1']['ok'] and first['results']['C1']['value']['number']==3
    second=runtime.evaluate('compute()');assert second['evaluated']==[]
    third=runtime.evaluate('()=>{table.content.rows[0].cells.a.value=-1;return compute()}')
    assert set(third['evaluated'])=={'B1','C1'} and third['reused']==['D1']
    assert third['results']['B1']['value']['number']=='bas' and third['results']['C1']['value']['number']==3
