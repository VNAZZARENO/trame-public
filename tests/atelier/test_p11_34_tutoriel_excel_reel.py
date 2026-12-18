"""P11-34 (V173) — vérification RÉELLE du tutoriel « Automatiser un tableau / un graphique Excel » : le parcours décrit dans la documentation est
rejoué dans le vrai Workspace (serveur TRAME de recette, racine Excel temporaire, classeurs SYNTHÉTIQUES), les messages réels sont relevés
(messages.json) et les captures qui illustrent la documentation sont produites. Aucun fichier Excel/Bloomberg réel, aucune racine de production.
P11_34_V173_DOSSIER : dossier de sortie (défaut docs/verification/_v173/reel)."""
import hashlib
import json
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))   # tests/ : excel_synthetique
from excel_synthetique import ecrire_classeur  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402

import pytest  # noqa: E402
import uvicorn  # noqa: E402
import test_phase5_sidebar_donnees as t5  # noqa: E402
from conftest import ServeurLocal, navigateur  # noqa: E402,F401
from config import Settings  # noqa: E402
from trame_api import creer_app  # noqa: E402
from test_p10_d3_d4_d5_excel_workspace import page, CREER  # noqa: F401, E402


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    """Serveur TRAME de recette : emplacement Excel autorisé « Reporting » = dossier temporaire (jamais une racine de production)."""
    faux = ServeurLocal(("127.0.0.1", 0), t5._FauxDataLoader)
    threading.Thread(target=faux.serve_forever, daemon=True).start()
    racine = tmp_path_factory.mktemp("excel")
    reglages = Settings(data_dir=tmp_path_factory.mktemp("data"), dataloader_url=f"http://127.0.0.1:{faux.server_address[1]}/api")
    reglages.excel_racines = {"Reporting": str(racine)}
    srv = uvicorn.Server(uvicorn.Config(creer_app(reglages), host="127.0.0.1", port=0, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    while not srv.started:
        time.sleep(0.05)
    yield {"base": f"http://127.0.0.1:{srv.servers[0].sockets[0].getsockname()[1]}", "racine": racine}
    srv.should_exit = True
    faux.shutdown()

RACINE_DEPOT = Path(__file__).resolve().parents[2]
SORTIE = Path(os.environ.get("P11_34_V173_DOSSIER", str(RACINE_DEPOT / "docs" / "verification" / "_v173" / "reel")))
MESSAGES = {}


def classeur_test(chemin, vl_alpha=100, lignes=(("Fonds Alpha", None, 0.0125), ("Fonds Bêta", 98.7, -0.012), ("Fonds Gamma", 101.25, 0.0083)), doublons=False):
    """Feuille « Feuil1 », tableau nommé TABLEAU_DE_TEST (Fonds, VL, Performance) et graphique « Graphique 1 » (VL par fonds)."""
    cel = {"A1": ("s", "Fonds", 4), "B1": ("s", "VL", 4), "C1": ("s", "Performance", 4)}
    for r, (nom, vl, perf) in enumerate(lignes, start=2):
        cel[f"A{r}"] = ("s", nom)
        cel[f"B{r}"] = ("n", vl_alpha if vl is None else vl, 3)
        cel[f"C{r}"] = ("n", perf, 1)
    fin = len(lignes) + 1
    ecrire_classeur(chemin, [{"name": "Feuil1", "cells": cel, "cols": [(1, 1, 16), (2, 3, 12)],
                              "tables": [{"name": "TABLEAU_DE_TEST", "ref": f"A1:C{fin}", "columns": [(1, "Fonds"), (2, "VL"), (3, "Performance")]}],
                              "charts": [{"name": "Graphique 1", "type": "column", "title": "VL par fonds",
                                          "series": [{"name_ref": "Feuil1!$B$1", "cat_ref": f"Feuil1!$A$2:$A${fin}", "val_ref": f"Feuil1!$B$2:$B${fin}", "color": "1F4E79"}]}]}])


def classeur_erreur(chemin):
    cel = {"A1": ("s", "Fonds", 4), "B1": ("s", "VL", 4), "A2": ("s", "Fonds Alpha"), "B2": ("n", 100, 3),
           "A3": ("s", "Fonds Bêta"), "B3": ("f", 'BDP("FONDS BETA","PX_LAST")', "#N/A Requesting Data...")}
    ecrire_classeur(chemin, [{"name": "Feuil1", "cells": cel, "tables": [{"name": "TABLEAU_ERREUR", "ref": "A1:B3", "columns": [(1, "Fonds"), (2, "VL")]}]}])


def appel(env, chemin_api, corps):
    req = urllib.request.Request(env["base"] + chemin_api, data=json.dumps(corps).encode(), headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"{}")


def fichiers(env, dossier):
    (dossier / "Fonds").mkdir(parents=True, exist_ok=True)
    classeur_test(dossier / "Fonds" / "TEST.xlsx")
    classeur_test(dossier / "Fonds" / "DOUBLONS.xlsx", lignes=(("Fonds Alpha", 140, 0.01), ("Fonds Alpha", 90, 0.02), ("Fonds Gamma", 101.25, 0.0083)))
    classeur_erreur(dossier / "Fonds" / "ERREUR_BLOOMBERG.xlsx")


def attendre(page):
    page.wait_for_selector(".dm-xl-page")
    page.wait_for_function("() => !document.querySelector('.dm-xl-dot--pending')", timeout=25000)
    page.wait_for_timeout(250)


def cap(loc, nom):
    SORTIE.mkdir(parents=True, exist_ok=True)
    loc.screenshot(path=str(SORTIE / (nom + ".png")), animations="disabled")


def ouvrir_excel(page):
    page.locator("button.dm-xl-ribbon-btn").click()
    attendre(page)


def remplir(page, nom, fichier, feuille, objet):
    win = page.locator(".dm-xl-window")
    win.locator("input[name=name]").fill(nom)
    champ = win.locator("input[name=file]")
    champ.fill(fichier)
    champ.dispatch_event("change")
    page.wait_for_timeout(900)
    win.locator("input[name=sheet]").fill(feuille)
    win.locator("input[name=object]").fill(objet)
    win.locator("input[name=object]").dispatch_event("input")
    page.wait_for_timeout(300)
    return win


def test_parcours_tutoriel_excel(env, page):
    SORTIE.mkdir(parents=True, exist_ok=True)
    racine = env["racine"]
    fichiers(env, racine)
    M = MESSAGES

    # --- 1. formes de chemin acceptées par le serveur (réel, HTTP) ------------------------------------------------------------------
    absolu = str(racine / "Fonds" / "TEST.xlsx")
    formes = {"relatif_racine": r"Reporting\Fonds\TEST.xlsx", "relatif_guillemets": '"' + r"Reporting\Fonds\TEST.xlsx" + '"', "absolu": absolu,
              "hors_racine": r"C:\Windows\win.ini", "fichier_inconnu": r"Reporting\Fonds\ABSENT.xlsx"}
    M["chemins"] = {}
    for cle, texte in formes.items():
        code, rep = appel(env, "/api/excel/inspecter", {"source": {"chemin": texte}})
        M["chemins"][cle] = {"saisie": texte if cle not in ("absolu",) else "(chemin absolu du serveur de recette)",
                             "code": code, "message": rep.get("detail") or rep.get("message") or rep.get("erreur") or ("ok : " + ", ".join(f["name"] for f in rep.get("feuilles", []))),
                             "objets": [o["name"] + ":" + o["type"] for o in rep.get("objets", [])] if code == 200 else None}
    code, rep = appel(env, "/api/excel/inspecter", {"source": {"chemin": r"Reporting\Fonds\TEST.xlsx"}})
    assert code == 200
    M["objets_detectes_TEST"] = [{"nom": o["name"], "type": o["type"], "feuille": o["sheet"], "detail": o.get("detail"), "utilisable": o["utilisable"], "motif": o["motif"]} for o in rep["objets"]]
    code, rep = appel(env, "/api/excel/lire", {"source": {"chemin": r"Reporting\Fonds\ERREUR_BLOOMBERG.xlsx"},
                                                "objets": [{"type": "table", "name": "TABLEAU_ERREUR", "sheet": "Feuil1"}]})
    M["lecture_erreur_bloomberg"] = {"code": code, "resultat": rep.get("resultats", [{}])[0].get("erreur")}

    # --- 2. liaison d'un TABLEAU dans le vrai Workspace -----------------------------------------------------------------------------
    page.goto(f"{env['base']}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER)
    page.goto(f"{env['base']}/projets/{pid}")
    page.wait_for_selector(".dm-workspace-slide")
    cap(page.locator(".dm-workspace-ribbon"), "e4-01-ruban-bouton-excel")
    ouvrir_excel(page)
    cap(page.locator(".dm-xl-page"), "e4-02-page-vide")
    page.locator("[data-act=import]").click()
    win = page.locator(".dm-xl-window")
    cap(win, "e4-03-fenetre-vide")
    win = remplir(page, "Performances de la semaine", r"Reporting\Fonds\TEST.xlsx".replace("Reporting", "Reporting"), "Feuil1", "TABLEAU_DE_TEST")
    cap(win, "e4-04-fenetre-remplie")
    # chemin copié « en tant que chemin d'accès » (avec guillemets) saisi dans le champ : relevé du comportement réel
    champ = win.locator("input[name=file]")
    champ.fill('"Reporting\\Fonds\\TEST.xlsx"')
    champ.dispatch_event("change")
    page.wait_for_timeout(1200)
    M["ui_guillemets_champ_fichier"] = {"message": win.locator(".dm-xl-msg").inner_text(), "feuilles_proposees": page.locator("#dm-xl-sheets option").count()}
    win.locator("input[name=sheet]").fill("Feuil1")
    win.locator("input[name=object]").fill("TABLEAU_DE_TEST")
    win.locator("input[name=object]").dispatch_event("input")
    page.wait_for_timeout(300)
    win.locator("button[type=submit]").click()
    page.wait_for_timeout(1500)
    M["ui_guillemets_creation"] = {"fenetre_encore_ouverte": page.locator(".dm-xl-window").count() == 1,
                                   "message": page.locator(".dm-xl-window .dm-xl-msg").inner_text() if page.locator(".dm-xl-window").count() else None}
    if page.locator(".dm-xl-window").count():                               # refusée : on recommence sans guillemets (conseil du tutoriel)
        win = remplir(page, "Performances de la semaine", r"Reporting\Fonds\TEST.xlsx", "Feuil1", "TABLEAU_DE_TEST")
        win.locator("button[type=submit]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    attendre(page)
    cap(page.locator(".dm-xl-page"), "e4-05-liste-apres-liaison")
    page.locator("[data-act=view]").first.click()
    page.wait_for_timeout(500)
    cap(page.locator(".dm-xl-card").first, "e4-06-carte-voir")
    page.locator(".dm-xl-close").click()
    page.wait_for_timeout(400)
    cap(page.locator(".dm-workspace-slide"), "e4-07-slide-tableau")

    # --- 3. actualisation : 100 -> 150 -----------------------------------------------------------------------------------------------
    classeur_test(racine / "Fonds" / "TEST.xlsx", vl_alpha=150)
    ouvrir_excel(page)
    cap(page.locator(".dm-xl-card").first, "e6-01-statut-actualisation-necessaire")
    M["statut_apres_modification"] = page.locator(".dm-xl-card__status").first.inner_text()
    page.locator("[data-act=refresh]").click()
    page.wait_for_selector("[data-validate]:not([disabled])", timeout=20000)
    cap(page.locator(".dm-xl-window"), "e6-02-comparaison")
    page.locator(".dm-xl-diff summary").first.click()
    page.wait_for_timeout(200)
    cap(page.locator(".dm-xl-window"), "e6-03-comparaison-detail")
    M["comparaison_100_150"] = {"resume": page.locator(".dm-xl-diff__sum").first.inner_text(), "detail": page.locator(".dm-xl-diff details li").all_inner_texts()}
    page.locator("[data-validate]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    attendre(page)
    cap(page.locator(".dm-xl-card").first, "e6-04-apres-actualisation")
    page.locator(".dm-xl-close").click()
    page.wait_for_timeout(300)
    cap(page.locator(".dm-workspace-slide"), "e6-05-slide-150")
    M["cellule_VL_alpha_apres"] = page.locator(".dm-workspace-slide td").all_inner_texts()
    # ajout puis suppression d'une ligne
    classeur_test(racine / "Fonds" / "TEST.xlsx", vl_alpha=150, lignes=(("Fonds Alpha", None, 0.0125), ("Fonds Bêta", 98.7, -0.012), ("Fonds Gamma", 101.25, 0.0083), ("Fonds Delta", 99.5, 0.004)))
    ouvrir_excel(page)
    page.locator("[data-act=refresh]").click()
    page.wait_for_selector("[data-validate]:not([disabled])", timeout=20000)
    page.locator(".dm-xl-diff summary").first.click()
    M["ajout_ligne"] = {"resume": page.locator(".dm-xl-diff__sum").first.inner_text(), "detail": page.locator(".dm-xl-diff details li").all_inner_texts()}
    cap(page.locator(".dm-xl-window"), "e6-06-comparaison-ajout-ligne")
    page.locator("[data-validate]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    attendre(page)
    classeur_test(racine / "Fonds" / "TEST.xlsx", vl_alpha=150, lignes=(("Fonds Alpha", None, 0.0125), ("Fonds Gamma", 101.25, 0.0083)))
    page.locator(".dm-xl-close").click()
    ouvrir_excel(page)
    page.locator("[data-act=refresh]").click()
    page.wait_for_selector("[data-validate]:not([disabled])", timeout=20000)
    page.locator(".dm-xl-diff summary").first.click()
    M["suppression_ligne"] = {"resume": page.locator(".dm-xl-diff__sum").first.inner_text(), "detail": page.locator(".dm-xl-diff details li").all_inner_texts()}
    cap(page.locator(".dm-xl-window"), "e6-07-comparaison-suppression-ligne")
    page.locator("[data-validate]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    attendre(page)

    # --- 4. gérer : modifier / supprimer -------------------------------------------------------------------------------------------
    page.locator("[data-act=edit]").first.click()
    page.wait_for_timeout(1200)
    cap(page.locator(".dm-xl-window"), "e7-01-fenetre-modifier")
    page.locator(".dm-xl-window [data-cancel]").click()
    page.locator("[data-act=delete]").first.click()
    cap(page.locator(".dm-xl-window"), "e7-02-fenetre-supprimer")
    page.locator(".dm-xl-window [data-cancel]").click()
    page.locator(".dm-xl-close").click()

    # --- 5. graphique ----------------------------------------------------------------------------------------------------------------
    classeur_test(racine / "Fonds" / "TEST.xlsx")
    ouvrir_excel(page)
    page.locator("[data-act=import]").click()
    win = page.locator(".dm-xl-window")
    page.locator(".dm-xl-mode[data-kind=chart]").click()
    win = remplir(page, "Courbe des VL", r"Reporting\Fonds\TEST.xlsx", "Feuil1", "Graphique 1")
    cap(win, "g-01-fenetre-graphique")
    win.locator("button[type=submit]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    attendre(page)
    cap(page.locator(".dm-xl-page"), "g-02-liste-graphique")
    page.locator(".dm-xl-close").click()
    page.wait_for_timeout(500)
    cap(page.locator(".dm-workspace-slide"), "g-03-slide-graphique")

    # --- 6. erreurs dans la fenêtre de liaison ------------------------------------------------------------------------------------
    M["erreurs_fenetre"] = {}
    ouvrir_excel(page)
    page.locator("[data-act=import]").click()
    for cle, (fich, feu, obj) in {"tableau_inconnu": (r"Reporting\Fonds\TEST.xlsx", "Feuil1", "TABLEAU_TEST"),
                                  "erreur_bloomberg": (r"Reporting\Fonds\ERREUR_BLOOMBERG.xlsx", "Feuil1", "TABLEAU_ERREUR")}.items():
        win = remplir(page, "Essai", fich, feu, obj)
        win.locator("button[type=submit]").click()
        page.wait_for_timeout(1200)
        M["erreurs_fenetre"][cle] = page.locator(".dm-xl-window .dm-xl-msg").inner_text()
        if cle in ("tableau_inconnu", "erreur_bloomberg"):
            cap(page.locator(".dm-xl-window"), "x-" + cle)
    page.locator(".dm-xl-window [data-x]").click()
    page.locator(".dm-xl-close").click()

    # --- 7. libellés identiques : liaison créée avec des libellés UNIQUES (mode par libellé), puis Excel introduit des doublons et
    #        modifie une valeur : actualisation refusée avec un message explicite (P11-37 : depuis la V175, importer un tableau déjà en
    #        double propose le mode par position ; ce refus concerne donc les liaisons par libellé, notamment les anciennes) ----------
    classeur_test(racine / "Fonds" / "DOUBLONS.xlsx", lignes=(("Fonds Alpha", 140, 0.01), ("Fonds Bêta", 90, 0.02), ("Fonds Gamma", 101.25, 0.0083)))
    page.goto(f"{env['base']}/projets/{pid}")
    page.wait_for_selector(".dm-workspace-slide")
    ouvrir_excel(page)
    page.locator("[data-act=import]").click()
    win = remplir(page, "Doublons", r"Reporting\Fonds\DOUBLONS.xlsx", "Feuil1", "TABLEAU_DE_TEST")
    win.locator("button[type=submit]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    attendre(page)
    M["doublons_statut_apres_import"] = page.locator(".dm-xl-card").last.inner_text()
    classeur_test(racine / "Fonds" / "DOUBLONS.xlsx", lignes=(("Fonds Alpha", 20, 0.01), ("Fonds Alpha", 90, 0.02), ("Fonds Gamma", 101.25, 0.0083)))
    empreinte_doublons = hashlib.sha256((racine / "Fonds" / "DOUBLONS.xlsx").read_bytes()).hexdigest()
    page.locator(".dm-xl-close").click()
    ouvrir_excel(page)
    cap(page.locator(".dm-xl-card").last, "x-doublons-statut")
    M["doublons_statut_apres_modification"] = page.locator(".dm-xl-card").last.inner_text()
    page.locator("[data-act=refresh]").click()
    page.wait_for_timeout(2500)
    cap(page.locator(".dm-xl-window"), "x-doublons-refus")
    M["doublons_comparaison"] = page.locator(".dm-xl-diff").inner_text()
    page.locator(".dm-xl-window [data-cancel]").click()

    # --- 8. TRAME ne modifie jamais le classeur source (empreinte du classeur lu et actualisé, comparée après toutes les opérations) ---
    M["classeur_source_inchange_par_TRAME"] = hashlib.sha256((racine / "Fonds" / "DOUBLONS.xlsx").read_bytes()).hexdigest() == empreinte_doublons
    (SORTIE / "messages.json").write_text(json.dumps(M, ensure_ascii=False, indent=1), encoding="utf-8")
