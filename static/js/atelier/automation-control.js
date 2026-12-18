/* =============================================================================
   Trame — PHASE 9 (P9-09) : CONTRÔLE GLOBAL DES AUTOMATISATIONS
   -----------------------------------------------------------------------------
   Fenêtre centrale (Accueil › Panneaux) : compteurs de tout le PowerPoint, une carte par slide (vraie miniature, compteurs,
   bouton de détail) et, au premier plan, le détail d'une slide (une ligne par objet automatisé). LECTURE SEULE : aucune
   écriture dans le projet ni dans l'historique, aucune actualisation, aucune lecture de classeur Excel. Un seul moteur de
   statuts (DeckMaker.automationStatus) : chaque liaison est comptée une fois (Trame : cellule, champ, série ou part ; Excel :
   un objet, avec son statut réel P9-12). Indépendant du Repérage. Le contrôle lance une vérification de toutes les slides
   (relecture DataLoader en lecture seule, mutualisée par source) ; les compteurs se mettent à jour à chaque réponse.

   Publie : DeckMaker.automationControl = { open(cfg) → { refresh(), close(), isOpen() }, countersHtml, KIND_LABEL }
   cfg : { root, engine, project(), excelItems(), renderPreview(slide, widthPx), onClose() }
   ========================================================================== */
