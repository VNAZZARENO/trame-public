/* P12-06 : le catalogue et la validation doivent désigner le même objet.
   La logique V232 est recopié ici pour montrer qu'elle refuse un objet pourtant listé. */
global.window = global;
global.DeckMaker = {};
const racine = process.argv[2];
require(racine + '/static/js/atelier/contrats.js');
require(racine + '/static/js/atelier/excel-automation.js');
const X = DeckMaker.excelAutomation;
let fails = 0;
const ok = (c, m) => { if (!c) { fails++; console.log('ECHEC', m); } else console.log('ok  ', m); };

function choisirV232(objets, sheet, name, kind) {
  sheet = String(sheet || '').trim();
  name = String(name || '').trim();
  const pool = (objets || []).filter(o => o.utilisable && o.sheet === sheet && (kind === 'chart' ? o.type === 'chart' : o.type !== 'chart'));
  let found = pool.filter(o => o.name === name);
  if (found.length > 1) {
    const loc = found.filter(o => o.scope === sheet);
    if (loc.length === 1) found = loc;
  }
  return found.length === 1 ? found[0] : null;
}

const table = { type: 'table', name: 'TE555555T_', alias: ['TE555555T_', 'TE555555T'], sheet: 'FEUILLET', scope: null, utilisable: true, motif: null };
const nom = { type: 'name', name: 'TE555555T', sheet: 'FEUILLET', scope: null, utilisable: true, motif: null };
const chart = { type: 'chart', name: 'TEST', sheet: 'FEUILLET', scope: null, utilisable: true, motif: null };
const chart2 = { type: 'chart', name: 'TEST', sheet: 'FEUILLET', scope: null, utilisable: false, motif: 'nom en double sur la feuille : renommez le graphique dans Excel' };

ok(choisirV232([table], 'FEUILLET', 'TE555555T', 'table') === null, 'V232 : name ≠ displayName → introuvable alors que le tableau est listé');
const choisi = X.choisirObjet([table], 'FEUILLET', 'TE555555T', 'table');
ok(choisi && choisi.type === 'table' && choisi.name === 'TE555555T_', 'V233 : le nom vu dans Excel (attribut name) sélectionne le tableau');

const memePlage = [
  { type: 'table', name: 'TE555555T', detail: 'A1:B3', sheet: 'FEUILLET', scope: null, utilisable: true },
  { type: 'name', name: 'TE555555T', detail: 'A1:B3', sheet: 'FEUILLET', scope: null, utilisable: true },
];
const autrePlage = [
  { type: 'table', name: 'TE555555T', detail: 'A1:B3', sheet: 'FEUILLET', scope: null, utilisable: true },
  { type: 'name', name: 'TE555555T', detail: 'D1:D3', sheet: 'FEUILLET', scope: null, utilisable: true },
];
const sansPreuve = [
  { type: 'table', name: 'TE555555T', sheet: 'FEUILLET', scope: null, utilisable: true },
  { type: 'name', name: 'TE555555T', sheet: 'FEUILLET', scope: null, utilisable: true },
];
ok(X.choisirObjet(memePlage, 'FEUILLET', 'TE555555T', 'table').type === 'table', 'même plage prouvée : le tableau absorbe le nom défini');
ok(X.choisirObjet(autrePlage, 'FEUILLET', 'TE555555T', 'table') === null, 'plages différentes : aucun choix silencieux');
ok(/plusieurs objets/.test(X.motifObjet(autrePlage, 'FEUILLET', 'TE555555T', 'table')), 'plages différentes : ambiguïté explicite');
ok(X.choisirObjet(sansPreuve, 'FEUILLET', 'te555555t', 'table') === null, 'plages non comparables : pas de préférence pour le tableau');

ok(choisirV232([chart], 'FEUILLET', 'test', 'chart') === null, 'V232 : casse différente → introuvable');
ok(X.choisirObjet([chart], 'FEUILLET', 'test', 'chart') === chart, 'V233 : casse unique acceptée pour le graphique');

ok(X.choisirObjet([chart, chart2], 'FEUILLET', 'TEST', 'chart') === chart, 'un graphique utilisable reste choisi si le doublon est inutilisable');
ok(/plusieurs objets/.test(X.motifObjet([
  { type: 'table', name: 'A', sheet: 'F', scope: null, utilisable: true },
  { type: 'table', name: 'A', alias: ['A'], sheet: 'F', scope: null, utilisable: true },
], 'F', 'A', 'table')), 'deux tableaux homonymes : message explicite, pas un silence');
ok(X.choisirObjet([chart], 'FEUILLET', 'ABSENT', 'chart') === null, 'objet vraiment absent : aucun choix');
ok(X.motifObjet([chart], 'FEUILLET', 'ABSENT', 'chart') === null, 'absence : pas un motif de non-importabilité');

