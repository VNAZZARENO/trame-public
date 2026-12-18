"""P9-11 clôture D1 — anciennes sessions après mise à la corbeille puis restauration (commentaires ET registre).

Deux sessions ouvertes sur la même présentation (A et B) ; A la met à la corbeille ; B tente d'écrire pendant qu'elle y
est (refus explicite, fichiers inchangés) ; A la restaure ; B réessaie avec son contexte d'avant la suppression (refus
explicite 409, fichiers inchangés) ; une nouvelle session C ouverte après la restauration travaille normalement.
Commentaires (création, réponse, modification, réaction, résolution, suppression, annuler/rétablir) et registre (nom,
mainteneur, suppléant) sont testés séparément ; la preuve est l'empreinte des fichiers persistants, pas le code HTTP.
"""
import hashlib
import json
import threading

from fastapi.testclient import TestClient

from config import Settings
from trame_api import creer_app


def reglages(tmp_path):
    return Settings(data_dir=tmp_path / "data", dataloader_url="http://127.0.0.1:9/api")


def empreinte(r, pid):
    """sha256 du projet (actif ou dans la corbeille) et du magasin de commentaires."""
    lire = lambda p: hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None
    return {"projet": lire(r.projets / f"{pid}.json"), "corbeille": lire(r.data_dir / "corbeille" / f"{pid}.json"),
            "commentaires": lire(r.data_dir / "commentaires" / f"{pid}.json")}


def magasin(r, pid):
    return json.loads((r.data_dir / "commentaires" / f"{pid}.json").read_text(encoding="utf-8"))


def preparer(c):
    """Présentation avec un fil (commentaire + réponse + réaction + résolution) et un historique annulable."""
    pid = c.post("/api/projets", json={"nom": "Sessions", "auteur": "Test"}).json()["projectId"]
    assert c.put(f"/api/projets/{pid}/registre", json={"mainteneur": "M. Origine", "suppleant": "S. Origine"}).status_code == 200
    sid = c.get(f"/api/projets/{pid}").json()["slides"][0]["slideId"]
    url = f"/api/projets/{pid}/commentaires"
    s = c.get(url).json()
    s = c.put(url, json={"base": s["revision"], "action": "create", "parentId": None, "target": {"slideId": sid, "elementId": None}, "authorName": "Alice", "text": "Fil"}).json()
    fil = s["entries"][0]["id"]
    s = c.put(url, json={"base": s["revision"], "action": "create", "parentId": fil, "authorName": "Bob", "text": "Réponse"}).json()
    s = c.put(url, json={"base": s["revision"], "action": "like", "commentId": fil, "authorName": "Bob", "liked": True}).json()
    s = c.put(url, json={"base": s["revision"], "action": "resolve", "commentId": fil, "resolved": True}).json()
    return pid, sid, fil


def ecritures_commentaires(base, sid, fil):
    """Toutes les écritures de commentaires qu'une ancienne session peut tenter, avec SA révision."""
    return [
        {"base": base, "action": "create", "parentId": None, "target": {"slideId": sid, "elementId": None}, "authorName": "Ancienne", "text": "Nouveau"},
        {"base": base, "action": "create", "parentId": fil, "authorName": "Ancienne", "text": "Réponse tardive"},
        {"base": base, "action": "edit", "commentId": fil, "authorName": "Ancienne", "text": "Texte écrasé"},
        {"base": base, "action": "like", "commentId": fil, "authorName": "Ancienne", "liked": True},
        {"base": base, "action": "like", "commentId": fil, "authorName": "Bob", "liked": False},
        {"base": base, "action": "resolve", "commentId": fil, "resolved": False},
        {"base": base, "action": "delete", "commentId": fil},
        {"base": base, "action": "undo"},
        {"base": base, "action": "redo"},
    ]


