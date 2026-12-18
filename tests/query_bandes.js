// Bandes d'un tableau Query : node tests/query_bandes.js <racine> <element.json> -> élément après poserBandes (JSON).
global.window = global; global.DeckMaker = {};
require(process.argv[2] + '/static/js/atelier/contrats.js');
require(process.argv[2] + '/static/js/atelier/query-automation.js');
const el = require(process.argv[3]);
DeckMaker.queryAutomation.poserBandes(el);
process.stdout.write(JSON.stringify(el));
