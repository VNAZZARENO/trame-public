"""P6-24 (E1) — parité PERMANENTE du formateur serveur (trame/export_formats.py) avec le navigateur (Edge, Intl fr-FR) :
contrats.js › formatNumber et formatTextField, et le rendu RÉEL des cellules (table-render.js). Un écart = régression."""
from __future__ import annotations

import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from trame import export_formats as F

sync_api = pytest.importorskip("playwright.sync_api")
RACINE = Path(__file__).resolve().parents[2]
VALEURS = [0, 7, 1234, -1234, 4.35, -1.2, 1234567.891, 98765, 2.675, 0.125, -1.005, 1.005, 999.995, -0.004, 1e-7,
           123456789012.5, 0.5, 1.5, 2.5, -2.5, 1e21, -0.0]
FORMATS = [{"kind": k, "decimals": d, "currency": None} for k in ("number", "percent", "bps") for d in (0, 1, 2, 3, 6)] + \
    [{"kind": "currency", "decimals": d, "currency": c} for c in ("EUR", "USD", "GBP", "CHF", "JPY", "SEK") for d in (0, 2)] + \
    [{"kind": "text", "decimals": 0, "currency": None}]
CHAMPS = [{**f, "plusSign": p, "thousands": t} for f in FORMATS[:-1] for p in (False, True) for t in (True, False)] + \
    [{"kind": "number", "decimals": 1, "currency": None, "suffix": "M€"}, {"kind": "percent", "decimals": 2, "currency": None, "plusSign": True, "suffix": "an"}]
DATES = ["2026-08-31", "2026-02-01", None, "2026-13-01", "x",
         "2024-02-29", "2025-02-29", "2026-02-30", "2026-04-31", "2026-00-10", "2026-01-00", "0000-01-01"]   # V228 : bissextile et dates impossibles
MOTIFS = ["dd/mm/yyyy", "dd/mm/yy", "yyyy-mm-dd", "d mmm yyyy", "d mmmm yyyy", "dddd d mmmm yyyy", "mmmm yyyy", "mmm yyyy", "mm/yyyy", "yyyy"]
CELLULES = [("2026-08-31", "date"), ("5/3/2026", "date"), ("31/12/2025", "date"), ("2026-08-31T22:30:00Z", "date"),
            ("2026-02-30", "date"), ("texte", "date"), (45000, "date"), (None, "date"), ("", "number"), (None, "number"),
            (4.35, "text"), (True, "text"), (12, "percent"), ("12", "number"), (1234.5, "currency")]


class _Silencieux(SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass


@pytest.fixture(scope="module")
def page():
    srv = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(_Silencieux, directory=str(RACINE)))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    pw = sync_api.sync_playwright().start()
    try:
        nav = pw.chromium.launch(channel="msedge")
    except Exception as exc:
        pw.stop()
        pytest.skip(f"Edge indisponible : {exc}")
    p = nav.new_page()
    p.goto(f"http://127.0.0.1:{srv.server_address[1]}/tests/contrat_poc2/page_contrat.html")
    p.wait_for_function("() => window.DeckMaker && DeckMaker.utils")
    p.add_script_tag(url="/static/js/atelier/table-render.js")
    p.wait_for_function("() => DeckMaker.workspace && DeckMaker.workspace.tables")
    yield p
    nav.close()
    pw.stop()
    srv.shutdown()


def test_parite_formatnumber_et_champs(page):
    js = page.evaluate("""a => ({n: a.f.map(f => a.v.map(v => DeckMaker.utils.formatNumber(v, f))),
        c: a.c.map(f => a.v.map(v => DeckMaker.utils.formatTextField({value: v, format: f}))),
        d: a.m.map(m => a.d.map(d => DeckMaker.utils.formatTextField({value: d, format: {kind: 'date', decimals: 0, currency: null, pattern: m}})))})""",
                       {"f": FORMATS, "c": CHAMPS, "v": VALEURS, "m": MOTIFS, "d": DATES})
    ecarts = []
    for i, f in enumerate(FORMATS):
        for j, v in enumerate(VALEURS):
            if js["n"][i][j] != F.format_nombre(v, f):
                ecarts.append(("formatNumber", f, v, js["n"][i][j], F.format_nombre(v, f)))
    for i, f in enumerate(CHAMPS):
        for j, v in enumerate(VALEURS):
            if js["c"][i][j] != F.format_champ({"value": v, "format": f}):
                ecarts.append(("formatTextField", f, v, js["c"][i][j], F.format_champ({"value": v, "format": f})))
    for i, m in enumerate(MOTIFS):
        for j, d in enumerate(DATES):
            py = F.format_champ({"value": d, "format": {"kind": "date", "decimals": 0, "currency": None, "pattern": m}})
            if js["d"][i][j] != py:
                ecarts.append(("date", m, d, js["d"][i][j], py))
    total = len(FORMATS) * len(VALEURS) + len(CHAMPS) * len(VALEURS) + len(MOTIFS) * len(DATES)
    assert not ecarts, f"{len(ecarts)} écart(s) sur {total} : {ecarts[:8]}"


def test_parite_cellules_rendu_reel(page):
    """Texte des cellules dessinées par table-render.js (formats de cellule, dates, absents) = texte exporté."""
    cles = [f"c{i}" for i in range(len(CELLULES))]
    element = {"elementId": "t", "kind": "table", "layout": {"x": 0, "y": 0, "width": 1, "height": 1, "rotation": 0},
               "content": {"columns": [{"columnKey": k, "header": k} for k in cles],
                           "rows": [{"rowKey": "r1", "cells": {k: {"value": v, "bindingId": None} for k, (v, _) in zip(cles, CELLULES)}}]},
               "style": {"columnStyles": {k: {"align": "left", "widthRatio": None, "format": {"kind": "text", "decimals": 0, "currency": None}} for k in cles},
                         "cellStyles": {"r1": {k: {"format": {"kind": g, "decimals": 2, "currency": "EUR" if g == "currency" else None}}
                                               for k, (_, g) in zip(cles, CELLULES)}}}}
    textes = page.evaluate("""el => { const b = document.createElement('div'); document.body.appendChild(b);
        DeckMaker.workspace.tables.render(b, el); return [...b.querySelectorAll('td')].map(td => [td.textContent, td.classList.contains('dm-workspace-table__missing')]); }""", element)
    for (v, g), (texte, manquant) in zip(CELLULES, textes):
        fmt = {"kind": g, "decimals": 2, "currency": "EUR" if g == "currency" else None}
        assert F.texte_cellule(v, fmt) == (texte, manquant), (v, g)
