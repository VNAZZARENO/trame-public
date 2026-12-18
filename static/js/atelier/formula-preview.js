/* Parseur/calculateur PUR commun. Mode historique : aperçus arithmétiques uniquement.
   L'option explicite functions active le dialecte trame-fr-1 du contrat Batch 04 isolé.
   Références et source résolues par callbacks fermés ; aucun DOM, réseau ou stockage. */
(function (DM) {
  'use strict';
  var LIMITS = { characters: 4096, tokens: 2048, depth: 64, references: 1024 };
  function problem(kind, message, position) { return { formulaPreviewError: true, kind: kind, message: message, position: position || 0 }; }
  /* P12-28 : une cellule dont la valeur est une ERREUR EXCEL conservée par l'importation (texte « #N/A », « #VALEUR! », « #DIV/0! »…,
     ou message Bloomberg « #N/A Requesting Data… ») n'est jamais un nombre, un texte à ignorer ni une cellule vide : toute formule qui la
     lit échoue avec l'erreur correspondante (comme Excel). Les erreurs sans équivalent TRAME deviennent #SOURCE!. */
  var EXCEL_ERRORS = { '#N/A': 'NA', '#DIV/0!': 'DIVISION', '#REF!': 'REFERENCE', '#NOM?': 'NAME', '#NAME?': 'NAME', '#VALEUR!': 'TYPE',
    '#VALUE!': 'TYPE', '#NOMBRE!': 'DOMAIN', '#NUM!': 'DOMAIN', '#NUL!': 'SOURCE', '#NULL!': 'SOURCE',
    '#GETTING_DATA': 'SOURCE', '#SPILL!': 'SOURCE', '#CALC!': 'SOURCE', '#BUSY!': 'SOURCE', '#FIELD!': 'SOURCE', '#BLOCKED!': 'SOURCE',
    '#CONNECT!': 'SOURCE', '#UNKNOWN!': 'SOURCE', '#ERREUR': 'SOURCE' };
  function excelErrorProblem(v, key) {
    if (typeof v !== 'string') return null;
    var t = v.trim().toUpperCase(), kind = Object.prototype.hasOwnProperty.call(EXCEL_ERRORS, t) ? EXCEL_ERRORS[t] : null;
    if (!kind && /^(#N\/A\b|#NAME\?)/.test(t)) kind = t.indexOf('#NAME?') === 0 ? 'NAME' : 'NA';   // messages Bloomberg
    return kind ? problem(kind, 'La cellule ' + key + ' contient une erreur Excel (' + v.trim() + ') : aucun calcul n\u2019en est tiré.') : null;
  }
  function attempt(fn) {
    try { return { ok: true, value: fn() }; }
    catch (e) {
      if (!e || !e.formulaPreviewError) throw e;
      return { ok: false, error: { kind: e.kind, message: e.message, position: e.position } };
    }
  }
  function columnNumber(name) {
    var n = 0;
    for (var i = 0; i < name.length; i++) n = n * 26 + name.charCodeAt(i) - 64;
    return n;
  }
  function columnName(n) {
    var name = '';
    for (n += 1; n > 0; n = Math.floor((n - 1) / 26)) name = String.fromCharCode(65 + (n - 1) % 26) + name;
    return name;
  }
  function tokenize(expression, extended) {
    if (typeof expression !== 'string' || expression.charAt(0) !== '=') throw problem('SYNTAX', 'Commencez le calcul par =.');
    if (expression.length > LIMITS.characters) throw problem('LIMIT', 'Calcul trop long.');
    var out = [], i = 1;
    while (i < expression.length) {
      if (/\s/.test(expression.charAt(i))) { i++; continue; }
      if (out.length >= LIMITS.tokens) throw problem('LIMIT', 'Trop de termes dans le calcul.', i);
      var rest = expression.slice(i), m;
      if ((m = /^(?:\d+(?:[.,]\d+)?|[.,]\d+)/.exec(rest))) {
        var number = Number(m[0].replace(',', '.'));
        if (!Number.isFinite(number)) throw problem('DOMAIN', 'Nombre non fini.', i);
        out.push({ type: 'number', value: number, at: i }); i += m[0].length;
      } else if ((m = /^(\$?)([A-Za-z]{1,4})(\$?)([1-9]\d{0,6})/.exec(rest))) {
        var col = columnNumber(m[2].toUpperCase()), row = Number(m[4]);
        if (col > 16384 || row > 1048576) throw problem('REFERENCE', 'Référence hors des limites A1 de cet aperçu.', i);
        out.push({ type: 'ref', row: row - 1, col: col - 1, absoluteColumn: !!m[1], absoluteRow: !!m[3], at: i });
        i += m[0].length;
      } else if (extended && (m = /^#(?:REF!|DIV\/0!|NOM\?|VALEUR!|NOMBRE!|CYCLE!|DONNEE!|SOURCE!|DATE!|N\/A)/.exec(rest))) {
        out.push({type:'error',value:m[0],at:i});i+=m[0].length;
      } else if (extended && (m = /^[A-Za-z_][A-Za-z_.]*/.exec(rest))) {
        out.push({type:'name',value:m[0].toUpperCase(),at:i});i+=m[0].length;
      } else if (extended && rest[0] === '"') {
        var text='',closed=false;i++;
        while(i<expression.length){if(expression[i]==='"'){if(expression[i+1]==='"'){text+='"';i+=2;}else{i++;closed=true;break;}}else text+=expression[i++];}
        if(!closed)throw problem('SYNTAX','Texte non terminé.',i);
        out.push({type:'string',value:text,at:i});
      } else if (extended && (m=/^(?:>=|<=|<>)/.exec(rest))) {
        out.push({type:m[0],at:i});i+=2;
      } else if (('+-*/^():'+(extended?';=><':'')).indexOf(expression.charAt(i)) !== -1) {
        out.push({ type: expression.charAt(i), at: i }); i++;
      } else throw problem('SYNTAX', 'Symbole non autorisé. Seuls les nombres, références A1 et opérateurs sont disponibles dans cet aperçu.', i);
    }
    out.push({ type: 'end', at: i });
    return out;
  }
  function build(expression, extended) {
    var tokens = tokenize(expression, extended), at = 0, depth = 0;
    function peek() { return tokens[at]; }
    function take(type) { if (peek().type === type) return tokens[at++]; return null; }
    function nested(fn) {
      if (++depth > LIMITS.depth) throw problem('LIMIT', 'Calcul trop imbriqué.', peek().at);
      var result = fn(); depth--; return result;
    }
    function primary() {
      var t = take('number');
      if (t) return { kind: 'number', value: t.value };
      if((t=take('string')))return {kind:'literal',value:t.value};
      if((t=take('error')))return {kind:'error',code:t.value};
      if((t=take('name'))){
        if(t.value==='VRAI'||t.value==='FAUX')return {kind:'literal',value:t.value==='VRAI'};
        if(!take('('))throw problem('NAME','Nom inconnu : '+t.value+'.',t.at);
        var args=[];
        if(!take(')')){do{if(args.length>=128)throw problem('LIMIT','Trop de paramètres.');args.push(nested(compare));}while(take(';'));
          if(!take(')'))throw problem('SYNTAX','Parenthèse fermante attendue.',peek().at);}
        return {kind:'call',name:t.value,args:args};
      }
      if ((t = take('ref'))) {
        var first = { kind: 'ref', row: t.row, col: t.col, absoluteColumn: t.absoluteColumn, absoluteRow: t.absoluteRow };
        if (!take(':')) return first;
        var last = take('ref');
        if (!last) throw problem('SYNTAX', 'Une plage attend deux références A1.', peek().at);
        return { kind: 'range', first: first, last: { kind: 'ref', row: last.row, col: last.col, absoluteColumn: last.absoluteColumn, absoluteRow: last.absoluteRow } };
      }
      if (take('(')) {
        var node = nested(compare);
        if (!take(')')) throw problem('SYNTAX', 'Parenthèse fermante manquante.', peek().at);
        return { kind: 'group', value: node };
      }
      throw problem('SYNTAX', 'Nombre, référence ou parenthèse attendu.', peek().at);
    }
    function power() {
      var node = primary();
      if (take('^')) {
        var right = nested(unary);
        if (right.kind === 'binary' && right.op === '^') throw problem('SYNTAX', 'Ajoutez des parenthèses aux puissances enchaînées.', peek().at);
        node = { kind: 'binary', op: '^', left: node, right: right };
      }
      return node;
    }
    function unary() {
      var sign = take('+') || take('-');
      if (!sign) return power();
      var node = nested(unary);
      if (node.kind === 'binary' && node.op === '^') throw problem('SYNTAX', 'Ajoutez des parenthèses autour du signe et de la puissance.', sign.at);
      return { kind: 'unary', op: sign.type, value: node };
    }
    function product() {
      var node = unary(), op;
      while ((op = take('*') || take('/'))) node = { kind: 'binary', op: op.type, left: node, right: unary() };
      return node;
    }
    function sum() {
      var node = product(), op;
      while ((op = take('+') || take('-'))) node = { kind: 'binary', op: op.type, left: node, right: product() };
      return node;
    }
    function compare(){var node=sum(),op;while((op=take('=')||take('>')||take('<')||take('>=')||take('<=')||take('<>')))node={kind:'binary',op:op.type,left:node,right:sum()};return node;}
    var tree = compare();
    if (peek().type !== 'end') throw problem('SYNTAX', 'Terme inattendu ou opérateur manquant.', peek().at);
    return tree;
  }
  function calculate(expression, resolver, options) {
    var extended=!!(options&&options.functions);
    return attempt(function () {
      var tree = build(expression, extended), dependencies = [], seen = Object.create(null), work = 0;
      function number(v){if(typeof v!=='number'||!Number.isFinite(v))throw problem('TYPE','Nombre fini attendu, sans conversion implicite.');return v;}
      function reference(node, loose, capture){
        var key=columnName(node.col)+(node.row+1);
        if(typeof resolver!=='function')throw problem('REFERENCE','Référence sans tableau : '+key+'.');
        if(!seen[key]){if(dependencies.length>=LIMITS.references)throw problem('LIMIT','Trop de références.');seen[key]=true;dependencies.push(key);}
        var v;
        // P4 (batch 02B) : en capture, l'erreur d'une cellule amont devient une valeur marquée que la fonction propage
        // seulement si elle peut changer le résultat. Budget (LIMIT) et référence hors tableau restent immédiats.
        if(capture===true){try{v=resolver({row:node.row,col:node.col,address:key});}catch(e){if(!e||!e.formulaPreviewError||e.kind==='LIMIT')throw e;return {formulaError:e};}}
        else v=resolver({row:node.row,col:node.col,address:key});
        if(v===undefined)throw problem('REFERENCE','Référence hors du tableau : '+key+'.');
        var excelError=excelErrorProblem(v,key);   // P12-28 : erreur Excel importée = erreur propagée, jamais ignorée ni convertie
        if(excelError){if(capture===true)return {formulaError:excelError};throw excelError;}
        if(typeof v==='number'&&!Number.isFinite(v))throw problem('DOMAIN','Nombre non fini dans '+key+'.');
        if(loose)return v;
        if(v===null||v==='')throw problem('EMPTY','Cellule vide : '+key+'.');
        if(extended)return v;
        if(typeof v!=='number'||!Number.isFinite(v))throw problem('TYPE','Nombre brut fini attendu dans '+key+' ; aucun texte n’est converti.');
        return v;
      }
      function argument(node, capture){
        if(node.kind!=='range')return run(node);
        var r0=Math.min(node.first.row,node.last.row),r1=Math.max(node.first.row,node.last.row),c0=Math.min(node.first.col,node.last.col),c1=Math.max(node.first.col,node.last.col),values=[];
        if((r1-r0+1)*(c1-c0+1)>LIMITS.references)throw problem('LIMIT','Plage trop grande.');
        for(var r=r0;r<=r1;r++)for(var c=c0;c<=c1;c++)values.push(reference({row:r,col:c},true,capture===true));
        return {range:true,rows:r1-r0+1,cols:c1-c0+1,values:values};
      }
      function call(node){
        if(!DM.formulaFunctions)throw problem('NAME','Fonction indisponible.');
        return DM.formulaFunctions.run(node,run,argument,number,problem,options);
      }
      function run(node) {
        if (++work > LIMITS.tokens * 2) throw problem('LIMIT', 'Budget de calcul dépassé.');
        var v;
        if (node.kind === 'number') return node.value;
        if (node.kind === 'literal') return node.value;
        if (node.kind === 'error') throw problem(node.code==='#REF!'?'REFERENCE':'TYPE',node.code);
        if (node.kind === 'call') return call(node);
        if (node.kind === 'group') return run(node.value);
        if (node.kind === 'range') throw problem('TYPE', 'Une plage ne produit pas un nombre seule. Les fonctions sur plages ne sont pas activées.');
        if (node.kind === 'ref') {
          return reference(node,false);
        }
        if (node.kind === 'unary') v = node.op === '-' ? -number(run(node.value)) : number(run(node.value));
        else {
          var left = run(node.left), right = run(node.right);
          if(['=','>','<','>=','<=','<>'].indexOf(node.op)>=0){
            number(left);number(right);
            return node.op==='='?left===right:node.op==='<>'?left!==right:node.op==='>'?left>right:node.op==='<'?left<right:node.op==='>='?left>=right:left<=right;
          }
          number(left);number(right);
          if (node.op === '/' && right === 0) throw problem('DIVISION', 'Division par zéro.');
          if (node.op === '+') v = left + right;
          else if (node.op === '-') v = left - right;
          else if (node.op === '*') v = left * right;
          else if (node.op === '/') v = left / right;
          else {
            if (left === 0 && right === 0) throw problem('DOMAIN', 'La puissance 0^0 n’est pas définie dans cet aperçu.');
            v = Math.pow(left, right);
          }
        }
        if (!Number.isFinite(v)) throw problem('DOMAIN', 'Résultat non fini ou domaine numérique invalide.');
        return v;
      }
      return { number: run(tree), dependencies: dependencies, mode: 'preview' };
    });
  }
  DM.formulaPreview = { limits: Object.freeze(LIMITS), parse: function (text, options) { return attempt(function () { return build(text,!!(options&&options.functions)); }); },
    calculate: calculate, address: function (row, col) { return columnName(col) + (row + 1); } };
})(window.DeckMaker = window.DeckMaker || {});
