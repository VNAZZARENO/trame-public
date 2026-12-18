"""P9-11 — corbeille des présentations (9 - PHASE 9.md, second BUG FEATURES N°10 ; décisions Q4 / Q5).

Vraie API (TestClient), dossier de données temporaire, présentation synthétique complète : 3 slides, tableaux et
graphiques, formules (contrat de calcul), liaisons DataLoader, images (data/images), groupe nommé, bordures de cadre et
contour mémorisé (Batch 1), commentaires avec réaction, dépôt d'import avec son PPTX d'origine. Vérifie, fichiers et
propriétés persistantes à l'appui : suppression réversible, disparition des listes, corbeille, redémarrage, restauration
à l'identique (même identifiant), anciennes sessions refusées (404 puis 409, routes de commentaires comprises),
deuxième cycle, export PowerPoint après restauration, collisions, erreurs d'écriture, requêtes simultanées, autres
présentations intactes.
"""
import copy
import hashlib
import json
import os
import threading
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from config import Settings
from trame import fichiers, projets
from trame_api import creer_app

FIXTURE = Path(__file__).parent / "contrat_poc2" / "fixtures" / "poc2_complet.json"
DEPOT = "abcdef123456"
PPTX_ORIGINE = b"PK\x03\x04 PPTX d'origine synthetique"


def reglages(tmp_path):
    return Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api", export_pptx=True, phase6_calculations=True)


def empreintes(dossier: Path, exclus=()):
    """Empreinte de chaque fichier du dossier (chemin relatif → sha256), hors fichiers exclus."""
    return {str(p.relative_to(dossier)).replace("\\", "/"): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(dossier.rglob("*")) if p.is_file() and p.name != ".verrou" and not any(str(p.relative_to(dossier)).replace("\\", "/").startswith(x) for x in exclus)}


def complete(c, r):
    """Présentation synthétique complète, enregistrée par la vraie API ; renvoie (pid, projet enregistré)."""
    pid = c.post("/api/projets", json={"nom": "Corbeille synthetique", "auteur": "Test"}).json()["projectId"]
    p = c.get("/api/projets/" + pid).json()
    f = json.loads(FIXTURE.read_text(encoding="utf-8"))
    p["slides"], p["slideSize"] = f["slides"], f.get("slideSize", p.get("slideSize"))
    els = [e for s in p["slides"] for e in s["elements"]]
    table = next(e for e in els if e["kind"] == "table")
    cell = next(cl for row in table["content"]["rows"] for cl in row["cells"].values() if not cl.get("bindingId"))
    cell.update(value=.05, bindingId=None, formula={"expr": "=PERF(105;100)", "dialect": "trame-fr-1", "state": "valid", "error": None, "signature": "v1:0123abcd"})
    p["calculationContract"] = "trame-calc-1"
    charts = [e for e in p["slides"][1]["elements"] if e["kind"] == "chart"][:2] or [e for e in els if e["kind"] == "chart"][:2]
    for e in charts:
        e.update(groupId="grp-corbeille", groupName="Groupe synthétique")
    texte = next(e for e in els if e["kind"] == "text")
    texte["style"]["frameBorder"] = {"enabled": True, "sides": {"top": True, "right": False, "bottom": True, "left": False}, "widthPt": 2, "dash": "dashed", "color": "#C00000"}
    forme = next(e for e in els if e["kind"] == "shape")
    forme["style"].update(stroke=None, restoreStroke="#12B76A")
    p["trame"]["depot_id"] = DEPOT
    rep = c.put("/api/projets/" + pid, json={"projet": p, "auteur": "Test", "base": p["trame"]["revision"], "calculationContract": "trame-calc-1"})
    assert rep.status_code == 200, rep.text
    dossier = r.depots / DEPOT
    dossier.mkdir(parents=True)
    (dossier / "source.pptx").write_bytes(PPTX_ORIGINE)
    (dossier / "manifeste.json").write_text(json.dumps({"id": DEPOT, "etat": "pret", "projet_id": pid}), encoding="utf-8")
    sid = p["slides"][0]["slideId"]
    url = f"/api/projets/{pid}/commentaires"
    rev = c.get(url).json()["revision"]
    rev = c.put(url, json={"base": rev, "action": "create", "parentId": None, "target": {"slideId": sid, "elementId": None}, "authorName": "Test", "text": "Commentaire synthétique"}).json()
    cid = rev["entries"][0]["id"]
    assert c.put(url, json={"base": rev["revision"], "action": "like", "commentId": cid, "authorName": "Test", "liked": True}).status_code == 200
    projet = c.get("/api/projets/" + pid).json()
    assert projet["calculationContract"] == "trame-calc-1"
    return pid, projet


def sans_revision(p):
    q = copy.deepcopy(p)
    q["trame"].pop("revision")
    return q


