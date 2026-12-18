// Parité du contrat queryLink : node tests/query_contrat_parite.js <racine> <cas.json> → messages « queryLink » par cas (JSON).
global.window = global; global.DeckMaker = {};
require(process.argv[2] + '/static/js/atelier/contrats.js');
const cas = require(process.argv[3]);
const sortie = cas.map(p => DeckMaker.utils.validateProject(p).errors.filter(e => e.indexOf('queryLink') !== -1));
process.stdout.write(JSON.stringify(sortie));
