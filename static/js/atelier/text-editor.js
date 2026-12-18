/* =============================================================================
   Trame — ATELIER — ÉDITEUR DES ZONES DE TEXTE (poc-2, multistyle et listes)
   -----------------------------------------------------------------------------
   Édition sur place d'une zone de texte : le MODÈLE (content.paragraphs) fait foi.
   Frappe, Entrée, Maj+Entrée, suppressions, collage et couper sont interceptés
   (beforeinput, paste, cut) et appliqués au modèle par textModel ; le DOM est
   ensuite redessiné (textRender.renderParagraphs) et le curseur replacé par
   position du modèle. Seule la composition (touches mortes, IME) reste native :
   le DOM est relu à sa fin. Aucune balise venue du navigateur ou d'un collage
   n'entre dans le modèle : uniquement des passages aux clés du contrat.

   Annuler / Rétablir pendant l'édition : pile propre à la session ; à la fin,
   le Workspace enregistre la session en UNE entrée d'historique.

   Publie : DeckMaker.workspace.textEditor.open(inner, element, options) → session
   Dépend de : contrats.js, workspace-render.js (textRender), text-model.js.
   Agent 1 — étape 5 (TASK 01 textes multistyles, T05.5 listes).
   ========================================================================== */
(function (DM) {
  'use strict';

  var CLIP_ATTR = 'data-deckmaker-text';
  var CLIP_VERSION = 1;
  var WORD_CHAR = /[\p{L}\p{N}_]/u;
  var TYPING_MERGE_MS = 1000;
  var HEX = /^#[0-9A-Fa-f]{6}$/;

  function toBase64(text) {
    var bytes = new TextEncoder().encode(text), bin = '';
    for (var i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
    return btoa(bin);
  }
  function fromBase64(b64) {
    var bin = atob(b64), bytes = new Uint8Array(bin.length);
    for (var i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
    return new TextDecoder().decode(bytes);
  }

  /**
   * @param {HTMLElement} inner  .dm-workspace-text__inner de la zone, sur la slide
   * @param {Element} element    élément texte (copie du modèle)
   * @param {{point?:{x,y}, onExit:function, onSave:function, onChange:function, onMessage:function(string,string),
   *          keepFocus:function(Node):boolean}} options
   */
  function open(inner, element, options) {
    var U = DM.utils, C = DM.contracts, TM = DM.workspace.textModel, TR = DM.workspace.textRender;
    var opts = options || {};
    var zone = U.clone(element.style || {});
    var paras = U.text.normalize(element.content.paragraphs || U.text.fromPlainText(element.content.text || ''));
    var sel = { anchor: { p: 0, o: 0 }, focus: { p: 0, o: 0 } };
    var pending = {};            // style choisi curseur seul (Ctrl+B sans sélection) : pour les caractères suivants
    var undoStack = [], redoStack = [], lastTyping = 0, lastKind = null;
    var composing = false, closed = false, writing = false;
    var plainNextPaste = false;   // Ctrl+Maj+V : prochain collage en texte seul, même depuis Deck Maker (TASK 11, T05.1)

    /* --- DOM ↔ modèle ---------------------------------------------------------- */
    function blocks() { return Array.prototype.filter.call(inner.children, function (n) { return n.classList.contains('dm-workspace-tp'); }); }
    function render() {
      TR.renderParagraphs(inner, paras, zone, { editable: true, bindings: element.bindings });
    }
    function domToPos(node, offset) {
      var divs = blocks();
      if (!divs.length) return { p: 0, o: 0 };
      if (node === inner) {
        return offset >= divs.length ? { p: divs.length - 1, o: TM.paraLength(paras[divs.length - 1] || paras[0]) } : { p: offset, o: 0 };
      }
      var div = node;
      while (div && div.parentNode !== inner) div = div.parentNode;
      var p = divs.indexOf(div);
      if (p === -1) return null;
      var r = document.createRange();
      r.setStart(div, 0);
      r.setEnd(node, offset);
      return TM.clampPos(paras, { p: p, o: units(r.cloneContents()) });
    }
    function units(node) {
      if (node.nodeType === 3) return node.length;
      if (node.nodeType === 1 && node.hasAttribute('data-dm-field')) return 1;
      return Array.prototype.reduce.call(node.childNodes, function (sum, n) { return sum + units(n); }, 0);
    }
    function posToDom(pos) {
      var div = blocks()[pos.p];
      if (!div) return { node: inner, offset: 0 };
      var walker = document.createTreeWalker(div, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT, {
        acceptNode: function (node) { if (node.nodeType === 1) return node.hasAttribute('data-dm-field') ? NodeFilter.FILTER_ACCEPT : NodeFilter.FILTER_SKIP;
          return node.parentElement && node.parentElement.closest('[data-dm-field]') ? NodeFilter.FILTER_REJECT : NodeFilter.FILTER_ACCEPT; }
      }), t, acc = 0;
      while ((t = walker.nextNode())) {
        if (t.nodeType === 1) {
          var index = Array.prototype.indexOf.call(t.parentNode.childNodes, t);
          if (pos.o <= acc + 1) return {node: t.parentNode, offset: index + (pos.o > acc ? 1 : 0)};
          acc += 1;
        } else { if (pos.o <= acc + t.length) return { node: t, offset: pos.o - acc }; acc += t.length; }
      }
      return { node: div, offset: 0 };
    }
    function readSelection() {
      var s = window.getSelection();
      if (!s || !s.rangeCount || !inner.contains(s.anchorNode) || !inner.contains(s.focusNode)) return false;
      var a = domToPos(s.anchorNode, s.anchorOffset), f = domToPos(s.focusNode, s.focusOffset);
      if (!a || !f) return false;
      sel = { anchor: a, focus: f };
      return true;
    }
    function writeSelection() {
      var a = posToDom(sel.anchor), f = posToDom(sel.focus);
      writing = true;
      try { window.getSelection().setBaseAndExtent(a.node, a.offset, f.node, f.offset); } finally { writing = false; }
    }
    function currentRange() { return TM.range(sel.anchor, sel.focus); }
    /** Relit le DOM après une modification native (composition) : passages selon leur data-dm-s, rien d'autre. */
    function parseDom() {
      var out = [];
      Array.prototype.forEach.call(inner.childNodes, function (n) {
        if (n.nodeType === 1 && n.classList.contains('dm-workspace-tp')) { out.push(parseBlock(n)); return; }
        var text = n.textContent || '';
        if (!text) return;
        if (!out.length) out.push({ runs: [], level: 0, list: null });
        out[out.length - 1].runs.push({ text: text, style: {} });
      });
      out.forEach(function (p) { if (!p.runs.length) p.runs.push({ text: '', style: {} }); });
      return out.length ? out : [{ runs: [{ text: '', style: {} }], level: 0, list: null }];
    }
    function styleOf(node) {
      var span = node.parentNode && node.parentNode.closest ? node.parentNode.closest('[data-dm-s]') : null;
      if (!span || !inner.contains(span)) return null;
      try { return JSON.parse(span.getAttribute('data-dm-s')); } catch (e) { return {}; }
    }
    function parseBlock(div) {
      var p;
      try { p = JSON.parse(div.getAttribute('data-dm-p') || '{}'); } catch (e) { p = {}; }
      if (typeof p.level !== 'number') p.level = 0;
      if (p.list === undefined) p.list = null;
      p.runs = [];
      var last = null, walker = document.createTreeWalker(div, NodeFilter.SHOW_TEXT | NodeFilter.SHOW_ELEMENT), n;
      while ((n = walker.nextNode())) {
        if (n.nodeType === 1 && n.hasAttribute('data-dm-field')) {
          try { last = {text: '\uFFFC', style: JSON.parse(n.getAttribute('data-dm-s') || '{}'), field: JSON.parse(n.getAttribute('data-dm-field'))}; p.runs.push(last); } catch (ignored) { /* champ invalide : validation conservatrice ci-dessous */ }
        } else if (n.nodeType === 3 && !(n.parentElement && n.parentElement.closest('[data-dm-field]'))) {
          var st = styleOf(n) || (last ? last.style : null) || firstStyle(div);
          last = { text: n.data, style: U.clone(st) };
          p.runs.push(last);
        } else if (n.tagName === 'BR' && !n.hasAttribute('data-dm-fill')) {
          last = { text: '\n', style: U.clone(last ? last.style : firstStyle(div)) };
          p.runs.push(last);
        }
      }
      if (!p.runs.length) p.runs.push({ text: '', style: firstStyle(div) });
      return p;
    }
    function firstStyle(div) {
      var span = div.querySelector('[data-dm-s]');
      try { return span ? JSON.parse(span.getAttribute('data-dm-s')) : {}; } catch (e) { return {}; }
    }

    /* --- Opérations ------------------------------------------------------------ */
    function snapshot() { return { paras: U.clone(paras), sel: U.clone(sel) }; }
    function remember(kind) {
      var now = Date.now();
      if (kind === 'typing' && lastKind === 'typing' && now - lastTyping < TYPING_MERGE_MS) { lastTyping = now; return; }
      undoStack.push(snapshot());
      if (undoStack.length > 200) undoStack.shift();
      redoStack = [];
      lastKind = kind;
      lastTyping = now;
    }
    function changed() { if (opts.onChange) opts.onChange(); }
    /** Applique le résultat d'une opération du modèle ; keepSelection : mise en forme (le texte ne bouge pas). */
    function apply(kind, res, keepSelection) {
      if (!res || !res.ok) { if (res && opts.onMessage) opts.onMessage(res.message, 'warning'); return false; }
      if (!bindingsPreserved(res.paragraphs)) return false;
      remember(kind);
      paras = res.paragraphs;
      if (!keepSelection && res.pos) sel = { anchor: res.pos, focus: res.pos };
      else sel = { anchor: TM.clampPos(paras, sel.anchor), focus: TM.clampPos(paras, sel.focus) };
      if (kind !== 'style') pending = {};
      render();
      if (!closed) { focusInner(); writeSelection(); }
      changed();
      return true;
    }
    function focusInner() { if (document.activeElement !== inner) inner.focus({ preventScroll: true }); }
    function bindingsPreserved(next) {
      var counts = {}; next.forEach(function (p) { p.runs.forEach(function (r) { if (r.field && r.field.bindingId) counts[r.field.bindingId] = (counts[r.field.bindingId] || 0) + 1; }); });
      var protectedIds = []; paras.forEach(function (p) { p.runs.forEach(function (r) { if (r.field && r.field.bindingId) protectedIds.push(r.field.bindingId); }); });
      if (protectedIds.some(function (id) { return counts[id] !== 1; })) {
        if (opts.onMessage) opts.onMessage('Champ relié : suppression ou duplication partielle refusée pour conserver sa liaison. Copiez la zone entière ou modifiez son format.', 'warning'); return false;
      }
      return true;
    }
    function typedStyle() {
      var st = TM.styleAt(paras, currentRange().start);
      Object.keys(pending).forEach(function (k) {
        if (pending[k] === null || pending[k] === TM.defaultFor(k, zone)) delete st[k]; else st[k] = pending[k];
      });
      return st;
    }
    function insertPlain(text, lineBreaks) {
      return apply('typing', TM.insertText(paras, currentRange(), text, typedStyle(), lineBreaks));
    }
    /** Mot autour du curseur (sans sélection) : PowerPoint met en forme le mot entier. */
    function wordRange() {
      var rg = currentRange(), text = TM.paraText(paras[rg.start.p]), s = rg.start.o, e = s;
      if (!(s > 0 && WORD_CHAR.test(text.charAt(s - 1)) && WORD_CHAR.test(text.charAt(s)))) return null;
      while (s > 0 && WORD_CHAR.test(text.charAt(s - 1))) s -= 1;
      while (e < text.length && WORD_CHAR.test(text.charAt(e))) e += 1;
      return { start: { p: rg.start.p, o: s }, end: { p: rg.start.p, o: e } };
    }
    /** Style d'une partie du texte : la sélection, sinon le mot sous le curseur, sinon les prochains caractères saisis. */
    function styleTarget() {
      var rg = currentRange();
      return TM.collapsed(rg) ? wordRange() : rg;
    }
    function setStyle(key, value) {
      var rg = styleTarget();
      if (!rg) { pending[key] = value; focusInner(); writeSelection(); changed(); return true; }
      return apply('style', TM.applyRunStyle(paras, rg, key, value, zone), true);
    }
    function toggleStyle(key) {
      var st = state();
      return setStyle(key, st[key] !== true);
    }
    function deleteBy(e, backward) {
      var rg = currentRange();
      var here = rg.start, para = paras[here.p];
      // 1er retour arrière en début de puce ou de numéro : la marque de liste part (avant toute fusion, comme PowerPoint)
      if (backward && TM.collapsed(rg) && here.o === 0 && para.list) return apply('paragraph', TM.toggleList(paras, rg, para.list.type), false);
      var targets = e && e.getTargetRanges ? e.getTargetRanges() : [];
      if (targets.length) {
        var t = targets[0], a = domToPos(t.startContainer, t.startOffset), b = domToPos(t.endContainer, t.endOffset);
        if (a && b && TM.range(a, b).start && !TM.collapsed(TM.range(a, b))) rg = TM.range(a, b);
      }
      if (TM.collapsed(rg)) {
        var pos = rg.start, p = paras[pos.p];
        if (backward) {
          if (pos.o > 0) rg = { start: { p: pos.p, o: pos.o - 1 }, end: pos };
          else if (pos.p > 0) rg = { start: { p: pos.p - 1, o: TM.paraLength(paras[pos.p - 1]) }, end: pos };
          else return false;
        } else if (pos.o < TM.paraLength(p)) {
          rg = { start: pos, end: { p: pos.p, o: pos.o + 1 } };
        } else if (pos.p < paras.length - 1) {
          rg = { start: pos, end: { p: pos.p + 1, o: 0 } };
        } else {
          return false;
        }
      }
      return apply('delete', TM.deleteRange(paras, rg));
    }

    /* --- Événements ------------------------------------------------------------ */
    function onBeforeInput(e) {
      if (composing || e.isComposing || /Composition/.test(e.inputType)) return;   // touches mortes, IME : natif, relu à la fin
      e.preventDefault();
      readSelection();
      var type = e.inputType, rg = currentRange();
      if (type === 'insertText' || type === 'insertReplacementText') {
        var text = e.data !== null && e.data !== undefined ? e.data : (e.dataTransfer ? e.dataTransfer.getData('text/plain') : '');
        if (type === 'insertReplacementText' && e.getTargetRanges().length) {
          var t = e.getTargetRanges()[0];
          sel = { anchor: domToPos(t.startContainer, t.startOffset), focus: domToPos(t.endContainer, t.endOffset) };
        }
        if (text) insertPlain(text, true);
      } else if (type === 'insertLineBreak') {
        insertPlain('\n', true);
      } else if (type === 'insertParagraph') {
        var p = paras[rg.start.p];
        if (TM.collapsed(rg) && p.list && TM.paraLength(p) === 0) apply('paragraph', TM.toggleList(paras, rg, p.list.type), false);   // Entrée sur une puce vide : fin de liste
        else apply('typing', TM.splitParagraph(paras, rg));
      } else if (/^delete/.test(type)) {
        deleteBy(e, /Backward$/.test(type));
      } else if (type === 'historyUndo') {
        undo();
      } else if (type === 'historyRedo') {
        redo();
      }
      // insertFromPaste / insertFromDrop / format… : gérés par paste, cut, ou refusés (pas de balise du navigateur)
    }
    function onCompositionStart() {
      // aucun rendu ici : redessiner le DOM interromprait la composition ; la sélection est remplacée nativement puis relue
      readSelection();
      remember('typing');
      composing = true;
    }
    function onCompositionEnd() {
      composing = false;
      setTimeout(function () { if (!closed && !composing) syncFromDom(); }, 0);
    }
    function onInput() { if (!composing) syncFromDom(); }
    /** Après une modification native : le DOM relu devient le modèle (limites vérifiées), puis le DOM est redessiné. */
    function syncFromDom() {
      readSelection();
      var parsed = U.text.normalize(parseDom());
      if (JSON.stringify(parsed) !== JSON.stringify(paras)) {
        var check = TM.insertText(parsed, { start: { p: 0, o: 0 }, end: { p: 0, o: 0 } }, '', null, true);
        if (!check.ok) { if (opts.onMessage) opts.onMessage(check.message, 'warning'); }
        else if (bindingsPreserved(check.paragraphs)) { remember('native'); paras = check.paragraphs; changed(); }
      }
      sel = { anchor: TM.clampPos(paras, sel.anchor), focus: TM.clampPos(paras, sel.focus) };
      render();
      writeSelection();
    }
    function onKeyDown(e) {
      e.stopPropagation();   // la frappe ne déclenche pas les raccourcis de l'atelier
      var mod = e.ctrlKey || e.metaKey;
      var key = e.key.length === 1 ? e.key.toLowerCase() : e.key;
      if (e.key === 'Escape' || (e.key === 'Enter' && mod)) { e.preventDefault(); if (opts.onExit) opts.onExit(); return; }
      if (mod && key === 's') { e.preventDefault(); if (opts.onSave) opts.onSave(); return; }
      if (mod && !e.altKey && (key === 'b' || key === 'i' || key === 'u')) {
        e.preventDefault();
        readSelection();
        toggleStyle(key === 'b' ? 'bold' : key === 'i' ? 'italic' : 'underline');
        return;
      }
      if (mod && e.shiftKey && key === 'v') plainNextPaste = true;   // l'événement paste natif suit
      if (mod && (key === '=' || key === '+')) {   // Ctrl+= indice, Ctrl+Maj+= exposant (PowerPoint)
        e.preventDefault();
        readSelection();
        var want = e.shiftKey || key === '+' ? 'super' : 'sub';
        setStyle('baseline', state().baseline === want ? null : want);
        return;
      }
      if (mod && key === 'z' && !e.shiftKey) { e.preventDefault(); undo(); return; }
      if (mod && (key === 'y' || (key === 'z' && e.shiftKey))) { e.preventDefault(); redo(); return; }
      if (e.key === 'Tab' && !mod && !e.altKey) {
        e.preventDefault();
        readSelection();
        var rg = currentRange();
        // comme PowerPoint : en début de paragraphe, dans une liste ou sur plusieurs paragraphes, Tab change le niveau
        if (rg.start.p !== rg.end.p || rg.start.o === 0 || paras[rg.start.p].list) changeLevel(e.shiftKey ? -1 : 1);
        else if (!e.shiftKey) insertPlain('\t', true);
      }
    }
    function onSelectionChange() {
      if (writing || closed || composing) return;
      var before = JSON.stringify(sel);
      if (!readSelection()) return;
      if (JSON.stringify(sel) !== before) { pending = {}; changed(); }
    }
    function onCopy(e) { copyTo(e, false); }
    function onCut(e) { copyTo(e, true); }
    function copyTo(e, cut) {
      readSelection();
      var rg = currentRange();
      if (TM.collapsed(rg) || !e.clipboardData) return;
      e.preventDefault();
      var frag = TM.extractFragment(paras, rg);
      var text = U.text.displayText(frag);
      var payload = toBase64(JSON.stringify({ deckmakerText: CLIP_VERSION, paragraphs: frag }));
      e.clipboardData.setData('text/plain', text);
      var styled = DM.workspace.formatOps ? DM.workspace.formatOps.paragraphsToHtml(frag, zone) : null;   // TASK 11 : Word, Outlook
      e.clipboardData.setData('text/html', '<div ' + CLIP_ATTR + '="' + payload + '">' + (styled || U.escapeHtml(text).replace(/\n/g, '<br>')) + '</div>');
      if (cut) apply('delete', TM.deleteRange(paras, rg));
    }
    /** Fragment copié depuis une zone de texte Deck Maker : contrôlé comme un élément du contrat, sinon ignoré. */
    function readFragment(html) {
      var m = html && new RegExp(CLIP_ATTR + '="([A-Za-z0-9+/=]+)"').exec(html);
      if (!m) return null;
      try {
        var data = JSON.parse(fromBase64(m[1]));
        if (!data || data.deckmakerText !== CLIP_VERSION || !Array.isArray(data.paragraphs) || !data.paragraphs.length) return null;
        var frag = U.text.normalize(data.paragraphs);
        if (frag.some(function (p) { return p.runs.some(function (r) { return r.field && r.field.bindingId; }); })) return {blocked: true};
        var probe = { schemaVersion: C.SCHEMA_VERSION, projectId: 'probe', sourceKind: 'blank', slides: [{ slideId: 's', background: null, elements: [{
          elementId: 'e', kind: 'text', layout: { x: 0, y: 0, width: 0.5, height: 0.5, rotation: 0 }, bindings: [],
          content: { paragraphs: frag, text: U.text.toPlainText(frag) }, style: {} }] }] };
        return U.validateProject(probe).ok ? frag : null;
      } catch (err) { return null; }
    }
    function onPaste(e) {
      e.preventDefault();
      readSelection();
      var cd = e.clipboardData;
      var frag = cd && !plainNextPaste ? readFragment(cd.getData('text/html')) : null;
      plainNextPaste = false;
      if (frag && frag.blocked) { if (opts.onMessage) opts.onMessage('Ce fragment contient une liaison : copiez la zone entière pour la conserver. Collage partiel refusé.', 'warning'); return; }
      if (frag) { apply('paste', TM.insertFragment(paras, currentRange(), renewFieldIds(frag))); return; }
      var text = cd ? (cd.getData('text/plain') || '').replace(/\r\n?/g, '\n') : '';
      if (text) apply('paste', TM.insertText(paras, currentRange(), text, typedStyle(), false));   // texte brut : jamais de balise collée
    }
    /** Phase 6 (P6-19) : un champ collé est une nouvelle occurrence, son identifiant stable reste unique dans la zone. */
    function renewFieldIds(frag) {
      var copy = U.clone(frag);
      copy.forEach(function (p) { p.runs.forEach(function (r) { if (r.field && r.field.fieldId) r.field.fieldId = U.createId('field'); }); });
      return copy;
    }
    function onDrop(e) { e.preventDefault(); }
    function onFocusOut(e) {
      if (closed) return;
      if (e.relatedTarget && opts.keepFocus && opts.keepFocus(e.relatedTarget)) return;   // ruban, menu, dialogue : la session continue
      setTimeout(function () {
        if (closed || inner.contains(document.activeElement)) return;
        if (document.activeElement && opts.keepFocus && opts.keepFocus(document.activeElement)) return;
        if (opts.onExit) opts.onExit();
      }, 0);
    }

    /* --- Commandes publiques ------------------------------------------------------ */
    function state() {
      if (!closed && document.activeElement === inner) readSelection();
      return TM.rangeState(paras, currentRange(), zone, pending);
    }
    function paragraphRange() { return currentRange(); }
    function setAlign(value) { return apply('style', TM.setAlign(paras, paragraphRange(), value, zone), true); }
    function toggleList(type) { return apply('paragraph', TM.toggleList(paras, paragraphRange(), type), true); }
    function setListOptions(type, options2) { return apply('paragraph', TM.setListOptions(paras, paragraphRange(), type, options2), true); }
    function changeLevel(delta) {
      var res = TM.changeLevel(paras, paragraphRange(), delta);
      if (res.ok && !res.changed) { if (opts.onMessage) opts.onMessage(delta > 0 ? 'Niveau maximal atteint (9 niveaux).' : 'Déjà au premier niveau.', 'info'); return false; }
      return apply('paragraph', res, true);
    }
    function undo() {
      if (!undoStack.length) return false;
      redoStack.push(snapshot());
      var s = undoStack.pop();
      paras = s.paras; sel = s.sel; pending = {}; lastKind = null;
      render(); focusInner(); writeSelection(); changed();
      return true;
    }
    function redo() {
      if (!redoStack.length) return false;
      undoStack.push(snapshot());
      var s = redoStack.pop();
      paras = s.paras; sel = s.sel; pending = {}; lastKind = null;
      render(); focusInner(); writeSelection(); changed();
      return true;
    }
    function selectAt(point) {
      var pos = null;
      if (document.caretPositionFromPoint) {
        var cp = document.caretPositionFromPoint(point.x, point.y);
        if (cp && inner.contains(cp.offsetNode)) pos = domToPos(cp.offsetNode, cp.offset);
      } else if (document.caretRangeFromPoint) {
        var cr = document.caretRangeFromPoint(point.x, point.y);
        if (cr && inner.contains(cr.startContainer)) pos = domToPos(cr.startContainer, cr.startOffset);
      }
      if (!pos) return false;
      var text = TM.paraText(paras[pos.p]), s = pos.o, e = pos.o;
      if (!WORD_CHAR.test(text.charAt(s)) && s > 0 && WORD_CHAR.test(text.charAt(s - 1))) s -= 1;
      if (WORD_CHAR.test(text.charAt(s))) {
        e = s;
        while (s > 0 && WORD_CHAR.test(text.charAt(s - 1))) s -= 1;
        while (e < text.length && WORD_CHAR.test(text.charAt(e))) e += 1;
      } else {
        s = e = pos.o;
      }
      sel = { anchor: { p: pos.p, o: s }, focus: { p: pos.p, o: e } };
      return true;
    }
    function close() {
      if (closed) return U.text.normalize(paras);
      closed = true;
      inner.removeEventListener('beforeinput', onBeforeInput);
      inner.removeEventListener('input', onInput);
      inner.removeEventListener('keydown', onKeyDown);
      inner.removeEventListener('compositionstart', onCompositionStart);
      inner.removeEventListener('compositionend', onCompositionEnd);
      inner.removeEventListener('copy', onCopy);
      inner.removeEventListener('cut', onCut);
      inner.removeEventListener('paste', onPaste);
      inner.removeEventListener('drop', onDrop);
      inner.removeEventListener('focusout', onFocusOut);
      document.removeEventListener('selectionchange', onSelectionChange);
      if (composing) { composing = false; syncFromDom(); }
      inner.removeAttribute('contenteditable');
      return U.text.normalize(paras);
    }

    /* --- Ouverture -------------------------------------------------------------- */
    render();
    inner.contentEditable = 'true';
    inner.spellcheck = true;
    inner.setAttribute('role', 'textbox');
    inner.setAttribute('aria-multiline', 'true');
    inner.setAttribute('aria-label', 'Texte de l\'élément');
    inner.addEventListener('beforeinput', onBeforeInput);
    inner.addEventListener('input', onInput);
    inner.addEventListener('keydown', onKeyDown);
    inner.addEventListener('compositionstart', onCompositionStart);
    inner.addEventListener('compositionend', onCompositionEnd);
    inner.addEventListener('copy', onCopy);
    inner.addEventListener('cut', onCut);
    inner.addEventListener('paste', onPaste);
    inner.addEventListener('drop', onDrop);
    inner.addEventListener('focusout', onFocusOut);
    document.addEventListener('selectionchange', onSelectionChange);
    inner.focus({ preventScroll: !!opts.point });   // double-clic : la zone est sous la souris, un défilement fausserait le point visé
    if (!opts.point || !selectAt(opts.point)) {
      var all = TM.wholeRange(paras);
      sel = opts.point ? { anchor: all.end, focus: all.end } : { anchor: all.start, focus: all.end };   // F2 : tout ; clic hors du texte : fin
    }
    writeSelection();

    return {
      paragraphs: function () { return U.text.normalize(paras); },
      state: state,
      toggleStyle: function (key) { readSelectionIfFocused(); return toggleStyle(key); },
      setStyle: function (key, value) { readSelectionIfFocused(); return setStyle(key, value); },
      setAlign: function (v) { readSelectionIfFocused(); return setAlign(v); },
      toggleList: function (t) { readSelectionIfFocused(); return toggleList(t); },
      setListOptions: function (t, o) { readSelectionIfFocused(); return setListOptions(t, o); },
      changeLevel: function (d) { readSelectionIfFocused(); return changeLevel(d); },
      undo: undo,
      redo: redo,
      canUndo: function () { return undoStack.length > 0; },
      canRedo: function () { return redoStack.length > 0; },
      focus: function () { if (!closed) { focusInner(); writeSelection(); } },
      close: close,
      isHex: function (v) { return HEX.test(v); },
      // TASK 11 (Agent 1) : reproduire la mise en forme, casse, effacer la mise en forme, symboles
      applyStyles: function (styles) { readSelectionIfFocused(); return applyStyles(styles); },
      transform: function (fn, label) { readSelectionIfFocused(); return transform(fn, label); },
      insertText: function (text) { readSelectionIfFocused(); focusInner(); return insertPlain(text, true); },
      selectionRange: function () { readSelectionIfFocused(); return currentRange(); },
      numericField: function () {
        readSelectionIfFocused(); var rg = currentRange(), found = null;
        if (rg.start.p !== rg.end.p) return null;
        var offset = 0; paras[rg.start.p].runs.forEach(function (r) {
          if (r.field && ((rg.start.o === offset && rg.end.o === offset + 1) || (TM.collapsed(rg) && rg.start.o === offset + 1))) found = {field: U.clone(r.field), range: {start: {p: rg.start.p, o: offset}, end: {p: rg.start.p, o: offset + 1}}};
          offset += r.text.length;
        }); return found;
      },
      insertField: function (field, rg) { readSelectionIfFocused(); return apply('field', TM.insertField(paras, rg || currentRange(), field)); },
      setParagraphFormat: function (key, value) {
        readSelectionIfFocused();
        return apply('paragraph', TM.setParagraphFormat(paras, paragraphRange(), key, value), true);
      }
    };
    /** Plusieurs clés de style en une seule entrée d'annulation (sélection, sinon mot sous le curseur, sinon saisie à venir). */
    function applyStyles(styles) {
      var rg = styleTarget(), keys = Object.keys(styles || {});
      if (!rg) { keys.forEach(function (k) { pending[k] = styles[k]; }); focusInner(); writeSelection(); changed(); return true; }
      var cur = paras;
      for (var i = 0; i < keys.length; i++) {
        var r = TM.applyRunStyle(cur, rg, keys[i], styles[keys[i]], zone);
        if (!r.ok) { if (opts.onMessage) opts.onMessage(r.message, 'warning'); return false; }
        cur = r.paragraphs;
      }
      return apply('style', { ok: true, paragraphs: cur, pos: null }, true);
    }
    /** fn(paragraphes, plage) → { ok, paragraphs, range? } sur la sélection, sinon le mot sous le curseur. */
    function transform(fn, label) {
      var rg = styleTarget();
      if (!rg) { if (opts.onMessage) opts.onMessage('Sélectionnez le texte à modifier (' + (label || 'commande') + ').', 'info'); return false; }
      var r = fn(paras, rg);
      if (!r || !r.ok) { if (r && opts.onMessage) opts.onMessage(r.message, 'warning'); return false; }
      var done = apply('style', { ok: true, paragraphs: r.paragraphs, pos: null }, true);
      if (done && r.range) { sel = { anchor: TM.clampPos(paras, r.range.start), focus: TM.clampPos(paras, r.range.end) }; writeSelection(); }
      return done;
    }
    function readSelectionIfFocused() { if (document.activeElement === inner) readSelection(); }
  }

  DM.workspace = DM.workspace || {};
  DM.workspace.textEditor = Object.freeze({ open: open });
})(window.DeckMaker = window.DeckMaker || {});