function catalogue(nom) { return { source: { root: 'banc', path: nom }, objets: [{ type: 'table', name: nom, sheet: 'F', utilisable: true }] }; }
const L = X.creerLecture();
const a = L.demarrer('A.xlsx');
const b = L.demarrer('B.xlsx');
ok(L.appliquer(a, 'A.xlsx', catalogue('A')) === false && L.state.inspected === null, 'A puis B : la réponse A est ignorée');
ok(L.appliquer(b, 'B.xlsx', catalogue('B.xlsx')) === true && L.state.inspected.source.path === 'B.xlsx', 'A puis B : seul B est appliqué');
const t1 = L.demarrer('B.xlsx');
const t2 = L.demarrer('B.xlsx');
ok(L.appliquer(t2, 'B.xlsx', catalogue('B2')) === true, 'deux relectures : la plus récente s\'applique');
ok(L.appliquer(t1, 'B.xlsx', catalogue('B1')) === false && L.state.inspected.source.path === 'B2', 'réponse ancienne après la récente : ignorée');
ok(L.appliquer(t1, 'B.xlsx', null, 'échec ancien') === false && L.state.error === null && L.state.inspected.source.path === 'B2', 'échec périmé après succès courant : le catalogue reste');
const avant = L.state.token;
L.invalider();
ok(L.state.token !== avant && L.state.inspected === null && L.state.key === null, 'changement de chemin : invalidation immédiate, catalogue vidé');
ok(L.appliquer(t2, 'B.xlsx', catalogue('B2')) === false, 'réponse du classeur précédent après invalidation : refusée');
L.fermer();
ok(L.demarrer('A.xlsx') === 0 && L.appliquer(1, 'A.xlsx', catalogue('A')) === false, 'formulaire fermé : aucune lecture appliquée');

const retour = X.creerLecture();
const r1 = retour.demarrer('A.xlsx');
retour.invalider();
const rB = retour.demarrer('B.xlsx');
retour.invalider();
const rA = retour.demarrer('A.xlsx');
ok(retour.appliquer(r1, 'A.xlsx', catalogue('A-vieux')) === false, 'A puis B puis A : la première réponse A est ignorée');
ok(retour.appliquer(rB, 'B.xlsx', catalogue('B')) === false, 'A puis B puis A : B est ignoré');
ok(retour.appliquer(rA, 'A.xlsx', catalogue('A.xlsx')) === true && retour.state.inspected.source.path === 'A.xlsx', 'A puis B puis A : seule la dernière lecture de A compte');

function choisirV234(objets, sheet, name, kind) {
  const choisi = X.choisirObjet(objets, sheet, name, kind);
  if (choisi) return choisi;
  sheet = String(sheet || '').trim();
  name = String(name || '').trim();
  const pool = (objets || []).filter(o => o && o.utilisable && o.sheet === sheet && (kind === 'chart' ? o.type === 'chart' : o.type !== 'chart'));
  const hit = o => [o.name].concat(o.alias || []).some(n => n === name);
  let found = pool.filter(hit);
  if (found.length > 1) {
    const loc = found.filter(o => o.scope === sheet);
    if (loc.length === 1) return loc[0];
  }
  return found.length === 1 ? found[0] : null;
}
const bug = [
  { type: 'table', name: 'TEST', detail: 'A1:B3', sheet: 'FEUILLET', scope: null, utilisable: true },
  { type: 'name', name: 'TEST', detail: 'D1:E3', sheet: 'FEUILLET', scope: 'FEUILLET', utilisable: true },
];
ok(choisirV234(bug, 'FEUILLET', 'TEST', 'table').type === 'name', 'V234 : la portée locale choisit le nom défini malgré une autre plage');
ok(X.choisirObjet(bug, 'FEUILLET', 'TEST', 'table') === null, 'V235 : tableau et nom local de plages différentes restent ambigus');
ok(/plusieurs objets/.test(X.motifObjet(bug, 'FEUILLET', 'TEST', 'table')), 'V235 : l\'ambiguïté est explicite');

