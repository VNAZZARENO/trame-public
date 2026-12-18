"""P10-18 correctifs D3 / D4 / D5 dans le VRAI Workspace : tableau importé d'un classeur Excel SYNTHÉTIQUE (racine de
recette temporaire, jamais une racine de production), tri automatique, classeur réécrit entre deux actualisations
(ordre seul, puis valeurs, puis texte d'attente), dialogue « Actualiser les modifications » et notifications réelles ;
libellés en double modifiés localement ; export PowerPoint du tableau Excel trié. Empreintes : le classeur n'est jamais
écrit par TRAME (seul le test le réécrit, entre deux étapes)."""
import hashlib
import io
import os
import re
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

import pytest
import uvicorn
from fastapi.testclient import TestClient
from playwright.sync_api import expect
from pptx import Presentation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/ : excel_synthetique
from excel_synthetique import ecrire_classeur  # noqa: E402
import test_phase5_sidebar_donnees as t5  # noqa: E402
from conftest import ServeurLocal, navigateur  # noqa: E402,F401
from config import Settings  # noqa: E402
from trame_api import creer_app  # noqa: E402

MENU = ".dm-workspace-menu:not(.dm-anim-sortie):not(.dm-workspace-menu--sub)"
SOUS = ".dm-workspace-menu--sub"
CREER = """async () => (await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'P10 Excel (fictif)', auteur: 'Test'})})).json()).projectId"""


def classeur(chemin, lignes):
    cel = {"A1": ("s", "Indice", 4), "B1": ("s", "Perf", 4)}
    for r, (nom, v) in enumerate(lignes, start=2):
        cel[f"A{r}"] = ("s", nom)
        cel[f"B{r}"] = ("s", v) if isinstance(v, str) else ("n", v, 1)
    ecrire_classeur(chemin, [{"name": "Perf", "cells": cel, "tables": [{"name": "T_Indices", "ref": f"A1:B{len(lignes) + 1}",
                                                                          "columns": [(1, "Indice"), (2, "Perf")]}]}])


