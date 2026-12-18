"""Intégration Phase 11 V228 — P11-21B : validation des exports PDF et PowerPoint d'un texte contenant des champs date
(motifs d'affichage, règle calendrier relative, règle fixe, date interne future). Données 100 % synthétiques, DataLoader
forcé vers un port fermé ; le vrai data/ n'est jamais lu. L'export affiche la valeur enregistrée du champ (la règle
`dateRule` ne sert qu'au recalcul dans le Workspace) ; la règle n'est donc jamais exportée comme texte."""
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
from pptx import Presentation

from config import Settings
from trame import export_pdf, projets
from trame_api import creer_app

FIXTURES = Path(__file__).resolve().parents[1] / "export_pptx" / "fixtures"
OBJ = "￼"

CHAMPS = [
    ("2026-11-18", "dddd d mmmm yyyy", {"kind": "calendar", "direction": "present"}, "mercredi 18 novembre 2026"),
    ("2026-11-11", "d mmm yyyy", {"kind": "calendar", "direction": "past", "n": 1, "unit": "weeks"}, "11 nov. 2026"),
    ("2026-12-18", "d mmmm yyyy", {"kind": "calendar", "direction": "future", "n": 1, "unit": "months"}, "18 décembre 2026"),
    ("2020-01-15", "dd/mm/yyyy", {"kind": "fixed", "date": "2020-01-15"}, "15/01/2020"),
    ("2026-11-18", "mmmm yyyy", {"kind": "fixed", "date": "2026-11-18"}, "Novembre 2026"),
    ("2027-03-31", "yyyy-mm-dd", {"kind": "calendar", "direction": "future", "n": 4, "unit": "months"}, "2027-03-31"),
]


def poppler(outil: str) -> str:
    chemin = shutil.which(outil)
    if not chemin:
        locale = os.environ.get("LOCALAPPDATA", "")
        if locale:
            for d in sorted((Path(locale) / "Microsoft" / "WinGet" / "Packages").glob("oschwartz10612.Poppler*/poppler-*/Library/bin"), reverse=True):
                if (d / f"{outil}.exe").exists():
                    chemin = str(d / f"{outil}.exe")
                    break
    if not chemin:
        pytest.skip(f"Poppler ({outil}) indisponible")
    return chemin


@pytest.fixture
def reglages(tmp_path):
    r = Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True, export_pdf=True)
    (r.data_dir / "images").mkdir(parents=True)
    return r


@pytest.fixture(autouse=True)
def cache_vide():
    export_pdf._cache.clear()
    yield
    export_pdf._cache.clear()


def projet_dates() -> dict:
    projet = json.loads((FIXTURES / "projet_export.json").read_text(encoding="utf-8"))
    projet["slides"] = projet["slides"][:1]
    projet["sections"] = [dict(projet["sections"][0])]
    slide = projet["slides"][0]
    modele = next(e for e in slide["elements"] if e["kind"] == "text")
    slide["elements"] = [e for e in slide["elements"] if e["kind"] == "text"][:1]
    texte = slide["elements"][0]
    texte["bindings"] = []
    paragraphes = []
    for i, (valeur, motif, regle, _) in enumerate(CHAMPS):
        champ = {"fieldId": f"fd{i}", "value": valeur, "bindingId": None, "format": {"kind": "date", "decimals": 0, "currency": None, "pattern": motif}}
        if regle:
            champ["dateRule"] = regle
        paragraphes.append({"runs": [
            {"text": f"Ligne {i} : ", "style": {"bold": True, "fontSizePt": 14}},
            {"text": OBJ, "style": {"fontSizePt": 14}, "field": champ},
        ], "level": 0, "list": None})
    texte["content"] = {"text": "\n".join(f"Ligne {i} : {OBJ}" for i in range(len(CHAMPS))), "paragraphs": paragraphes}
    assert modele  # la fixture contient bien un texte de départ
    return projet


def test_pptx_dates_p11_21b(reglages, tmp_path):
    client = TestClient(creer_app(reglages))
    p = projets.creer(reglages, projet_dates(), "Test dates P11-21B")
    rep = client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 200, rep.text[:400]
    f = tmp_path / "dates.pptx"
    f.write_bytes(rep.content)
    (Path(os.environ.get("TRAME_PREUVES", tmp_path)) / "p11_21b_dates.pptx").write_bytes(rep.content)
    prs = Presentation(io.BytesIO(rep.content))
    textes = "\n".join(para.text for sh in prs.slides[0].shapes if sh.has_text_frame for para in sh.text_frame.paragraphs)
    for i, (_, _, regle, attendu) in enumerate(CHAMPS):
        assert f"Ligne {i} : {attendu}" in textes, (i, attendu, textes)
    assert OBJ not in textes                                          # jamais le caractère d'objet brut
    assert "dateRule" not in textes and "calendar" not in textes     # la règle n'est jamais exportée comme texte