def test_d1_commentaires_ancienne_session_corbeille_puis_restauration(tmp_path):
    r = reglages(tmp_path)
    with TestClient(creer_app(r)) as c:
        pid, sid, fil = preparer(c)
        url = f"/api/projets/{pid}/commentaires"
        # 1. Deux sessions ouvertes : A et B lisent la même révision des commentaires
        session_b = c.get(url).json()
        etat0 = magasin(r, pid)
        # 2. A met la présentation à la corbeille
        assert c.delete(f"/api/projets/{pid}", params={"auteur": "A"}).status_code == 200
        # 3-4. B écrit pendant que la présentation est dans la corbeille : refus explicite, aucune écriture
        avant = empreinte(r, pid)
        for corps in ecritures_commentaires(session_b["revision"], sid, fil):
            rep = c.put(url, json=corps)
            assert rep.status_code == 404, (corps["action"], rep.status_code, rep.text)
        assert empreinte(r, pid) == avant
        # 5. A restaure
        assert c.post(f"/api/corbeille/{pid}/restaurer").status_code == 200
        restaure = magasin(r, pid)
        # commentaires, réponses, réactions, auteurs, dates et historique intégralement conservés
        assert restaure["entries"] == etat0["entries"] and restaure["_history"] == etat0["_history"]
        # 6-7. B réessaie avec son contexte d'avant la suppression : 409 explicite, aucune écriture
        avant = empreinte(r, pid)
        for corps in ecritures_commentaires(session_b["revision"], sid, fil):
            rep = c.put(url, json=corps)
            assert rep.status_code == 409, (corps["action"], rep.status_code, rep.text)
            assert "Rechargez" in rep.json()["detail"]
        assert empreinte(r, pid) == avant
        # 8-9. Nouvelle session C ouverte après la restauration : travail normal (réponse, réaction, annuler, rétablir)
        s = c.get(url).json()
        assert s["entries"] == etat0["entries"] and s["canUndo"] is True
        s = c.put(url, json={"base": s["revision"], "action": "create", "parentId": fil, "authorName": "Carole", "text": "Après restauration"})
        assert s.status_code == 200, s.text
        s = c.put(url, json={"base": s.json()["revision"], "action": "like", "commentId": fil, "authorName": "Carole", "liked": True}).json()
        assert s["entries"][0]["likes"] == ["Bob", "Carole"]
        s = c.put(url, json={"base": s["revision"], "action": "undo"}).json()
        assert "Carole" not in s["entries"][0]["likes"]
        s = c.put(url, json={"base": s["revision"], "action": "redo"}).json()
        assert s["entries"][0]["likes"] == ["Bob", "Carole"]
        # 10. Rien d'autre n'a bougé : fil d'origine intact (texte, auteur, dates, résolution)
        origine = {e["id"]: e for e in etat0["entries"]}
        for e in s["entries"]:
            if e["id"] in origine and e["id"] != fil:
                assert e == origine[e["id"]]
        f0, f1 = origine[fil], next(e for e in s["entries"] if e["id"] == fil)
        assert {k: v for k, v in f1.items() if k != "likes"} == {k: v for k, v in f0.items() if k != "likes"}


def test_d1_commentaires_sans_magasin_avant_la_corbeille(tmp_path):
    """Présentation sans aucun commentaire (pas de magasin, révision 0) : l'ancienne session ne peut pas en créer un
    après la restauration ; la nouvelle session le peut."""
    r = reglages(tmp_path)
    with TestClient(creer_app(r)) as c:
        pid = c.post("/api/projets", json={"nom": "Vide", "auteur": "Test"}).json()["projectId"]
        sid = c.get(f"/api/projets/{pid}").json()["slides"][0]["slideId"]
        url = f"/api/projets/{pid}/commentaires"
        base = c.get(url).json()["revision"]
        assert base == 0
        assert c.delete(f"/api/projets/{pid}").status_code == 200
        assert c.post(f"/api/corbeille/{pid}/restaurer").status_code == 200
        corps = {"base": base, "action": "create", "parentId": None, "target": {"slideId": sid, "elementId": None}, "authorName": "Ancienne", "text": "x"}
        avant = empreinte(r, pid)
        assert c.put(url, json=corps).status_code == 409
        assert empreinte(r, pid) == avant and c.get(url).json()["entries"] == []
        corps["base"] = c.get(url).json()["revision"]
        assert c.put(url, json=corps).status_code == 200


