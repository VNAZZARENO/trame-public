"""P10-10 — DataLoader multi-séries : marges asymétriques conservées après VRAIE actualisation des deux séries (changement d'amplitude), F5 ;
noms, identifiants, couleurs, liaisons intacts. Faux DataLoader HTTP. Données synthétiques."""
import json
import os
from pathlib import Path

import test_panneau_donnees as TPD
from test_panneau_donnees import trame  # noqa: F401
from test_personnalisation import enregistrer
from test_task07_avance import relier
from test_task26_personnaliser import atelier  # noqa: F401
from test_p10_07_dataloader_multi import el, modifier, valeurs

MARGES = {"mode": "custom", "top": 30, "right": 4, "bottom": 12, "left": 40}


def test_marges_conservees_apres_actualisation_et_amplitude(atelier):  # noqa: F811
    page, ids = atelier
    pid, eid = ids["projet"], ids["lie"]
    phase = {"n": 1}
    original = TPD._FauxDataLoader.do_GET

    def patche(self):
        if self.path.split("?")[0].rstrip("/").endswith("/series"):
            ticker = TPD.parse_qs(TPD.urlparse(self.path).query)["tickers"][0]
            a = ticker == "ZZAP XX"
            k = 1 if phase["n"] == 1 else 1000                                       # amplitude x1000 au 2e jeu
            vals = [float(m) * k if a else (100.0 + m) * k for m in range(1, 13)]
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"dates": [f"2025-{m:02d}-28" for m in range(1, 13)], "tickers": [ticker], ticker: vals}).encode())
            return
        original(self)

    def actualiser():
        page.locator(".dm-workspace-ribbon").get_by_role("tab", name="Accueil", exact=True).click()
        relier(page, eid, 0, "ZZAP XX")
        enregistrer(page)
        relier(page, eid, 1, "ZZAQ XX")
        enregistrer(page)

    TPD._FauxDataLoader.do_GET = patche
    try:
        modifier(page, pid, eid,
                 "const b = { bindingId: 'binding-test-s2', role: 'series', label: 'Série 2', seriesId: null, universeId: null };"
                 " e.bindings.push(b); e.content.series.push({ seriesKey: 's2', label: 'Série 2', bindingId: b.bindingId, cachedPoints: [{ x: '2025-01-28', y: 1 }] });"
                 " e.style.seriesStyles = e.style.seriesStyles || {}; e.style.seriesStyles.s2 = { color: '#1BAF7A' };"
                 " e.style.chartMargins = " + json.dumps(MARGES) + ";")
        actualiser()
        avant = el(page, pid, eid)
        zone = lambda: page.evaluate("id => JSON.parse(document.querySelector('[data-dm-element-id=\"' + id + '\"] svg.dm-workspace-chart').getAttribute('data-chart-parts')).plot", eid)
        z1 = zone()
        assert avant["style"]["chartMargins"] == MARGES and z1 and z1[2] > 0 and z1[3] > 0
        phase["n"] = 2
        actualiser()
        apres = el(page, pid, eid)
        assert valeurs(apres) != valeurs(avant) and valeurs(apres)[0][-1] == 12000.0
        assert apres["style"]["chartMargins"] == MARGES and apres["layout"] == avant["layout"]
        z2 = zone()
        assert z2 and z2[2] > 0 and z2[3] > 0
        for cle in ("label", "seriesKey", "bindingId"):
            assert [s[cle] for s in apres["content"]["series"]] == [s[cle] for s in avant["content"]["series"]]
        assert [b["bindingId"] for b in apres["bindings"]] == [b["bindingId"] for b in avant["bindings"]]
        assert apres["style"]["seriesStyles"] == avant["style"]["seriesStyles"]
        page.reload()
        page.wait_for_selector(f"[data-dm-element-id='{eid}'] svg")
        f5 = el(page, pid, eid)
        assert f5["style"]["chartMargins"] == MARGES and valeurs(f5) == valeurs(apres)
        d = os.environ.get("TRAME_P6_AUDIT_DIR")
        if d:
            Path(d, "dataloader_marges.json").write_text(json.dumps({k: {"chartMargins": e["style"]["chartMargins"], "layout": e["layout"], "valeurs": valeurs(e),
                "series": [(s["seriesKey"], s["label"], s["bindingId"]) for s in e["content"]["series"]], "couleurs": e["style"]["seriesStyles"]}
                for k, e in (("avant", avant), ("apres_actualisation", apres), ("apres_f5", f5))}, ensure_ascii=False, indent=1), encoding="utf-8")
    finally:
        TPD._FauxDataLoader.do_GET = original
