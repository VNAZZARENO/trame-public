/* P12-27 : texte affiché par le moteur de formatage du Workspace pour des couples (valeur, format) donnés en JSON, pour la
   comparaison avec l'export Python. Usage : node tests/p12_27_parite_unites.js <racine> <cas.json> → JSON [texte] sur stdout. */
'use strict';
const fs = require('node:fs'), path = require('node:path');
global.window = global; global.DeckMaker = {};
const root = path.resolve(process.argv[2]);
require(path.join(root, 'static/js/atelier', 'contrats.js'));
const cas = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
process.stdout.write(JSON.stringify(cas.map(c => DeckMaker.utils.formatNumber(c.value, c.format))));
