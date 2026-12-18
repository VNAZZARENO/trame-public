"""P12-27 — unités d'AFFICHAGE des valeurs numériques (×1, k, M, Md) : formatage Python (export PPTX), parité avec le moteur
JavaScript du Workspace, contrat de validation, export PPTX natif de bout en bout. La valeur enregistrée n'est jamais modifiée.
Données synthétiques."""
import copy
import io
import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation
from pptx.oxml.ns import qn

from config import Settings
from trame import conversion, export_formats as F, projets
from trame_api import creer_app

from test_p7_20_fidelite_import import source_formats

RACINE = Path(__file__).resolve().parents[1]
N, B = "\u202f", "\u00a0"


def _node():
    try:
        import playwright
    except ImportError:   # pragma: no cover
        pytest.skip("Playwright (et son Node) indisponible")
    node = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
    if not node.exists():   # pragma: no cover
        pytest.skip("Node de Playwright introuvable")
    return node


def nombre(d, u=None):
    return {"kind": "number", "decimals": d, "currency": None, **({"displayUnit": u} if u else {})}


def devise(d, u=None):
    return {"kind": "currency", "decimals": d, "currency": "EUR", **({"displayUnit": u} if u else {})}


# (valeur, format, texte attendu) — oracles écrits à la main, identiques à tests/p12_27_unites_affichage.js
CAS = [
    (16546914.03, nombre(2, "M"), "16,55"),
    (16546914.03, nombre(2), f"16{N}546{N}914,03"),
    (16546914.03, nombre(0, "k"), f"16{N}547"),
    (16546914.03, nombre(1, "k"), f"16{N}546,9"),
    (16546914.03, nombre(4, "Md"), "0,0165"),
    (16546914.03, nombre(6, "M"), "16,546914"),
    (1500000, nombre(0, "M"), "2"),
    (2500000, nombre(0, "M"), "3"),
    (-2500000, nombre(0, "M"), "-3"),
    (1005000, nombre(2, "M"), "1,01"),
    (-16546914.03, nombre(2, "M"), "-16,55"),
    (0, nombre(2, "M"), "0,00"),
    (-0.4, nombre(0, "k"), "-0"),
    (123456789012345, nombre(2, "Md"), f"123{N}456,79"),
    (1.5e-9, nombre(6, "k"), "0,000000"),
    (16546914.03, devise(2, "M"), f"16,55{B}€"),
    (16546914.03, devise(2), f"16{N}546{N}914,03{B}€"),
    (2.35, {"kind": "percent", "decimals": 2, "currency": None, "displayUnit": "M"}, f"2,35{N}%"),
    (125, {"kind": "bps", "decimals": 0, "currency": None, "displayUnit": "k"}, f"125{N}pb"),
]


@pytest.mark.parametrize("valeur, fmt, attendu", CAS)
def test_python_oracles(valeur, fmt, attendu):
    avant = copy.deepcopy(fmt)
    assert F.format_nombre(valeur, fmt) == attendu
    assert fmt == avant   # le format n'est jamais modifié par l'affichage


def test_parite_js_python_grille(tmp_path):
    valeurs = [0, 1, -1, 999, 1000, 1500, 999999, 1000000, 1234567.891, 16546914.03, -16546914.03, 2.5e6, 1005000,
               123456789012.34, 4.9e-7, 1e-9, -1e-9, 0.5, -0.5, 1e15, 7.0, 0.1 + 0.2]
    formats = [nombre(d, u) for d in (0, 1, 2, 4, 6) for u in (None, "k", "M", "Md")] + [devise(d, u) for d in (0, 2) for u in (None, "k", "M", "Md")]
    cas = [{"value": v, "format": f} for v in valeurs for f in formats]
    f = tmp_path / "cas.json"
    f.write_text(json.dumps(cas), encoding="utf-8")
    r = subprocess.run([str(_node()), str(RACINE / "tests" / "p12_27_parite_unites.js"), str(RACINE), str(f)],
                       capture_output=True, text=True, encoding="utf-8", timeout=180)
    assert r.returncode == 0, r.stderr
    js = json.loads(r.stdout)
    assert len(js) == len(cas)
    # JS (Intl) code l'espace de devise en U+00A0 ; Python aussi : comparaison exacte
    ecarts = [(c, j, F.format_nombre(c["value"], c["format"])) for c, j in zip(cas, js) if j != F.format_nombre(c["value"], c["format"])]
    assert not ecarts, ecarts[:10]


