// P10-03 / P10-04 / P10-05 : contrat (style.layout, style.backgroundOpacity, style.plotArea) et opérations pures des
// composants internes (chart-parts.js). Données synthétiques ; aucun navigateur.
global.window = global; global.DeckMaker = {};
const base = process.argv[2];
require(base + '/static/js/atelier/contrats.js');
require(base + '/static/js/atelier/chart-parts.js');
const U = DeckMaker.utils, CP = DeckMaker.workspace.chartParts, SIZE = { widthPt: 960, heightPt: 540 };
let fails = 0; const ok = (c, m) => { if (!c) { fails++; console.log('ECHEC', m); } else console.log('ok  ', m); };
const clone = v => JSON.parse(JSON.stringify(v));
const proj = els => ({ schemaVersion: 'poc-2', projectId: 'p', name: 'P', sourceKind: 'blank', reportingDate: null, slideSize: SIZE,
  slides: [{ slideId: 's1', name: null, background: '#FFFFFF', elements: els }] });
const valid = el => U.validateProject(proj([el]));
function bars() {
  const el = U.createElement('chart', { name: 'G' });
  el.content.chartType = 'column';
  return el;
}
const pie = (half) => {
  const el = U.createElement('chart', { name: 'C' });
  el.content = { chartType: 'doughnut', xKind: 'category', series: [], slices: [{ sliceKey: 'p1', label: 'A', value: 2, bindingId: null }, { sliceKey: 'p2', label: 'B', value: 3, bindingId: null }] };
  el.bindings = [];   // parts non reliées (la liaison de série du modèle de colonnes n'a plus d'objet)
  delete el.style.seriesStyles;
  el.style.sliceStyles = { p1: { color: '#112233' }, p2: { color: '#445566' } };
  el.style.pie = half ? { arc: 'half', startAngleDeg: 0, holeRatio: 0.5 } : { holeRatio: 0.5 };
  return el;
};

// --- contrat ---------------------------------------------------------------------------------------------------
const g0 = bars();
let v = valid(g0);
ok(v.ok, 'C1 graphique sans nouvelle clé valide (anciens projets) ' + (v.ok ? '' : v.errors.slice(0, 3).join(' | ')));
const keys0 = Object.keys(g0.style).sort().join(',');
ok(!/layout|plotArea|backgroundOpacity/.test(keys0), 'C2 aucune nouvelle clé créée par défaut');
const g1 = clone(g0);
g1.style.layout = { plot: { x: 0.1, y: 0.15, w: 0.8, h: 0.7 }, legend: { x: 0.1, y: 0.88, w: 0.5, h: 0.1 }, title: { x: 0.02, y: 0.01 }, axisTitleX: { x: 0.4, y: 0.92 }, axisTitleY: { x: 0, y: 0.3 } };
g1.style.background = '#FFFFFF'; g1.style.backgroundOpacity = 0.6;
g1.style.plotArea = { background: '#DDEEFF', opacity: 0.5, frameBorder: { enabled: true, sides: { top: true, right: true, bottom: true, left: true }, widthPt: 1.5, dash: 'dashed', color: '#1D2939' } };
v = valid(g1);
ok(v.ok, 'C3 layout + plotArea + backgroundOpacity valides ' + (v.ok ? '' : v.errors.join(' | ')));
const bad = (mut, label) => { const x = clone(g1); mut(x); const r = valid(x); ok(!r.ok, 'C4 refus : ' + label + (r.ok ? '' : ' — « ' + r.errors[0] + ' »')); };
bad(x => { x.style.layout.plot.x = 1.2; }, 'plot.x > 1');
bad(x => { x.style.layout.plot.w = 0; }, 'plot.w = 0');
bad(x => { x.style.layout.plot.x = 0.5; x.style.layout.plot.w = 0.6; }, 'plot sort de la Chart Area');
bad(x => { x.style.layout.legend = { x: 0.1, y: 0.1 }; }, 'legend sans w/h');
bad(x => { x.style.layout.title.w = 0.3; }, 'titre avec w (titre non redimensionnable)');
bad(x => { x.style.layout.axisTitleY.x = NaN; }, 'NaN');
bad(x => { x.style.layout.dataLabels = { x: 0, y: 0 }; }, 'clé de layout inconnue');
bad(x => { x.style.backgroundOpacity = 1.5; }, 'backgroundOpacity > 1');
bad(x => { x.style.plotArea.opacity = -0.1; }, 'plotArea.opacity < 0');
bad(x => { x.style.plotArea.background = 'bleu'; }, 'plotArea.background non hexadécimal');
bad(x => { x.style.plotArea.frameBorder.sides.top = false; }, 'contour partiel de la Plot Area (non natif)');
bad(x => { x.style.plotArea.shadow = true; }, 'clé plotArea inconnue');
const h = pie(true); h.style.layout = { title: { x: 0, y: 0 } }; h.style.plotArea = { background: '#DDEEFF' };
ok(valid(h).ok, 'C5 demi-anneau : layout et plotArea permis, en sommeil (D9-C)');
h.style.layout.title.x = 3;
ok(!valid(h).ok, 'C5b demi-anneau : valeurs en sommeil toujours validées');
ok(valid(pie(false)).ok, 'C6 anneau valide sans nouvelle clé');

