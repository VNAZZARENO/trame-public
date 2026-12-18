"""TASK 18 — lectures et écritures simultanées sous Windows : aucune donnée perdue, tronquée ou écrasée sans le dire.

Reprend les deux tests de reproduction du diagnostic (rapport PHASE3_TASK18), adaptés au comportement corrigé, et un
troisième pour la reprise d'un import partiellement effectué. Serveur FastAPI réel, dossiers temporaires (tmp_path),
données synthétiques. Un « lecteur extérieur » (OneDrive, antivirus) est simulé par un vrai descripteur Windows ouvert
sur le fichier, sans partage en suppression : c'est lui qui provoquait WinError 5.
"""
import json
import os
import subprocess
import sys
import threading
import time

import pytest
from fastapi.testclient import TestClient

from config import Settings
from tests.test_trame import _faux_rendu, _pptx
from trame import fichiers, lecture, magasin, projets
from trame_api import creer_app


@pytest.fixture
def serveur(tmp_path, monkeypatch):
    monkeypatch.setattr(lecture, "rendre", _faux_rendu)
    reglages = Settings(data_dir=tmp_path)
    app = creer_app(reglages)
    app.state.lancer = lambda depot_id: None   # import piloté par le test
    return reglages, app


def client(app):
    return TestClient(app, raise_server_exceptions=False)


def nouveau_projet(c):
    r = c.post("/api/projets", json={"nom": "Concurrence (synthétique)", "auteur": "Test"})
    assert r.status_code == 200, r.text
    return r.json()["projectId"]


def fichier(reglages, pid):
    return reglages.projets / f"{pid}.json"


def temporaires(reglages):
    return [x.name for x in reglages.data_dir.rglob("*.tmp")]


def tenir(chemin, duree):
    """Lecteur extérieur : garde le fichier ouvert `duree` secondes (fil séparé) ; renvoie le fil."""
    pret = threading.Event()

    def garder():
        with open(chemin, "rb"):
            pret.set()
            time.sleep(duree)
    t = threading.Thread(target=garder)
    t.start()
    pret.wait()
    return t


# 1. Concurrence : lecteur extérieur bref ou long, requêtes HTTP simultanées, suivi d'import, deux processus ------------
def test_concurrence_lectures_ecritures(serveur, tmp_path):
    reglages, app = serveur
    # A. lecteur extérieur bref (300 ms) : nouvel essai, écriture réussie ; long (4 s) : erreur explicite, fichier intact
    f = tmp_path / "a.json"
    projets._ecrire(f, {"v": 1})
    t = tenir(f, 0.3)
    projets._ecrire(f, {"v": 2})
    t.join()
    assert json.loads(f.read_text(encoding="utf-8")) == {"v": 2}
    t = tenir(f, 4)
    with pytest.raises(fichiers.FichierOccupe):
        projets._ecrire(f, {"v": 3})
    t.join()
    assert json.loads(f.read_text(encoding="utf-8")) == {"v": 2} and not temporaires(reglages) and not list(tmp_path.glob("*.tmp"))
    # B. HTTP réel : 60 enregistrements pendant des lectures en boucle (projet, liste, aperçu) : aucune erreur
    c1, c2 = client(app), client(app)
    pid = nouveau_projet(c1)
    arret, autres, lus = threading.Event(), [], [0]

    def lire_en_boucle():
        while not arret.is_set():
            for url in (f"/api/projets/{pid}", "/api/projets", f"/api/projets/{pid}/apercu"):
                r = c2.get(url)
                if r.status_code == 200:
                    r.json()
                    lus[0] += 1
                else:
                    autres.append((url, r.status_code, r.text[:160]))
    lecteur = threading.Thread(target=lire_en_boucle)
    lecteur.start()
    base, echecs = 0, []
    for i in range(60):
        p = c1.get(f"/api/projets/{pid}").json()
        p["name"] = f"Version {i}"
        r = c1.put(f"/api/projets/{pid}", json={"projet": p, "auteur": "Test", "base": base})
        if r.status_code == 200:
            base = r.json()["trame"]["revision"]
        else:
            echecs.append((i, r.status_code, r.text[:200]))
    arret.set()
    lecteur.join()
    final = json.loads(fichier(reglages, pid).read_text(encoding="utf-8"))
    assert not echecs and not autres, (echecs[:3], autres[:3])
    assert final["trame"]["revision"] == 60 and final["name"] == "Version 59" and lus[0] > 0 and not temporaires(reglages)
    # C. suivi d'import : lectures du manifeste (navigateur) pendant ses écritures (fil d'import)
    depot = magasin.creer_depot(reglages, "Suivi.pptx", _pptx(), "Test")
    manifeste = reglages.depots / depot["id"] / "manifeste.json"
    arret.clear()
    erreurs_suivi = []

    def suivre():
        while not arret.is_set():
            try:
                assert magasin.lire_depot(reglages, depot["id"])["etat"] == "en_cours"
            except Exception as exc:   # noqa: BLE001 — relevé tel quel
                erreurs_suivi.append(repr(exc))
    suivi = threading.Thread(target=suivre)
    suivi.start()
    for i in range(100):
        magasin._ecrire_manifeste(reglages, manifeste, {**depot, "etape": f"Étape {i}"})
    arret.set()
    suivi.join()
    assert not erreurs_suivi, erreurs_suivi[:3]
    # D. deux processus Trame sur le même dossier : le second attend le verrou du premier (exclusion réelle)
    code = ("import sys, time; sys.path.insert(0, sys.argv[1]); from trame import fichiers; "
            "from pathlib import Path\nwith fichiers.verrou(Path(sys.argv[2])):\n print('tenu', flush=True); time.sleep(1.5)")
    autre = subprocess.Popen([sys.executable, "-c", code, os.getcwd(), str(reglages.data_dir)], stdout=subprocess.PIPE, text=True)
    assert autre.stdout.readline().strip() == "tenu"
    t0 = time.monotonic()
    assert projets.lire(reglages, pid)["name"] == "Version 59"
    attente = time.monotonic() - t0
    autre.wait(10)
    assert attente > 0.8, f"lecture non bloquée par le verrou de l'autre processus ({attente:.2f} s)"


