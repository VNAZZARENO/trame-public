"""Panneau unique « Données » du Workspace : consultation des liaisons, puis choix d'une donnée dans
le même panneau (catalogue de la TASK 06), dans la vraie application Trame.

Le DataLoader réel est remplacé, POUR CES TESTS SEULEMENT, par un petit serveur local qui sert des
séries FICTIVES (tickers « ZZ… XX », univers « fixture_* ») ; Trame tourne sur un dossier de données
temporaire. Aucune donnée n'est présentée comme réelle.
"""
import json
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

import pytest
import uvicorn
from conftest import ServeurLocal

from config import Settings
from trame import donnees
from trame_api import creer_app

UNIVERS = [{"universe": "fixture_actions", "label": "Actions fictives", "in_store": True, "data_age_bd": 1,
            "last_run": {"status": "ok", "finished_at": "2026-01-15T08:00:00+00:00"}},
           {"universe": "fixture_taux", "label": "Taux fictifs", "in_store": True, "data_age_bd": 1,
            "last_run": {"status": "ok", "finished_at": "2026-01-15T08:00:00+00:00"}}]
MEMBRES = {
    "fixture_actions": [
        {"ticker": "ZZAP XX", "name": "Société Alpha Fictive", "description": "Action fictive", "status": "active", "first_valid": "2020-01-01", "last_valid": "2026-01-14"},
        {"ticker": "ZZAQ XX", "name": "Aquila Fictive", "description": "Action fictive", "status": "active", "first_valid": "2020-01-01", "last_valid": "2026-01-14"}],
    "fixture_taux": [
        {"ticker": "ZZTX10 XX", "name": "Taux fictif 10 ans", "description": "Taux souverain fictif", "status": "active", "first_valid": "2020-01-01", "last_valid": "2026-01-14"},
        {"ticker": "ZZTX2 XX", "name": "Taux fictif 2 ans", "description": "Taux souverain fictif", "status": "active", "first_valid": "2020-01-01", "last_valid": "2026-01-14"}]}
QUALITE = {
    "fixture_actions": [{"field": "PX_LAST", "first_date": "2020-01-01", "last_date": "2026-01-14", "frequency": "quotidienne", "update_frequency": "quotidienne", "missing_active": []}],
    "fixture_taux": [{"field": "YIELD", "first_date": "2020-01-01", "last_date": "2026-01-14", "frequency": "quotidienne", "update_frequency": "quotidienne", "missing_active": []}]}
GRAPHE = "fixture_actions|ZZAP XX|PX_LAST"
CELLULE = "fixture_taux|ZZTX10 XX|YIELD"


class _FauxDataLoader(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        url = urlparse(self.path)
        morceaux = url.path.removeprefix("/api").strip("/").split("/")
        if morceaux == ["universes"]:
            corps = UNIVERS
        elif len(morceaux) == 3 and morceaux[2] == "members":
            corps = MEMBRES[morceaux[1]]
        elif len(morceaux) == 3 and morceaux[2] == "quality":
            corps = QUALITE[morceaux[1]]
        elif len(morceaux) == 3 and morceaux[2] == "series":   # rampe fictive : 12 fins de mois
            ticker = parse_qs(url.query)["tickers"][0]
            corps = {"dates": [f"2025-{m:02d}-28" for m in range(1, 13)], "tickers": [ticker], ticker: [float(m) for m in range(1, 13)]}
        else:
            self.send_response(404)
            self.end_headers()
            return
        donnee = json.dumps(corps).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(donnee)


def _port_libre():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _lancer_trame(dossier, dataloader_url):
    donnees.vider_cache()
    port = _port_libre()
    serveur = uvicorn.Server(uvicorn.Config(creer_app(Settings(data_dir=dossier, dataloader_url=dataloader_url)),
                                            host="127.0.0.1", port=port, log_level="error"))
    threading.Thread(target=serveur.run, daemon=True).start()
    for _ in range(200):
        if serveur.started:
            return serveur, f"http://127.0.0.1:{port}"
        time.sleep(0.05)
    raise RuntimeError("Trame n'a pas démarré")


@pytest.fixture(scope="module")
def trame(tmp_path_factory):
    faux = ServeurLocal(("127.0.0.1", 0), _FauxDataLoader)
    threading.Thread(target=faux.serve_forever, daemon=True).start()
    serveur, adresse = _lancer_trame(tmp_path_factory.mktemp("trame"), f"http://127.0.0.1:{faux.server_address[1]}/api")
    yield adresse
    serveur.should_exit = True
    faux.shutdown()
    donnees.vider_cache()


# Projet de test : un graphique relié à ZZAP XX et un tableau dont une cellule est reliée à ZZTX10 XX.
CREER_PROJET = """async ([graphe, cellule]) => {
  const U = DeckMaker.utils;
  const cree = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'Test panneau données (fictif)', auteur: 'Test'})})).json();
  const p = await (await fetch('api/projets/' + cree.projectId)).json();
  const ch = U.createElement('chart');
  ch.layout = {x: 0.04, y: 0.1, width: 0.42, height: 0.5, rotation: 0};
  Object.assign(ch.bindings[0], {label: 'Série graphe', seriesId: graphe, universeId: 'fixture_actions'});
  const tb = U.createElement('table');
  tb.layout = {x: 0.54, y: 0.1, width: 0.42, height: 0.4, rotation: 0};
  tb.bindings = [{bindingId: 'binding-cellule', role: 'cell', label: 'Cellule taux', seriesId: cellule, universeId: 'fixture_taux'}];
  tb.content.rows[0].cells.c2 = {value: 1.5, bindingId: 'binding-cellule'};
  p.slides[0].elements.push(ch, tb);
  const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
  return [p.projectId, ch.elementId, tb.elementId];
}"""


@pytest.fixture
def atelier(navigateur, trame):
    """(page, ids) : Workspace ouvert sur un nouveau projet de test ; échoue sur toute erreur JS."""
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 900})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    projet, graphe, tableau = page.evaluate(CREER_PROJET, [GRAPHE, CELLULE])
    page.goto(f"{trame}/projets/{projet}")
    page.wait_for_selector(f"[data-dm-element-id='{graphe}']")
    yield page, {"projet": projet, "graphe": graphe, "tableau": tableau, "adresse": trame}
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def element(page, element_id):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{element_id}']")


