"""P10-11 — contrat facultatif de style.axisX (min/max ISO, labelFormat, ticks) : mêmes verdicts en JS (validateProject) et côté
serveur (PUT puis relecture) ; anciens projets inchangés (clés absentes)."""
import pytest

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401

CAS = [
    ("el-courbe", {"labelFormat": "full", "ticks": {"mode": "smart", "keepLast": True, "majorStep": 3, "majorUnit": "months", "minorStep": 1, "minorUnit": "months"}}, True),
    ("el-courbe", {"min": "2026-05-31", "max": "2026-09-30"}, True),
    ("el-courbe", {"min": "2026-09-30", "max": "2026-05-31"}, False),         # min >= max
    ("el-courbe", {"min": "2026-02-30"}, False),                               # date impossible
    ("el-courbe", {"min": 3}, False),                                          # nombre sur un axe de dates
    ("el-courbe", {"labelFormat": "short"}, False),                            # format de catégorie sur des dates
    ("el-courbe", {"ticks": {"mode": "auto"}}, False),
    ("el-courbe", {"ticks": {"majorStep": 0}}, False),
    ("el-courbe", {"ticks": {"majorUnit": "weeks"}}, False),
    ("el-courbe", {"ticks": {"inconnu": 1}}, False),
    ("el-nuage", {"min": 7.5, "max": 12, "ticks": {"mode": "classic", "majorStep": 2}}, True),
    ("el-nuage", {"min": "2026-01-01"}, False),                                # date sur un axe numérique
    ("el-nuage", {"ticks": {"majorUnit": "months"}}, False),                   # unité de date sur un axe numérique
    ("el-courbe", {"timeScale": "time"}, True),
    ("el-courbe", {"timeScale": "index"}, True),
    ("el-courbe", {"timeScale": "jour"}, False),
    ("el-courbe", {}, True),                                                   # ancien format : aucune clé nouvelle
]


@pytest.mark.parametrize("eid,patch,ok", CAS)
def test_parite_js_serveur(ws, eid, patch, ok):  # noqa: F811
    page, pid = ws()
    r = page.evaluate("""async ([pid, eid, patch]) => {
      const p = await (await fetch('api/projets/' + pid)).json(), e = p.slides[0].elements.find(x => x.elementId === eid);
      e.style.axisX = Object.assign({}, e.style.axisX || {show: true, title: null}, patch);
      return {js: DeckMaker.utils.validateProject(p).ok, corps: {projet: p, auteur: 'Test', base: p.trame.revision}};
    }""", [pid, eid, patch])
    assert r["js"] is ok, r["js"]
    rep = page.request.put(page.url.split("/projets/")[0] + "/api/projets/" + pid, data=r["corps"])   # hors page : un refus 422 attendu n'est pas une erreur de console
    assert (rep.status == 200) is ok, rep.status