# 2. Intégrité : Configuration puis atelier obsolète (C4), échec d'écriture explicite, import et manifeste (C3) --------
def test_integrite_revisions_renommage_et_import(serveur, monkeypatch):
    reglages, app = serveur
    c = client(app)
    pid = nouveau_projet(c)
    # a. C4 : l'atelier a ouvert la révision 0 ; la Configuration renomme ; l'atelier obsolète est refusé (409)
    ouvert = c.get(f"/api/projets/{pid}").json()
    r = c.put(f"/api/projets/{pid}/registre", json={"nom": "Nom fixé par la Configuration", "mainteneur": "M. Registre"})
    assert r.status_code == 200
    ouvert["slides"][0]["name"] = "Slide modifiée dans l'atelier"
    r = c.put(f"/api/projets/{pid}", json={"projet": ouvert, "auteur": "Atelier", "base": 0})
    assert r.status_code == 409 and "rechargez" in r.json()["detail"]
    f = json.loads(fichier(reglages, pid).read_text(encoding="utf-8"))
    assert (f["name"], f["trame"]["mainteneur"], f["trame"]["revision"]) == ("Nom fixé par la Configuration", "M. Registre", 1)
    recharge = c.get(f"/api/projets/{pid}").json()                            # l'atelier recharge puis enregistre
    recharge["slides"][0]["name"] = "Slide modifiée dans l'atelier"
    r = c.put(f"/api/projets/{pid}", json={"projet": recharge, "auteur": "Atelier", "base": recharge["trame"]["revision"]})
    f = json.loads(fichier(reglages, pid).read_text(encoding="utf-8"))
    assert r.status_code == 200 and f["name"] == "Nom fixé par la Configuration" and f["slides"][0]["name"] == "Slide modifiée dans l'atelier"
    # b. échec d'écriture réel au-delà des reprises : 503 au message fidèle, fichier intact, nouvel essai sans double incrément
    p = c.get(f"/api/projets/{pid}").json()
    base, avant = p["trame"]["revision"], fichier(reglages, pid).read_bytes()
    p["name"] = "Après échec"
    t = tenir(fichier(reglages, pid), 4)
    r1 = c.put(f"/api/projets/{pid}", json={"projet": p, "auteur": "Test", "base": base})
    t.join()
    assert r1.status_code == 503 and "n'a pas été enregistrée" in r1.json()["detail"] and "intacte" in r1.json()["detail"]
    assert fichier(reglages, pid).read_bytes() == avant and not temporaires(reglages)
    r2 = c.put(f"/api/projets/{pid}", json={"projet": p, "auteur": "Test", "base": base})
    assert r2.status_code == 200 and r2.json()["trame"]["revision"] == base + 1
    # c. C3 : étape non écrite (manifeste tenu) puis écriture FINALE bloquée au-delà de ses essais
    monkeypatch.setattr(magasin, "FINALISATION_S", 1.0)
    depot = magasin.creer_depot(reglages, "Import.pptx", _pptx(), "Test")
    manifeste = reglages.depots / depot["id"] / "manifeste.json"
    vrai_rendre, vrai_creer, tenus = lecture.rendre, projets.creer, []

    def rendre_puis_tenir(*a, **k):
        n = vrai_rendre(*a, **k)
        tenus.append(tenir(manifeste, 3))     # l'étape « Reconstruction des diapositives » ne peut pas s'écrire
        return n

    def creer_puis_tenir(*a, **k):
        projet = vrai_creer(*a, **k)
        for th in tenus:
            th.join()
        tenus.append(tenir(manifeste, 6))     # l'écriture finale échoue pendant toute sa fenêtre d'essais
        return projet
    monkeypatch.setattr(lecture, "rendre", rendre_puis_tenir)
    monkeypatch.setattr(projets, "creer", creer_puis_tenir)
    magasin.traiter_depot(reglages, depot["id"])                              # aucune exception ne sort du fil
    sur_disque = json.loads(manifeste.read_text(encoding="utf-8"))
    tenus[-1].join()
    crees = [x.stem for x in reglages.projets.glob("prj-*.json") if x.stem != pid]
    assert len(crees) == 1 and sur_disque["etat"] == "en_cours"               # l'état final n'a pas pu s'écrire…
    m = c.get(f"/api/depots/{depot['id']}").json()                            # …la lecture suivante le rétablit
    assert (m["etat"], m["projet_id"]) == ("pret", crees[0]) and m.get("reprise") and "rétabli" in m["avertissement"]
    assert json.loads(manifeste.read_text(encoding="utf-8"))["etat"] == "pret" and not temporaires(reglages)


