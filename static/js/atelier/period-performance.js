/* Rapport de niveaux avec DEUX bornes persistables. Même calculateur pur que les essais, pas un second moteur. */
(function(DM){'use strict';
  function calculate(info,period,end,points,descriptor){
    var md=info&&info.metadata||{},field=String(info&&info.field||'').toLowerCase();
    var source=descriptor?descriptor.source:{kind:field==='nav'||field==='vl'?'nav_level':'price_level',currency:md.currency||'UNKNOWN',distributions:'unknown',sameSeries:true};
    var max=descriptor?descriptor.maxAgeDays:DM.tableData.tolerance(md.observationFrequency);
    if(!Number.isInteger(max)||max<0||max>400)return {error:'Seuil de fraîcheur hors du contrat de variation (0 à 400 jours) : aucune performance enregistrable.'};
    var result=DM.periodReturnPreview.calculate({period:period,reportingDate:end,points:points,
      truncated:Array.isArray(points)&&points.length>=DM.tableData.POINTS_LIMIT,source:source,
      policy:{version:'level-return-1',dateBasis:'requested_end',calendar:'phase5',observation:'at_or_before',initialValue:'positive',finalValue:'nonnegative',maxAgeDays:max}});
    if(!result.ok)return {error:result.error.message};
    var performance={version:'level-return-1',period:period,source:DM.utils.clone(source),maxAgeDays:max,start:DM.utils.clone(result.start),end:DM.utils.clone(result.end)};
    // Le contrat stocke uniquement dates + niveau brut des deux bornes, pas les métriques dérivées du calculateur.
    ['start','end'].forEach(function(k){var b=performance[k];performance[k]={requested:b.requested,observed:b.observed,value:b.value};});
    return Object.assign({},result,{mode:'calculation',value:result.fraction,requested:result.end.requested,observed:result.end.observed,performance:performance});
  }
  /* P10-26 : actualisation d'une liaison de performance. Toute performance est recalculée par DM.dateSelection (ancre = date du jour à Paris, bornes quelconques)
     et réécrite au contrat level-return-2 ; une ancienne liaison level-return-1 (horizon nommé) est convertie sans changer ni son horizon, ni son seuil. */
  var LEGACY_START={'1M':{kind:'offset',n:1,unit:'months'},'3M':{kind:'offset',n:3,unit:'months'},'6M':{kind:'offset',n:6,unit:'months'},'1A':{kind:'offset',n:1,unit:'years'},'YTD':{kind:'ytd'}};
  /** Bornes (règles de contrat) d'une performance, SANS jamais transformer une borne variable en borne fixe.
      level-return-2 : début offset / ytd / fixed / report, fin report / offset / fixed (fixe et variable mélangés : non représentables dans l'interface, refus explicite).
      level-return-1 : horizon nommé calculé depuis la fin ; fin report (ancre Paris) ou fixed (début = recul depuis cette date fixe) ; une fin décalée n'est pas relue (sémantique non équivalente). */
  function bordersOf(p,start,end){
    var v2=p.version==='level-return-2';
    if(end.kind==='fixed'){
      if(!v2){var q=DM.tableData.requestedFrom(start,end.date);if(q.error)return {error:q.error};return {start:{kind:'fixed',date:q.date},end:end};}
      return start.kind==='fixed'?{start:start,end:end}:{error:'Bornes fixe et variable mélangées : non prises en charge.'};
    }
    if(end.kind==='report'||(v2&&end.kind==='offset')){
      if(v2&&start.kind==='fixed')return {error:'Bornes fixe et variable mélangées : non prises en charge.'};
      return {start:start,end:end};
    }
    return {error:'Date de fin non prise en charge pour cette performance.'};
  }
  function resolve(binding,points,reporting,info,diagnostic){
    var p=binding&&binding.performance,DS=DM.dateSelection;
    if(!p||!DS)return {error:'Liaison de performance invalide.'};
    var start=p.version==='level-return-2'?p.startRule:LEGACY_START[p.period];
    if(!start)return {error:'Horizon de performance inconnu.'};
    var end=DM.utils.clone(binding.dateRule||{kind:'report'});delete end.reference;
    var v2=p.version==='level-return-2',rb=bordersOf(p,start,end);
    if(rb.error)return {error:rb.error};
    var spec=DS.fromRules(rb.start,rb.end,true,p.maxAgeDays),md=info&&info.metadata||{};
    var ev=DS.evaluate(spec,points,{frequency:md.observationFrequency,source:DM.utils.clone(p.source),reporting:reporting});
    if(diagnostic) diagnostic.evaluation=ev; // trace de lecture seule pour le contrôle
    if(ev.value===null)return {error:ev.errors[0]||'Performance indisponible.'};
    return {mode:'calculation',value:ev.value,fraction:ev.value,requested:ev.observation.requested,observed:ev.observation.observed,start:ev.first,end:ev.last,performance:ev.performance};
  }
  /** Spec d'interface (DM.dateSelection) d'une liaison de performance existante, ou null si elle n'est pas représentable (jamais réinterprétée). */
  function specOf(binding){
    var p=binding&&binding.performance,DS=DM.dateSelection;
    if(!p||!DS)return null;
    var start=p.version==='level-return-2'?p.startRule:LEGACY_START[p.period],end=DM.utils.clone(binding.dateRule||{kind:'report'});delete end.reference;
    if(!start)return null;
    var rb=bordersOf(p,start,end);
    if(rb.error)return null;
    return DS.fromRules(rb.start,rb.end,true,p.maxAgeDays);
  }
  /** P10.5-06 : règle de début canonique d'un horizon nommé (copie ; null si inconnu) — lue par formula-source.js. */
  function startRuleOf(period){return Object.prototype.hasOwnProperty.call(LEGACY_START,period)?DM.utils.clone(LEGACY_START[period]):null;}
  DM.periodPerformance={calculate:calculate,resolve:resolve,specOf:specOf,startRuleOf:startRuleOf};
})(window.DeckMaker=window.DeckMaker||{});
