"""P7-12/13 : cache facultatif, signatures exactes, graphe et orchestration synthétiques."""
import pytest
from test_p7_batch10a_finance import engine  # noqa: F401


@pytest.fixture(scope='module')
def runtime(engine):
    for name in ['calculation-cache','recalculation']:
        engine.add_script_tag(url='/static/js/atelier/'+name+'.js')
    return engine


SETUP = """() => {
 const D=DeckMaker; window.cache=D.calculationCache.create();
 window.table=D.utils.createElement('table'); table.elementId='cache-table';table.style.showHeader=false;
 table.content.columns=['a','b','c','d'].map(k=>({columnKey:k,header:k}));
 table.content.rows=[{rowKey:'r',cells:{a:{value:100,bindingId:null},b:{value:null,bindingId:null,formula:D.calculationModel.formula('=A1+1')},
 c:{value:null,bindingId:null,formula:D.calculationModel.formula('=B1*2')},d:{value:null,bindingId:null,formula:D.calculationModel.formula('=7')}}}];
 table.bindings=[];table.style.columnStyles={};
 window.compute=(report='2026-08-31',force=false)=>D.calculationModel.recalculate(table,report,{cache,projectId:'synthetic-project',force});
 return compute();
}"""


def test_incremental_transitive_and_independent(runtime):
    assert set(runtime.evaluate(SETUP)['evaluated'])=={'B1','C1','D1'}
    r=runtime.evaluate('compute()');assert r['evaluated']==[] and set(r['reused'])=={'B1','C1','D1'}
    r=runtime.evaluate('()=>{table.content.rows[0].cells.a.value=105;return compute()}')
    assert set(r['evaluated'])=={'B1','C1'} and r['reused']==['D1']
    assert r['results']['C1']['value']['number']==212
    r=runtime.evaluate("compute('2026-09-30')");assert r['evaluated']==[], 'Reporting sans dépendance temporelle'
    r=runtime.evaluate("()=>{table.content.rows[0].cells.b.formula.expr='=A1+2';return compute()}")
    assert set(r['evaluated'])=={'B1','C1'}
    assert set(runtime.evaluate("compute(undefined,true)")['evaluated'])=={'B1','C1','D1'}


@pytest.mark.parametrize('expression,kind',[('=B1','CYCLE'),('=C1','CYCLE'),('=Z9','REFERENCE'),('=A1','EMPTY'),('=window.alert(1)','NAME')])
def test_explicit_errors_never_cached_as_zero(runtime,expression,kind):
    runtime.evaluate(SETUP)
    r=runtime.evaluate("e=>{table.content.rows[0].cells.a.value=null;table.content.rows[0].cells.b.formula.expr=e;return compute()}",expression)
    assert r['results']['B1']['error']['kind']==kind
    assert r['results']['C1']['error']['kind']==kind
    assert runtime.evaluate('table.content.rows[0].cells.b.value') is None


@pytest.mark.parametrize('change', ['formula','value','engine','series','unit','format','frequency','reporting-rule','reporting','deleted'])
def test_exact_invalidation(runtime,change):
    runtime.evaluate(SETUP)
    result=runtime.evaluate("""change=>{
      const b=table.content.rows[0].cells.b;b.formula.sourceBindingId='s';
      table.bindings=[{bindingId:'s',role:'series',seriesId:'synthetic|A|NAV',dateRule:{kind:'report'},performance:{period:'1M'}}];
      // Utiliser une expression numérique valide ; la provenance reste dans sa signature.
      compute(); const old=b.formula.signature; let report='2026-08-31',engine=DeckMaker.calculationCache.engine;
      if(change==='formula')b.formula.expr='=A1+2';
      if(change==='value')table.content.rows[0].cells.a.value=101;
      if(change==='engine')DeckMaker.calculationCache.engine+='-changed';
      if(change==='series')table.bindings[0].seriesId='synthetic|B|NAV';
      if(change==='unit')table.bindings[0].unit='EUR';
      if(change==='format')table.style.cellStyles={r:{a:{format:{kind:'percent',percentBasis:'fraction'}}}};
      if(change==='frequency')table.bindings[0].frequency=260;
      if(change==='reporting-rule')table.bindings[0].dateRule={kind:'fixed',date:'2026-08-31'};
      if(change==='reporting')report='2026-09-30';
      if(change==='deleted')delete table.content.rows[0].cells.a;
      const r=compute(report);DeckMaker.calculationCache.engine=engine;return {r,changed:b.formula.signature!==old};
    }""",change)
    assert set(result['r']['evaluated'])==({'B1','C1','D1'} if change=='engine' else {'B1','C1'}) and result['changed']
    assert result['r']['reused']==([] if change=='engine' else ['D1'])


