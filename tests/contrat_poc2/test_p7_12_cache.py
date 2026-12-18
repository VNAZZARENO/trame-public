"""P7-12 complément (SEC-01..06) : historiques DataLoader SYNTHÉTIQUES, TTL 24 h, 5 Mo, LRU,
purges, nom d'auteur, session, repli mémoire. Aucune donnée réelle, aucun appel réseau."""
import json,os
from pathlib import Path
import pytest
from test_p7_cache_recalculation import runtime,engine  # noqa: F401

HELPERS = """
window.H={
  pts:(n,v)=>Array.from({length:n},(_,i)=>({date:'2026-01-'+String(1+i%28).padStart(2,'0'),value:v+i})),
  db:name=>new Promise((ok,ko)=>{const q=indexedDB.open('trame-calculation-'+DeckMaker.calculationCache.version+'-synthetic:'+name);
    q.onupgradeneeded=()=>['results','observations','histories','meta'].forEach(s=>q.result.createObjectStore(s,{keyPath:'key'}));
    q.onsuccess=()=>ok(q.result);q.onerror=ko}),
  all:async(name,store)=>{const db=await H.db(name);const r=await new Promise(ok=>{const q=db.transaction(store).objectStore(store).getAll();q.onsuccess=()=>ok(q.result)});db.close();return r},
  edit:async(name,fn)=>{const db=await H.db(name);await new Promise(ok=>{const tx=db.transaction('histories','readwrite'),s=tx.objectStore('histories'),q=s.getAll();
    q.onsuccess=()=>q.result.forEach(r=>{fn(r);s.put(r)});tx.oncomplete=ok});db.close()},
  opts:(ctx,extra)=>Object.assign({synthetic:true,context:'synthetic:'+ctx,projectIds:['a','b']},extra||{}),
  counter:(points)=>{const f=()=>{f.calls++;return Promise.resolve(points)};f.calls=0;return f}
};"""


@pytest.fixture(scope='module')
def rt(runtime):
    runtime.evaluate('()=>{'+HELPERS+'}')
    return runtime


def ev(rt,name,body,arg=None):
    r=rt.evaluate('async arg=>{'+body+'}',arg)
    if os.environ.get('TRAME_P712_AUDIT'):
        out=Path(os.environ['TRAME_P712_AUDIT'])/'moteur';out.mkdir(parents=True,exist_ok=True)
        (out/(name+'.json')).write_text(json.dumps(r,ensure_ascii=False,indent=2,default=str),encoding='utf8')
    return r


def test_policy_constants(rt):
    c=rt.evaluate('DeckMaker.calculationCache')
    assert c['ttl']==24*3600*1000 and c['maxBytes']==5000000 and c['fresh']==10*60*1000 and c['version']=='p712-2'


def test_results_are_not_persisted_by_default_but_reused_in_memory(rt):
    r=ev(rt,'resultats-memoire',"""const c=DeckMaker.calculationCache.create(H.opts('res'));await c.purge();
      await c.remember('a','t',{A1:{signature:'s',result:{ok:true,value:{number:4}}}},[{seriesId:'x'}]);await c.flush();
      return {mem:c.get('a','t','A1','s'),results:(await H.all('res','results')).length,obs:(await H.all('res','observations')).length}""")
    assert r['mem']['value']['number']==4 and r['results']==0 and r['obs']==0


def test_history_memory_freshness_reread_and_failures(rt):
    r=ev(rt,'historique-memoire',"""const c=DeckMaker.calculationCache.create(),f=H.counter(H.pts(3,100));
      const a=await c.history('a','S1',f);const b=await c.history('a','S1',f);await c.history('a','S1',f,true);
      const now=Date.now;Date.now=()=>now()+DeckMaker.calculationCache.fresh+1;await c.history('a','S1',f);Date.now=now;
      let fails=0;const bad=()=>{fails++;return Promise.reject(new Error('DataLoader indisponible'))};
      const e1=await c.history('a','S2',bad).catch(e=>e.message),e2=await c.history('a','S2',bad).catch(e=>e.message);
      const inv=await c.history('a','S3',()=>Promise.resolve({points:1})).catch(e=>e.message);
      const g=H.counter(H.pts(2,1));const p1=c.history('a','S4',g),p2=c.history('a','S4',g);await Promise.all([p1,p2]);
      return {same:a!==b&&JSON.stringify(a)===JSON.stringify(b),calls:f.calls,fails,e1,e2,inv,dedupe:g.calls}""")
    assert r['same'] and r['calls']==3 and r['fails']==2 and r['e2']=='DataLoader indisponible'
    assert r['inv']=='Historique DataLoader invalide.' and r['dedupe']==1


