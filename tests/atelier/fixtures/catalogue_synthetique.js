/* Catalogue SYNTHÉTIQUE pour les tests de la recherche du catalogue (TASK 06).
   Toutes les valeurs sont FICTIVES : tickers en « ZZ… XX » / « ZV… XX », univers « fixture_* »,
   isMock: true. Aucune de ces séries n'existe dans le DataLoader ; elles ne servent qu'à
   reproduire des cas de recherche (tickers proches, accents, caractères spéciaux, volumes). */
(function () {
  'use strict';

  function univers(id, label, statut, nb) {
    return { universeId: id, label: label, description: 'Univers fictif de test', isMock: true, seriesCount: nb,
      lastUpdateAt: '2026-01-15T08:00:00', coverageStart: '2020-01-01', coverageEnd: '2026-01-14', updateStatus: statut };
  }

  function serie(universeId, statut, ticker, field, nom, description, meta) {
    var m = meta || {};
    return {
      seriesId: universeId + '|' + ticker + '|' + field, ticker: ticker, field: field,
      label: nom + ' · ' + field, description: description || null, universeId: universeId, isMock: true,
      metadata: { updateFrequency: m.freq || null, observationFrequency: m.obs || null,
        coverageStart: '2020-01-01', coverageEnd: '2026-01-14', lastRefreshAt: '2026-01-15T08:00:00',
        currency: m.currency || null, unit: m.unit || null, source: 'Fixture · ' + universeId, dataStatus: statut },
      samplePoints: []
    };
  }

  var A = 'fixture_actions', T = 'fixture_taux', R = 'fixture_redos';
  var series = [
    serie(A, 'up_to_date', 'ZZAP XX', 'PX_LAST', 'Société Alpha Fictive', 'Action fictive du secteur énergie, données de test', { freq: 'daily', unit: 'index_points' }),
    serie(A, 'up_to_date', 'ZZAP XX', 'VOLUME', 'Société Alpha Fictive', 'Volume fictif', { freq: 'daily', unit: 'count' }),
    serie(A, 'up_to_date', 'ZZAPL XX', 'PX_LAST', 'Alphabet Imaginaire', 'Ticker fictif proche de ZZAP', { freq: 'daily', unit: 'index_points' }),
    serie(A, 'up_to_date', 'ZZAQ XX', 'PX_LAST', 'Aquila Fictive', 'Autre ticker fictif proche', { freq: 'daily', unit: 'index_points' }),
    serie(A, 'up_to_date', 'ZZQU XX', 'PX_LAST', 'Aquilla Fictive', 'Variante orthographique de test', { freq: 'daily', unit: 'index_points' }),
    serie(A, 'up_to_date', 'ZZBE XX', 'PX_LAST', 'Bêta Œuvres Fictives', 'Rendement fictif, accents et ligature', { freq: 'weekly', unit: 'index_points' }),
    serie(A, 'up_to_date', 'ZZ^SPC/B XX', 'PX_LAST', 'S&P Fictif (caractères spéciaux)', 'Ticker fictif avec ^ / & ( )', { freq: 'daily', unit: 'index_points' }),
    serie(A, 'up_to_date', 'ZZREV XX', 'REVENUE', 'Fictive Holding', 'Chiffre d\'affaires fictif', { freq: 'quarterly', unit: 'amount', currency: 'EUR' }),
    serie(A, 'up_to_date', 'ZZBND XX', 'PX_LAST', 'Fictive Bond Index', 'Indice obligataire fictif', { freq: 'daily', unit: 'index_points' }),
    serie(A, 'up_to_date', 'ZZINF XX', 'PX_LAST', 'Fictive Inflation Tracker', 'Inflation fictive', { freq: 'monthly', unit: 'percent' }),
    serie(T, 'stale', 'ZZTX2 XX', 'YIELD', 'Taux fictif 2 ans', 'Taux souverain fictif', { freq: 'daily', unit: 'percent' }),
    serie(T, 'stale', 'ZZTX10 XX', 'YIELD', 'Taux fictif 10 ans', 'Taux souverain fictif', { freq: 'daily', unit: 'percent' }),
    serie(T, 'stale', 'ZZTX30 XX', 'YIELD', 'Taux fictif 30 ans', 'Taux souverain fictif', { freq: 'daily', unit: 'percent' }),
    serie(T, 'stale', 'ZZCRE XX', 'SPREAD', 'Crédit fictif investment grade', 'Indice de crédit fictif', { freq: 'weekly', unit: 'bps' }),
    serie(T, 'stale', 'ZZCRE XX', 'YIELD', 'Crédit fictif investment grade', 'Indice de crédit fictif', { freq: 'weekly', unit: 'percent' }),
    // Chaîne pathologique pour les regex à retour arrière catastrophique : ^(a|aa)+$
    serie(R, 'unknown', 'ZZRDS XX', 'PX_LAST', 'Fictif ReDoS', new Array(61).join('a') + '!', {})
  ];

  var universes = [
    univers(A, 'Actions fictives', 'up_to_date', 10),
    univers(T, 'Taux fictifs', 'stale', 5),
    univers(R, 'Cas pathologiques', 'unknown', 1),
    univers('fixture_vide', 'Univers vide', 'unknown', 0)
  ];

  /* Générateur déterministe de gros volumes (tickers « ZV… XX »), pour mesurer les coûts. */
  function volume(nbUnivers, nbTickers, champs) {
    var mots = ['Fictive', 'Holding', 'Énergie', 'Banque', 'Industrie', 'Services', 'Immobilier', 'Santé', 'Technologie',
      'Matériaux', 'Transport', 'Assurance', 'Distribution', 'Télécom', 'Chimie', 'Médias', 'Luxe', 'Agriculture'];
    var graine = 42;
    function alea(n) { graine = (graine * 1103515245 + 12345) % 2147483648; return graine % n; }
    var us = [], ss = [];
    for (var u = 0; u < nbUnivers; u++) {
      var uid = 'fixture_volume_' + u;
      for (var t = 0; t < nbTickers; t++) {
        var num = String(u * nbTickers + t).padStart(6, '0');
        var nom = mots[alea(mots.length)] + ' ' + mots[alea(mots.length)] + ' ' + num;
        champs.forEach(function (c) {
          ss.push(serie(uid, 'up_to_date', 'ZV' + num + ' XX', c, nom, 'Série fictive générée ' + mots[alea(mots.length)], { freq: 'daily', unit: 'index_points' }));
        });
      }
      us.push(univers(uid, 'Volume fictif ' + u, 'up_to_date', nbTickers * champs.length));
    }
    return { universes: us, series: ss };
  }

  /* Étiquettes d'univers (thèmes) : actions et taux étiquetés, cas pathologiques sans thème. */
  var THEMES = {};
  THEMES[A] = [{ id: 'actions', libelle: 'Actions' }];
  THEMES[T] = [{ id: 'taux', libelle: 'Taux' }, { id: 'credit', libelle: 'Crédit' }];
  universes.forEach(function (u) { u.labels = THEMES[u.universeId] || []; });
  series.forEach(function (s) { s.universeLabels = (THEMES[s.universeId] || []).map(function (l) { return l.id; }); });

  window.CATALOGUE_SYNTHETIQUE = { universes: universes, series: series, volume: volume };
})();
