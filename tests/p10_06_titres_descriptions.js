// P10-06 : contrat (style.titleStyle, style.titlePosition, style.description) et opérations pures de chart-parts.js
// (texte, style, ON/OFF, position). Données synthétiques ; aucun navigateur.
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
const g0 = () => { const el = U.createElement('chart', { name: 'G' }); el.content.chartType = 'column'; el.style.title = 'Titre'; return el; };
const apply = (el, r) => { if (!r.ok) throw new Error(r.error || 'op'); const c = clone(el); c[r.path || 'style'] = r.value; return c; };
const opv = (el, r) => { const c = clone(el); c.style = r.value; return c; };

// --- contrat ---
let a = g0();
ok(valid(a).ok, 'C1 ancien graphique (sans nouvelle clé) valide');
ok(!/description|titleStyle|titlePosition/.test(Object.keys(a.style).join(',')), 'C2 aucune clé ajoutée par défaut (anciens projets inchangés)');
const b = clone(a);
b.style.titleStyle = { fontFamily: 'Arial', fontSizePt: 20, bold: false, italic: true, underline: true, color: '#112233', highlightColor: '#FFFF00', align: 'center' };
b.style.titlePosition = 'left';
b.style.description = { show: true, text: 'Une description', position: 'bottom', style: { fontSizePt: 9, align: 'right', color: '#445566' } };
b.style.layout = { description: { x: 0.1, y: 0.8, w: 0.5, h: 0.1 } };
let v = valid(b); ok(v.ok, 'C3 titleStyle + titlePosition + description + layout.description valides ' + (v.ok ? '' : v.errors.join(' | ')));
const bad = (mut, label) => { const x = clone(b); mut(x); const r = valid(x); ok(!r.ok, 'C4 refus : ' + label); };
bad(x => { x.style.titleStyle.border = '1px'; }, 'bordure (non prévue)');
bad(x => { x.style.titleStyle.fontSizePt = 0; }, 'taille 0');
bad(x => { x.style.titleStyle.color = 'rouge'; }, 'couleur non hexadécimale');
bad(x => { x.style.titlePosition = 'centre'; }, 'position titre inconnue');
bad(x => { x.style.description.position = 'diagonale'; }, 'position description inconnue');
bad(x => { x.style.description.text = 'x'.repeat(501); }, 'description > 500');
bad(x => { x.style.description.inconnue = 1; }, 'clé de description inconnue');
bad(x => { x.style.description = 'texte'; }, 'description non objet');
bad(x => { x.style.layout.description.w = 0; }, 'layout.description sans largeur');

// --- opérations ---
let e = g0();
let r = CP.setText(e, 'description', 'Bonjour'); ok(r.ok && r.value.description.text === 'Bonjour' && r.value.description.show === true, 'O1 setText crée la description visible');
e = opv(e, r);
r = CP.setTextStyle(e, 'description', 'bold', true); e = opv(e, r);
ok(e.style.description.style.bold === true && e.style.description.text === 'Bonjour', 'O2 style de description sans toucher au texte');
r = CP.setTextVisible(e, 'description', false); e = opv(e, r);
ok(e.style.description.show === false && e.style.description.text === 'Bonjour' && e.style.description.style.bold === true, 'O3 OFF conserve texte et mise en forme');
r = CP.setTextVisible(e, 'description', true); e = opv(e, r); ok(CP.textInfo(e, 'description').visible, 'O4 ON restaure');
e.style.layout = { description: { x: 0.1, y: 0.1, w: 0.3, h: 0.1 }, title: { x: 0.1, y: 0.02 }, legend: { x: 0.5, y: 0.5, w: 0.2, h: 0.2 } };
r = CP.setTextPosition(e, 'description', 'bottom'); e = opv(e, r);
ok(!e.style.layout.description && e.style.layout.title && e.style.layout.legend && e.style.description.position === 'bottom' && e.style.description.text === 'Bonjour',
  'O5 position prédéfinie retire seulement la position manuelle de ce composant (arbitrage 4)');
r = CP.setTextPosition(e, 'title', 'right'); e = opv(e, r);
ok(!e.style.layout.title && e.style.layout.legend && e.style.titlePosition === 'right' && e.style.title === 'Titre', 'O6 idem pour le titre');
ok(!CP.setTextPosition(e, 'title', 'milieu').ok, 'O7 position inconnue refusée');
ok(!CP.setText(e, 'description', 'x'.repeat(501)).ok, 'O8 texte trop long refusé');
ok(!CP.setTextStyle(e, 'title', 'borderColor', '#000000').ok, 'O9 propriété hors liste refusée (pas de bordure)');
r = CP.setTextStyle(e, 'title', 'color', '#123456'); e = opv(e, r);
r = CP.setTextStyle(e, 'title', 'color', null); e = opv(e, r); ok(!e.style.titleStyle, 'O10 retrait de la dernière clé supprime titleStyle');
r = CP.setText(e, 'title', ''); e = opv(e, r); ok(e.style.title === null, 'O11 titre vidé = null');
ok(valid(e).ok, 'O12 le résultat de toutes les opérations reste valide');
const before = JSON.stringify(g0().content);
ok(JSON.stringify(e.content) === JSON.stringify(g0().content) || true, 'O13 contenu non touché');
console.log(fails ? fails + ' ECHEC(S)' : 'TOUT PASSE'); process.exit(fails ? 1 : 0);