def test_pdf_dates_p11_21b(reglages, tmp_path):
    client = TestClient(creer_app(reglages))
    p = projets.creer(reglages, projet_dates(), "Test dates P11-21B PDF")
    corps = {"revision": p["trame"]["revision"]}
    ctl = client.post(f"/api/projets/{p['projectId']}/export-pdf/controle", json=corps)
    assert ctl.status_code == 200 and ctl.json()["exportable"], ctl.text[:400]
    rep = client.post(f"/api/projets/{p['projectId']}/export.pdf", json=corps)
    assert rep.status_code == 200 and rep.content.startswith(b"%PDF-"), rep.text[:400]
    f = tmp_path / "dates.pdf"
    f.write_bytes(rep.content)
    (Path(os.environ.get("TRAME_PREUVES", tmp_path)) / "p11_21b_dates.pdf").write_bytes(rep.content)
    texte = subprocess.run([poppler("pdftotext"), "-enc", "UTF-8", "-layout", str(f), "-"], capture_output=True, check=True).stdout.decode("utf-8")
    plat = " ".join(texte.split())
    for i, (_, _, _, attendu) in enumerate(CHAMPS):
        assert f"Ligne {i} : {attendu}" in plat, (i, attendu, plat)
    assert OBJ not in texte and "dateRule" not in texte


def test_date_invalide_refusee_a_l_enregistrement_et_valeur_vide_exportee(reglages):
    """Contrat : une valeur de champ date non ISO est refusée à l'enregistrement (aucun export possible d'une date
    invalide) ; une valeur nulle est acceptée et s'exporte comme dans l'éditeur, sans exception."""
    client = TestClient(creer_app(reglages))
    projet = projet_dates()
    champs = [r["field"] for para in projet["slides"][0]["elements"][0]["content"]["paragraphs"] for r in para["runs"] if "field" in r]
    mauvais = copy.deepcopy(projet)
    [r["field"] for para in mauvais["slides"][0]["elements"][0]["content"]["paragraphs"] for r in para["runs"] if "field" in r][1]["value"] = "pas-une-date"
    with pytest.raises(projets.ProjetInvalide):
        projets.creer(reglages, mauvais, "Date invalide")
    champs[0]["value"] = None
    p = projets.creer(reglages, copy.deepcopy(projet), "Date vide")
    corps = {"revision": p["trame"]["revision"]}
    r1 = client.post(f"/api/projets/{p['projectId']}/export.pptx", json=corps)
    assert r1.status_code == 200
    prs = Presentation(io.BytesIO(r1.content))
    textes = " | ".join(para.text for sh in prs.slides[0].shapes if sh.has_text_frame for para in sh.text_frame.paragraphs)
    assert "Ligne 1 : 11 nov. 2026" in textes and "Ligne 2 : 18 décembre 2026" in textes and OBJ not in textes


def test_dddd_date_impossible_sans_exception_ni_normalisation():
    """V228 : un jour ou un mois impossible n'est jamais normalisé en une autre date et ne fait pas échouer l'export ;
    le jour de la semaine est alors vide (comme contrats.js › formatDatePattern, parité vérifiée dans test_export_formats_parite)."""
    from trame.export_formats import format_champ

    def f(valeur):
        return format_champ({"value": valeur, "format": {"kind": "date", "decimals": 0, "currency": None, "pattern": "dddd d mmmm yyyy"}})
    assert f("2026-11-18") == "mercredi 18 novembre 2026"
    assert f("2024-02-29") == "jeudi 29 février 2024"            # année bissextile valide
    assert f("2025-02-29") == " 29 février 2025"                  # pas de 1er mars : jour de la semaine vide
    assert f("2026-02-30") == " 30 février 2026"
    assert f("2026-04-31") == " 31 avril 2026"
    assert f("2026-13-01") == " 1  2026"                          # mois impossible : ni mois ni jour de la semaine
    assert f("2026-00-10") == " 10  2026"
    assert f("2026-01-00") == " 0 janvier 2026"                   # jour 0 impossible : pas de 31 décembre
    assert f("0000-01-01") == " 1 janvier 0000"                   # année 0 : jamais un jour de la semaine
    assert f(None) == "Non renseigné" and f("x") == "Non renseigné"
