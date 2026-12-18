"""P10-02 — notification de progression et annulation des exports dans le Workspace réel (Edge, serveur TRAME isolé).

Serveur uvicorn dans le processus du test (port éphémère, dossier temporaire, données synthétiques, aucun DataLoader).
Les moteurs sont ralentis DANS LE TEST seulement pour observer la progression et annuler pendant la génération.
Chaque parcours compte les téléchargements reçus par le navigateur et contrôle le registre serveur des exports.
Captures : dossier donné par P1002_CAPTURES (facultatif).
"""
from __future__ import annotations

import io
import os
import socket
import threading
import time
from pathlib import Path

import psutil
import pytest
import uvicorn
from pptx import Presentation

from config import Settings
from conftest import NOM_IMAGE, fixture_projet, png, sans_genres
from trame import export_pdf, export_pptx, export_suivi, projets
from trame_api import creer_app

sync_api = pytest.importorskip("playwright.sync_api")
expect = sync_api.expect
CAPTURES = Path(os.environ["P1002_CAPTURES"]) if os.environ.get("P1002_CAPTURES") else None
NOTIF = ".dm-workspace-toast--export"


def _port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _attendre(cond, delai=20.0, pas=0.05):
    fin = time.monotonic() + delai
    while time.monotonic() < fin:
        v = cond()
        if v:
            return v
        time.sleep(pas)
    raise AssertionError("condition non atteinte")


@pytest.fixture(scope="module")
def serveur(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("p1002ui")
    r = Settings(data_dir=tmp, dataloader_url="http://127.0.0.1:9/api", export_pdf=True, export_pptx=True)
    (r.data_dir / "images").mkdir(parents=True, exist_ok=True)
    (r.data_dir / "images" / NOM_IMAGE).write_bytes(png("#1D4274", (80, 40)))
    port = _port()
    srv = uvicorn.Server(uvicorn.Config(creer_app(r), host="127.0.0.1", port=port, log_level="error"))
    fil = threading.Thread(target=srv.run, daemon=True)
    fil.start()
    _attendre(lambda: srv.started, 10)
    yield r, f"http://127.0.0.1:{port}"
    srv.should_exit = True
    fil.join(10)


@pytest.fixture(scope="module")
def navigateur():
    pw = sync_api.sync_playwright().start()
    try:
        nav = pw.chromium.launch(channel="msedge")
    except Exception as exc:
        pw.stop()
        pytest.skip(f"Edge indisponible : {exc}")
    yield nav
    nav.close()
    pw.stop()


@pytest.fixture(autouse=True)
def isolement():
    _attendre(lambda: export_suivi.actifs() == 0, 30)
    yield
    _attendre(lambda: export_suivi.actifs() == 0, 30)


@pytest.fixture
def lent(monkeypatch):
    vu = {"slides": 0}
    origine = export_pptx._disposition_pptx

    def disposition(prs, plan, ps):
        vu["slides"] += 1
        time.sleep(0.6)
        return origine(prs, plan, ps)
    monkeypatch.setattr(export_pptx, "_disposition_pptx", disposition)
    return vu


@pytest.fixture
def ouvrir(serveur, navigateur):
    contextes = []

    def faire():
        r, base = serveur
        p = sans_genres(fixture_projet(), "table", "chart")
        p["projectId"] = projets.nouvel_id("prj")
        p = projets.creer(r, p, "Test")
        ctx = navigateur.new_context(viewport={"width": 1600, "height": 1000}, accept_downloads=True)
        contextes.append(ctx)
        ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
        page = ctx.new_page()
        page.erreurs, page.telechargements = [], []
        page.on("pageerror", lambda e: page.erreurs.append(str(e)))
        page.on("download", lambda d: page.telechargements.append(d))
        page.goto(f"{base}/projets/{p['projectId']}")
        page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
        return page, p
    yield faire
    for c in contextes:
        c.close()


def _capture(page, nom):
    if CAPTURES:
        CAPTURES.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(CAPTURES / f"{nom}.png"))


