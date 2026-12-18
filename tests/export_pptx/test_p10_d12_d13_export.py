"""D12 / D13 — export réel : avertissement `legende-incomplete` dans le rapport d'export ET présenté dans le Workspace avant
le téléchargement (légende réellement trop grande), aucun faux avertissement pour une légende redevenue valide ; fichier
natif, séries et classeurs embarqués intacts. Serveur FastAPI réel, données synthétiques."""
from __future__ import annotations

import copy
import io
import os
import socket
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient
from pptx import Presentation

from config import Settings
from trame import conversion, projets
from trame_api import creer_app

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_p10_01_composants_graphiques import source, par_nom, reglages   # noqa: E402

sync_api = pytest.importorskip("playwright.sync_api")
NOMS = [f"Part {i}" for i in range(12)]


def _port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _serveur(tmp):
    r = Settings(data_dir=tmp, dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
    (r.data_dir / "images").mkdir(parents=True, exist_ok=True)
    port = _port()
    srv = uvicorn.Server(uvicorn.Config(creer_app(r), host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=srv.run, daemon=True).start()
    for _ in range(200):
        if srv.started:
            return srv, r, f"http://127.0.0.1:{port}"
        time.sleep(0.05)
    raise RuntimeError("TRAME n'a pas démarré")


@pytest.fixture(scope="module")
def navigateur():
    pw = sync_api.sync_playwright().start()
    try:
        nav = pw.chromium.launch(channel="msedge")
    except Exception as exc:
        pw.stop()
        pytest.skip(f"Edge indisponible : {exc}")
    yield nav
    nav.close()
    pw.stop()


def projet_anneau(tmp, style_legende):
    """Projet synthétique : un anneau de 12 parts (police 18 pt), 240 × 200 pt, légende réglée par style_legende."""
    r = reglages(tmp)
    src = tmp / "source.pptx"
    source(src)
    m, _ = conversion.convertir(r, src, None, src.name)
    cam = par_nom(m)["CAM"]
    cam["content"]["chartType"] = "doughnut"
    cam["content"]["slices"] = [{"sliceKey": f"p{i + 1}", "label": n, "value": 10 + i, "bindingId": None} for i, n in enumerate(NOMS)]
    cam["bindings"] = []
    cam["style"]["sliceStyles"] = {f"p{i + 1}": {"color": "#%02X%02X%02X" % (20 + i * 15, 80 + i * 5, 200 - i * 10)} for i in range(12)}
    cam["style"]["pie"] = {"holeRatio": 0.5}
    cam["style"].update(showLegend=True, fontSizePt=18, title=None, showTitle=False, **style_legende)
    cam["layout"] = {"x": 0.1, "y": 0.1, "width": 240 / 960, "height": 200 / 540, "rotation": 0}
    m["slides"][0]["elements"] = [cam]
    m["slides"] = m["slides"][:1]
    return r, m


def parcours(navigateur, tmp, style_legende, attendu_avertissement, nom_pptx):
    srv, r, adresse = _serveur(tmp / "srv")
    _, m = projet_anneau(tmp, style_legende)
    p = projets.creer(r, m, "D12-D13 synthetique")
    # moteur réel : rapport d'export puis fichier
    client = TestClient(creer_app(r))
    corps = {"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]}
    rap = client.post(f"/api/projets/{p['projectId']}/export/rapport", json=corps).json()
    codes = [a["code"] for a in rap["avertissements"]]
    assert ("legende-incomplete" in codes) is attendu_avertissement, rap["avertissements"]
    rep = client.post(f"/api/projets/{p['projectId']}/export.pptx", json=corps)
    assert rep.status_code == 200, rep.text                                   # l'export reste possible (arbitrage)
    z = zipfile.ZipFile(io.BytesIO(rep.content))
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")]        # aucune image
    assert [n for n in z.namelist() if n.startswith("ppt/embeddings/") and n.endswith(".xlsx")]   # classeur embarqué
    prs = Presentation(io.BytesIO(rep.content))
    ch = next(s.chart for s in prs.slides[0].shapes if s.has_chart)
    assert [c for c in ch.plots[0].categories] == NOMS and list(ch.plots[0].series[0].values) == [10.0 + i for i in range(12)]
    preuves = os.environ.get("TRAME_P10_PREUVES")
    if preuves:
        (Path(preuves) / "pptx").mkdir(parents=True, exist_ok=True)
        (Path(preuves) / "pptx" / nom_pptx).write_bytes(rep.content)
    # Workspace : l'avertissement est présenté AVANT le téléchargement ; le bouton reste disponible
    ctx = navigateur.new_context(viewport={"width": 1600, "height": 1000}, accept_downloads=True)
    ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = ctx.new_page()
    page.goto(f"{adresse}/projets/{p['projectId']}")
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    page.locator("[data-ref=btnExport]").click()
    dialogue = page.locator(".dm-workspace-dialog")
    sync_api.expect(dialogue).to_contain_text("Contrôle avant export PowerPoint", timeout=20000)
    if attendu_avertissement:
        sync_api.expect(dialogue).to_contain_text("Avertissement")
        sync_api.expect(dialogue).to_contain_text("la légende ne peut pas tenir dans le graphique")
    else:
        assert "la légende ne peut pas tenir" not in dialogue.inner_text()
    sync_api.expect(dialogue.get_by_role("button", name=__import__("re").compile("(Confirmer et )?télécharger", __import__("re").I)).last).to_be_enabled()   # export possible (arbitrage)
    ctx.close()
    srv.should_exit = True


def test_cas_a_legende_reellement_trop_grande_avertissement_et_export_possible(navigateur, tmp_path):
    parcours(navigateur, tmp_path, {"legendPosition": "left"}, True, "P10_D12_D13_cas_A_legende_trop_grande.pptx")


def test_cas_a_bis_legende_manuelle_etroite_avertissement(navigateur, tmp_path):
    parcours(navigateur, tmp_path, {"legendPosition": "bottom", "layout": {"legend": {"x": 0.0, "y": 0.4, "w": 0.05, "h": 0.2}}}, True,
           "P10_D12_D13_cas_A_bis_manuelle_etroite.pptx")


def test_cas_b_legende_horizontale_valide_sans_faux_avertissement(navigateur, tmp_path):
    parcours(navigateur, tmp_path, {"legendPosition": "bottom", "layout": {"legend": {"x": 0.0, "y": 0.45, "w": 1.0, "h": 0.5}}}, False,
           "P10_D12_D13_cas_B_horizontale_valide.pptx")