def empreinte(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    faux = ServeurLocal(("127.0.0.1", 0), t5._FauxDataLoader)
    threading.Thread(target=faux.serve_forever, daemon=True).start()
    racine = tmp_path_factory.mktemp("excel")
    reglages = Settings(data_dir=tmp_path_factory.mktemp("data"), dataloader_url=f"http://127.0.0.1:{faux.server_address[1]}/api")
    reglages.excel_racines = {"Recette": str(racine)}
    srv = uvicorn.Server(uvicorn.Config(creer_app(reglages), host="127.0.0.1", port=0, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    while not srv.started:
        time.sleep(0.05)
    yield {"base": f"http://127.0.0.1:{srv.servers[0].sockets[0].getsockname()[1]}", "racine": racine}
    srv.should_exit = True
    faux.shutdown()


@pytest.fixture
def page(navigateur, env):  # noqa: F811
    ctx = navigateur.new_context(viewport={"width": 1600, "height": 950})
    ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    p = ctx.new_page()
    erreurs = []
    p.on("pageerror", lambda e: erreurs.append(str(e)))
    yield p
    ctx.close()
    assert not erreurs, erreurs


def preuve(page, nom):
    if os.environ.get("TRAME_P10_PREUVES"):
        d = Path(os.environ["TRAME_P10_PREUVES"]) / "captures"
        d.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(d / f"{nom}.png"), animations="disabled")


def attendre_statuts(page):
    page.wait_for_selector(".dm-xl-page")
    page.wait_for_function("() => !document.querySelector('.dm-xl-dot--pending')", timeout=25000)
    page.wait_for_timeout(250)


def importer(page, env, fichier, nom, feuille="Perf", objet="T_Indices", par_position=False):
    page.goto(f"{env['base']}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER)
    page.goto(f"{env['base']}/projets/{pid}")
    page.wait_for_selector(".dm-workspace-slide")
    page.locator("button.dm-xl-ribbon-btn").click()
    attendre_statuts(page)
    page.locator("[data-act=import]").click()
    win = page.locator(".dm-xl-window")
    win.locator("input[name=name]").fill(nom)
    champ = win.locator("input[name=file]")
    champ.fill(f"Recette\\{fichier}")
    champ.dispatch_event("change")
    page.wait_for_function("() => document.querySelectorAll('#dm-xl-sheets option').length > 0", timeout=15000)
    win.locator("input[name=sheet]").fill(feuille)
    win.locator("input[name=object]").fill(objet)
    win.locator("input[name=object]").dispatch_event("input")
    page.wait_for_timeout(250)
    win.locator("button[type=submit]").click()
    if par_position:   # P11-37 : un tableau à libellés identiques demande un choix explicite du mode avant toute création
        page.locator(".dm-xl-identity [data-identity-position]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    attendre_statuts(page)
    page.locator(".dm-xl-close").click()
    p = t5.enregistrer_et_lire(page, pid)
    eid = next(e["elementId"] for e in p["slides"][0]["elements"] if e.get("excelLink"))
    return pid, eid


def tab(p, eid):
    return next(e for e in p["slides"][0]["elements"] if e["elementId"] == eid)


def libelles(p, eid):
    t = tab(p, eid)
    return [r["cells"]["c1"]["value"] for r in t["content"]["rows"] if r["rowKey"] != t["excelLink"]["keys"]["headerRow"]]


def cle(p, eid, lb):
    return next(k for l, k in tab(p, eid)["excelLink"]["keys"]["rows"] if l == lb)


def trier(page, eid, rk, libelle, role="menuitem"):
    page.keyboard.press("Escape")
    cel = page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] td[data-dm-row='{rk}'][data-dm-col='c2']")
    cel.click()
    cel.click(button="right")
    expect(page.locator(MENU)).to_be_visible()
    page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True).hover()
    # P12-02 : un seul tri ; anciens libellés du tri automatique → menu unique (rôle indifférent)
    libelle = {"Croissant": "Tri croissant", "Décroissant": "Tri décroissant", "Aucun": "Désactiver le tri"}.get(libelle, libelle)
    page.locator(SOUS).locator("[role^=menuitem]", has=page.locator(".dm-workspace-menu__label", has_text=re.compile("^" + re.escape(libelle)))).click()


def actualiser(page, attendu_resume, valider=True):
    """Automatisation spéciale › Actualiser les modifications : résumé vérifié, puis Valider ; renvoie le texte du toast."""
    page.locator("button.dm-xl-ribbon-btn").click()
    attendre_statuts(page)
    page.locator("[data-act=refresh]").click()
    ligne = page.locator(".dm-xl-diff__row").first
    expect(ligne).to_be_visible(timeout=15000)
    expect(ligne.locator(".dm-xl-diff__sum")).to_contain_text(attendu_resume)
    resume = ligne.inner_text()
    if not valider:
        return resume
    expect(ligne.locator("input[type=checkbox]")).to_be_checked()
    page.locator("[data-validate]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    message = page.locator(".dm-workspace-toast").last.inner_text()
    page.locator(".dm-xl-close").click()
    return resume + "\n" + message


def test_d3_d4_ordre_source_tri_automatique_notifications_pptx(page, env):
    fichier = env["racine"] / "Indices.xlsx"
    classeur(fichier, [("CAC 40", 0.02), ("Nasdaq", 0.08), ("MSCI World", 0.04)])                       # jour 1
    pid, eid = importer(page, env, "Indices.xlsx", "Indices")
    p = t5.enregistrer_et_lire(page, pid)
    assert libelles(p, eid) == ["CAC 40", "Nasdaq", "MSCI World"]
    kc = cle(p, eid, "CAC 40")
    trier(page, eid, kc, "Décroissant", role="menuitemradio")      # activation sans changement de source : tri immédiat
    p = t5.enregistrer_et_lire(page, pid)
    assert libelles(p, eid) == ["Nasdaq", "MSCI World", "CAC 40"] and tab(p, eid)["content"]["sort"]["auto"]["direction"] == "desc"
    preuve(page, "P10-18_D3_1_excel_tri_auto_active")
    # jour 2 : Excel change SEULEMENT l'ordre → détecté malgré le tri automatique, affichage décroissant conservé
    h = empreinte(fichier)
    classeur(fichier, [("MSCI World", 0.04), ("CAC 40", 0.02), ("Nasdaq", 0.08)])
    texte = actualiser(page, "ordre modifié")
    p = t5.enregistrer_et_lire(page, pid)
    assert libelles(p, eid) == ["Nasdaq", "MSCI World", "CAC 40"], texte
    assert [l for l, _ in tab(p, eid)["excelLink"]["keys"]["rows"]] == ["MSCI World", "CAC 40", "Nasdaq"]   # ordre source mémorisé
    preuve(page, "P10-18_D3_2_excel_ordre_source_change_affichage_trie")
    # désactivation : aucune ligne déplacée ; actualisation suivante (classeur inchangé) → ordre d'Excel
    h2 = empreinte(fichier)
    trier(page, eid, kc, "Aucun", role="menuitemradio")
    assert libelles(t5.enregistrer_et_lire(page, pid), eid) == ["Nasdaq", "MSCI World", "CAC 40"]
    actualiser(page, "ordre du tableau à rétablir")
    assert libelles(t5.enregistrer_et_lire(page, pid), eid) == ["MSCI World", "CAC 40", "Nasdaq"]
    assert empreinte(fichier) == h2                                   # aucune écriture de TRAME dans le classeur
    # D4 : valeur texte dans la colonne de tri → tri automatique non applicable : vrai motif affiché, jamais « fusion »
    trier(page, eid, kc, "Décroissant", role="menuitemradio")
    classeur(fichier, [("MSCI World", "n.d."), ("CAC 40", 0.10), ("Nasdaq", 0.06)])
    texte = actualiser(page, "valeur")
    assert "Tri automatique non appliqué" in texte and "mélange" in texte and "usion" not in texte, texte
    p = t5.enregistrer_et_lire(page, pid)
    assert libelles(p, eid) == ["MSCI World", "CAC 40", "Nasdaq"]     # données d'Excel, ordre d'Excel, aucune permutation
    assert tab(p, eid)["content"]["sort"]["auto"] == {"columnKey": "c2", "direction": "desc"}   # règle conservée
    preuve(page, "P10-18_D4_1_excel_avertissement_tri_non_applique")
    # jour 3 : valeurs numériques → tri réappliqué : CAC 40 10 %, Nasdaq 6 %, MSCI World 3 %
    classeur(fichier, [("MSCI World", 0.03), ("CAC 40", 0.10), ("Nasdaq", 0.06)])
    actualiser(page, "valeur")
    p = t5.enregistrer_et_lire(page, pid)
    assert libelles(p, eid) == ["CAC 40", "Nasdaq", "MSCI World"]
    t = tab(p, eid)
    vals = {r["cells"]["c1"]["value"]: r["cells"]["c2"]["value"] for r in t["content"]["rows"]}
    assert vals["CAC 40"] > vals["Nasdaq"] > vals["MSCI World"]
    # Désactiver le tri (P12-02) : l'ordre actuel est conservé, tri retiré
    trier(page, eid, kc, "Désactiver le tri")
    p = t5.enregistrer_et_lire(page, pid)
    assert libelles(p, eid) == ["CAC 40", "Nasdaq", "MSCI World"] and "auto" not in (tab(p, eid)["content"].get("sort") or {})
    trier(page, eid, kc, "Tri décroissant")
    p = t5.enregistrer_et_lire(page, pid)
    # export PowerPoint natif du tableau Excel trié
    from trame import projets
    with tempfile.TemporaryDirectory() as tmp:
        r = Settings(data_dir=Path(tmp) / "data", dataloader_url="http://127.0.0.1:9/api", export_pdf=False, export_pptx=True)
        (r.data_dir / "images").mkdir(parents=True)
        cree = projets.creer(r, p, "Tri Excel D3")
        rep = TestClient(creer_app(r)).post(f"/api/projets/{cree['projectId']}/export.pptx",
                                            json={"revision": cree["trame"]["revision"], "confirmations": ["origine-indisponible"]})
        assert rep.status_code == 200, rep.text
        octets = rep.content
    tb = next(sh for sh in Presentation(io.BytesIO(octets)).slides[0].shapes if sh.has_table).table
    assert [tb.cell(i, 0).text for i in range(len(tb.rows))] == ["Indice", "CAC 40", "Nasdaq", "MSCI World"]
    xml = b"".join(zipfile.ZipFile(io.BytesIO(octets)).read(n) for n in zipfile.ZipFile(io.BytesIO(octets)).namelist() if n.endswith(".xml"))
    assert b"originalOrder" not in xml and b"Indices.xlsx" not in xml and b"Recette" not in xml and b"T_Indices" not in xml
    if os.environ.get("TRAME_P10_PREUVES"):
        Path(os.environ["TRAME_P10_PREUVES"], "P10-18_D3_excel_trie.pptx").write_bytes(octets)
    assert h != empreinte(fichier)                                    # seul le test a réécrit le classeur


def test_d5_libelles_en_double_modification_locale_puis_actualisation(page, env):
    fichier = env["racine"] / "Doublons.xlsx"
    classeur(fichier, [("Fonds", 0.01), ("Fonds", 0.05), ("Autre", 0.03)])
    pid, eid = importer(page, env, "Doublons.xlsx", "Doublons", par_position=True)
    h = empreinte(fichier)
    p = t5.enregistrer_et_lire(page, pid)
    k1, k2 = [k for _, k in tab(p, eid)["excelLink"]["keys"]["rows"][:2]]
    v1, v2 = [r["cells"]["c2"]["value"] for r in tab(p, eid)["content"]["rows"] if r["rowKey"] in (k1, k2)]
    # modification locale d'une valeur (A7 ciblé), puis tri
    cel = page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] td[data-dm-row='{k1}'][data-dm-col='c2']")
    cel.click(); page.keyboard.type("9"); page.keyboard.press("Enter")
    trier(page, eid, k1, "Tri croissant")
    p = t5.enregistrer_et_lire(page, pid)
    assert next(r for r in tab(p, eid)["content"]["rows"] if r["rowKey"] == k1)["cells"]["c2"]["value"] not in (v1, None, "")
    assert [r["rowKey"] for r in tab(p, eid)["content"]["rows"]][-1] == k1          # ordre visuel ≠ ordre Excel
    # même classeur : actualisation autorisée (empreinte identique), Excel rétablit la valeur sur la bonne ligne
    texte = actualiser(page, "classeur Excel inchangé")
    preuve(page, "P10-18_D5_1_doublons_modification_locale_actualisee")
    p = t5.enregistrer_et_lire(page, pid)
    rows = {r["rowKey"]: r["cells"]["c2"]["value"] for r in tab(p, eid)["content"]["rows"]}
    assert rows[k1] == v1 and rows[k2] == v2, texte
    assert empreinte(fichier) == h
    # doublons échangés dans Excel : le lien est PAR POSITION (choix explicite à l'import, P11-37) ; la 1re ligne d'Excel reste la 1re
    # ligne de TRAME. Le comparatif propose les valeurs (autorisé), mais Annuler ne modifie rien.
    classeur(fichier, [("Fonds", 0.05), ("Fonds", 0.01), ("Autre", 0.03)])
    avant = t5.enregistrer_et_lire(page, pid)
    texte = actualiser(page, "modifi", valider=False)
    expect(page.locator(".dm-xl-diff__row input[type=checkbox]").first).to_be_enabled()
    page.locator(".dm-xl-window [data-cancel]").click()
    page.locator(".dm-xl-close").click()
    assert t5.enregistrer_et_lire(page, pid)["slides"] == avant["slides"], texte
