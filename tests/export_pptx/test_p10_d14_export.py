"""D14 — export réel d'une légende automatique dont la position (titre qui la décale) la fait déborder dans TRAME :
rapport d'export, avertissement présenté dans le Workspace avant le téléchargement, fichier natif, données intactes ;
cas équivalent sans titre (contenue) : aucun avertissement. Serveur FastAPI réel, données synthétiques."""
from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pptx import Presentation

from trame import conversion, projets
from trame_api import creer_app
import test_p10_d12_d13_export as base
from test_p10_d12_d13_export import navigateur, _serveur, par_nom, reglages, source, sync_api   # noqa: F401

NOMS = [f"Part {i}" for i in range(7)]


def projet_7_parts(tmp, titre):
    r = reglages(tmp)
    src = tmp / "source.pptx"
    source(src)
    m, _ = conversion.convertir(r, src, None, src.name)
    larg, haut = m["slideSize"]["widthPt"], m["slideSize"]["heightPt"]
    cam = par_nom(m)["CAM"]
    cam["content"]["chartType"] = "doughnut"
    cam["content"]["slices"] = [{"sliceKey": f"p{i + 1}", "label": n, "value": 10 + i, "bindingId": None} for i, n in enumerate(NOMS)]
    cam["bindings"] = []
    cam["style"]["sliceStyles"] = {f"p{i + 1}": {"color": "#%02X%02X%02X" % (20 + i * 25, 80 + i * 10, 200 - i * 20)} for i in range(7)}
    cam["style"]["pie"] = {"holeRatio": 0.5}
    cam["style"].update(showLegend=True, fontSizePt=18, legendPosition="left", title=titre, showTitle=bool(titre))
    cam["layout"] = {"x": 0.1, "y": 0.1, "width": 240 / larg, "height": 200 / haut, "rotation": 0}   # 240 × 200 pt
    m["slides"][0]["elements"] = [cam]
    m["slides"] = m["slides"][:1]
    return r, m


def parcours(navigateur, tmp, titre, attendu, nom_pptx):
    srv, r, adresse = _serveur(tmp / "srv")
    _, m = projet_7_parts(tmp, titre)
    p = projets.creer(r, m, "D14 synthetique")
    client = TestClient(creer_app(r))
    corps = {"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]}
    rap = client.post(f"/api/projets/{p['projectId']}/export/rapport", json=corps).json()
    codes = [a["code"] for a in rap["avertissements"]]
    # P10-07 D1 (contrat accepté, V87) : avec titre, l'entrée qui ne tient pas n'est plus dessinée hors du graphique dans TRAME →
    # « legende-trop-grande » remplace « legende-decalee » ; sans titre : aucun signalement. Jamais bloquant ici (sécurité d'export P10-07).
    assert bool({"legende-decalee", "legende-trop-grande"} & set(codes)) is attendu, rap["avertissements"]
    assert "legende-donnees-illisibles" not in codes and rap["exportable"] is True
    assert "legende-incomplete" not in codes                                   # PowerPoint garde les 7 entrées : jamais « incomplète »
    rep = client.post(f"/api/projets/{p['projectId']}/export.pptx", json=corps)
    assert rep.status_code == 200, rep.text                                   # l'export reste possible
    z = zipfile.ZipFile(io.BytesIO(rep.content))
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")]
    assert [n for n in z.namelist() if n.startswith("ppt/embeddings/") and n.endswith(".xlsx")]
    ch = next(s.chart for s in Presentation(io.BytesIO(rep.content)).slides[0].shapes if s.has_chart)
    assert list(ch.plots[0].categories) == NOMS and list(ch.plots[0].series[0].values) == [10.0 + i for i in range(7)]
    preuves = os.environ.get("TRAME_P10_PREUVES")
    if preuves:
        (Path(preuves) / "pptx").mkdir(parents=True, exist_ok=True)
        (Path(preuves) / "pptx" / nom_pptx).write_bytes(rep.content)
    ctx = navigateur.new_context(viewport={"width": 1600, "height": 1000}, accept_downloads=True)
    ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = ctx.new_page()
    page.goto(f"{adresse}/projets/{p['projectId']}")
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    page.locator("[data-ref=btnExport]").click()
    dialogue = page.locator(".dm-workspace-dialog")
    sync_api.expect(dialogue).to_contain_text("Contrôle avant export PowerPoint", timeout=20000)
    if attendu:
        sync_api.expect(dialogue).to_contain_text("Avertissement")
        sync_api.expect(dialogue).to_contain_text(__import__("re").compile("dépasse du graphique|occupe trop de place"))   # D14 ou D1 (P10-07)
    else:
        assert "dépasse du graphique" not in dialogue.inner_text() and "occupe trop de place" not in dialogue.inner_text()
    sync_api.expect(dialogue.get_by_role("button", name=__import__("re").compile("(Confirmer et )?télécharger", __import__("re").I)).last).to_be_enabled()
    ctx.close()
    srv.should_exit = True
    return rap


def test_d14_titre_decale_la_legende_avertissement_et_export_possible(navigateur, tmp_path):
    parcours(navigateur, tmp_path, "Titre", True, "P10_D14_gauche_avec_titre.pptx")


def test_d14_equivalent_sans_titre_aucun_avertissement(navigateur, tmp_path):
    parcours(navigateur, tmp_path, None, False, "P10_D14_gauche_sans_titre.pptx")