def _exporter(page, format_):
    expect(page.locator(".dm-workspace-dialog")).to_have_count(0)
    page.locator("[data-ref=btnExport]").click()
    d = page.locator(".dm-workspace-dialog", has_text="Exporter la présentation")
    d.get_by_role("button", name="PowerPoint (.pptx)" if format_ == "pptx" else "PDF (.pdf)").click()
    if format_ == "pdf":
        m = page.locator(".dm-workspace-dialog", has_text="Slides masquées")
        m.get_by_role("button", name="Sans les slides masquées").click()


def notif(page):
    """Notification d'export la plus récente (une seule attendue : la précédente est retirée au démarrage)."""
    return page.locator(NOTIF).last


def _etat(page):
    n = page.locator(NOTIF)
    return n.last.get_attribute("data-export-state") if n.count() else None


def _texte(page):
    return notif(page).locator(".dm-workspace-export__etape").inner_text() if page.locator(NOTIF).count() else ""


def _enfants_navigateur():
    return [p for p in psutil.Process().children(recursive=True) if p.is_running()
            and any(n in (p.name() or "").lower() for n in ("msedge", "chrome", "headless"))]


# ---------------------------------------------------------------------------------------------------------------------

def test_pptx_progression_reelle_confirmation_terminee_un_seul_telechargement(ouvrir, lent):
    page, _ = ouvrir()
    debut = time.monotonic()
    _exporter(page, "pptx")
    expect(notif(page)).to_be_visible(timeout=1000)                    # apparition immédiate
    assert time.monotonic() - debut < 3
    expect(notif(page).locator(".dm-workspace-export__titre")).to_have_text("Export PowerPoint")
    textes, largeurs = [], []
    while page.locator(".dm-workspace-dialog", has_text="Contrôle avant export PowerPoint").count() == 0:
        t = _texte(page)
        if t and (not textes or textes[-1] != t):
            textes.append(t)
            largeurs.append(notif(page).locator(".dm-workspace-export__jauge").evaluate("e => e.style.width"))
            if "3 / 6" in t:
                _capture(page, "p1002-01-pptx-progression")
        time.sleep(0.05)
    ecrits = [t for t in textes if "slide(s) écrite(s)" in t]
    assert len(ecrits) >= 3, textes                                            # étapes réelles remontées par le serveur
    assert all("%" not in t for t in textes), textes                           # aucun pourcentage affiché
    assert any(w.endswith("%") and w != "0%" for w in largeurs), largeurs      # barre déterminée par les slides écrites
    assert _etat(page) == "confirmation"
    expect(notif(page).locator(".dm-workspace-export__annuler")).to_be_hidden()
    _capture(page, "p1002-02-pptx-confirmation")
    d = page.locator(".dm-workspace-dialog", has_text="Contrôle avant export PowerPoint")
    with page.expect_download() as tele:
        d.get_by_role("button", name="Télécharger le .pptx").click()
    chemin = tele.value.path()
    assert len(Presentation(io.BytesIO(Path(chemin).read_bytes())).slides) == 6
    expect(notif(page)).to_have_attribute("data-export-state", "termine", timeout=30000)
    expect(notif(page)).to_contain_text("Export terminé")
    expect(notif(page)).to_contain_text("PowerPoint exporté")
    _capture(page, "p1002-03-pptx-termine")
    notif(page).locator(".dm-workspace-export__annuler").click()            # croix après réussite : simple fermeture
    expect(notif(page)).to_have_count(0)
    time.sleep(1.0)
    assert len(page.telechargements) == 1 and not page.erreurs, (page.telechargements, page.erreurs)


