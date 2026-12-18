"""P11-08 PATCH V154 (D1) — une actualisation n'est « complète » (project.reportingDate + marqueur pitContract) que si TOUTES les
automatisations dépendantes du PIT ont été actualisées avec la même ancre. Vrai moteur JavaScript (DeckMaker.recalculation), hôte simulé,
DataLoader synthétique avec observations antérieures ET postérieures (aucun look-ahead). Reproduction du défaut V152 : tableau actualisé,
graphique (ou camembert) relatif non inclus → `complete: true` à tort."""
import pytest
from test_p7_batch10a_finance import engine  # noqa: F401
from test_p7_cache_recalculation import runtime  # noqa: F401  (fixture du moteur)

SCENE = """async s => {
  const D = DeckMaker; window.TRAME_PARIS_TODAY = '2026-12-01';
  const table = D.utils.createElement('table'); table.elementId = 't'; table.style.showHeader = false;
  table.bindings = [{ bindingId: 'b', role: 'cell', seriesId: 'syn|A|NAV', universeId: 'u', dateRule: { kind: 'report' } }];
  table.content.rows[0].cells.c1 = { value: 12, bindingId: 'b' };
  const els = [table];
  const chart = (rule) => ({ kind: 'chart', elementId: 'g', content: { chartType: 'line', xKind: 'date', series: [{ seriesKey: 's1', bindingId: 'cb', cachedPoints: [] }], slices: [] },
    bindings: [{ bindingId: 'cb', role: 'series', seriesId: 'syn|B|NAV', universeId: 'u', dateRule: rule }] });
  const pie = (rule) => ({ kind: 'chart', elementId: 'p', content: { chartType: 'pie', xKind: 'category', series: [], slices: [{ sliceKey: 'p1', bindingId: 'pb', value: 5 }] },
    bindings: [{ bindingId: 'pb', role: 'cell', seriesId: 'syn|C|NAV', universeId: 'u', dateRule: rule }] });
  const text = { kind: 'text', elementId: 'x', content: { paragraphs: [{ runs: [{ text: '', field: { bindingId: 'tb', format: { kind: 'number' }, value: 1 } }] }] },
    bindings: [{ bindingId: 'tb', role: 'cell', seriesId: 'syn|D|NAV', universeId: 'u', dateRule: { kind: 'report', reference: '2026-08-31' } }] };   // ancienne référence manuelle : inerte
  if (s === 'graphique_relatif') els.push(chart({ kind: 'ytd' }));
  if (s === 'graphique_fin_fixe') els.push(chart({ kind: 'offset', n: 3, unit: 'months', reference: '2026-06-30' }));
  if (s === 'graphique_date_fixe') els.push(chart({ kind: 'fixed', date: '2026-06-30' }));
  if (s === 'camembert_relatif') els.push(pie({ kind: 'report' }));
  if (s === 'camembert_date_fixe') els.push(pie({ kind: 'fixed', date: '2026-06-30' }));
  if (s === 'texte_dataloader') els.push(text);
  const project = { projectId: 'p', reportingDate: '2026-08-31', slides: [{ slideId: 's', elements: els }] };
  let applies = 0, meta = 'jamais', reads = [];
  const c = D.recalculation.create({ getProject: () => structuredClone(project),
    points: id => { reads.push(id); if (s === 'echec') return Promise.reject(Error('DataLoader indisponible'));
      return [{ date: '2026-08-31', value: 10 }, { date: '2026-11-30', value: 12 }, { date: '2026-12-02', value: 99 }]; },   // 12/02 = futur du PIT 12/01
    apply: (before, updates, force, m) => { applies++; meta = m; return { ok: true, updates }; } });
  const r = await c.run(true);
  return { applies, meta, reads, ok: r.ok, state: c.state(), partial: r.partial || null };
}"""


@pytest.mark.parametrize("scene", ["table_seul", "texte_dataloader", "graphique_date_fixe", "graphique_fin_fixe", "camembert_date_fixe"])
def test_complete_quand_toutes_les_automatisations_dependantes_sont_actualisees(runtime, scene):
    r = runtime.evaluate(SCENE, scene)
    assert r["applies"] == 1 and r["meta"]["complete"] is True and r["meta"]["anchor"] == "2026-12-01", r
    assert r["state"]["kind"] == "fresh" and r["partial"] is None
    assert len(r["reads"]) == len(set(r["reads"]))                                         # une lecture par série, aucune lecture ajoutée


@pytest.mark.parametrize("scene,famille", [("graphique_relatif", "graphique"), ("camembert_relatif", "camembert")])
def test_jamais_complete_si_une_automatisation_relative_n_est_pas_actualisee(runtime, scene, famille):
    r = runtime.evaluate(SCENE, scene)
    assert r["applies"] == 1 and r["ok"] is True                                            # le périmètre actualisé (tableau) réussit
    assert r["meta"]["complete"] is False and r["meta"]["anchor"] == "2026-12-01", r        # mais ne certifie JAMAIS la présentation entière
    assert r["state"]["kind"] == "warning" and "partielle" in r["state"]["message"] and "pas entièrement" in r["state"]["message"]
    assert r["partial"] and r["partial"][0]["elementId"] in ("g", "p")
    assert "syn|B|NAV" not in r["reads"] and "syn|C|NAV" not in r["reads"]                  # aucune nouvelle lecture financière introduite


def test_echec_n_avance_jamais_la_derniere_actualisation_complete(runtime):
    r = runtime.evaluate(SCENE, "echec")
    assert r["applies"] == 0 and r["ok"] is False and r["meta"] == "jamais" and r["state"]["kind"] == "failure"