def test_d1_registre_ancienne_session_corbeille_puis_restauration(tmp_path):
    r = reglages(tmp_path)
    with TestClient(creer_app(r)) as c:
        pid, _, _ = preparer(c)
        # 1. Deux sessions : B a lu la présentation (révision enregistrée) avant la suppression
        session_b = {"revision": c.get(f"/api/projets/{pid}").json()["trame"]["revision"]}
        champs = [{"nom": "Renommé par l'ancienne session"}, {"mainteneur": "M. Ancien"}, {"suppleant": "S. Ancien"}]
        # 2. A met la présentation à la corbeille
        assert c.delete(f"/api/projets/{pid}").status_code == 200
        # 3-4. B modifie le registre pendant que la présentation est dans la corbeille : 404, rien écrit
        avant = empreinte(r, pid)
        for ch in champs:
            assert c.put(f"/api/projets/{pid}/registre", json={**ch, "base": session_b["revision"]}).status_code == 404
        assert empreinte(r, pid) == avant
        # 5. A restaure
        assert c.post(f"/api/corbeille/{pid}/restaurer").status_code == 200
        restaure = next(p for p in c.get("/api/projets").json() if p["projectId"] == pid)
        assert (restaure["name"], restaure["mainteneur"], restaure["suppleant"]) == ("Sessions", "M. Origine", "S. Origine")
        # 6-7. B réessaie avec sa révision d'avant la suppression : 409 explicite, aucun changement de nom ni de registre
        avant = empreinte(r, pid)
        for ch in champs:
            rep = c.put(f"/api/projets/{pid}/registre", json={**ch, "base": session_b["revision"]})
            assert rep.status_code == 409, (ch, rep.status_code, rep.text)
        assert empreinte(r, pid) == avant
        # révision invalide : refus explicite (422), rien écrit
        for mauvaise in ("3", -1, 1.5, True):
            assert c.put(f"/api/projets/{pid}/registre", json={"nom": "X", "base": mauvaise}).status_code == 422
        assert empreinte(r, pid) == avant
        # 8-9. Nouvelle session (accueil / Configuration) ouverte après la restauration : la liste donne la révision ;
        #      deux modifications successives, la révision renvoyée est suivie
        session_c = next(p for p in c.get("/api/projets").json() if p["projectId"] == pid)
        assert type(session_c.get("revision")) is int
        rep = c.put(f"/api/projets/{pid}/registre", json={"nom": "Nom nouveau", "base": session_c["revision"]})
        assert rep.status_code == 200 and rep.json()["name"] == "Nom nouveau"
        rep = c.put(f"/api/projets/{pid}/registre", json={"mainteneur": "M. Nouveau", "base": rep.json()["revision"]})
        assert rep.status_code == 200 and rep.json()["mainteneur"] == "M. Nouveau" and rep.json()["suppleant"] == "S. Origine"
        # 10. Commentaires intacts après les opérations de registre
        assert magasin(r, pid)["entries"] == c.get(f"/api/projets/{pid}/commentaires").json()["entries"]
        assert len(magasin(r, pid)["entries"]) == 2


def test_d1_registre_et_corbeille_simultanes(tmp_path):
    """Requêtes simultanées : une modification du registre avec la révision d'avant et la mise à la corbeille ; quel
    que soit l'ordre, jamais de renommage d'une présentation passée par la corbeille."""
    r = reglages(tmp_path)
    with TestClient(creer_app(r)) as c:
        for _ in range(5):
            pid = c.post("/api/projets", json={"nom": "Course", "auteur": "Test"}).json()["projectId"]
            base = c.get(f"/api/projets/{pid}").json()["trame"]["revision"]
            res = {}
            fils = [threading.Thread(target=lambda: res.__setitem__("del", c.delete(f"/api/projets/{pid}").status_code)),
                    threading.Thread(target=lambda: res.__setitem__("reg", c.put(f"/api/projets/{pid}/registre", json={"nom": "Course renommée", "base": base}).status_code))]
            [f.start() for f in fils]
            [f.join() for f in fils]
            assert res["del"] == 200
            assert c.post(f"/api/corbeille/{pid}/restaurer").status_code == 200
            nom = c.get(f"/api/projets/{pid}").json()["name"]
            # le renommage n'a réussi que s'il est passé AVANT la corbeille (200) ; sinon refus (404 ou 409) et nom intact
            assert (res["reg"], nom) in ((200, "Course renommée"), (404, "Course"), (409, "Course")), (res, nom)
            # l'ancienne révision ne passe plus jamais après la restauration
            assert c.put(f"/api/projets/{pid}/registre", json={"nom": "Tardif", "base": base}).status_code == 409
            assert c.get(f"/api/projets/{pid}").json()["name"] == nom
