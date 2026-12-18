"""P10.5-02 clôture définitive (reprise V120) : binding-values.js, EXTRAIT de trame-atelier.js par déplacement pur, est
chargé par la VRAIE page Workspace et produit les mêmes changements que l'ancien calcul en ligne (graphique, cellule de
tableau au format conservé, champ numérique d'un texte, lecture impossible). Sonde d'interface ciblée : le scénario
e2e D7 (choix d'une donnée par le catalogue) échoue AVANT d'atteindre ce calcul, à l'identique sur V119 (3c65482 :
attente de la page Dates P9-07), donc il ne peut pas couvrir l'extraction. Données fictives (faux DataLoader local)."""
from __future__ import annotations

from test_integration_d2_d7 import _executer, trame  # noqa: F401  (fixture du module d'intégration : serveur isolé)

SONDE = """async (ids) => {
  const DM = DeckMaker, U = DM.utils, BV = DM.bindingValues;
  const p = await (await fetch('api/projets/' + ids.projet)).json();
  const g3 = p.slides[0].elements.find(e => e.elementId === ids.g3);
  const serie = {seriesId: 'fixture_actions|ZZAQ XX|PX_LAST', universeId: 'fixture_actions'};
  const lus = [{date: '2025-10-31', value: 10.5}, {date: '2025-11-28', value: 11.25}, {date: '2025-12-31', value: 12}];
  const demandes = [];
  const points = (id, n) => { demandes.push([id, n]); return Promise.resolve(lus); };
  const dateFr = d => d.split('-').reverse().join('/');
  const out = {frozen: Object.isFrozen(BV), cles: Object.keys(BV)};
  out.graphique = await BV.valeurs(g3, g3.content.series[0].bindingId, serie, points, dateFr);
  const t = U.createElement('table'), r0 = t.content.rows[0], c0 = t.content.columns[0].columnKey;
  const b = {bindingId: U.createId('binding'), role: 'cell', seriesId: null, universeId: null};
  t.bindings.push(b); r0.cells[c0].bindingId = b.bindingId; r0.cells[c0].value = 'ancien texte';
  out.tableau = await BV.valeurs(t, b.bindingId, serie, points, dateFr);
  const x = U.createElement('text'), bt = {bindingId: U.createId('binding'), role: 'cell'};
  x.bindings = [bt]; x.content.paragraphs = [{runs: [{text: '', field: {fieldId: 'f1', bindingId: bt.bindingId}}]}];
  out.texte = await BV.valeurs(x, bt.bindingId, serie, points, dateFr);
  out.erreur = await BV.valeurs(g3, g3.content.series[0].bindingId, serie, () => Promise.reject(new Error('panne fictive')), dateFr);
  out.demandes = demandes;
  return out;
}"""


def _sonde(page, ids):
    r = page.evaluate(SONDE, ids)
    assert r["frozen"] and r["cles"] == ["valeurs"]
    g = r["graphique"]
    assert g["changes"][0]["value"] == [{"x": "2025-10-31", "y": 10.5}, {"x": "2025-11-28", "y": 11.25}, {"x": "2025-12-31", "y": 12}]
    assert g["changes"][0]["path"].endswith(".cachedPoints") and g["message"].startswith("Série reliée : 3 fins de mois, jusqu'au 31/12/2025.")
    assert r["demandes"][0][0] == "fixture_actions|ZZAQ XX|PX_LAST" and 6 <= r["demandes"][0][1] <= 260   # max(6, min(260, …))
    t = r["tableau"]
    assert t["changes"][0]["value"] == "12,00" and t["message"] == "Cellule reliée : dernière valeur 12,00 au 31/12/2025."   # texte → nombre mis en forme
    assert r["texte"]["numericValue"]["value"] == 12 and r["texte"]["changes"] == []
    assert r["erreur"] == {"error": "Graphique inchangé : lecture de la nouvelle série impossible (panne fictive)."}


def test_binding_values_extrait_dans_la_page_workspace(trame):  # noqa: F811
    _executer(trame, _sonde)