def panneau_donnees(page):
    return page.locator(".dm-workspace-panel .dm-workspace-panel__body")


def bouton_ruban(page, libelle):
    # nom exact : le ruban de l'Agent 1 contient aussi « Modifier les données »
    return page.locator(".dm-workspace-ribbon").get_by_role("button", name=libelle, exact=True)


def ouvrir_donnees(page, element_id):
    # clic + ruban « Données » : le double-clic sur un tableau sert à l'édition des cellules (Agent 1, TASK 01)
    # P9-06 : un graphique ouvre la sidebar Données des graphiques (page principale « Grille »)
    element(page, element_id).click()
    bouton_ruban(page, "Données").click()
    page.wait_for_selector(".dm-workspace-panel .dm-cdp[data-step=grid], .dm-workspace-panel .dm-tdp[data-step=grid]")


def remplacer(page, rang=0):
    """P9-07 : série n° rang → « Relier / remplacer » → page Catalogue de la sidebar (même panneau)."""
    page.locator(".dm-cdp .dm-cdp-choice").nth(rang).click()
    page.locator(".dm-cdp [data-act=link]").click()
    page.wait_for_selector(".dm-cdp[data-step=catalog] [data-input=catalog-search]")


def choisir(page, recherche, series_id=None):
    """Catalogue : recherche, choix d'une série, puis page Dates."""
    champ = page.locator(".dm-cdp [data-input=catalog-search]")
    champ.fill(recherche)
    champ.press("Enter")
    ligne = page.locator(f".dm-cdp .dm-tdp-results tr[data-series='{series_id}']") if series_id else page.locator(".dm-cdp .dm-tdp-results tr[data-series]").first
    ligne.click()
    page.locator(".dm-cdp .dm-tdp-foot [data-act=next]").click()
    page.wait_for_selector(".dm-cdp[data-step=dates]")


def attendre_dates(page):
    page.wait_for_function("() => { const r = [...document.querySelectorAll('.dm-cdp .dm-tdp-date__res')]; return r.length && r.every(x => x.textContent && !x.textContent.startsWith('Lecture')); }")


def valider(page):
    """Dates : lectures terminées, remplacement confirmé si demandé, validation (une opération), retour à la grille."""
    attendre_dates(page)
    confirmer = page.locator(".dm-cdp [data-input=confirm-replace]")
    if confirmer.count():
        confirmer.check()
    page.locator(".dm-cdp [data-act=apply]").click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")


def tickers_du_panneau(page):
    """Tickers des séries reliées du graphique (cartes de la sidebar : « TICKER · champ · type · axe »)."""
    return page.evaluate("""() => [...document.querySelectorAll('.dm-cdp .dm-cdp-choice__text span')].map(n => n.textContent.split(' · ')[0])
      .filter(t => t !== 'Valeurs manuelles')""")