// --- remplissages et opacités (arbitrage 7) -------------------------------------------------------------------
const A = { part: 'chartArea' }, Pz = { part: 'plotArea' };
let e = clone(g0), r;
r = CP.setFill(e, Pz, '#aabbcc'); e.style = r.value;
ok(r.ok && e.style.plotArea.background === '#AABBCC' && !('opacity' in e.style.plotArea), 'F1 premier fond de Plot Area : opaque (aucune opacité propre)');
r = CP.setOpacity(e, 'plotArea', 0.4); e.style = r.value;
ok(e.style.plotArea.opacity === 0.4, 'F2 opacité de la Plot Area 40 %');
ok(CP.opacityOf(e, 'chartArea') === null || CP.opacityOf(e, 'chartArea') === 1, 'F3 Chart Area indépendante');
r = CP.setFill(e, Pz, '#123456'); e.style = r.value;
ok(e.style.plotArea.opacity === 0.4, 'F4 changer de couleur garde l\'opacité choisie');
r = CP.setFill(e, Pz, null); e.style = r.value;
ok(!e.style.plotArea, 'F5 aucun remplissage : Plot Area sans fond (ni opacité)');
r = CP.setFill(e, Pz, '#654321'); e.style = r.value;
ok(!('opacity' in e.style.plotArea), 'F6 nouveau fond après suppression : 100 %');
r = CP.setOpacity(e, 'plotArea', 0); e.style = r.value;
ok(e.style.plotArea.opacity === 0 && e.style.plotArea.background === '#654321', 'F7 opacité 0 % ≠ absence de remplissage');
e.style.background = null;
r = CP.setOpacity(e, 'chartArea', 0.5);
ok(!r.ok, 'F8 opacité refusée sans fond de Chart Area : ' + r.message);
r = CP.setFill(e, A, '#FFFFFF'); e.style = r.value;
ok(e.style.background === '#FFFFFF' && !('backgroundOpacity' in e.style), 'F9 nouveau fond de Chart Area opaque');
r = CP.setOpacity(e, 'chartArea', 0.75); e.style = r.value; r = CP.setOpacity(e, 'chartArea', 1); e.style = r.value;
ok(!('backgroundOpacity' in e.style), 'F10 100 % retire la clé (absente = opaque)');
ok(valid(e).ok, 'F11 résultat valide au contrat');

// --- couleur d'une série / d'une part (P10-04) ---------------------------------------------------------------
e = clone(g0);
const k0 = e.content.series[0].seriesKey, k1 = e.content.series[1] ? e.content.series[1].seriesKey : null;
const avant = clone(e);
r = CP.setFill(e, { part: 'series', key: k0 }, '#ff0000'); e.style = r.value;
ok(e.style.seriesStyles[k0].color === '#FF0000', 'S1 couleur de la série visée');
ok(!k1 || e.style.seriesStyles[k1].color === avant.style.seriesStyles[k1].color, 'S2 autres séries inchangées');
ok(JSON.stringify(e.content) === JSON.stringify(avant.content) && JSON.stringify(e.bindings) === JSON.stringify(avant.bindings), 'S3 valeurs, identifiants et liaisons inchangés');
ok(!CP.setFill(e, { part: 'series', key: k0 }, null).ok, 'S4 une série garde une couleur');
ok(!CP.setFill(e, { part: 'series', key: 'inconnue' }, '#000000').ok, 'S5 série inconnue refusée');
let p = pie(false), pa = clone(p);
r = CP.setFill(p, { part: 'slice', key: 'p2' }, '#00ff00'); p.style = r.value;
ok(p.style.sliceStyles.p2.color === '#00FF00' && p.style.sliceStyles.p1.color === '#112233' && JSON.stringify(p.content) === JSON.stringify(pa.content), 'S6 une part seule, valeurs inchangées');
ok(valid(p).ok, 'S7 anneau valide après couleur de part');

