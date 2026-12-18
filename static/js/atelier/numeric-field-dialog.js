/* TASK 42 : nombre inséré explicitement dans un texte, format indépendant de la valeur. */
(function (DM) {
  'use strict';
  DM.workspace.openNumericField = function (cfg) {
    var U = DM.utils, field = U.clone(cfg.field || {value: null, format: {kind: 'number', decimals: 2, currency: null}, bindingId: null}), closed = false;
    function n(tag, text, cls) { var e = document.createElement(tag); if (text) e.textContent = text; if (cls) e.className = cls; return e; }
    var overlay = n('div', null, 'dm-workspace-overlay'), form = n('form', null, 'dm-workspace-dialog dm-theme-dialog');
    form.setAttribute('role', 'dialog'); form.setAttribute('aria-modal', 'true'); form.setAttribute('aria-label', 'Champ numérique'); form.noValidate = true;
    var head = n('div', null, 'dm-workspace-dialog__head'); head.appendChild(n('h2', 'Champ numérique', 'dm-workspace-dialog__title')); form.appendChild(head);
    var body = n('div', null, 'dm-workspace-dialog__body'); form.appendChild(body);
    body.appendChild(n('p', 'Le nombre conserve sa valeur. Pourcentage : 12,5 devient 12,5 %. Points de base : 125 devient 125 pb. Aucun facteur implicite.'));
    function input(label, tag) { var l = n('label', label), e = n(tag || 'input', null, 'dm-ui-input'); e.setAttribute('aria-label', label); l.appendChild(e); body.appendChild(l); return e; }
    var value = input('Valeur brute (vide = manquante)'); value.value = field.value === null ? '' : String(field.value); value.disabled = !!field.bindingId;
    if (field.bindingId) body.appendChild(n('p', 'Champ relié : la valeur se met à jour depuis le panneau Données. Son format reste modifiable ici.'));
    var kind = input('Format numérique', 'select');
    [['number','Nombre'],['percent','Pourcentage'],['currency','Devise'],['bps','Points de base']].forEach(function (a) { var o = n('option', a[1]); o.value = a[0]; kind.appendChild(o); }); kind.value = field.format.kind;
    var decimals = input('Décimales'); decimals.type = 'number'; decimals.min = 0; decimals.max = 6; decimals.step = 1; decimals.value = field.format.decimals;
    var currency = input('Devise ISO (3 lettres)'); currency.maxLength = 3; currency.value = field.format.currency || 'EUR';
    var link = field.bindingId ? null : input('Préparer une liaison DataLoader pour ce champ'); if (link) link.type = 'checkbox';
    var preview = n('p'), status = n('p'); status.setAttribute('role','status'); body.appendChild(preview); body.appendChild(status);
    function canonical(raw) {
      var parts = raw.toLowerCase().replace(',', '.').split('e'), base = parts[0], negative = base[0] === '-', fraction = (base.split('.')[1] || '').length;
      var digits = base.replace(/^[+-]/, '').replace('.', '').replace(/^0+/, ''), exp = Number(parts[1] || 0) - fraction;
      if (!digits) return '0';
      while (digits.endsWith('0')) { digits = digits.slice(0, -1); exp++; }
      return (negative ? '-' : '') + digits + 'e' + exp;
    }
    function read(report) {
      var raw = value.value.trim(), val = field.value;
      if (!field.bindingId) {
        if (!raw) val = null;
        else if (!/^[+-]?(?:0|[1-9]\d*)(?:[.,]\d+)?(?:e[+-]?\d+)?$/i.test(raw) || !Number.isFinite(Number(raw.replace(',','.'))) || Math.abs(Number(raw.replace(',','.'))) > Number.MAX_SAFE_INTEGER) {
          if (report) status.textContent = 'Nombre invalide ou trop grand. Conservez les identifiants avec des zéros initiaux dans du texte.'; return null;
        } else {
          val = Number(raw.replace(',','.'));
          if (canonical(raw) !== canonical(String(val))) { if (report) status.textContent = 'Ce nombre serait arrondi à l’enregistrement. Réduisez sa précision ou conservez-le dans du texte.'; return null; }
        }
      }
      var d = Number(decimals.value), cur = kind.value === 'currency' ? currency.value.trim().toUpperCase() : null;
      if (!decimals.value.trim() || !Number.isInteger(d) || d < 0 || d > 6 || (cur !== null && !/^[A-Z]{3}$/.test(cur))) { if (report) status.textContent = 'Décimales : entier de 0 à 6 ; devise : 3 lettres.'; return null; }
      return {value: val, format: {kind: kind.value, decimals: d, currency: cur}, bindingId: field.bindingId};
    }
    function update() { currency.disabled = kind.value !== 'currency'; var f = read(false); preview.textContent = f ? 'Aperçu : ' + U.formatNumber(f.value, f.format) : 'Aperçu indisponible : vérifiez la saisie.'; status.textContent = ''; }
    [value, kind, decimals, currency].forEach(function (e) { e.oninput = update; e.onchange = update; });
    var foot = n('div', null, 'dm-workspace-dialog__foot'), cancel = n('button', 'Annuler', 'dm-ui-btn'), apply = n('button', cfg.field ? 'Appliquer' : 'Insérer le champ', 'dm-ui-btn dm-ui-btn--primary');
    cancel.type = 'button'; apply.type = 'submit'; foot.appendChild(cancel); foot.appendChild(apply); form.appendChild(foot);
    function close() { if (closed) return; closed = true; overlay.remove(); cfg.onClose(); }
    cancel.onclick = close;
    form.onsubmit = function (e) { e.preventDefault(); if (closed) return; var f = read(true); if (f && cfg.onApply(f, !!(link && link.checked))) close(); };
    form.onkeydown = function (e) { e.stopPropagation(); if (e.key === 'Escape') { e.preventDefault(); close(); }
      if (e.key === 'Tab') { var all = Array.prototype.slice.call(form.querySelectorAll('input,select,button')).filter(function (n) { return !n.disabled; }), i = all.indexOf(document.activeElement); e.preventDefault(); all[(i+(e.shiftKey?-1:1)+all.length)%all.length].focus(); }
    };
    overlay.appendChild(form); cfg.root.appendChild(overlay); update(); (value.disabled ? kind : value).focus();
  };
})(window.DeckMaker);
