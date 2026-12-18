"""P7-12 clôture : défaut A (réponses DataLoader concurrentes) et défaut B (mutation du cache),
plus quotas par projet / somme de projets / entrée trop grande. Données SYNTHÉTIQUES uniquement."""
import pytest
from test_p7_12_cache import rt,ev,runtime,engine  # noqa: F401

DEFER = """
window.Q={
  defer:()=>{let ok,ko;const p=new Promise((a,b)=>{ok=a;ko=b});const f=()=>{f.calls++;return p};f.calls=0;f.ok=ok;f.ko=ko;return f},
  one:v=>[{date:'2026-01-02',value:v,meta:{source:'SYNTH',tags:['a',{k:v}]}}],
  val:pts=>pts[0].value,
  tick:()=>new Promise(r=>setTimeout(r,15)),
  hold:()=>{const sd=SubtleCrypto.prototype.digest,g={held:0};let go;const gate=new Promise(r=>go=r);
    SubtleCrypto.prototype.digest=function(...x){return g.held++===0?gate.then(()=>sd.apply(this,x)):sd.apply(this,x)};
    g.release=()=>{SubtleCrypto.prototype.digest=sd;go()};return g}
};"""


@pytest.fixture(scope='module')
def q(rt):
    rt.evaluate('()=>{'+DEFER+'}');return rt


def test_A_older_refresh_never_overwrites_newer_memory_idb_and_f5(q):
    r=ev(q,'A-concurrence',"""const o=H.opts('concA'),D=DeckMaker.calculationCache,c=D.create(o);await c.purge();
      const f1=Q.defer(),f2=Q.defer();const p1=c.history('a','S1',f1,true),p2=c.history('a','S1',f2,true);
      f2.ok(Q.one(200));const v2=Q.val(await p2);await Q.tick();f1.ok(Q.one(100));const v1=Q.val(await p1);await c.flush();await Q.tick();await c.flush();
      const none=Q.defer(),mem=Q.val(await c.history('a','S1',none));
      const idb=(await H.all('concA','histories')).map(r=>r.payload[0].value);
      const n=D.create(o),f5=Q.defer(),reload=Q.val(await n.history('a','S1',f5));await n.purge();
      return {v1,v2,mem,idb,reload,calls:none.calls+f5.calls}""")
    assert r['v2']==200 and r['v1']==100,'Chaque demandeur reçoit sa propre réponse'
    assert r['mem']==200 and r['idb']==[200] and r['reload']==200 and r['calls']==0,r


def test_A_reject_purge_project_and_late_responses(q):
    r=ev(q,'A-erreurs-purge-projets',"""const o=H.opts('concB'),c=DeckMaker.calculationCache.create(o);await c.purge();
      const a1=Q.defer(),a2=Q.defer();const p1=c.history('a','S1',a1,true),p2=c.history('a','S1',a2,true);
      a2.ko(new Error('réseau'));const e2=await p2.catch(e=>e.message);a1.ok(Q.one(100));await p1;await c.flush();
      const rej=Q.val(await c.history('a','S1',Q.defer()));
      const b1=Q.defer();const pb=c.history('a','S2',b1,true);await Q.tick();await c.purge('a');b1.ok(Q.one(300));await pb;await c.flush();
      const afterPurge=(await H.all('concB','histories')).filter(r=>JSON.parse(r.key)[4]==='S2').length;
      const reload=Q.defer();const pr=c.history('a','S2',reload);reload.ok(Q.one(301));const purged=Q.val(await pr);
      const x=Q.defer(),y=Q.defer();const px=c.history('a','S3',x,true),py=c.history('b','S3',y,true);
      y.ok(Q.one(2));x.ok(Q.one(1));await Promise.all([px,py]);await c.flush();
      const pa=Q.val(await c.history('a','S3',Q.defer())),pbb=Q.val(await c.history('b','S3',Q.defer()));
      const z=Q.defer();const pz=c.history('b','S4',z,true);await Q.tick();await c.purge();z.ok(Q.one(9));await pz;await c.flush();
      const late=(await H.all('concB','histories')).length;
      const s1=Q.defer();const m1=c.history('a','S5',s1),m2=c.history('a','S5',s1);s1.ok(Q.one(5));const [r1,r2]=await Promise.all([m1,m2]);
      r1[0].value=-1;r1[0].meta.tags[1].k=-1;
      return {e2,rej,afterPurge,purged,reloadCalls:reload.calls,pa,pbb,late,dedupe:s1.calls,independent:r2[0].value===5&&r2[0].meta.tags[1].k===5}""")
    assert r['e2']=='réseau' and r['rej']==100,'Une requête plus récente en échec ne bloque pas la réponse valide antérieure'
    assert r['afterPurge']==0 and r['purged']==301 and r['reloadCalls']==1,'Réponse arrivée après purge jamais gardée'
    assert r['pa']==1 and r['pbb']==2 and r['late']==0
    assert r['dedupe']==1 and r['independent'],'Demandes simultanées dédoublonnées, copies indépendantes'


