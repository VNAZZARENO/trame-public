"""V310 : mode présentation : logique pure (node), pages de la salle et du présentateur, bouton de l'accueil et du Workspace."""
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from config import Settings
from trame import projets
from trame_api import creer_app

RACINE = Path(__file__).resolve().parents[1]


def test_logique_javascript():
    import playwright
    node = Path(playwright.__file__).parent / "driver" / ("node.exe" if sys.platform == "win32" else "node")
    r = subprocess.run([str(node), str(RACINE / "tests/p13_presentation.js"), str(RACINE)], capture_output=True, encoding="utf-8", timeout=30)
    assert r.returncode == 0, r.stdout + r.stderr


@pytest.fixture
def client(tmp_path):
    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api")
    (r.data_dir / "images").mkdir(parents=True)
    neuf = projets.vierge("Point <trimestriel>")
    neuf["slides"][0]["notes"] = "Ouvrir sur la performance."
    pid = projets.creer(r, neuf, "Test")["projectId"]
    return TestClient(creer_app(r)), pid


def test_salle_porte_la_version_enregistree(client):
    c, pid = client
    rep = c.get(f"/presentation/{pid}")
    assert rep.status_code == 200
    html = rep.text
    assert 'id="trame-presentation"' in html and pid in html
    assert "Ouvrir sur la performance." in html
    assert "<title>Point &lt;trimestriel&gt; · Trame</title>" in html
    assert "Point \\u003ctrimestriel\\u003e" in html
    for script in ("workspace-render.js", "presentation.js", "chart-render.js"):
        assert script in html


def test_salle_inconnue_404(client):
    c, _ = client
    assert c.get("/presentation/inconnue").status_code == 404


def test_page_presentateur(client):
    c, _ = client
    rep = c.get("/presentation/presentateur")
    assert rep.status_code == 200
    assert "P.presentateur" in rep.text and 'id="trame-presentation"' not in rep.text


def test_boutons_presenter():
    accueil = (RACINE / "templates/accueil.html").read_text(encoding="utf-8")
    assert "/presentation/${encodeURIComponent(p.projectId)}" in accueil and "data-presenter" in accueil
    ws = (RACINE / "templates/workspace.html").read_text(encoding="utf-8")
    assert "atelier/presentation.js" in ws and "atelier/presentation.css" in ws
    js = (RACINE / "static/js/atelier/workspace.js").read_text(encoding="utf-8")
    assert 'data-ref="btnPresent"' in js and "key === 'F5'" in js