def test_contrat_python_refuse_unite_hors_nombre_devise(tmp_path):
    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
    (r.data_dir / "images").mkdir(parents=True, exist_ok=True)
    src = tmp_path / "f.pptx"
    source_formats(src)
    for fmt, valide in [(nombre(2, "M"), True), (devise(2, "Md"), True), (nombre(2), True),
                        ({"kind": "percent", "decimals": 2, "currency": None, "displayUnit": "M"}, False),
                        ({"kind": "text", "decimals": 0, "currency": None, "displayUnit": "k"}, False),
                        (nombre(2, "G"), False), (nombre(2, "x1"), False)]:
        modele, _ = conversion.convertir(r, src, None, "f.pptx")
        el = next(e for e in modele["slides"][0]["elements"] if e["kind"] == "table")
        el["style"].setdefault("cellStyles", {}).setdefault("r1", {}).setdefault("c3", {})["format"] = fmt
        if valide:
            projets.creer(r, modele, "unite")
        else:
            with pytest.raises(projets.ProjetInvalide, match="displayUnit"):
                projets.creer(r, modele, "unite")


def _exporter(tmp_path, unite):
    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
    (r.data_dir / "images").mkdir(parents=True, exist_ok=True)
    src = tmp_path / "f.pptx"
    source_formats(src)
    modele, _ = conversion.convertir(r, src, None, "f.pptx")
    el = next(e for e in modele["slides"][0]["elements"] if e["kind"] == "table")
    valeurs = {"r1": 16546914.03, "r2": -2500000, "r3": 1234.5}
    for rk, v in valeurs.items():
        row = next(x for x in el["content"]["rows"] if x["rowKey"] == rk)
        row["cells"]["c3"]["value"] = v
    st = el["style"]
    fc = st["columnStyles"]["c3"]["format"]
    st["columnStyles"]["c3"]["format"] = {**fc, "displayUnit": unite}
    for rk, cs in (st.get("cellStyles") or {}).items():   # formats propres de cellule (décimales 0 et 1 en r2/r3) : l'unité s'y superpose
        own = cs.get("c3", {}).get("format")
        if own and own.get("kind") in ("number", "currency"):   # Texte / autres : l'unité n'existe pas (refusée par le contrat)
            own["displayUnit"] = unite
    p = projets.lire(r, projets.creer(r, modele, "Unites synthetiques")["projectId"])
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx",
                                        json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    t = next(sh for sh in Presentation(io.BytesIO(rep.content)).slides[0].shapes if sh.has_table).table
    txt = lambda i, j: "".join(x.text or "" for x in t.cell(i, j)._tc.iter(qn("a:t"))).replace(N, " ")
    return [txt(i, 2) for i in (1, 2, 3)], valeurs, p, r


def test_export_pptx_natif_applique_l_unite_et_conserve_les_valeurs(tmp_path):
    textes, valeurs, p, r = _exporter(tmp_path, "M")
    assert textes == ["16,55", "-3", "0,0"]                       # r1 : 2 décimales (colonne) ; r2 : 0 ; r3 : 1 (formats propres)
    lu = next(e for sl in projets.lire(r, p["projectId"])["slides"] for e in sl["elements"] if e["kind"] == "table")
    assert [next(x for x in lu["content"]["rows"] if x["rowKey"] == k)["cells"]["c3"]["value"] for k in ("r1", "r2", "r3")] == [16546914.03, -2500000, 1234.5]
    assert lu["style"]["columnStyles"]["c3"]["format"]["displayUnit"] == "M"   # l'unité est enregistrée dans le format, pas dans la valeur


def test_export_pptx_natif_milliers(tmp_path):
    (tmp_path / "k").mkdir()
    textes, *_ = _exporter(tmp_path / "k", "k")
    assert textes == ["16 546,91", "-2 500", "1,2"]