def en_choix(page):
    return page.locator(".dm-cdp[data-step=catalog], .dm-cdp[data-step=dates]").count() == 1


def projet_serveur(page, ids):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", ids["projet"])


def liaisons(projet, element_id):
    return [b["seriesId"] for d in projet["slides"] for e in d["elements"] if e["elementId"] == element_id for b in e["bindings"]]


# -- état 1 : consultation ---------------------------------------------------------------------

def test_consultation_graphique_puis_tableau_dans_un_seul_panneau(atelier):
    page, ids = atelier
    ouvrir_donnees(page, ids["graphe"])
    assert tickers_du_panneau(page) == ["ZZAP XX"]
    element(page, ids["tableau"]).click()                      # le panneau suit la sélection
    # Phase 5 : un tableau ouvre la sidebar V3 (grille), sa cellule reliée y porte le ticker de sa série
    page.wait_for_selector(".dm-tdp[data-step=grid] .dm-tdp-cell.is-linked")
    assert page.locator(".dm-tdp .dm-tdp-cell.is-linked .dm-tdp-cell__ticker").all_inner_texts() == ["ZZTX10 XX"]
    assert page.locator("#catalogue").count() == 0              # l'ancienne colonne a été retirée du gabarit
    assert not page.locator(".atelier-choix").is_visible()


# -- état 2 : choix des données dans le même panneau ------------------------------------------

def test_remplacer_ouvre_le_catalogue_dans_le_meme_panneau_sous_le_ruban(atelier):
    # P9-07 : la page Catalogue des graphiques est celle des tableaux, dans la même sidebar (étape 2)
    page, ids = atelier
    ouvrir_donnees(page, ids["graphe"])
    remplacer(page)
    assert en_choix(page)
    assert page.locator(".dm-cdp .dm-cdp-preview").count() == 0  # jamais la grille et le catalogue à la fois
    assert not page.locator(".dm-workspace-panel [data-panel-tab]").first.is_visible()
    assert page.locator("#catalogue").count() == 0
    assert not page.locator(".atelier-choix").is_visible()        # l'ancien catalogue ancré n'est plus utilisé
    assert page.locator(".dm-cdp .dm-tdp-step.is-on").text_content() == "2Catalogue"
    ruban = page.locator(".dm-workspace-ribbon").bounding_box()
    zone = page.locator(".dm-workspace-main").bounding_box()
    boite = page.locator(".dm-workspace-panel").bounding_box()
    assert boite["y"] >= ruban["y"] + ruban["height"] - 1       # sous l'en-tête et le ruban
    assert abs(boite["height"] - zone["height"]) <= 1           # toute la hauteur disponible
    assert boite["width"] >= 400


def test_recherche_filtres_et_regex_dans_le_panneau(atelier):
    page, ids = atelier
    ouvrir_donnees(page, ids["graphe"])
    remplacer(page)
    recherche = page.locator(".dm-cdp [data-input=catalog-search]")
    tickers = lambda: page.locator(".dm-cdp .dm-tdp-results tr[data-series] td:first-child strong").all_text_contents()
    recherche.fill("aquila")
    recherche.press("Enter")
    assert tickers() == ["ZZAQ XX"]
    recherche.fill("")
    recherche.press("Enter")
    page.locator(".dm-cdp [data-universe=fixture_taux]").click()                 # univers : même page que les tableaux
    assert page.locator(".dm-cdp [data-universe=fixture_taux]").get_attribute("aria-pressed") == "true"
    assert tickers() and all(t.startswith("ZZTX") for t in tickers())
    page.locator(".dm-cdp [data-input=catalog-regex]").check()
    recherche.fill("^ZZTX(2|10) ")
    recherche.press("Enter")
    page.wait_for_function("() => !document.querySelector('.dm-cdp [data-tdp-results]').textContent.includes('Recherche en cours')")
    assert sorted(tickers()) == ["ZZTX10 XX", "ZZTX2 XX"]
    recherche.fill("ZZ(")
    recherche.press("Enter")
    page.wait_for_selector(".dm-cdp [data-tdp-results] [role=alert]")
    assert en_choix(page)