def test_history_persisted_f5_fresh_window_ttl_and_corruption(rt):
    r=ev(rt,'historique-f5-ttl',"""const o=H.opts('hist'),c=DeckMaker.calculationCache.create(o);await c.purge();
      const f=H.counter(H.pts(5,100));await c.history('a','S1',f);await c.flush();
      const stored=await H.all('hist','histories');
      const n=DeckMaker.calculationCache.create(o),g=H.counter(H.pts(5,999));const reread=await n.history('a','S1',g);
      const now=Date.now;Date.now=()=>now()+DeckMaker.calculationCache.fresh+1;
      const m=DeckMaker.calculationCache.create(o),h=H.counter(H.pts(5,7));const stale=await m.history('a','S1',h);Date.now=now;await m.flush();
      await H.edit('hist',r=>{r.payload[0].value=-1});
      const k=DeckMaker.calculationCache.create(o),i=H.counter(H.pts(5,3));const after=await k.history('a','S1',i);const st=k.status();
      await H.edit('hist',r=>{r.expires=r.fetched+DeckMaker.calculationCache.ttl+1});
      const j=DeckMaker.calculationCache.create(o),x=H.counter(H.pts(5,5));await j.history('a','S1',x);
      await H.edit('hist',r=>{r.fetched-=DeckMaker.calculationCache.ttl;r.expires-=DeckMaker.calculationCache.ttl});
      const y=DeckMaker.calculationCache.create(o);await y.history('b','S9',H.counter(H.pts(1,1)));await y.flush();
      const left=(await H.all('hist','histories')).map(r=>r.project);await y.purge();
      return {stored:stored.map(r=>({project:r.project,expires:r.expires-r.fetched,checksum:typeof r.checksum})),
        fromDb:g.calls===0&&reread[0].value===100,staleRefetched:h.calls===1&&stale[0].value===7,
        corruptRefetched:i.calls===1&&after[0].value===3,st,ttlRefused:x.calls===1,left}""")
    assert r['stored']==[{'project':'a','expires':24*3600*1000,'checksum':'string'}]
    assert r['fromDb'] and r['staleRefetched'] and r['corruptRefetched'] and r['st']=='corrupt' and r['ttlRefused']
    assert r['left']==['b'],'Une entrée expirée (24 h) doit être supprimée à la prochaine écriture'


def test_lru_project_limit_global_5mb_and_isolation(rt):
    r=ev(rt,'lru-quota',"""const D=DeckMaker.calculationCache,big=n=>H.pts(n,1);
      const one=JSON.stringify(big(1000)).length*2,o=H.opts('lru',{projectMaxBytes:Math.floor(one*2.5)});
      const c=D.create(o);await c.purge();
      await c.history('a','S1',H.counter(big(1000)));await c.flush();await new Promise(r=>setTimeout(r,5));
      await c.history('a','S2',H.counter(big(1000)));await c.flush();await new Promise(r=>setTimeout(r,5));
      const n=D.create(o);await n.history('a','S1',H.counter(big(1000)));await new Promise(r=>setTimeout(r,20));
      await c.history('a','S3',H.counter(big(1000)));await c.flush();await c.history('b','S1',H.counter(big(1000)));await c.flush();
      const keys=(await H.all('lru','histories')).map(r=>JSON.parse(r.key)[2]+'/'+JSON.parse(r.key)[4]).sort();
      await c.purge('a');const afterPurge=(await H.all('lru','histories')).map(r=>r.project);
      const outside=H.counter(big(1));await c.history('zz','S1',outside);await c.flush();
      const zz=(await H.all('lru','histories')).filter(r=>r.project==='zz').length;
      const g=D.create(H.opts('global'));await g.purge();const third=Math.floor(D.maxBytes/3/(one/1000));
      for(const s of ['G1','G2','G3']){await g.history('a',s,H.counter(big(third)));await g.flush();await new Promise(r=>setTimeout(r,5));}
      const gl=await H.all('global','histories'),total=gl.reduce((n,r)=>n+JSON.stringify(r).length*2,0);await g.purge();
      return {keys,afterPurge,zz,memoryOutside:outside.calls,gkeys:gl.map(r=>JSON.parse(r.key)[4]),total,max:D.maxBytes}""")
    assert r['keys']==['a/S1','a/S3','b/S1'],'LRU : S2 (non relu) évincé, S1 relu conservé, projet b isolé'
    assert r['afterPurge']==['b'] and r['zz']==0 and r['memoryOutside']==1
    assert r['gkeys']==['G2','G3'] and r['total']<=r['max']


