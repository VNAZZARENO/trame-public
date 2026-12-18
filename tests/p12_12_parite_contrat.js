/* P12-12 — fabrique des projets reliés (JS) et leurs verdicts JS ; pytest rejoue les mêmes projets côté Python.
   Sortie JSON : { cas: [{ nom, projet, erreursJs }] }. */
'use strict';
const path = require('path');
global.window = global;
const base = path.join(__dirname, '..', 'static', 'js', 'atelier');
require(path.join(base, 'contrats.js'));
require(path.join(base, 'table-chart-link.js'));
const DM = global.DeckMaker, U = DM.utils, L = DM.tableChartLink;

function projet() {
  const p = U.createBlankProject({ now: '2026-12-10T00:00:00Z' });
  const sl = p.slides[0];
  const tb = U.createElement('table'); tb.name = 'Source';
  tb.content.columns = [{ columnKey: 'cA', header: 'Jour' }, { columnKey: 'cB', header: 'DATA 1' }, { columnKey: 'cC', header: 'DATA 2' }];
  tb.style.showHeader = true; tb.content.rows = [['Lundi', 12, 15], ['Mardi', 15, 15], ['Mercredi', 17, 19]].map((r, i) => ({ rowKey: 'r' + (i + 1),
    cells: { cA: { value: r[0], bindingId: null }, cB: { value: r[1], bindingId: null }, cC: { value: r[2], bindingId: null } } }));
  tb.style.columnStyles = tb.style.columnStyles || {};
  const ch = U.createElement('chart'); ch.bindings = []; ch.content = { chartType: 'line', xKind: 'category', series: [] };
  ch.style.seriesStyles = {}; ch.style.axisX = { show: true, title: null, format: { kind: 'text', decimals: 0, currency: null } };
  ch.tableLink = L.defaultLink(tb.elementId, { '@header': ['cA', 'cB', 'cC'], r1: ['cA', 'cB', 'cC'], r2: ['cA', 'cB', 'cC'], r3: ['cA', 'cB', 'cC'] }, { axisKey: 'cA', headerKey: '@header' });
  sl.elements = [tb, ch];
  L.normalizeProject(null, p);
  return p;
}
const cas = [];
function ajoute(nom, mut) { const p = projet(); mut(p, p.slides[0].elements[0], p.slides[0].elements[1]); cas.push({ nom, projet: p, erreursJs: U.validateProject(p).errors }); }
ajoute('valide', () => {});
ajoute('cle inconnue', (p, t, c) => { c.tableLink.extra = 1; });
ajoute('orientation invalide', (p, t, c) => { c.tableLink.orientation = 'diag'; });
ajoute('cells vide', (p, t, c) => { c.tableLink.cells = {}; });
ajoute('version 2', (p, t, c) => { c.tableLink.version = 2; });
ajoute('sur un tableau', (p, t, c) => { t.tableLink = JSON.parse(JSON.stringify(c.tableLink)); });
ajoute('serie datalodaer', (p, t, c) => { c.bindings[0].seriesId = 'ser-x'; c.bindings[0].universeId = 'uni-x'; });
ajoute('names trop long', (p, t, c) => { c.tableLink.names = { cB: 'x'.repeat(121) }; });
ajoute('kinds invalide', (p, t, c) => { c.tableLink.kinds = { cB: 'pie' }; });
ajoute('keys invalide', (p, t, c) => { c.tableLink.keys = { cB: 'zz' }; });
ajoute('colonne numerique', (p, t, c) => { c.tableLink.cells = { r1: [5] }; });
ajoute('version booleenne', (p, t, c) => { c.tableLink.version = true; });
ajoute('identites en double', (p, t, c) => { c.tableLink.keys = { cB: 's1', cC: 's1' }; });
ajoute('table supprimee reste valide', (p, t, c) => { p.slides[0].elements = [c]; L.normalizeProject(null, p); });
const dup = projet(); const d = U.duplicateProject(dup);
const copie = { elIds: d.slides[0].elements.map((e) => e.elementId), lien: d.slides[0].elements[1].tableLink.tableElementId };
console.log(JSON.stringify({ cas, copie }));