@pytest.mark.parametrize('fault',['valid','corrupt','metadata','missing','quota','unavailable','version','two-tabs','sensitive-disabled','wrong-project','purge'])
def test_indexeddb_reload_and_fallback(runtime,fault):
    result=runtime.evaluate("""async fault=>{
      const D=DeckMaker,opts={synthetic:true,context:'synthetic:test-'+fault,projectIds:['synthetic-project'],persistResults:true};
      window.cache=D.calculationCache.create(opts);await cache.purge();
      const entry={A1:{signature:'exact snapshot',result:{ok:true,value:{number:0.05}}}};
      const originalOpen=IDBFactory.prototype.open,originalPut=IDBObjectStore.prototype.put;
      if(fault==='quota')IDBObjectStore.prototype.put=function(){throw new DOMException('Quota','QuotaExceededError')};
      if(fault==='unavailable'){IDBFactory.prototype.open=function(){throw new Error('unavailable')};cache=D.calculationCache.create(opts);}
      if(fault==='sensitive-disabled')cache=D.calculationCache.create({synthetic:false,context:opts.context,projectIds:opts.projectIds});
      await cache.remember('synthetic-project','t',entry,[{seriesId:'synthetic',value:105}]);
      const writeStatus=cache.status();
      IDBFactory.prototype.open=originalOpen;IDBObjectStore.prototype.put=originalPut;
      if(['corrupt','metadata','version'].includes(fault))await new Promise((resolve,reject)=>{
        const r=indexedDB.open('trame-calculation-'+D.calculationCache.version+'-'+opts.context);
        r.onsuccess=()=>{const db=r.result,tx=db.transaction('results','readwrite'),s=tx.objectStore('results'),get=s.getAll();
          get.onsuccess=()=>{const item=get.result[0];if(fault==='corrupt')item.payload.result.value.number=999;else if(fault==='metadata')delete item.expires;else item.engine='old';s.put(item)};
          tx.oncomplete=()=>{db.close();resolve()};tx.onerror=reject};
      });
      if(fault==='purge')await cache.purge('synthetic-project');
      const next=D.calculationCache.create(fault==='sensitive-disabled'?{}:opts);
      await next.hydrate(fault==='wrong-project'?'another-project':'synthetic-project');
      let got=next.get('synthetic-project','t','A1','exact snapshot');
      if(fault==='missing')got=next.get('synthetic-project','t','A1','different snapshot');
      if(fault==='two-tabs'){
        await Promise.all([cache.remember('synthetic-project','t',entry,[]),next.remember('synthetic-project','t',{A1:{signature:'new',result:{ok:true,value:{number:7}}}},[])]);
        await next.hydrate('synthetic-project');
        if(next.get('synthetic-project','t','A1','new'))got={ok:true,value:{number:0.05}};
      }
      const status=next.status();await next.purge();return {got,status,writeStatus};
    }""",fault)
    if fault in ['valid','two-tabs']:assert result['got']['value']['number']==.05
    else:assert result['got'] is None
    if fault=='quota':assert result['writeStatus']=='quota'
    if fault in ['corrupt','metadata']:assert result['status']=='corrupt'
    if fault=='sensitive-disabled':assert result['status']=='disabled'


