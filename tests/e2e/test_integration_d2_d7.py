"""Intégration Agent 1 + Agent 2 — points D2 et D7 de l'audit d'intégration (AUDIT_INTEGRATION_AGENTS_1_2.md).

D2 : avec le focus dans le panneau (ligne du catalogue, poignée de redimensionnement), Ctrl+V / Ctrl+C / Ctrl+X ne
     doivent jamais agir sur la slide ni interrompre le choix d'une donnée.
D7 : une série financière reliée (seriesId renseigné) reste protégée dans la feuille de données : saisie directe,
     Suppr, collage d'un bloc Excel, enregistrement, annulation ; y compris quand la liaison vient du catalogue.

Test d'INTÉGRATION : il n'a de sens qu'avec le panneau de choix de l'Agent 2 (trame-atelier.js) et s'ignore sinon.
Le DataLoader réel est remplacé par un petit serveur local de séries FICTIVES (« ZZ… XX », univers « fixture_* ») ;
Trame tourne sur un dossier de données temporaire.
"""
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest

RACINE = Path(__file__).resolve().parents[2]
if 'atelier-choix' not in (RACINE / 'static' / 'js' / 'atelier' / 'trame-atelier.js').read_text(encoding='utf-8'):
    pytest.skip("Panneau de choix des données (Agent 2) absent : test d'intégration seulement", allow_module_level=True)
sync_api = pytest.importorskip('playwright.sync_api')
import uvicorn  # noqa: E402

from config import Settings  # noqa: E402
from trame import donnees  # noqa: E402
from trame_api import creer_app  # noqa: E402

UNIVERS = [{"universe": "fixture_actions", "label": "Actions fictives", "in_store": True, "data_age_bd": 1,
            "last_run": {"status": "ok", "finished_at": "2026-01-15T08:00:00+00:00"}}]
MEMBRES = {"fixture_actions": [
    {"ticker": "ZZAP XX", "name": "Société Alpha Fictive", "description": "Action fictive", "status": "active", "first_valid": "2020-01-01", "last_valid": "2026-01-14"},
    {"ticker": "ZZAQ XX", "name": "Aquila Fictive", "description": "Action fictive", "status": "active", "first_valid": "2020-01-01", "last_valid": "2026-01-14"}]}
QUALITE = {"fixture_actions": [{"field": "PX_LAST", "first_date": "2020-01-01", "last_date": "2026-01-14", "frequency": "quotidienne",
                                "update_frequency": "quotidienne", "missing_active": []}]}
RELIEE = "fixture_actions|ZZAP XX|PX_LAST"


