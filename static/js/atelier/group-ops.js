/* T05.21 : groupes plats ; calculs physiques pour garder un centre commun sur tout format de slide. */
(function (DM) {
  'use strict';
  var U = DM.utils;
  function fail(message) { return {ok: false, message: message}; }
  function bounds(elements, size) {
    var boxes = elements.map(function (e) {
      var l = e.layout, a = (l.rotation || 0) * Math.PI / 180, w = l.width * size.widthPt, h = l.height * size.heightPt;
      var dx = (Math.abs(w * Math.cos(a)) + Math.abs(h * Math.sin(a))) / 2, dy = (Math.abs(w * Math.sin(a)) + Math.abs(h * Math.cos(a))) / 2;
      var cx = (l.x + l.width / 2) * size.widthPt, cy = (l.y + l.height / 2) * size.heightPt;
      return {x: cx - dx, y: cy - dy, r: cx + dx, b: cy + dy};
    });
    var x = Math.min.apply(null, boxes.map(function (b) { return b.x; })), y = Math.min.apply(null, boxes.map(function (b) { return b.y; }));
    return {x: x, y: y, width: Math.max.apply(null, boxes.map(function (b) { return b.r; })) - x, height: Math.max.apply(null, boxes.map(function (b) { return b.b; })) - y};
  }
  function check(elements, size) {
    if (elements.some(function (e) { return e.locked; })) return fail('Le groupe contient un objet verrouillé. Déverrouillez le groupe avant cette action.');
    if (elements.some(function (e) { var l=e.layout, minimum=U.shapes.isConnector(e)?0:.02; return l.width < minimum || l.height < minimum || !U.layoutInWorkspace(l); })) return fail('Transformation refusée : un cadre sortirait de la slide ou serait trop petit.');
    var b = bounds(elements, size);
    var span = DM.contracts.LIMITS.layoutSpan;   // P12-17 : un groupe peut dépasser de la slide ; seul l'espace de travail borne
    if (b.x < -span*size.widthPt-1e-5 || b.y < -span*size.heightPt-1e-5 || b.x+b.width > span*size.widthPt+1e-5 || b.y+b.height > span*size.heightPt+1e-5) return fail('Transformation refusée : le groupe sortirait de l’espace de travail.');
    for (var i=0; i<elements.length; i++) if (elements[i].kind === 'table') {
      if (DM.workspace.tableStructure.isFixed(elements[i])) {   // P12-33 : même règle qu'un redimensionnement à la poignée
        if (!DM.workspace.tableStructure.frameFeasible(elements[i], size.heightPt).ok) return fail('Réduction refusée : le tableau risquerait d’être coupé.');
        continue;
      }
      var e=elements[i], needed=DM.workspace.tableStructure.neededHeightPt(e);
      if (needed > e.layout.height * size.heightPt + .01) return fail('Réduction refusée : le tableau risquerait d’être coupé.');
    }
    return {ok:true, elements:elements};
  }
  function rotate(elements, angle, size) {
    var b=bounds(elements,size), cx=b.x+b.width/2, cy=b.y+b.height/2, a=angle*Math.PI/180;
    function point(p){var x=p[0]-cx,y=p[1]-cy;return[cx+x*Math.cos(a)-y*Math.sin(a),cy+x*Math.sin(a)+y*Math.cos(a)];}
    var out=elements.map(function(e){var c=U.clone(e), l=c.layout, x=(l.x+l.width/2)*size.widthPt-cx, y=(l.y+l.height/2)*size.heightPt-cy;
      if(U.shapes.isConnector(e)){var R=DM.workspace.render.connectors;return R.place(c,point(R.endPoint(e,e.content.connector.start)),point(R.endPoint(e,e.content.connector.end)));}
      l.x=(cx+x*Math.cos(a)-y*Math.sin(a))/size.widthPt-l.width/2; l.y=(cy+x*Math.sin(a)+y*Math.cos(a))/size.heightPt-l.height/2;
      l.rotation=((l.rotation+angle+540)%360)-180; return c;});
    return check(out,size);
  }
  function scale(elements,k,ax,ay,size) {
    if (!Number.isFinite(k) || k <= 0) return fail('Proportion invalide.');
    return check(elements.map(function(e){var c=U.clone(e),l=c.layout;
      if(U.shapes.isConnector(e)){var R=DM.workspace.render.connectors,point=function(p){return[ax+(p[0]-ax)*k,ay+(p[1]-ay)*k];};return R.place(c,point(R.endPoint(e,e.content.connector.start)),point(R.endPoint(e,e.content.connector.end)));}
      l.x=(ax+(l.x*size.widthPt-ax)*k)/size.widthPt; l.y=(ay+(l.y*size.heightPt-ay)*k)/size.heightPt; l.width*=k; l.height*=k;
      return DM.workspace.tableStructure.isFixed(e) ? DM.workspace.tableStructure.resizeFrame(e,l) : c;}),size);   // P12-33 : les lignes suivent le cadre
  }
  function frame(cfg) {
    var old=cfg.slide.querySelector('.dm-group-frame'); if(old)old.remove();
    var elements=cfg.elements, size=cfg.size, b=bounds(elements,size), box=document.createElement('div'); box.className='dm-group-frame'; box.setAttribute('aria-label','Groupe d’objets');
    function place(rect) {box.style.left=rect.x/size.widthPt*100+'%';box.style.top=rect.y/size.heightPt*100+'%';box.style.width=rect.width/size.widthPt*100+'%';box.style.height=rect.height/size.heightPt*100+'%';}
    place(b); cfg.slide.appendChild(box);
    if(elements.some(function(e){return e.locked;}))return;
    ['nw','ne','se','sw','rotate'].forEach(function(dir){var h=document.createElement('button');h.type='button';h.className='dm-group-handle dm-group-handle--'+dir;h.setAttribute('data-group-dir',dir);h.setAttribute('aria-label',dir==='rotate'?'Pivoter le groupe':'Redimensionner le groupe '+dir);box.appendChild(h);
      h.onkeydown=function(ev){if(dir==='rotate'&&(ev.key==='ArrowLeft'||ev.key==='ArrowRight')){ev.preventDefault();ev.stopPropagation();var result=cfg.commit(rotate(elements,(ev.key==='ArrowLeft'?-1:1)*(ev.shiftKey?15:1),size));var handle=cfg.slide.querySelector('.dm-group-handle--rotate');if(result&&result.ok&&handle)handle.focus();}};
      h.onpointerdown=function(ev){ev.preventDefault();ev.stopPropagation();var rect=cfg.slide.getBoundingClientRect(),cx=rect.left+(b.x+b.width/2)/size.widthPt*rect.width,cy=rect.top+(b.y+b.height/2)/size.heightPt*rect.height;
        var angle=Math.atan2(ev.clientY-cy,ev.clientX-cx), ax=dir.indexOf('w')!==-1?b.x+b.width:b.x, ay=dir.indexOf('n')!==-1?b.y+b.height:b.y;
        var start={x:(ev.clientX-rect.left)/rect.width*size.widthPt-ax,y:(ev.clientY-rect.top)/rect.height*size.heightPt-ay}, latest=null,error='',moved=false;
        function move(e){if(Math.abs(e.clientX-ev.clientX)+Math.abs(e.clientY-ev.clientY)<3)return;moved=true;var result;
          if(dir==='rotate'){var delta=(Math.atan2(e.clientY-cy,e.clientX-cx)-angle)*180/Math.PI;if(e.shiftKey)delta=Math.round(delta/15)*15;result=rotate(elements,delta,size);}
          else{var x=(e.clientX-rect.left)/rect.width*size.widthPt-ax,y=(e.clientY-rect.top)/rect.height*size.heightPt-ay,k=(x*start.x+y*start.y)/(start.x*start.x+start.y*start.y);result=scale(elements,k,ax,ay,size);}
          error=result.ok?'':result.message;latest=result.ok?result:null;if(result.ok){cfg.preview(result.elements);place(bounds(result.elements,size));}else{cfg.preview(elements);place(b);}}
        function end(e){document.removeEventListener('pointermove',move);document.removeEventListener('pointerup',end);document.removeEventListener('pointercancel',end);document.removeEventListener('keydown',key,true);
          if(e.type!=='pointercancel'&&moved&&latest)cfg.commit(latest);else{cfg.restore();if(error&&e.type!=='pointercancel')cfg.message(error);}}
        function key(e){e.preventDefault();e.stopPropagation();if(e.key==='Escape')end({type:'pointercancel'});}
        document.addEventListener('pointermove',move);document.addEventListener('pointerup',end);document.addEventListener('pointercancel',end);document.addEventListener('keydown',key,true);
      };});
  }
  DM.workspace.groupOps=Object.freeze({bounds:bounds,check:check,rotate:rotate,scale:scale,frame:frame});
})(window.DeckMaker);
