"""P10-12 (D3-D) — scénario DataLoader synthétique : intervalle secondaire personnalisé valide, rendu temporairement incompatible par de
nouvelles données (repli automatique effectivement dessiné), puis de nouveau compatible après une actualisation DataLoader RÉELLE (faux
DataLoader déterministe à la frontière HTTP, rampe 1…12) : intervalle personnalisé réappliqué. Réglage, valeurs, identifiants, liaisons,
noms et couleurs des séries intacts à chaque étape."""
import json

from test_panneau_donnees import atelier, trame, ouvrir_donnees, remplacer, choisir, valider, GRAPHE  # noqa: F401
from test_p10_01_d9a_dataloader import ajouter, enregistrer, graphe_de, AQ
from test_p10_12_d3d_rendu import mineures, au_milieu

AXE_Y = {"show": True, "title": None, "min": 0, "max": None, "format": {"kind": "number", "decimals": 1, "currency": None},
         "ticks": {"minorMode": "custom", "minorStep": 2}}


def test_d3d_dataloader_incompatible_puis_compatible(atelier):  # noqa: F811
    page, ids = atelier
    gid = ids["graphe"]
    # données initiales larges (jusqu'à 300) : intervalle 2 valide (150 graduations)
    ajouter(page, ids, """const g = p.slides.flatMap(s => s.elements).find(e => e.kind === 'chart'), s1 = g.content.series[0];
      s1.cachedPoints = s1.cachedPoints.map((q, i) => ({ x: q.x, y: Math.min(300, 60 * (i + 1)) }));
      g.bindings.push({ bindingId: 'bnd-zzaq', role: 'series', label: 'Série ZZAQ', seriesId: '%s', universeId: 'fixture_actions' });
      g.content.series.push({ seriesKey: 's2', label: 'ZZAQ', bindingId: 'bnd-zzaq', cachedPoints: s1.cachedPoints.map((q, i) => ({ x: q.x, y: Math.min(300, 30 * (i + 1)) })) });
      g.style.seriesStyles.s2 = Object.assign({}, g.style.seriesStyles[s1.seriesKey], { color: '#1BAF7A' });
      g.style.axisY = %s;""" % (AQ, json.dumps(AXE_Y)))
    g0 = graphe_de(enregistrer(page, ids), gid)
    ref = {"cles": [s["seriesKey"] for s in g0["content"]["series"]], "noms": [s["label"] for s in g0["content"]["series"]],
           "couleurs": {k: v["color"] for k, v in g0["style"]["seriesStyles"].items()},
           "liaisons": [(b["bindingId"], b["seriesId"]) for b in g0["bindings"]], "axe": json.dumps(g0["style"]["axisY"], sort_keys=True)}

    def controle(etape):
        g = graphe_de(enregistrer(page, ids), gid)
        assert [s["seriesKey"] for s in g["content"]["series"]] == ref["cles"] and [s["label"] for s in g["content"]["series"]] == ref["noms"], etape
        assert {k: v["color"] for k, v in g["style"]["seriesStyles"].items()} == ref["couleurs"], etape
        assert [(b["bindingId"], b["seriesId"]) for b in g["bindings"]] == ref["liaisons"], etape
        assert json.dumps(g["style"]["axisY"], sort_keys=True) == ref["axe"], etape                  # réglage personnalisé conservé
        return g, mineures(page, gid)

    _, m = controle("initial")
    modes = [m["mode"]]
    assert len(m["mineures"]) > 50, m
    # nouvelles données (amplitude 0,5) : intervalle 2 inapplicable → repli automatique effectif
    ajouter(page, ids, """const g = p.slides.flatMap(s => s.elements).find(e => e.kind === 'chart');
      g.content.series.forEach((s, k) => { s.cachedPoints = s.cachedPoints.map((q, i) => ({ x: q.x, y: Math.min(0.5, 0.1 * (i + 1) / (k + 1)) })); });""")
    g, m = controle("incompatible")
    assert m["mineures"] and au_milieu(m), m                                                         # V86 : aucune graduation dessinée
    modes.append(m["mode"])
    # actualisations DataLoader réelles des deux séries (rampe 1…12) : échelle 0…15, intervalle 2 de nouveau compatible → réappliqué
    for rang, serie in ((0, GRAPHE), (1, AQ)):
        ouvrir_donnees(page, gid)
        remplacer(page, rang)
        choisir(page, serie.split("|")[1], serie)
        valider(page)
    g, m = controle("compatible")
    relues = [[q["y"] for q in s["cachedPoints"]] for s in g["content"]["series"]]
    assert relues[0] == relues[1] == list(range(7, 13)), relues                                       # rampe du DataLoader (période du graphique), intacte
    assert len(m["mineures"]) == 8, m                                                                # 0 ; 2 ; … ; 14 dans [0 ; 15]
    assert modes + [m["mode"]] == ["custom", "fallback", "custom"], modes
