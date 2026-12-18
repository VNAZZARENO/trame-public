"""Actualisation globale et graphiques à période (08/12/2026) dans le VRAI Workspace : une série de graphique enregistrée avec une
période RELATIVE et sa fréquence (contrat P12-16) est relue par « Actualiser les données + recalculer », à la date d'arrêté de
l'opération (ici clôture de la veille : 04/12 un lundi 07/12) ; points et observation {fin demandée, dernière observation} écrits dans
la même transaction ; l'actualisation est COMPLÈTE (plus « partielle »). Sans fréquence : comportement historique (partielle)."""
from __future__ import annotations

import sys
from pathlib import Path

from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_arrete_veille_workspace import scene  # noqa: E402
from test_p11_08_workspace import STATUT, actualiser_tout  # noqa: E402
from test_p11_10_workspace import enregistrer, env, ouvrir, projet  # noqa: E402,F401

GRAPHIQUE = """async ([id, frequence, regle]) => {
  const p = await (await fetch('api/projets/' + id)).json();
  const b = { bindingId: 'bg1', role: 'series', label: 'ZZF01', seriesId: 'fixture_fonds|ZZF01 XX|NAV', universeId: 'fixture_fonds',
              dateRule: regle || { kind: 'offset', n: 1, unit: 'months' } };
  if (frequence) b.frequency = frequence;
  p.slides[0].elements.push({ elementId: 'gp', kind: 'chart', name: 'Graphique (aires)', description: '', locked: false,
    layout: { x: 0.05, y: 0.6, width: 0.4, height: 0.3, rotation: 0 }, detection: { detected: true, origin: 'user-inserted' },
    bindings: [b],
    content: { chartType: 'area', xKind: 'date', series: [{ seriesKey: 's1', label: 'ZZF01', bindingId: 'bg1',
      cachedPoints: [{ x: '2026-10-30', y: 1 }, { x: '2026-11-02', y: 2 }] }] },
    style: { title: 'ZZF01', showTitle: true, showLegend: false, legendPosition: 'top', fontFamily: 'Roboto', fontSizePt: 11,
      background: null, showGridlines: true, seriesStyles: { s1: { color: '#002060', lineWidthPt: 1.5, showMarkers: false } } } });
  const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision, calculationContract: 'trame-calc-1' }) });
  if (!r.ok) throw Error(await r.text());
}"""


def preparer(ouvrir, env, frequence, regle=None):
    page, pid = scene(ouvrir, env, True)
    page.evaluate(GRAPHIQUE, [pid, frequence, regle])
    page.goto(env["base"] + "/projets/" + pid)
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='gp']")
    return page, pid


def graphique(p):
    e = next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == "gp")
    return e["bindings"][0], e["content"]["series"][0]["cachedPoints"]


def test_graphique_a_periode_relu_par_l_actualisation(ouvrir, env):
    page, pid = preparer(ouvrir, env, "daily")
    actualiser_tout(page)
    expect(page.locator(STATUT)).to_have_attribute("data-state", "fresh", timeout=20000)
    assert "partielle" not in page.locator(STATUT).get_attribute("title")
    p = enregistrer(page, pid)
    b, pts = graphique(p)
    assert pts == [{"x": "2026-11-27", "y": 11.0}, {"x": "2026-12-04", "y": 12.0}]     # du 04/11 au 04/12 ; jamais le 07/12 (99)
    assert b["observation"] == {"requested": "2026-12-04", "observed": "2026-12-04"}
    assert b["dateRule"] == {"kind": "offset", "n": 1, "unit": "months"} and b["frequency"] == "daily"
    assert p["reportingDate"] == "2026-12-04"
    assert graphique(projet(page, pid))[0]["observation"]["requested"] == "2026-12-04"   # accepté et enregistré par le serveur


def test_sans_frequence_reste_partielle(ouvrir, env):
    page, pid = preparer(ouvrir, env, None)
    actualiser_tout(page)
    expect(page.locator(STATUT)).to_have_attribute("data-state", "warning", timeout=20000)
    assert "partielle" in page.locator(STATUT).get_attribute("title")
    b, pts = graphique(enregistrer(page, pid))
    assert "observation" not in b and pts[0] == {"x": "2026-10-30", "y": 1}


def test_debut_fixe_fin_glissante_relu(ouvrir, env):
    """Début fixe (création d'un fonds, 31/12 d'un YTD) sans fin fixe : la fin suit la date d'arrêté, la série est relue."""
    page, pid = preparer(ouvrir, env, "daily", {"kind": "fixed", "date": "2026-11-01"})
    actualiser_tout(page)
    expect(page.locator(STATUT)).to_have_attribute("data-state", "fresh", timeout=20000)
    b, pts = graphique(enregistrer(page, pid))
    assert pts == [{"x": "2026-11-27", "y": 11.0}, {"x": "2026-12-04", "y": 12.0}]
    assert b["observation"] == {"requested": "2026-12-04", "observed": "2026-12-04"} and b["dateRule"] == {"kind": "fixed", "date": "2026-11-01"}
