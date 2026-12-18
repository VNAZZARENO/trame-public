global.window=global; global.DeckMaker={};
const assert=require('node:assert/strict'), base=process.argv[2];
require(base+'/static/js/atelier/catalogue-series.js');
const CS=DeckMaker.catalogSeries;
const A={seriesId:'u|A|price',ticker:'A',field:'price',universeId:'u'}, B={seriesId:'u|B|price',ticker:'B',field:'price',universeId:'u'};
const complete=series=>({series,sync:{status:'ready'}});
function selected(limit){const b=CS.create(limit);CS.choose(b,A,true);if(limit!==1)CS.choose(b,B,true);return b;}
let passed=0;
async function test(name,fn){await fn();passed++;console.log('ok',name);}
(async()=>{
  await test('Disparition complète : A et B conservées dans le même ordre, alerte explicite',()=>{
    const b=selected();CS.reconcile(b,complete([B]));
    assert.deepEqual([...b.selected.keys()],[A.seriesId,B.seriesId]);assert.equal(b.availability.get(A.seriesId),'missing');
    assert(CS.blockReason(b).includes(A.seriesId));b.trayOpen=true;assert(CS.tray(b).includes('disparition confirmée'));
  });
  await test('Réapparition par le même ID : disponibilité rétablie, ordre et paramètres intacts',()=>{
    const b=selected(), op={basket:b,seriesSpecs:{[A.seriesId]:{perf:false,date:'2026-10-30'},[B.seriesId]:{perf:true,start:'2026-10-01',end:'2026-11-20'}}};
    const before=JSON.stringify(op.seriesSpecs);CS.reconcile(b,complete([B]));
    CS.reconcile(b,complete([B,{...A,label:'A actualisée'}]));
    assert.equal(CS.blockReason(b),null);assert.deepEqual([...b.selected.keys()],[A.seriesId,B.seriesId]);assert.equal(JSON.stringify(op.seriesSpecs),before);
  });
  await test('Aucun remplacement par ticker/champ ; le nouvel ID reste distinct',()=>{
    const b=selected();CS.reconcile(b,complete([B,{...A,seriesId:'autre|A|price'}]));
    assert.equal(b.availability.get(A.seriesId),'missing');assert(!b.selected.has('autre|A|price'));
  });
  await test('Retrait volontaire : blocage levé, aucune résurrection automatique',()=>{
    const b=selected();CS.reconcile(b,complete([B]));CS.choose(b,A,false);
    assert.equal(CS.blockReason(b),null);CS.reconcile(b,complete([A,B]));assert.deepEqual([...b.selected.keys()],[B.seriesId]);
  });
  await test('Panne/partiel sans A : incertitude explicite, jamais suppression ni fausse disparition confirmée',()=>{
    for(const status of ['partial','stale']){const b=selected();CS.reconcile(b,{series:[B],sync:{status}});
      assert.equal(b.selected.size,2);assert.equal(b.availability.get(A.seriesId),'unverified');assert(CS.blockReason(b).includes('non vérifiée'));
    }
  });
  await test('Cache ancien ou univers en erreur ne restaurent pas une absence confirmée',()=>{
    const b=selected();CS.reconcile(b,complete([B]));
    for(const status of ['stale','partial'])CS.reconcile(b,{series:[A,B],sync:{status},universes:[{universeId:'u',catalogueStatus:'error'}]});
    assert.equal(b.availability.get(A.seriesId),'missing');assert(CS.blockReason(b));
    CS.reconcile(b,{series:[A,B],sync:{status:'partial'},universes:[{universeId:'u',catalogueStatus:'ready'}]});assert.equal(CS.blockReason(b),null);
  });
  await test('Sélection individuelle : une indisponible ne peut pas être remplacée implicitement',()=>{
    const b=selected(1);CS.reconcile(b,complete([B]));assert.equal(CS.choose(b,B,true),false);
    assert.deepEqual([...b.selected.keys()],[A.seriesId]);CS.choose(b,A,false);assert(CS.choose(b,B,true));
  });
  await test('Contrôle avant écriture : relit le cache courant, bloque puis autorise après rétablissement',async()=>{
    const b=selected();let writes=0,reads=0, snapshot=complete([B]);
    const insert=async()=>{await CS.verify(b,()=>{reads++;return snapshot;});if(!CS.blockReason(b))writes++;};
    await insert();assert.equal(writes,0);snapshot=complete([A,B]);await insert();assert.equal(writes,1);assert.equal(reads,2);
  });
  await test('Réponse contradictoire ready/univers en erreur ne confirme aucune disparition',()=>{
    const b=selected();CS.reconcile(b,{series:[B],sync:{status:'ready'},universes:[{universeId:'u',catalogueStatus:'error'}]});
    assert.equal(b.availability.get(A.seriesId),'unverified');assert.equal(b.selected.size,2);
  });
  await test('Réponse asynchrone obsolète : ni restauration, ni fausse disparition, ni échec ancien', async () => {
    function deferred(){let resolve;const promise=new Promise(r=>{resolve=r;});return {promise,resolve};}
    const gone=selected(),lateGone=deferred(),olderGone=CS.verify(gone,()=>lateGone.promise);
    await CS.verify(gone,()=>complete([B]));
    assert.equal(gone.availability.get(A.seriesId),'missing');
    lateGone.resolve(complete([A,B]));
    await assert.rejects(olderGone,e=>e&&e.stale);
    assert.equal(gone.availability.get(A.seriesId),'missing');
    assert.deepEqual([...gone.selected.keys()],[A.seriesId,B.seriesId]);
    const back=selected(),lateBack=deferred(),olderBack=CS.verify(back,()=>lateBack.promise);
    await CS.verify(back,()=>complete([A,B]));
    lateBack.resolve(complete([B]));
    await assert.rejects(olderBack,e=>e&&e.stale);
    assert.equal(back.availability.get(A.seriesId),'available');
    assert.equal(CS.blockReason(back),null);
    const failed=selected(),lateFail=deferred(),olderFail=CS.verify(failed,()=>lateFail.promise);
    CS.reconcile(failed,complete([B]));
    await assert.rejects(CS.verify(failed,()=>Promise.reject(new Error('panne'))),/panne/);
    lateFail.resolve(complete([A,B]));
    await assert.rejects(olderFail,e=>e&&e.stale);
    assert.equal(failed.availability.get(A.seriesId),'missing');
    assert.equal(failed.selected.size,2);
  });
  console.log(passed+' cas V223 réussis');
})().catch(e=>{console.error(e);process.exitCode=1;});
