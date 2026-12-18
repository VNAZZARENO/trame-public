"""P10-18 — moteur de tri (table-sort.js), contrat content.sort (JS + Python), évolution A7 et tri automatique Excel.

Fonctions pures évaluées dans le vrai Workspace (scripts réels chargés), données synthétiques ; contrat Python sans navigateur.
"""
import pytest

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401

JS = r"""() => {
  const U = DeckMaker.utils, TS = DeckMaker.workspace.tableSort, X = DeckMaker.excelAutomation;
  function t(rows, fmts, extra) {
    const e = U.createElement('table');
    const cols = Object.keys(rows[0][1]);
    e.content.columns = cols.map(k => ({ columnKey: k, header: k }));
    e.content.rows = rows.map(([rk, cells]) => ({ rowKey: rk, cells: Object.fromEntries(cols.map(k => [k, typeof cells[k] === 'object' && cells[k] !== null ? cells[k] : { value: cells[k], bindingId: null }])) }));
    e.style.columnStyles = Object.fromEntries(cols.map(k => [k, { align: 'left', widthRatio: null, format: (fmts || {})[k] || { kind: 'text', decimals: 0, currency: null } }]));
    e.bindings = [];
    return Object.assign(e, extra || {});
  }
  const ord = (e, m, c) => { const r = TS.sortedOrder(e, c, m); return r.ok ? r.order : r.message; };
  const out = {};
  const N = { kind: 'number', decimals: 2, currency: null };
  // nombres positifs / négatifs, vides et zéro, égalités stables dans les deux sens
  const n = t([['a', { k: 'x', v: 5 }], ['b', { k: 'y', v: -3 }], ['c', { k: 'z', v: '' }], ['d', { k: 'w', v: 0 }], ['e', { k: 'q', v: 5 }]], { v: N });
  out.numAsc = ord(n, 'asc', 'v'); out.numDesc = ord(n, 'desc', 'v');
  // pourcentages : points de % et fraction (percentBasis) comparés sur la même échelle, bps compris
  const p = t([['a', { v: 2 }], ['b', { v: 0.05 }], ['c', { v: 150 }]], { v: { kind: 'percent', decimals: 1, currency: null } });
  p.style.cellStyles = { b: { v: { format: { kind: 'percent', decimals: 1, currency: null, percentBasis: 'fraction' } } }, c: { v: { format: { kind: 'bps', decimals: 0, currency: null } } } };
  out.pctAsc = ord(p, 'asc', 'v');   // 2 pts, 5 pts (0,05 fraction), 1,5 pt (150 pb) -> c, a, b
  // devises différentes : montants comparés sans conversion
  const cur = t([['usd', { v: 100 }], ['eur', { v: 90 }], ['gbp', { v: 80 }]], { v: { kind: 'currency', decimals: 0, currency: 'EUR' } });
  cur.style.cellStyles = { usd: { v: { format: { kind: 'currency', decimals: 0, currency: 'USD' } } }, gbp: { v: { format: { kind: 'currency', decimals: 0, currency: 'GBP' } } } };
  out.curDesc = ord(cur, 'desc', 'v');
  // dates ISO et JJ/MM/AAAA
  const d = t([['a', { v: '15/03/2026' }], ['b', { v: '2025-12-31' }], ['c', { v: '2026-01-02' }]], { v: { kind: 'date', decimals: 0, currency: null } });
  out.dateAsc = ord(d, 'asc', 'v');
  // textes : ordre fr, casse et accents ignorés, nombres dans le texte en ordre naturel
  const tx = t([['a', { v: 'éte' }], ['b', { v: 'Ete' }], ['c', { v: 'abc' }], ['d', { v: 'Zèbre' }]]);
  out.textAsc = ord(tx, 'asc', 'v');
  // erreurs de formule après les vides, dans les deux sens
  const er = t([['a', { v: { value: null, bindingId: null, formula: { expr: '=1/0', dialect: 'trame-fr-1', state: 'error', error: '#DIV/0!', signature: 'v1:00000000' } } }], ['b', { v: '' }], ['c', { v: 1 }]], { v: N });
  out.errDesc = ord(er, 'desc', 'v');
  // types mélangés, pourcentage mélangé à un nombre : refus
  out.mixed = ord(t([['a', { v: 1 }], ['b', { v: 'x' }]]), 'asc', 'v');
  const mx = t([['a', { v: 1 }], ['b', { v: 2 }]], { v: N }); mx.style.cellStyles = { b: { v: { format: { kind: 'percent', decimals: 1, currency: null } } } };
  out.scales = ord(mx, 'asc', 'v');
  // fusions : horizontale suit sa ligne ; verticale dont les lignes bougent : refus ; clé couverte : refus
  const fh = t([['a', { k: 'A', v: 2, w: '' }], ['b', { k: 'B', v: 1, w: '' }]], { v: N }); fh.content.merges = [{ rowKey: 'a', columnKey: 'v', rowSpan: 1, colSpan: 2 }];
  const ph = TS.plan(fh, 'asc', 'v'); out.mergeH = [ph.ok, ph.ok && ph.element.content.rows.map(r => r.rowKey), ph.ok && ph.element.content.merges];
  const fv = t([['a', { k: 'A', v: 2 }], ['b', { k: '', v: 1 }], ['c', { k: 'C', v: 0 }]], { v: N }); fv.content.merges = [{ rowKey: 'a', columnKey: 'k', rowSpan: 2, colSpan: 1 }];
  out.mergeV = TS.plan(fv, 'asc', 'v').code;
  const fk = t([['a', { k: 'A', v: '' }], ['b', { k: 'B', v: 1 }]], { v: N }); fk.content.merges = [{ rowKey: 'a', columnKey: 'k', rowSpan: 1, colSpan: 2 }];
  out.mergeKey = TS.plan(fk, 'asc', 'v').code;
  // Annuler le tri : tris successifs, puis insertion d'une ligne et suppression d'une autre après tri
  const base = t([['r1', { v: 3 }], ['r2', { v: 1 }], ['r3', { v: 2 }]], { v: N });
  let s1 = TS.plan(base, 'asc', 'v').element; s1 = TS.plan(s1, 'desc', 'v').element;
  out.multi = [s1.content.rows.map(r => r.rowKey), s1.content.sort.originalOrder];
  s1.content.rows.splice(1, 0, { rowKey: 'r9', cells: { v: { value: 7, bindingId: null } } });
  s1.content.rows = s1.content.rows.filter(r => r.rowKey !== 'r2');
  out.restore = TS.restoredOrder(s1).order;
  const back = TS.plan(s1, 'restore', null).element;
  out.restoreMeta = back.content.sort === undefined;
  // en-tête Excel (ligne du corps) jamais déplacé
  out.excelHeader = ord(t([['h', { v: '' }], ['a', { v: 2 }], ['b', { v: 8 }]], { v: N }, { excelLink: { keys: { headerRow: 'h' } } }), 'desc', 'v');
  // D8 : formules réécrites par l'AST du moteur (cellules logiques), correspondance identité transmise à normalize
  const f = (expr) => ({ value: null, bindingId: null, formula: { expr, dialect: 'trame-fr-1', state: 'valid', error: null, signature: 'v1:00000000' } });
  const ff = t([['r1', { b: 2, c: '' }], ['r2', { b: 8, c: '' }], ['r3', { b: 4, c: '' }], ['r4', { b: 6, c: f('=SOMME(B1:B2)') }]], { b: N }); ff.style.showHeader = false;
  const expr = (x) => x.ok ? x.element.content.rows.find(r => r.rowKey === 'r4').cells.c.formula.expr : x.code;
  // r2,r4,r3,r1 : B1:B2 (r1,r2) -> positions 4 et 1 : discontinue, SOMME -> plages d'une ligne (même filtrage des vides)
  out.discontinu = expr(TS.plan(ff, 'desc', 'b'));
  const variante = (e0, b4) => { const x = U.clone(ff); x.content.rows[3].cells.c = f(e0); if (b4 !== undefined) x.content.rows[3].cells.b = { value: b4, bindingId: null }; return expr(TS.plan(x, 'desc', 'b')); };
  out.discontinuRefus = ['=MEDIANE(B1:B2)', '=PERF(B1:B2)', '=SOMME(B1:B2*1)'].map(e0 => variante(e0));
  // r4 = 9 en tête, r1..r3 permutés (positions 4, 2, 3)
  out.index = variante('=INDEX(B1:B3;1)', 9);
  out.somme = variante('=SOMME(B1:B3)+B$1+$B2', 9);              // plage contiguë jamais élargie ; absolus et mixtes suivent leurs données
  out.texte = variante('="B1"&B1', 9);                            // texte littéral jamais réécrit
  out.imbrique = variante('=SOMME(SI(B1:B3>2;1;0))', 9);          // SOMME extérieure ne suffit pas : plage dans SI
  out.ecartype = variante('=ECARTYPE.STANDARD(B1:B3)', 9);        // somme compensée non exacte : exclue
  out.apparie = [variante('=SOMMEPROD(B1:B3;B1:B3)', 9), variante('=SOMMEPROD(B1:B3;B2:B4)', 9), variante('=SOMME.SI(B1:B3;">2")', 9)];
  out.erreur = variante('=SOMME(B1:B3', 9);                       // formule non analysable (préexistante) : plage permutée refusée
  out.erreurRef = variante('=B1+', 9);                            // non analysable mais référence simple : suit ses données
  // D1 : lignes d'en-tête déclarées (content.sort.headerRows) fixes ; sans déclaration : refus explicite avec indication
  const h = t([['h', { v: 'Perf.' }], ['a', { v: 2 }], ['b', { v: 8 }], ['c', { v: 4 }]], { v: N });
  out.sansEntete = ord(h, 'desc', 'v');
  const h1 = TS.setHeaderRow(h, 'h', true).element;
  out.entete = [ord(h1, 'desc', 'v'), ord(h1, 'asc', 'v'), h1.content.sort];
  const h2 = t([['h', { v: 'Perf.' }], ['u', { v: '%' }], ['a', { v: 2 }], ['b', { v: 8 }]], { v: N }); h2.content.sort = { headerRows: ['h', 'u'] };
  out.deuxEntetes = ord(h2, 'desc', 'v');
  out.retrait = TS.setHeaderRow(h1, 'h', false).element.content.sort === undefined;
  // D2 : activation (tri immédiat + règle), changement de sens / colonne, désactivation sans mouvement, Annuler le tri coupe la règle
  const a1 = TS.planAuto(h1, { columnKey: 'v', direction: 'desc' });
  const a2 = TS.planAuto(a1.element, { columnKey: 'v', direction: 'asc' });
  const a0 = TS.planAuto(a2.element, null);
  const ar = TS.plan(a2.element, 'restore', null);
  const bad = TS.planAuto(h, { columnKey: 'v', direction: 'desc' });
  out.auto = [a1.element.content.rows.map(r => r.rowKey), a1.element.content.sort.auto, a2.element.content.rows.map(r => r.rowKey), a2.element.content.sort.auto,
    a0.element.content.rows.map(r => r.rowKey), a0.element.content.sort.auto === undefined, a0.changed,
    ar.element.content.rows.map(r => r.rowKey), ar.element.content.sort, bad.ok, bad.code];
  // A7 ciblé : ordre et valeurs de données libres ; libellé, en-tête Excel, ligne ajoutée, formule refusés
  const xb = t([['h', { k: 'Indice', v: 'Perf' }], ['a', { k: 'CAC 40', v: 2 }], ['b', { k: 'Nasdaq', v: 8 }]], { v: N });
  xb.elementId = 'xl'; xb.excelLink = { name: 'T', keys: { headerRow: 'h', rows: [['CAC 40', 'a'], ['Nasdaq', 'b']], columns: [] } };
  const P = el => ({ slides: [{ elements: [el] }] }), lock = mut => { const a = U.clone(xb); mut(a); return X.lockViolation(P(xb), P(a)); };
  out.a7 = {
    sort: lock(a => { a.content.rows = [a.content.rows[0], a.content.rows[2], a.content.rows[1]]; a.content.sort = { originalOrder: ['h', 'a', 'b'] }; }),
    value: lock(a => { a.content.rows[1].cells.v.value = 5; }),
    style: lock(a => { a.style.cellStyles = { a: { v: { color: '#FF0000' } } }; }),
    label: !!lock(a => { a.content.rows[1].cells.k.value = 'CAC'; }),
    header: !!lock(a => { a.content.rows[0].cells.v.value = 'Rendement'; }),
    addRow: !!lock(a => { a.content.rows.push({ rowKey: 'z', cells: { k: { value: 'X', bindingId: null }, v: { value: 1, bindingId: null } } }); }),
    formula: !!lock(a => { a.content.rows[1].cells.v = f('=1+1'); }),
    link: !!lock(a => { a.excelLink.name = 'Autre'; })
  };
  return out;
}"""


