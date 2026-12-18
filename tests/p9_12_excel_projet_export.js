// Construit, avec le VRAI module excel-automation.js, un projet contenant un tableau (actualisé v1 -> v2, agrandi) et un
// graphique (personnalisé en violet puis actualisé) reliés à Excel ; l'écrit en JSON pour l'export PowerPoint (Python).
global.window = global; global.DeckMaker = {};
const fs = require('fs');
const base = process.argv[2];
require(base + '/static/js/atelier/contrats.js');
require(base + '/static/js/atelier/excel-automation.js');
const fx = require(process.argv[3]);
const U = DeckMaker.utils, X = DeckMaker.excelAutomation, SIZE = { widthPt: 960, heightPt: 540 };
const meta = v => ({ name: 'Perf', source: fx[v].source, sha256: fx[v].sha });
let T = X.build(fx[1].objs[0], Object.assign(meta(1), { name: 'Tableau performances' }), SIZE);
const rB = T.excelLink.keys.rows.find(r => r[0] === 'Fonds B')[1];
T.style.cellStyles[rB] = Object.assign(T.style.cellStyles[rB] || {}, { c3: { background: '#7030A0', color: '#FFFFFF', bold: true } });
T.layout.x = 0.04; T.layout.y = 0.08;
T = X.apply(T, fx[2].objs[0], X.compare(T, T.excelLink, fx[2].objs[0]), { sha256: fx[2].sha }, SIZE).element;
let G = X.build(fx[1].objs[2], Object.assign(meta(1), { name: 'Graphique performance' }), SIZE);
G.style.seriesStyles[G.excelLink.keys.series[0][1]].color = '#7030A0';
G.layout = { x: 0.52, y: 0.08, width: 0.44, height: 0.45, rotation: 0 };
G = X.apply(G, fx[2].objs[2], X.compare(G, G.excelLink, fx[2].objs[2]), { sha256: fx[2].sha }, SIZE).element;
let P = X.build(fx[2].objs[3], Object.assign(meta(2), { name: 'Allocation' }), SIZE);
P.layout = { x: 0.52, y: 0.56, width: 0.3, height: 0.4, rotation: 0 };
const projet = { schemaVersion: 'poc-2', projectId: 'prj-excelrecette', name: 'Recette P9-12', sourceKind: 'blank', reportingDate: null, slideSize: SIZE,
  slides: [{ slideId: 'sld-1', name: null, background: '#FFFFFF', elements: [T, G, P] }] };
const v = U.validateProject(projet);
if (!v.ok) { console.log(v.errors); process.exit(1); }
fs.writeFileSync(process.argv[4], JSON.stringify(projet));
console.log("projet ecrit");