const matrice = [
  ['global même plage', [{ type: 'table', name: 'TEST', detail: 'A1:B3', sheet: 'F', scope: null, utilisable: true }, { type: 'name', name: 'TEST', detail: 'A1:B3', sheet: 'F', scope: null, utilisable: true }], 'table'],
  ['local autre plage', bug, null],
  ['local et global autres plages', [
    { type: 'name', name: 'TEST', detail: 'A1:B3', sheet: 'F', scope: null, utilisable: true },
    { type: 'name', name: 'TEST', detail: 'D1:E3', sheet: 'F', scope: 'F', utilisable: true },
  ], null],
  ['local et global même plage', [
    { type: 'name', name: 'TEST', detail: 'A1:B3', sheet: 'F', scope: null, utilisable: true },
    { type: 'name', name: 'TEST', detail: 'A1:B3', sheet: 'F', scope: 'F', utilisable: true },
  ], 'name'],
  ['autre feuille ignorée', [
    { type: 'table', name: 'TEST', detail: 'A1:B3', sheet: 'F', scope: null, utilisable: true },
    { type: 'name', name: 'TEST', detail: 'D1:E3', sheet: 'G', scope: 'G', utilisable: true },
  ], 'table'],
  ['alias displayName', [{ type: 'table', name: 'TEST_', alias: ['TEST_', 'TEST'], detail: 'A1:B3', sheet: 'F', scope: null, utilisable: true }], 'table'],
  ['casse unique', [{ type: 'chart', name: 'TEST', sheet: 'F', scope: null, utilisable: true }], 'chart'],
  ['un seul objet', [{ type: 'table', name: 'TEST', detail: 'A1:B3', sheet: 'F', scope: null, utilisable: true }], 'table'],
];
matrice.forEach(function (cas) {
  const kind = cas[2] === 'chart' ? 'chart' : 'table';
  const nom = cas[0] === 'casse unique' ? 'test' : 'TEST';
  const obtenu = X.choisirObjet(cas[1], cas[1][0].sheet, nom, kind);
  ok((cas[2] === null ? obtenu === null : obtenu && obtenu.type === cas[2]), 'matrice ' + cas[0]);
});
const attendu = { chemin: 'A.xlsx', sheet: 'F', objet: 'TEST', kind: 'table' };
const lecture = { ok: true, chemin: 'A.xlsx', token: 2, source: { path: 'A.xlsx' } };
ok(X.contextePerime(attendu, { chemin: 'B.xlsx', sheet: 'F', objet: 'TEST', kind: 'table' }, lecture, 2) === true, 'changement de classeur : opération périmée');
ok(X.contextePerime(attendu, { chemin: 'A.xlsx', sheet: 'G', objet: 'TEST', kind: 'table' }, lecture, 2) === true, 'changement de feuille : opération périmée');
ok(X.contextePerime(attendu, { chemin: 'A.xlsx', sheet: 'F', objet: 'AUTRE', kind: 'table' }, lecture, 2) === true, 'changement d\'objet : opération périmée');
ok(X.contextePerime(attendu, { chemin: 'A.xlsx', sheet: 'F', objet: 'TEST', kind: 'chart' }, lecture, 2) === true, 'changement de type : opération périmée');
ok(X.contextePerime(attendu, attendu, { ok: true, chemin: 'A.xlsx', token: 1 }, 2) === true, 'jeton ancien : opération périmée');
ok(X.contextePerime(attendu, attendu, lecture, 2) === false, 'contexte inchangé : la validation peut continuer');

function confirmerV235(vrOk) { return !!vrOk; }
const pieces = { ouvert: true, vrOk: true, lien: true, signature: true };
const ctxB = { chemin: 'A.xlsx', sheet: 'F', objet: 'B', kind: 'table' };
const okC = X.suiteConfirmation(Object.assign({ attendu: ctxB, courant: { chemin: 'A.xlsx', sheet: 'F', objet: 'C', kind: 'table' } }, pieces));
ok(confirmerV235(true) === true, 'V235 : Confirmer enregistre B même si le champ est devenu C');
ok(okC.ecrire === false && /rien n'a été modifié/.test(okC.message), 'V236 : B vers C pendant applyEdit, aucune écriture');
ok(X.suiteConfirmation(Object.assign({ attendu: ctxB, courant: { chemin: 'Z.xlsx', sheet: 'F', objet: 'B', kind: 'table' } }, pieces)).ecrire === false, 'confirmation : classeur changé');
ok(X.suiteConfirmation(Object.assign({ attendu: ctxB, courant: { chemin: 'A.xlsx', sheet: 'G', objet: 'B', kind: 'table' } }, pieces)).ecrire === false, 'confirmation : feuille changée');
ok(X.suiteConfirmation(Object.assign({ attendu: ctxB, courant: { chemin: 'A.xlsx', sheet: 'F', objet: 'B', kind: 'chart' } }, pieces)).ecrire === false, 'confirmation : type changé');
var busy = false, ecritures = 0;
function clic(courant) {
  if (busy) return 'ignore';
  busy = true;
  var d = X.suiteConfirmation(Object.assign({ attendu: ctxB, courant: courant }, pieces));
  if (!d.ecrire) { busy = false; return 'refuse'; }
  ecritures += 1; busy = false; return 'ecrit';
}
ok(clic(ctxB) === 'ecrit' && ecritures === 1, 'confirmation inchangée : une écriture');
busy = true;
ok(clic(ctxB) === 'ignore' && ecritures === 1, 'double clic : pas de seconde écriture');
busy = false;
ok(X.suiteConfirmation(Object.assign({}, pieces, { attendu: ctxB, courant: ctxB, ouvert: false })).formulaire === false, 'formulaire fermé ou plus récent : pas de contamination');
ok(X.suiteConfirmation(Object.assign({}, pieces, { attendu: ctxB, courant: ctxB, lien: false })).ecrire === false, 'liaison supprimée : aucune écriture');
ok(X.suiteConfirmation(Object.assign({}, pieces, { attendu: ctxB, courant: ctxB, signature: false })).ecrire === false, 'objet TRAME modifié : aucune écriture');
ok(X.suiteConfirmation(Object.assign({}, pieces, { attendu: ctxB, courant: ctxB, vrOk: false, erreur: 'lecture' })).ecrire === false, 'échec de lecture : aucune écriture');

if (fails) process.exit(1);