def test_p9_11_suppression_reversible_restauration_identique(tmp_path):
    r = reglages(tmp_path)
    with TestClient(creer_app(r)) as c:
        pid, avant = complete(c, r)
        temoin = c.post("/api/projets", json={"nom": "Témoin", "auteur": "Test"}).json()["projectId"]
        rev0 = avant["trame"]["revision"]
        commentaires0 = c.get(f"/api/projets/{pid}/commentaires").json()
        images = [e["content"]["src"] for s in avant["slides"] for e in s["elements"] if e["kind"] == "image" and e["content"].get("src")]
        assert any((r.data_dir / "images" / src.rsplit("/", 1)[1]).exists() for src in images)   # image enregistrée sur le disque (data/images)
        fichiers_avant = empreintes(r.data_dir, exclus=("projets/" + pid, "corbeille/", "commentaires/" + pid))

        # 1. Suppression normale : déplacement réversible, rien effacé
        rep = c.delete(f"/api/projets/{pid}", params={"auteur": "Bruno synthétique"})
        assert rep.status_code == 200 and rep.json() == {"supprime": pid, "corbeille": True}
        assert pid not in [p["projectId"] for p in c.get("/api/projets").json()]
        assert c.get(f"/api/projets/{pid}").status_code == 404
        jetees = c.get("/api/corbeille").json()
        assert [p["projectId"] for p in jetees] == [pid] and jetees[0]["supprimePar"] == "Bruno synthétique" and jetees[0]["supprimeLe"]
        assert not (r.projets / f"{pid}.json").exists() and (r.data_dir / "corbeille" / f"{pid}.json").exists()
        assert empreintes(r.data_dir, exclus=("projets/" + pid, "corbeille/", "commentaires/" + pid)) == fichiers_avant   # dépôt, PPTX, images, commentaires, témoin
        assert c.get(f"/api/corbeille/{pid}/apercu").json()["slide"]["slideId"] == avant["slides"][0]["slideId"]

        # 2. Ancienne session : aucune écriture ne modifie ni ne recrée la présentation (404)
        assert c.put(f"/api/projets/{pid}", json={"projet": avant, "auteur": "Test", "base": rev0, "calculationContract": "trame-calc-1"}).status_code == 404
        assert c.put(f"/api/projets/{pid}/commentaires", json={"base": commentaires0["revision"], "action": "create", "parentId": None,
                     "target": {"slideId": avant["slides"][0]["slideId"], "elementId": None}, "authorName": "X", "text": "y"}).status_code == 404
        assert c.get(f"/api/projets/{pid}/commentaires").status_code == 404
        assert c.put(f"/api/projets/{pid}/registre", json={"nom": "Renommé"}).status_code == 404
        assert c.post(f"/api/projets/{pid}/dupliquer", json={}).status_code == 404
        assert not (r.projets / f"{pid}.json").exists()

    # 3. Redémarrage du serveur : la corbeille est persistante (disque)
    with TestClient(creer_app(r)) as c:
        assert [p["projectId"] for p in c.get("/api/corbeille").json()] == [pid]
        # 4. Restauration : la présentation d'origine revient, même identifiant, contenu identique
        rep = c.post(f"/api/corbeille/{pid}/restaurer")
        assert rep.status_code == 200 and rep.json()["projectId"] == pid
        apres = c.get(f"/api/projets/{pid}").json()
        assert sans_revision(apres) == sans_revision(avant) and apres["trame"]["revision"] == rev0 + 2
        assert c.get(f"/api/projets/{pid}/commentaires").json()["entries"] == commentaires0["entries"]
        # D1 : seule la révision du magasin de commentaires a changé (+1 à la corbeille, +1 à la restauration)
        assert c.get(f"/api/projets/{pid}/commentaires").json()["revision"] == commentaires0["revision"] + 2
        assert c.get("/api/corbeille").json() == []
        assert empreintes(r.data_dir, exclus=("projets/" + pid, "corbeille/", "commentaires/" + pid)) == fichiers_avant
        assert not list((r.data_dir / "corbeille").iterdir())
        # 5. Ancienne session après restauration : 409, jamais d'écrasement silencieux
        rep = c.put(f"/api/projets/{pid}", json={"projet": avant, "auteur": "Test", "base": rev0, "calculationContract": "trame-calc-1"})
        assert rep.status_code == 409 and c.get(f"/api/projets/{pid}").json() == apres
        # 6. Export PowerPoint après restauration
        body = {"revision": apres["trame"]["revision"], "confirmations": []}
        rapport = c.post(f"/api/projets/{pid}/export/rapport", json=body).json()
        body["confirmations"] = list(rapport.get("confirmationsRequises") or [])
        exp = c.post(f"/api/projets/{pid}/export.pptx", json=body)
        assert exp.status_code == 200 and exp.content[:2] == b"PK", exp.text[:300]
        if os.environ.get("TRAME_P9_PREUVES"):   # PPTX de preuve : export natif de la présentation restaurée
            (Path(os.environ["TRAME_P9_PREUVES"]) / "pptx").mkdir(parents=True, exist_ok=True)
            (Path(os.environ["TRAME_P9_PREUVES"]) / "pptx" / "P9-11_presentation_restauree.pptx").write_bytes(exp.content)
        # 7. Deuxième cycle ; suppressions et restaurations répétées
        assert c.delete(f"/api/projets/{pid}").status_code == 200
        assert c.delete(f"/api/projets/{pid}").status_code == 404
        assert c.post(f"/api/corbeille/{pid}/restaurer").status_code == 200
        assert c.post(f"/api/corbeille/{pid}/restaurer").status_code == 404
        final = c.get(f"/api/projets/{pid}").json()
        assert sans_revision(final) == sans_revision(avant) and final["trame"]["revision"] == rev0 + 4
        assert c.get(f"/api/projets/{temoin}").status_code == 200 and (r.depots / DEPOT / "source.pptx").read_bytes() == PPTX_ORIGINE
        assert c.get("/api/projets/prj-inconnu").status_code == 404 and c.delete("/api/projets/prj-inconnu").status_code == 404
        assert c.post("/api/corbeille/prj-inconnu/restaurer").status_code == 404 and c.post("/api/corbeille/..%2Fx/restaurer").status_code == 404


