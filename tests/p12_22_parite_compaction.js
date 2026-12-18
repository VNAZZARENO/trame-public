/* P12-22 : rowLayout (rendu réel du Workspace) sur des tableaux donnés en JSON, pour la comparaison avec l'export Python.
   Usage : node tests/p12_22_parite_compaction.js <racine> <tableaux.json> → JSON [{pad, hx, k, overflow}] sur stdout. */
'use strict';
const fs = require('node:fs'), path = require('node:path');
global.window = global; global.DeckMaker = {};
const root = path.resolve(process.argv[2]);
for (const n of ['contrats.js', 'element-ops.js', 'table-render.js']) require(path.join(root, 'static/js/atelier', n));
const R = DeckMaker.workspace.tables;
const cas = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
process.stdout.write(JSON.stringify(cas.map(c => { const f = R.rowLayout(c.element, c.cadrePt); return { pad: f.pad, hx: f.hx, k: f.k, overflow: f.overflow }; })));
