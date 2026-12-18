"""Export PowerPoint (P6-24 à P6-28) : données 100 % synthétiques dans un dossier temporaire ; le vrai data/ n'est
jamais lu ni écrit ; aucun DataLoader (l'export n'en appelle aucun)."""
from __future__ import annotations

import base64
import copy
import io
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from config import Settings
from trame import projets
from trame_api import creer_app

FIXTURES = Path(__file__).parent / "fixtures"
NOM_IMAGE = "0123456789abcdef01234567.png"


def fixture_projet() -> dict:
    return json.loads((FIXTURES / "projet_export.json").read_text(encoding="utf-8"))


def sans_genres(projet: dict, *genres) -> dict:
    p = copy.deepcopy(projet)
    for s in p["slides"]:
        s["elements"] = [e for e in s["elements"] if e["kind"] not in genres]
    return p


def png(couleur="#EAA93F", taille=(40, 20)) -> bytes:
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", taille, couleur).save(b, "PNG")
    return b.getvalue()


@pytest.fixture
def reglages(tmp_path):
    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
    (r.data_dir / "images").mkdir(parents=True)
    (r.data_dir / "images" / NOM_IMAGE).write_bytes(png("#1D4274", (80, 40)))   # image du magasin (fixture el-magasin)
    return r


@pytest.fixture
def client(reglages):
    return TestClient(creer_app(reglages))


@pytest.fixture
def enregistrer(reglages):
    """Enregistre un projet par projets.creer (images data: sorties vers le magasin, comme en production)."""
    def _enregistrer(projet: dict) -> dict:
        return projets.creer(reglages, projet, "Test export")
    return _enregistrer


def b64(octets: bytes, genre="png") -> str:
    return f"data:image/{genre};base64," + base64.b64encode(octets).decode()
