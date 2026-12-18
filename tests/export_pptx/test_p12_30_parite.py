"""P12-30 — parité stricte du moteur de disposition : static/js/atelier/axis-x.js (Workspace, miniatures, PDF) et
trame/axe_libelles.py (export PowerPoint) choisissent les mêmes libellés, angle et taille sur une matrice de cas. JavaScript exécuté
par Deno ou Node s'il est installé (sinon test ignoré)."""
import datetime as dt
import itertools
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from trame import axe_libelles as AL

RACINE = Path(__file__).resolve().parents[2]
MOTEUR = shutil.which("deno") or shutil.which("node")
BANC = r"""
const fs = require_('fs');
globalThis.window = {};
(0, eval)(fs.readFileSync(AXIS, 'utf8'));
const A = window.DeckMaker.workspace.axisX;
const cas = JSON.parse(fs.readFileSync(CAS, 'utf8'));
console.log(JSON.stringify(cas.map(c => {
  const n = c.days.length;
  const o = Object.assign({}, c, { xs: e => c.days.map((d, i) => 30 + e + i * (c.largeur - e) / Math.max(1, n - 1)),
    label: i => c.fmt === 'year' ? A.formatDate(c.days[i], 'year') : A.formatDate(c.days[i], c.fmt) });
  const r = A.layoutDates(o);
  return [r.indices, r.angle, r.font, Math.round(r.height * 100) / 100, Math.round(r.extraLeft * 100) / 100, r.unit, r.step, r.fit];
})));
"""


def historiques():
    jours = lambda a, b, pas=1, ouvres=True: [d for d in (a + dt.timedelta(days=i) for i in range(0, (b - a).days + 1, pas)) if not ouvres or d.weekday() < 5]
    return {
        "quotidien_12m": jours(dt.date(2025, 12, 1), dt.date(2026, 11, 30)),
        "quotidien_3a": jours(dt.date(2023, 12, 1), dt.date(2026, 11, 30)),
        "quotidien_6s": jours(dt.date(2026, 10, 19), dt.date(2026, 11, 30)),
        "irregulier": [dt.date(2026, 1, 1), dt.date(2026, 1, 2), dt.date(2026, 1, 31), dt.date(2026, 6, 15), dt.date(2026, 11, 3)],
        "hebdo": jours(dt.date(2025, 1, 3), dt.date(2026, 11, 27), 7, False),
        "annuel": [dt.date(2005 + i, 12, 31) for i in range(21)],
        "une": [dt.date(2026, 1, 31)],
    }


def cas():
    sortie = []
    for (nom, dates), largeur, angle, densite in itertools.product(historiques().items(), (90, 210, 640), ("auto", 0, 45), ("auto", "dense", "sparse")):
        for fmt, ticks, temps in (("monthYear", None, False), ("day", None, False), ("year", None, True),
                                  ("full", {"mode": "smart", "keepLast": True}, False), ("monthYear", {"mode": "classic", "majorStep": 2, "majorUnit": "months"}, True)):
            if (angle != "auto" or densite != "auto") and fmt not in ("monthYear", "day"):
                continue
            sortie.append({"days": [AL.jour(d) for d in dates], "fmt": fmt, "ticks": ticks, "time": temps, "largeur": largeur, "minX": 4,
                           "maxX": largeur + 40, "edge": 2, "maxExtra": largeur * 0.15, "maxHeight": 62, "font": 8.5, "fixed": False, "minFont": 7,
                           "angle": angle, "density": densite, "family": "Calibri", "bold": False})
    # C1 : réglages manuels en petite dimension
    for nom, (largeur, haut, police, angle) in itertools.product(("quotidien_12m", "irregulier", "une"), ((90, 20, 24, 60), (210, 30, 12, 45), (640, 20, 14, "auto"))):
        sortie.append({"days": [AL.jour(d) for d in historiques()[nom]], "fmt": "monthYear", "ticks": None, "time": False, "largeur": largeur, "minX": 4,
                       "maxX": largeur + 40, "edge": 2, "maxExtra": largeur * 0.15, "maxHeight": haut, "hardHeight": haut * 1.5, "font": police, "fixed": True,
                       "minFont": 7, "angle": angle, "density": "auto", "family": "Calibri", "bold": False})
    return sortie