def test_moteur_tri_regles_fusions_formules_restauration_a7(ws):  # noqa: F811
    page, _ = ws()
    page.wait_for_function("DeckMaker.workspace && DeckMaker.workspace.tableSort && DeckMaker.calculationModel && DeckMaker.excelAutomation")
    r = page.evaluate(JS)
    assert r["numAsc"] == ["b", "d", "a", "e", "c"]          # -3, 0, 5, 5 (stable), vide en fin
    assert r["numDesc"] == ["a", "e", "d", "b", "c"]         # 5, 5 (ordre relatif conservé), 0, -3, vide en fin
    assert r["pctAsc"] == ["c", "a", "b"]
    assert r["curDesc"] == ["usd", "eur", "gbp"]             # 100 $, 90 €, 80 £ : aucune conversion
    assert r["dateAsc"] == ["b", "c", "a"]
    assert r["textAsc"] == ["c", "a", "b", "d"]              # éte / Ete égaux : ordre relatif conservé
    assert r["errDesc"] == ["c", "b", "a"]                   # valeur, puis vide, puis erreur de formule
    assert "mélange" in r["mixed"] and "pourcentages" in r["scales"]
    assert r["mergeH"] == [True, ["b", "a"], [{"rowKey": "a", "columnKey": "v", "rowSpan": 1, "colSpan": 2}]]
    assert r["mergeV"] == "merge" and r["mergeKey"] == "merge"
    assert r["multi"] == [["r1", "r3", "r2"], ["r1", "r2", "r3"]]   # originalOrder = ordre AVANT le premier tri
    assert r["restore"] == ["r1", "r9", "r3"]                # r2 supprimée ignorée ; r9 insérée suit sa voisine (r1)
    assert r["restoreMeta"] is True
    assert r["excelHeader"] == ["h", "b", "a"]
    # D8 : plage devenue discontinue -> plages d'une ligne (mêmes cellules logiques, jamais élargie) pour SOMME
    assert r["discontinu"] == "=SOMME(B1:B1;B4:B4)"
    assert r["discontinuRefus"] == ["formula", "formula", "formula"]   # MEDIANE, PERF, plage non directe : refus
    assert r["index"] == "formula"
    assert r["somme"] == "=SOMME(B2:B4)+B$4+$B2"            # plage contiguë jamais élargie ; absolus et mixtes suivent leurs données
    assert r["texte"] == '="B1"&B4'                          # texte littéral jamais réécrit
    assert r["imbrique"] == "formula" and r["ecartype"] == "formula"
    assert r["apparie"] == ["=SOMMEPROD(B2:B4;B2:B4)", "formula", '=SOMME.SI(B2:B4;">2")']
    assert r["erreur"] == "formula" and r["erreurRef"] == "=B4+"
    # D1 : en-têtes déclarés fixes (une ou plusieurs lignes), sinon refus explicite avec indication (jamais de déduction)
    assert "mélange" in r["sansEntete"] and "1re ligne = en-tête" in r["sansEntete"]
    assert r["entete"] == [["h", "b", "c", "a"], ["h", "a", "c", "b"], {"headerRows": ["h"]}]
    assert r["deuxEntetes"] == ["h", "u", "b", "a"] and r["retrait"] is True
    # D2 : activation = tri immédiat + règle ; changement de sens ; « Aucun » sans mouvement ; Annuler le tri coupe la règle
    a = r["auto"]
    assert a[0] == ["h", "b", "c", "a"] and a[1] == {"columnKey": "v", "direction": "desc"}
    assert a[2] == ["h", "a", "c", "b"] and a[3] == {"columnKey": "v", "direction": "asc"}
    assert a[4] == ["h", "a", "c", "b"] and a[5] is True and a[6] is False
    assert a[7] == ["h", "a", "b", "c"] and a[8] == {"headerRows": ["h"]}
    assert a[9] is False and a[10] == "type"                 # activation impossible : refus, rien renvoyé à écrire
    a7 = r["a7"]
    assert a7["sort"] is None and a7["value"] is None and a7["style"] is None
    assert a7["label"] and a7["header"] and a7["addRow"] and a7["formula"] and a7["link"]