def test_remplacement_confirme_retour_aux_donnees_annulation_et_sauvegarde(atelier):
    page, ids = atelier
    ouvrir_donnees(page, ids["graphe"])
    remplacer(page)
    choisir(page, "aquila")
    valider(page)                                               # page Dates : remplacement confirmé, une opération
    assert panneau_donnees(page).is_visible()
    assert tickers_du_panneau(page) == ["ZZAQ XX"]
    # annulation et rétablissement : un seul pas d'historique
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")
    ouvrir_donnees(page, ids["graphe"])
    assert tickers_du_panneau(page) == ["ZZAP XX"]
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+y")
    ouvrir_donnees(page, ids["graphe"])
    assert tickers_du_panneau(page) == ["ZZAQ XX"]
    # sauvegarde puis rechargement
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url) as reponse:
        page.keyboard.press("Control+s")
    assert reponse.value.ok
    assert liaisons(projet_serveur(page, ids), ids["graphe"]) == ["fixture_actions|ZZAQ XX|PX_LAST"]
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['graphe']}']")
    ouvrir_donnees(page, ids["graphe"])
    assert tickers_du_panneau(page) == ["ZZAQ XX"]


def test_remplacement_d_une_cellule_de_tableau(atelier):
    # Phase 5 : remplacement par la sidebar V3, confirmation explicite obligatoire
    from test_task07_avance import relier_cellule
    page, ids = atelier
    td = element(page, ids["tableau"]).locator("td[data-dm-row='r1'][data-dm-col='c2']")
    relier_cellule(page, ids["tableau"], td, "ZZTX2 XX", confirmer=True)
    page.wait_for_function("() => [...document.querySelectorAll('.dm-tdp-cell__ticker')].some(t => t.textContent === 'ZZTX2 XX')")
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url):
        page.keyboard.press("Control+s")
    projet = projet_serveur(page, ids)
    assert liaisons(projet, ids["tableau"]) == ["fixture_taux|ZZTX2 XX|YIELD"]
    cellule = next(e for d in projet["slides"] for e in d["elements"] if e["elementId"] == ids["tableau"])["content"]["rows"][0]["cells"]["c2"]
    assert cellule["value"] == 12.0                             # dernière valeur de la série fictive
    assert cellule["bindingId"] == "binding-cellule"            # même liaison, nouvelle série


def test_retour_sans_remplacement_par_le_bouton_et_par_echap(atelier):
    page, ids = atelier
    ouvrir_donnees(page, ids["graphe"])
    remplacer(page)
    page.locator(".dm-cdp .dm-tdp-foot [data-act=prev]").click()                    # « ‹ Grille »
    page.wait_for_selector(".dm-cdp[data-step=grid]")
    assert tickers_du_panneau(page) == ["ZZAP XX"]
    remplacer(page)
    choisir(page, "aquila")
    page.locator(".dm-cdp [data-act=cancel]").click()                               # « Annuler » sur la page Dates
    page.wait_for_selector(".dm-cdp[data-step=grid]")
    assert "rien n’a été modifié" in page.locator(".dm-cdp .dm-tdp-notice").inner_text()
    assert panneau_donnees(page).is_visible()                    # le panneau reste ouvert, sur Données
    assert tickers_du_panneau(page) == ["ZZAP XX"]
    assert liaisons(projet_serveur(page, ids), ids["graphe"]) == [GRAPHE]


def test_changement_d_element_quitte_le_choix_sans_modifier(atelier):
    page, ids = atelier
    ouvrir_donnees(page, ids["graphe"])
    remplacer(page)
    element(page, ids["tableau"]).click()
    page.wait_for_function("() => [...document.querySelectorAll('.dm-tdp-cell__ticker')].some(t => t.textContent === 'ZZTX10 XX')")   # Phase 5 : sidebar V3
    element(page, ids["graphe"]).click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")                               # le choix est abandonné
    assert tickers_du_panneau(page) == ["ZZAP XX"]


def test_personnaliser_reste_disponible_et_quitte_le_choix(atelier):
    page, ids = atelier
    ouvrir_donnees(page, ids["graphe"])
    remplacer(page)
    bouton_ruban(page, "Personnaliser").click()                 # arbitrage Q2 : Personnaliser reste accessible par le ruban
    page.wait_for_selector(".dm-panel-customize")
    assert page.locator(".dm-cdp").count() == 0
    assert page.locator("#dm-workspace-ptab-customize").get_attribute("aria-selected") == "true"
    assert panneau_donnees(page).is_visible()


