"""P10-02 — suivi et annulation RÉELLE des exports PDF / PowerPoint, côté serveur.

Serveur FastAPI réel (uvicorn, port éphémère), dossier temporaire, données synthétiques, aucun DataLoader joignable.
Les moteurs sont ralentis DANS LE TEST seulement (pause par slide, page d'impression jamais prête) pour disposer d'une
fenêtre d'annulation mesurable ; la preuve d'arrêt porte sur le moteur lui-même : slides écrites < total, registre
des exports vide, navigateur d'impression fermé (processus enfants), aucun fichier renvoyé.
"""
from __future__ import annotations

import copy
import io
import socket
import threading
import time
import zipfile

import httpx
import psutil
import pytest
import uvicorn
from pptx import Presentation

from config import Settings
from conftest import NOM_IMAGE, fixture_projet, png
from trame import export_pdf, export_pptx, export_service, export_suivi, projets
from trame_api import creer_app

ID = "0123456789abcdef0123456789abcdef"


def _port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def serveur(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("p1002")
    r = Settings(data_dir=tmp, dataloader_url="http://127.0.0.1:9/api", export_pdf=True, export_pptx=True)
    (r.data_dir / "images").mkdir(parents=True, exist_ok=True)
    (r.data_dir / "images" / NOM_IMAGE).write_bytes(png("#1D4274", (80, 40)))
    port = _port()
    srv = uvicorn.Server(uvicorn.Config(creer_app(r), host="127.0.0.1", port=port, log_level="error"))
    fil = threading.Thread(target=srv.run, daemon=True)
    fil.start()
    for _ in range(200):
        if srv.started:
            break
        time.sleep(0.05)
    yield r, f"http://127.0.0.1:{port}"
    srv.should_exit = True
    fil.join(10)


@pytest.fixture(autouse=True)
def isolement():
    """Aucun export d'un test précédent ne doit encore tourner (sinon ses slides fausseraient les compteurs)."""
    _attendre(lambda: export_suivi.actifs() == 0, delai=30)
    yield
    _attendre(lambda: export_suivi.actifs() == 0, delai=30)


def _neuf(r, p, nom):
    p["projectId"] = projets.nouvel_id("prj")   # la fixture porte un identifiant fixe : une présentation distincte par test
    return projets.lire(r, projets.creer(r, p, nom)["projectId"])


@pytest.fixture
def projet(serveur):
    r, _ = serveur
    return _neuf(r, fixture_projet(), "P10-02")


@pytest.fixture
def lent(monkeypatch):
    """PowerPoint ralenti : 0,4 s par slide (compteur des slides réellement commencées)."""
    vu = {"slides": 0}
    origine = export_pptx._disposition_pptx

    def disposition(prs, plan, ps):
        vu["slides"] += 1
        time.sleep(0.4)
        return origine(prs, plan, ps)
    monkeypatch.setattr(export_pptx, "_disposition_pptx", disposition)
    return vu


def _id(n: int) -> str:
    return f"{n:032x}"


def _attendre(cond, delai=20.0, pas=0.05):
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        v = cond()
        if v:
            return v
        time.sleep(pas)
    raise AssertionError("condition non atteinte")


def _lancer(base, chemin, corps, resultat, timeout=60.0):
    def run():
        try:
            resultat["rep"] = httpx.post(base + chemin, json=corps, timeout=timeout)
        except Exception as exc:   # déconnexion volontaire du client
            resultat["exc"] = exc
    t = threading.Thread(target=run, daemon=True)
    t.start()
    return t


def _etat(base, pid, eid):
    rep = httpx.get(f"{base}/api/projets/{pid}/exports/{eid}", timeout=5)
    return rep.json() if rep.status_code == 200 else None


def _corps(projet, eid=None, **extra):
    c = {"revision": projet["trame"]["revision"], **extra}
    if eid is not None:
        c["exportId"] = eid
    return c


def _enfants_navigateur():
    return [p for p in psutil.Process().children(recursive=True) if p.is_running() and p.status() != psutil.STATUS_ZOMBIE
            and any(n in (p.name() or "").lower() for n in ("msedge", "chrome", "headless", "node"))]


# ---------------------------------------------------------------------------------------------------------------------

def test_sans_identifiant_comportement_historique_et_identifiant_invalide(serveur, projet):
    _, base = serveur
    pid = projet["projectId"]
    rep = httpx.post(f"{base}/api/projets/{pid}/export.pptx", json=_corps(projet), timeout=60)
    assert rep.status_code == 200 and rep.content[:2] == b"PK"
    Presentation(io.BytesIO(rep.content))
    for mauvais in ("ABC", "0123456789ABCDEF0123456789ABCDEF", "../" + "0" * 29, 12):
        rep = httpx.post(f"{base}/api/projets/{pid}/export.pptx", json=_corps(projet, mauvais), timeout=30)
        assert rep.status_code == 422, (mauvais, rep.text)
    assert httpx.get(f"{base}/api/projets/{pid}/exports/zz", timeout=5).status_code == 404
    assert httpx.post(f"{base}/api/projets/{pid}/exports/zz/annuler", timeout=5).status_code == 404
    assert export_suivi.actifs() == 0


def test_pptx_progression_reelle_par_slide_puis_succes(serveur, projet, lent):
    _, base = serveur
    pid, eid, res = projet["projectId"], _id(1), {}
    t = _lancer(base, f"/api/projets/{pid}/export.pptx", _corps(projet, eid), res)
    vus = []
    while t.is_alive():
        e = _etat(base, pid, eid)
        if e:
            vus.append((e["etape"], e["fait"], e["total"]))
        time.sleep(0.1)
    t.join()
    assert res["rep"].status_code == 200 and res["rep"].content[:2] == b"PK"
    gen = [v for v in vus if v[0] == "generation"]
    assert gen and all(v[2] == 6 for v in gen), vus                       # total = slides du plan
    faits = [v[1] for v in gen]
    assert faits == sorted(faits) and faits[-1] > faits[0], vus          # progression croissante, mesurée
    assert _etat(base, pid, eid) is None and export_suivi.actifs() == 0  # retiré après la fin réelle
    assert lent["slides"] == 6


def test_pptx_annulation_pendant_la_generation_arrete_le_moteur(serveur, projet, lent, monkeypatch):
    _, base = serveur
    a_la_3e, annule, ralenti = threading.Event(), threading.Event(), export_pptx._disposition_pptx

    def tenu(*a):   # la 3e slide attend que l'annulation soit enregistrée : génération réellement en cours (déterministe)
        r = ralenti(*a)
        if lent["slides"] == 3:
            a_la_3e.set()
            annule.wait(20)
        return r
    monkeypatch.setattr(export_pptx, "_disposition_pptx", tenu)
    pid, eid, res = projet["projectId"], _id(2), {}
    t = _lancer(base, f"/api/projets/{pid}/export.pptx", _corps(projet, eid), res)
    assert a_la_3e.wait(30)
    assert _etat(base, pid, eid)["etape"] == "generation"
    rep = httpx.post(f"{base}/api/projets/{pid}/exports/{eid}/annuler", timeout=5)
    assert rep.json() == {"exportId": eid, "etat": "arret-demande"}
    annule.set()
    t.join(30)
    assert res["rep"].status_code == 409 and res["rep"].headers.get("X-Trame-Export") == "annule", res["rep"].text
    assert res["rep"].content[:2] != b"PK"                                # aucun fichier
    assert lent["slides"] == 3, lent                                      # arrêt avant la 4e slide sur 6
    n = lent["slides"]
    time.sleep(1.0)
    assert lent["slides"] == n                                            # plus rien ne tourne en arrière-plan
    assert _etat(base, pid, eid) is None and export_suivi.actifs() == 0
    # relance immédiate, nouvel identifiant : export complet et valide
    res2 = {}
    _lancer(base, f"/api/projets/{pid}/export.pptx", _corps(projet, _id(3)), res2).join(60)
    assert res2["rep"].status_code == 200
    assert len(Presentation(io.BytesIO(res2["rep"].content)).slides) == 6


def test_pptx_annulation_pendant_la_preparation(serveur, projet, lent, monkeypatch):
    _, base = serveur
    origine, entre, relache = export_service.P.planifier, threading.Event(), threading.Event()

    def planifier(*a, **k):   # préparation tenue ouverte jusqu'à ce que l'annulation soit enregistrée (test déterministe)
        entre.set()
        relache.wait(10)
        return origine(*a, **k)
    monkeypatch.setattr(export_service.P, "planifier", planifier)
    pid, eid, res = projet["projectId"], _id(4), {}
    t = _lancer(base, f"/api/projets/{pid}/export/rapport", _corps(projet, eid), res)
    assert entre.wait(20)
    assert (_etat(base, pid, eid) or {}).get("etape") == "preparation"
    assert httpx.post(f"{base}/api/projets/{pid}/exports/{eid}/annuler", timeout=5).json()["etat"] == "arret-demande"
    assert _etat(base, pid, eid)["annulation"] is True
    relache.set()
    t.join(30)
    assert res["rep"].status_code == 409 and res["rep"].headers.get("X-Trame-Export") == "annule"
    assert lent["slides"] == 0                                            # aucune slide écrite
    assert export_suivi.actifs() == 0


def test_pptx_annulation_en_finalisation_avant_ecriture_du_fichier(serveur, projet, monkeypatch):
    """Annulation arrivée pendant la dernière étape avant l'enregistrement (commentaires) : attrapée au point de
    contrôle « finalisation », prs.save n'est pas appelé."""
    _, base = serveur
    from trame import commentaires_pptx
    origine, sauve, entre, relache = commentaires_pptx.ecrire, {"n": 0}, threading.Event(), threading.Event()

    def ecrire(*a, **k):
        entre.set()
        relache.wait(20)
        return origine(*a, **k)
    monkeypatch.setattr(commentaires_pptx, "ecrire", ecrire)
    from pptx.presentation import Presentation as Prs
    orig_save = Prs.save

    def compter(self, f):
        sauve["n"] += 1
        return orig_save(self, f)
    monkeypatch.setattr(Prs, "save", compter)
    pid, eid, res = projet["projectId"], _id(5), {}
    t = _lancer(base, f"/api/projets/{pid}/export.pptx", _corps(projet, eid), res)
    assert entre.wait(30)                                                 # toutes les slides écrites, dernière étape en cours
    assert httpx.post(f"{base}/api/projets/{pid}/exports/{eid}/annuler", timeout=5).json()["etat"] == "arret-demande"
    relache.set()
    t.join(30)
    assert res["rep"].status_code == 409 and res["rep"].headers.get("X-Trame-Export") == "annule"
    assert sauve["n"] == 0 and export_suivi.actifs() == 0


def test_annulation_avant_demarrage_tardive_et_autre_presentation(serveur, projet, lent, monkeypatch):
    r, base = serveur
    pid = projet["projectId"]
    # avant démarrage : rien à arrêter, l'identifiant reste utilisable
    assert httpx.post(f"{base}/api/projets/{pid}/exports/{_id(6)}/annuler", timeout=5).json()["etat"] == "aucun-traitement"
    rep = httpx.post(f"{base}/api/projets/{pid}/export.pptx", json=_corps(projet, _id(6)), timeout=60)
    assert rep.status_code == 200
    # tardive : l'export est fini, l'annulation ne prétend rien arrêter
    assert httpx.post(f"{base}/api/projets/{pid}/exports/{_id(6)}/annuler", timeout=5).json()["etat"] == "aucun-traitement"
    # une autre présentation ne peut ni lire ni annuler cet export
    autre = _neuf(r, fixture_projet(), "Autre")["projectId"]
    porte, ralenti = threading.Event(), export_pptx._disposition_pptx

    def tenu(*a):   # l'export reste en cours tant que les contrôles ci-dessous ne sont pas faits (test déterministe)
        porte.wait(20)
        return ralenti(*a)
    monkeypatch.setattr(export_pptx, "_disposition_pptx", tenu)
    res = {}
    t = _lancer(base, f"/api/projets/{pid}/export.pptx", _corps(projet, _id(7)), res)
    _attendre(lambda: _etat(base, pid, _id(7)))
    assert httpx.get(f"{base}/api/projets/{autre}/exports/{_id(7)}", timeout=5).status_code == 404
    assert httpx.post(f"{base}/api/projets/{autre}/exports/{_id(7)}/annuler", timeout=5).json()["etat"] == "aucun-traitement"
    # même identifiant en double pendant l'export : refusé
    double = httpx.post(f"{base}/api/projets/{pid}/export.pptx", json=_corps(projet, _id(7)), timeout=30)
    assert double.status_code == 409 and "déjà en cours" in double.text
    assert _etat(base, pid, _id(7))["annulation"] is False                  # l'export n'a pas été touché
    porte.set()
    t.join(60)
    assert res["rep"].status_code == 200 and lent["slides"] == 6 + 6
    assert export_suivi.actifs() == 0


def test_deconnexion_du_client_annule_le_traitement(serveur, projet, lent, monkeypatch):
    _, base = serveur
    ralenti = export_pptx._disposition_pptx

    def plus_lent(*a):   # 1 s par slide : 6 s au total, le client abandonne à 1 s
        time.sleep(0.6)
        return ralenti(*a)
    monkeypatch.setattr(export_pptx, "_disposition_pptx", plus_lent)
    pid, eid, res = projet["projectId"], _id(8), {}
    t = _lancer(base, f"/api/projets/{pid}/export.pptx", _corps(projet, eid), res, timeout=1.0)   # le client abandonne à 1 s
    t.join(10)
    assert isinstance(res.get("exc"), httpx.TimeoutException), res
    _attendre(lambda: export_suivi.actifs() == 0, delai=10)
    assert lent["slides"] < 6, lent                                       # F5 / coupure : arrêt réel, pas de travail orphelin


def test_echec_du_moteur_pptx_message_clair_et_registre_libere(serveur, projet, monkeypatch):
    _, base = serveur

    def panne(*a, **k):
        raise RuntimeError("panne simulée")
    monkeypatch.setattr(export_pptx, "_sections", panne)
    pid = projet["projectId"]
    rep = httpx.post(f"{base}/api/projets/{pid}/export.pptx", json=_corps(projet, _id(9)), timeout=60)
    assert rep.status_code == 500 and "journal" in rep.json()["detail"] and "panne" not in rep.text
    assert export_suivi.actifs() == 0


def test_presentation_vide_pptx_et_pdf(serveur):
    r, base = serveur
    p = fixture_projet()
    p["slides"] = p["slides"][:1]
    p["slides"][0]["elements"] = []
    p.pop("sections", None)
    q = _neuf(r, p, "Vide")
    rep = httpx.post(f"{base}/api/projets/{q['projectId']}/export.pptx", json=_corps(q, _id(10)), timeout=60)
    assert rep.status_code == 200 and len(Presentation(io.BytesIO(rep.content)).slides) == 1
    rep = httpx.post(f"{base}/api/projets/{q['projectId']}/export.pdf", json=_corps(q, _id(11), masquees="exclure"), timeout=120)
    assert rep.status_code == 200 and rep.content[:5] == b"%PDF-"
    assert export_suivi.actifs() == 0


# --- PDF : navigateur d'impression réel ---------------------------------------------------------------------------

class _JamaisPret:
    def get_template(self, nom):
        class G:
            def render(self, **k):
                return "<!doctype html><html><body><p>rendu sans fin (test P10-02)</p></body></html>"
        return G()


def test_pdf_annulation_pendant_le_rendu_ferme_le_navigateur(serveur, projet, monkeypatch):
    r, base = serveur
    export_pdf.oublier(projet["projectId"])
    monkeypatch.setattr(export_pdf, "_gabarits", _JamaisPret())
    avant = {p.pid for p in _enfants_navigateur()}
    pid, eid, res = projet["projectId"], _id(12), {}
    t = _lancer(base, f"/api/projets/{pid}/export-pdf/controle", _corps(projet, eid, masquees="exclure"), res)
    _attendre(lambda: (_etat(base, pid, eid) or {}).get("etape") == "generation")
    _attendre(lambda: [p for p in _enfants_navigateur() if p.pid not in avant])   # navigateur réellement lancé
    time.sleep(1.0)
    debut = time.monotonic()
    assert httpx.post(f"{base}/api/projets/{pid}/exports/{eid}/annuler", timeout=5).json()["etat"] == "arret-demande"
    t.join(30)
    assert res["rep"].status_code == 409 and res["rep"].headers.get("X-Trame-Export") == "annule", res["rep"].text
    duree = time.monotonic() - debut
    print(f"P10-02 mesure : annulation PDF pendant le rendu -> fin réelle du traitement en {duree:.1f} s")
    # Arrêt dû à l'annulation, pas au délai global (90 s) : le rendu s'arrête au pas de 250 ms ; restent les étapes
    # non interruptibles mesurées par la sonde (lancement du navigateur ~4 s, arrêt du pilote Playwright ~6 s).
    assert duree < 30 < r.export_pdf_delai
    _attendre(lambda: not [p for p in _enfants_navigateur() if p.pid not in avant], delai=15)   # processus fermés
    assert export_suivi.actifs() == 0
    assert export_pdf._un_a_la_fois.acquire(timeout=1)                    # place de rendu libérée
    export_pdf._un_a_la_fois.release()


def test_pdf_annulation_pendant_l_attente_d_un_autre_export(serveur, projet):
    _, base = serveur
    export_pdf.oublier(projet["projectId"])
    assert export_pdf._un_a_la_fois.acquire(timeout=5)                    # un autre rendu occupe la place
    try:
        pid, eid, res = projet["projectId"], _id(13), {}
        t = _lancer(base, f"/api/projets/{pid}/export.pdf", _corps(projet, eid, masquees="exclure"), res)
        _attendre(lambda: (_etat(base, pid, eid) or {}).get("etape") == "attente")
        httpx.post(f"{base}/api/projets/{pid}/exports/{eid}/annuler", timeout=5)
        t.join(30)
        assert res["rep"].status_code == 409 and res["rep"].headers.get("X-Trame-Export") == "annule"
        assert export_suivi.actifs() == 0
    finally:
        export_pdf._un_a_la_fois.release()


def test_pdf_annulation_tardive_purge_le_cache_puis_relance(serveur, projet):
    _, base = serveur
    pid = projet["projectId"]
    export_pdf.oublier(pid)
    rep = httpx.post(f"{base}/api/projets/{pid}/export-pdf/controle", json=_corps(projet, _id(14), masquees="exclure"), timeout=120)
    assert rep.status_code == 200 and rep.json()["exportable"]
    assert any(k[0] == pid for k in export_pdf._cache)
    assert httpx.post(f"{base}/api/projets/{pid}/exports/{_id(14)}/annuler", timeout=5).json()["etat"] == "aucun-traitement"
    assert not any(k[0] == pid for k in export_pdf._cache)               # PDF abandonné : plus conservé en mémoire
    rep = httpx.post(f"{base}/api/projets/{pid}/export.pdf", json=_corps(projet, _id(15), masquees="exclure"), timeout=120)
    assert rep.status_code == 200 and rep.content[:5] == b"%PDF-"
    assert export_suivi.actifs() == 0


# --- Correctifs du contre-audit V106 (phases finales non interruptibles, identifiant inconnu) ----------------------

def _en_cache(pid):
    return any(k[0] == pid for k in export_pdf._cache)


def test_pdf_annulation_pendant_l_impression_finale_ni_cache_ni_reussite(serveur, projet, monkeypatch):
    """Annulation arrivée PENDANT page.pdf() (non interruptible) : une fois l'impression revenue, l'état d'annulation
    est vérifié avant toute mise en cache et toute réponse de réussite."""
    from playwright.sync_api import Page
    _, base = serveur
    pid = projet["projectId"]
    export_pdf.oublier(pid)
    origine, entre, relache, imprime = Page.pdf, threading.Event(), threading.Event(), {"n": 0}

    def pdf(self, *a, **k):   # impression réellement faite, puis tenue ouverte jusqu'à l'annulation (déterministe)
        octets = origine(self, *a, **k)
        imprime["n"] += 1
        entre.set()
        relache.wait(20)
        return octets
    monkeypatch.setattr(Page, "pdf", pdf)
    avant = {p.pid for p in _enfants_navigateur()}
    eid, res = _id(17), {}
    t = _lancer(base, f"/api/projets/{pid}/export-pdf/controle", _corps(projet, eid, masquees="exclure"), res, timeout=120)
    assert entre.wait(90)
    assert (_etat(base, pid, eid) or {}).get("etape") == "finalisation"
    assert httpx.post(f"{base}/api/projets/{pid}/exports/{eid}/annuler", timeout=5).json()["etat"] == "arret-demande"
    relache.set()
    t.join(60)
    assert res["rep"].status_code == 409 and res["rep"].headers.get("X-Trame-Export") == "annule", res["rep"].text
    assert imprime["n"] == 1                                              # le PDF a bien été imprimé…
    assert not _en_cache(pid)                                             # …mais n'est ni mis en cache…
    assert "exportable" not in res["rep"].text                            # …ni annoncé comme une réussite
    _attendre(lambda: not [p for p in _enfants_navigateur() if p.pid not in avant], delai=15)
    assert export_suivi.actifs() == 0
    monkeypatch.undo()   # fonctionnement normal du cache : export suivant réussi, mis en cache
    rep = httpx.post(f"{base}/api/projets/{pid}/export-pdf/controle", json=_corps(projet, _id(18), masquees="exclure"), timeout=120)
    assert rep.status_code == 200 and rep.json()["exportable"] and _en_cache(pid)


def test_pptx_annulation_pendant_l_enregistrement_final_aucune_reussite(serveur, projet, monkeypatch):
    """Cas équivalent PowerPoint : annulation arrivée PENDANT prs.save (non interruptible) → 409, aucun fichier."""
    from pptx.presentation import Presentation as Prs
    _, base = serveur
    orig_save, entre, relache, sauve = Prs.save, threading.Event(), threading.Event(), {"n": 0}

    def save(self, f):
        orig_save(self, f)
        sauve["n"] += 1
        entre.set()
        relache.wait(20)
    monkeypatch.setattr(Prs, "save", save)
    pid, eid, res = projet["projectId"], _id(19), {}
    t = _lancer(base, f"/api/projets/{pid}/export.pptx", _corps(projet, eid), res)
    assert entre.wait(60)
    assert (_etat(base, pid, eid) or {}).get("etape") == "finalisation"
    assert httpx.post(f"{base}/api/projets/{pid}/exports/{eid}/annuler", timeout=5).json()["etat"] == "arret-demande"
    relache.set()
    t.join(30)
    assert res["rep"].status_code == 409 and res["rep"].headers.get("X-Trame-Export") == "annule", res["rep"].text
    assert res["rep"].content[:2] != b"PK" and sauve["n"] == 1            # fichier écrit en mémoire puis abandonné
    assert export_suivi.actifs() == 0


def test_annulation_identifiant_inconnu_sans_effet_sur_le_cache(serveur, projet, monkeypatch):
    """Identifiant jamais vu, d'une autre présentation ou d'un export PowerPoint : le cache PDF n'est pas touché ;
    l'annulation tardive d'un export PDF connu le purge toujours."""
    r, base = serveur
    pid = projet["projectId"]
    export_pdf.oublier(pid)
    rep = httpx.post(f"{base}/api/projets/{pid}/export-pdf/controle", json=_corps(projet, _id(20), masquees="exclure"), timeout=120)
    assert rep.status_code == 200 and rep.json()["exportable"] and _en_cache(pid)
    annuler = lambda p, e: httpx.post(f"{base}/api/projets/{p}/exports/{e}/annuler", timeout=5).json()["etat"]   # noqa: E731
    assert annuler(pid, _id(21)) == "aucun-traitement" and _en_cache(pid)                 # jamais vu
    autre = _neuf(r, fixture_projet(), "Autre")["projectId"]
    assert annuler(autre, _id(20)) == "aucun-traitement" and _en_cache(pid)               # autre présentation
    assert httpx.post(f"{base}/api/projets/{pid}/export.pptx", json=_corps(projet, _id(22)), timeout=60).status_code == 200
    assert annuler(pid, _id(22)) == "aucun-traitement" and _en_cache(pid)                 # export PowerPoint
    rendus, origine = {"n": 0}, export_pdf._generer

    def compter(*a, **k):
        rendus["n"] += 1
        return origine(*a, **k)
    monkeypatch.setattr(export_pdf, "_generer", compter)
    rep = httpx.post(f"{base}/api/projets/{pid}/export.pdf", json=_corps(projet, _id(23), masquees="exclure"), timeout=120)
    assert rep.status_code == 200 and rep.content[:5] == b"%PDF-" and rendus["n"] == 0  # cache réellement réutilisé
    assert annuler(pid, _id(20)) == "aucun-traitement" and not _en_cache(pid)             # export PDF connu : purgé
    assert export_suivi.actifs() == 0


def test_pdf_echec_du_moteur_message_clair(serveur, projet, monkeypatch):
    _, base = serveur
    export_pdf.oublier(projet["projectId"])

    def panne(*a, **k):
        raise export_pdf.ExportPdfImpossible("Génération du PDF impossible (navigateur d'impression, journal test).", 500)
    monkeypatch.setattr(export_pdf, "_imprimer", panne)
    pid = projet["projectId"]
    rep = httpx.post(f"{base}/api/projets/{pid}/export.pdf", json=_corps(projet, _id(16), masquees="exclure"), timeout=60)
    assert rep.status_code == 500 and "Génération du PDF impossible" in rep.json()["detail"]
    assert export_suivi.actifs() == 0
