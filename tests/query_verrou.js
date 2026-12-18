// Verrou des objets Query : node tests/query_verrou.js <racine> <projet.json> → messages (null = autorisé) par geste (JSON).
global.window = global; global.DeckMaker = {};
require(process.argv[2] + '/static/js/atelier/contrats.js');
require(process.argv[2] + '/static/js/atelier/query-automation.js');
const Q = DeckMaker.queryAutomation, base = require(process.argv[3]);
const clone = o => JSON.parse(JSON.stringify(o));
const el = p => p.slides[0].elements[0];
const gestes = {
  valeurReliee: p => { el(p).content.rows[1].cells.c5.value = 99; },
  saisieLibre: p => { el(p).content.rows[1].cells.c6.value = 'Note'; },
  enTete: p => { el(p).content.rows[0].cells.c2.value = 'Valeur ligne'; },
  tri: p => { const r = el(p).content.rows; r.splice(1, 2, r[2], r[1]); },
  ligneSupprimee: p => { el(p).content.rows.splice(2, 1); },
  colonneAjoutee: p => { el(p).content.columns.push({ columnKey: 'c9', header: 'X' }); },
  liaisonModifiee: p => { el(p).queryLink.params.fonds = 'tous'; },
  style: p => { el(p).style.fontSizePt = 9; },
  objetSupprime: p => { p.slides[0].elements = []; }
};
const out = {};
Object.keys(gestes).forEach(k => { const apres = clone(base); gestes[k](apres); out[k] = Q.lockViolation(base, apres); });
out.collect = Q.collect(base).length;
process.stdout.write(JSON.stringify(out));
