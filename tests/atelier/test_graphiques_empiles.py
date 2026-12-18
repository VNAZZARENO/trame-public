"""Graphiques empilés (T05.26) et galerie des types (TASK 14) — vraie application Trame (Edge), faux DataLoader.

1. Calcul d'affichage (chart-render.js › stackSegments) : valeurs jamais modifiées, négatives sous zéro, 100 % exact,
   catégorie de total nul ignorée.
2. Galerie, changement de type sur un graphique existant : empilé puis 100 % puis Courbes (empilement retiré et
   signalé) ; contenu et liaisons identiques ; Annuler / Rétablir ; enregistrement validé par le serveur ; parité JS.
"""
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, enregistrer, noeud
from test_task07_avance import atelier, el_serveur  # noqa: F401

SEGMENTS = """() => {
  const s = (k, ys) => ({seriesKey: k, cachedPoints: ['A', 'B', 'C'].map((x, i) => ({x, y: ys[i]}))});
  const series = [s('s1', [10, 20, 0]), s('s2', [5, -10, 0]), s('s3', [1, null, 0])];
  const avant = JSON.stringify(series), C = DeckMaker.workspace.charts;
  const emp = C.stackSegments(series, ['A', 'B', 'C'], 'stacked', false);
  const pct = C.stackSegments(series, ['A', 'B', 'C'], 'percent', false);
  const air = C.stackSegments(series, ['A', 'B', 'C'], 'stacked', true);
  const axesVides = [];
  for (const type of ['column', 'bar', 'area']) for (const value of [0, null]) {
    const e = DeckMaker.utils.createElement('chart'); e.content.chartType = type; e.style.stacking = 'percent';
    e.content.series[0].cachedPoints.forEach(p => p.y = value);
    const before = JSON.stringify(e), host = document.createElement('div'); C.render(host, e);
    axesVides.push({type, value, same: before === JSON.stringify(e),
      labels: [...host.querySelectorAll('text')].map(t => t.textContent).filter(t => t.endsWith('%'))});
  }
  const b = g => g && [g.lo, g.hi];
  return {inchange: JSON.stringify(series) === avant,
    emp: emp.seg.map(r => r.map(b)), pctB: pct.seg.map(r => b(r[1])), pctMax: Math.max(...pct.extent), pctC: pct.seg.map(r => r[2]),
    airB: air.seg.map(r => b(r[1])), axesVides};
}"""
VALIDE = """([e, stacking]) => { const U = DeckMaker.utils, p = U.createBlankProject(), x = U.clone(e); x.style.stacking = stacking;
  p.slides[0].elements = [x]; return U.validateProject(p).ok; }"""


def test_segments_valeurs_intactes_negatifs_et_100_pourcent_exact(atelier):
    page, _ = atelier
    r = page.evaluate(SEGMENTS)
    assert r["inchange"], "les séries ne sont jamais modifiées"
    # C : valeurs nulles = segments vides [0, 0] (non dessinés) ; s3 en B : absent = rien
    assert r["emp"] == [[[0, 10], [0, 20], [0, 0]], [[10, 15], [-10, 0], [0, 0]], [[15, 16], None, [0, 0]]]
    assert r["pctB"] == [[0, 66.666666667], [-33.333333333, 0], None], "B : 20 / 30 et −10 / 30 (s3 absente = rien)"
    assert r["pctMax"] == 100 and r["pctC"] == [None, None, None], "100 % exact ; catégorie de total nul ignorée"
    assert r["airB"] == [[0, 20], [20, 10], [10, 10]], "aires : [somme précédente, nouvelle somme], absent = 0"
    for axis in r["axesVides"]:
        assert axis["same"] and axis["labels"] == [f"{v}\u202f%" for v in range(0, 101, 20)], axis


def test_galerie_changement_de_type_valeurs_liaisons_et_historique(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-courbe")

    def choisir(nom):
        noeud(page, "el-courbe").click()
        page.get_by_role("tab", name="Création de graphique").click()
        page.locator(".dm-workspace-ribbon").get_by_role("button", name="Modifier le type").click()
        dialogue = page.get_by_role("dialog", name="Modifier le type de graphique")
        assert dialogue.get_by_role("button", name="Secteurs — Camembert").is_disabled(), "conversion impossible : grisée"
        dialogue.get_by_role("button", name=nom, exact=True).click()

    choisir("Histogramme — Empilé")
    choisir("Histogramme — Empilé 100 %")
    enregistrer(page)
    e = el_serveur(page, pid, "el-courbe")
    assert (e["content"]["chartType"], e["style"]["stacking"]) == ("column", "percent")
    assert e["content"]["series"] == avant["content"]["series"] and e["bindings"] == avant["bindings"]
    assert page.evaluate(VALIDE, [e, "percent"]) and not page.evaluate(VALIDE, [{**e, "content": {**e["content"], "chartType": "line"}}, "percent"])
    choisir("Courbes")
    page.locator(".dm-workspace-toast", has_text="Empilement retiré").wait_for(timeout=3000)
    enregistrer(page)
    e = el_serveur(page, pid, "el-courbe")
    assert e["content"]["chartType"] == "line" and "stacking" not in e["style"] and e["content"]["series"] == avant["content"]["series"]
    annuler(page)                                                            # un pas : retour au 100 %
    enregistrer(page)
    assert el_serveur(page, pid, "el-courbe")["style"]["stacking"] == "percent"
