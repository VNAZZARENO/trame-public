"""Phase 9 — intégration générale : cohabitation des batches sur le VRAI Workspace (serveur Trame, Edge, données synthétiques).

Scénarios : (1) duplication d'objets Excel dans un groupe, sauvegarde, Annuler / Rétablir, nouveaux statuts ;
(3) copier / dupliquer sans identifiant d'automatisation dupliqué ; (2) commentaires et automatisations sur la même slide ;
(4) corbeille puis restauration d'un projet qui porte commentaires et liaisons Excel ; (6) export PowerPoint natif avec
plusieurs objets automatisés, sans indicateur d'interface ni chemin Excel ; (7) source modifiée pendant une vérification.
Données synthétiques seulement (dossiers temporaires) : jamais le dossier data/ réel, jamais un classeur de production.
"""
import io
import json
import sys
import threading
import time
import zipfile

import pytest
import uvicorn
from playwright.sync_api import expect  # noqa: F401

sys.path.insert(0, str(__import__('pathlib').Path(__file__).resolve().parents[1]))   # tests/ : excel_synthetique
import excel_synthetique as X  # noqa: E402
import test_phase5_sidebar_donnees as t5
from conftest import ServeurLocal, navigateur  # noqa: F401
from config import Settings
from trame_api import creer_app
import trame.excel_source as ES

