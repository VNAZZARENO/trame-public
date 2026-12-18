/* Optimisation locale facultative. Aucun état métier ni identifiant d'authentification.
   La persistance est STRICTEMENT réservée aux projets synthétiques explicitement listés.
   La politique Acme AM reste à approuver : aucune option n'active le stockage sensible.
   P7-12 (décisions SEC-01..06) : cache principal = historiques DataLoader ; résultats en mémoire
   seulement (déjà enregistrés avec le projet) ; conservation ≤ 24 h ; ≤ 5 Mo par store, LRU ;
   purge manuelle, à la nouvelle session (option) et au changement de nom d'auteur.
   Le nom d'auteur n'est PAS une identité authentifiée : il ne sert qu'à ne pas mélanger deux saisies. */
(function (DM) {
  'use strict';
  var VERSION = 'p712-2', LEGACY = ['p712-1'], ENGINE = 'trame-fr-1/35/p714-1';   // stockage P7-12 (p712-2) ; moteur P7-14 (précision, A-ALIGN) : anciens résultats invalidés
  var TTL = 24 * 60 * 60 * 1000, MAX_ENTRIES = 256, MAX_BYTES = 5000000, FRESH = 10 * 60 * 1000;
  var STORES = ['results', 'observations', 'histories', 'meta'], DATA = ['results', 'observations', 'histories'];
  function size(v) { return JSON.stringify(v).length * 2; }
  function create(options) {
    var o = options || {}, permitted = o.synthetic === true && typeof o.context === 'string' &&
      /^synthetic:[A-Za-z0-9_-]{1,64}$/.test(o.context) && Array.isArray(o.projectIds) && o.projectIds.length > 0;
    // Résultats persistés : banc synthétique uniquement et sur demande explicite (SEC-02 : pas de duplication).
    var persistResults = permitted && o.persistResults === true;
    var projectMax = Number.isFinite(o.projectMaxBytes) && o.projectMaxBytes > 0 ? Math.min(o.projectMaxBytes, MAX_BYTES) : MAX_BYTES;
    var memory = new Map(), histories = new Map(), inflight = new Map();
    // Clôture P7-12 (défaut A) : chaque lecture d'historique reçoit un numéro croissant ; une réponse n'est gardée
    // que si aucune réponse d'une demande PLUS RÉCENTE n'a déjà été gardée pour la même clé (mémoire ET IndexedDB).
    var committed = new Map(), ticket = 0;
    // Défaut B : le cache garde sa propre copie et rend une copie à chaque lecture (clonage structuré natif).
    function copy(v) { return typeof structuredClone === 'function' ? structuredClone(v) : clone(v); }
    var dbPromise = null, epoch = 0, queue = Promise.resolve(), status = permitted ? 'absent' : 'disabled';
    function allowed(project) { return permitted && o.projectIds.indexOf(project) !== -1; }
    function key(project, table, address) { return JSON.stringify([VERSION, o.context || 'memory', project, table, address]); }
    function clone(value) { return JSON.parse(JSON.stringify(value)); }
    function validResult(r) { return r && r.ok === true && r.value &&
      (typeof r.value.number === 'number' && Number.isFinite(r.value.number) || typeof r.value.number === 'string' || typeof r.value.number === 'boolean'); }
    async function digest(value) {
      var bytes = new TextEncoder().encode(JSON.stringify(value));
      var hash = await crypto.subtle.digest('SHA-256', bytes);
      return Array.from(new Uint8Array(hash), function (b) { return b.toString(16).padStart(2, '0'); }).join('');
    }
    function run(db, stores, fn) {
      return new Promise(function (resolve, reject) {
        var tx = db.transaction(stores, 'readwrite'), out = {};
        try { fn(tx, out); } catch (e) { tx.abort(); reject(e); return; }
        tx.oncomplete = function () { resolve(out.value); }; tx.onerror = tx.onabort = function () { reject(out.error || tx.error); };
      });
    }
    // Ouverture : nouvelle session (option) et nom d'auteur contrôlés AVANT toute lecture.
    async function prepare(db) {
      var fresh = false, marker = 'trame-cache-session:' + o.context;
      if (o.purgeOnNewSession === true) {
        try { if (!sessionStorage.getItem(marker)) { fresh = true; sessionStorage.setItem(marker, '1'); } } catch (e) { fresh = true; }
      }
      var who = typeof o.author === 'string' ? await digest(['trame-auteur', o.author]) : null;
      await run(db, STORES, function (tx) {
        var meta = tx.objectStore('meta'), req = meta.get('@author');
        req.onsuccess = function () {
          if (fresh || who !== null && (!req.result || req.result.digest !== who)) DATA.forEach(function (s) { tx.objectStore(s).clear(); });
          if (who !== null) meta.put({key: '@author', digest: who});
        };
      });
    }
    function open() {
      if (!permitted) return Promise.resolve(null);
      if (dbPromise) return dbPromise;
      dbPromise = new Promise(function (resolve) {
        var request, settled = false, timer = setTimeout(function () { finish(null); }, 2000);
        function finish(db) {
          if (settled) { if (db) db.close(); return; }
          settled = true; clearTimeout(timer);
          if (!db) status = 'unavailable';
          resolve(db);
        }
        try { request = indexedDB.open('trame-calculation-' + VERSION + '-' + o.context, 1); }
        catch (e) { finish(null); return; }
        request.onupgradeneeded = function () {
          STORES.forEach(function (s) { if (!request.result.objectStoreNames.contains(s)) request.result.createObjectStore(s, { keyPath: 'key' }); });
        };
        request.onblocked = request.onerror = function () { finish(null); };
        request.onsuccess = function () {
          var db = request.result;
          db.onversionchange = function () { db.close(); memory.clear(); histories.clear(); inflight.clear(); committed.clear(); epoch++; dbPromise = null; status = 'absent'; };
          // Anciennes bases (résultats dupliqués, TTL 1 h) : suppression au mieux, jamais relues.
          LEGACY.forEach(function (v) { try { indexedDB.deleteDatabase('trame-calculation-' + v + '-' + o.context); } catch (e) { /* facultatif */ } });
          prepare(db).then(function () { finish(db); }, function () { db.close(); finish(null); });
        };
      });
      return dbPromise;
    }
    function owner(k) { return JSON.parse(k)[2]; }
    // Mémoire LRU : l'ordre d'insertion de la Map = ordre d'usage (chaque lecture réinsère l'entrée).
    function bound(map, project) {
      var total = 0, mine = 0;
      map.forEach(function (v, k) { var b = v.bytes || size(v); total += b; if (owner(k) === project) mine += b; });
      Array.from(map.keys()).forEach(function (k) {
        var own = owner(k) === project;
        if (map === memory && map.size > MAX_ENTRIES || total > MAX_BYTES || own && mine > projectMax) {
          var b = map.get(k).bytes || size(map.get(k)); total -= b; if (own) mine -= b; map.delete(k);
        }
      });
    }
    // Écriture bornée : expirées retirées, puis LRU (champ `used`) par projet et global, dans UNE transaction.
    function persist(db, store, incoming, now) {
      return run(db, [store], function (tx, out) {
        var s = tx.objectStore(store), req = s.getAll();
        req.onsuccess = function () {
          try {
          var keys = new Set(incoming.map(function (r) { return r.key; }));
          var all = req.result.filter(function (r) { if (!(r.expires > now)) { s.delete(r.key); return false; } return !keys.has(r.key); })
            .concat(incoming).sort(function (a, b) { return (a.used || 0) - (b.used || 0); });
          var total = 0, per = {}, remaining = all.length, sizes = all.map(size);
          all.forEach(function (r, i) { total += sizes[i]; per[r.project] = (per[r.project] || 0) + sizes[i]; });
          all.forEach(function (r, i) {
            if (total > MAX_BYTES || per[r.project] > projectMax || store === 'results' && remaining > MAX_ENTRIES) {
              total -= sizes[i]; per[r.project] -= sizes[i]; remaining--;
              if (keys.has(r.key)) keys.delete(r.key); else s.delete(r.key);
            }
          });
          incoming.forEach(function (r) { if (keys.has(r.key)) s.put(r); });
          } catch (e) { out.error = e; tx.abort(); }
        };
      });
    }
    async function hydrate(project) {
      if (!allowed(project)) return;
      var generation = epoch, db = await open(); if (!db || !persistResults) return;
      try {
        var records = await new Promise(function (resolve, reject) {
          var tx = db.transaction(['results','observations'], 'readwrite'), req = tx.objectStore('results').getAll();
          ['results','observations'].forEach(function (s) {
            var cursor = tx.objectStore(s).openCursor();
            cursor.onsuccess = function () { var c = cursor.result; if (!c) return; if (c.value.expires <= Date.now()) c.delete(); c.continue(); };
          });
          tx.oncomplete = function () { resolve(req.result); }; tx.onerror = tx.onabort = function () { reject(tx.error); };
        });
        records.sort(function (a, b) { return (a.used || 0) - (b.used || 0); });
        var now = Date.now(), loaded = new Map(), bytes = 0, corrupt = false;
        for (var i = 0; i < records.length; i++) {
          var r = records[i];
          if (r.project !== project) continue;
          bytes += size(r);
          if (loaded.size >= MAX_ENTRIES || bytes > MAX_BYTES) throw new Error('bounds');
          if (!r.payload || r.version !== VERSION || !Number.isFinite(r.expires) || r.expires <= now || r.expires > now + TTL ||
              r.engine !== ENGINE || r.key !== key(project, r.table, r.address) || !validResult(r.payload.result) ||
              typeof r.payload.signature !== 'string' || r.checksum !== await digest(r.payload)) { corrupt = true; continue; }
          loaded.set(r.key, Object.assign(r.payload, {expires:r.expires}));
        }
        if (generation !== epoch) return;
        loaded.forEach(function (v, k) { memory.delete(k); memory.set(k, v); });
        bound(memory, project);
        status = corrupt ? 'corrupt' : loaded.size ? 'snapshot' : 'absent';
      } catch (e) { status = 'corrupt'; memory.clear(); }
    }
    function get(project, table, address, signature) {
      var k = key(project, table, address), value = memory.get(k);
      if (value && value.expires <= Date.now()) { memory.delete(k); return null; }
      if (!(value && value.signature === signature && validResult(value.result))) return null;
      memory.delete(k); memory.set(k, value);  // LRU : usage récent.
      return clone(value.result);
    }
    function remember(project, table, entries, observations) {
      var batch = [], now = Date.now(), generation = epoch;
      Object.keys(entries).forEach(function (address) {
        var item = entries[address], k = key(project, table, address);
        if (!validResult(item.result)) { memory.delete(k); return; }
        memory.delete(k); memory.set(k, Object.assign(clone(item), {expires:now+TTL}));
        batch.push({key:k, project:project, table:table, address:address, version:VERSION, engine:ENGINE, expires:now+TTL, used:now, payload:clone(item)});
      });
      bound(memory, project);
      if (!allowed(project) || !persistResults) return Promise.resolve();
      // File sérialisée : purge et écritures asynchrones ne peuvent pas se dépasser.
      queue = queue.then(async function () {
        if (generation !== epoch) return;
        var db = await open(); if (!db || generation !== epoch) return;
        try {
          for (var i = 0; i < batch.length; i++) batch[i].checksum = await digest(batch[i].payload);
          var source = {key:key(project, table, '@sources'), project:project, expires:now+TTL, used:now,
            version:VERSION, engine:ENGINE, payload:clone(observations || [])};
          source.checksum = await digest(source.payload);
          if (size([batch, source]) > MAX_BYTES) throw new Error('quota');
          if (generation !== epoch) return;
          await persist(db, 'results', batch, now); await persist(db, 'observations', [source], now);
          status = 'snapshot';
        } catch (e) { status = e && e.name === 'QuotaExceededError' || e && e.message === 'quota' ? 'quota' : 'unavailable'; }
      }).catch(function () { status = 'unavailable'; });
      return queue;
    }
    // Historique DataLoader brut (SEC-02). Jamais servi au-delà de la fenêtre de fraîcheur existante (10 min) :
    // 24 h borne la CONSERVATION, pas la fraîcheur. Échec jamais gardé ; repli mémoire si IndexedDB échoue.
    function keepHistory(project, k, points, fetched, generation, token) {
      if (generation !== epoch || (committed.get(k) || 0) > token) return;
      committed.set(k, token);
      var entry = {points:points, fetched:fetched, bytes:size(points)};
      histories.delete(k);
      if (entry.bytes <= projectMax) { histories.set(k, entry); bound(histories, project); }
      if (!allowed(project) || entry.bytes > projectMax) return;
      queue = queue.then(async function () {
        if (generation !== epoch || committed.get(k) !== token) return;
        var db = await open(); if (!db || generation !== epoch) return;
        try {
          var r = {key:k, project:project, version:VERSION, fetched:fetched, used:Date.now(), expires:fetched + TTL, payload:points};
          r.checksum = await digest(r.payload);
          if (generation !== epoch || committed.get(k) !== token) return;
          await persist(db, 'histories', [r], Date.now()); status = 'snapshot';
        } catch (e) { status = e && e.name === 'QuotaExceededError' ? 'quota' : 'unavailable'; }
      }).catch(function () { status = 'unavailable'; });
    }
    async function readHistory(project, k, generation) {
      if (!allowed(project)) return null;
      var db = await open(); if (!db || generation !== epoch) return null;
      try {
        var r = await run(db, ['histories'], function (tx, out) { var q = tx.objectStore('histories').get(k); q.onsuccess = function () { out.value = q.result; }; });
        if (!r) return null;
        var now = Date.now(), ok = r.version === VERSION && r.project === project && Array.isArray(r.payload) &&
          Number.isFinite(r.fetched) && r.fetched <= now && Number.isFinite(r.expires) && r.expires > now && r.expires <= r.fetched + TTL &&
          r.checksum === await digest(r.payload);
        // Entrée corrompue : relue et supprimée dans la MÊME transaction, seulement si l'enregistrement courant est
        // identique (sérialisation complète) à celui examiné ; une entrée valide écrite entre-temps n'est jamais supprimée.
        if (!ok) {
          status = 'corrupt';
          await run(db, ['histories'], function (tx) {
            var s = tx.objectStore('histories'), q = s.get(k);
            q.onsuccess = function () { var cur = q.result, same = false; try { same = cur !== undefined && JSON.stringify(cur) === JSON.stringify(r); } catch (e) {} if (same) s.delete(k); };
          });
          return null;
        }
        if (now - r.fetched >= FRESH || generation !== epoch) return null;
        // LRU : seul `used` est actualisé, sur l'entrée COURANTE relue dans la même transaction, et seulement si c'est
        // encore celle qui a été lue (même `fetched` et empreinte). Une actualisation plus récente n'est jamais écrasée
        // par l'ancienne charge utile ; une entrée supprimée entre-temps (purge, éviction) n'est jamais restaurée.
        run(db, ['histories'], function (tx) {
          var s = tx.objectStore('histories'), q = s.get(k);
          q.onsuccess = function () { var cur = q.result; if (cur && cur.fetched === r.fetched && cur.checksum === r.checksum) { cur.used = now; s.put(cur); } };
        }).catch(function () {});
        return r;
      } catch (e) { status = 'unavailable'; return null; }
    }
    function history(project, seriesId, load, reread) {
      var k = key(project, '@history', String(seriesId)), now = Date.now(), generation = epoch, token = ++ticket;
      if (!reread) {
        if (inflight.has(k)) return inflight.get(k).then(copy);
        var m = histories.get(k);
        if (m && now - m.fetched < FRESH && now >= m.fetched) { histories.delete(k); histories.set(k, m); return Promise.resolve(copy(m.points)); }
      }
      var p = (async function () {
        if (!reread) {
          var stored = await readHistory(project, k, generation);
          if (stored) {
            if (generation === epoch && (committed.get(k) || 0) < token) {
              committed.set(k, token); histories.delete(k);
              histories.set(k, {points:stored.payload, fetched:stored.fetched, bytes:size(stored.payload)}); bound(histories, project);
            }
            return stored.payload;
          }
        }
        var points = await load();
        if (!Array.isArray(points)) throw new Error('Historique DataLoader invalide.');
        var snapshot = copy(points);  // instantané : une modification ultérieure de la source n'atteint pas le cache.
        keepHistory(project, k, snapshot, Date.now(), generation, token);
        return snapshot;
      })();
      inflight.set(k, p);
      var done = function () { if (inflight.get(k) === p) inflight.delete(k); };
      p.then(done, done);
      return p.then(copy);
    }
    function purge(project) {
      epoch++;
      [memory, histories, inflight, committed].forEach(function (map) {
        Array.from(map.keys()).forEach(function (k) { if (!project || owner(k) === project) map.delete(k); });
      });
      queue = queue.then(async function () {
        if (!permitted) return;
        var db = await open(); if (!db) return;
        await run(db, DATA, function (tx) {
          DATA.forEach(function (s) {
            var store = tx.objectStore(s), req = store.openCursor();
            req.onsuccess = function () { var c = req.result; if (!c) return; if (!project || c.value.project === project) c.delete(); c.continue(); };
          });
        }); status = 'absent';
      }).catch(function () { status = 'unavailable'; }); return queue;
    }
    // SEC-06 : nouveau nom saisi → tout le cache local est vidé (aucune révocation ni droit simulés).
    function setAuthor(name) {
      o.author = typeof name === 'string' ? name : '';
      purge();
      queue = queue.then(async function () {
        if (!permitted) return;
        var db = await open(); if (!db) return;
        var who = await digest(['trame-auteur', o.author]);
        await run(db, ['meta'], function (tx) { tx.objectStore('meta').put({key: '@author', digest: who}); });
      }).catch(function () { status = 'unavailable'; });
      return queue;
    }
    return {get:get, remember:remember, hydrate:hydrate, purge:purge, history:history, setAuthor:setAuthor,
      flush:function () { return queue; }, status:function () { return status; }, persistent:allowed, engine:ENGINE};
  }
  DM.calculationCache = {create:create, version:VERSION, engine:ENGINE, ttl:TTL, maxEntries:MAX_ENTRIES, maxBytes:MAX_BYTES, fresh:FRESH};
})(window.DeckMaker = window.DeckMaker || {});
