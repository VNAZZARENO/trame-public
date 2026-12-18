"""P10-12 — réglages de l'axe Y (limites, graduations, format des valeurs) conservés après des actualisations DataLoader RÉELLES sur un graphique
à DEUX séries reliées (faux DataLoader déterministe à la frontière HTTP, vrais moteurs de liaison). Identifiants, noms, couleurs, liaisons et
valeurs brutes (aucun ×100 malgré le format Pourcentage) vérifiés ; limite manuelle conservée, limite automatique recalculée."""
import json
import re

from test_panneau_donnees import atelier, trame, ouvrir_donnees, remplacer, choisir, valider, projet_serveur  # noqa: F401
from test_p10_01_d9a_dataloader import ajouter, enregistrer, graphe_de, AQ

AXE_Y = {"show": True, "title": "Valeur", "min": 0, "max": None, "format": {"kind": "percent", "decimals": 2, "currency": None},
         "ticks": {"majorStep": 5, "minorMode": "custom", "minorStep": 1}}


def etiquettes_y(page, gid):
    t = page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg text.dm-workspace-chart__label`)].map(t => t.textContent)", gid)
    return [x.strip() for x in t if re.match(r"^-?[\d\s  ]+([,.]\d+)?\s?%$", x.strip())]


def test_axe_y_conserve_apres_actualisations_multi_series(atelier):  # noqa: F811
    page, ids = atelier
    gid = ids["graphe"]
    ajouter(page, ids, """const g = p.slides.flatMap(s => s.elements).find(e => e.kind === 'chart'), s1 = g.content.series[0];
      g.bindings.push({ bindingId: 'bnd-zzaq', role: 'series', label: 'Série ZZAQ', seriesId: '%s', universeId: 'fixture_actions' });
      g.content.series.push({ seriesKey: 's2', label: 'ZZAQ', bindingId: 'bnd-zzaq', cachedPoints: s1.cachedPoints.map(q => ({ x: q.x, y: 1 })) });
      g.style.seriesStyles.s2 = Object.assign({}, g.style.seriesStyles[s1.seriesKey], { color: '#1BAF7A' }); g.style.showLegend = true;
      g.style.axisY = %s;""" % (AQ, json.dumps(AXE_Y)))
    g0 = graphe_de(enregistrer(page, ids), gid)
    k1 = g0["content"]["series"][0]["seriesKey"]
    ref = {"cles": [s["seriesKey"] for s in g0["content"]["series"]], "noms": [s["label"] for s in g0["content"]["series"]],
           "couleurs": {k: v["color"] for k, v in g0["style"]["seriesStyles"].items()}, "liaisons": [(b["bindingId"], b["seriesId"]) for b in g0["bindings"]],
           "axe": json.dumps(g0["style"]["axisY"], sort_keys=True)}
    assert g0["style"]["axisY"]["format"]["kind"] == "percent" and g0["style"]["axisY"]["min"] == 0
    brutes = []
    for tour, (rang, serie) in enumerate([(1, AQ), (0, g0["bindings"][0]["seriesId"]), (1, AQ)]):
        if tour == 2:
            page.reload()
            page.wait_for_selector(".dm-workspace-slide [data-dm-element-id] svg")
        ouvrir_donnees(page, gid)
        remplacer(page, rang)
        choisir(page, serie.split("|")[1], serie)
        valider(page)
        g = graphe_de(enregistrer(page, ids), gid)
        assert [s["seriesKey"] for s in g["content"]["series"]] == ref["cles"] and [s["label"] for s in g["content"]["series"]] == ref["noms"], tour   # identifiants et noms
        assert {k: v["color"] for k, v in g["style"]["seriesStyles"].items()} == ref["couleurs"], tour                                           # couleurs
        assert [(b["bindingId"], b["seriesId"]) for b in g["bindings"]] == ref["liaisons"], tour                                                  # liaisons
        assert json.dumps(g["style"]["axisY"], sort_keys=True) == ref["axe"], tour                                                                # aucun réglage Y modifié par l'actualisation
        brutes.append([[q["y"] for q in s["cachedPoints"]] for s in g["content"]["series"]])
    assert any(q != 1 for q in brutes[0][1])                                                              # valeurs réellement relues du DataLoader
    assert all(isinstance(q, (int, float)) and 0 <= q <= 12 for s in brutes[-1] for q in s)               # valeurs brutes (1…12) : jamais multipliées par 100 par le format %
    etiq = etiquettes_y(page, gid)
    assert etiq and all(re.search(r"[,.]\d{2}\s?%$", e) for e in etiq), etiq                                # format Pourcentage, 2 décimales, rendu réel
    vals = [float(re.sub(r"[^\d,.\-]", "", e).replace(",", ".")) for e in etiq]
    assert min(vals) == 0 and max(vals) >= max(q for s in brutes[-1] for q in s)                           # minimum manuel conservé ; maximum automatique adapté aux nouvelles valeurs