def test_pptx_annulation_pendant_la_generation_puis_relance(ouvrir, lent):
    page, _ = ouvrir()
    _exporter(page, "pptx")
    _attendre(lambda: "2 / 6 slide(s)" in _texte(page) or "3 / 6 slide(s)" in _texte(page))
    notif(page).locator(".dm-workspace-export__annuler").click()
    expect(notif(page)).to_have_attribute("data-export-state", "annulation", timeout=2000)
    _capture(page, "p1002-04-pptx-annulation-en-cours")
    expect(notif(page)).to_have_attribute("data-export-state", "annule", timeout=15000)
    expect(notif(page)).to_contain_text("Export PowerPoint annulé : aucun fichier téléchargé.")
    _capture(page, "p1002-05-pptx-annule")
    assert export_suivi.actifs() == 0                                          # constaté côté serveur
    n = lent["slides"]
    assert n < 6, lent                                                         # le moteur s'est arrêté
    time.sleep(1.5)
    assert lent["slides"] == n and len(page.telechargements) == 0
    assert page.locator(".dm-workspace-dialog").count() == 0                   # aucune fenêtre de contrôle après annulation
    # relance immédiate
    _exporter(page, "pptx")
    d = page.locator(".dm-workspace-dialog", has_text="Contrôle avant export PowerPoint")
    expect(d).to_be_visible(timeout=30000)
    with page.expect_download():
        d.get_by_role("button", name="Télécharger le .pptx").click()
    expect(notif(page)).to_have_attribute("data-export-state", "termine", timeout=30000)
    time.sleep(0.5)
    assert len(page.telechargements) == 1 and not page.erreurs


class _JamaisPret:
    def get_template(self, nom):
        class G:
            def render(self, **k):
                return "<!doctype html><html><body><p>rendu sans fin (test P10-02)</p></body></html>"
        return G()


def test_pdf_annulation_pendant_le_rendu_puis_export_reussi(ouvrir, monkeypatch):
    page, p = ouvrir()
    export_pdf.oublier(p["projectId"])
    avant = {x.pid for x in _enfants_navigateur()}
    monkeypatch.setattr(export_pdf, "_gabarits", _JamaisPret())
    _exporter(page, "pdf")
    expect(notif(page)).to_be_visible(timeout=1000)
    _attendre(lambda: "génération" in _texte(page))
    _attendre(lambda: [x for x in _enfants_navigateur() if x.pid not in avant])   # navigateur d'impression lancé
    _capture(page, "p1002-06-pdf-generation")
    assert notif(page).locator(".dm-workspace-export__barre--indeterminee").count() == 1   # pas de pourcentage PDF
    notif(page).locator(".dm-workspace-export__annuler").click()
    expect(notif(page)).to_have_attribute("data-export-state", "annule", timeout=30000)
    _capture(page, "p1002-07-pdf-annule")
    _attendre(lambda: not [x for x in _enfants_navigateur() if x.pid not in avant], 15)   # navigateur d'impression fermé
    assert export_suivi.actifs() == 0 and len(page.telechargements) == 0
    monkeypatch.undo()
    _exporter(page, "pdf")
    controle = page.locator(".dm-workspace-dialog", has_text="Contrôle avant export PDF")
    _attendre(lambda: controle.count() or _etat(page) == "termine", 60)
    if controle.count():
        with page.expect_download():
            controle.get_by_role("button", name="Télécharger le PDF").click()
    expect(notif(page)).to_have_attribute("data-export-state", "termine", timeout=60000)
    expect(notif(page)).to_contain_text("PDF exporté")
    _capture(page, "p1002-08-pdf-termine")
    time.sleep(0.5)
    assert len(page.telechargements) == 1
    assert Path(page.telechargements[0].path()).read_bytes()[:5] == b"%PDF-"
    assert not page.erreurs


def test_double_clic_refuse_et_interface_utilisable_pendant_l_export(ouvrir, lent):
    page, _ = ouvrir()
    _exporter(page, "pptx")
    _attendre(lambda: "slide(s) écrite(s)" in _texte(page))
    page.locator("[data-ref=btnExport]").click()                              # deuxième clic pendant l'export
    expect(page.locator(".dm-workspace-toast--warning", has_text="déjà en cours")).to_be_visible()
    assert page.locator(".dm-workspace-dialog").count() == 0 and export_suivi.actifs() == 1
    _capture(page, "p1002-09-double-clic-refuse")
    vignette = page.locator(".dm-workspace-thumbs [data-dm-slide-id]").nth(1)
    vignette.click()                                                           # l'édition reste réactive
    expect(vignette).to_have_class(__import__("re").compile("dm-workspace-thumb--active"))
    assert _etat(page) in ("preparation", "generation", "finalisation")
    notif(page).locator(".dm-workspace-export__annuler").click()
    expect(notif(page)).to_have_attribute("data-export-state", "annule", timeout=15000)
    assert len(page.telechargements) == 0 and not page.erreurs


