// Verrou des graphiques Query (lot 2) : node tests/query_verrou_graphique.js <racine> <projet.json> → messages (null = autorisé) par geste.
global.window = global; global.DeckMaker = {};
require(process.argv[2] + '/static/js/atelier/contrats.js');
require(process.argv[2] + '/static/js/atelier/query-automation.js');
const Q = DeckMaker.queryAutomation, base = require(process.argv[3]);
const clone = o => JSON.parse(JSON.stringify(o));
const el = p => p.slides[0].elements[0];
const gestes = {
  valeur: p => { el(p).content.series[0].cachedPoints[0].y = 99; },
  categorie: p => { el(p).content.series[0].cachedPoints[0].x = 'Autre titre'; },
  serieAjoutee: p => { el(p).content.series.push({ seriesKey: 's9', label: 'X', bindingId: null, cachedPoints: [] }); },
  serieRetiree: p => { el(p).content.series.pop(); },
  libelle: p => { el(p).content.series[0].label = 'Poids dans le fonds'; },
  typeCourbes: p => { el(p).content.chartType = 'line'; },
  couleur: p => { const st = el(p).style.seriesStyles; st[Object.keys(st)[0]].color = '#123456'; },
  titre: p => { el(p).style.title = 'Top 5'; el(p).style.showTitle = true; },
  liaisonModifiee: p => { el(p).queryLink.params.fonds = 'tous'; },
  objetSupprime: p => { p.slides[0].elements = []; }
};
const out = {};
Object.keys(gestes).forEach(k => { const apres = clone(base); gestes[k](apres); out[k] = Q.lockViolation(base, apres); });
out.collect = Q.collect(base).length;
process.stdout.write(JSON.stringify(out));
