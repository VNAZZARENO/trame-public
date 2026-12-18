/* Coordinateur PUR : une transaction existante contient les valeurs et TOUS leurs résultats dépendants. */
(function(DM){'use strict';
  var codes={NAME:'#NOM?',DIVISION:'#DIV/0!',REFERENCE:'#REF!',TYPE:'#VALEUR!',SYNTAX:'#VALEUR!',DOMAIN:'#NOMBRE!',LIMIT:'#NOMBRE!',CYCLE:'#CYCLE!',EMPTY:'#DONNEE!',SOURCE:'#SOURCE!',NA:'#N/A'};
  function enabled(){return DM.calculationContract&&DM.calculationContract.enabled();}
  function rows(e){var out=e.content.rows.slice();if(e.style.showHeader!==false)out.unshift({rowKey:'@header',cells:Object.fromEntries(e.content.columns.map(function(c){return[c.columnKey,{value:c.header}];}))});return out;}
  function hash(value){var s=JSON.stringify(value),h=2166136261;for(var i=0;i<s.length;i++)h=Math.imul(h^s.charCodeAt(i),16777619);return 'v1:'+(h>>>0).toString(16).padStart(8,'0');}
  function formula(expr){return {expr:expr,dialect:'trame-fr-1',state:'error',error:'#DONNEE!',signature:'v1:00000000'};}
  function rewrite(expr,transform){
    function display(ref,next){
      if(!next||next.row<0||next.col<0||next.row>=1048576||next.col>=16384)return '#REF!';
      var address=DM.formulaPreview.address(next.row,next.col),m=/^([A-Z]+)(\d+)$/.exec(address);
      return (ref.absoluteColumn?'$':'')+m[1]+(ref.absoluteRow?'$':'')+m[2];
    }
    return expr.replace(/"(?:[^"]|"")*"|\$?[A-Za-z]{1,4}\$?[1-9]\d{0,6}(?:\s*:\s*\$?[A-Za-z]{1,4}\$?[1-9]\d{0,6})?/g,function(text){
      if(text[0]==='"')return text;var p=DM.formulaPreview.parse('='+text);if(!p.ok)return text;
      var ref=p.value;
      if(ref.kind==='ref')return display(ref,transform(ref));
      if(ref.kind!=='range')return text;
      var mapped=transform.range?transform.range(ref.first,ref.last):{first:transform(ref.first),last:transform(ref.last)};
      if(!mapped)return '#REF!';
      var first=display(ref.first,mapped.first),last=display(ref.last,mapped.last);
      return first==='#REF!'||last==='#REF!'?'#REF!':first+':'+last;
    });
  }
  function shift(expr,dr,dc){return rewrite(expr,function(r){return {row:r.row+(r.absoluteRow?0:dr),col:r.col+(r.absoluteColumn?0:dc)};});}
  function normalize(before,draft,options){
    if(!enabled())return;
    if(draft.calculationContract&&draft.calculationContract!==DM.calculationContract.version)return;
    if(draft.formulaSourceContract && (!DM.formulaSource || !DM.formulaSource.enabled()))return;
    draft.slides.forEach(function(s){s.elements.forEach(function(e){
      if(e.kind!=='table')return;
      var old=before&&DM.utils.findElement(before,e.elementId),prev=old&&old.element;
      if(prev&&prev.kind==='table'){
        var oldRows=rows(prev).map(function(r){return r.rowKey;}),newRows=rows(e).map(function(r){return r.rowKey;});
        var oldCols=prev.content.columns.map(function(c){return c.columnKey;}),newCols=e.content.columns.map(function(c){return c.columnKey;});
        var structural=JSON.stringify([oldRows,oldCols])!==JSON.stringify([newRows,newCols]);
        function map(ref){return {row:newRows.indexOf(oldRows[ref.row]),col:newCols.indexOf(oldCols[ref.col])};}
        map.range=function(first,last){
          var rs=oldRows.slice(Math.min(first.row,last.row),Math.max(first.row,last.row)+1).map(function(k){return newRows.indexOf(k);}).filter(function(n){return n>=0;});
          var cs=oldCols.slice(Math.min(first.col,last.col),Math.max(first.col,last.col)+1).map(function(k){return newCols.indexOf(k);}).filter(function(n){return n>=0;});
          if(!rs.length||!cs.length)return null;
          return {first:{row:rs[first.row<=last.row?0:rs.length-1],col:cs[first.col<=last.col?0:cs.length-1]},last:{row:rs[first.row<=last.row?rs.length-1:0],col:cs[first.col<=last.col?cs.length-1:0]}};
        };
        e.content.rows.forEach(function(r){e.content.columns.forEach(function(c){var cell=r.cells[c.columnKey],oldRow=prev.content.rows.find(function(x){return x.rowKey===r.rowKey;}),previous=oldRow&&oldRow.cells[c.columnKey];
          if(!cell||!cell.formula)return;
          if(previous&&previous.formula&&previous.formula.expr===cell.formula.expr&&previous.value!==cell.value){delete cell.formula;return;}
          // P10-18 : un tri fournit sa propre correspondance (permutation : plages jamais élargies), vérifiée avant le commit
          if(structural)cell.formula.expr=rewrite(cell.formula.expr,(options&&options.rowMaps&&options.rowMaps[e.elementId])||map);
        });});
      }
      var sourceIds=Object.create(null);e.content.rows.forEach(function(r){Object.keys(r.cells).forEach(function(k){var f=r.cells[k]&&r.cells[k].formula;if(f&&f.sourceBindingId)sourceIds[f.sourceBindingId]=true;});});
      var previousIds=Object.create(null);if(prev)(prev.bindings||[]).forEach(function(b){if(b.role==='series'&&b.performance)previousIds[b.bindingId]=true;});
      e.bindings=(e.bindings||[]).filter(function(b){return !previousIds[b.bindingId]||sourceIds[b.bindingId];});
      if(Object.keys(sourceIds).length)draft.formulaSourceContract='trame-source-1';
      recalculate(e,draft.reportingDate,Object.assign({},options,{projectId:draft.projectId}));
    });});
    var used=false;function scan(n){if(!n||typeof n!=='object')return;if(n.formula||n.performance||n.percentBasis)used=true;Object.keys(n).forEach(function(k){scan(n[k]);});}scan(draft.slides);
    if(used)draft.calculationContract=DM.calculationContract.version;
  }
  var fallbackCache = null;
  function recalculate(e,reporting,options){
    var o=options||{},cache=o.cache||(fallbackCache||(fallbackCache=DM.calculationCache&&DM.calculationCache.create()));
    var rs=rows(e),formulas=Object.create(null),cells=Object.create(null),positions=Object.create(null),refs=Object.create(null);
    var scope=o.projectId||'@probe',engine=DM.calculationCache?DM.calculationCache.engine:'p712-1';
    var bindings=Object.create(null);(e.bindings||[]).forEach(function(b){bindings[b.bindingId]=b;});
    rs.forEach(function(r,ri){e.content.columns.forEach(function(c,ci){var cell=r.cells[c.columnKey],a=DM.formulaPreview.address(ri,ci);cells[a]=cell;positions[a]={row:ri,col:ci};if(cell&&cell.formula)formulas[a]=cell.formula.expr;});});
    if(!Object.keys(formulas).length)return;
    function format(ref){var row=rs[ref.row],col=e.content.columns[ref.col];return row&&col?(((e.style.cellStyles||{})[row.rowKey]||{})[col.columnKey]||{}).format||((e.style.columnStyles||{})[col.columnKey]||{}).format||null:null;}
    Object.keys(formulas).forEach(function(a){var r=DM.formulaPreviewGraph.references(formulas[a],{functions:true});refs[a]=r.ok?r.value.map(function(x){return x.address;}):[];});
    function descriptor(a){
      var cell=cells[a],pos=positions[a],f=cell&&cell.formula,b=cell&&bindings[f&&f.sourceBindingId||cell.bindingId];
      return [a,pos&&rs[pos.row].rowKey,pos&&e.content.columns[pos.col].columnKey,
        f?{expr:f.expr,dialect:f.dialect,sourceBindingId:f.sourceBindingId||null}:cell?{value:cell.value}:null,
        pos?format(pos):null,b||null,b&&DM.tableData&&DM.tableData.dependsOnReporting(b)?reporting||null:null];
    }
    var signatures=Object.create(null),entries=Object.create(null);
    Object.keys(formulas).forEach(function(a){
      var seen=Object.create(null);
      function collect(k){if(seen[k])return;seen[k]=true;(refs[k]||[]).forEach(collect);}
      collect(a);
      // Comparaison exacte, sans se fier au hash compact du contrat persistant.
      signatures[a]=JSON.stringify([engine,scope,e.elementId,a,Object.keys(seen).sort().map(descriptor),window.TRAME_TOLERANCES_OBSERVATION||{}]);
    });
    var result=DM.formulaPreviewGraph.calculate(formulas,function(ref){var cell=cells[ref.address];return cell?cell.value:undefined;},{functions:true,
      format:format,cached:function(a){return !o.force&&cache?cache.get(scope,e.elementId,a,signatures[a]):null;},
      source:function(address,period){if(!DM.formulaSource)throw {formulaPreviewError:true,kind:'SOURCE',message:'Source de formule indisponible.'};return DM.formulaSource.read(e,cells[address],period,reporting);}});
    Object.keys(formulas).forEach(function(a){var cell=cells[a],r=result.ok?result.results[a]:result;
      cell.formula.state=r.ok?'valid':'error';cell.formula.error=r.ok?null:(codes[r.error.kind]||'#VALEUR!');cell.value=r.ok?r.value.number:null;
      cell.formula.signature=hash(signatures[a]);entries[a]={signature:signatures[a],result:r};
    });
    if(cache)cache.remember(scope,e.elementId,entries,(e.bindings||[]).filter(function(b){return b.dateRule;}));
    DM.calculationModel.last={table:e.elementId,evaluated:result.evaluated||[],reused:result.reused||[],cycles:result.cycles||[]};
    return result;
  }
  DM.calculationModel={enabled:enabled,formula:formula,normalize:normalize,recalculate:recalculate,shift:shift,rewrite:rewrite,hash:hash,codes:codes};
})(window.DeckMaker=window.DeckMaker||{});