@pytest.mark.parametrize('mode',['memoire','indexeddb','repli'])
def test_B_cache_values_isolated_from_source_and_consumers(q,mode):
    r=ev(q,'B-mutation-'+mode,"""const D=DeckMaker.calculationCache,open=IDBFactory.prototype.open;
      if(arg==='repli')IDBFactory.prototype.open=function(){throw new Error('unavailable')};
      const c=D.create(arg==='memoire'?{}:H.opts('mut-'+arg));await c.purge();
      const src=Q.one(50);const first=await c.history('a','S1',()=>Promise.resolve(src));
      src[0].value=777;src[0].meta.tags[1].k=777;first[0].value=888;await c.flush();
      const read1=await c.history('a','S1',Q.defer());read1[0].value=999;read1[0].meta.tags[1].k=999;read1.push({date:'x',value:0});
      const read2=await c.history('a','S1',Q.defer());IDBFactory.prototype.open=open;
      let f5=null;if(arg==='indexeddb'){const n=D.create(H.opts('mut-'+arg));const g=await n.history('a','S1',Q.defer());f5=[g[0].value,g[0].meta.tags[1].k,g.length];await n.purge();}
      await c.purge();
      return {read1:[50,50],read2:[read2[0].value,read2[0].meta.tags[1].k,read2.length,read2[0].meta.source],f5}""",mode)
    assert r['read2']==[50,50,1,'SYNTH'],r
    if mode=='indexeddb':assert r['f5']==[50,50,1],r


def test_quota_single_entry_project_sum_and_default(q):
    r=ev(q,'quotas-projets',"""const D=DeckMaker.calculationCache,big=n=>H.pts(n,1),one=JSON.stringify(big(1000)).length*2;
      const lim=H.opts('qp',{projectMaxBytes:one*2}),c=D.create(lim);await c.purge();
      const huge=Q.defer();const ph=c.history('a','BIG',huge);huge.ok(big(3000));const got=(await ph).length;await c.flush();
      const again=Q.defer();const pa=c.history('a','BIG',again);again.ok(big(3000));await pa;
      const stored=(await H.all('qp','histories')).length;
      const s=D.create(H.opts('qsum'));await s.purge();const part=Math.floor(D.maxBytes*0.4/(one/1000));
      for(const [p,k] of [['a','S1'],['b','S1'],['a','S2']]){await s.history(p,k,H.counter(big(part)));await s.flush();await Q.tick();}
      const sum=await H.all('qsum','histories'),total=sum.reduce((n,r)=>n+JSON.stringify(r).length*2,0);await s.purge();
      return {got,stored,again:again.calls,keys:sum.map(r=>r.project+'/'+JSON.parse(r.key)[4]).sort(),total,max:D.maxBytes}""")
    assert r['got']==3000 and r['stored']==0 and r['again']==1,'Entrée > limite projet : rendue, jamais gardée'
    assert r['keys']==['a/S2','b/S1'] and r['total']<=r['max'],'Somme de projets ≤ 5 Mo, LRU global entre projets'

