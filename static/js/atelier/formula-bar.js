/* P6-07 : édition des valeurs existantes et bac à calcul explicite, non persistant.
   Le Workspace garde ses transactions et ses règles de saisie ; ce module ne possède aucun projet. */
(function (DM) {
  'use strict';
  function mount(host) {
    var bar = document.createElement('section');
    bar.className = 'dm-fx dm-fx--compact'; bar.setAttribute('aria-label', 'Barre de cellule et aperçu de calcul');
    bar.setAttribute('data-dm-ui-only', '');
    // Gabarit constant ; toutes les données et erreurs sont injectées par value/textContent.
    bar.innerHTML = '<div class="dm-fx__row"><output class="dm-fx__address" aria-label="Cellule active">—</output>' +
      '<span class="dm-fx__symbol" aria-hidden="true">fx</span><textarea class="dm-fx__input" rows="1" spellcheck="false" aria-label="Contenu de la cellule" placeholder="Sélectionnez une cellule de tableau"></textarea>' +
      '<button type="button" class="dm-fx__apply">Appliquer</button><button type="button" class="dm-fx__cancel" title="Annuler la saisie (Échap)">Annuler</button></div>' +
      '<div class="dm-fx__calculation" hidden><span>Calcul d’essai · non enregistré · références dans ce tableau · valeurs brutes</span>' +
      '<button type="button" class="dm-fx__calculate">Calculer l’aperçu</button>' +
      '<label>Affichage de l’aperçu <select class="dm-fx__format" aria-label="Affichage de l’aperçu"><option value="number">Nombre</option><option value="fraction">Pourcentage (fraction)</option></select></label>' +
      '<button type="button" class="dm-fx__pick">Choisir une cellule</button><button type="button" class="dm-fx__range">Choisir une plage</button>' +
      '<button type="button" class="dm-fx__keep">Garder l’essai en session</button></div>' +
      '<div class="dm-fx__session" hidden>Essais en mémoire · perdus après F5 · résultats visibles dans la barre uniquement <button type="button" class="dm-fx__forget">Oublier les essais</button></div>' +
      '<output class="dm-fx__message" role="status" aria-live="polite"></output>';
    var functionTools=document.createElement('div');functionTools.className='dm-fx__help';
    var chooseFunction=document.createElement('select');chooseFunction.setAttribute('aria-label','Insérer une fonction');
    var signatures={PERF_SOURCE:'PERF_SOURCE("1M") · associer une source dans Données',PERF:'PERF(fin;début)',SOMME:'SOMME(nombre ou plage;…)',MOYENNE:'MOYENNE(nombre ou plage;…)',MIN:'MIN(nombre ou plage;…)',MAX:'MAX(nombre ou plage;…)',NB:'NB(nombre ou plage;…)',ABS:'ABS(nombre)',ARRONDI:'ARRONDI(nombre;décimales)',SI:'SI(condition;si vrai;si faux)',SIERREUR:'SIERREUR(expression;repli)',SOMMEPROD:'SOMMEPROD(plage;plage;…)'};
    signatures.PERF_YTD='PERF_YTD() · source associée, du 31/12 précédent à aujourd’hui (Paris)';
    signatures.PERF_ANNUALISEE='PERF_ANNUALISEE(fin;début;jours) · ACT/365 ; moins de 365 jours : extrapolation';
    signatures.VOLATILITE='VOLATILITE(rendements;facteur annuel) · échantillon n−1, facteur explicite positif (ex. 260)';
    signatures.MAX_DRAWDOWN='MAX_DRAWDOWN(niveaux chronologiques) · premier niveau positif, résultat négatif ou nul';
    signatures.PERF_CUMULEE='PERF_CUMULEE(rendements) · fractions ≥ −1, composition géométrique';
    signatures.SHARPE='SHARPE(rendements;taux sans risque annuel effectif;facteur annuel) · échantillon n−1';
    signatures.CORRELATION='CORRELATION(rendements;rendements[;dates;dates]) · Pearson ; avec dates : intersection exacte';
    signatures.COVARIANCE='COVARIANCE(rendements;rendements[;dates;dates]) · échantillon n−1 ; avec dates : intersection exacte';
    signatures.BETA='BETA(rendements actif;rendements benchmark[;dates actif;dates benchmark]) · covariance / variance benchmark ; avec dates : intersection exacte';
    signatures.MOYENNE_PONDEREE='MOYENNE_PONDEREE(valeurs;poids) · poids ≥ 0, somme 1 sans normalisation';
    // P8-08 / E1 : signatures des fonctions du moteur encore absentes ci-dessus, reprises du cahier (PHASE6_SPEC_MOTEUR_FORMULES
    // § 9, n° 15, 22, 25 à 35) et alignées sur les arités du moteur (MEDIANE, ECARTYPE.STANDARD : 1 à 128 nombres ou plages).
    signatures.RENDEMENT_LOG='RENDEMENT_LOG(fin;début)';signatures.VARIATION='VARIATION(fin;début)';
    signatures.MEDIANE='MEDIANE(nombre ou plage;…)';signatures['ECARTYPE.STANDARD']='ECARTYPE.STANDARD(nombre ou plage;…)';signatures.RACINE='RACINE(x)';
    signatures.PUISSANCE='PUISSANCE(x;n)';signatures.LN='LN(x)';signatures.EXP='EXP(x)';signatures['NB.SI']='NB.SI(plage;critère)';
    signatures['SOMME.SI']='SOMME.SI(plage;critère;[somme])';signatures.RECHERCHEX='RECHERCHEX(clé;recherche;retour;[absent])';
    signatures.INDEX='INDEX(plage;ligne;[colonne])';signatures.EQUIV='EQUIV(clé;plage;[mode])';
    // E1 : menu « Insérer une fonction » = toutes les fonctions du moteur (DM.formulaFunctions.names) qui ont une signature :
    // 35 aujourd'hui, ordre existant conservé, aucune liste parallèle.
    var engineNames=DM.formulaFunctions&&DM.formulaFunctions.names||Object.keys(signatures);
    chooseFunction.appendChild(new Option('Insérer une fonction',''));
    Object.keys(signatures).filter(function(name){return engineNames.indexOf(name)>=0;}).forEach(function(name){chooseFunction.appendChild(new Option(name,name));});
    var functionHelp=document.createElement('span');functionTools.appendChild(chooseFunction);functionTools.appendChild(functionHelp);bar.appendChild(functionTools);
    var tip=document.createElement('div');tip.className='dm-fx__tip';tip.setAttribute('role','tooltip');tip.hidden=true;bar.appendChild(tip);
    // P11-03 : liste d'autocomplétion des fonctions et infobulle descriptive latérale (référence ergonomique : Excel).
    var acBox=document.createElement('div');acBox.className='dm-fx__ac';acBox.setAttribute('role','listbox');acBox.setAttribute('aria-label','Fonctions proposées');acBox.hidden=true;bar.appendChild(acBox);
    var acDesc=document.createElement('div');acDesc.className='dm-fx__ac-desc';acDesc.setAttribute('role','tooltip');acDesc.hidden=true;bar.appendChild(acDesc);
    host.main.prepend(bar);   // PATCH 1 : visibilité (et rangée de grille) posée par show(), jamais en permanence
    var input = bar.querySelector('textarea'), address = bar.querySelector('.dm-fx__address');
    var apply = bar.querySelector('.dm-fx__apply'), cancel = bar.querySelector('.dm-fx__cancel');
    var calculate = bar.querySelector('.dm-fx__calculate'), calculation = bar.querySelector('.dm-fx__calculation');
    var message = bar.querySelector('.dm-fx__message');
    var display = bar.querySelector('.dm-fx__format'), sessionNotice = bar.querySelector('.dm-fx__session');
    var keep = bar.querySelector('.dm-fx__keep'), pick = bar.querySelector('.dm-fx__pick'), range = bar.querySelector('.dm-fx__range');
    var context = null, dirty = false, signature = null, previewed = false;
    var trials = Object.create(null), shape = null, picking = null;
    var listeners = [];
    function on(node, event, fn) { node.addEventListener(event, fn); listeners.push(function () { node.removeEventListener(event, fn); }); }
    function formulaMode() { return input.value.charAt(0) === '='; }
    // Mode Calcul (assistance d'interface) : la barre reste l'unique éditeur ; la cellule cible ne change pas pendant la saisie.
    function calcOn() { return !!(host.calc && host.calc()); }
    function editing() { return !!(context && !context.blocked && formulaMode() && (dirty || document.activeElement === input)); }
    var REF = /"(?:[^"]|"")*"|\$?([A-Za-z]{1,4})\$?([1-9]\d{0,6})(?:\s*:\s*\$?([A-Za-z]{1,4})\$?([1-9]\d{0,6}))?/g, painted = [], drag = null;
    function colIndex(name) { var n = 0; name = name.toUpperCase(); for (var i = 0; i < name.length; i++) n = n * 26 + name.charCodeAt(i) - 64; return n - 1; }
    function tableNode() { return context && host.slide && host.slide.querySelector('[data-dm-element-id="' + CSS.escape(context.elementId) + '"]'); }
    function cellNodeAt(table, ri, ci) {
      var row = context.rows[ri], col = context.columns[ci];
      if (!table || !row || !col) return null;
      return table.querySelector(row.rowKey === '@header' ? 'th[data-dm-col="' + CSS.escape(col.columnKey) + '"]'
        : 'td[data-dm-row="' + CSS.escape(row.rowKey) + '"][data-dm-col="' + CSS.escape(col.columnKey) + '"]');
    }
    function cellIndex(cell) {
      var rowKey = cell.getAttribute('data-dm-row') || '@header', colKey = cell.getAttribute('data-dm-col');
      var r = context.rows.findIndex(function (row) { return row.rowKey === rowKey; });
      var c = context.columns.findIndex(function (column) { return column.columnKey === colKey; });
      return r < 0 || c < 0 ? null : { r: r, c: c };
    }
    /** Repères d'interface : cellule cible et références de la formule en cours (classes retirées hors saisie). */
    function paintRefs(inCell) {   // inCell : formule en cours d'édition dans la cellule (contexte prêté par mirror)
      painted.forEach(function (n) { n.classList.remove('dm-fx-target', 'dm-fx-ref', 'dm-fx-ref--0', 'dm-fx-ref--1', 'dm-fx-ref--2', 'dm-fx-ref--nav'); });
      painted = [];
      if (!(inCell === true ? context && formulaMode() : editing())) return;   // P11-04 : repères aussi en Calcul OFF (formule en cours)
      var table = tableNode();
      if (!table) return;
      function mark(n, classes) { if (n) { classes.forEach(function (c) { n.classList.add(c); }); painted.push(n); } }
      var target = context.rows.findIndex(function (row) { return row.rowKey === (context.ref.row === null ? '@header' : context.ref.row); });
      mark(cellNodeAt(table, target, context.columns.findIndex(function (c) { return c.columnKey === context.ref.col; })), ['dm-fx-target']);
      var k = 0, budget = 400;
      input.value.replace(REF, function (text, c1, r1, c2, r2) {
        if (text.charAt(0) === '"') return text;
        var a = { r: +r1 - 1, c: colIndex(c1) }, b = c2 ? { r: +r2 - 1, c: colIndex(c2) } : a, classes = ['dm-fx-ref', 'dm-fx-ref--' + (k++ % 3)];
        for (var r = Math.min(a.r, b.r); r <= Math.max(a.r, b.r) && budget > 0; r++)
          for (var c = Math.min(a.c, b.c); c <= Math.max(a.c, b.c) && budget > 0; c++) { budget--; mark(cellNodeAt(table, r, c), classes); }
        return text;
      });
      var nr = nav && nav.ref;   // P11-04 : référence en cours de pointage (contour plein)
      if (nr && input.value.slice(nr.start, nr.end) === nr.text)
        for (var r2 = Math.min(nr.anchor.r, nr.active.r); r2 <= Math.max(nr.anchor.r, nr.active.r); r2++)
          for (var c2 = Math.min(nr.anchor.c, nr.active.c); c2 <= Math.max(nr.anchor.c, nr.active.c); c2++) mark(cellNodeAt(table, r2, c2), ['dm-fx-ref--nav']);
    }
    /* P11-04 : navigation au clavier pendant la saisie d'une formule (référence Excel), barre fx et cellule (même logique).
       États : « pointage » (flèches = sélection d'une référence) et « édition » (flèches = curseur), F2 bascule.
       Une nouvelle formule (« = » seul) commence en pointage ; une formule existante (F2, double-clic) en édition.
       Pointage : une flèche insère au curseur, après « = ( ; , + - * / ^ & < > : », l'adresse de la cellule voisine de la
       DESTINATION, puis chaque flèche REMPLACE cette référence (jamais d'accumulation) ; Maj + flèche étend ou réduit une
       plage (ancre fixe, écrite coin haut-gauche:coin bas-droit). Toute autre frappe fige la référence. Bornes : le tableau
       en cours (aucune référence hors tableau). Aucun accès au modèle : seul le brouillon change, par le chemin de saisie. */
    var nav = null, navApplying = false, NAV_DIR = { ArrowUp: [-1, 0], ArrowDown: [1, 0], ArrowLeft: [0, -1], ArrowRight: [0, 1] };
    function navStart(text, cell) { nav = { mode: /^=./.test(String(text || '')) ? 'edit' : 'point', ref: null, cell: !!cell }; }
    function navAddress(a, b) {
      var lo = { r: Math.min(a.r, b.r), c: Math.min(a.c, b.c) }, hi = { r: Math.max(a.r, b.r), c: Math.max(a.c, b.c) };
      var A = DM.formulaPreview.address(lo.r, lo.c);
      return lo.r === hi.r && lo.c === hi.c ? A : A + ':' + DM.formulaPreview.address(hi.r, hi.c);
    }
    function navKey(event, cellArgs) {
      if (event.isComposing || event.altKey || event.ctrlKey || event.metaKey) return false;
      var text = cellArgs ? cellArgs.text : input.value;
      if (event.key === 'F2' && !event.shiftKey && formule(text)) {   // V140 : texte ordinaire → F2 historique (aucun effet)
        if (!nav || !!nav.cell !== !!cellArgs) navStart(text, cellArgs);
        nav.mode = nav.mode === 'edit' ? 'point' : 'edit'; nav.ref = null;
        say(nav.mode === 'point' ? 'Pointage : les flèches choisissent une cellule à insérer (F2 : déplacer le curseur).' : 'Édition : les flèches déplacent le curseur (F2 : choisir une cellule).', false, true);
        event.preventDefault(); event.stopPropagation(); return true;
      }
      var d = NAV_DIR[event.key];
      if (!d) return false;
      if (!nav || !!nav.cell !== !!cellArgs) navStart(text, cellArgs);
      var ctx = cellArgs ? host.cellContext && host.cellContext() : context;
      var caret = cellArgs ? cellArgs.caret : (input.selectionStart === input.selectionEnd ? input.selectionStart : null);
      if (nav.mode !== 'point' || !ctx || ctx.blocked || !formule(text) || caret === null || caret === undefined) return false;
      if (inQuotes(text, caret)) return false;   // V140 (D1) : dans une chaîne, flèches = curseur / sélection de texte, jamais de référence
      var r = nav.ref, cont = r && caret === r.end && text.slice(r.start, r.end) === r.text;
      if (!cont) {
        if (!/[=(;,+\-*\/^&<>:]\s*$/.test(text.slice(0, caret)) || !/^\s*($|[);,+\-*\/^&<>=:])/.test(text.slice(caret))) return false;   // point d'insertion (après opérateur, en fin de saisie ou avant « ) ; » ou un opérateur) ; sinon curseur seulement
        var dr = ctx.rows.findIndex(function (row) { return row.rowKey === (ctx.ref.row === null ? '@header' : ctx.ref.row); });
        var dc = ctx.columns.findIndex(function (c) { return c.columnKey === ctx.ref.col; });
        if (dr < 0 || dc < 0) return false;
        r = { start: caret, end: caret, anchor: { r: dr, c: dc }, active: { r: dr, c: dc }, text: '' };
      }
      var active = { r: Math.max(0, Math.min(ctx.rows.length - 1, r.active.r + d[0])), c: Math.max(0, Math.min(ctx.columns.length - 1, r.active.c + d[1])) };
      var anchor = event.shiftKey && cont ? r.anchor : active;   // première flèche : cellule simple, Maj ensuite : plage
      var ins = navAddress(anchor, active), out = text.slice(0, r.start) + ins + text.slice(r.end), pos = r.start + ins.length;
      nav.ref = { start: r.start, end: pos, anchor: anchor, active: active, text: ins };
      navApplying = true;
      try {
        if (cellArgs) { if (host.cellInsert) host.cellInsert(out, pos); }
        else { input.value = out; input.setSelectionRange(pos, pos); input.dispatchEvent(new Event('input', { bubbles: true })); }
      } finally { navApplying = false; }
      event.preventDefault(); event.stopPropagation();
      return true;
    }
    /** Remplace exactement [start, end) du brouillon et replace le curseur juste après le texte inséré. */
    function insertAt(start, end, text) {
      input.value = input.value.slice(0, start) + text + input.value.slice(end);
      dirty = true; previewed = false; controls(); preview();
      input.focus(); input.setSelectionRange(start + text.length, start + text.length);
      paintRefs(); tipFromInput();
      say('Référence insérée · Entrée enregistre la formule, Échap annule la saisie.');
    }
    // Barre compacte : les consignes restent lues par les lecteurs d'écran ; seules les erreurs (et un résultat d'aperçu) s'affichent.
    function say(text, error, shown) {
      if(!error&&formulaMode()&&/\bPERF_ANNUALISEE\s*\(/i.test(input.value.replace(/"(?:[^"]|"")*"/g,''))){
        text='Annualisation ACT/365 · extrapolation si durée <365 j.'+(text?' · '+text:'');shown=true;
      }
      if(!error&&formulaMode()&&/\bSHARPE\s*\(/i.test(input.value.replace(/"(?:[^"]|"")*"/g,''))){
        var parsed=DM.formulaPreview.parse(input.value,{functions:true}),short=false;
        function inspect(n){if(!n)return;if(n.kind==='call'){
          var r=n.args[0];if(n.name==='SHARPE'&&r&&r.kind==='range'){
            var count=(Math.abs(r.first.row-r.last.row)+1)*(Math.abs(r.first.col-r.last.col)+1);if(count>=2&&count<30)short=true;
          }n.args.forEach(inspect);
        }else if(n.kind==='binary'){inspect(n.left);inspect(n.right);}else if(n.value&&typeof n.value==='object')inspect(n.value);}
        if(parsed.ok)inspect(parsed.value);
        if(short){text='SHARPE : plage de moins de 30 observations · estimation fragile.'+(text?' · '+text:'');shown=true;}
      }
      // P7-14 A-ALIGN (D2/D4) : avertissements non bloquants rendus par le moteur lui-même (aucun second calcul des règles).
      if(!error&&formulaMode()&&context&&context.persistent&&/\b(BETA|CORRELATION|COVARIANCE)\s*\(/i.test(input.value.replace(/"(?:[^"]|"")*"/g,''))){
        var notes=[];
        try{DM.formulaPreview.calculate(input.value,function(ref){var row=context.rows[ref.row],col=context.columns[ref.col];if(!row||!col)return undefined;var cell=row.cells[col.columnKey];return cell?cell.value:undefined;},
          {functions:true,source:context.source,notice:function(t){if(notes.indexOf(t)<0)notes.push(t);},
           format:function(ref){var row=context.rows[ref.row],col=context.columns[ref.col];return row&&col?((context.cellStyles[row.rowKey]||{})[col.columnKey]||{}).format||(context.columnStyles[col.columnKey]||{}).format||null:null;}});}catch(e){notes=[];}
        if(notes.length){text=notes.join(' · ')+(text?' · '+text:'');shown=true;}
      }
      message.textContent = text || ''; message.title = text || '';
      message.classList.toggle('dm-fx__message--error', !!error); message.classList.toggle('dm-fx__message--shown', !!(error || shown));
    }
    function controls() {
      var formula = formulaMode();
      calculation.hidden = !context || !formula;
      apply.textContent = formula && context && context.persistent ? 'Enregistrer la formule' : formula ? 'Garder comme texte' : 'Appliquer';
      apply.disabled = !context || !!context.blocked || !dirty || (formula && !context.persistent && context.literalFormat !== 'text');
      apply.title = formula && context && !context.persistent && context.literalFormat !== 'text' ? 'Choisissez le format Texte dans le ruban pour conserver ce texte.' : '';
      cancel.disabled = !context || (!dirty && !previewed);
      calculate.disabled = !context || !!context.blocked;
      keep.hidden = !!(context && context.persistent);
      keep.disabled = calculate.disabled;
      pick.disabled = range.disabled = calculate.disabled;
      sessionNotice.hidden = !Object.keys(trials).length;
      pick.setAttribute('aria-pressed', String(!!picking && picking.mode === 'cell'));
      range.setAttribute('aria-pressed', String(!!picking && picking.mode === 'range'));
      functionTools.hidden=!(context&&context.persistent&&!context.blocked);
      calculation.querySelector('span').textContent=context&&context.persistent?'Aperçu facultatif · Entrée ou Enregistrer la formule valide le calcul et ses dépendances.':'Calcul d’essai · non enregistré · références dans ce tableau · valeurs brutes';
    }
    /** P8-08 : fonction (connue du moteur) dont on saisit les arguments au curseur, et rang de l'argument ; null sinon. */
    function callAt(text, caret) {
      var s = String(text).slice(0, caret), stack = [], i = 1, m;
      if (s.charAt(0) !== '=') return null;
      while (i < s.length) {
        var ch = s.charAt(i);
        if (ch === '"') {   // texte entre guillemets (« "" » = guillemet) : ses « ; » et « ( » ne comptent pas
          var j = i + 1;
          while (j < s.length && (s.charAt(j) !== '"' || s.charAt(j + 1) === '"')) j += s.charAt(j) === '"' ? 2 : 1;
          if (j >= s.length) break;   // curseur dans le texte : l'argument en cours reste celui du texte
          i = j + 1; continue;
        }
        if (!/[A-Za-z0-9_.$]/.test(s.charAt(i - 1)) && (m = /^([A-Za-z_][A-Za-z0-9_.]*)\s*\(/.exec(s.slice(i)))) { stack.push({ name: m[1].toUpperCase(), arg: 0 }); i += m[0].length; continue; }
        if (ch === '(') stack.push(null); else if (ch === ')') stack.pop(); else if (ch === ';' && stack[stack.length - 1]) stack[stack.length - 1].arg++;
        i++;
      }
      for (var k = stack.length - 1; k >= 0; k--) if (stack[k]) return stack[k];
      return null;
    }
    function hideTip() { tip.hidden = true; }
    /** P8-08 : aide contextuelle sous la zone de saisie (rect), jamais sur elle : nom, syntaxe, argument courant en gras.
     *  Lecture seule : la formule saisie n'est jamais modifiée. */
    function showTip(text, caret, rect) {
      var names = DM.formulaFunctions && DM.formulaFunctions.names || [];
      var call = rect && DM.calculationModel && DM.calculationModel.enabled() ? callAt(text, caret === null || caret === undefined ? String(text).length : caret) : null;
      var sig = call && names.indexOf(call.name) >= 0 && signatures[call.name];
      if (!sig) { hideTip(); return; }
      var cut = sig.indexOf(' · '), head = cut < 0 ? sig : sig.slice(0, cut), open = head.indexOf('('), close = head.lastIndexOf(')');
      var params = [];
      head.slice(open + 1, close).split(';').forEach(function (p) { if (params.length && /\[$/.test(params[params.length - 1])) { params[params.length - 1] = params[params.length - 1].slice(0, -1); p = '[' + p; } params.push(p); });
      var on = Math.min(call.arg, params.length - 1);   // au-delà : dernier paramètre (« … » répétable)
      function span(cls, text) { var n = document.createElement('span'); n.className = cls; n.textContent = text; tip.appendChild(n); return n; }
      tip.textContent = '';
      span('dm-fx__tip-name', head.slice(0, open)); tip.appendChild(document.createTextNode('('));
      params.forEach(function (p, i) { if (i) tip.appendChild(document.createTextNode(';')); span(i === on ? 'dm-fx__tip-arg dm-fx__tip-arg--on' : 'dm-fx__tip-arg', p); });
      tip.appendChild(document.createTextNode(')'));
      if (cut >= 0) span('dm-fx__tip-note', sig.slice(cut + 3));
      tip.hidden = false;
      tip.style.left = '0px'; tip.style.top = '0px';   // position fixe, corrigée par rapport au bloc conteneur réel
      var o = tip.getBoundingClientRect();
      tip.style.left = Math.round(rect.left - o.left) + 'px'; tip.style.top = Math.round(rect.bottom + 4 - o.top) + 'px';
    }
    function tipFromInput() {
      if (context && !context.blocked && context.persistent && document.activeElement === input) {
        showTip(input.value, input.selectionStart, input.getBoundingClientRect());
        acUpdate(input.value, input.selectionStart === input.selectionEnd ? input.selectionStart : -1, input.getBoundingClientRect(), false);   // sélection : aucune proposition
      } else { hideTip(); if (!ac || !ac.cell) acClose(); }
    }
    /* P11-03 : autocomplétion des fonctions, au curseur, dans la barre et dans la cellule (miroir P8-07).
       Catalogue unique : DM.formulaFunctions.names (moteur) ayant une signature (aide P8-08), descriptions du même catalogue.
       Même condition d'activation que l'aide à la syntaxe (moteur de calcul disponible). Lecture seule : seule l'insertion
       choisie modifie le brouillon, jamais le projet ; la validation reste celle de l'édition (Entrée, Tab menu fermé).
       Priorités clavier, menu ouvert : ↑ ↓ = proposition ; Entrée / Tab = insérer « NOM( » ; Échap = fermer le menu
       (brouillon conservé, second Échap = annuler l'édition) ; ← → Début Fin = curseur (menu fermé). Menu fermé : inchangé. */
    var ac = null, acQuiet = null;
    function acNames() { var eng = DM.formulaFunctions && DM.formulaFunctions.names || []; return eng.filter(function (n) { return !!signatures[n]; }); }
    /** V136 : token COMPLET autour du curseur (début, curseur, fin) ; le filtrage n'utilise que la partie avant le curseur,
     *  l'insertion remplace le token entier (D1). Grammaire du moteur (formula-preview) : une référence A1 — « $ » facultatifs,
     *  1 à 4 lettres, ligne 1 à 7 chiffres — est lue AVANT un nom de fonction ; un token qui en commence une, contient « $ »
     *  ou suit « : » (plage) n'est jamais un nom de fonction (D2). Jamais dans un texte "…", ni sans « = ». */
    var AC_CHAR = /[A-Za-z0-9_.$]/, AC_NAME = /^[A-Za-z_][A-Za-z0-9_.]*$/, AC_REF = /^\$?[A-Za-z]{1,4}\$?[1-9]\d{0,6}/;
    /** V140 : curseur dans une chaîne "…" (grammaire du moteur : « "" » = guillemet, parité inchangée). Partagé P11-03 / P11-04. */
    function inQuotes(text, caret) { var s = String(text), q = false; for (var i = 1; i < caret; i++) if (s.charAt(i) === '"') q = !q; return q; }
    function acToken(text, caret) {
      var s = String(text), start = caret, end = caret;
      if (s.charAt(0) !== '=' || !(caret >= 1)) return null;
      if (inQuotes(s, caret)) return null;
      while (start > 1 && AC_CHAR.test(s.charAt(start - 1))) start--;
      while (end < s.length && AC_CHAR.test(s.charAt(end))) end++;
      var token = s.slice(start, end), prefix = s.slice(start, caret).toUpperCase();
      if (!prefix || !AC_NAME.test(token) || AC_REF.test(token) || s.charAt(start - 1) === ':') return null;
      return { start: start, caret: caret, end: end, prefix: prefix };
    }
    function acPlace(node, left, top) {   // position fixe corrigée par rapport au bloc conteneur réel (comme showTip)
      node.style.left = '0px'; node.style.top = '0px';
      var o = node.getBoundingClientRect();
      node.style.left = Math.round(left - o.left) + 'px'; node.style.top = Math.round(top - o.top) + 'px';
    }
    function acClose() { ac = null; acBox.hidden = true; acDesc.hidden = true; acBox.textContent = ''; }
    function acUpdate(text, caret, rect, cell) {
      if (caret === null || caret === undefined) caret = String(text).length;
      var key = String(text) + '|' + caret;
      if (acQuiet !== null && acQuiet !== key) acQuiet = null;
      var blocked = cell ? !!(host.cellBlocked && host.cellBlocked()) : !!(context && context.blocked);   // V136 : protections existantes respectées
      var t = rect && !blocked && DM.calculationModel && DM.calculationModel.enabled() && acQuiet === null ? acToken(text, caret) : null;
      var items = t ? acNames().filter(function (n) { return n.indexOf(t.prefix) === 0; }) : [];
      if (!items.length) { acClose(); return; }
      var on = ac && ac.start === t.start && ac.prefix === t.prefix ? Math.min(ac.on, items.length - 1) : 0;
      ac = { items: items, on: on, start: t.start, caret: t.caret, end: t.end, prefix: t.prefix, cell: !!cell, text: String(text), rect: rect };
      acRender();
    }
    function acRender() {
      acBox.textContent = '';
      ac.items.forEach(function (n, i) {
        var o = document.createElement('div');
        o.className = 'dm-fx__ac-item' + (i === ac.on ? ' dm-fx__ac-item--on' : '');
        o.setAttribute('role', 'option'); o.setAttribute('aria-selected', String(i === ac.on)); o.setAttribute('data-name', n);
        var ic = document.createElement('span'); ic.className = 'dm-fx__ac-icon'; ic.textContent = 'fx'; o.appendChild(ic);
        o.appendChild(document.createTextNode(n));
        acBox.appendChild(o);
      });
      hideTip();   // menu ouvert : l'aide à la syntaxe reprend après l'insertion
      acBox.hidden = false;
      var b = acBox.getBoundingClientRect(), top = ac.rect.bottom + 2;
      if (top + b.height > window.innerHeight - 4) top = Math.max(4, ac.rect.top - 2 - b.height);   // jamais coupé en bas
      acPlace(acBox, Math.max(4, Math.min(ac.rect.left, window.innerWidth - b.width - 4)), top);
      acDescribe();
    }
    function acDescribe() {
      var item = acBox.children[ac.on], name = ac.items[ac.on], sig = signatures[name] || name, cut = sig.indexOf(' · ');
      var d = DM.formulaFunctions && DM.formulaFunctions.descriptions && DM.formulaFunctions.descriptions[name] || '';
      acDesc.textContent = '';
      var h = document.createElement('span'); h.className = 'dm-fx__ac-proto'; h.textContent = cut < 0 ? sig : sig.slice(0, cut); acDesc.appendChild(h);
      if (d) { var p = document.createElement('span'); p.className = 'dm-fx__ac-text'; p.textContent = d; acDesc.appendChild(p); }
      if (cut >= 0) { var n2 = document.createElement('span'); n2.className = 'dm-fx__ac-note'; n2.textContent = sig.slice(cut + 3); acDesc.appendChild(n2); }
      acDesc.hidden = false;
      var r = item.getBoundingClientRect(), b = acBox.getBoundingClientRect(), w = acDesc.getBoundingClientRect().width;
      var left = b.right + 6 + w <= window.innerWidth - 4 ? b.right + 6 : Math.max(4, b.left - 6 - w);   // à droite, sinon à gauche
      acPlace(acDesc, left, r.top);
      item.scrollIntoView({ block: 'nearest' });
    }
    function acChoose(i) {
      var now = ac.cell ? mirrored && mirrored.text : input.value;
      if (now !== ac.text) { acClose(); return; }   // V136 : proposition obsolète (brouillon changé) : jamais appliquée
      var name = ac.items[i], text = ac.text, next = text.charAt(ac.end), ins = next === '(' ? name : name + '(';
      var out = text.slice(0, ac.start) + ins + text.slice(ac.end), caret = ac.start + name.length + 1;   // après « ( » (ajoutée ou existante)
      var cell = ac.cell;
      acClose();
      if (cell) { if (host.cellInsert) host.cellInsert(out, caret); return; }
      input.value = out; input.setSelectionRange(caret, caret);
      input.dispatchEvent(new Event('input', { bubbles: true }));   // même chemin qu'une frappe : brouillon, aperçu, aide
    }
    function acKey(event) {
      if (!ac || acBox.hidden) return false;
      var k = event.key;
      if (k === 'ArrowDown' || k === 'ArrowUp') {
        ac.on = (ac.on + (k === 'ArrowDown' ? 1 : ac.items.length - 1)) % ac.items.length;
        acRender();
      } else if ((k === 'Enter' && !event.shiftKey && !event.ctrlKey && !event.metaKey) || (k === 'Tab' && !event.shiftKey)) acChoose(ac.on);
      else if (k === 'Escape') { acQuiet = ac.text + '|' + ac.caret; acClose(); }   // position réelle du curseur (token au milieu)
      else { if (/^(ArrowLeft|ArrowRight|Home|End|PageUp|PageDown)$/.test(k)) acClose(); return false; }
      event.preventDefault(); event.stopPropagation();
      return true;
    }
    on(acBox, 'mousedown', function (e) {   // la souris ne prend jamais le focus de la saisie (barre ou cellule)
      e.preventDefault(); e.stopPropagation();
      var it = e.target.closest && e.target.closest('.dm-fx__ac-item');
      if (it && ac) acChoose(Array.prototype.indexOf.call(acBox.children, it));
    });
    on(acBox, 'pointerdown', function (e) { e.stopPropagation(); });   // écouteurs retirés par destroy()
    on(acBox, 'mouseover', function (e) {
      var it = e.target.closest && e.target.closest('.dm-fx__ac-item'), i = it ? Array.prototype.indexOf.call(acBox.children, it) : -1;
      if (ac && i >= 0 && i !== ac.on) { ac.on = i; acRender(); }
    });
    /** P8-07 : reflet, en lecture seule, de la saisie directe dans une cellule ; null rend la barre à la cellule active.
     *  P8-08 : caret et rect (cellule en édition) placent l'aide aux fonctions sous la cellule. */
    var mirrored = null;
    /** PATCH 1 (Phase 10) : barre affichée seulement quand une cellule peut y être consultée ou éditée, c'est-à-dire quand le
     *  Workspace fournit un contexte de cellule (host.context : une seule cellule active d'un seul tableau) ou qu'une saisie
     *  dans une cellule est reflétée (mirror). Aucun état propre : la règle est recalculée à chaque sync() / mirror(), points
     *  d'entrée déjà appelés à chaque sélection, rendu, mode Calcul, début et fin d'édition. Masquée = display:none et grille
     *  sans rangée fx (aucune hauteur) ; le brouillon, les écouteurs et le DOM sont conservés.
     *  Afficher ou masquer la barre déplace le canevas (la slide est recadrée) : pendant un geste du pointeur dans le Workspace
     *  puis pendant la fenêtre du double-clic, le changement est reporté pour que le second clic d'un double-clic (réédition
     *  d'une cellule, objet) et un glisser touchent toujours l'élément visé. Hors geste (clavier, démarrage) : immédiat.
     *  Pendant le report, la barre porte data-dm-fx-attente. */
    var shown = null, wanted = null, pointerDown = false, lastUp = -Infinity, settle = 0, destroyed = false, DOUBLE_CLIC_MS = 500;
    function applyShow(on) {
      clearTimeout(settle); settle = 0; bar.removeAttribute('data-dm-fx-attente');
      if (on === shown) return;
      shown = on;
      bar.hidden = !on;
      host.main.classList.toggle('dm-workspace-main--fx', on);
      if (!on) hideTip();
    }
    function deferShow() {
      clearTimeout(settle); settle = 0;
      if (wanted === shown) { bar.removeAttribute('data-dm-fx-attente'); return; }
      bar.setAttribute('data-dm-fx-attente', '');
      if (!pointerDown) settle = setTimeout(function () { applyShow(wanted); }, Math.max(0, DOUBLE_CLIC_MS - (Date.now() - lastUp)));
    }
    function show(on) {
      if (destroyed) return;
      wanted = on;
      if (shown === null || (!pointerDown && Date.now() - lastUp >= DOUBLE_CLIC_MS)) applyShow(on); else deferShow();
    }
    /** Saisie clavier : termine la fenêtre du geste ; l'état voulu est appliqué avant que la touche n'ouvre une édition. */
    function settleNow() { if (pointerDown) return; lastUp = -Infinity; if (settle || bar.hasAttribute('data-dm-fx-attente')) applyShow(wanted); }
    function listen(target, type, fn) { target.addEventListener(type, fn, true); listeners.push(function () { target.removeEventListener(type, fn, true); }); }
    listen(host.main, 'pointerdown', function () { pointerDown = true; if (settle) deferShow(); });
    ['pointerup', 'pointercancel', 'blur'].forEach(function (type) {   // fenêtre : un glisser relâché hors du Workspace termine aussi le geste
      listen(window, type, function () { if (!pointerDown) return; pointerDown = false; lastUp = Date.now(); deferShow(); });
    });
    listen(window, 'keydown', function (e) { if (!/^(Shift|Control|Alt|AltGraph|Meta|CapsLock)$/.test(e.key)) settleNow(); });
    listeners.push(function () { destroyed = true; clearTimeout(settle); settle = 0; bar.removeAttribute('data-dm-fx-attente'); });
    /** P11-23 (matrice validée) : Calcul ON → barre permanente ; Calcul OFF → seulement pendant une formule en cours :
     *  saisie dans la cellule commençant par « = » (F2 sur une formule compris), brouillon « = » de la barre, ou barre
     *  ouverte explicitement (focus, begin). Une simple sélection, même d'une cellule à formule, ne l'affiche jamais. */
    function formule(t) { return /^\s*=/.test(String(t || '')); }
    function voulu() { return calcOn() || !!(mirrored && formule(mirrored.text)) || (dirty && formule(input.value)) || document.activeElement === input; }
    function showMirror() { show(voulu()); input.value = mirrored.text; address.textContent = mirrored.at || '—'; input.disabled = false; input.readOnly = true; }
    function mirror(text, at, caret, rect, ctx) {
      if (text === null || text === undefined) { mirrored = null; nav = null; hideTip(); acClose(); signature = null; sync(); return; }
      if (!mirrored || !nav || !nav.cell) navStart(text, true); else if (!navApplying && String(text) !== mirrored.text) { nav.ref = null; if (String(text) === '=') nav.mode = 'point'; }   // V140 (D2) : remplacement complet   // P11-04 : frappe (texte changé) = référence figée ; simple déplacement du curseur : conservée
      mirrored = { text: String(text), at: at }; showMirror(); showTip(mirrored.text, caret, rect); acUpdate(mirrored.text, caret, rect, true);   // P11-03
      // Mode Calcul : mêmes repères de références que pendant une saisie dans la barre (contexte prêté le temps du dessin)
      var saved = context; context = ctx || null;
      try { paintRefs(true); } finally { context = saved; }
    }
    /** P8-07 : le brouillon de la barre s'affiche dans la cellule cible (affichage seul ; rien n'est écrit). Seulement
     *  quand la saisie sera enregistrée (persistent) : un calcul d'essai P6-07 ne touche jamais la cellule. */
    function preview() { if (host.preview) host.preview(context && context.persistent && !context.blocked && dirty ? context : null, input.value); }
    function sync() {
      var next = host.context(), sig = next && next.signature;
      if (!next && mirrored) { context = null; signature = null; showMirror(); controls(); return; }   // édition dans la cellule
      if (!next || next.trialShape !== shape) { trials = Object.create(null); shape = next && next.trialShape; }
      if (sig !== signature || !next) {
        if (host.preview) host.preview(null);
        hideTip();
        context = next; signature = sig; dirty = false; previewed = false;
        picking = null; nav = null;
        input.value = next && trials[next.address] || (next && next.value !== null && next.value !== undefined ? String(next.value) : '');
        say(next && next.blocked || '');
        if(next && next.formula && !next.blocked) say(next.formula.error || 'Formule enregistrée · recalcul automatique des dépendances.');
        if (next && trials[next.address] && !next.blocked) run(false);
      } else context = next;
      paintRefs();
      address.textContent = next ? next.address : '—';
      address.title = next ? next.address + (next.selectionCount > 1 ? ' · cellule active uniquement (' + next.selectionCount + ' sélectionnées)' : '') : 'Aucune cellule active';
      input.disabled = !next;
      input.readOnly = !!(next && next.blocked);
      input.title = next && next.blocked || (next && next.persistent?'Valeur brute ou formule · Entrée enregistre':'Valeur brute · Entrée applique · = ouvre un calcul d’essai');
      controls();
      show(voulu());
    }
    function current() {
      var next = host.context();
      if (!context || !next || next.signature !== signature) {
        sync(); say('La cellule ou le tableau a changé. Recommencez la saisie.', true); return false;
      }
      if (next.blocked) { say(next.blocked, true); return false; }
      return true;
    }
    function reset() { signature = null; sync(); if (host.focus) host.focus(); }
    function commit(move) {
      if (!current()) return false;
      if (!dirty) { if (move) host.navigate(move[0], move[1]); else if (host.focus) host.focus(); return true; }
      if (formulaMode() && context.persistent && DM.formulaPreview) {   // syntaxe invalide : rien n'est écrit, le brouillon reste
        var parsed = DM.formulaPreview.parse(input.value, { functions: true });
        if (!parsed.ok) { say('Formule invalide : ' + (parsed.error && parsed.error.message || 'syntaxe incorrecte') + ' Corrigez-la ou Échap pour annuler.', true); input.focus(); return false; }
      }
      var result = host.apply(context, input.value, { percentFraction: display.value === 'fraction' });
      if (!result || !result.ok) { say(result && result.error && result.error.message || 'Saisie refusée.', true); return false; }
      delete trials[context.address]; signature = null; sync();
      if (move) host.navigate(move[0], move[1]);
      else if (host.focus) host.focus();
      return true;
    }
    on(input, 'focus', function () { if (!nav || nav.cell) navStart(input.value, false); paintRefs(); tipFromInput(); });
    on(input, 'blur', function () { setTimeout(function () { paintRefs(); if (document.activeElement !== input && !mirrored) { hideTip(); acClose(); } if (!destroyed && !mirrored) show(voulu()); }, 0); });   // P11-23 : fin d'édition dans la barre (Entrée, Échap) → règle réévaluée   // un clic de référence rend aussitôt le focus
    on(input, 'keyup', tipFromInput); on(input, 'click', tipFromInput);   // P8-08 : curseur déplacé, argument courant suivi
    on(input, 'input', function () {
      if (!navApplying && nav) { nav.ref = null; if (input.value === '=') nav.mode = 'point'; }   // P11-04 : frappe = référence figée ; V140 (D2) : brouillon « = » seul = nouvelle formule → pointage
      dirty = true; previewed = false; picking = null; controls(); paintRefs(); preview(); tipFromInput();
      say(formulaMode() && context && context.persistent ? 'Entrée enregistre la formule et recalcule ses dépendances. Échap annule la saisie.' : formulaMode() ? 'Aucun calcul automatique. Demandez un aperçu.' +
        (context && context.literalFormat !== 'text' ? ' Pour garder ce texte, choisissez le format Texte dans le ruban.' : ' Vous pouvez aussi garder ce contenu comme texte.') : 'Saisie non appliquée.');
    });
    on(input, 'keydown', function (event) {
      if (event.isComposing) return;
      var acWas = !!ac && !acBox.hidden;
      if (acKey(event)) return;   // P11-03 : menu d'autocomplétion ouvert → ses touches d'abord
      if ((!acWas || event.key === 'F2') && navKey(event, null)) return;   // P11-04 : menu fermé → pointage (← → qui ferment le menu : curseur seulement)
      if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); reset(); }
      else if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
        if (dirty && (!formulaMode() || context && context.persistent) && !commit()) { event.preventDefault(); event.stopPropagation(); }
        // Le raccourci existant sauvegarde uniquement le projet, jamais l'aperçu.
      } else if ((event.key === 'Enter' && !event.shiftKey) || event.key === 'Tab') {
        if (formulaMode() && !(context && context.persistent)) {
          if (event.key === 'Enter') { event.preventDefault(); event.stopPropagation(); say('Calcul non activé sur ce serveur : la formule n’est ni calculée ni enregistrée. Échap annule.', false, true); }
          return; // Tab conserve la navigation clavier vers les commandes de l'aperçu.
        }
        event.preventDefault(); event.stopPropagation();
        commit(event.key === 'Tab' ? [0, event.shiftKey ? -1 : 1] : null);   // P8-08 : Entrée valide et garde la même cellule
      }
    });
    on(apply, 'click', function () { commit(); });
    on(chooseFunction,'change',function(){var name=chooseFunction.value;if(!signatures[name]||!current())return;
      var start=formulaMode()?input.selectionStart:0,end=formulaMode()?input.selectionEnd:input.value.length,insert=(formulaMode()?'':'=')+name+'(';
      input.value=input.value.slice(0,start)+insert+input.value.slice(end);dirty=true;previewed=false;controls();preview();functionHelp.textContent=' · '+signatures[name];
      chooseFunction.value='';input.focus();input.setSelectionRange(start+insert.length,start+insert.length);tipFromInput();say('Complétez les paramètres puis Entrée pour enregistrer.');
    });
    on(cancel, 'click', reset);
    function run(retain) {
      if (!current()) return;
      var usedPercent = false;
      var candidate = Object.assign(Object.create(null), trials);
      if(context.persistent){candidate=Object.create(null);context.rows.forEach(function(row,ri){context.columns.forEach(function(col,ci){var cell=row.cells[col.columnKey];if(cell&&cell.formula)candidate[DM.formulaPreview.address(ri,ci)]=cell.formula.expr;});});}
      candidate[context.address] = input.value;
      var graph = DM.formulaPreviewGraph.calculate(candidate, function (ref) {
        var row = context.rows[ref.row], column = context.columns[ref.col];
        if (!row || !column) return undefined;
        var format = ((context.cellStyles[row.rowKey] || {})[column.columnKey] || {}).format ||
          (context.columnStyles[column.columnKey] || {}).format;
        if (format && format.kind === 'percent' && format.percentBasis !== 'fraction') usedPercent = true;
        var cell = row.cells[column.columnKey];
        return cell ? cell.value : undefined;
      }, context.persistent ? {functions:true,source:context.source,
        format:function(ref){var row=context.rows[ref.row],col=context.columns[ref.col];return row&&col?((context.cellStyles[row.rowKey]||{})[col.columnKey]||{}).format||(context.columnStyles[col.columnKey]||{}).format||null:null;}} : undefined);
      var result = graph.ok ? graph.results[context.address] : graph;
      previewed = true; controls();
      if (!result.ok) { say(result.error.message, true); return; }
      if (retain) { trials = candidate; dirty = false; controls(); }
      var shown = display.value === 'fraction' ? DM.periodReturnPreview.formatFraction(result.value.number, 2)
        : new Intl.NumberFormat('fr-FR', { maximumSignificantDigits: 15, useGrouping: false }).format(result.value.number);
      say('Aperçu : ' + shown + ' · non enregistré' +
        (usedPercent ? ' · les pourcentages sont lus en points, sans conversion' : '') +
        (result.value.dependencies.length ? ' · références : ' + result.value.dependencies.join(', ') : ''), false, true);
    }
    on(calculate, 'click', function () { run(false); });
    on(keep, 'click', function () { run(true); });
    on(display, 'change', function () { if (formulaMode()) run(false); });
    on(bar.querySelector('.dm-fx__forget'), 'click', function () { trials = Object.create(null); signature = null; sync(); });
    function beginPick(mode) {
      if (!current()) return;
      picking = picking && picking.mode === mode ? null : { mode: mode, start: input.selectionStart, end: input.selectionEnd, first: null };
      controls(); say(picking ? 'Cliquez dans ce tableau : ' + (mode === 'range' ? 'première puis dernière cellule.' : 'cellule à référencer.') : 'Choix annulé.');
    }
    on(pick, 'click', function () { beginPick('cell'); });
    on(range, 'click', function () { beginPick('range'); });
    function dragRef(ev) {
      if (!drag || !context) return;
      var hit = document.elementFromPoint(ev.clientX, ev.clientY), cell = hit && hit.closest && hit.closest('td[data-dm-col],th[data-dm-col]');
      var element = cell && cell.closest('[data-dm-element-id]');
      if (!element || element.getAttribute('data-dm-element-id') !== context.elementId) return;
      var q = cellIndex(cell);
      if (!q || (q.r === drag.last.r && q.c === drag.last.c)) return;
      drag.last = q;
      var a = DM.formulaPreview.address(Math.min(drag.first.r, q.r), Math.min(drag.first.c, q.c)), b = DM.formulaPreview.address(Math.max(drag.first.r, q.r), Math.max(drag.first.c, q.c));
      var text = a === b ? a : a + ':' + b;
      insertAt(drag.start, drag.start + drag.length, text);
      drag.length = text.length;
    }
    function endDrag() {
      drag = null;
      document.removeEventListener('pointermove', dragRef); document.removeEventListener('pointerup', endDrag); document.removeEventListener('pointercancel', endDrag);
    }
    listeners.push(endDrag);
    function pickReference(event) {
      var auto = !picking && calcOn() && editing();   // mode Calcul : pendant une formule, un clic insère sa référence
      if (!picking && !auto) return;
      if (auto && event.button !== 0) return;
      var cell = event.target.closest('td[data-dm-col],th[data-dm-col]');
      var element = cell && cell.closest('[data-dm-element-id]');
      if (!element || !context || element.getAttribute('data-dm-element-id') !== context.elementId) { if (picking) { picking = null; controls(); } return; }
      if (!current()) return;
      event.preventDefault(); event.stopImmediatePropagation();
      if (auto) {
        var at = cellIndex(cell);
        if (!at) return;
        var ins = DM.formulaPreview.address(at.r, at.c), from = input.selectionStart, to = input.selectionEnd;
        insertAt(from, to, ins);   // la sélection de texte est remplacée exactement ; la cellule cible ne change pas
        endDrag();
        drag = { start: from, length: ins.length, first: at, last: at };
        document.addEventListener('pointermove', dragRef); document.addEventListener('pointerup', endDrag); document.addEventListener('pointercancel', endDrag);
        return;
      }
      var rowKey = cell.getAttribute('data-dm-row') || '@header', colKey = cell.getAttribute('data-dm-col');
      var r = context.rows.findIndex(function (row) { return row.rowKey === rowKey; });
      var c = context.columns.findIndex(function (column) { return column.columnKey === colKey; });
      if (r < 0 || c < 0) return;
      var ref = DM.formulaPreview.address(r, c);
      if (picking.mode === 'range' && !picking.first) { picking.first = ref; say('Début : ' + ref + ' · choisissez la dernière cellule.'); return; }
      var text = picking.first ? picking.first + ':' + ref : ref, start = picking.start, end = picking.end;
      input.value = input.value.slice(0, start) + text + input.value.slice(end);
      picking = null; dirty = true; previewed = false; controls(); preview(); input.focus(); input.setSelectionRange(start + text.length, start + text.length); tipFromInput();
      say('Référence insérée · demandez un aperçu.');
    }
    if (host.slide) {
      // Capture explicite : conserve la cellule cible pendant le choix d’une référence.
      host.slide.addEventListener('pointerdown', pickReference, true);
      listeners.push(function () { host.slide.removeEventListener('pointerdown', pickReference, true); });
    }
    /** Ouvre la saisie dans la barre (mode Calcul) : « = » remplace le contenu, null garde la valeur (F2). */
    function begin(text) {
      var next = host.context();
      if (!next) return false;
      if (!context || next.signature !== signature) sync();
      if (context.blocked) { say(context.blocked, true); return false; }
      if (text !== null && text !== undefined) {
        input.value = text; dirty = true; previewed = false; picking = null; controls(); preview();
        say(context.persistent ? 'Formule en cours : cliquez des cellules pour insérer leurs références, Entrée enregistre, Échap annule.' : 'Aucun calcul automatique. Demandez un aperçu.');
      }
      lastUp = -Infinity; wanted = true; applyShow(true);   // début explicite de saisie : barre affichée avant le focus
      input.focus();
      input.setSelectionRange(input.value.length, input.value.length);
      paintRefs(); tipFromInput();
      return true;
    }
    sync();
    return { sync: sync, begin: begin, editing: editing, mirror: mirror, acKey: acKey, navKey: navKey, acOpen: function () { return !!ac && !acBox.hidden; }, destroy: function () { listeners.forEach(function (fn) { fn(); }); bar.remove(); host.main.classList.remove('dm-workspace-main--fx'); } };
  }
  DM.formulaBar = { mount: mount };
})(window.DeckMaker = window.DeckMaker || {});
