/* V310 : mode présentation : logique pure (ordre des slides, navigation, chrono, couleurs, touches). Horloge injectée. */
'use strict';
const assert = require('assert');
const path = require('path');
global.window = global;
const racine = process.argv[2] || path.join(__dirname, '..');
require(path.join(racine, 'static', 'js', 'atelier', 'presentation.js'));
const E = global.DeckMaker.presentation.etat;
const MIN = 60000;

const projet = { slides: [
  { slideId: 'a' }, { slideId: 'b', hidden: true }, { slideId: 'c' }, { slideId: 'd', hidden: true }, { slideId: 'e' }
] };

// ordre : les slides masquées sont sautées
assert.deepStrictEqual(E.ordre(projet).map(s => s.slideId), ['a', 'c', 'e']);
assert.deepStrictEqual(E.ordre({}), []);

// départ : la slide demandée, sinon la prochaine visible, sinon la dernière visible
assert.strictEqual(E.indexDepart(projet, 'c'), 1);
assert.strictEqual(E.indexDepart(projet, 'b'), 1);
assert.strictEqual(E.indexDepart(projet, 'inconnue'), 0);
assert.strictEqual(E.indexDepart(projet, null), 0);
assert.strictEqual(E.indexDepart({ slides: [{ slideId: 'a' }, { slideId: 'z', hidden: true }] }, 'z'), 0);

// navigation bornée, écran de fin après la dernière slide
let n = { index: 0, n: 3, fin: false };
assert.deepStrictEqual(E.naviguer(n, 'precedente'), { index: 0, n: 3, fin: false });
n = E.naviguer(n, 'suivante'); assert.strictEqual(n.index, 1);
n = E.naviguer(n, 'derniere'); assert.deepStrictEqual(n, { index: 2, n: 3, fin: false });
n = E.naviguer(n, 'suivante'); assert.deepStrictEqual(n, { index: 2, n: 3, fin: true });
assert.deepStrictEqual(E.naviguer(n, 'suivante'), { index: 2, n: 3, fin: true });
n = E.naviguer(n, 'precedente'); assert.deepStrictEqual(n, { index: 2, n: 3, fin: false });
assert.deepStrictEqual(E.naviguer(n, 'premiere'), { index: 0, n: 3, fin: false });
assert.deepStrictEqual(E.naviguer(n, { cmd: 'aller', n: 2 }), { index: 1, n: 3, fin: false });
assert.deepStrictEqual(E.naviguer(n, { cmd: 'aller', n: 99 }), { index: 2, n: 3, fin: false });
assert.deepStrictEqual(E.naviguer(n, { cmd: 'aller', n: 0 }), { index: 0, n: 3, fin: false });
assert.deepStrictEqual(E.naviguer({ index: 0, n: 0, fin: true }, 'suivante'), { index: 0, n: 0, fin: true });

// chrono : démarrage à la première navigation, pause, reprise, remise à zéro
let c = E.chrono();
assert.strictEqual(E.ecoule(c, 5000), 0);
c = E.demarrer(c, 1000);
assert.strictEqual(E.ecoule(c, 61000), 60000);
assert.strictEqual(E.demarrer(c, 9000), c, 'déjà en marche : inchangé');
c = E.basculerPause(c, 61000);
assert.strictEqual(c.enPause, true);
assert.strictEqual(E.ecoule(c, 999999), 60000, 'figé en pause');
assert.strictEqual(E.demarrer(c, 70000), c, 'une navigation ne relance pas un chrono en pause');
c = E.basculerPause(c, 100000);
assert.strictEqual(E.ecoule(c, 110000), 70000);
assert.strictEqual(E.ecoule(E.remettreAZero(c, 110000), 115000), 5000, 'en marche : repart de zéro');
assert.deepStrictEqual(E.remettreAZero(E.basculerPause(c, 110000), 120000), E.chrono(), 'en pause : jamais lancé');

// couleur du temps restant : 5 dernières minutes, ou 20 % pour un exposé court
assert.strictEqual(E.couleur(10 * MIN, 0), null);
assert.strictEqual(E.couleur(24 * MIN, 30 * MIN), 'normal');
assert.strictEqual(E.couleur(25 * MIN, 30 * MIN), 'proche');
assert.strictEqual(E.couleur(31 * MIN, 30 * MIN), 'depasse');
assert.strictEqual(E.couleur(7 * MIN, 10 * MIN), 'normal');
assert.strictEqual(E.couleur(8 * MIN, 10 * MIN), 'proche');

// formatage
assert.strictEqual(E.formater(0), '00:00');
assert.strictEqual(E.formater(754000), '12:34');
assert.strictEqual(E.formater(3723000), '1:02:03');
assert.strictEqual(E.formater(-5000), '00:00');
assert.strictEqual(E.libelleRestant(25 * MIN, 30 * MIN), 'Reste 05:00');
assert.strictEqual(E.libelleRestant(31 * MIN + 5000, 30 * MIN), 'Dépassé de 01:05');
assert.strictEqual(E.libelleRestant(5 * MIN, 0), '');

// touches
const T = E.toucheVersCommande;
['ArrowRight', 'ArrowDown', 'PageDown', ' ', 'n'].forEach(k => assert.deepStrictEqual(T(k, ''), { cmd: 'suivante' }, k));
['ArrowLeft', 'ArrowUp', 'PageUp'].forEach(k => assert.deepStrictEqual(T(k, ''), { cmd: 'precedente' }, k));
assert.deepStrictEqual(T('Enter', ''), { cmd: 'suivante' });
assert.deepStrictEqual(T('1', ''), { cmd: 'saisie', saisie: '1' });
assert.deepStrictEqual(T('2', '1'), { cmd: 'saisie', saisie: '12' });
assert.deepStrictEqual(T('Enter', '12'), { cmd: 'aller', n: 12 });
assert.deepStrictEqual(T('Backspace', '12'), { cmd: 'saisie', saisie: '1' });
assert.deepStrictEqual(T('Backspace', ''), { cmd: 'precedente' });
assert.deepStrictEqual(T('Escape', '3'), { cmd: 'saisie', saisie: '' });
assert.deepStrictEqual(T('Escape', ''), { cmd: 'quitter' });
assert.deepStrictEqual(T('Home', ''), { cmd: 'premiere' });
assert.deepStrictEqual(T('End', ''), { cmd: 'derniere' });
assert.deepStrictEqual(T('b', ''), { cmd: 'noir' });
assert.deepStrictEqual(T('.', ''), { cmd: 'noir' });
assert.deepStrictEqual(T('P', ''), { cmd: 'pause' });
assert.deepStrictEqual(T('r', ''), { cmd: 'zero' });
assert.deepStrictEqual(T('s', ''), { cmd: 'presentateur' });
assert.deepStrictEqual(T('f', ''), { cmd: 'pleinEcran' });
assert.strictEqual(T('x', ''), null);

console.log('p13_presentation : OK');
