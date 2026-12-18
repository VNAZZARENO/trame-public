"""Rejoue tests/p10_5_13_validation_flexible.js (contrôles JS de Grok) dans Chromium sans interface, sans Node :
cale minimale require('fs'|'path'|'vm') + process.exit ; les scripts atelier sont lus depuis le dépôt (aucun serveur)."""
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FICHIERS = ["static/js/atelier/table-data.js", "static/js/atelier/date-selection.js", "static/js/atelier/table-dates-step.js"]

CALE = r"""
async ([src, files]) => {
  const logs = []; let code = null;
  const con = { log: (...a) => logs.push(a.join(' ')) , error: (...a) => logs.push(a.join(' ')) };
  const fs = { readFileSync: (p) => files[Object.keys(files).find(k => p.replace(/\\/g, '/').endsWith(k))] };
  const path = { resolve: () => '/r', join: (...a) => a.join('/') };
  const vm = { createContext: (s) => s, runInContext: (c, s) => new Function('s', 'with (s) {' + String.fromCharCode(10) + c + String.fromCharCode(10) + '}')(s) };   // résolution dynamique comme vm
  const process = { exit: (c) => { if (code === null) code = c; } };   // premier code de sortie retenu (comme Node)
  const require = (m) => ({ fs, path, vm })[m];
  try { await new Function('require', '__dirname', 'process', 'console', 'return (async () => {' + src + '\n})();')(require, '/r/tests', process, con); }
  catch (e) { if (!e || e.__exit === undefined) logs.push('FAIL  exception  ' + (e && e.stack || e)); }
  await new Promise(r => setTimeout(r, 300));
  return { logs, code };
}
"""


def test_controles_js_grok_navigateur():
    pw = pytest.importorskip("playwright.sync_api")
    src = (ROOT / "tests" / "p10_5_13_validation_flexible.js").read_text(encoding="utf-8")
    files = {f: (ROOT / f).read_text(encoding="utf-8") for f in FICHIERS}
    with pw.sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        try:
            page = b.new_page()
            page.set_content("<html><body></body></html>")
            out = page.evaluate(CALE, [src, files])
        finally:
            b.close()
    print("\n".join(out["logs"]))
    passes = [l for l in out["logs"] if l.startswith("PASS")]
    fails = [l for l in out["logs"] if l.startswith("FAIL")]
    assert not fails and out["code"] in (None, 0) and len(passes) >= 24, json.dumps(out, ensure_ascii=False)[:2000]