def test_les_touches_du_catalogue_n_agissent_pas_sur_la_slide(atelier):
    page, ids = atelier
    ouvrir_donnees(page, ids["graphe"])
    position = "el => [el.style.left, el.style.top]"              # position dans la slide (modèle), pas à l'écran
    avant = element(page, ids["graphe"]).evaluate(position)
    remplacer(page)
    page.locator(".dm-cdp [data-input=catalog-regex]").focus()
    for touche in ["Delete", "Backspace", "ArrowLeft", "ArrowUp", "Control+z"]:
        page.keyboard.press(touche)
    assert element(page, ids["graphe"]).count() == 1             # pas supprimé
    assert en_choix(page)
    page.locator(".dm-cdp .dm-tdp-foot [data-act=prev]").click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")
    assert element(page, ids["graphe"]).evaluate(position) == avant          # pas déplacé
    assert "Aucune modification" in page.locator(".dm-workspace-header").inner_text()


def test_catalogue_indisponible_le_panneau_reste_sur_les_donnees(navigateur, tmp_path):
    serveur, adresse = _lancer_trame(tmp_path, "http://127.0.0.1:9/api")   # DataLoader arrêté
    try:
        contexte = navigateur.new_context(viewport={"width": 1600, "height": 900})
        contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
        page = contexte.new_page()
        page.goto(f"{adresse}/donnees")
        page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        projet, graphe, _ = page.evaluate(CREER_PROJET, [GRAPHE, CELLULE])
        page.goto(f"{adresse}/projets/{projet}")
        page.wait_for_selector(f"[data-dm-element-id='{graphe}']")
        ouvrir_donnees(page, graphe)
        remplacer(page)
        page.wait_for_function("() => document.body.textContent.includes('Catalogue indisponible')", timeout=15000)
        assert page.locator(".dm-cdp [data-act=retry]").is_visible()               # même page que les tableaux : Réessayer
        page.locator(".dm-cdp .dm-tdp-foot [data-act=prev]").click()               # retour à la grille, rien de modifié
        page.wait_for_selector(".dm-cdp[data-step=grid]")
        assert panneau_donnees(page).is_visible()
        contexte.close()
    finally:
        serveur.should_exit = True
        donnees.vider_cache()


# -- graphe importé : axe de catégories, série non reliée ---------------------------------------

# Forme que produit l'import d'un .pptx (trame/conversion.py) : axe X en catégories, format « texte »,
# série gardant les valeurs du fichier, liaison vide.
CREER_GRAPHE_IMPORTE = """async () => {
  const U = DeckMaker.utils;
  const cree = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'Test graphe importé (fictif)', auteur: 'Test'})})).json();
  const p = await (await fetch('api/projets/' + cree.projectId)).json();
  const ch = U.createElement('chart');
  ch.layout = {x: 0.04, y: 0.1, width: 0.6, height: 0.6, rotation: 0};
  Object.assign(ch.bindings[0], {label: 'Haute-Savoie', seriesId: null, universeId: null});
  ch.content.xKind = 'category';
  ch.content.series[0].cachedPoints = ['09/25', '10/25', '11/25'].map((x, i) => ({x, y: 60 + i}));
  ch.style.axisX.format = {kind: 'text', decimals: 0, currency: null};
  p.slides[0].elements.push(ch);
  const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
  return [p.projectId, ch.elementId];
}"""


def test_relier_un_graphe_importe_passe_l_axe_en_dates(navigateur, trame):
    """Relier une série d'un graphe importé change l'axe X en dates : le format de l'axe est réécrit en
    entier, car la feuille « kind » est protégée par les contrats (régression du 21/10/2026 : « Propriété
    protégée : style.axisX.format.kind »)."""
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 900})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    projet, graphe = page.evaluate(CREER_GRAPHE_IMPORTE)
    page.goto(f"{trame}/projets/{projet}")
    page.wait_for_selector(f"[data-dm-element-id='{graphe}']")
    ouvrir_donnees(page, graphe)
    remplacer(page)
    choisir(page, "alpha")
    valider(page)
    assert tickers_du_panneau(page) == ["ZZAP XX"]
    assert "Propriété protégée" not in page.content()
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url) as reponse:
        page.keyboard.press("Control+s")
    assert reponse.value.ok
    sauve = next(e for d in projet_serveur(page, {"projet": projet})["slides"] for e in d["elements"]
                 if e["elementId"] == graphe)
    assert sauve["bindings"][0]["seriesId"] == GRAPHE
    assert sauve["content"]["xKind"] == "date"
    assert sauve["bindings"][0]["dateRule"]["kind"] in ("offset", "ytd", "fixed")      # P9-07 : période enregistrée
    assert sauve["style"]["axisX"]["format"]["kind"] == "date"
    assert [p["x"] for p in sauve["content"]["series"][0]["cachedPoints"]][-1] == "2025-12-28"
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"
