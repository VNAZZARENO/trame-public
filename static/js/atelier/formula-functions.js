/* Fonctions fermées du cahier Phase 6. Ni eval, ni accès réseau ou objets globaux depuis une expression. */
(function(DM){'use strict';
  var names=['PERF','SOMME','MOYENNE','MIN','MAX','NB','SI','SIERREUR','ARRONDI','ABS','SOMMEPROD','PERF_SOURCE',
    // P7-10A : cinq fonctions supplémentaires, conventions explicites de la mission du 05/11/2026.
    'RENDEMENT_LOG','VARIATION','PERF_YTD','PERF_ANNUALISEE','VOLATILITE','MAX_DRAWDOWN','PERF_CUMULEE',
    'SHARPE','CORRELATION','COVARIANCE','BETA','MOYENNE_PONDEREE',
    // P6-11 : 11 fonctions classiques, signatures et règles de la SPEC V2.1 § 9 n° 25 à 35 (types § 9.1, codes § 10.1).
    'MEDIANE','ECARTYPE.STANDARD','RACINE','PUISSANCE','LN','EXP','NB.SI','SOMME.SI','RECHERCHEX','INDEX','EQUIV'];
  // Texte d'aspect numérique (C02) : même motif que les agrégats existants ; jamais converti, seulement détecté.
  function numericText(v){return typeof v==='string'&&/^[+-]?(?:\d[\d.,]*|[.,]\d+)(?:[eE][+-]?\d+)?%?$/.test(v.trim().replace(/\s/g,''));}
  function empty(v){return v===null||v===undefined||v==='';}
  // Multiplie par 2^k en deux facteurs finis : exact hors sous-normaux, sans débordement intermédiaire.
  function scale2(x,k){var h=Math.trunc(k/2);return x*Math.pow(2,h)*Math.pow(2,k-h);}
  function kahan(xs){var s=0,c=0;xs.forEach(function(v){var y=v-c,t=s+y;c=(t-s)-y;s=t;});return s;}
  // Écart-type d'échantillon (n−1) : mise à l'échelle par une puissance de 2, moyenne affinée, deux passes compensées.
  function sampleDeviation(xs,multiplier){
    var m=0;xs.forEach(function(v){m=Math.max(m,Math.abs(v));});if(m===0)return 0;
    var e=Math.ceil(Math.log2(m)),ys=xs.map(function(v){return scale2(v,-e);}),n=ys.length;
    var mean=kahan(ys)/n;mean+=kahan(ys.map(function(y){return y-mean;}))/n;
    var d=ys.map(function(y){return y-mean;}),c=kahan(d),ss=kahan(d.map(function(v){return v*v;}))-c*c/n;
    // Facteur facultatif AVANT remise à l'échelle : évite un sous/débordement intermédiaire de VOLATILITE.
    // Sans facteur, le calcul historique d'ECARTYPE.STANDARD est inchangé.
    return scale2(Math.sqrt(Math.max(0,ss)/(n-1))*(multiplier===undefined?1:multiplier),e);
  }
  // P7-10B uniquement : moments/produits exacts des doubles d'entrée (entiers dyadiques BigInt).
  // Évite annulation catastrophique, sous/débordement intermédiaire et perte des petits termes.
  // Les plages restent bornées par le parseur (1024 références) ; aucun changement des statistiques historiques.
  function dyadic(v){
    var b=new DataView(new ArrayBuffer(8));b.setFloat64(0,v);var hi=b.getUint32(0),lo=b.getUint32(4),e=(hi>>>20)&2047;
    return {m:(hi>>>31?-1n:1n)*(BigInt(hi&1048575)*4294967296n+BigInt(lo)+(e?4503599627370496n:0n)),e:e?e-1075:-1074};
  }
  function floorRatio(a,b){var k=a.toString(2).length-b.toString(2).length;return (k>=0?a<(b<<BigInt(k)):(a<<BigInt(-k))<b)?k-1:k;}
  // Division rationnelle -> double, arrondi au plus proche avec parité, sous-normaux compris.
  function rational(a,b,e){
    if(a===0n)return 0;var sign=a<0n?-1:1;if(a<0n)a=-a;
    var power=floorRatio(a,b)+e;if(power>1023)return sign*Infinity;if(power< -1075)return sign*0;
    var quantum=Math.max(-1074,power-52),shift=e-quantum;
    if(shift>=0)a<<=BigInt(shift);else b<<=BigInt(-shift);
    var q=a/b,r=a%b;if(2n*r>b||2n*r===b&&q%2n)q++;
    return sign*Number(q)*Math.pow(2,quantum);
  }
  function rootRatio(a,b,e){
    if(a===0n)return 0;var h=Math.floor((floorRatio(a,b)+e)/2);
    var d=dyadic(Math.sqrt(rational(a,b,e-2*h)));return rational(d.m,1n,d.e+h);
  }
  function exactSeries(xs){
    var ds=xs.map(dyadic),e=0;ds.forEach(function(d){if(d.m!==0n)e=Math.min(e,d.e);});
    var vs=ds.map(function(d){return d.m===0n?0n:d.m<<BigInt(d.e-e);}),sum=vs.reduce(function(s,v){return s+v;},0n),n=BigInt(xs.length);
    return {v:vs,e:e,sum:sum,ss:n*vs.reduce(function(s,v){return s+v*v;},0n)-sum*sum,n:n};
  }
  // P7-14 : accumuler les doubles d'entrée sans arrondi intermédiaire, puis arrondir UNE fois.
  function sumDyadics(ds,divisor){
    var e=0;ds.forEach(function(d){if(d.m!==0n)e=Math.min(e,d.e);});
    return rational(ds.reduce(function(s,d){return s+(d.m===0n?0n:d.m<<BigInt(d.e-e));},0n),divisor,e);
  }
  function crossMoment(a,b){return a.n*a.v.reduce(function(s,v,i){return s+v*b.v[i];},0n)-a.sum*b.sum;}
  // P2 (batch 02B) : égalité des recherches et critères = identité ou |a−b| ≤ 4·2^-52·max(|a|,|b|) (≈ 4 ulp).
  // Aucune tolérance absolue : zéro n'égale que zéro. Calcul exact (soustraction de Sterbenz, échelle par 4 ε).
  var NEAR=4*Number.EPSILON;
  function near(a,b){return a===b||Math.abs(a-b)<=NEAR*Math.max(Math.abs(a),Math.abs(b));}
  // P1 (batch 02B) : texte comparé sans casse, en minuscules Unicode indépendantes de la langue du poste ;
  // accents, espaces et forme Unicode (NFC/NFD) conservés ; un texte n'égale jamais un nombre.
  function fold(s){return s.toLowerCase();}
  // P4 (batch 02B) : une cellule lue en mode « capture » porte son erreur au lieu de la lever immédiatement.
  function failure(v){return v!==null&&typeof v==='object'&&v.formulaError?v.formulaError:null;}
  // P6 (batch 02B) : jokers * (toute suite, même vide) et ? (un point de code) ; ~*, ~? et ~~ littéraux ; tout autre ~ refusé.
  function pattern(text,problem,name){
    var cs=Array.from(fold(text)),out=[];
    for(var i=0;i<cs.length;i++){
      if(cs[i]==='~'){if(cs[i+1]!=='*'&&cs[i+1]!=='?'&&cs[i+1]!=='~')throw problem('TYPE',name+' : ~ doit précéder *, ? ou ~.');out.push({lit:cs[++i]});}
      else out.push(cs[i]==='*'||cs[i]==='?'?{any:cs[i]}:{lit:cs[i]});
    }
    return out;
  }
  // Correspondance à deux index avec retour sur la dernière étoile : linéaire par tentative, sans regex construite.
  function glob(p,text){
    var s=Array.from(fold(text)),i=0,j=0,star=-1,mark=0;
    while(i<s.length){
      if(j<p.length&&(p[j].any==='?'||p[j].lit===s[i])){i++;j++;}
      else if(j<p.length&&p[j].any==='*'){star=j++;mark=i;}
      else if(star>=0){j=star+1;i=++mark;}
      else return false;
    }
    while(j<p.length&&p[j].any==='*')j++;
    return j===p.length;
  }
  // Critère de NB.SI / SOMME.SI (SPEC n° 31, étendu en 02B) : « [opérateur] nombre », « [= ou <>] texte » (sans casse,
  // jokers), « [= ou <>] » seul pour les cellules vides. Aucun eval ni regex construite depuis la formule.
  function criterion(c,problem,name){
    if(typeof c==='number')return {op:'=',number:true,value:c};
    if(typeof c!=='string')throw problem('TYPE',name+' : critère nombre ou texte attendu.');
    var m=/^(<=|>=|<>|<|>|=)?([\s\S]*)$/.exec(c),op=m[1]||'=',rest=m[2];
    if(/^[+-]?(?:\d+(?:[.,]\d+)?|[.,]\d+)$/.test(rest))return {op:op,number:true,value:Number(rest.replace(',','.'))};
    if(rest===''){if(op==='='||op==='<>')return {op:op,blank:true};throw problem('TYPE',name+' : un critère vide n’accepte que = ou <>.');}
    if(numericText(rest))throw problem('TYPE',name+' : critère d’aspect numérique hors grammaire (nombre sans exposant, % ni séparateur de milliers).');
    if(op!=='='&&op!=='<>')throw problem('TYPE',name+' : un texte se compare seulement avec = ou <>.');
    return {op:op,number:false,value:fold(rest),pattern:/[*?~]/.test(rest)?pattern(rest,problem,name):null};
  }
  // P7 (batch 02B) : « = » et « <> » sont complémentaires sur toute la plage ; > < >= <= ne retiennent que des nombres,
  // en cohérence avec l'égalité P2 (une valeur proche n'est ni strictement supérieure ni strictement inférieure).
  function matches(cr,v){
    var eq;
    if(cr.blank){eq=empty(v);return cr.op==='='?eq:!eq;}
    if(cr.number){
      if(cr.op==='='||cr.op==='<>'){eq=typeof v==='number'&&near(v,cr.value);return cr.op==='='?eq:!eq;}
      if(typeof v!=='number')return false;
      var close=near(v,cr.value);
      return cr.op==='>'?v>cr.value&&!close:cr.op==='<'?v<cr.value&&!close:cr.op==='>='?v>=cr.value||close:v<=cr.value||close;
    }
    eq=typeof v==='string'&&v!==''&&(cr.pattern?glob(cr.pattern,v):fold(v)===cr.value);
    return cr.op==='='?eq:!eq;
  }
  // Un nombre n'est jamais comparé à un texte ; un texte d'aspect numérique face à un nombre est refusé (C02).
  function guardNumericText(cells,problem,name){
    var bad=cells.values.map(function(v,i){return numericText(v)?i:-1;}).filter(function(i){return i>=0;});
    if(bad.length)throw problem('TYPE',name+' : texte d’aspect numérique dans la plage (position '+bad.map(function(i){return i+1;}).join(', ')+'), aucune conversion implicite.');
  }
  function roundDecimal(value,n){
    var parts=String(Math.abs(value)).toLowerCase().split('e'),digits=parts[0].split('.'),coefficient=BigInt(digits.join(''));
    var power=Number(parts[1]||0)-(digits[1]||'').length+n,q;
    if(power>=0)q=coefficient*10n**BigInt(power);
    else{var divisor=10n**BigInt(-power);q=coefficient/divisor;if(coefficient%divisor*2n>=divisor)q++;}
    return (value<0?-1:1)*Number(String(q)+'e'+String(-n));
  }
  function run(node,evaluate,argument,number,problem,options){
    var name=node.name,args=node.args;
    function arity(min,max){if(args.length<min||args.length>max)throw problem('TYPE',name+' : nombre de paramètres invalide.');}
    function checked(v){if(typeof v==='number'&&!Number.isFinite(v))throw problem('DOMAIN','Résultat non fini.');return v;}
    if(names.indexOf(name)<0)throw problem('NAME','Fonction prévue ou inconnue, non disponible : '+name+'.');
    if(name==='SI'){arity(3,3);var condition=evaluate(args[0]);if(typeof condition!=='boolean'&&typeof condition!=='number')throw problem('TYPE','SI attend un booléen ou un nombre.');return evaluate(args[condition?1:2]);}
    if(name==='SIERREUR'){arity(2,2);try{return evaluate(args[0]);}catch(e){if(!e||!e.formulaPreviewError)throw e;return evaluate(args[1]);}}
    if(name==='PERF_SOURCE'||name==='PERF_YTD'){arity(name==='PERF_YTD'?0:1,name==='PERF_YTD'?0:1);var period=name==='PERF_YTD'?'YTD':evaluate(args[0]);if(!options||typeof options.source!=='function')throw problem('SOURCE',name+' nécessite une source explicitement associée.');return checked(options.source(period));}
    if(name==='ABS'){arity(1,1);return Math.abs(number(evaluate(args[0])));}
    if(name==='ARRONDI'){arity(2,2);var v=number(evaluate(args[0])),n=number(evaluate(args[1]));if(!Number.isInteger(n)||Math.abs(n)>308)throw problem('DOMAIN','ARRONDI : décimales entières de -308 à 308 attendues.');return checked(roundDecimal(v,n));}
    // RENDEMENT_LOG(fin;début) = ln(fin/début) ; cahier : valeurs strictement positives, jamais un rendement simple.
    if(name==='RENDEMENT_LOG'){arity(2,2);var last=number(evaluate(args[0])),first=number(evaluate(args[1]));
      if(!(last>0)||!(first>0))throw problem('DOMAIN','RENDEMENT_LOG : fin et début strictement positifs attendus.');
      var relative=(last-first)/first,ratio=last/first;
      return checked(Math.abs(relative)<.5?Math.log1p(relative):ratio>0&&Number.isFinite(ratio)?Math.log(ratio):Math.log(last)-Math.log(first));}
    // VARIATION(fin;début) = fin − début ; cahier : variation absolue, même unité, jamais une performance relative.
    if(name==='VARIATION'){arity(2,2);var to=number(evaluate(args[0])),from=number(evaluate(args[1]));return checked(to-from);}
    // P6-11 — fonctions mathématiques (SPEC n° 27 à 30) : domaine invalide ou résultat non fini → #NOMBRE!, −0 rendu 0.
    if(name==='RACINE'){arity(1,1);var radicand=number(evaluate(args[0]));if(radicand<0)throw problem('DOMAIN','RACINE : nombre positif ou nul attendu.');return Math.sqrt(radicand)+0;}
    if(name==='LN'){arity(1,1);var logArg=number(evaluate(args[0]));if(!(logArg>0))throw problem('DOMAIN','LN : nombre strictement positif attendu.');return checked(Math.log(logArg))+0;}
    if(name==='EXP'){arity(1,1);return checked(Math.exp(number(evaluate(args[0]))));}
    if(name==='PUISSANCE'){arity(2,2);var base=number(evaluate(args[0])),exponent=number(evaluate(args[1]));
      if(base===0&&exponent===0)throw problem('DOMAIN','PUISSANCE : 0^0 n’est pas défini.');
      if(base<0&&!Number.isInteger(exponent))throw problem('DOMAIN','PUISSANCE : base négative et exposant non entier.');
      return checked(Math.pow(base,exponent))+0;}
    // P6-11 — plages, critères et recherches EXACTES (SPEC n° 31 à 35). Nombre et texte ne se comparent jamais ;
    // texte sans casse (P1), nombres égaux à 4 ulp près (P2) ; aucun mode approché ; première occurrence.
    function area(node,label,capture){var a=argument(node,capture===true);if(!a||!a.range)throw problem('TYPE',name+' : '+label+' doit être une plage A1 (ex. A1:A10).');return a;}
    function vector(a,label){if(a.rows!==1&&a.cols!==1)throw problem('TYPE',name+' : '+label+' doit tenir sur une seule ligne ou une seule colonne.');return a;}
    function key(node){var k=evaluate(node);if(empty(k))throw problem('EMPTY',name+' : clé vide.');if(typeof k!=='number'&&typeof k!=='string')throw problem('TYPE',name+' : clé nombre ou texte attendue.');return k;}
    // P4 : une erreur lue AVANT la correspondance retenue est propagée (elle aurait pu correspondre) ; celles qui suivent
    // une correspondance définitive sont sans effet. P2 : une valeur exacte qui suit une première valeur seulement proche
    // rend le choix ambigu → #VALEUR!, sauf si same(i,j) établit que le résultat est identique.
    function find(k,a,same){
      if(typeof k==='number')guardNumericText(a,problem,name);
      else if(numericText(k)&&a.values.some(function(v){return typeof v==='number';}))throw problem('TYPE',name+' : clé texte d’aspect numérique face à des nombres, aucune conversion implicite.');
      var text=typeof k==='string'?fold(k):null,first=-1;
      for(var i=0;i<a.values.length;i++){var v=a.values[i],bad=failure(v);
        if(bad)throw bad;
        if(text!==null){if(typeof v==='string'&&fold(v)===text)return i;continue;}
        if(typeof v!=='number')continue;
        if(v===k){if(first<0||same&&same(first,i))return first<0?i:first;
          throw problem('TYPE',name+' : correspondance ambiguë, valeur exacte en position '+(i+1)+' après une valeur égale à 4 ulp près en position '+(first+1)+'.');}
        if(first<0&&near(v,k))first=i;
      }
      return first;
    }
    function picked(v){var bad=failure(v);if(bad)throw bad;if(empty(v))throw problem('EMPTY',name+' : cellule renvoyée vide.');return v;}
    function position(node,size,label){var p=number(evaluate(node));if(!Number.isInteger(p))throw problem('TYPE',name+' : '+label+' entier attendu.');
      if(p<1||p>size)throw problem('REFERENCE',name+' : '+label+' '+p+' hors de la plage (1 à '+size+').');return p;}
    if(name==='NB.SI'||name==='SOMME.SI'){arity(2,name==='NB.SI'?2:3);var tested=area(args[0],'la plage'),cr=criterion(evaluate(args[1]),problem,name);
      var summed=args.length===3?area(args[2],'la plage à additionner',true):tested;
      if(summed.rows!==tested.rows||summed.cols!==tested.cols)throw problem('TYPE','SOMME.SI : plages de mêmes dimensions attendues.');
      if(cr.number)guardNumericText(tested,problem,name);
      var hits=[];tested.values.forEach(function(v,i){if(matches(cr,v))hits.push(i);});
      if(name==='NB.SI')return hits.length;
      var terms=[];hits.forEach(function(i){var v=summed.values[i],bad=failure(v);if(bad)throw bad;if(typeof v==='number')terms.push(v);
        else if(numericText(v))throw problem('TYPE','SOMME.SI : texte d’aspect numérique à additionner (position '+(i+1)+'), aucune conversion implicite.');});
      return checked(sumDyadics(terms.map(dyadic),1n))+0;}
    if(name==='RECHERCHEX'){arity(3,4);var wanted=key(args[0]),look=vector(area(args[1],'la plage de recherche',true),'la plage de recherche'),back=area(args[2],'la plage de retour',true);
      if(back.rows!==look.rows||back.cols!==look.cols)throw problem('TYPE','RECHERCHEX : plages de recherche et de retour de mêmes dimensions attendues.');
      var hit=find(wanted,look,function(i,j){var x=back.values[i],y=back.values[j];return !failure(x)&&!failure(y)&&x===y;});if(hit>=0)return picked(back.values[hit]);
      if(args.length===4)return evaluate(args[3]);
      throw problem('NA','RECHERCHEX : valeur introuvable.');}
    if(name==='EQUIV'){arity(2,3);var sought=key(args[0]),list=vector(area(args[1],'la plage',true),'la plage');
      if(args.length===3&&number(evaluate(args[2]))!==0)throw problem('TYPE','EQUIV : seul le mode 0 (correspondance exacte) est disponible en V1.');
      var at=find(sought,list);if(at<0)throw problem('NA','EQUIV : valeur introuvable.');return at+1;}
    if(name==='INDEX'){arity(2,3);var grid=area(args[0],'la plage',true);
      // Une seule position : rang dans une colonne ou (P6, 02B) dans une ligne ; refusée pour une plage 2D (ambiguë).
      if(args.length===2&&grid.cols!==1&&grid.rows!==1)throw problem('TYPE','INDEX : précisez la ligne et la colonne pour une plage de plusieurs lignes et colonnes.');
      var single=args.length===2&&grid.cols!==1;
      var line=single?1:position(args[1],grid.rows,'ligne'),column=args.length===3?position(args[2],grid.cols,'colonne'):single?position(args[1],grid.cols,'colonne'):1;
      return picked(grid.values[(line-1)*grid.cols+column-1]);}
    if(name==='PERF'){arity(2,2);var end=number(evaluate(args[0])),start=number(evaluate(args[1]));if(start<=0||end<0)throw problem('DOMAIN','PERF : début strictement positif et fin non négative attendus.');return checked((end-start)/start);}
    // Métadonnées locales facultatives, jamais de conversion : le format % historique en points n'est pas un rendement fractionnaire.
    var levelCurrency=null,weightedKind=null;
    function units(node,returns){
      if(!options||typeof options.format!=='function')return;
      function check(row,col){
        var f=options.format({row:row,col:col,address:DM.formulaPreview.address(row,col)});if(!f)return;
        if(returns==='factor'){if(['percent','currency','bps','date'].indexOf(f.kind)>=0)throw problem('TYPE',name+' : facteur numérique sans unité attendu.');return;}
        if(returns==='values'){
          if(f.kind==='date'||f.kind==='percent'&&f.percentBasis!=='fraction')throw problem('TYPE',name+' : unité ambiguë, conversion explicite requise.');
          if(['currency','percent','bps'].indexOf(f.kind)>=0){var kind=f.kind+(f.kind==='currency'?':'+(f.currency||''): '');
            if(weightedKind!==null&&weightedKind!==kind)throw problem('TYPE',name+' : unités différentes, aucune conversion implicite.');weightedKind=kind;}return;
        }
        if(returns&&f.kind==='percent'&&f.percentBasis!=='fraction')throw problem('TYPE',name+' : pourcentages en points ; conversion explicite en fractions requise, aucune division par 100 automatique.');
        if(returns&&['currency','bps','date'].indexOf(f.kind)>=0||!returns&&['percent','bps','date'].indexOf(f.kind)>=0)throw problem('TYPE',name+' : unité incompatible avec '+(returns?'des rendements en fractions.':'des niveaux.'));
        if(!returns&&f.kind==='currency'&&f.currency){if(levelCurrency!==null&&levelCurrency!==f.currency)throw problem('TYPE',name+' : devises différentes, aucune conversion implicite.');levelCurrency=f.currency;}
      }
      if(node.kind==='group')return units(node.value,returns);
      if(node.kind==='ref')check(node.row,node.col);
      else if(node.kind==='range')for(var r=Math.min(node.first.row,node.last.row);r<=Math.max(node.first.row,node.last.row);r++)for(var c=Math.min(node.first.col,node.last.col);c<=Math.max(node.first.col,node.last.col);c++)check(r,c);
    }
    function series(node,returns){
      var a=vector(area(node,'la série'),'la série');
      var xs=a.values.map(function(v){if(empty(v))throw problem('EMPTY',name+' : observation manquante, aucune suppression silencieuse.');return number(v);});
      units(node,returns);return xs;
    }
    if(name==='SHARPE'){
      arity(3,3);var rs=series(args[0],true),rf=number(evaluate(args[1])),freq=number(evaluate(args[2]));
      units(args[1],true);units(args[2],'factor');
      if(rf< -1||!(freq>0))throw problem('DOMAIN','SHARPE : taux annuel effectif ≥ −1 et facteur annuel explicite strictement positif attendus.');
      if(rs.length<2)throw problem('DIVISION','SHARPE : au moins deux observations valides.');
      var s=exactSeries(rs);if(s.ss===0n)throw problem('DIVISION','SHARPE : écart-type nul.');
      var logRisk=rf===-1?-Infinity:Math.log1p(rf),q=logRisk/freq;
      var periodic=checked(rf===-1?-1:Math.expm1(q)),risk=dyadic(periodic),f=dyadic(freq);risk.d=1n;
      // Sous-normal : conserver log(1+rf)/F sous forme rationnelle ; expm1(q)/q = 1 à bien mieux qu'un ulp.
      // Une mise à zéro intermédiaire pourrait devenir visible après division par une volatilité minuscule.
      if(rf!==-1&&Math.abs(q)<Math.pow(2,-1022)){risk=dyadic(logRisk);risk.e-=f.e;risk.d=f.m;}
      var ex=Math.min(s.e,risk.e),excess=(s.sum*risk.d<<BigInt(s.e-ex))-s.n*(risk.m<<BigInt(risk.e-ex));
      return checked((excess<0n?-1:1)*rootRatio(excess*excess*(s.n-1n)*f.m,s.n*s.ss*risk.d*risk.d,2*(ex-s.e)+f.e))+0;
    }
    if(name==='CORRELATION'||name==='COVARIANCE'||name==='BETA'){
      arity(2,4);if(args.length===3)throw problem('TYPE',name+' : 2 arguments (par position) ou 4 arguments (valeurs ; valeurs ; dates ; dates).');
      var notice=function(text){if(options&&typeof options.notice==='function')options.notice(text);};
      var xs,ys;
      if(args.length===2){
        xs=series(args[0],true);ys=series(args[1],true);
        // D2 : forme historique inchangée, appariement par position ; avertissement non bloquant.
        notice('Appariement par position : correspondance des dates non vérifiée.');
        if(xs.length!==ys.length)throw problem('TYPE',name+' : mêmes longueurs requises, alignement par position ; dates non vérifiables.');
      }else{
        // D1/D3/D5 (A-ALIGN) : chaque valeur porte sa date ; intersection EXACTE, sans interpolation ni décalage.
        // Date = texte ISO strict AAAA-MM-JJ de jour existant (représentation des cellules Date de Trame) ; tout le reste est refusé.
        var dates=function(node,count,label){
          var a=vector(area(node,label,true),label),seen=Object.create(null);
          if(a.values.length!==count)throw problem('TYPE',name+' : '+label+' de même taille que ses valeurs attendues ('+count+').');
          return a.values.map(function(v,i){var bad=failure(v);if(bad)throw bad;
            if(empty(v))throw problem('EMPTY',name+' : '+label+' — date manquante (position '+(i+1)+').');
            var m=typeof v==='string'&&/^(\d{4})-(\d{2})-(\d{2})$/.exec(v),d=m&&new Date(Date.UTC(+m[1],+m[2]-1,+m[3]));
            if(!m||+m[1]<1||d.getUTCFullYear()!==+m[1]||d.getUTCMonth()!==+m[2]-1||d.getUTCDate()!==+m[3])
              throw problem('TYPE',name+' : '+label+' — date invalide ou ambiguë (position '+(i+1)+'), AAAA-MM-JJ attendu, aucune conversion.');
            if(seen[v])throw problem('TYPE',name+' : '+label+' — date dupliquée '+v+', appariement ambigu.');seen[v]=true;return v;});
        };
        // Clôture P7-14 : dates contrôlées D'ABORD (invalides et doublons refusés même hors intersection), puis valeurs
        // contrôlées sur les seules dates communes ; un vide hors intersection est ignoré, un vide commun → #DONNEE!.
        // Les erreurs amont restent propagées quelle que soit la ligne (lecture de plage sans capture, contrat inchangé).
        var va=vector(area(args[0],'la série'),'la série').values,vb=vector(area(args[1],'la série'),'la série').values;
        var da=dates(args[2],va.length,'dates de la 1re série'),db=dates(args[3],vb.length,'dates de la 2e série'),at=Object.create(null),px=[],py=[];
        da.forEach(function(d,i){at[d]=i;});
        db.forEach(function(d,j){if(at[d]===undefined)return;var x=va[at[d]],y=vb[j];
          if(empty(x)||empty(y))throw problem('EMPTY',name+' : observation manquante à la date commune '+d+', aucune suppression silencieuse.');
          px.push(number(x));py.push(number(y));});
        units(args[0],true);units(args[1],true);
        xs=px;ys=py;
        if(xs.length<2)throw problem('DIVISION',name+' : '+xs.length+' date(s) commune(s) ; au moins deux observations communes requises.');
        if(xs.length<30)notice('Échantillon faible : '+xs.length+' observations communes');
      }
      if(xs.length<2)throw problem('DIVISION',name+' : au moins deux paires valides.');
      var a=exactSeries(xs),b=exactSeries(ys),cross=crossMoment(a,b);
      if(name==='COVARIANCE')return checked(rational(cross,a.n*(a.n-1n),a.e+b.e))+0;
      if(b.ss===0n||name==='CORRELATION'&&a.ss===0n)throw problem('DIVISION',name+' : variance nulle.');
      if(name==='BETA')return checked(rational(cross,b.ss,a.e-b.e))+0;
      // Cauchy-Schwarz sur entiers exacts garantit |rho| ≤ 1 ; aucun écrêtage arbitraire.
      return checked((cross<0n?-1:1)*rootRatio(cross*cross,a.ss*b.ss,0))+0;
    }
    if(name==='MOYENNE_PONDEREE'){
      arity(2,2);var vals=series(args[0],'values'),weights=series(args[1],true);
      if(vals.length!==weights.length)throw problem('TYPE','MOYENNE_PONDEREE : une valeur pour chaque poids.');
      if(weights.some(function(w){return w<0;}))throw problem('DOMAIN','MOYENNE_PONDEREE : poids négatifs refusés.');
      var valuesExact=exactSeries(vals),weightsExact=exactSeries(weights),total=rational(weightsExact.sum,1n,weightsExact.e);
      // Tolérance sur la somme correctement arrondie : 8 epsilon = 1,7763568394002505e−15 ; jamais de normalisation.
      if(!Number.isFinite(total)||Math.abs(total-1)>8*Number.EPSILON)throw problem('DOMAIN','MOYENNE_PONDEREE : somme des poids différente de 1, aucune normalisation automatique.');
      var weighted=valuesExact.v.reduce(function(s,v,i){return s+v*weightsExact.v[i];},0n);
      return checked(rational(weighted,1n,valuesExact.e+weightsExact.e))+0;
    }
    if(name==='PERF_ANNUALISEE'){
      arity(3,3);var fin=number(evaluate(args[0])),debut=number(evaluate(args[1])),days=number(evaluate(args[2]));
      if(fin<0||!(debut>0)||!(days>0))throw problem('DOMAIN','PERF_ANNUALISEE : fin non négative, début et jours calendaires strictement positifs.');
      units(args[0],false);units(args[1],false);
      if(fin===0)return -1;if(fin===debut)return 0;
      var relative=(fin-debut)/debut,ratio=fin/debut;
      var logReturn=Math.abs(relative)<.5?Math.log1p(relative):ratio>0&&Number.isFinite(ratio)?Math.log(ratio):Math.log(fin)-Math.log(debut);
      return checked(Math.expm1(logReturn*(365/days)))+0;
    }
    if(name==='VOLATILITE'){
      arity(2,2);var returns=series(args[0],true),factor=number(evaluate(args[1]));
      if(!(factor>0))throw problem('DOMAIN','VOLATILITE : facteur annuel explicite, fini et strictement positif attendu ; aucune fréquence déduite.');
      if(returns.length<2)throw problem('DIVISION','VOLATILITE : au moins deux observations valides, échantillon n−1.');
      return checked(sampleDeviation(returns,Math.sqrt(factor)))+0;
    }
    if(name==='MAX_DRAWDOWN'){
      arity(1,1);var levels=series(args[0],false),peak=levels[0],drawdown=0;
      if(!(peak>0))throw problem('DOMAIN','MAX_DRAWDOWN : premier niveau strictement positif attendu.');
      levels.forEach(function(v){if(v<0)throw problem('DOMAIN','MAX_DRAWDOWN : niveau négatif refusé.');peak=Math.max(peak,v);drawdown=Math.min(drawdown,(v-peak)/peak);});
      return checked(drawdown)+0;
    }
    if(name==='PERF_CUMULEE'){
      arity(1,1);var periodic=series(args[0],true);
      if(periodic.some(function(v){return v< -1;}))throw problem('DOMAIN','PERF_CUMULEE : rendement inférieur à −100 % refusé.');
      if(periodic.some(function(v){return v===-1;}))return -1;
      if(periodic.length===1)return periodic[0]+0;
      // Produit géométrique en domaine logarithmique ; log1p/expm1 préservent les très petits rendements.
      return checked(Math.expm1(kahan(periodic.map(function(v){return Math.log1p(v);}))))+0;
    }
    arity(1,128);   // MEDIANE et ECARTYPE.STANDARD : plusieurs nombres ou plages (P6, batch 02B), règles § 9.1
    var values=args.map(argument),numbers=[];
    if(name==='SOMMEPROD'){
      var first=values[0];if(!first||!first.range||values.some(function(a){return !a||!a.range||a.rows!==first.rows||a.cols!==first.cols;}))throw problem('TYPE','SOMMEPROD attend des plages de mêmes dimensions.');
      var products=first.values.map(function(_,i){return values.reduce(function(product,a){
        var v=a.values[i];if(v===null||v==='')throw problem('EMPTY','Cellule vide dans SOMMEPROD.');
        var d=dyadic(number(v));return {m:product.m*d.m,e:product.e+d.e};
      },{m:1n,e:0});});
      return checked(sumDyadics(products,1n));
    }
    values.forEach(function(value){
      var range=value&&value.range;
      (range?value.values:[value]).forEach(function(v){
        if(name==='NB'){if(typeof v==='number'&&Number.isFinite(v))numbers.push(v);return;}
        if(range&&(v===null||v===''||typeof v==='boolean'||typeof v==='string'&&!/^[+-]?(?:\d[\d.,]*|[.,]\d+)(?:[eE][+-]?\d+)?%?$/.test(v.trim().replace(/[\s\u00a0\u202f]/g,''))))return;
        numbers.push(number(v));
      });
    });
    if(name==='NB')return numbers.length;
    // SPEC n° 26 : écart-type d'échantillon (n−1, cahier § 7.3) ; n < 2 → #DIV/0!.
    if(name==='ECARTYPE.STANDARD'){if(numbers.length<2)throw problem('DIVISION','ECARTYPE.STANDARD : au moins deux valeurs numériques (n−1).');return checked(sampleDeviation(numbers));}
    if(!numbers.length&&name!=='SOMME')throw problem(name==='MOYENNE'?'DIVISION':'EMPTY','Aucune valeur numérique dans '+name+'.');
    if(name==='MIN')return Math.min.apply(null,numbers);
    if(name==='MAX')return Math.max.apply(null,numbers);
    // SPEC n° 25 : effectif impair → valeur centrale ; pair → moyenne des deux centrales (sans débordement).
    if(name==='MEDIANE'){var sorted=numbers.slice().sort(function(a,b){return a-b;}),half=sorted.length>>1;
      if(sorted.length%2)return sorted[half]+0;
      var low=sorted[half-1],high=sorted[half],pair=low+high;return (Number.isFinite(pair)?pair/2:low/2+high/2)+0;}
    return checked(sumDyadics(numbers.map(dyadic),name==='MOYENNE'?BigInt(numbers.length):1n));
  }
  // P11-03 : courte description de chaque fonction du catalogue (autocomplétion) ; métadonnée seulement, aucune autre liste.
  var descriptions={'PERF':'Performance simple entre deux niveaux : (fin − début) / début.','SOMME':'Additionne les nombres et les plages indiqués.','MOYENNE':'Moyenne arithmétique des nombres et des plages indiqués.','MIN':'Plus petite valeur des nombres et des plages indiqués.','MAX':'Plus grande valeur des nombres et des plages indiqués.','NB':'Compte les cellules contenant un nombre.','SI':'Renvoie une valeur si la condition est vraie, une autre sinon.','SIERREUR':'Renvoie l’expression, ou la valeur de repli en cas d’erreur.','ARRONDI':'Arrondit un nombre au nombre de décimales indiqué.','ABS':'Valeur absolue d’un nombre.','SOMMEPROD':'Somme des produits terme à terme de plages de même taille.','PERF_SOURCE':'Performance sur une période (ex. « 1M ») de la source associée dans Données.','RENDEMENT_LOG':'Rendement logarithmique entre deux niveaux : ln(fin / début).','VARIATION':'Écart entre deux valeurs : fin − début.','PERF_YTD':'Performance depuis le 31/12 précédent de la source associée.','PERF_ANNUALISEE':'Performance annualisée entre deux niveaux sur un nombre de jours (ACT/365).','VOLATILITE':'Volatilité annualisée d’une série de rendements.','MAX_DRAWDOWN':'Plus forte baisse depuis un sommet d’une série de niveaux.','PERF_CUMULEE':'Performance cumulée d’une série de rendements (composition géométrique).','SHARPE':'Ratio de Sharpe d’une série de rendements.','CORRELATION':'Coefficient de corrélation de Pearson entre deux séries de rendements.','COVARIANCE':'Covariance d’échantillon entre deux séries de rendements.','BETA':'Bêta d’un actif par rapport à un benchmark.','MOYENNE_PONDEREE':'Moyenne des valeurs pondérée par les poids indiqués.','MEDIANE':'Valeur médiane des nombres et des plages indiqués.','ECARTYPE.STANDARD':'Écart type d’échantillon des nombres et des plages indiqués.','RACINE':'Racine carrée d’un nombre.','PUISSANCE':'Élève un nombre à la puissance indiquée.','LN':'Logarithme népérien d’un nombre.','EXP':'Exponentielle d’un nombre.','NB.SI':'Compte les cellules d’une plage qui respectent un critère.','SOMME.SI':'Additionne les cellules qui respectent un critère.','RECHERCHEX':'Cherche une clé dans une plage et renvoie la valeur correspondante.','INDEX':'Renvoie la valeur d’une plage à la ligne et à la colonne indiquées.','EQUIV':'Renvoie la position d’une clé dans une plage.'};
  DM.formulaFunctions={names:names,run:run,descriptions:descriptions};
})(window.DeckMaker=window.DeckMaker||{});