def test_echec_du_moteur_message_explicite_puis_relance(ouvrir, monkeypatch):
    page, _ = ouvrir()

    def panne(*a, **k):
        raise RuntimeError("panne simulée")
    monkeypatch.setattr(export_pptx, "_sections", panne)
    _exporter(page, "pptx")
    expect(notif(page)).to_have_attribute("data-export-state", "echec", timeout=30000)
    expect(notif(page)).to_contain_text("Échec de l'export PowerPoint")
    expect(notif(page)).to_contain_text("Aucun fichier téléchargé.")
    _capture(page, "p1002-10-pptx-echec")
    assert len(page.telechargements) == 0
    monkeypatch.undo()
    _exporter(page, "pptx")
    d = page.locator(".dm-workspace-dialog", has_text="Contrôle avant export PowerPoint")
    expect(d).to_be_visible(timeout=30000)
    with page.expect_download():
        d.get_by_role("button", name="Télécharger le .pptx").click()
    expect(notif(page)).to_have_attribute("data-export-state", "termine", timeout=30000)
    assert len(page.telechargements) == 1


def test_refus_dans_la_fenetre_de_controle(ouvrir):
    page, _ = ouvrir()
    _exporter(page, "pptx")
    d = page.locator(".dm-workspace-dialog", has_text="Contrôle avant export PowerPoint")
    expect(d).to_be_visible(timeout=30000)
    d.get_by_role("button", name="Annuler").click()
    expect(notif(page)).to_have_attribute("data-export-state", "annule")
    expect(notif(page)).to_contain_text("Export PowerPoint annulé : aucun fichier téléchargé.")
    time.sleep(0.5)
    assert len(page.telechargements) == 0 and export_suivi.actifs() == 0


def test_f5_pendant_l_export_arrete_le_traitement_serveur(ouvrir, lent):
    page, _ = ouvrir()
    _exporter(page, "pptx")
    _attendre(lambda: "1 / 6 slide(s)" in _texte(page) or "2 / 6 slide(s)" in _texte(page))
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    _attendre(lambda: export_suivi.actifs() == 0, 10)                         # déconnexion détectée : arrêt réel
    assert lent["slides"] < 6, lent
    assert notif(page).count() == 0 and len(page.telechargements) == 0