class _FauxDataLoader(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        url = urlparse(self.path)
        m = url.path.removeprefix("/api").strip("/").split("/")
        if m == ["universes"]:
            corps = UNIVERS
        elif len(m) == 3 and m[2] in ("members", "quality"):
            corps = (MEMBRES if m[2] == "members" else QUALITE)[m[1]]
        elif len(m) == 3 and m[2] == "series":   # rampe fictive : 12 fins de mois
            t = parse_qs(url.query)["tickers"][0]
            corps = {"dates": [f"2025-{k:02d}-28" for k in range(1, 13)], "tickers": [t], t: [float(k) for k in range(1, 13)]}
        else:
            self.send_response(404)
            self.end_headers()
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(json.dumps(corps).encode())


def _port_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def trame(tmp_path_factory):
    faux = ThreadingHTTPServer(("127.0.0.1", 0), _FauxDataLoader)
    faux.request_queue_size = 128
    threading.Thread(target=faux.serve_forever, daemon=True).start()
    donnees.vider_cache()
    port = _port_libre()
    serveur = uvicorn.Server(uvicorn.Config(creer_app(Settings(data_dir=tmp_path_factory.mktemp("trame"),
                                                               dataloader_url=f"http://127.0.0.1:{faux.server_address[1]}/api")),
                                            host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=serveur.run, daemon=True).start()
    for _ in range(200):
        if serveur.started:
            break
        time.sleep(0.05)
    yield f"http://127.0.0.1:{port}"
    serveur.should_exit = True
    faux.shutdown()
    donnees.vider_cache()


# Projet : graphique G1 (1 série reliée à ZZAP XX), graphique G2 (s1 libre, s2 reliée à ZZAP XX),
# graphique G3 (1 série libre, sera reliée par le catalogue), zone de texte T.
CREER_PROJET = """async (reliee) => {
  const U = DeckMaker.utils;
  const cree = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'Intégration D2 D7 (fictif)', auteur: 'Test'})})).json();
  const p = await (await fetch('api/projets/' + cree.projectId)).json();
  const g1 = U.createElement('chart');
  g1.layout = {x: 0.03, y: 0.05, width: 0.3, height: 0.4, rotation: 0};
  Object.assign(g1.bindings[0], {label: 'Série reliée', seriesId: reliee, universeId: 'fixture_actions'});
  const g2 = U.createElement('chart');
  g2.layout = {x: 0.35, y: 0.05, width: 0.3, height: 0.4, rotation: 0};
  const b2 = {bindingId: U.createId('binding'), role: 'series', label: 'Série 2 reliée', seriesId: reliee, universeId: 'fixture_actions'};
  g2.bindings.push(b2);
  g2.content.series.push({seriesKey: 's2', label: 'Série 2 reliée', bindingId: b2.bindingId,
    cachedPoints: g2.content.series[0].cachedPoints.map(pt => ({x: pt.x, y: pt.y * 10}))});
  g2.style.seriesStyles.s2 = {color: '#0F2340', lineWidthPt: 2, showMarkers: false};
  const g3 = U.createElement('chart');
  g3.layout = {x: 0.67, y: 0.05, width: 0.3, height: 0.4, rotation: 0};
  const t = U.createElement('text');
  t.layout = {x: 0.1, y: 0.6, width: 0.4, height: 0.1, rotation: 0};
  p.slides[0].elements.push(g1, g2, g3, t);
  const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
  return {projet: p.projectId, g1: g1.elementId, g2: g2.elementId, g3: g3.elementId, texte: t.elementId};
}"""


def _executer(trame, scenario):
    """Exécute scenario(page, ids) dans un fil dédié, avec son propre Playwright : une autre suite (tests/atelier)
    peut garder le sien ouvert pendant toute la session, et Playwright interdit deux instances dans un même fil."""
    resultat = {}

    def corps():
        try:
            with sync_api.sync_playwright() as pw:
                try:
                    nav = pw.chromium.launch(channel="msedge")
                except Exception as exc:
                    resultat["ignorer"] = f"Edge indisponible pour Playwright : {exc}"
                    return
                try:
                    ctx = nav.new_context(viewport={"width": 1600, "height": 900})
                    ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
                    ctx.grant_permissions(["clipboard-read", "clipboard-write"], origin=trame)
                    page = ctx.new_page()
                    erreurs = []
                    page.on("pageerror", lambda e: erreurs.append(str(e)))
                    page.goto(f"{trame}/donnees")
                    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
                    ids = page.evaluate(CREER_PROJET, RELIEE)
                    page.goto(f"{trame}/projets/{ids['projet']}")
                    page.wait_for_selector(f"[data-dm-element-id='{ids['g1']}']")
                    scenario(page, ids)
                    assert not erreurs, f"Erreurs JavaScript : {erreurs}"
                finally:
                    nav.close()
        except BaseException as exc:   # remonté dans le fil du test
            resultat["erreur"] = exc

    fil = threading.Thread(target=corps)
    fil.start()
    fil.join()
    if "ignorer" in resultat:
        pytest.skip(resultat["ignorer"])
    if "erreur" in resultat:
        raise resultat["erreur"]


def nb_elements(page):
    return page.locator(".dm-workspace-slide .dm-workspace-el").count()


def en_choix(page):
    # P9-07 : le choix de la donnée d'un graphique = page Catalogue de sa sidebar Données
    return page.locator(".dm-cdp[data-step=catalog]").count() == 1


def presse_papiers(page, texte):
    page.evaluate("t => navigator.clipboard.writeText(t)", texte)


def ouvrir_choix(page, element_id):
    page.locator(f".dm-workspace-slide [data-dm-element-id='{element_id}']").click(position={"x": 6, "y": 6})
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Données", exact=True).click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")
    page.locator(".dm-cdp .dm-cdp-choice").first.click()
    page.locator(".dm-cdp [data-act=link]").click()
    page.wait_for_selector(".dm-cdp[data-step=catalog] [data-input=catalog-search]")


def lignes_du_catalogue(page):
    # les lignes de séries apparaissent après une recherche (comme dans les tests de l'Agent 2)
    recherche = page.locator(".dm-cdp [data-input=catalog-search]")
    recherche.fill("ZZ")
    recherche.press("Enter")
    page.wait_for_selector(".dm-cdp .dm-tdp-results tr[data-series]")


def projet(page, ids):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", ids["projet"])


def element(p, eid):
    return next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == eid)


def enregistrer(page):
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url) as rep:
        page.keyboard.press("Control+s")
    assert rep.value.ok