@pytest.mark.parametrize('scenario',['local','remote','failure','late','cancel','changed','reject'])
def test_orchestration_atomicity(runtime,scenario):
    result=runtime.evaluate("""async scenario=>{
      const D=DeckMaker;window.TRAME_PARIS_TODAY='2026-08-31';/* P11-08 : horloge Paris injectée, l'ancre n'est plus project.reportingDate */let project={projectId:'p',reportingDate:'2026-08-31',slides:[{slideId:'s',elements:[]}]},applies=0,reads=0,finish;
      const table=D.utils.createElement('table');table.elementId='t';table.style.showHeader=false;
      table.bindings=[{bindingId:'b',role:'cell',seriesId:'synthetic',universeId:'u',dateRule:{kind:'report'}}];
      table.content.rows[0].cells.c1={value:12,bindingId:'b'};project.slides[0].elements.push(table);
      const c=D.recalculation.create({getProject:()=>structuredClone(project),points:()=>{reads++;
        if(scenario==='failure')return Promise.reject(Error('DataLoader indisponible'));
        if(['late','cancel','changed'].includes(scenario))return new Promise(r=>finish=r);
        return [{date:'2026-08-31',value:15}];},
        apply:(before,updates,force)=>{applies++;return {ok:scenario!=='reject',updates,force}}});
      const pending=c.run(scenario!=='local');
      if(scenario==='cancel')c.cancel();
      if(scenario==='changed')project.reportingDate='2026-09-30';
      if(scenario==='late'){c.cancel();await c.run(false);}
      if(finish)finish([{date:'2026-08-31',value:15}]);
      const result=await pending;return {applies,reads,result,state:c.state(),raw:table.content.rows[0].cells.c1.value};
    }""",scenario)
    assert result['raw']==12
    if scenario in ['failure','cancel','changed']:assert result['applies']==0 and not result['result']['ok']
    elif scenario=='late':assert result['applies']==1 and not result['result']['ok']
    else:assert result['applies']==1
    if scenario=='local':assert result['reads']==0 and result['result']['force']
    if scenario=='remote':assert result['state']['kind']=='fresh' and result['result']['updates'][0]['value']==15
    if scenario in ['failure','changed','reject']:assert result['state']['kind']=='failure'


def test_expiration_bounds_and_real_second_tab(runtime):
    result=runtime.evaluate("""async()=>{
      const D=DeckMaker,o={synthetic:true,context:'synthetic:tabs',projectIds:['p'],persistResults:true};
      window.tabCache=D.calculationCache.create(o);await tabCache.purge();
      await tabCache.remember('p','t',{A1:{signature:'first',result:{ok:true,value:{number:1}}}},[]);
      return o;
    }""")
    other=runtime.context.new_page()
    try:
        other.goto(runtime.url);other.add_script_tag(url='/static/js/atelier/calculation-cache.js')
        assert other.evaluate("""async o=>{window.second=DeckMaker.calculationCache.create(o);await second.hydrate('p');
          const got=second.get('p','t','A1','first');await second.remember('p','t',{A1:{signature:'second',result:{ok:true,value:{number:2}}}},[]);return got.value.number}""",result)==1
        assert runtime.evaluate("""async()=>{await tabCache.hydrate('p');return [tabCache.get('p','t','A1','first'),tabCache.get('p','t','A1','second').value.number]}""")==[None,2]
        expired=runtime.evaluate("""async()=>{
          const now=Date.now;Date.now=()=>now()+DeckMaker.calculationCache.ttl+10;
          const cached=tabCache.get('p','t','A1','second');await tabCache.hydrate('p');
          Date.now=now;await tabCache.purge();return cached;
        }""")
        assert expired is None
    finally:other.close()


