/* P12-27 — unités d'AFFICHAGE (×1, k, M, Md). Oracles écrits à la main (aucun recalcul par la même fonction).
   Espaces fr-FR : U+202F (milliers), U+00A0 (devise). La valeur enregistrée n'est jamais modifiée. */
'use strict';
const assert = require('assert');
const path = require('path');
global.window = global;
const base = process.env.P12_27_STATIC || path.join(__dirname, '..', 'static', 'js', 'atelier');   // P12_27_STATIC : preuve « avant » sur la base
require(path.join(base, 'contrats.js'));
const DM = global.DeckMaker, F = DM.utils.formatNumber;
const N = '\u202f', B = '\u00a0';
const num = (d, u) => (u ? { kind: 'number', decimals: d, currency: null, displayUnit: u } : { kind: 'number', decimals: d, currency: null });
const eur = (d, u) => Object.assign({ kind: 'currency', decimals: d, currency: 'EUR' }, u ? { displayUnit: u } : {});
const eq = (got, want, msg) => assert.strictEqual(got, want, (msg || '') + ' → obtenu « ' + got + ' », attendu « ' + want + ' »');

// exemple de la spécification : 16 546 914,03 € affiché en millions avec 2 décimales
eq(F(16546914.03, num(2, 'M')), '16,55');
eq(F(16546914.03, num(2)), '16' + N + '546' + N + '914,03', '×1 inchangé');
eq(F(16546914.03, num(0, 'k')), '16' + N + '547', 'milliers, 0 décimale');
eq(F(16546914.03, num(1, 'k')), '16' + N + '546,9');
eq(F(16546914.03, num(4, 'Md')), '0,0165');
eq(F(16546914.03, num(3, 'M')), '16,547');
// décimales indépendantes de l'unité
eq(F(16546914.03, num(0, 'M')), '17');
eq(F(16546914.03, num(6, 'M')), '16,546914');
// arrondi une seule fois, à l'affichage, demi supérieur en valeur absolue (comme Intl / export Python)
eq(F(1500000, num(0, 'M')), '2');
eq(F(2500000, num(0, 'M')), '3');
eq(F(-2500000, num(0, 'M')), '-3');
eq(F(1005000, num(2, 'M')), '1,01', 'pas d’erreur flottante (1,005 exact)');
eq(F(1000000, num(2, 'M')), '1,00');
// signes, zéro, très petites et très grandes valeurs
eq(F(-16546914.03, num(2, 'M')), '-16,55');
eq(F(0, num(2, 'M')), '0,00');
eq(F(-0.4, num(0, 'k')), '-0', 'négatif arrondi à zéro : signe conservé comme Intl');
eq(F(123456789012345, num(2, 'Md')), '123' + N + '456,79');
eq(F(1e21, num(0, 'Md')), '1' + N + '000' + N + '000' + N + '000' + N + '000');
eq(F(1.5e-9, num(6, 'k')), '0,000000', 'très petite valeur : arrondie à zéro à l’affichage seulement');
eq(F(4.9e-7 * 1e6, num(6, 'k')), '0,000490', 'valeur 0,49 en milliers');
// Devise : l'unité s'applique, la devise reste, aucune conversion
eq(F(16546914.03, eur(2, 'M')), '16,55' + B + '€');
eq(F(16546914.03, eur(2)), '16' + N + '546' + N + '914,03' + B + '€');
// formats sans unité : Texte, Pourcentage, Points de base, Date ignorent displayUnit même s'il est présent par erreur
eq(F(2.35, { kind: 'percent', decimals: 2, currency: null, displayUnit: 'M' }), '2,35' + N + '%');
eq(F(125, { kind: 'bps', decimals: 0, currency: null, displayUnit: 'k' }), '125' + N + 'pb');
eq(F('texte', { kind: 'text', decimals: 0, currency: null, displayUnit: 'M' }), 'texte');
// valeurs absentes
eq(F(null, num(2, 'M')), DM.contracts.MESSAGES.missingValue);
// texte brut pour l'édition : jamais l'affichage réduit, jamais de séparateur de milliers
eq(DM.utils.rawNumberText(16546914.03), '16546914,03');
eq(DM.utils.rawNumberText(-0.1), '-0,1');
eq(DM.utils.rawNumberText(1e21), '1000000000000000000000');
eq(DM.utils.rawNumberText(0), '0');
// la valeur d'origine est strictement inchangée par le formatage
const cell = { value: 16546914.03 }; F(cell.value, num(2, 'M')); assert.strictEqual(cell.value, 16546914.03);

// contrat : displayUnit accepté sur les cellules Nombre / Devise, refusé ailleurs
const C = DM.utils, vc = (fmt) => C.validateCellStyle({ format: fmt }, 'cellule');
assert.deepStrictEqual(vc({ kind: 'number', decimals: 2, currency: null, displayUnit: 'M' }), []);
assert.deepStrictEqual(vc({ kind: 'currency', decimals: 2, currency: 'EUR', displayUnit: 'Md' }), []);
assert.deepStrictEqual(vc({ kind: 'number', decimals: 2, currency: null }), []);
for (const bad of [{ kind: 'percent', decimals: 2, currency: null, displayUnit: 'M' }, { kind: 'text', decimals: 0, currency: null, displayUnit: 'k' },
  { kind: 'number', decimals: 2, currency: null, displayUnit: 'G' }, { kind: 'number', decimals: 2, currency: null, displayUnit: 'x1' }, { kind: 'number', decimals: 2, currency: null, displayUnit: null }]) {
  assert.ok(vc(bad).length >= 1, 'doit être refusé : ' + JSON.stringify(bad));
}
console.log('p12_27_unites_affichage.js : OK');