# 3. Reprise d'un import partiellement effectué (Trame arrêtée pendant l'import, ou deuxième instance vivante) --------
def test_reprise_imports_interrompus(serveur):
    reglages, app = serveur
    c = client(app)
    mort = subprocess.Popen([sys.executable, "-c", "pass"])
    mort.wait()
    vivant = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"])
    try:
        cas = {}
        for nom in ("projet_cree", "rien_cree", "autre_instance", "actif_ici"):
            d = magasin.creer_depot(reglages, f"{nom}.pptx", _pptx(), "Test")
            cas[nom] = d["id"]
            if nom != "actif_ici":
                with magasin._actifs_verrou:
                    magasin._actifs.discard(d["id"])
            chemin = reglages.depots / d["id"] / "manifeste.json"
            m = json.loads(chemin.read_text(encoding="utf-8"))
            m["processus"] = vivant.pid if nom == "autre_instance" else (os.getpid() if nom == "actif_ici" else mort.pid)
            chemin.write_text(json.dumps(m), encoding="utf-8")
        # présentation créée par l'import « projet_cree » avant l'arrêt (manifeste jamais finalisé)
        p = projets.vierge("Créée avant l'arrêt")
        p["trame"] = {"depot_id": cas["projet_cree"]}
        cree = projets.creer(reglages, p, "Test")["projectId"]
        repris = magasin.recuperer_interrompus(reglages)                      # démarrage de Trame
        assert sorted(repris) == sorted([cas["projet_cree"], cas["rien_cree"]])
        m = c.get(f"/api/depots/{cas['projet_cree']}").json()
        assert (m["etat"], m["projet_id"]) == ("pret", cree) and m["reprise"]
        m = c.get(f"/api/depots/{cas['rien_cree']}").json()
        assert m["etat"] == "echec" and m["projet_id"] is None and "importez de nouveau" in m["erreur"]
        for nom in ("autre_instance", "actif_ici"):                          # import peut-être en cours : intact
            m = c.get(f"/api/depots/{cas[nom]}").json()
            assert m["etat"] == "en_cours" and not m.get("reprise"), nom
        assert len([x for x in reglages.projets.glob("prj-*.json")]) == 1     # aucune présentation fabriquée
    finally:
        vivant.kill()
        with magasin._actifs_verrou:
            magasin._actifs.difference_update(cas.values())