def test_sensitive_off_without_storage_and_bounded_cache(runtime):
    r=runtime.evaluate("""async()=>{
      const D=DeckMaker,c=D.calculationCache.create({context:'synthetic:bad',projectIds:['p']});
      let opened=0,old=IDBFactory.prototype.open;IDBFactory.prototype.open=function(){opened++;return old.apply(this,arguments)};
      await c.hydrate('p');await c.remember('p','t',{A1:{signature:'s',result:{ok:true,value:{number:5}}}},[]);await c.purge();
      IDBFactory.prototype.open=old;
      const opts={synthetic:true,context:'synthetic:bounded',projectIds:['p'],persistResults:true},b=D.calculationCache.create(opts);await b.purge();
      let entries={};for(let i=0;i<300;i++)entries['A'+(i+1)]={signature:'s'+i,result:{ok:true,value:{number:i}}};
      await b.remember('p','t',entries,[]);const n=D.calculationCache.create(opts);await n.hydrate('p');
      const first=n.get('p','t','A1','s0'),last=n.get('p','t','A300','s299');await n.purge();
      return {opened,status:c.status(),first,last};
    }""")
    assert r['opened']==0 and r['status']=='disabled' and r['first'] is None and r['last']['value']['number']==299


def test_multiple_sources_no_partial_commit_and_latest_warning(runtime):
    r=runtime.evaluate("""async()=>{
      const D=DeckMaker,t=D.utils.createElement('table');let applies=0;
      t.bindings=[{bindingId:'a',role:'cell',seriesId:'a',dateRule:{kind:'report'}},{bindingId:'b',role:'cell',seriesId:'b',dateRule:{kind:'report'}}];
      t.content.rows[0].cells.c1={value:10,bindingId:'a'};t.content.rows[0].cells.c2={value:20,bindingId:'b'};
      const project={reportingDate:'2026-08-31',slides:[{slideId:'s',elements:[t]}]};
      const h={getProject:()=>structuredClone(project),points:id=>id==='a'?[{date:'2026-08-31',value:15}]:Promise.reject(Error('second source fails')),
        apply:()=>{applies++;return {ok:true}}};
      let c=D.recalculation.create(h);await c.run(true);let failed=c.state();
      t.bindings.pop();t.content.rows[0].cells.c2={value:20,bindingId:null};t.bindings[0].dateRule={kind:'latest'};
      h.points=()=>[{date:'2020-01-01',value:15}];c=D.recalculation.create(h);await c.run(true);
      return {failed,applies,warning:c.state()};
    }""")
    assert r['failed']['kind']=='failure' and r['applies']==1 and r['warning']['kind']=='warning'


def test_120_formulas_measured_without_numeric_target(runtime):
    r=runtime.evaluate("""()=>{
      const D=DeckMaker,t=D.utils.createElement('table');t.elementId='bench';t.style.showHeader=false;t.style.columnStyles={};t.bindings=[];
      t.content.columns=Array.from({length:122},(_,i)=>({columnKey:'k'+i,header:''}));
      t.content.rows=[{rowKey:'r',cells:Object.fromEntries(t.content.columns.map((c,i)=>[c.columnKey,i<2?{value:100,bindingId:null}:
        {value:null,bindingId:null,formula:D.calculationModel.formula('='+ (i===2?'A1':'B1')+'+'+i)}]))}];
      const cache=D.calculationCache.create(),timings={full:[],cached:[],incremental:[]};let counts;
      for(let i=0;i<20;i++){
        let start=performance.now();D.calculationModel.recalculate(t,null,{cache,force:true,projectId:'bench'});timings.full.push(performance.now()-start);
        start=performance.now();let reused=D.calculationModel.recalculate(t,null,{cache,projectId:'bench'});timings.cached.push(performance.now()-start);
        t.content.rows[0].cells.k0.value++;start=performance.now();let changed=D.calculationModel.recalculate(t,null,{cache,projectId:'bench'});
        timings.incremental.push(performance.now()-start);counts=[reused.evaluated.length,changed.evaluated.length,changed.reused.length];
      }
      return {timings,counts,functions:D.formulaFunctions.names.length};
    }""")
    assert r['counts']==[0,1,119] and r['functions']==35
    print('MEASURED_120_FORMULAS',r)