def test_contrat_python_content_sort():
    import sys
    from pathlib import Path
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
    from trame import poc2
    erreurs = []
    poc2._controler_tri(None, erreurs.append)
    poc2._controler_tri({"originalOrder": ["r1", "r2"], "last": {"columnKey": "c1", "direction": "asc"}, "auto": None}, erreurs.append)
    poc2._controler_tri({"headerRows": ["r0", "r1"]}, erreurs.append)
    assert erreurs == []
    for mauvais in ({"x": 1}, {"originalOrder": ["r1", "r1"]}, {"originalOrder": [1]}, {"auto": {"columnKey": "c1", "direction": "up"}},
                    {"last": {"columnKey": "c1"}}, [], {"headerRows": ["r1", "r1"]}, {"headerRows": "r1"}):
        e = []
        poc2._controler_tri(mauvais, e.append)
        assert e, mauvais


@pytest.mark.parametrize("sort,ok", [
    ({"originalOrder": ["r1", "r2", "inconnue"], "auto": {"columnKey": "c1", "direction": "desc"}}, True),
    ({"originalOrder": ["r1", "r1"]}, False),
    ({"headerRows": ["r1"], "auto": {"columnKey": "c2", "direction": "asc"}}, True),
    ({"headerRows": ["r1", "r1"]}, False),
    ({"inconnu": True}, False),
    ({"last": {"columnKey": "c1", "direction": "haut"}}, False),
])
def test_contrat_js_et_serveur_content_sort(ws, sort, ok):  # noqa: F811
    page, pid = ws()
    erreurs = page.evaluate("""async ([pid, s]) => { const p = await (await fetch('api/projets/' + pid)).json();
      p.slides[0].elements.find(e => e.kind === 'table').content.sort = s;
      const r = DeckMaker.utils.validateProject(p); return r.ok ? [] : r.errors.map(String); }""", [pid, sort])
    assert (erreurs == []) is ok, erreurs
    if ok:   # le serveur (validation Python) accepte et relit la métadonnée telle quelle
        statut = page.evaluate("""async ([pid, s]) => { const p = await (await fetch('api/projets/' + pid)).json();
          p.slides[0].elements.find(e => e.kind === 'table').content.sort = s;
          const r = await fetch('api/projets/' + pid, {method: 'PUT', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})}); return r.status; }""", [pid, sort])
        assert statut == 200
        relu = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
        assert next(e for e in relu["slides"][0]["elements"] if e["kind"] == "table")["content"]["sort"] == sort