def python(c):
    n = len(c["days"])
    forme = c["fmt"]
    mois = ("janv", "févr", "mars", "avr", "mai", "juin", "juil", "août", "sept", "oct", "nov", "déc")
    longs = ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre", "novembre", "décembre")

    def libelle(i):
        d = AL._date(c["days"][i])
        return {"day": f"{d.day:02d}/{d.month:02d}/{d.year}", "year": str(d.year), "full": f"{longs[d.month - 1]} {d.year}"}.get(
            forme, f"{mois[d.month - 1]} {d.year % 100:02d}")

    r = AL.disposer(dict(c, label=libelle, xs=lambda e: [30 + e + i * (c["largeur"] - e) / max(1, n - 1) for i in range(n)]))
    return [r["indices"], r["angle"], r["font"], round(r["height"], 2), round(r["extraLeft"], 2), r["unit"], r["step"], r["fit"]]


@pytest.mark.skipif(not MOTEUR, reason="Deno ou Node absent : parité JavaScript non vérifiable")
def test_parite_js_python(tmp_path):
    tous = cas()
    (tmp_path / "cas.json").write_text(json.dumps(tous), encoding="utf-8")
    entete = "import fs_ from 'node:fs';\nconst require_ = () => fs_;\n"
    entete += f"const AXIS = {json.dumps(str(RACINE / 'static/js/atelier/axis-x.js'))};\nconst CAS = {json.dumps(str(tmp_path / 'cas.json'))};\n"
    banc = tmp_path / "banc.mjs"
    banc.write_text(entete + BANC, encoding="utf-8")
    commande = [MOTEUR, "run", "--allow-read", str(banc)] if "deno" in Path(MOTEUR).name.lower() else [MOTEUR, str(banc)]
    sortie = subprocess.run(commande, capture_output=True, text=True, encoding="utf-8", timeout=120, check=True).stdout
    js = json.loads(sortie.strip().splitlines()[-1])
    assert len(js) == len(tous) > 400
    ecarts = [(k, tous[k]["fmt"], tous[k]["largeur"], tous[k]["angle"], a, b) for k, (a, b) in enumerate(zip(js, map(python, tous))) if a != b]
    assert not ecarts, f"{len(ecarts)} écarts JS / Python ; premiers : {ecarts[:3]}"


BANC_NOMS = r"""
const fs = require_('fs');
globalThis.window = {};
(0, eval)(fs.readFileSync(AXIS, 'utf8'));
const A = window.DeckMaker.workspace.axisX;
console.log(JSON.stringify(JSON.parse(fs.readFileSync(CAS, 'utf8')).map(c => {
  const r = A.layoutNames(c);
  return r && [r.angle, r.font, r.step, r.indices, r.texts, r.cut, Math.round(r.height * 100) / 100, Math.round(r.extraLeft * 100) / 100];
})));
"""


@pytest.mark.skipif(not MOTEUR, reason="Deno ou Node absent : parité JavaScript non vérifiable")
def test_parite_noms_de_categories(tmp_path):
    familles = (["A", "B", "C"], [f"Fonds Diversifié Patrimoine {i}" for i in range(8)], [f"Ligne {i:02d} Obligations souveraines" for i in range(40)],
                ["x" * 90, "court"], ["XX0000000201"] * 12, ["seul nom très long de démonstration synthétique"])
    tous = [{"labels": n, "left": 40, "right": 40 + w, "minX": 4, "maxExtra": w * 0.15, "maxHeight": h, "font": f, "minFont": mini, "family": "Calibri", "bold": False}
            for n, w, h, f in itertools.product(familles, (90, 330, 700), (20, 80), (8.5, 12))
            for mini in (7, f)]
    (tmp_path / "cas.json").write_text(json.dumps(tous), encoding="utf-8")
    entete = "import fs_ from 'node:fs';\nconst require_ = () => fs_;\n"
    entete += f"const AXIS = {json.dumps(str(RACINE / 'static/js/atelier/axis-x.js'))};\nconst CAS = {json.dumps(str(tmp_path / 'cas.json'))};\n"
    banc = tmp_path / "banc.mjs"
    banc.write_text(entete + BANC_NOMS, encoding="utf-8")
    commande = [MOTEUR, "run", "--allow-read", str(banc)] if "deno" in Path(MOTEUR).name.lower() else [MOTEUR, str(banc)]
    sortie = subprocess.run(commande, capture_output=True, text=True, encoding="utf-8", timeout=120, check=True).stdout
    js = json.loads(sortie.strip().splitlines()[-1])
    py = []
    for c in tous:
        r = AL.disposer_noms(c)
        py.append(r and [r["angle"], r["font"], r["step"], r["indices"], r["texts"], r["cut"], round(r["height"], 2), round(r["extraLeft"], 2)])
    ecarts = [(k, a, b) for k, (a, b) in enumerate(zip(js, py)) if a != b]
    assert any(py) and not all(py) and not ecarts, f"{len(ecarts)} écarts ; premier : {ecarts[:1]}"
