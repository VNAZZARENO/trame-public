"""P10-13 — quadrillage personnalisé sur un graphique RELIÉ à deux séries, actualisées par le faux DataLoader (frontière HTTP, vrais moteurs) :
quadrillage automatique adapté à la nouvelle échelle (amplitude 300 → 12), réglages du quadrillage, des axes, identifiants, noms, couleurs,
liaisons et valeurs intacts ; sauvegarde puis F5. JSON avant / après joints aux preuves."""
import json
import os
from pathlib import Path

from test_panneau_donnees import atelier, trame, ouvrir_donnees, remplacer, choisir, valider, GRAPHE  # noqa: F401
from test_p10_01_d9a_dataloader import ajouter, enregistrer, graphe_de, AQ

GRILLE = {"value": {"color": "#2F6FD0", "widthPt": 1, "intensity": "medium"},
          "category": {"show": True, "every": 2, "minor": True, "dash": "dot", "color": "#C08A3E"}}


def mesure(page, gid):
    return page.evaluate("""id => { const s = document.querySelector(`.dm-workspace-slide [data-dm-element-id='${id}'] svg`);
      const L = [...s.querySelectorAll('line[data-dm-grid]')];
      return { h: L.filter(l => l.getAttribute('data-dm-grid') === 'value').map(l => +l.getAttribute('y1')),
               v: L.filter(l => l.getAttribute('data-dm-grid') === 'category').length, vm: L.filter(l => l.getAttribute('data-dm-grid') === 'category-minor').length,
               styles: [...new Set(L.map(l => l.getAttribute('style')))].sort(),
               ylabels: [...s.querySelectorAll('text.dm-workspace-chart__label')].filter(t => t.getAttribute('text-anchor') === 'end').map(t => t.textContent) }; }""", gid)


def test_quadrillage_dataloader_deux_series_amplitude_f5(atelier):  # noqa: F811
    page, ids = atelier
    gid = ids["graphe"]
    ajouter(page, ids, """const g = p.slides.flatMap(s => s.elements).find(e => e.kind === 'chart'), s1 = g.content.series[0];
      s1.cachedPoints = s1.cachedPoints.map((q, i) => ({ x: q.x, y: 60 * (i + 1) }));
      g.bindings.push({ bindingId: 'bnd-zzaq', role: 'series', label: 'Série ZZAQ', seriesId: '%s', universeId: 'fixture_actions' });
      g.content.series.push({ seriesKey: 's2', label: 'ZZAQ', bindingId: 'bnd-zzaq', cachedPoints: s1.cachedPoints.map((q, i) => ({ x: q.x, y: 30 * (i + 1) })) });
      g.style.seriesStyles.s2 = Object.assign({}, g.style.seriesStyles[s1.seriesKey], { color: '#1BAF7A' });
      g.style.axisY = { show: true, title: null, min: 0, max: null, format: { kind: 'number', decimals: 0, currency: null } };
      g.style.gridlines = %s;""" % (AQ, json.dumps(GRILLE)))
    g0 = graphe_de(enregistrer(page, ids), gid)
    m0 = mesure(page, gid)
    ref = {"cles": [s["seriesKey"] for s in g0["content"]["series"]], "noms": [s["label"] for s in g0["content"]["series"]],
           "couleurs": {k: v["color"] for k, v in g0["style"]["seriesStyles"].items()}, "liaisons": [(b["bindingId"], b["seriesId"]) for b in g0["bindings"]],
           "axes": json.dumps([g0["style"].get("axisX"), g0["style"]["axisY"]], sort_keys=True), "grille": g0["style"]["gridlines"]}
    # axe de dates du graphique : lignes verticales aux graduations X ; « toutes les 2 » et intermédiaires conservés dans le modèle mais non
    # appliqués (non reproductibles par PowerPoint sur un axe de dates sans intervalle secondaire X)
    assert ref["grille"] == GRILLE and m0["v"] and m0["vm"] == 0
    for rang, serie in ((0, GRAPHE), (1, AQ)):                                                    # actualisation réelle des deux séries
        ouvrir_donnees(page, gid)
        remplacer(page, rang)
        choisir(page, serie.split("|")[1], serie)
        valider(page)
    g1 = graphe_de(enregistrer(page, ids), gid)
    m1 = mesure(page, gid)
    relues = [[q["y"] for q in s["cachedPoints"]] for s in g1["content"]["series"]]
    assert relues[0] == relues[1] and relues[0] and all(7 <= v <= 12 for v in relues[0]), relues   # nouvelles valeurs (rampe du DataLoader)
    assert m1["ylabels"] != m0["ylabels"] and len(m1["h"]) == len(m1["ylabels"])                  # quadrillage automatique = nouvelles graduations
    assert m1["styles"] == m0["styles"]                                                            # apparence conservée
    for g in (g1,):
        assert [s["seriesKey"] for s in g["content"]["series"]] == ref["cles"] and [s["label"] for s in g["content"]["series"]] == ref["noms"]
        assert {k: v["color"] for k, v in g["style"]["seriesStyles"].items()} == ref["couleurs"]
        assert [(b["bindingId"], b["seriesId"]) for b in g["bindings"]] == ref["liaisons"]
        assert json.dumps([g["style"].get("axisX"), g["style"]["axisY"]], sort_keys=True) == ref["axes"] and g["style"]["gridlines"] == GRILLE
    page.reload()                                                                                  # F5
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{gid}'] svg")
    m2 = mesure(page, gid)
    assert m2 == m1, (m1, m2)
    if os.environ.get("TRAME_P10_PREUVES"):
        d = Path(os.environ["TRAME_P10_PREUVES"]) / "dataloader"
        d.mkdir(parents=True, exist_ok=True)
        (d / "P10-13_graphique_avant.json").write_text(json.dumps(g0, ensure_ascii=False, indent=1), encoding="utf-8")
        (d / "P10-13_graphique_apres_actualisation.json").write_text(json.dumps(g1, ensure_ascii=False, indent=1), encoding="utf-8")
        (d / "P10-13_mesures.json").write_text(json.dumps({"avant": m0, "apres": m1, "apres_F5": m2}, ensure_ascii=False, indent=1), encoding="utf-8")
