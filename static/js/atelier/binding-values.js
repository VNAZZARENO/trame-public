/* P10.5-02 (clôture définitive) : valeurs d'une série du DataLoader à poser dans l'élément lors du choix d'une donnée du
   catalogue (« Remplacer la donnée »). EXTRAIT de trame-atelier.js par déplacement pur (aucune règle changée) : partagé
   par la page Workspace (trame-atelier.js) et par le moteur agent (agent-commands.js), qui fournissent la lecture des
   points (`points(seriesId, n)` → Promise) et la mise en forme des dates des messages (`dateFr`). */
(function (DM) {
    'use strict';
    const U = DM.utils;
    // Valeurs de la série à poser dans l'élément : points du graphe, ou dernière valeur de la cellule.
    async function valeurs(element, bindingId, serie, points, dateFr) {
        let lus;
        try {
            const courbe = element.kind === 'chart' ? (element.content.series.find(s => s.bindingId === bindingId) || {}).cachedPoints || [] : [];
            lus = await points(serie.seriesId, Math.max(6, Math.min(260, courbe.length || 24)));
        } catch (e) {
            if (element.kind === 'chart') return {error: `Graphique inchangé : lecture de la nouvelle série impossible (${e.message}).`};
            return {changes: [], message: `Série reliée ; ses valeurs n'ont pas pu être lues (${e.message}) : l'élément garde les précédentes.`};
        }
        if (!lus.length && element.kind === 'chart') return {error: 'Graphique inchangé : aucune observation reçue pour la nouvelle série.'};
        if (!lus.length) return {changes: [], message: 'Série reliée, mais sans valeur dans le DataLoader : l\'élément garde les précédentes.'};
        if (element.kind === 'text') {
            for (let i = 0; i < element.content.paragraphs.length; i++) {
                const runs = element.content.paragraphs[i].runs;
                for (let j = 0; j < runs.length; j++) if (runs[j].field && runs[j].field.bindingId === bindingId) {
                    const last = lus[lus.length - 1];
                    return {changes: [], numericValue: {bindingId, value: last.value}, message: 'Champ numérique relié : dernière valeur reçue du DataLoader, format conservé.'};
                }
            }
        }
        if (element.kind === 'chart') {
            // TASK 07 (Agent 2) : part d'un camembert / anneau (liaison « cell ») → dernière valeur de la série
            const part = (element.content.slices || []).find(p => p.bindingId === bindingId);
            if (part) {
                const dernier = lus[lus.length - 1];
                return {changes: [{path: `content.slices.@${part.sliceKey}.value`, value: dernier.value}],
                    message: `Part reliée : dernière valeur ${U.formatNumber(dernier.value, {kind: 'number', decimals: 2})} au ${dateFr(dernier.date)}.`};
            }
            // TASK 07 (Agent 2) : nuage XY → points (X, Y) sur les dates communes, une fois les séries X et Y reliées
            const nuage = element.content.chartType === 'scatter' &&
                element.content.series.find(s => s.bindingId === bindingId || (s.xSource && s.xSource.bindingId === bindingId));
            if (nuage) {
                const estX = !!(nuage.xSource && nuage.xSource.bindingId === bindingId);
                const autre = (element.bindings.find(b => b.bindingId === (estX ? nuage.bindingId : (nuage.xSource || {}).bindingId)) || {}).seriesId;
                if (!autre) return {changes: [], message: `Série ${estX ? 'X' : 'Y'} reliée. Reliez aussi la série ${estX ? 'Y' : 'X'} : les points seront calculés sur leurs dates communes.`};
                let lusAutre;
                try { lusAutre = await points(autre, Math.max(6, Math.min(260, nuage.cachedPoints.length || 24))); }
                catch (e) { return {changes: [], message: `Série reliée ; l'autre série n'a pas pu être lue (${e.message}) : le nuage garde ses points.`}; }
                const parDate = new Map(lusAutre.map(p => [p.date, p.value]));
                const pts = lus.filter(p => parDate.has(p.date) && typeof p.value === 'number' && typeof parDate.get(p.date) === 'number')
                    .map(p => estX ? {x: p.value, y: parDate.get(p.date), date: p.date} : {x: parDate.get(p.date), y: p.value, date: p.date});
                if (!pts.length) return {changes: [], message: 'Séries X et Y reliées, sans date commune : le nuage garde ses points précédents.'};
                return {changes: [{path: `content.series.@${nuage.seriesKey}.cachedPoints`, value: pts}],
                    message: `Nuage relié : ${pts.length} points aux dates communes, jusqu'au ${dateFr(pts[pts.length - 1].date)}.`};
            }
            const changes = [{path: `content.series.@${bindingId}.cachedPoints`, value: lus.map(p => ({x: p.date, y: p.value}))}];
            let message = `Série reliée : ${lus.length} fins de mois, jusqu'au ${dateFr(lus[lus.length - 1].date)}.`;
            if (element.content.xKind !== 'date') {
                // Le format de l'axe se réécrit en entier, comme dans le panneau Personnaliser : la feuille
                // « kind » est protégée par les contrats (element.kind), et un chemin qui y finit est refusé.
                const format = {...((element.style.axisX || {}).format || {}), kind: 'date'};
                changes.push({path: 'content.xKind', value: 'date'}, {path: 'style.axisX.format', value: format});
                if (element.content.series.some(s => s.bindingId !== bindingId && !(element.bindings.find(b => b.bindingId === s.bindingId) || {}).seriesId)) {
                    message += ' Les autres séries gardent les valeurs du fichier : reliez-les aussi pour un axe de dates cohérent.';
                }
            }
            return {changes, message};
        }
        if (element.kind === 'table') {
            for (const rang of element.content.rows) {
                for (const cle of Object.keys(rang.cells)) {
                    if (rang.cells[cle].bindingId !== bindingId) continue;
                    const dernier = lus[lus.length - 1], actuelle = rang.cells[cle].value;
                    const format = ((((element.style.cellStyles || {})[rang.rowKey] || {})[cle]) || {}).format || ((element.style.columnStyles || {})[cle] || {}).format;   // cellule > colonne
                    const valeur = typeof actuelle === 'string' ? U.formatNumber(dernier.value, format && format.kind !== 'text' ? format : {kind: 'number', decimals: 2}) : dernier.value;
                    return {changes: [{path: `content.rows.@${rang.rowKey}.cells.${cle}.value`, value: valeur}],
                        message: `Cellule reliée : dernière valeur ${U.formatNumber(dernier.value, {kind: 'number', decimals: 2})} au ${dateFr(dernier.date)}.`};
                }
            }
        }
        return {changes: [], message: null};
    }
    DM.bindingValues = Object.freeze({valeurs});
})(window.DeckMaker = window.DeckMaker || {});