# --- D2 ------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("cible", [".dm-cdp .dm-tdp-results tr[data-series]", ".dm-cdp [data-universe]", ".atelier-poignee"])
def test_d2_ctrl_v_dans_le_panneau_ne_colle_rien_sur_la_slide(trame, cible):
    _executer(trame, lambda page, ids: _d2_ctrl_v_dans_le_panneau_ne_colle_rien_sur_la_slide(page, ids, cible))


def _d2_ctrl_v_dans_le_panneau_ne_colle_rien_sur_la_slide(page, ids, cible):
    ouvrir_choix(page, ids["g1"])
    if "data-series" in cible:
        lignes_du_catalogue(page)
    presse_papiers(page, "TEXTE PARASITE")
    n = nb_elements(page)
    page.locator(cible).first.focus()
    assert page.evaluate("s => document.activeElement === document.querySelector(s)", cible), "focus non posé sur la cible"
    page.keyboard.press("Control+v")
    page.wait_for_timeout(400)
    assert nb_elements(page) == n, "Ctrl+V a créé un élément sur la slide"
    assert en_choix(page), "le choix de la donnée a été interrompu"
    assert "TEXTE PARASITE" not in page.locator(".dm-workspace-slide").inner_text()


@pytest.mark.parametrize("touche", ["Control+x", "Control+c"])
def test_d2_ctrl_x_et_c_sur_la_poignee_ne_touchent_pas_l_element(trame, touche):
    _executer(trame, lambda page, ids: _d2_ctrl_x_et_c_sur_la_poignee_ne_touchent_pas_l_element(page, ids, touche))


def _d2_ctrl_x_et_c_sur_la_poignee_ne_touchent_pas_l_element(page, ids, touche):
    page.locator(f".dm-workspace-slide [data-dm-element-id='{ids['texte']}']").click(position={"x": 4, "y": 4})
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Données", exact=True).click()
    n = nb_elements(page)
    page.locator(".atelier-poignee").focus()
    page.keyboard.press(touche)
    page.wait_for_timeout(300)
    assert nb_elements(page) == n, touche + " sur la poignée a coupé l'élément sélectionné"
    toasts = " ".join(page.locator(".dm-workspace-toast").all_inner_texts())
    assert "copié" not in toasts and "coupé" not in toasts


def test_d2_le_champ_de_recherche_garde_son_collage(trame):
    _executer(trame, lambda page, ids: _d2_le_champ_de_recherche_garde_son_collage(page, ids))


def _d2_le_champ_de_recherche_garde_son_collage(page, ids):
    ouvrir_choix(page, ids["g1"])
    presse_papiers(page, "aquila")
    n = nb_elements(page)
    page.locator(".dm-cdp [data-input=catalog-search]").focus()
    page.keyboard.press("Control+v")
    page.wait_for_timeout(300)
    assert page.locator(".dm-cdp [data-input=catalog-search]").input_value() == "aquila"
    assert nb_elements(page) == n and en_choix(page)


def test_d2_le_collage_sur_la_slide_fonctionne_toujours(trame):
    _executer(trame, lambda page, ids: _d2_le_collage_sur_la_slide_fonctionne_toujours(page, ids))


def _d2_le_collage_sur_la_slide_fonctionne_toujours(page, ids):
    ouvrir_choix(page, ids["g1"])
    page.locator(".dm-cdp .dm-tdp-foot [data-act=prev]").click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")
    presse_papiers(page, "Texte collé sur la slide")
    n = nb_elements(page)
    page.locator(f".dm-workspace-slide [data-dm-element-id='{ids['texte']}']").focus()
    page.keyboard.press("Control+v")
    page.wait_for_timeout(400)
    assert nb_elements(page) == n + 1


# --- D7 ------------------------------------------------------------------------------------------------------------

def _feuille(page, element_id):
    page.locator(f".dm-workspace-slide [data-dm-element-id='{element_id}']").focus()
    page.keyboard.press("F2")
    page.wait_for_selector(".dm-workspace-dialog--sheet .dm-workspace-sheet__table tbody tr")


def _case(page, r, c):
    return page.locator(f".dm-workspace-sheet__table [data-r='{r}'][data-c='{c}']")


def _appliquer(page):
    page.locator(".dm-workspace-dialog--sheet button", has_text="Appliquer").click()
    page.wait_for_selector(".dm-workspace-dialog--sheet", state="detached")


def test_d7_serie_reliee_protegee_saisie_suppr_collage_sauvegarde_annulation(trame):
    _executer(trame, lambda page, ids: _d7_serie_reliee_protegee_saisie_suppr_collage_sauvegarde_annulation(page, ids))