def test_accueil_pdf_etapes_annulation_bouton_et_echap_puis_succes(serveur, navigateur, monkeypatch):
    """Point d'entrée de l'Accueil (même moteur, mêmes routes) : étape réelle, annulation effective, puis export réussi."""
    r, base = serveur
    p = sans_genres(fixture_projet(), "table", "chart")
    p["projectId"] = projets.nouvel_id("prj")
    p = projets.creer(r, p, "Test")
    export_pdf.oublier(p["projectId"])
    ctx = navigateur.new_context(viewport={"width": 1600, "height": 1000}, accept_downloads=True)
    try:
        ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
        page = ctx.new_page()
        erreurs, telechargements = [], []
        page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.on("download", lambda d: telechargements.append(d))
        page.goto(f"{base}/")
        ligne = page.locator(f"#recentes [data-id='{p['projectId']}']")
        ligne.wait_for()
        fenetre = page.locator("#modale-export")
        avant = {x.pid for x in _enfants_navigateur()}
        monkeypatch.setattr(export_pdf, "_gabarits", _JamaisPret())

        def lancer():
            ligne.get_by_text("Exporter", exact=True).click()
            expect(fenetre).to_be_visible()
            fenetre.locator("[data-export-pdf]").click()
            fenetre.locator("[data-export-masquees='exclure']").click()
            expect(fenetre.locator("#export-suivi")).to_be_visible(timeout=1000)
            expect(fenetre.locator("#export-etat")).to_contain_text("Génération du PDF", timeout=20000)
            _attendre(lambda: [x for x in _enfants_navigateur() if x.pid not in avant])

        for maniere in ("bouton", "echap"):
            lancer()
            assert fenetre.locator("#export-progression").get_attribute("value") is None   # activité, aucun pourcentage
            if maniere == "bouton":
                _capture(page, "p1002-11-accueil-pdf-generation")
                fenetre.locator("[data-annuler-export]").click()
            else:
                page.keyboard.press("Escape")
            expect(fenetre).to_be_hidden(timeout=30000)
            expect(page.locator("#toast")).to_contain_text("Export PDF annulé : aucun fichier téléchargé.")
            assert export_suivi.actifs() == 0
            _attendre(lambda: not [x for x in _enfants_navigateur() if x.pid not in avant], 15)
            if maniere == "bouton":
                _capture(page, "p1002-12-accueil-pdf-annule")
        monkeypatch.undo()
        ligne.get_by_text("Exporter", exact=True).click()
        fenetre.locator("[data-export-pdf]").click()
        with page.expect_download(timeout=120000):
            fenetre.locator("[data-export-masquees='exclure']").click()
        expect(fenetre).to_be_hidden()
        expect(page.locator("#toast")).to_contain_text("Export terminé — PDF exporté")
        time.sleep(0.5)
        assert len(telechargements) == 1 and Path(telechargements[0].path()).read_bytes()[:5] == b"%PDF-"
        assert not erreurs, erreurs
    finally:
        ctx.close()


# --- Correctif du contre-audit V106 : confirmation d'arrêt bornée même sans réseau ---------------------------------

def _couper_suivi(page, post_suspendu):
    """Requêtes de suivi coupées : GET alternativement en erreur réseau / 500 et sans réponse ; POST d'annulation
    suspendu (sans réponse) ou transmis au serveur."""
    vus, suspendues = {"get": 0, "post": 0}, []

    def coupure(route):
        if route.request.method == "POST":
            vus["post"] += 1
            if post_suspendu:
                suspendues.append(route)
            else:
                route.continue_()
            return
        vus["get"] += 1
        if vus["get"] % 2:
            route.abort("failed") if post_suspendu else route.fulfill(status=500, body="")
        else:
            suspendues.append(route)          # requête qui ne répond jamais
    page.route("**/exports/**", coupure)
    return coupure, vus, suspendues


def _liberer(page, coupure, suspendues):
    page.unroute("**/exports/**", coupure)
    for rt in suspendues:
        try:
            rt.abort()
        except Exception:
            pass


def test_annulation_serveur_injoignable_echec_explicite_dans_le_delai(ouvrir, lent):
    """Workspace : erreurs réseau continues et requêtes sans réponse pendant l'annulation → échec explicite au bout de
    30 s (jamais « annulé » sans preuve, aucune boucle infinie, aucun téléchargement), puis export possible."""
    page, _ = ouvrir()
    _exporter(page, "pptx")
    _attendre(lambda: "slide(s) écrite(s)" in _texte(page))
    coupure, vus, suspendues = _couper_suivi(page, post_suspendu=True)
    debut = time.monotonic()
    notif(page).locator(".dm-workspace-export__annuler").click()
    etats = []
    while _etat(page) != "echec" and time.monotonic() - debut < 45:
        e = _etat(page)
        if not etats or etats[-1] != e:
            etats.append(e)
        time.sleep(0.2)
    duree = time.monotonic() - debut
    print(f"P10-02 mesure : arrêt non confirmé signalé en {duree:.1f} s ({vus})")
    assert _etat(page) == "echec", etats
    assert "annule" not in etats, etats                                       # jamais de fausse annulation
    assert 29 <= duree <= 35, duree                                            # échéance de 30 s effective
    assert vus["post"] == 1 and vus["get"] >= 3, vus                           # erreurs réseau ET requêtes suspendues
    expect(notif(page)).to_contain_text("le serveur n'a pas confirmé l'arrêt")
    expect(notif(page)).to_contain_text("Aucun fichier ne sera téléchargé.")
    _capture(page, "p1002-13-annulation-non-confirmee")
    n = vus["get"]
    time.sleep(2.0)
    assert vus["get"] == n and _etat(page) == "echec"                         # plus aucune vérification : boucle finie
    assert len(page.telechargements) == 0 and not page.erreurs, page.erreurs
    _liberer(page, coupure, suspendues)
    _attendre(lambda: export_suivi.actifs() == 0, 30)                          # requête interrompue : arrêt serveur
    _exporter(page, "pptx")                                                    # l'interface reste utilisable
    d = page.locator(".dm-workspace-dialog", has_text="Contrôle avant export PowerPoint")
    expect(d).to_be_visible(timeout=30000)
    with page.expect_download():
        d.get_by_role("button", name="Télécharger le .pptx").click()
    expect(notif(page)).to_have_attribute("data-export-state", "termine", timeout=30000)
    assert len(page.telechargements) == 1 and not page.erreurs