(function (DM) {
  'use strict';

  var KIND = { table: 'Tableau', chart: 'Graphique', text: 'Texte', shape: 'Forme' };
  var LABEL = { ok: 'Validé', warning: 'Avertissement', error: 'Erreur', neutral: 'Non vérifié ou non vérifiable', pending: 'Vérification en cours' };
  var ORDER = ['ok', 'warning', 'error', 'neutral'];
  var COUNT_NAME = { ok: 'vert', warning: 'orange', error: 'rouge', neutral: 'gris' };
  var CHECK_TIME = new Intl.DateTimeFormat('fr-FR', { timeZone: 'Europe/Paris', hour: '2-digit', minute: '2-digit', second: '2-digit' });

  function esc(s) { return String(s === null || s === undefined ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function plural(n, w) { return n + ' ' + w + (n > 1 ? 's' : ''); }
  /** Compteurs colorés ; le gris n'apparaît que s'il est supérieur à zéro (A3). Pendant la vérification, les liaisons « en
      cours » sont comptées dans le gris (aucune liaison invisible) ; la distinction pending / neutral reste dans le modèle et
      dans l'infobulle, et le compteur global « vérification en cours » est conservé dans l'en-tête. */
  function countersHtml(c, filter) {
    var n = Object.assign({}, c, { neutral: c.neutral + (c.pending || 0) });
    return ORDER.filter(function (k) { return k !== 'neutral' || n.neutral > 0 || filter === k; }).map(function (k) {
      var tip = LABEL[k] + (k === 'neutral' && c.pending ? ' (dont ' + c.pending + ' en cours de vérification)' : '');
      var tag = filter === undefined ? 'span' : 'button';
      var action = tag === 'button' ? ' type="button" data-act="filter" data-key="' + k + '" aria-pressed="' + (filter === k) + '"' : '';
      return '<' + tag + action + ' class="dm-ac-count dm-ac-count--' + k + '" data-count="' + k + '" title="' + esc(tip) + '" aria-label="' + esc(n[k] + ' ' + COUNT_NAME[k] + (n[k] > 1 ? 's' : '') + ' : ' + tip) + '"><i aria-hidden="true"></i><b>' + n[k] + '</b></' + tag + '>';
    }).join('');
  }

  function date(v) { return DM.tableData.parseDay(v) ? DM.tableData.frDate(v) : '—'; }
  function statusOf(it) { return it.status === 'pending' ? 'neutral' : it.status; }

  function itemTable(o, items, diagnostics) {
    var excel = o.source === 'excel';
    var title = excel ? 'Liaison' : { table: 'Cellule', chart: 'Série', text: 'Champ' }[o.kind] || 'Liaison';
    return '<div class="dm-ac-table"><table><thead><tr><th scope="col">' + title + '</th>' +
      (excel ? '<th scope="col">Fichier et feuille</th><th scope="col">Dernier contrôle</th><th scope="col">Dernière actualisation</th><th scope="col">Statut</th>'
        : '<th scope="col">Ticker</th><th scope="col">Date demandée</th><th scope="col">Date obtenue</th><th scope="col">Écart</th>') +
      '</tr></thead><tbody>' + items.map(function (it) {
        var key = esc(it.key), id = esc(o.elementId), expanded = diagnostics.has(it.key), label = esc(LABEL[it.status] || LABEL.neutral);
        var ref = '<button type="button" class="dm-ac-ref" data-act="diagnostic" data-key="' + key + '" aria-expanded="' + expanded + '" title="Afficher le diagnostic">' + esc(it.label) + '</button>';
        var status = statusOf(it);
        var badge = function (v) { return '<span class="dm-ac-result dm-ac-result--' + status + '" title="' + label + '"><span class="dm-ac-result-dot" aria-hidden="true"></span><span class="dm-ac-sr">' + label + ' · </span>' + esc(v) + '</span>'; };
        var cells;
        if (excel) {
          var x = it.excel;
          cells = '<td>' + esc([x.file, x.sheet].filter(Boolean).join(' · ') || '—') + '</td><td>' + esc(date(x.checkedAt && x.checkedAt.slice(0, 10))) + '</td><td>' +
            esc(date(x.lastRefreshAt && x.lastRefreshAt.slice(0, 10))) + '</td><td>' + badge(LABEL[it.status] || LABEL.neutral) + '</td>';
        } else {
          var bounds = it.bounds;
          function column(fn) { return '<td>' + bounds.map(function (b) { return '<div class="dm-ac-bound">' + fn(b) + '</div>'; }).join('') + '</td>'; }
          cells = '<td class="dm-ac-ticker">' + esc(it.ticker || '—') + '</td>' +
            column(function (b) { return (b.label ? '<small>' + esc(b.label) + '</small>' : '') + esc(date(b.requested)); }) +
            column(function (b) { return esc(date(b.observed)); }) +
            column(function (b) { return badge(Number.isFinite(b.gapDays) ? b.gapDays + ' j' : '—'); });
        }
        return '<tr data-status="' + status + '"><th scope="row">' + ref + '</th>' + cells + '</tr>' +
          (expanded ? '<tr class="dm-ac-diagnostic"><td colspan="5"><div><p><strong>' + label + '</strong> · ' + esc(it.message) +
            '</p><button type="button" class="dm-ac-ref" data-act="locate" data-key="' + key + '" data-element="' + id + '">Voir dans le Workspace</button></div></td></tr>' : '');
      }).join('') + '</tbody></table></div>';
  }

  function open(cfg) {
    var overlay = document.createElement('div'), box = document.createElement('div'), detail = null, detailSlide = null, closed = false, previous = document.activeElement;
    var filter = null, expanded = new Set(), diagnostics = new Set(), filteredCollapsed = new Set();
    overlay.className = 'dm-workspace-overlay dm-ac-overlay';
    box.className = 'dm-workspace-dialog dm-ac-dialog';
    box.setAttribute('role', 'dialog'); box.setAttribute('aria-modal', 'true'); box.setAttribute('aria-label', 'Contrôle des automatisations');
    overlay.setAttribute('data-dm-ui-only', '');
    var thumbs = {};   // slideId → { sig, node } : la miniature n'est reconstruite que si la slide change

    function data() { return cfg.engine.overview(cfg.project(), cfg.excelItems()); }

    function slideCount(s) {
      return s ? s.counts.ok + s.counts.warning + s.counts.error + s.counts.neutral + (s.counts.pending || 0) : 0;
    }
    function focusMark() {
      var n = document.activeElement;
      if (!n || !box.contains(n) || !n.getAttribute) return null;
      var act = n.getAttribute('data-act');
      if (!act) return null;
      return { act: act, slide: n.getAttribute('data-slide'), element: n.getAttribute('data-element'), key: n.getAttribute('data-key') };
    }
    function restoreFocus(mark) {
      if (!mark) return;
      if (document.activeElement && box.contains(document.activeElement)) return;
      var sel = '[data-act="' + mark.act + '"]' + (mark.slide ? '[data-slide="' + mark.slide + '"]' : '');
      var list = box.querySelectorAll(sel), n = null;
      for (var i = 0; i < list.length; i++) if ((!mark.element || list[i].getAttribute('data-element') === mark.element) &&
          (!mark.key || list[i].getAttribute('data-key') === mark.key)) { n = list[i]; break; }
      if (n && !n.disabled) n.focus();
      else { var home = box.querySelector('[data-act="close"]'); if (home) home.focus(); }
    }
    function render() {
      if (closed) return;
      var ov = data(), p = cfg.project();
      if (detailSlide && !slideCount(ov.slides.filter(function (x) { return x.slideId === detailSlide; })[0])) detailSlide = null;
      var lastCheck = ov.lastCheckedAt ? '<time datetime="' + new Date(ov.lastCheckedAt).toISOString() + '">' + CHECK_TIME.format(ov.lastCheckedAt) + '</time>' : '—';
      var head = '<header class="dm-ac-head"><div class="dm-ac-title"><h2>' + esc(p.name || 'Présentation') + '</h2><p>Contrôle des automatisations</p></div>' +
        '<div class="dm-ac-meta"><div data-last-check title="Dernière vérification TRAME, heure de Paris">Dernier contrôle · ' + lastCheck + '</div>' +
        '<button type="button" class="dm-ac-ref" data-act="recheck" aria-disabled="' + ov.busy + '">Vérifier à nouveau</button></div>' +
        '<div class="dm-ac-total" role="status" aria-live="polite" aria-label="Total du PowerPoint">' + countersHtml(ov.total) +
        (ov.busy ? '<span class="dm-ac-busy" data-busy>Vérification en cours : ' + plural(ov.total.pending, 'liaison') + '…</span>' : '') + '</div>' +
        '<button type="button" class="dm-ac-close" data-act="close" aria-label="Fermer le contrôle des automatisations" title="Fermer (Échap)">×</button></header>';
      var cards = ov.slides.map(function (s) {
        var n = s.counts.ok + s.counts.warning + s.counts.error + s.counts.neutral + s.counts.pending;
        return '<li class="dm-ac-card" data-slide="' + esc(s.slideId) + '"><div class="dm-ac-card__thumb" data-thumb="' + esc(s.slideId) + '"></div>' +
          '<div class="dm-ac-card__foot"><div class="dm-ac-card__name"><strong>SLIDE N°' + (s.index + 1) + '</strong>' +
          (n ? '<div class="dm-ac-counts">' + countersHtml(s.counts) + '</div>' : '<span class="dm-ac-none">Aucune automatisation</span>') + '</div>' +
          '<button type="button" class="dm-ac-detail' + (detailSlide === s.slideId ? ' is-open' : '') + '" data-act="detail" data-slide="' + esc(s.slideId) + '" aria-expanded="' + (detailSlide === s.slideId ? 'true' : 'false') + '" aria-label="' + (detailSlide === s.slideId ? 'Fermer' : 'Voir') + ' le détail de la slide ' + (s.index + 1) + '" title="Détail de la slide ' + (s.index + 1) + '"' + (n ? '' : ' disabled') + '>⇩</button></div></li>';
      }).join('');
      var old = box.querySelector('.dm-ac-body'), scrollTop = old ? old.scrollTop : 0, focusSel = focusMark();
      box.innerHTML = head + '<div class="dm-ac-body"><ul class="dm-ac-grid">' + cards + '</ul></div>';
      Array.prototype.forEach.call(box.querySelectorAll('[data-thumb]'), function (slot) {
        var id = slot.getAttribute('data-thumb'), f = DM.utils.findSlide(cfg.project(), id);
        if (!f) return;
        var sig = JSON.stringify(f.slide), t = thumbs[id];
        if (!t || t.sig !== sig) thumbs[id] = t = { sig: sig, node: cfg.renderPreview(f.slide, 232) };
        slot.appendChild(t.node);
      });
      placeDetail(ov);
      box.querySelector('.dm-ac-body').scrollTop = scrollTop;
      restoreFocus(focusSel);
    }

    /** Ferme le détail et rend le focus à son bouton (le clavier reste dans la fenêtre : Échap la ferme ensuite). */
    function closeDetail() {
      var id = detailSlide; setSlide(null); placeDetail();
      var b = id && box.querySelector('[data-act="detail"][data-slide="' + id + '"]'); if (b) b.focus();
    }
    /** Détail dans la grille, sous la rangée réelle de la slide (identifiant, pas un numéro de rangée). */
    function placeDetail(ov, keep) {
      var mark = keep || null;
      var body = box.querySelector('.dm-ac-body'), scrollTop = body.scrollTop;
      var old = box.querySelector('.dm-ac-detail-row'); if (old) old.remove();
      detail = null;
      var pack = ov || data();
      if (detailSlide && !slideCount(pack.slides.filter(function (x) { return x.slideId === detailSlide; })[0])) detailSlide = null;
      Array.prototype.forEach.call(box.querySelectorAll('[data-act="detail"]'), function (btn) {
        var on = btn.getAttribute('data-slide') === detailSlide;
        btn.classList.toggle('is-open', on); btn.setAttribute('aria-expanded', on ? 'true' : 'false');
        if (!slideCount(pack.slides.filter(function (x) { return x.slideId === btn.getAttribute('data-slide'); })[0])) btn.disabled = true;
      });
      if (!detailSlide) { if (mark) restoreFocus(mark); return; }
      var s = pack.slides.filter(function (x) { return x.slideId === detailSlide; })[0];
      var card = s && box.querySelector('.dm-ac-card[data-slide="' + s.slideId + '"]');
      if (!s || !card || !s.objects.length) { detailSlide = null; if (mark) restoreFocus(mark); return; }
      var row = document.createElement('li');
      row.className = 'dm-ac-detail-row dm-ac-detail-win';
      row.setAttribute('data-detail-for', s.slideId);
      row.innerHTML = '<header><strong>SLIDE N°' + (s.index + 1) + ' — Détails des automatisations</strong><div class="dm-ac-detail-actions"><div class="dm-ac-counts" role="group" aria-label="Filtrer les automatisations par statut">' +
        countersHtml(s.counts, filter) + '</div><button type="button" class="dm-ac-detail is-open" data-act="detail-close" data-slide="' + esc(s.slideId) + '" aria-label="Fermer le détail" title="Fermer le détail">⇩</button></div></header>' +
        '<ul class="dm-ac-rows">' + (s.objects.map(function (o) {
          var items = filter ? o.items.filter(function (it) { return statusOf(it) === filter; }) : o.items;
          if (!items.length) return '';
          var on = filter ? !filteredCollapsed.has(o.elementId) : expanded.has(o.elementId);
          var id = esc(o.elementId), name = esc(o.name);
          return '<li class="dm-ac-object"><div class="dm-ac-row" data-element="' + id + '" data-source="' + o.source + '"><span class="dm-ac-row__name"><span><b>' + esc(KIND[o.kind] || o.kind) + ' :</b> ' + name +
            '</span><small class="dm-ac-src dm-ac-src--' + o.source + '">' + (o.source === 'excel' ? 'Excel' : 'TRAME') + ' · ' + plural(o.items.length, 'liaison') + '</small></span>' +
            '<span class="dm-ac-counts">' + countersHtml(o.counts) + '</span><button type="button" class="dm-ac-detail' + (on ? ' is-open' : '') +
            '" data-act="object" data-element="' + id + '" aria-expanded="' + on + '" aria-label="Détails de ' + name + '" title="Détail de ' + name + '">⇩</button></div>' +
            (on ? itemTable(o, items, diagnostics) : '') + '</li>';
        }).join('') || '<li class="dm-ac-none" role="status">Aucune automatisation pour ce statut.</li>') + '</ul>';
      var top = card.offsetTop, last = card;
      Array.prototype.forEach.call(box.querySelectorAll('.dm-ac-card'), function (c) {
        if (Math.abs(c.offsetTop - top) < 4 && c.offsetLeft >= last.offsetLeft) last = c;
      });
      last.insertAdjacentElement('afterend', row);
      detail = row;
      body.scrollTop = scrollTop;
      if (mark) restoreFocus(mark);
    }

    function setSlide(id) {
      detailSlide = id;
      filter = null;
      expanded.clear();
      diagnostics.clear();
      filteredCollapsed.clear();
    }
    function toggle(set, key) {
      if (set.has(key)) set.delete(key);
      else set.add(key);
    }

    function close() {
      if (closed) return;
      closed = true; overlay.remove();
      cfg.onClose();
      if (previous && previous.isConnected && previous.focus) previous.focus();
    }
    overlay.addEventListener('click', function (e) {
      if (e.target === overlay) { close(); return; }
      var b = e.target.closest && e.target.closest('[data-act]');
      if (!b) return;
      var act = b.getAttribute('data-act');
      if (act === 'close') close();
      else if (act === 'recheck') {
        if (b.getAttribute('aria-disabled') === 'true') return;
        cfg.engine.verifyAll(cfg.project(), null, 'force');
        render();
      }
      else if (act === 'detail') {
        var id = b.getAttribute('data-slide');
        setSlide(detailSlide === id ? null : id);
        placeDetail();
        var c = detail && detail.querySelector('[data-act="detail-close"]');
        if (c) { c.focus({ preventScroll: true }); detail.scrollIntoView({ block: 'nearest' }); }
      } else if (act === 'detail-close') closeDetail();
      else if (act === 'filter') {
        var key = b.getAttribute('data-key');
        filter = filter === key ? null : key;
        diagnostics.clear();
        filteredCollapsed.clear();
        placeDetail(null, focusMark());
      } else if (act === 'object') {
        toggle(filter ? filteredCollapsed : expanded, b.getAttribute('data-element'));
        placeDetail(null, focusMark());
      } else if (act === 'diagnostic') {
        toggle(diagnostics, b.getAttribute('data-key'));
        placeDetail(null, focusMark());
      } else if (act === 'locate' && cfg.onLocate) {
        var elementId = b.getAttribute('data-element'), itemKey = b.getAttribute('data-key');
        var slide = data().slides.find(function (s) { return s.slideId === detailSlide; });
        var object = slide && slide.objects.find(function (o) { return o.elementId === elementId; });
        var item = object && object.items.find(function (it) { return it.key === itemKey; });
        if (item) { close(); cfg.onLocate(elementId, item); }
      }
    });
    box.addEventListener('keydown', function (e) {
      e.stopPropagation();
      if (e.key === 'Escape') { e.preventDefault(); if (detailSlide) closeDetail(); else close(); return; }
      if (e.key === 'Tab') {
        var all = Array.prototype.slice.call(box.querySelectorAll('button')).filter(function (x) { return !x.disabled; });
        if (!all.length) return;
        var i = all.indexOf(document.activeElement);
        e.preventDefault(); all[(i + (e.shiftKey ? -1 : 1) + all.length) % all.length].focus();
      }
    });
    function onResize() {
      if (closed || !detailSlide) return;
      var inside = document.activeElement && document.activeElement.closest && document.activeElement.closest('.dm-ac-detail-row');
      placeDetail(null, inside ? focusMark() : null);
    }
    window.addEventListener('resize', onResize);
    var closeBase = close;
    close = function () { window.removeEventListener('resize', onResize); closeBase(); };
    overlay.appendChild(box);
    cfg.root.appendChild(overlay);
    cfg.engine.verifyAll(cfg.project(), null, 'retry');
    render();
    var first = box.querySelector('[data-act="close"]'); if (first) first.focus();
    return {
      refresh: function (recheck) {
        if (closed) return;
        if (recheck) cfg.engine.verifyAll(cfg.project());
        render();
      },
      close: close,
      isOpen: function () { return !closed; }
    };
  }

  DM.automationControl = Object.freeze({ open: open, countersHtml: countersHtml, KIND_LABEL: KIND });
})(window.DeckMaker = window.DeckMaker || {});