def test_author_change_session_and_legacy_database(rt):
    r=ev(rt,'auteur-session',"""const D=DeckMaker.calculationCache,o=H.opts('who',{author:'Alice'});
      const legacy=await new Promise(ok=>{const q=indexedDB.open('trame-calculation-p712-1-synthetic:who');q.onsuccess=()=>{q.result.close();ok(true)}});
      const c=D.create(o);await c.purge();await c.history('a','S1',H.counter(H.pts(2,1)));await c.flush();
      const same=D.create(o),f=H.counter(H.pts(2,2));await same.history('a','S1',f);
      const other=D.create(H.opts('who',{author:'Bob'})),g=H.counter(H.pts(2,3));await other.history('a','S1',g);await other.flush();
      const afterOpen=(await H.all('who','histories')).length;
      await other.setAuthor('Chloé');const afterSet=(await H.all('who','histories')).length;
      const dbs=indexedDB.databases?(await indexedDB.databases()).map(d=>d.name):null;
      const s=H.opts('sess',{purgeOnNewSession:true});sessionStorage.removeItem('trame-cache-session:synthetic:sess');
      const s1=D.create(s);await s1.history('a','S1',H.counter(H.pts(2,1)));await s1.flush();
      const s2=D.create(s),h=H.counter(H.pts(2,9));await s2.history('a','S1',h);
      sessionStorage.removeItem('trame-cache-session:synthetic:sess');
      const s3=D.create(s),i=H.counter(H.pts(2,9));await s3.history('a','S1',i);await s3.purge();
      return {legacy,sameKept:f.calls===0,otherWiped:g.calls===1,afterOpen,afterSet,
        legacyGone:dbs===null||!dbs.includes('trame-calculation-p712-1-synthetic:who'),f5Kept:h.calls===0,newSessionWiped:i.calls===1}""")
    assert r['sameKept'] and r['otherWiped'] and r['afterOpen']==1 and r['afterSet']==0
    assert r['legacyGone'] and r['f5Kept'] and r['newSessionWiped']


def test_unavailable_quota_disabled_and_purge_during_load(rt):
    r=ev(rt,'repli-memoire',"""const D=DeckMaker.calculationCache,open=IDBFactory.prototype.open,put=IDBObjectStore.prototype.put;
      IDBFactory.prototype.open=function(){throw new Error('unavailable')};
      const u=D.create(H.opts('down')),f=H.counter(H.pts(2,1));const a=await u.history('a','S1',f);const b=await u.history('a','S1',f);
      IDBFactory.prototype.open=open;const ust=u.status();
      const q=D.create(H.opts('quota'));await q.purge();IDBObjectStore.prototype.put=function(){throw new DOMException('Quota','QuotaExceededError')};
      const g=H.counter(H.pts(2,1));const qa=await q.history('a','S1',g);await q.flush();IDBObjectStore.prototype.put=put;
      const qst=q.status(),qb=await q.history('a','S1',g);
      let opened=0;IDBFactory.prototype.open=function(){opened++;return open.apply(this,arguments)};
      const off=D.create({}),h=H.counter(H.pts(2,1));await off.history('a','S1',h);await off.history('a','S1',h);await off.hydrate('a');
      IDBFactory.prototype.open=open;
      const p=D.create(H.opts('race'));await p.purge();let release;const slow=()=>new Promise(ok=>{release=()=>ok(H.pts(2,1))});
      const pending=p.history('a','S1',slow);await new Promise(r=>setTimeout(r,10));await p.purge();release();await pending;await p.flush();
      const raced=(await H.all('race','histories')).length,again=H.counter(H.pts(2,2));await p.history('a','S1',again);await p.purge();
      return {fallback:a.length===2&&b!==a&&JSON.stringify(b)===JSON.stringify(a)&&f.calls===1,ust,quota:qa.length===2&&g.calls===1&&qb!==qa&&JSON.stringify(qb)===JSON.stringify(qa),qst,opened,offCalls:h.calls,offStatus:off.status(),raced,againCalls:again.calls}""")
    assert r['fallback'] and r['ust']=='unavailable' and r['quota'] and r['qst']=='quota'
    assert r['opened']==0 and r['offCalls']==1 and r['offStatus']=='disabled'
    assert r['raced']==0 and r['againCalls']==1,'Une lecture terminée après une purge ne doit pas être gardée'