def test_accueil_annulation_reponses_en_erreur_jamais_annoncee_comme_annulee(serveur, navigateur, monkeypatch):
    """Accueil : état d'export en erreur (500) ou sans réponse pendant l'annulation → jamais « annulé », échec
    explicite au bout de 30 s, fenêtre utilisable ; le serveur, lui, a réellement arrêté le rendu."""
    r, base = serveur
    p = sans_genres(fixture_projet(), "table", "chart")
    p["projectId"] = projets.nouvel_id("prj")
    p = projets.creer(r, p, "Test")
    export_pdf.oublier(p["projectId"])
    ctx = navigateur.new_context(viewport={"width": 1600, "height": 1000}, accept_downloads=True)
    try:
        ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
        page = ctx.new_page()
        erreurs, telechargements = [], []
        page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.on("download", lambda d: telechargements.append(d))
        page.goto(f"{base}/")
        ligne = page.locator(f"#recentes [data-id='{p['projectId']}']")
        ligne.wait_for()
        fenetre = page.locator("#modale-export")
        avant = {x.pid for x in _enfants_navigateur()}
        monkeypatch.setattr(export_pdf, "_gabarits", _JamaisPret())
        ligne.get_by_text("Exporter", exact=True).click()
        fenetre.locator("[data-export-pdf]").click()
        fenetre.locator("[data-export-masquees='exclure']").click()
        expect(fenetre.locator("#export-etat")).to_contain_text("Génération du PDF", timeout=20000)
        _attendre(lambda: [x for x in _enfants_navigateur() if x.pid not in avant])
        coupure, vus, suspendues = _couper_suivi(page, post_suspendu=False)
        debut = time.monotonic()
        fenetre.locator("[data-annuler-export]").click()
        textes = []
        while "pas confirmé" not in (page.locator("#toast").text_content() or "") and time.monotonic() - debut < 45:
            t = page.locator("#toast").text_content() or ""
            if t and (not textes or textes[-1] != t):
                textes.append(t)
            time.sleep(0.2)
        duree = time.monotonic() - debut
        print(f"P10-02 mesure : Accueil, arrêt non confirmé signalé en {duree:.1f} s ({vus})")
        assert "pas confirmé" in page.locator("#toast").text_content(), textes
        assert not any("annulé" in t for t in textes), textes                 # jamais de fausse annulation
        assert 29 <= duree <= 35, duree
        assert vus["post"] == 1 and vus["get"] >= 3, vus
        expect(page.locator("#toast")).to_contain_text("Aucun fichier ne sera téléchargé.")
        expect(fenetre.locator("#export-choix")).to_be_visible()               # fenêtre utilisable (fermer, relancer)
        assert export_suivi.actifs() == 0                                      # arrêt réel côté serveur (POST transmis)
        _attendre(lambda: not [x for x in _enfants_navigateur() if x.pid not in avant], 15)
        _liberer(page, coupure, suspendues)
        time.sleep(0.5)
        assert len(telechargements) == 0 and not erreurs, erreurs
    finally:
        ctx.close()
