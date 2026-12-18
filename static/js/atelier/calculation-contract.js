/* Contrat de transport symétrique à trame/calculations.py ; aucune évaluation serveur. */
(function(DM){'use strict';
  var CONTRACT='trame-calc-1', ERRORS=['#NOM?','#DIV/0!','#REF!','#VALEUR!','#NOMBRE!','#CYCLE!','#DONNEE!','#N/A','#DATE!','#SOURCE!'];
  function enabled(){return (window.TRAME_CALCULATION_CAPABILITIES||{}).contract===CONTRACT;}
  function object(v){return !!v&&typeof v==='object'&&!Array.isArray(v);}
  function keys(v,k){return object(v)&&Object.keys(v).sort().join('|')===k.split(' ').sort().join('|');}
  function finite(v){return typeof v==='number'&&Number.isFinite(v);}
  function canon(v){return Array.isArray(v)?'['+v.map(canon).join(',')+']':object(v)?'{'+Object.keys(v).sort().map(function(k){return JSON.stringify(k)+':'+canon(v[k]);}).join(',')+'}':JSON.stringify(v===undefined?null:v);}
  /* P10.5-13 : miroir de trame/calculations.py human_confirmation (copie exacte de ce qui a été accepté ; toute différence = périmée) */
  function humanConfirmation(p,n,bad){var c=p.confirmation,er=object(n.dateRule)?Object.assign({},n.dateRule):null;if(er)delete er.reference;
    if(!keys(c,'kind seriesId startRule endRule anchor start end')||c.kind!=='human-stale-observations'){bad('confirmation invalide.');return false;}
    if(c.seriesId!==n.seriesId||canon(c.startRule)!==canon(p.startRule)||canon(c.endRule)!==canon(er)||c.anchor!==p.anchor||canon(c.start)!==canon(p.start)||canon(c.end)!==canon(p.end)){bad('confirmation perimee : observations, serie ou regles modifiees.');return false;}
    return true;}
  function day(v){return typeof v==='string'&&/^(19|20|21)\d{2}-\d{2}-\d{2}$/.test(v)&&Number.isFinite(Date.parse(v))&&new Date(v+'T00:00:00Z').toISOString().slice(0,10)===v;}
  function shifted(value,months){var d=new Date(value+'T00:00:00Z'),y=d.getUTCFullYear(),m=d.getUTCMonth(),n=d.getUTCDate(),last=new Date(Date.UTC(y,m+1,0)).getUTCDate(),target=new Date(Date.UTC(y,m-months,1)),end=new Date(Date.UTC(target.getUTCFullYear(),target.getUTCMonth()+1,0)).getUTCDate();target.setUTCDate(n===last?end:Math.min(n,end));return target.toISOString().slice(0,10);}
  function requested(rule,reporting){
    if(!object(rule))return null;var ref=rule.reference||reporting;
    if(rule.kind==='fixed')return rule.date;if(!day(ref))return null;
    if(rule.kind==='report')return ref;if(rule.kind==='ytd')return String(Number(ref.slice(0,4))-1)+'-12-31';
    if(rule.kind==='offset'&&Number.isInteger(rule.n)&&rule.n>=0&&rule.n<=10000){
      if(rule.unit==='days'){var d=new Date(ref+'T00:00:00Z');d.setUTCDate(d.getUTCDate()-rule.n);return d.toISOString().slice(0,10);}
      if(rule.unit==='months'||rule.unit==='years')return shifted(ref,rule.n*(rule.unit==='years'?12:1));
    }return null;
  }
  function errors(project){
    var out=[],found=false;function bad(s){out.push('Calculs : '+s);}
    function walk(n){
      if(Array.isArray(n)){n.forEach(walk);return;}if(!object(n))return;
      if(Object.prototype.hasOwnProperty.call(n,'percentBasis')){found=true;if(n.percentBasis!=='fraction'||n.kind!=='percent')bad('percentBasis fraction réservé au pourcentage.');}
      if(Object.prototype.hasOwnProperty.call(n,'formula')){
        found=true;var f=n.formula;
        if(!keys(f,'expr dialect state error signature'+(object(f)&&Object.prototype.hasOwnProperty.call(f,'sourceBindingId')?' sourceBindingId':'')))bad('structure formula invalide.');
        else{
          if(typeof f.expr!=='string'||f.expr[0]!=='='||f.expr.length>4096)bad('expression invalide.');
          if(f.dialect!=='trame-fr-1'||['valid','error'].indexOf(f.state)<0)bad('dialecte ou état invalide.');
          if(typeof f.signature!=='string'||!/^v1:[0-9a-f]{8}$/.test(f.signature))bad('signature invalide.');
          if(f.state==='valid'&&f.error!==null||f.state==='error'&&ERRORS.indexOf(f.error)<0)bad('erreur incohérente.');
          if(f.state==='valid'&&!(finite(n.value)||typeof n.value==='string'||typeof n.value==='boolean'))bad('résultat valide attendu.');
          if(f.state==='error'&&n.value!==null)bad('résultat en erreur doit être null.');
        }
        if(n.bindingId!==null||!keys(n,'value bindingId formula'))bad('cellule calculée incompatible avec une liaison directe ou des clés inconnues.');
      }
      if(Object.prototype.hasOwnProperty.call(n,'performance')){
        found=true;var p=n.performance;
        if(object(p)&&p.version==='level-return-2'){
          /* P10-26 : contrat level-return-2 (bornes quelconques, ancre enregistrée) — miroir de trame/calculations.py performance_v2 */
          var pc=Object.assign({},p);delete pc.confirmation;
          if(!keys(pc,'version startRule source maxAgeDays anchor start end'))bad('structure performance invalide.');
          else{
            var confirmed=Object.prototype.hasOwnProperty.call(p,'confirmation')&&humanConfirmation(p,n,bad);
            if(!Number.isInteger(p.maxAgeDays)||p.maxAgeDays<0||p.maxAgeDays>400)bad('seuil invalide.');
            var s2=p.source;
            if(!keys(s2,'kind currency distributions sameSeries'))bad('source invalide.');
            else if(['price_level','total_return_level','nav_level'].indexOf(s2.kind)<0||typeof s2.currency!=='string'||!/^([A-Z]{3}|UNKNOWN)$/.test(s2.currency)||['included','excluded','unknown'].indexOf(s2.distributions)<0||s2.sameSeries!==true)bad('qualification source invalide.');
            if(!day(p.anchor))bad('ancre invalide.');
            else{
              var good2=true;['start','end'].forEach(function(k){var b=p[k];
                if(!keys(b,'requested observed value')||!day(b.requested)||!day(b.observed)||b.observed>b.requested||!finite(b.value)){bad('borne '+k+' invalide.');good2=false;}
                else if(b.requested>p.anchor){bad('borne '+k+' postérieure à l’ancre (donnée future).');good2=false;}
                else if(!confirmed&&Number.isInteger(p.maxAgeDays)&&(Date.parse(b.requested)-Date.parse(b.observed))/86400000>p.maxAgeDays)bad('borne trop ancienne.');});
              if(good2){
                if(p.start.value===0||p.start.observed>=p.end.observed)bad('domaine des bornes invalide.');
                var r0=p.startRule,r1=n.dateRule;
                if(!object(r0)||['offset','ytd','fixed','report'].indexOf(r0.kind)<0||Object.prototype.hasOwnProperty.call(r0,'reference')||!object(r1)||Object.prototype.hasOwnProperty.call(r1,'reference'))bad('règles de bornes invalides.');
                else if(p.start.requested!==requested(r0,p.anchor)||p.end.requested!==requested(r1,p.anchor)||p.start.requested>p.end.requested)bad('bornes incohérentes avec les règles et l’ancre.');
              }
            }
          }
          if(['cell','series'].indexOf(n.role)<0||!n.seriesId||!keys(n.observation,'requested observed')||!object(p.end)||n.observation.requested!==p.end.requested||n.observation.observed!==p.end.observed||!object(n.dateRule))bad('liaison performance incohérente.');
        }
        else if(!keys(p,'version period source maxAgeDays start end'))bad('structure performance invalide.');
        else{
          if(p.version!=='level-return-1'||['1M','3M','6M','YTD','1A'].indexOf(p.period)<0)bad('version ou période invalide.');
          if(!Number.isInteger(p.maxAgeDays)||p.maxAgeDays<0||p.maxAgeDays>400)bad('seuil invalide.');
          var s=p.source;
          if(!keys(s,'kind currency distributions sameSeries'))bad('source invalide.');
          else if(['price_level','total_return_level','nav_level'].indexOf(s.kind)<0||typeof s.currency!=='string'||!/^([A-Z]{3}|UNKNOWN)$/.test(s.currency)||['included','excluded','unknown'].indexOf(s.distributions)<0||s.sameSeries!==true)bad('qualification source invalide.');
          var good=true;['start','end'].forEach(function(k){var b=p[k];
            if(!keys(b,'requested observed value')||!day(b.requested)||!day(b.observed)||b.observed>b.requested||!finite(b.value)){bad('borne '+k+' invalide.');good=false;}
            else if(Number.isInteger(p.maxAgeDays)&&(Date.parse(b.requested)-Date.parse(b.observed))/86400000>p.maxAgeDays)bad('borne trop ancienne.');
          });
          if(good&&(p.start.value<=0||p.end.value<0||p.start.observed>=p.end.observed))bad('domaine des bornes invalide.');
          if(good){var start=p.period==='YTD'?String(Number(p.end.requested.slice(0,4))-1)+'-12-31':shifted(p.end.requested,({'1M':1,'3M':3,'6M':6,'1A':12})[p.period]||0);
            if(p.start.requested!==start||p.end.requested!==requested(n.dateRule,project.reportingDate))bad('période ou règle de fin incohérente avec les bornes.');}
          if(['cell','series'].indexOf(n.role)<0||!n.seriesId||!keys(n.observation,'requested observed')||!object(p.end)||n.observation.requested!==p.end.requested||n.observation.observed!==p.end.observed||!object(n.dateRule))bad('liaison performance incohérente.');
        }
      }
      Object.keys(n).forEach(function(k){walk(n[k]);});
    }
    walk(project);
    function obj(v){return object(v)?v:{};}function array(v){return Array.isArray(v)?v:[];}
    function output(value,fmt,b){var p=b.performance;if(!object(p)||out.length)return;var expected=p.end.value/p.start.value-1;
      if(!finite(value)||!finite(expected)||Math.abs(value-expected)>1e-12*Math.max(1,Math.abs(expected)))bad('valeur de performance incohérente avec les niveaux des deux bornes.');
      if(fmt.kind==='percent'&&fmt.percentBasis!=='fraction')bad('performance : format pourcentage fraction requis.');
    }
    array(project.slides).forEach(function(s){array(obj(s).elements).forEach(function(element){
      var e=obj(element),content=obj(e.content),style=obj(e.style),byId=Object.create(null);
      array(e.bindings).forEach(function(b){if(object(b)&&typeof b.bindingId==='string')byId[b.bindingId]=b;});
      var owners=Object.create(null);
      array(content.rows).forEach(function(row){Object.keys(obj(obj(row).cells)).forEach(function(key){
        var cell=obj(row.cells[key]),f=obj(cell.formula);
        if(!Object.prototype.hasOwnProperty.call(f,'sourceBindingId'))return;
        found=true;var id=f.sourceBindingId,b=typeof id==='string'&&byId[id];
        if(project.formulaSourceContract!=='trame-source-1')bad('capacité source de formule requise.');
        if(e.kind!=='table'||typeof id!=='string'||!id||!b||b.role!=='series'||!b.seriesId||!b.performance)bad('association source de formule invalide.');
        else owners[id]=(owners[id]||0)+1;
        var fmt=obj(obj(obj(style.cellStyles)[row.rowKey])[key]).format;if(!object(fmt))fmt=obj(obj(style.columnStyles)[key]).format;
        if(object(fmt)&&fmt.kind==='percent'&&fmt.percentBasis!=='fraction')bad('source de formule : pourcentage fraction requis.');
      });});
      array(e.bindings).forEach(function(b){if(object(b)&&b.role==='series'&&b.performance&&owners[b.bindingId]!==1)bad('source de formule : propriétaire unique requis.');});
      array(content.rows).forEach(function(row){row=obj(row);Object.keys(obj(row.cells)).forEach(function(key){var cell=obj(row.cells[key]),b=byId[cell.bindingId];if(!b)return;
        var fmt=obj(obj(obj(style.cellStyles)[row.rowKey])[key]).format;if(!object(fmt))fmt=obj(obj(style.columnStyles)[key]).format;
        output(cell.value,obj(fmt),b);
      });});
      array(content.paragraphs).forEach(function(p){array(obj(p).runs).forEach(function(r){var f=obj(obj(r).field),b=byId[f.bindingId];if(b)output(f.value,obj(f.format),b);});});
    });});
    if(project.formulaSourceContract!==undefined&&project.formulaSourceContract!=='trame-source-1')bad('contrat source inconnu.');
    if((found||project.calculationContract!==undefined)&&project.calculationContract!==CONTRACT)bad('marqueur calculationContract requis ou inconnu.');return out;
  }
  DM.calculationContract={version:CONTRACT,enabled:enabled,errors:errors,errorCodes:ERRORS};
})(window.DeckMaker=window.DeckMaker||{});
