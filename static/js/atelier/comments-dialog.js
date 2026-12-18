/* TASK 33 : collaboration ouverte, identité déclarée, révisions séparées de celles du projet.
   P9-05 : la fenêtre modale devient la sidebar Commentaires (createCommentsPane). */
(function (DM) {
  'use strict';
  /* P9-05 (9 - PHASE 9.md, BUG FEATURES N°7) : sidebar Commentaires, comme PowerPoint — un en-tête (Commentaires,
     « … », Fermer), « Nouveau », des cartes (auteur, « … », crayon, pouce, texte, date, réponses, « Répondre »), une
     barre de défilement. Même moteur que P7-E7 (adapter.load / adapter.change, révisions, Annuler/Rétablir du magasin) :
     création, modification, suppression, réponse, résolution, réaffectation des fils orphelins, provenance PowerPoint.
     Identité : nom déclaré Trame (adapter.author), jamais vérifié. La sidebar n'est jamais ouverte avec Données
     (exclusion gérée par le Workspace). La fermer ne publie rien : un texte en cours reste dans son champ. */
  DM.workspace.createCommentsPane = function (cfg) {
    var data = null, busy = false, editing = null, composing = false, composeTarget = null, allSlides = true, destroyed = false;   // P12-32 : commentaires communs à toute la présentation par défaut ; le filtre « slide active » reste au menu
    var drafts = {};   // saisies en cours (nouveau fil, réponses) conservées pendant les rendus
    function n(tag, text, cls) { var el = document.createElement(tag); if (text) el.textContent = text; if (cls) el.className = cls; return el; }
    function iconButton(icon, label, run, cls) {
      var b = n('button', null, 'dm-ui-btn dm-ui-btn--ghost dm-ui-btn--icon dm-comments__icon' + (cls ? ' ' + cls : ''));
      b.type = 'button'; b.title = label; b.setAttribute('aria-label', label); b.appendChild(cfg.icon(icon)); b.onclick = run; return b;
    }
    var root = n('aside', null, 'dm-workspace-panel dm-comments'); root.hidden = true;
    root.setAttribute('aria-label', 'Commentaires');
    root.addEventListener('keydown', function (e) { e.stopPropagation(); });   // la saisie ne déclenche aucun raccourci du Workspace
    var head = n('div', null, 'dm-comments__head'); root.appendChild(head);
    head.appendChild(n('h2', 'Commentaires', 'dm-comments__title'));
    var more = iconButton('more', 'Autres actions sur les commentaires', function () { cfg.menu(more, headItems(), 'Commentaires'); });
    head.appendChild(more);
    var close = n('button', 'Fermer', 'dm-ui-btn dm-ui-btn--primary dm-ui-btn--sm dm-comments__close'); close.type = 'button';
    close.title = 'Fermer les commentaires (rien n’est publié sans votre clic)'; close.onclick = function () { cfg.onClose(); };
    head.appendChild(close);
    var tools = n('div', null, 'dm-comments__tools'); root.appendChild(tools);
    var nouveau = n('button', null, 'dm-ui-btn dm-ui-btn--sm dm-comments__new'); nouveau.type = 'button';
    nouveau.appendChild(cfg.icon('comment-new')); nouveau.appendChild(n('span', 'Nouveau'));
    nouveau.title = 'Nouveau commentaire sur l’objet sélectionné, sinon sur la slide active';
    nouveau.onclick = function () { if (composing) { var d = list.querySelector('.dm-comments__compose textarea'); if (d) d.focus(); status.textContent = 'Brouillon en cours : sa cible est conservée. Annulez-le pour en commencer un autre.'; return; }   /* P12-32 C3 */ composing = true; composeTarget = JSON.parse(JSON.stringify(cfg.target()));   /* P12-32 C1 : cible figée à l'ouverture */ editing = null; render(); var t = list.querySelector('.dm-comments__compose textarea'); if (t) t.focus(); };
    tools.appendChild(nouveau);
    var list = n('div', null, 'dm-comments__list'); root.appendChild(list);
    var status = n('p', null, 'dm-comments__status'); status.setAttribute('role', 'status'); root.appendChild(status);

    function author() { return (cfg.adapter.author() || '').trim(); }
    function headItems() {
      return [
        { label: 'Annuler la dernière modification de commentaire', icon: 'undo', disabled: busy || !data || !data.canUndo, reason: 'Aucune modification de commentaire à annuler.', run: function () { mutate({ action: 'undo' }); } },
        { label: 'Rétablir la modification de commentaire', icon: 'redo', disabled: busy || !data || !data.canRedo, reason: 'Aucune modification de commentaire à rétablir.', run: function () { mutate({ action: 'redo' }); } },
        'sep',
        { label: 'Commentaires de la slide active', icon: 'slide', checked: !allSlides, run: function () { allSlides = false; render(); } },
        { label: 'Commentaires de toutes les slides', icon: 'slide', checked: allSlides, run: function () { allSlides = true; render(); } }
      ];
    }
    function initials(name) {
      var p = String(name || '?').trim().split(/\s+/).filter(Boolean);
      return ((p[0] || '?').charAt(0) + (p.length > 1 ? p[p.length - 1].charAt(0) : '')).toUpperCase();
    }
    function when(iso) {
      var d = new Date(iso);
      return isNaN(d) ? '' : d.toLocaleDateString('fr-FR', { day: 'numeric', month: 'long', year: 'numeric' }) + ' à ' + d.toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' });
    }
    function mutate(action, after) {
      if (busy || !data || destroyed) return;
      busy = true; status.textContent = 'Enregistrement…';
      cfg.adapter.change(Object.assign({ base: data.revision }, action)).then(function (next) {
        if (destroyed) return; data = next; if (after) after(); status.textContent = ''; render();
      }).catch(function (e) {
        if (destroyed) return;
        status.textContent = e.message;
        if (e.status === 409) load('Les commentaires ont changé : liste rechargée, votre saisie est conservée.');
      }).finally(function () { busy = false; });
    }
    /** Nom déclaré requis pour publier : champ affiché seulement si Trame n'en connaît pas encore. */
    function nameField(box) {
      if (author()) return function () { return author(); };
      var input = n('input', null, 'dm-ui-input dm-comments__name'); input.maxLength = 80;
      input.placeholder = 'Votre nom'; input.setAttribute('aria-label', 'Votre nom (déclaré)'); box.appendChild(input);
      return function () { return input.value.trim(); };
    }
    function valid(name, text) {
      if (!name || Array.from(name).length > 80 || !text.trim() || Array.from(text).length > 2000) {
        status.textContent = 'Un nom (80 caractères maximum) et un texte (2000 maximum) sont requis.'; return false;
      }
      return true;
    }
    function textArea(key, label, placeholder) {
      var t = n('textarea', null, 'dm-ui-input dm-comments__input'); t.rows = 1; t.maxLength = 2000;
      t.placeholder = placeholder; t.setAttribute('aria-label', label); t.value = drafts[key] || '';
      t.oninput = function () { drafts[key] = t.value; t.style.height = 'auto'; t.style.height = t.scrollHeight + 'px'; };
      return t;
    }
    function targetExists(t) {   // P12-32 C2 : la slide ET l'élément visé doivent encore exister
      var s = cfg.project().slides.filter(function (x) { return x.slideId === t.slideId; })[0];
      return !!s && (t.elementId === null || s.elements.some(function (e) { return e.elementId === t.elementId; }));
    }
    function compose() {
      var box = n('div', null, 'dm-comments__card dm-comments__compose dm-comments__card--active');
      var origin = cfg.project().slides.filter(function (s) { return s.slideId === composeTarget.slideId; })[0];   // P12-32 : la slide d'origine est annoncée avant publication
      box.appendChild(n('p', origin ? 'Slide d’origine : ' + slideLabel(cfg.project(), origin) : 'La slide d’origine de ce brouillon n’existe plus : publication impossible (le texte est conservé).', 'dm-comments__ctx'));
      var name = nameField(box), t = textArea('new', 'Texte du commentaire', 'Commencer une conversation'); t.rows = 3; box.appendChild(t);
      var actions = n('div', null, 'dm-comments__actions'); box.appendChild(actions);
      var cancel = n('button', 'Annuler', 'dm-ui-btn dm-ui-btn--sm'); cancel.type = 'button';
      cancel.onclick = function () { composing = false; composeTarget = null; delete drafts['new']; render(); };
      var send = n('button', 'Publier', 'dm-ui-btn dm-ui-btn--primary dm-ui-btn--sm'); send.type = 'button';
      send.onclick = function () {
        if (!targetExists(composeTarget)) { status.textContent = 'La slide ou l’élément visé par le commentaire n’existe plus : publication refusée (le texte est conservé).'; return; }
        if (!valid(name(), t.value)) return;
        mutate({ action: 'create', parentId: null, target: composeTarget, authorName: name(), text: t.value },
          function () { composing = false; composeTarget = null; delete drafts['new']; });
      };
      actions.appendChild(cancel); actions.appendChild(send);
      return box;
    }
    function entry(c, thread, slide) {
      var art = n('article', null, 'dm-comment' + (c.parentId ? ' dm-comment--reply' : '')); art.setAttribute('data-comment-id', c.id);
      var top = n('div', null, 'dm-comment__top'); art.appendChild(top);
      var av = n('span', initials(c.authorName), 'dm-comment__avatar'); av.setAttribute('aria-hidden', 'true'); top.appendChild(av);
      top.appendChild(n('strong', c.authorName, 'dm-comment__author'));
      var acts = n('span', null, 'dm-comment__acts'); top.appendChild(acts);
      var items = [{ label: 'Modifier', icon: 'edit', run: function () { editing = c.id; render(); } }];
      if (!c.parentId) {
        items.push({ label: thread.resolved ? 'Rouvrir le fil' : 'Résoudre le fil', icon: 'check', run: function () { mutate({ action: 'resolve', commentId: c.id, resolved: !thread.resolved }); } });
        if (!slide || thread.exportDisposition === 'trameOnly') items.push({ label: 'Réaffecter à la slide active', icon: 'slide', run: function () { mutate({ action: 'reassign', commentId: c.id, slideId: cfg.target().slideId }); } });
      }
      items.push('sep', { label: c.parentId ? 'Supprimer la réponse' : 'Supprimer le fil et ses réponses', icon: 'trash', danger: true, run: function () { mutate({ action: 'delete', commentId: c.id }); } });
      var dots = iconButton('more', 'Autres actions', function () { cfg.menu(dots, items, 'Commentaire'); }); acts.appendChild(dots);
      acts.appendChild(iconButton('edit', 'Modifier', function () { editing = c.id; render(); }));
      var me = author(), liked = !!me && (c.likes || []).indexOf(me) !== -1, count = (c.likes || []).length;
      var like = iconButton('like', liked ? 'Je n’aime plus' : 'J’aime', function () {
        var name = author();
        if (!name) { status.textContent = 'Indiquez votre nom Trame (page d’accueil) pour réagir.'; return; }
        mutate({ action: 'like', commentId: c.id, authorName: name, liked: !liked });
      }, 'dm-comment__like');
      like.setAttribute('aria-pressed', String(liked));
      if (count) { like.appendChild(n('span', String(count), 'dm-comment__likes')); like.title += ' · ' + (c.likes || []).join(', '); }
      acts.appendChild(like);
      if (editing === c.id) {
        var box = n('div', null, 'dm-comments__edit'), t = textArea('edit:' + c.id, 'Texte du commentaire', '');
        if (!drafts['edit:' + c.id]) t.value = c.text;
        var name = nameField(box); box.appendChild(t);
        var actions = n('div', null, 'dm-comments__actions');
        var cancel = n('button', 'Annuler', 'dm-ui-btn dm-ui-btn--sm'); cancel.type = 'button';
        cancel.onclick = function () { editing = null; delete drafts['edit:' + c.id]; render(); };
        var save = n('button', 'Enregistrer le commentaire', 'dm-ui-btn dm-ui-btn--primary dm-ui-btn--sm'); save.type = 'button';
        save.onclick = function () {
          if (!valid(name(), t.value)) return;
          mutate({ action: 'edit', commentId: c.id, authorName: name(), text: t.value }, function () { editing = null; delete drafts['edit:' + c.id]; });
        };
        actions.appendChild(cancel); actions.appendChild(save); box.appendChild(actions); art.appendChild(box);
      } else {
        art.appendChild(n('p', c.text, 'dm-comment-text'));
      }
      if (c.origin) art.appendChild(n('span', 'Commentaire importé du PowerPoint', 'dm-comment-origin'));
      if (c.origin && c.origin.anchor === 'unavailable') art.appendChild(n('small', 'Objet source absent du modèle Trame · commentaire conservé sur sa diapositive.', 'dm-comment__note'));
      art.appendChild(n('small', when(c.createdAt) + (c.editedByName ? ' · modifié par ' + c.editedByName : ''), 'dm-comment__date'));
      return art;
    }
    function slideLabel(project, slide) { return 'Slide ' + (project.slides.indexOf(slide) + 1) + (slide.name ? ' · ' + slide.name : ''); }
    function card(thread, project, target) {
      var slide = project.slides.filter(function (s) { return s.slideId === thread.target.slideId; })[0];
      var object = slide && thread.target.elementId && slide.elements.filter(function (e) { return e.elementId === thread.target.elementId; })[0];
      var box = n('section', null, 'dm-comments__card dm-comment-thread' + (thread.resolved ? ' dm-comments__card--resolved' : '')
        + (target.elementId && thread.target.elementId === target.elementId ? ' dm-comments__card--active' : ''));
      box.setAttribute('data-comment-id', thread.id);
      var ctx = [];
      if (thread.resolved) ctx.push('Résolu');
      if (!slide) ctx.push('Sans diapositive · ' + (thread.formerSlideName || thread.target.slideId));   // slide supprimée : commentaire conservé, jamais réaffecté en silence
      if (slide && thread.target.elementId) ctx.push(object ? (object.name || object.kind) : 'Objet supprimé · commentaire conservé');
      if (thread.exportDisposition === 'trameOnly') ctx.push('Conservé uniquement dans Trame');
      var line = n('p', null, 'dm-comments__ctx');
      if (slide) {   // P12-32 : slide d'origine toujours indiquée (numéro courant, suit les réorganisations car lié au slideId) et cliquable
        var go = n('button', slideLabel(project, slide), 'dm-comments__slidelink'); go.type = 'button';
        go.title = 'Aller à la slide d’origine du commentaire';
        go.onclick = function (e) { e.stopPropagation(); cfg.locate(slide.slideId, null); };
        line.appendChild(go);
      }
      if (ctx.length) line.appendChild(document.createTextNode((slide ? ' · ' : '') + ctx.join(' · ')));
      if (line.childNodes.length) box.appendChild(line);
      box.onclick = function (e) {   // la carte d'un objet le sélectionne sur la slide (comme PowerPoint)
        if (object && !e.target.closest('button, textarea, input')) cfg.locate(slide.slideId, object.elementId);
      };
      [thread].concat(data.entries.filter(function (c) { return c.parentId === thread.id; })).forEach(function (c) { box.appendChild(entry(c, thread, slide)); });
      var reply = n('div', null, 'dm-comments__reply'), name = nameField(reply);
      var t = textArea('reply:' + thread.id, 'Répondre', 'Répondre'); reply.appendChild(t);
      var send = iconButton('send', 'Publier la réponse', function () {
        if (!valid(name(), t.value)) return;
        mutate({ action: 'create', parentId: thread.id, authorName: name(), text: t.value }, function () { delete drafts['reply:' + thread.id]; });
      });
      t.onkeydown = function (e) { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); send.click(); } };
      reply.appendChild(send); box.appendChild(reply);
      return box;
    }
    function render() {
      if (destroyed || root.hidden) return;
      var keep = list.scrollTop;
      list.textContent = '';
      if (composing) list.appendChild(compose());
      if (!data) { list.appendChild(n('p', 'Chargement des commentaires…', 'dm-comments__empty')); return; }
      var project = cfg.project(), target = cfg.target(), active = {};
      project.slides.forEach(function (s) { active[s.slideId] = true; });
      var threads = data.entries.filter(function (c) { return c.parentId === null; });
      var shown = threads.filter(function (c) { return active[c.target.slideId] && (allSlides || c.target.slideId === target.slideId); });
      var orphans = threads.filter(function (c) { return !active[c.target.slideId]; });
      shown.sort(function (a, b) { return (a.resolved ? 1 : 0) - (b.resolved ? 1 : 0); });   // résolus en bas, toujours accessibles
      shown.forEach(function (c) { list.appendChild(card(c, project, target)); });
      if (orphans.length) {
        list.appendChild(n('h3', 'Sans diapositive', 'dm-comments__section'));
        orphans.forEach(function (c) { list.appendChild(card(c, project, target)); });
      }
      if (!shown.length && !orphans.length && !composing) list.appendChild(n('p', allSlides ? 'Aucun commentaire.' : 'Aucun commentaire sur cette slide.', 'dm-comments__empty'));
      list.scrollTop = keep;
    }
    function load(message) {
      cfg.adapter.load().then(function (next) { if (destroyed) return; data = next; render(); if (message) status.textContent = message; })
        .catch(function (e) { if (!destroyed) status.textContent = e.message; });
    }
    return {
      element: root,
      open: function () { root.hidden = false; status.textContent = ''; render(); load(); },
      hide: function () { root.hidden = true; },
      isOpen: function () { return !root.hidden; },
      sync: function () { if (!root.hidden && !list.contains(document.activeElement)) render(); },
      destroy: function () { destroyed = true; root.remove(); }
    };
  };
  // P7-E7 : toutes les décisions sont envoyées ensemble ; Annuler n'effectue aucune écriture.
  DM.workspace.resolveCommentOrphans=function(cfg){return new Promise(function(resolve){
    function n(tag,text){var e=document.createElement(tag);if(text)e.textContent=text;return e;}
    var overlay=n('div'),box=n('div'),busy=false,closed=false,items=[];overlay.className='dm-workspace-overlay';box.className='dm-workspace-dialog dm-comments-dialog';
    box.setAttribute('role','dialog');box.setAttribute('aria-modal','true');box.setAttribute('aria-label','Commentaires sans diapositive active');
    var head=n('div');head.className='dm-workspace-dialog__head';head.appendChild(n('h2','Commentaires sans diapositive active'));box.appendChild(head);
    var body=n('div');body.className='dm-workspace-dialog__body';body.appendChild(n('p','Choisissez une action pour chaque fil. Aucune association ou suppression automatique.'));
    cfg.orphans.forEach(function(c,i){
      var section=n('section');section.className='dm-comment-thread';section.appendChild(n('strong',c.authorName));section.appendChild(n('p',c.text));section.appendChild(n('p','Ancienne diapositive : '+(c.formerSlideName||c.target.slideId)));
      if(c.origin){var badge=n('span','Commentaire importé du PowerPoint');badge.className='dm-comment-origin';section.appendChild(badge);}
      var action=n('select'),slide=n('select'),confirm=n('input'),label=n('label','Confirmer la suppression définitive du fil et de ses réponses');confirm.type='checkbox';label.prepend(confirm);
      action.className=slide.className='dm-ui-input';action.setAttribute('aria-label','Traitement du commentaire '+(i+1));slide.setAttribute('aria-label','Diapositive cible du commentaire '+(i+1));
      [['','Choisir une action'],['reassign','Réaffecter à une diapositive'],['trameOnly','Conserver uniquement dans Trame'],['delete','Supprimer définitivement']].forEach(function(v){action.appendChild(new Option(v[1],v[0]));});
      slide.appendChild(new Option('Choisir une diapositive',''));cfg.project.slides.forEach(function(s,j){slide.appendChild(new Option((j+1)+' · '+(s.name||'Diapositive'),s.slideId));});
      section.appendChild(action);section.appendChild(slide);section.appendChild(label);body.appendChild(section);items.push({id:c.id,action:action,slide:slide,confirm:confirm,label:label});
      action.onchange=slide.onchange=confirm.onchange=controls;
    });
    var status=n('p');status.setAttribute('role','status');body.appendChild(status);box.appendChild(body);
    var foot=n('div');foot.className='dm-workspace-dialog__foot';var cancel=n('button','Annuler'),submit=n('button','Valider les décisions');cancel.className=submit.className='dm-ui-btn';cancel.type=submit.type='button';foot.appendChild(cancel);foot.appendChild(submit);box.appendChild(foot);
    function controls(){cancel.disabled=busy;var valid=true;items.forEach(function(i){var a=i.action.value;i.slide.hidden=a!=='reassign';i.label.hidden=a!=='delete';i.action.disabled=i.slide.disabled=i.confirm.disabled=busy;if(!a||a==='reassign'&&!i.slide.value||a==='delete'&&!i.confirm.checked)valid=false;});submit.disabled=busy||!valid;}
    function finish(ok){if(closed)return;closed=true;overlay.remove();resolve(ok);}
    cancel.onclick=function(){if(!busy)finish(false);};box.onkeydown=function(e){e.stopPropagation();if(e.key==='Escape'){e.preventDefault();if(!busy)finish(false);}if(e.key==='Tab'){var all=Array.from(box.querySelectorAll('button,select,input')).filter(function(e){return !e.disabled&&!e.hidden&&!(e.parentElement&&e.parentElement.hidden);}),index=all.indexOf(document.activeElement);e.preventDefault();all[(index+(e.shiftKey?-1:1)+all.length)%all.length].focus();}};
    submit.onclick=function(){if(submit.disabled)return;busy=true;controls();status.textContent='Enregistrement des décisions…';
      cfg.adapter.change({base:cfg.revision,action:'resolveOrphans',decisions:items.map(function(i){var d={commentId:i.id,action:i.action.value};if(d.action==='reassign')d.slideId=i.slide.value;if(d.action==='delete')d.confirmed=i.confirm.checked;return d;})})
      .then(function(){finish(true);}).catch(function(e){status.textContent=e.message;}).finally(function(){busy=false;if(!closed)controls();});};
    overlay.appendChild(box);cfg.root.appendChild(overlay);controls();items[0].action.focus();
  });};
})(window.DeckMaker);
