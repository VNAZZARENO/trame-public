"""P11-32 : tests unitaires de persistance de la palette Pipette (normalisation HEX, déduplication, suppression, concurrence)."""
from __future__ import annotations

import copy
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from config import Settings
from trame import projets, themes
from trame_api import creer_app


def _settings(tmp_path):
    return Settings(data_dir=tmp_path / "data")


def test_pipette_ajout_normalisation_dedoublonnage_suppression(tmp_path):
    s = _settings(tmp_path)
    s.data_dir.mkdir(parents=True, exist_ok=True)

    # Ajout avec minuscules et sans '#'
    r1 = themes.ajouter_pipette(s, "a1b2c3")
    assert r1["color"] == "#A1B2C3"
    assert r1["duplicate"] is False
    assert r1["catalog"]["pipette"] == ["#A1B2C3"]

    # Doublon (casse différente) : pas de nouvelle entrée ni de révision supplémentaire
    rev1 = r1["catalog"]["revision"]
    r2 = themes.ajouter_pipette(s, " #a1b2c3 ")
    assert r2["color"] == "#A1B2C3"
    assert r2["duplicate"] is True
    assert r2["catalog"]["revision"] == rev1
    assert r2["catalog"]["pipette"] == ["#A1B2C3"]

    # Deuxième couleur + persistance relue à froid
    r3 = themes.ajouter_pipette(s, "#00843c")
    assert r3["duplicate"] is False
    relu = themes.lire(s)
    assert relu["pipette"] == ["#A1B2C3", "#00843C"]

    # Suppression individuelle
    r4 = themes.supprimer_pipette(s, "a1b2c3")
    assert r4["removed"] is True
    assert themes.lire(s)["pipette"] == ["#00843C"]

    # Suppression d'une couleur absente
    r5 = themes.supprimer_pipette(s, "#FFFFFF")
    assert r5["removed"] is False

    # Valeur invalide refusée
    with pytest.raises(projets.ProjetInvalide):
        themes.ajouter_pipette(s, "#ZZZZZZ")


def test_pipette_preservee_par_enregistrer_sans_champ(tmp_path):
    s = _settings(tmp_path)
    s.data_dir.mkdir(parents=True, exist_ok=True)
    themes.ajouter_pipette(s, "#123456")
    cat = themes.lire(s)
    sans_pipette = copy.deepcopy(cat)
    sans_pipette.pop("pipette", None)
    sans_pipette["activePalette"] = "contraste"
    maj = themes.enregistrer(s, sans_pipette, cat["revision"])
    assert maj["activePalette"] == "contraste"
    assert maj["pipette"] == ["#123456"]


def test_pipette_ecritures_concurrentes(tmp_path):
    s = _settings(tmp_path)
    s.data_dir.mkdir(parents=True, exist_ok=True)
    couleurs = [f"#{i:02X}AA{i:02X}" for i in range(1, 13)]

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = [pool.submit(themes.ajouter_pipette, s, c) for c in couleurs]
        for f in futures:
            f.result()

    final = themes.lire(s)["pipette"]
    assert len(final) == len(couleurs)
    assert set(final) == set(couleurs)


def test_pipette_api_http(tmp_path):
    s = _settings(tmp_path)
    s.data_dir.mkdir(parents=True, exist_ok=True)
    app = creer_app(s)
    client = TestClient(app)

    r = client.post("/api/themes/pipette", json={"color": "#4425a1"})
    assert r.status_code == 200
    body = r.json()
    assert body["color"] == "#4425A1"
    assert body["duplicate"] is False
    assert body["catalog"]["pipette"] == ["#4425A1"]

    r_get = client.get("/api/themes")
    assert r_get.status_code == 200
    assert r_get.json()["pipette"] == ["#4425A1"]

    r_del = client.delete("/api/themes/pipette/4425A1")
    assert r_del.status_code == 200
    assert r_del.json()["removed"] is True
    assert client.get("/api/themes").json()["pipette"] == []
