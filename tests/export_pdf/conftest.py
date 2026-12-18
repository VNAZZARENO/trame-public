"""Export PDF (P6-PDF) : données 100 % synthétiques dans un dossier temporaire ; le vrai data/ n'est jamais lu ni écrit ;
aucun DataLoader (l'export n'en appelle aucun). Les PDF sont relus par Poppler (pdfinfo, pdftotext, pdffonts), moteur
PDF indépendant du navigateur qui les produit."""
from __future__ import annotations

import copy
import io
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from config import Settings
from trame import export_pdf, projets
from trame_api import creer_app

FIXTURES = Path(__file__).parent / "fixtures"
NOM_IMAGE = "0123456789abcdef01234567.png"
def _dossiers_poppler() -> list[Path]:
    """Dossiers candidats des exécutables Poppler, sans chemin propre à un poste : `TRAME_TEST_POPPLER` (dossier des
    exécutables) s'il est défini, puis une installation WinGet de l'utilisateur courant (`%LOCALAPPDATA%`)."""
    dossiers = [Path(p) for p in [os.environ.get("TRAME_TEST_POPPLER", "").strip()] if p]
    locale = os.environ.get("LOCALAPPDATA", "").strip()
    if locale:
        paquets = Path(locale) / "Microsoft" / "WinGet" / "Packages"
        dossiers += sorted(paquets.glob("oschwartz10612.Poppler*/poppler-*/Library/bin"), reverse=True)
    return dossiers


def poppler(outil: str) -> str:
    """Exécutable Poppler : PATH d'abord, sinon les dossiers candidats ; absent → test ignoré avec un motif explicite."""
    chemin = shutil.which(outil) or next((str(d / f"{outil}.exe") for d in _dossiers_poppler() if (d / f"{outil}.exe").exists()), None)
    if not chemin:
        pytest.skip(f"Poppler ({outil}) indisponible : relecture PDF impossible sur ce poste (TRAME_TEST_POPPLER)")
    return chemin


def lire_pdf(octets: bytes, tmp: Path) -> dict:
    f = tmp / "relu.pdf"
    f.write_bytes(octets)
    info = subprocess.run([poppler("pdfinfo"), "-f", "1", "-l", "999", str(f)], capture_output=True, text=True, check=True).stdout
    texte = subprocess.run([poppler("pdftotext"), "-enc", "UTF-8", "-layout", str(f), "-"], capture_output=True, check=True).stdout.decode("utf-8")
    polices = subprocess.run([poppler("pdffonts"), str(f)], capture_output=True, text=True, check=True).stdout
    pages = int(next(l.split(":")[1] for l in info.splitlines() if l.startswith("Pages:")))
    tailles = [l.split("size:")[1].split("pts")[0].strip() for l in info.splitlines() if " size:" in l and l.startswith("Page")]
    return {"pages": pages, "tailles": tailles, "texte": texte, "polices": polices, "pages_texte": texte.split("\f")}


def fixture_projet() -> dict:
    return json.loads((FIXTURES / "projet_export.json").read_text(encoding="utf-8"))


def png(couleur="#EAA93F", taille=(40, 20)) -> bytes:
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", taille, couleur).save(b, "PNG")
    return b.getvalue()


@pytest.fixture(autouse=True)
def cache_vide():
    export_pdf._cache.clear()
    yield
    export_pdf._cache.clear()


@pytest.fixture
def reglages(tmp_path):
    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pdf=True)
    (r.data_dir / "images").mkdir(parents=True)
    (r.data_dir / "images" / NOM_IMAGE).write_bytes(png("#1D4274", (80, 40)))
    return r


@pytest.fixture
def client(reglages):
    return TestClient(creer_app(reglages))


@pytest.fixture
def enregistrer(reglages):
    def _enregistrer(projet: dict) -> dict:
        return projets.creer(reglages, copy.deepcopy(projet), "Test export PDF")
    return _enregistrer