def test_dataloader_liaisons_suivent_les_lignes_et_lecture_perimee_refusee(ws):  # noqa: F811
    """Tableau relié du banc (série fictive « ZZ… ») : après un tri, chaque liaison (bindingId, série, règle de date)
    reste sur sa ligne logique (rowKey) ; l'instantané des lectures collectives change, donc un résultat lancé AVANT le
    tri est refusé en bloc par applyTableAutomation (protection Phase 9 inchangée) ; données reliées préservées."""
    page, pid = ws()
    r = page.evaluate("""async pid => {
      const U = DeckMaker.utils, TS = DeckMaker.workspace.tableSort, TD = DeckMaker.tableData, O = DeckMaker.workspace.ops07;
      const p = await (await fetch('api/projets/' + pid)).json();
      const i = p.slides[0].elements.findIndex(e => e.kind === 'table'), t = p.slides[0].elements[i];
      const cible = x => JSON.stringify([x.row, x.col, x.bindingId, x.seriesId, x.dateRule || null]);
      const avant = TD.reportingTargets(p, true).map(cible).sort(), snap = TD.reportingSnapshot(p);
      let plan = null, col = null;
      for (const c of t.content.columns) for (const d of ['desc', 'asc']) {
        const x = TS.plan(t, d, c.columnKey); if (x.ok && x.changed && !plan) { plan = x; col = c.columnKey + ' ' + d; } }
      if (!plan) return { aucun: true };
      const q = U.clone(p); q.slides[0].elements[i] = plan.element;
      const bid = {}; t.content.rows.forEach(row => Object.keys(row.cells).forEach(k => { if (row.cells[k].bindingId) bid[row.cells[k].bindingId] = row.rowKey + '/' + k; }));
      const bid2 = {}; plan.element.content.rows.forEach(row => Object.keys(row.cells).forEach(k => { if (row.cells[k].bindingId) bid2[row.cells[k].bindingId] = row.rowKey + '/' + k; }));
      return { col, liees: t.bindings.filter(b => b.seriesId).length, cibles: avant.length, memes: JSON.stringify(TD.reportingTargets(q, true).map(cible).sort()) === JSON.stringify(avant),
        ordre: plan.element.content.rows.map(x => x.rowKey).join() !== t.content.rows.map(x => x.rowKey).join(),
        perime: TD.reportingSnapshot(q) !== snap, preserve: O.linkedDataPreserved(t, plan.element).ok,
        identites: JSON.stringify(Object.entries(bid).sort()) === JSON.stringify(Object.entries(bid2).sort()), bindings: JSON.stringify(t.bindings) === JSON.stringify(plan.element.bindings) };
    }""", pid)
    assert not r.get("aucun"), r
    assert r["liees"] > 0 and r["ordre"], r
    assert r["memes"] and r["identites"] and r["bindings"] and r["preserve"], r
    assert r["perime"], r
