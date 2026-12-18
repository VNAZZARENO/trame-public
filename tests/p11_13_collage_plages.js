// Tests rapides du moteur réel, sans navigateur ni source financière.
const assert=require('node:assert/strict'),path=require('node:path');
global.window=global;global.DeckMaker={};
const root=path.resolve(process.argv[2]||'.'), before=process.argv.includes('--before');
for(const name of ['contrats.js','element-ops.js','table-render.js','table-structure.js'])require(path.join(root,'static/js/atelier',name));
require(path.join(root,'tests/atelier/fixtures/p11_13_taux_changes.js'));
require(before?path.join(root,'docs/verification/p11_13/table-clipboard-avant.js'):path.join(root,'static/js/atelier/table-clipboard.js'));
const DM=DeckMaker,U=DM.utils,T=DM.workspace.tableStructure,O=DM.workspace.ops07,B=DM.workspace.tableClipboard,R=DM.workspace.tables;
let count=0;
function test(name,fn){fn();count++;console.log('PASS '+name);}
function geometry(e){const f=R.rowLayout(e,e.layout.height*540-R.frameBorderInsetPt(e)),n=R.naturalHeights(e,f.pad,f.hx,f.k);
 return {slideWidthPt:960,slideHeightPt:540,rowsPt:e.content.rows.map(r=>f.heights[r.rowKey]??Math.max((e.style.rowStyles?.[r.rowKey]||{}).heightPt||0,n.rows[r.rowKey]))};}
function source(e,r0=6,c0=2,r1=9,c1=4){const x=O.extractTableRange(e,{r0,c0,r1,c1});assert(x.ok,x.message);return x.value;}
const base=p1113Table(),src=source(base),start={r:12,c:2};
const valid=U.validateProject(Object.assign(U.createBlankProject(),{slides:[{slideId:'s',elements:[base]}]}));assert(valid.ok,valid.errors.join('\n'));
if(before){const original=JSON.stringify(base),out=B.pasteRange(base,src,start,geometry(base));assert(!out.ok&&out.message.includes('comprimer'),out.message);assert.equal(JSON.stringify(base),original);console.log('REPRODUIT: '+out.message);process.exit(0);}
function immutablePaste(target,s,mode,at=start){const snap=JSON.stringify(target),out=B.pasteRange(target,s,at,geometry(target),null,mode);assert.equal(JSON.stringify(target),snap);return out;}
test('Taux -> Changes : 4 x 3, tableau déjà compacté',()=>{
 const out=immutablePaste(base,src);assert(out.ok,out.message);assert.deepEqual(out.element.layout,base.layout);
 assert.deepEqual(out.element.style.rowStyles,base.style.rowStyles);assert.deepEqual(out.element.style.columnStyles,base.style.columnStyles);
 assert.deepEqual(geometry(out.element),geometry(base));
 base.content.rows.forEach((row,r)=>base.content.columns.forEach((col,c)=>{
   const actual=out.element.content.rows[r].cells[col.columnKey];
   if(r>=12&&r<16&&c>=2)assert.equal(actual.value,'X');else{assert.deepEqual(actual,row.cells[col.columnKey]);assert.deepEqual(out.element.style.cellStyles[row.rowKey][col.columnKey],base.style.cellStyles[row.rowKey][col.columnKey]);}
 }));
});
for(const mode of ['source','dest','values','formulas','formats'])test('mode '+mode,()=>{const r=immutablePaste(base,src,mode);assert(r.ok,r.message);assert.deepEqual(geometry(r.element),geometry(base));});
test('transposition 3 x 3',()=>{const r=immutablePaste(base,source(base,6,2,8,4),'transpose');assert(r.ok,r.message);assert.deepEqual(geometry(r.element),geometry(base));});
test('débordement réel : saut de lignes, refus atomique',()=>{const s=U.clone(src);s.content.rows[0].cells.c3.value='X\nX\nX\nX\nX\nX';const r=immutablePaste(base,s);assert(!r.ok&&/hauteur|comprim|débord|ligne/.test(r.message),r.message);});
test('police trop grande refusée sans toucher la destination',()=>{const s=U.clone(src);s.style.cellStyles.r7.c3.fontSizePt=100;const r=immutablePaste(base,s);assert(!r.ok,r.message);});
test('tableau verrouillé',()=>{const e=U.clone(base);e.locked=true;assert.match(immutablePaste(e,src).message,/verrouill/);});
test('destination liée au DataLoader',()=>{const e=U.clone(base);e.bindings=[{bindingId:'protected',role:'cell',label:'NAV',seriesId:'fixture_fonds|ZZF01 XX|NAV',universeId:'fixture_fonds',dateRule:{kind:'report'}}];e.content.rows[12].cells.c3={value:108.31,bindingId:'protected'};assert.match(immutablePaste(e,src).message,/liée aux données/);});
test('fusion incompatible',()=>{const e=U.clone(base);e.content.merges.push({rowKey:'r13',columnKey:'c3',rowSpan:1,colSpan:2});assert.match(immutablePaste(e,src).message,/fusion incompatible/);});
test('fusion complète compatible, contenu et dimensions',()=>{const e=U.clone(base);e.content.merges.push({rowKey:'r7',columnKey:'c3',rowSpan:1,colSpan:2},{rowKey:'r13',columnKey:'c3',rowSpan:1,colSpan:2});e.content.rows[6].cells.c4.value='';const s=source(e);const r=immutablePaste(e,s);assert(r.ok,r.message);assert.deepEqual(geometry(r.element),geometry(e));});
test('aucune extension implicite du tableau',()=>{const r=immutablePaste(base,src,'source',{r:24,c:4});assert(!r.ok&&/destination|dimensions|dépasse|agrandir/.test(r.message),r.message);});
console.log('TOTAL '+count+' PASSES');
