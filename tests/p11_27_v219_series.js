// Fixtures synthétiques : aucune série du DataLoader réel, aucune lecture d'historique.
global.window = global; global.DeckMaker = {};
const assert = require('node:assert/strict'), base = process.argv[2];
for (const n of ['contrats', 'element-ops', 'catalogue-series']) require(base + '/static/js/atelier/' + n + '.js');
const CS = DeckMaker.catalogSeries;
const serie = (u, field, ticker = 'MXEF Index') => ({ seriesId: u + '|' + ticker + '|' + field, ticker, field, universeId: u, description: 'Indice synthétique', metadata: { currency: null, unit: null, observationFrequency: null, coverageStart: null, coverageEnd: null }, samplePoints: [] });
const rows = [serie('u1','price'),serie('u2','price'),serie('u3','price'),...['EPS','Pxtobook','best_eps','best_pe','ivol'].map(f=>serie('u3',f))];
let passed = 0;
function test(name, fn) { fn(); passed++; console.log('ok', name); }
test('MXEF : huit séries, trois sources price, six champs, aucune fusion', () => {
  const before = JSON.stringify(rows), g = CS.groups(rows);
  assert.equal(g.length, 1); assert.equal(g[0].series.length, 8);
  assert.equal(new Set(g[0].series.map(s=>s.field)).size, 6);
  assert.equal(g[0].series[0], rows[0]); assert.equal(JSON.stringify(rows), before);
});
test('Repli par défaut et dépliage indépendant de plusieurs tickers', () => {
  const b = CS.create(), data = rows.concat([serie('u1','EPS','ZZOTHER Index')]);
  assert(!CS.html(data,b,200).includes('<tbody>'));
  b.expanded.add('MXEF Index'); b.expanded.add('ZZOTHER Index');
  assert.equal((CS.html(data,b,200).match(/<tbody>/g)||[]).length,2);
});
test('Le regroupement précède la limite : aucun champ tronqué dans un ticker', () => {
  const data = Array.from({length:450},(_,i)=>serie('u'+i,'field'+i));
  data.push(serie('last','price','ZZOTHER Index'));
  const b = CS.create(); b.expanded.add('MXEF Index');
  const html = CS.html(data,b,1);
  assert.equal((html.match(/data-cs-series=/g)||[]).length,450);
  assert(html.includes('Afficher plus de tickers (1)'));
});
test('Sélection exacte, ordonnée, conservée entre recherches, sans doublons', () => {
  const b = CS.create(); CS.choose(b,rows[2],true); CS.choose(b,rows[0],true); CS.choose(b,rows[2],true);
  assert(CS.html([rows[7]],b,200).includes('<b>2 sélectionnée(s)</b>'));
  assert.deepEqual([...b.selected.keys()],[rows[2].seriesId,rows[0].seriesId]);
  assert(CS.tray(b).includes('2 série(s) sélectionnée(s)'));
  CS.choose(b,rows[2],false); assert.deepEqual([...b.selected.keys()],[rows[0].seriesId]);
});
test('Métadonnées inconnues : aucune devise ou couche inférée du ticker', () => {
  const b=CS.create(); b.expanded.add('MXEF Index');
  const html=CS.html(rows,b,200);
  assert.equal((html.match(/Devise inconnue/g)||[]).length,8);
  assert.equal((html.match(/Couche inconnue/g)||[]).length,8);
  assert(html.includes(rows[0].seriesId) && html.includes(rows[1].seriesId));
});
test('La limite individuelle texte remplace explicitement la sélection précédente', () => {
  const b=CS.create(1); CS.choose(b,rows[0],true); CS.choose(b,rows[1],true);
  assert.deepEqual([...b.selected.keys()],[rows[1].seriesId]);
  assert(CS.html(rows,b,200).includes('Une seule série pour cette destination'));
});
test('Panne : sélection conservée, incertitude explicite ; disparition confirmée : sélection conservée avec alerte (contrat V223)', () => {
  const b=CS.create(); CS.choose(b,rows[0],true); CS.choose(b,rows[1],true);
  CS.reconcile(b,{series:[rows[1]],sync:{status:'partial'}}); assert.equal(b.selected.size,2);
  assert.equal(b.availability.get(rows[0].seriesId),'unverified');
  CS.reconcile(b,{series:[rows[1]],sync:{status:'ready'}});   // V223 : plus de retrait automatique, la série reste sélectionnée et signalée
  assert.deepEqual([...b.selected.keys()],[rows[0].seriesId,rows[1].seriesId]);
  assert.equal(b.availability.get(rows[0].seriesId),'missing'); assert(CS.blockReason(b).includes(rows[0].seriesId));
  CS.choose(b,rows[0],false); assert.deepEqual([...b.selected.keys()],[rows[1].seriesId]); assert.equal(CS.blockReason(b),null);   // retrait uniquement volontaire
});
test('Libellés échappés ; aucune interprétation HTML de métadonnée', () => {
  const row=serie('<script>','<img onerror=alert(1)>','<svg onload=alert(1)>'), b=CS.create(); b.expanded.add(row.ticker);
  const html=CS.html([row],b,200); assert(!html.includes('<svg onload')); assert(html.includes('&lt;img'));
});
test('Ajout pur des séries : anciennes données intactes, limite existante respectée', () => {
  const ops=DeckMaker.workspace.ops07, original=DeckMaker.utils.createElement('chart'), before=JSON.stringify(original);
  let e=original;
  while (e.content.series.length<DeckMaker.contracts.LIMITS.chartMaxSeries) { const add=ops.addSeries(e); assert(add.ok); e=add.replace; }
  assert(!ops.addSeries(e).ok); assert.equal(JSON.stringify(original),before);
  assert.deepEqual(e.content.series.slice(0,original.content.series.length),original.content.series);
});
console.log(passed+' tests V219 réussis');