CREER = """async () => (await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'Intégration Phase 9 (fictif)', auteur: 'Test'})})).json()).projectId"""
LIRE = "async (pid) => (await (await fetch(TRAME_BASE_URL + '/api/projets/' + pid)).json())"
PLACER = """async (pid) => {   // positions distinctes (aucun chevauchement) : tableau à gauche, graphique à droite
  const p = await (await fetch(TRAME_BASE_URL + '/api/projets/' + pid)).json();
  const T = p.slides[0].elements.find(e => e.kind === 'table'), G = p.slides[0].elements.find(e => e.kind === 'chart');
  T.layout.x = 0.03; T.layout.y = 0.05; G.layout = {x: 0.52, y: 0.05, width: 0.44, height: 0.45, rotation: 0};
  const r = await fetch(TRAME_BASE_URL + '/api/projets/' + pid, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
}"""


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    faux = ServeurLocal(("127.0.0.1", 0), t5._FauxDataLoader)
    threading.Thread(target=faux.serve_forever, daemon=True).start()
    racine = tmp_path_factory.mktemp("excel")
    classeur = racine / "Reporting_Synthetique.xlsx"
    X.reporting(classeur, version=1)
    reglages = Settings(data_dir=tmp_path_factory.mktemp("data"), dataloader_url=f"http://127.0.0.1:{faux.server_address[1]}/api")
    reglages.excel_racines = {"Recette": str(racine)}
    reglages.export_pptx = True
    delai = {"s": 0.0}
    vrai = ES.lire

    def lent(*a, **k):
        time.sleep(delai["s"])
        return vrai(*a, **k)

    ES.lire = lent
    srv = uvicorn.Server(uvicorn.Config(creer_app(reglages), host="127.0.0.1", port=0, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    while not srv.started:
        time.sleep(0.05)
    port = srv.servers[0].sockets[0].getsockname()[1]
    yield {"base": f"http://127.0.0.1:{port}", "classeur": classeur, "delai": delai, "reglages": reglages}
    ES.lire = vrai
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


def attendre_statuts(page):
    page.wait_for_selector(".dm-xl-page")
    page.wait_for_function("() => !document.querySelector('.dm-xl-dot--pending')", timeout=25000)
    page.wait_for_timeout(250)


def importer(page, genre, nom, objet):
    page.locator("[data-act=import]").click()
    win = page.locator(".dm-xl-window")
    if genre == "chart":
        win.locator("[data-kind=chart]").click()
    win.locator("input[name=name]").fill(nom)
    champ = win.locator("input[name=file]")
    champ.fill("Recette\\Reporting_Synthetique.xlsx")
    champ.dispatch_event("change")
    page.wait_for_function("() => document.querySelectorAll('#dm-xl-sheets option').length > 0", timeout=15000)
    win.locator("input[name=sheet]").fill("Performances")
    win.locator("input[name=object]").fill(objet)
    win.locator("input[name=object]").dispatch_event("input")
    page.wait_for_timeout(250)
    win.locator("button[type=submit]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    attendre_statuts(page)


def enregistrer(page):
    page.locator("[data-ref=btnSave]").click()
    page.wait_for_timeout(1200)


def projet_excel(page, env):
    """Projet vide + un tableau et un graphique reliés à Excel, enregistrés, positionnés, page rechargée."""
    page.goto(f"{env['base']}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER)
    page.goto(f"{env['base']}/projets/{pid}")
    page.wait_for_selector(".dm-workspace-slide")
    page.locator("button.dm-xl-ribbon-btn").click()
    attendre_statuts(page)
    importer(page, "table", "Tableau performances", "Tableau_Perf")
    importer(page, "chart", "Graphique performance", "Graphique_Perf")
    page.locator(".dm-xl-close").click()
    enregistrer(page)
    page.evaluate(PLACER, pid)
    page.reload()
    page.wait_for_selector(".dm-workspace-slide")
    return pid


def liaisons(page, pid):
    p = page.evaluate(LIRE, pid)
    return p, [e for s in p["slides"] for e in s["elements"] if e.get("excelLink")]


def cliquer(page, eid, ajout=False):
    page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']").click(position={"x": 8, "y": 8}, modifiers=["Control"] if ajout else [])


def test_p9_integ_s1_s3_duplication_groupe_undo_redo_identifiants_et_statuts(page, env):
    pid = projet_excel(page, env)
    p, ex = liaisons(page, pid)
    T = next(e for e in ex if e["kind"] == "table")
    G = next(e for e in ex if e["kind"] == "chart")
    assert len(ex) == 2
    # S3 : duplication d'un objet automatisé -> nouvel identifiant d'automatisation
    cliquer(page, T["elementId"])
    page.keyboard.press("Control+d")
    page.wait_for_timeout(500)
    enregistrer(page)
    p, ex = liaisons(page, pid)
    ids = [e["excelLink"]["automationId"] for e in ex]
    assert len(ex) == 3 and len(set(ids)) == 3, ids
    assert len({e["elementId"] for e in ex}) == 3
    copie = next(e for e in ex if e["kind"] == "table" and e["elementId"] != T["elementId"])
    # S1 : le graphique et la copie dans un groupe, puis duplication du groupe
    cliquer(page, G["elementId"])
    cliquer(page, copie["elementId"], ajout=True)
    page.keyboard.press("Control+g")
    page.wait_for_timeout(500)
    page.keyboard.press("Control+d")
    page.wait_for_timeout(600)
    enregistrer(page)
    p, ex = liaisons(page, pid)
    ids = [e["excelLink"]["automationId"] for e in ex]
    assert len(ex) == 5 and len(set(ids)) == 5, ids
    groupes = {}
    for e in ex:
        if e.get("groupId"):
            groupes.setdefault(e["groupId"], []).append(e["kind"])
    assert len(groupes) == 2 and all(sorted(v) == ["chart", "table"] for v in groupes.values()), groupes
    revision = p["trame"]["revision"]
    # Annuler / Rétablir : un seul pas pour la duplication du groupe
    page.keyboard.press("Control+z")
    page.wait_for_timeout(500)
    enregistrer(page)
    _, ex = liaisons(page, pid)
    assert len(ex) == 3, len(ex)
    page.keyboard.press("Control+y")
    page.wait_for_timeout(500)
    enregistrer(page)
    p, ex = liaisons(page, pid)
    ids = [e["excelLink"]["automationId"] for e in ex]
    assert len(ex) == 5 and len(set(ids)) == 5 and p["trame"]["revision"] > revision
    # nouveaux statuts : la page Automatisation spéciale vérifie les 5 liaisons (jamais « en cours » à la fin, jamais en erreur)
    page.reload()
    page.wait_for_selector(".dm-workspace-slide")
    page.locator("button.dm-xl-ribbon-btn").click()
    attendre_statuts(page)
    assert page.locator(".dm-xl-card").count() == 5
    assert page.locator(".dm-xl-dot--error").count() == 0 and page.locator(".dm-xl-dot--pending").count() == 0


def test_p9_integ_s2_s4_commentaires_et_liaisons_corbeille_restauration(page, env):
    pid = projet_excel(page, env)
    p, ex = liaisons(page, pid)
    sid, tid = p["slides"][0]["slideId"], next(e["elementId"] for e in ex if e["kind"] == "table")
    base = env["base"]
    api = lambda m, u, **k: page.request.fetch(base + u, method=m, **k)   # noqa: E731
    rev = json.loads(api("GET", f"/api/projets/{pid}/commentaires").body())["revision"]
    for cible in ({"slideId": sid, "elementId": None}, {"slideId": sid, "elementId": tid}):
        r = api("PUT", f"/api/projets/{pid}/commentaires", data=json.dumps({"base": rev, "action": "create", "parentId": None, "target": cible, "authorName": "Test", "text": "Commentaire synthétique"}),
                headers={"Content-Type": "application/json"})
        assert r.ok, r.text()
        rev = json.loads(r.body())["revision"]
    # S2 : les automatisations restent intactes avec les commentaires (enregistrement, rechargement)
    page.reload()
    page.wait_for_selector(".dm-workspace-slide")
    enregistrer(page)
    comm = json.loads(api("GET", f"/api/projets/{pid}/commentaires").body())
    assert len(comm["entries"]) == 2
    avant, ex2 = liaisons(page, pid)
    assert [e["excelLink"]["automationId"] for e in ex2] == [e["excelLink"]["automationId"] for e in ex]
    # S4 : suppression = corbeille ; restauration = même projet, mêmes liaisons, mêmes commentaires
    r = api("DELETE", f"/api/projets/{pid}")
    assert r.ok and json.loads(r.body())["corbeille"] is True
    assert api("GET", f"/api/projets/{pid}").status == 404
    assert pid in [x["projectId"] for x in json.loads(api("GET", "/api/corbeille").body())]
    r = api("POST", f"/api/corbeille/{pid}/restaurer")
    assert r.ok, r.text()
    apres, ex3 = liaisons(page, pid)
    assert [e["excelLink"] for e in ex3] == [e["excelLink"] for e in ex2]
    assert json.loads(api("GET", f"/api/projets/{pid}/commentaires").body())["entries"] == comm["entries"]
    # le Workspace rouvert contrôle de nouveau les liaisons restaurées
    page.goto(f"{base}/projets/{pid}")
    page.wait_for_selector(".dm-workspace-slide")
    page.locator("button.dm-xl-ribbon-btn").click()
    attendre_statuts(page)
    assert page.locator(".dm-xl-card").count() == 2 and page.locator(".dm-xl-dot--error").count() == 0


def test_p9_integ_s6_export_pptx_natif_sans_indicateur_ni_chemin(page, env):
    pid = projet_excel(page, env)
    p, ex = liaisons(page, pid)
    r = page.request.fetch(f"{env['base']}/api/projets/{pid}/export.pptx", method="POST",
                           data=json.dumps({"revision": p["trame"]["revision"], "confirmations": []}), headers={"Content-Type": "application/json"})
    assert r.ok, r.text()[:300]
    z = zipfile.ZipFile(io.BytesIO(r.body()))
    xml = "".join(z.read(n).decode("utf-8", "replace") for n in z.namelist() if n.endswith(".xml") or n.endswith(".rels"))
    assert "<a:tbl>" in xml and "<c:chart" in xml                           # vrai tableau natif + vrai graphique natif
    assert not [n for n in z.namelist() if n.startswith("ppt/media/") and "png" in n.lower()]   # aucune image de remplacement
    for interdit in ("excelLink", "automationId", "Reporting_Synthetique", "Recette", "dm-xl", "dm-status", "Performances"):
        assert interdit not in xml, interdit


def test_p9_integ_s7_source_modifiee_signalee_sans_ecriture_ni_ecrasement(page, env):
    """La source change pendant que la page est ouverte : le contrôle la SIGNALE (orange), n'écrit rien dans le projet,
    et la lecture lente d'un contrôle n'écrase pas l'état enregistré (les courses de réponses tardives sont couvertes
    par tests/p9_12_d3_d4_modifier_statuts.js et p9_09_cloture_d1_d4.js)."""
    pid = projet_excel(page, env)
    avant, ex = liaisons(page, pid)
    page.locator("button.dm-xl-ribbon-btn").click()
    attendre_statuts(page)
    assert page.locator(".dm-xl-dot--warning").count() == 0 and page.locator(".dm-xl-dot--error").count() == 0
    X.reporting(env["classeur"], version=2)                               # modification hors de TRAME
    env["delai"]["s"] = 1.5
    try:
        page.locator(".dm-xl-close").click()
        page.locator("button.dm-xl-ribbon-btn").click()
        attendre_statuts(page)
    finally:
        env["delai"]["s"] = 0.0
    assert page.locator(".dm-xl-dot--warning").count() >= 1, page.locator(".dm-xl-card__status strong").all_inner_texts()
    apres, ex2 = liaisons(page, pid)
    assert apres["trame"]["revision"] == avant["trame"]["revision"]                      # aucune écriture
    assert [e["excelLink"]["lastRefresh"] for e in ex2] == [e["excelLink"]["lastRefresh"] for e in ex]
    X.reporting(env["classeur"], version=1)                               # remet la source synthétique en l'état