def test_C_delayed_lru_touch_never_rewrites_older_payload_or_purged_entry(q):
    # Vrai chemin readHistory() : la lecture IndexedDB (100) est retenue APRÈS son get (contrôle d'empreinte) ;
    # une actualisation enregistre 200 ; la mise à jour LRU de l'ancienne lecture ne doit jamais réécrire 100.
    r=ev(q,'C-lru-concurrence',"""const o=H.opts('lruC'),D=DeckMaker.calculationCache,c=D.create(o);await c.purge();
      for(const s of ['S1','S2'])await c.history('a',s,()=>Promise.resolve(Q.one(100)));await c.flush();
      const s1=()=>H.all('lruC','histories').then(a=>a.filter(r=>JSON.parse(r.key)[4]==='S1').map(r=>r.payload[0].value));
      const g=Q.hold(),n=D.create(o),reader=n.history('a','S1',Q.defer());while(!g.held)await Q.tick();
      const fresh=Q.val(await n.history('a','S1',()=>Promise.resolve(Q.one(200)),true));await n.flush();
      g.release();const old=Q.val(await reader);await Q.tick();await n.flush();await Q.tick();
      const mem=Q.val(await n.history('a','S1',Q.defer())),idb=await s1();
      const m=D.create(o),f5=Q.defer(),reload=Q.val(await m.history('a','S1',f5));
      const g2=Q.hold(),p=D.create(o),load=H.counter(Q.one(300)),late=p.history('a','S2',load);while(!g2.held)await Q.tick();
      await p.purge('a');g2.release();const got=Q.val(await late);await Q.tick();await p.flush();await Q.tick();
      const left=(await H.all('lruC','histories')).length;await c.purge();
      return {fresh,old,mem,idb,reload,calls:f5.calls,got,loads:load.calls,left}""")
    assert r['fresh']==200 and r['old']==100,'Chaque demandeur reçoit sa propre réponse'
    assert r['mem']==200 and r['idb']==[200] and r['reload']==200 and r['calls']==0,r
    assert r['got']==300 and r['loads']==1 and r['left']==0,'Purge pendant une lecture : aucune entrée restaurée'


@pytest.mark.parametrize('mode',['concurrent','inchangee','purge'])
def test_D_corrupt_entry_delete_is_conditional(q,mode):
    # Vrai chemin readHistory() : entrée corrompue lue, contrôle d'empreinte retenu ; pendant ce temps une actualisation
    # écrit 300 (concurrent) ou une purge passe. La suppression de l'entrée corrompue ne doit viser QUE cette entrée.
    r=ev(q,'D-corrompue-'+mode,"""const name='corr-'+arg,o=H.opts(name),D=DeckMaker.calculationCache,c=D.create(o);await c.purge();
      await c.history('a','S1',()=>Promise.resolve(Q.one(100)));await c.flush();await H.edit(name,r=>{r.payload[0].value=-1});
      const g=Q.hold(),n=D.create(o),reader=n.history('a','S1',()=>Promise.reject(new Error('reseau'))).then(Q.val,e=>e.message);
      while(!g.held)await Q.tick();let fresh=null,reload=null,calls=null;
      if(arg==='concurrent'){fresh=Q.val(await n.history('a','S1',()=>Promise.resolve(Q.one(300)),true));await n.flush();}
      if(arg==='purge')await n.purge('a');
      g.release();const got=await reader,st=n.status();await Q.tick();await n.flush();await Q.tick();
      const idb=(await H.all(name,'histories')).map(r=>r.payload[0].value);
      if(arg==='concurrent'){const m=D.create(o),f5=H.counter(Q.one(999));reload=Q.val(await m.history('a','S1',f5));calls=f5.calls;}
      await c.purge();return {fresh,got,st,idb,reload,calls}""",mode)
    assert r['got']=='reseau' and r['st']=='corrupt',r
    if mode=='concurrent':assert r['fresh']==300 and r['idb']==[300] and r['reload']==300 and r['calls']==0,r
    else:assert r['idb']==[],'Entrée corrompue inchangée supprimée ; rien restauré après purge'