def _d7_serie_reliee_protegee_saisie_suppr_collage_sauvegarde_annulation(page, ids):
    avant = element(projet(page, ids), ids["g2"])
    reliee0 = avant["content"]["series"][1]["cachedPoints"]
    _feuille(page, ids["g2"])
    texte0 = _case(page, 0, 1).text_content()
    statut = lambda: page.locator(".dm-workspace-sheet__status").text_content()
    _case(page, 0, 1).click()                                   # saisie directe
    page.keyboard.type("999")
    assert page.locator(".dm-workspace-sheet__input").count() == 0 and "reliée" in statut()
    page.keyboard.press("Delete")                               # Suppr
    assert _case(page, 0, 1).text_content() == texte0
    _case(page, 1, 1).dblclick()                                # double-clic
    assert page.locator(".dm-workspace-sheet__input").count() == 0
    presse_papiers(page, "1,5\t777\n2,5\t888")                   # bloc Excel sur les 2 colonnes
    _case(page, 0, 0).click()
    page.keyboard.press("Control+v")
    page.wait_for_timeout(300)
    assert "2 case(s) collée(s)" in statut() and "2 protégée(s)" in statut()
    assert _case(page, 0, 1).text_content() == texte0
    _appliquer(page)
    enregistrer(page)
    apres = element(projet(page, ids), ids["g2"])
    assert apres["content"]["series"][1] == avant["content"]["series"][1], "la série reliée a été modifiée"
    assert apres["bindings"] == avant["bindings"]
    assert [pt["y"] for pt in apres["content"]["series"][0]["cachedPoints"][:2]] == [1.5, 2.5]
    page.keyboard.press("Control+z")                            # annulation : la série libre revient, la reliée n'a pas bougé
    _feuille(page, ids["g2"])
    assert _case(page, 0, 1).text_content() == texte0
    assert _case(page, 0, 0).text_content() == str(avant["content"]["series"][0]["cachedPoints"][0]["y"]).replace(".", ",")
    page.keyboard.press("Escape")
    page.wait_for_selector(".dm-workspace-dialog--sheet", state="detached")
    enregistrer(page)
    assert element(projet(page, ids), ids["g2"])["content"]["series"][1]["cachedPoints"] == reliee0


def test_d7_serie_reliee_par_le_catalogue_devient_protegee(trame):
    _executer(trame, lambda page, ids: _d7_serie_reliee_par_le_catalogue_devient_protegee(page, ids))


def _d7_serie_reliee_par_le_catalogue_devient_protegee(page, ids):
    ouvrir_choix(page, ids["g3"])                               # G3 : série libre, reliée maintenant par le catalogue
    recherche = page.locator(".dm-cdp [data-input=catalog-search]")
    recherche.fill("aquila")
    recherche.press("Enter")
    page.locator(".dm-cdp .dm-tdp-results tr[data-series]").first.click()
    page.locator(".dm-cdp .dm-tdp-foot [data-act=next]").click()                   # page Dates (P9-07)
    page.wait_for_function("() => { const r = [...document.querySelectorAll('.dm-cdp .dm-tdp-date__res')]; return r.length && r.every(x => x.textContent && !x.textContent.startsWith('Lecture')); }")
    page.locator(".dm-cdp [data-act=apply]").click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")
    page.wait_for_function("() => [...document.querySelectorAll('.dm-cdp .dm-cdp-choice__text span')].some(t => t.textContent.startsWith('ZZAQ XX'))")
    enregistrer(page)
    lie = element(projet(page, ids), ids["g3"])
    points = lie["content"]["series"][0]["cachedPoints"]       # valeurs écrites par le remplacement (DataLoader fictif)
    assert lie["bindings"][0]["seriesId"] == "fixture_actions|ZZAQ XX|PX_LAST" and points
    _feuille(page, ids["g3"])
    assert page.locator(".dm-workspace-sheet__table td[data-c='0'].dm-workspace-sheet__bound").count() == len(points)
    _case(page, 0, 0).click()
    page.keyboard.type("5")
    assert page.locator(".dm-workspace-sheet__input").count() == 0
    presse_papiers(page, "42")
    page.keyboard.press("Control+v")
    page.wait_for_timeout(300)
    assert "1 protégée(s)" in page.locator(".dm-workspace-sheet__status").text_content()
    _appliquer(page)
    enregistrer(page)
    g3 = element(projet(page, ids), ids["g3"])
    assert g3["content"]["series"][0]["cachedPoints"] == points and g3["bindings"] == lie["bindings"]   # rien d'écrit à la main
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")                            # annule la liaison : la série redevient libre et modifiable
    _feuille(page, ids["g3"])
    assert page.locator(".dm-workspace-sheet__table .dm-workspace-sheet__bound").count() == 0
    page.keyboard.press("Escape")
