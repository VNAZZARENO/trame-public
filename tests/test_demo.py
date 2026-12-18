"""Démonstration : DataLoader simulé (formes de l'API lues par donnees.py) et deck d'exemple importable."""
import io
import shutil
import time

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation

from config import Settings
from trame import demo, donnees


def test_catalogue_demo_complet():
    donnees.vider_cache()
    cat = donnees.construire(demo.dataloader)
    assert {u["universeId"] for u in cat["universes"]} == {"demo_actions", "demo_indices", "demo_macro"}
    assert all(u["catalogueStatus"] == "ready" and u["seriesCount"] > 0 for u in cat["universes"])
    assert len(cat["series"]) == 8 + 2 + 3
    assert {l["libelle"] for u in cat["universes"] for l in u["labels"]} == {"Actions", "Indices", "Macroéconomie"}


def test_points_deterministes_et_frequences():
    quot = donnees.points(demo.dataloader, "demo_indices|DEMO50 Index|PX_LAST", 5000, "brute")
    assert quot == donnees.points(demo.dataloader, "demo_indices|DEMO50 Index|PX_LAST", 5000, "brute")
    assert len(quot) > 1000 and all(v["value"] > 0 for v in quot)
    mens = donnees.points(demo.dataloader, "demo_macro|DEMOCPI Index|PX_LAST", 24, "brute")
    assert len(mens) == 24 and len({p["date"][:7] for p in mens}) == 24      # une valeur par mois
    with pytest.raises(LookupError):
        donnees.points(demo.dataloader, "demo_actions|INCONNU XX|PX_LAST", 5, "brute")


def test_chemin_inconnu_404():
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as e:
        demo.dataloader("/universes/absent/members")
    assert e.value.status_code == 404


def test_deck_exemple_lisible():
    prs = Presentation(io.BytesIO(demo.deck_exemple()))
    formes = [f for s in prs.slides for f in s.shapes]
    assert len(prs.slides) == 4
    assert sum(f.has_chart for f in formes) == 3 and sum(f.has_table for f in formes) == 1


def test_api_en_mode_demo(tmp_path, monkeypatch):
    monkeypatch.setenv("TRAME_DEMO", "true")
    monkeypatch.setenv("TRAME_DATA_DIR", str(tmp_path))
    import trame_api
    client = TestClient(trame_api.creer_app(Settings()))
    cat = client.get("/api/donnees/catalogue").json()
    assert len(cat["series"]) == 13
    pts = client.get("/api/donnees/points", params={"serie": "demo_actions|ALPH XX|PX_LAST", "n": 12}).json()
    assert len(pts["points"]) == 12


@pytest.mark.skipif(not (shutil.which("soffice") and shutil.which("pdftoppm")), reason="LibreOffice et pdftoppm requis")
def test_amorcage_importe_le_deck(tmp_path):
    from trame import magasin, projets
    reglages = Settings(data_dir=tmp_path)
    depot = demo.amorcer(reglages, lambda i: magasin.traiter_depot(reglages, i))
    assert depot and demo.amorcer(reglages, lambda i: None) is None           # une seule fois
    for _ in range(120):
        m = magasin.lire_depot(reglages, depot)
        if m.get("projet_id") or m.get("etat") in ("erreur", "echec"):
            break
        time.sleep(0.5)
    assert m.get("projet_id"), m
    projet = projets.lire(reglages, m["projet_id"])
    types = [e.get("kind") for s in projet["slides"] for e in s.get("elements", [])]
    assert types.count("chart") == 3 and types.count("table") == 1, types
