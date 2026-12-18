"""P12-12 — export PDF et PowerPoint réels d'un graphique relié, puis de sa source supprimée. Données synthétiques."""
from __future__ import annotations

import io
import os
import re
import subprocess
from pathlib import Path

from pptx import Presentation

from test_export_pdf import pdf
from conftest import fixture_projet, poppler

MESSAGE = "Données du tableau indisponibles"


def _projet(rompu: bool) -> dict:
    p = fixture_projet()
    valeurs = [] if rompu else [("Lundi", 12.5), ("Mardi", 17.25)]
    etat = {"state": "broken", "issues": [{"code": "table-deleted"}], "warnings": [], "error": "Tableau source supprimé."} if rompu \
        else {"state": "ok", "issues": [], "warnings": [], "error": None}
    g = next(e for s in p["slides"] for e in s["elements"] if e["kind"] == "chart" and e["content"]["chartType"] == "line")
    g["style"].update(showLegend=True)
    s = g["content"]["series"][0]
    s.update(label="Zorglub relié", cachedPoints=[{"x": x, "y": y} for x, y in valeurs])
    g["content"].update(series=[s], xKind="category")
    g["style"]["seriesStyles"] = {s["seriesKey"]: g["style"]["seriesStyles"][s["seriesKey"]]}
    g["style"]["axisX"] = {"show": True, "title": None, "format": {"kind": "text", "decimals": 0, "currency": None}}
    g["bindings"] = [b for b in g["bindings"] if b["bindingId"] == s["bindingId"]]
    g["tableLink"] = {"version": 1, "tableElementId": "el-source", "cells": {"r1": ["cA"]}, "orientation": "columns", "headers": True,
                      "headerKey": None, "axisKey": None, "seriesOff": [], "names": {}, "kinds": {}, "keys": {}, "status": etat}
    return p


def test_pdf_et_pptx_du_graphique_relie_puis_indisponible(client, enregistrer, tmp_path):
    sortie = Path(os.environ.get("TRAME_P6_AUDIT_DIR", str(tmp_path)))
    for nom, rompu in (("relie", False), ("indisponible", True)):
        p = enregistrer(_projet(rompu))
        rep = pdf(client, p)
        assert rep.status_code == 200 and rep.content.startswith(b"%PDF-")
        f = sortie / f"p12_12_{nom}.pdf"
        f.write_bytes(rep.content)
        texte = subprocess.run([poppler("pdftotext"), "-enc", "UTF-8", str(f), "-"], capture_output=True).stdout.decode("utf-8", "ignore")
        assert (MESSAGE in texte) is rompu, nom
        page = next(n for n in range(1, 12) if re.search(MESSAGE if rompu else "Zorglub", subprocess.run(
            [poppler("pdftotext"), "-enc", "UTF-8", "-f", str(n), "-l", str(n), str(f), "-"], capture_output=True).stdout.decode("utf-8", "ignore")))
        subprocess.run([poppler("pdftoppm"), "-png", "-r", "80", "-f", str(page), "-l", str(page), str(f), str(sortie / f"pdf_p12_12_{nom}")], check=True)
        r = client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"],
                        "confirmations": ["origine-indisponible", "source-tableau-indisponible"]})
        assert r.status_code == 200, r.text
        (sortie / f"p12_12_{nom}.pptx").write_bytes(r.content)
        graphiques = [sh.chart for sl in Presentation(io.BytesIO(r.content)).slides for sh in sl.shapes if sh.has_chart]
        lies = [[list(s.values) for s in c.plots[0].series] for c in graphiques if any(s.name == "Zorglub relié" for s in c.plots[0].series)]
        if rompu:
            assert not any(v for c in graphiques for s in c.plots[0].series if s.name == "Zorglub relié" for v in s.values if v is not None)
        else:
            assert lies == [[[12.5, 17.25]]]