// --- positions (P10-03) ---------------------------------------------------------------------------------------
e = clone(g0);
r = CP.setLayout(e, 'plotArea', { x: 0.9, y: 0.5, w: 0.3, h: 0.3 }); e.style = r.value;
const pl = e.style.layout.plot;
ok(r.ok && pl.x + pl.w <= 1 && pl.y + pl.h <= 1, 'L1 Plot Area bornée dans la Chart Area ' + JSON.stringify(pl));
ok(JSON.stringify(e.layout) === JSON.stringify(g0.layout), 'L2 géométrie extérieure du graphique inchangée');
r = CP.setLayout(e, 'title', { x: 0.2, y: 0.05, w: 0.5, h: 0.1 }); e.style = r.value;
ok(Object.keys(e.style.layout.title).sort().join() === 'x,y', 'L3 titre : position seulement (pas de taille)');
r = CP.setLayout(e, 'legend', { x: 0.1, y: 0.8, w: 0.4, h: 0.12 }); e.style = r.value;
ok(e.style.layout.legend.w === 0.4, 'L4 légende redimensionnable');
ok(valid(e).ok, 'L5 positions valides au contrat');
r = CP.resetLayout(e, 'legend'); e.style = r.value;
ok(!e.style.layout.legend && e.style.layout.plot && e.style.layout.title, 'L6 retour automatique d\'un seul composant, les autres gardés');
r = CP.resetLayout(e, 'plotArea'); e.style = r.value; r = CP.resetLayout(e, 'title'); e.style = r.value;
ok(!('layout' in e.style), 'L7 plus aucune position manuelle : clé retirée');
const lk = clone(g0); lk.locked = true;
ok(!CP.setLayout(lk, 'plotArea', { x: 0, y: 0, w: 0.5, h: 0.5 }).ok, 'L8 verrouillé : position refusée');
ok(CP.setFill(lk, Pz, '#ABCDEF').ok && CP.setPlotBorder(lk, { enabled: true }).ok, 'L9 verrouillé : couleur et contour permis');
ok(!CP.setLayout(pie(true), 'legend', { x: 0, y: 0, w: 0.5, h: 0.2 }).ok, 'L10 demi-anneau : disposition automatique seulement');
ok(!CP.setLayout(g0, 'series', { x: 0, y: 0 }).ok, 'L11 une série n\'a pas de position propre');
const mr = CP.moveRect([0.7, 0.7, 0.4, 0.2], 0.5, 0.5);
ok(Math.abs(mr[0] - 0.6) < 1e-9 && Math.abs(mr[1] - 0.8) < 1e-9, 'L12 déplacement borné ' + mr);
const rr = CP.resizeRect([0.2, 0.2, 0.3, 0.3], 'nw', 0.5, 0.5);
ok(rr[2] >= 0.05 - 1e-9 && rr[3] >= 0.05 - 1e-9 && Math.abs(rr[0] + rr[2] - 0.5) < 1e-9, 'L13 redimensionnement : bord opposé fixe, taille minimale ' + rr);

// --- contour de la Plot Area (arbitrage 3) ---------------------------------------------------------------------
e = clone(g0);
r = CP.setPlotBorder(e, { enabled: true, sides: { top: false } }); e.style = r.value;
const fb = e.style.plotArea.frameBorder;
ok(fb.enabled && ['top', 'right', 'bottom', 'left'].every(c => fb.sides[c] === true), 'B1 contour : toujours les quatre côtés (natif)');
r = CP.setPlotBorder(e, { widthPt: 2, dash: 'dotted', color: '#ff8800' }); e.style = r.value;
r = CP.setPlotBorder(e, { enabled: false }); e.style = r.value;
r = CP.setPlotBorder(e, { enabled: true }); e.style = r.value;
ok(e.style.plotArea.frameBorder.widthPt === 2 && e.style.plotArea.frameBorder.dash === 'dotted' && e.style.plotArea.frameBorder.color === '#FF8800', 'B2 OFF puis ON sans perte des réglages');
ok(!CP.setPlotBorder(e, { widthPt: 9 }).ok, 'B3 épaisseur bornée');
ok(JSON.stringify(e.style.frameBorder || null) === JSON.stringify(g0.style.frameBorder || null), 'B4 bordure P9 de la Chart Area intacte');
ok(valid(e).ok, 'B5 valide au contrat');

console.log(fails ? fails + ' ECHEC(S)' : 'TOUT PASSE');
process.exit(fails ? 1 : 0);