def test_p9_11_collisions_erreur_d_ecriture_et_requetes_simultanees(tmp_path, monkeypatch):
    r = reglages(tmp_path)
    with TestClient(creer_app(r)) as c:
        pid = c.post("/api/projets", json={"nom": "Collision", "auteur": "Test"}).json()["projectId"]
        # Collision : un fichier actif de même identifiant → restauration refusée (409), rien modifié
        assert c.delete(f"/api/projets/{pid}").status_code == 200
        jete = (r.data_dir / "corbeille" / f"{pid}.json").read_bytes()
        (r.projets / f"{pid}.json").write_bytes(jete)
        assert c.post(f"/api/corbeille/{pid}/restaurer").status_code == 409
        assert (r.data_dir / "corbeille" / f"{pid}.json").read_bytes() == jete and (r.projets / f"{pid}.json").read_bytes() == jete
        # … et la même présentation ne peut pas être mise deux fois à la corbeille (409, rien modifié)
        assert c.delete(f"/api/projets/{pid}").status_code == 409
        (r.projets / f"{pid}.json").unlink()
        assert c.post(f"/api/corbeille/{pid}/restaurer").status_code == 200
        # Fichier étranger dans la corbeille : ignoré par la liste, jamais effacé
        (r.data_dir / "corbeille" / "prj-etranger.json").write_text("{pas du json", encoding="utf-8")
        assert c.get("/api/corbeille").json() == [] and (r.data_dir / "corbeille" / "prj-etranger.json").exists()
        # Erreur d'écriture (fichier occupé) pendant le déplacement : 503, la présentation reste active et lisible
        reel = fichiers.avec_reprises

        def occupe(action, quoi):
            if quoi.startswith("Mise à la corbeille"):
                raise fichiers.FichierOccupe(13, quoi + " : fichier occupé (simulé)")
            return reel(action, quoi)
        monkeypatch.setattr(fichiers, "avec_reprises", occupe)
        assert c.delete(f"/api/projets/{pid}").status_code == 503
        monkeypatch.setattr(fichiers, "avec_reprises", reel)
        assert c.get(f"/api/projets/{pid}").status_code == 200 and not (r.data_dir / "corbeille" / f"{pid}.json").exists()
        # Requêtes simultanées : deux suppressions → une seule réussit, une seule copie dans la corbeille
        resultats = []
        fils = [threading.Thread(target=lambda: resultats.append(c.delete(f"/api/projets/{pid}").status_code)) for _ in range(2)]
        [f.start() for f in fils]
        [f.join() for f in fils]
        assert sorted(resultats) == [200, 404], resultats
        assert [p["projectId"] for p in c.get("/api/corbeille").json()] == [pid]
        resultats = []
        fils = [threading.Thread(target=lambda: resultats.append(c.post(f"/api/corbeille/{pid}/restaurer").status_code)) for _ in range(2)]
        [f.start() for f in fils]
        [f.join() for f in fils]
        assert sorted(resultats) == [200, 404], resultats
        assert c.get(f"/api/projets/{pid}").status_code == 200


def test_p9_11_projet_ancien_sans_revision_et_import_repris(tmp_path):
    """Présentation ancienne (sans trame.revision) : mise à la corbeille et restaurée. Reprise d'un import interrompu :
    la présentation à la corbeille est retrouvée, jamais recréée."""
    r = reglages(tmp_path)
    with TestClient(creer_app(r)) as c:
        pid = c.post("/api/projets", json={"nom": "Ancienne", "auteur": "Test"}).json()["projectId"]
        brut = json.loads((r.projets / f"{pid}.json").read_text(encoding="utf-8"))
        brut["trame"].pop("revision")
        brut["trame"]["depot_id"] = DEPOT
        (r.projets / f"{pid}.json").write_text(json.dumps(brut), encoding="utf-8")
        assert c.delete(f"/api/projets/{pid}").status_code == 200
        assert projets.trouver_par_depot(r, DEPOT) == pid
        assert c.post(f"/api/corbeille/{pid}/restaurer").status_code == 200
        assert c.get(f"/api/projets/{pid}").json()["trame"]["revision"] == 2
