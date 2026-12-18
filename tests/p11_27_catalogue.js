// P11-27 : logique réelle, fixtures synthétiques, aucune connexion réseau.
global.window = global; global.DeckMaker = {};
const assert = require('node:assert/strict'), fs = require('node:fs');
const base = process.argv[2];
const storage = new Map();
global.localStorage = { getItem: k => storage.get(k) || null, setItem: (k, v) => storage.set(k, v) };
for (const name of ['contrats', 'table-data', 'catalogue-navigation', 'table-data-panel']) require(base + '/static/js/atelier/' + name + '.js');
const N = DeckMaker.catalogNavigation, S = DeckMaker.panels.dataSidebarShared;
const config = JSON.parse(fs.readFileSync(base + '/trame/catalogue_classification.json', 'utf8'));
const u = (id, label, status = 'ready', count = 1) => ({ universeId: id, label, catalogueStatus: status, seriesCount: count });
const s = id => ({ seriesId: id + '|ZZINDEX Index|PX_LAST', universeId: id, ticker: 'ZZINDEX Index', field: 'PX_LAST', label: 'Indice synthétique', metadata: { currency: null, unit: null } });
const data = { universes: [u('a', 'Global macro'), u('b', 'Actions détenues hors indice'), u('new', 'Univers nouveau fictif'), u('empty', 'S&P 500', 'ready', 0), u('error', 'Options Europe', 'error', 0)], series: [s('a'), s('b'), s('new')], classification: config, sync: { status: 'ready' } };
let passed = 0;
async function test(name, fn) { await fn(); passed++; console.log('ok', name); }
function deferred() { let resolve, reject; const promise = new Promise((a, b) => { resolve = a; reject = b; }); return { promise, resolve, reject }; }
(async () => {
  await test('Univers par défaut ; préférence seule, recherche et sélection préservées', () => {
    const cat = { data, query: 'ZZINDEX', applied: 'ZZINDEX', universe: 'a', selected: data.series[0].seriesId };
    const before = JSON.stringify(data), selected = cat.selected;
    assert.equal(N.mode(cat), 'universes'); N.setMode(cat, 'categories');
    assert.equal(cat.query, 'ZZINDEX'); assert.equal(cat.applied, 'ZZINDEX'); assert.equal(cat.selected, selected);
    assert.equal(N.mode({ data }), 'categories'); N.setMode(cat, 'universes'); assert.equal(cat.universe, 'a');
    assert.equal(JSON.stringify(data), before);
  });
  await test('Arbre POC, multi-affectation sans changement d’identité, inconnus', () => {
    const ix = N.index(data);
    assert.equal(ix.records('acme/pos')[0], data.series[1]);
    assert.equal(ix.records('actions/secteurs')[0], data.series[1]);
    assert.equal(ix.records('other/unknown')[0], data.series[2]);
    assert(!ix.visible('actions/us')); assert(ix.visible('derives/options'));
    assert.equal(S.catalogUniverses(data).length, 4); // vide confirmé masqué ; panne conservée
  });
  await test('Reclassement individuel, ajout multiple et règle invalide conservatrice', () => {
    const d = structuredClone(data);
    d.classification.seriesRules = [{ seriesIds: [d.series[0].seriesId], mode: 'replace', paths: ['macro/fx', 'actions/indices'] }];
    const ix = N.index(d);
    assert.equal(ix.records('macro/eco').length, 0); assert.equal(ix.records('macro/fx')[0], d.series[0]);
    assert.equal(ix.records('actions/indices')[0], d.series[0]);
    const bad = structuredClone(d); bad.classification.seriesRules[0].paths = ['invalide'];
    assert(N.index(bad).records('other/unknown').some(v => v.seriesId === d.series[0].seriesId));
  });
  await test('Recherche globale texte/Regex et identifiants identiques entre vues', () => {
    const cat = { data, applied: 'ZZINDEX', query: 'ZZINDEX', universe: 'a', displayMode: 'universes', path: ['macro', 'eco', 'a'] };
    const ids = S.catalogSearch(cat).map(s => s.seriesId); assert.equal(ids.length, 3);
    N.setMode(cat, 'categories'); assert.deepEqual(S.catalogSearch(cat).map(s => s.seriesId), ids);
    cat.regex = true; cat.matches = data.series; assert.equal(S.catalogSearch(cat).length, 3);
    cat.regex = false; cat.applied = 'PX_LAST'; assert.equal(S.catalogSearch(cat).length, 3);
    cat.applied = ''; cat.query = ''; assert.deepEqual(S.catalogSearch(cat), [data.series[0]]);
  });
  await test('Vide confirmé réapparaît ; chemin disparu revient au parent', () => {
    const d = structuredClone(data); d.series.push(s('empty')); d.universes[3].seriesCount = 1;
    assert(N.index(d).visible('actions/us')); assert.equal(S.catalogUniverses(d).length, 5);
    const cat = { data, path: ['actions', 'us', 'empty'] }; assert.deepEqual(N.path(cat), ['actions']);
  });
  await test('Panne avec et sans cache : aucun effacement, aucune relance automatique', async () => {
    let calls = 0, fail = false;
    const cache = N.createCache(() => { calls++; return fail ? Promise.reject(Error('panne')) : data; });
    assert.equal(await cache.load(), data); fail = true;
    const stale = await cache.load(true); assert.equal(stale.series, data.series); assert.equal(stale.sync.status, 'stale');
    for (let i = 0; i < 10; i++) await cache.load(); assert.equal(calls, 2);
    let n = 0; const empty = N.createCache(() => { n++; throw Error('panne initiale'); });
    await assert.rejects(empty.load(), /panne initiale/); await assert.rejects(empty.load(), /panne initiale/); assert.equal(n, 1);
  });
  await test('Synchronisation partagée par les ouvertures et basculements', async () => {
    let calls = 0; const job = deferred(), cache = N.createCache(() => { calls++; return job.promise; });
    const a = cache.load(), b = cache.load(); assert.equal(a, b);
    job.resolve(data); await Promise.all([a, b]);
    const cat = { data }; for (let i = 0; i < 10; i++) { N.setMode(cat, i % 2 ? 'categories' : 'universes'); await cache.load(); }
    assert.equal(calls, 1);
  });
  await test('Réponse obsolète et échec obsolète ne remplacent jamais la plus récente', async () => {
    for (const failed of [false, true]) {
      const old = deferred(), fresh = deferred(); let calls = 0;
      const cache = N.createCache(() => (++calls === 1 ? old : fresh).promise);
      const a = cache.load(), b = cache.load(true), newData = { ...data, lu_le: 'nouveau' };
      await Promise.resolve(); fresh.resolve(newData); assert.equal(await b, newData);
      if (failed) old.reject(Error('erreur ancienne')); else old.resolve(data);
      assert.equal(await a, newData); assert.equal(await cache.load(), newData);
    }
  });
  await test('Réponse invalide conserve le cache connu', async () => {
    let bad = false; const cache = N.createCache(() => bad ? {} : data);
    await cache.load(); bad = true; const r = await cache.load(true);
    assert.equal(r.sync.status, 'stale'); assert.equal(r.series, data.series);
  });
  await test('Dernier échec sans cache reste une erreur malgré une ancienne réussite', async () => {
    const old = deferred(), fresh = deferred(); let n = 0;
    const cache = N.createCache(() => (++n === 1 ? old : fresh).promise);
    const a = cache.load(), b = cache.load(true); await Promise.resolve();
    fresh.reject(Error('panne récente')); await assert.rejects(b, /panne récente/);
    old.resolve(data); await assert.rejects(a, /panne récente/);
  });
  console.log(passed + ' tests JavaScript réussis');
})().catch(error => { console.error(error); process.exitCode = 1; });
