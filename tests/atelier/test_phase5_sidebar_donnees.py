"""Phase 5 (TASK 17 à 24) — sidebar Données V3 des tableaux, dans la vraie application Trame (Edge).

Le DataLoader réel est remplacé, POUR CES TESTS SEULEMENT, par un faux service local aux valeurs CALCULABLES :
- 10 fonds fictifs « ZZF01 XX » … « ZZF10 XX » (champ NAV, jours ouvrés du 02/01/2025 au 31/08/2026) :
  valeur = 100 × rang + mois + jour / 100 (ex. ZZF03 XX au 31/07/2026 = 307,31) ;
- une série mensuelle « ZZHOT XX » (fins de mois de janvier 2024 à juillet 2026) : valeur = AAAA × 100 + mois ;
- « ZZLENT XX » : comme ZZF01 XX, mais la réponse arrive après un délai (réponses réseau inversées) ;
- « ZZPANNE XX » : catalogué, mais ses valeurs répondent en erreur 500 (DataLoader en panne).
Trame tourne sur un dossier de données temporaire : le vrai data/ n'est jamais lu ni écrit.
"""
from __future__ import annotations

import datetime as dt
import json
import re
import threading
import time
from http.server import BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse

import pytest
from conftest import ServeurLocal

from test_panneau_donnees import _lancer_trame, element

FONDS = [f"ZZF{i:02d} XX" for i in range(1, 11)]
DEBUT, FIN = dt.date(2025, 1, 2), dt.date(2026, 8, 31)
JOURS = [DEBUT + dt.timedelta(days=i) for i in range((FIN - DEBUT).days + 1) if (DEBUT + dt.timedelta(days=i)).weekday() < 5]
MENSUEL = []
for annee in (2024, 2025, 2026):
    for mois in range(1, 13):
        fin = (dt.date(annee + (mois == 12), mois % 12 + 1, 1) - dt.timedelta(days=1))
        if fin <= dt.date(2026, 7, 31):
            MENSUEL.append(fin)
DELAI = {"ZZLENT XX": 1.5}


def valeur(ticker, jour):
    if ticker == "ZZHOT XX":
        return jour.year * 100 + jour.month
    rang = 1 if ticker == "ZZLENT XX" else int(ticker[3:5])
    return round(100 * rang + jour.month + jour.day / 100, 2)


UNIVERS = [{"universe": "fixture_fonds", "label": "Fonds fictifs", "in_store": True, "data_age_bd": 1, "last_run": {"status": "ok", "finished_at": "2026-08-31T20:00:00+00:00"}},
           {"universe": "fixture_hotel", "label": "Hôtellerie fictive", "in_store": True, "data_age_bd": 1, "last_run": {"status": "ok", "finished_at": "2026-08-31T20:00:00+00:00"}}]
MEMBRES = {"fixture_fonds": [{"ticker": t, "name": f"Fonds fictif {t[3:5]}", "description": "Fonds fictif", "status": "active",
                              "first_valid": "2025-01-02", "last_valid": "2026-08-31"} for t in FONDS + ["ZZLENT XX", "ZZPANNE XX"]],
           "fixture_hotel": [{"ticker": "ZZHOT XX", "name": "Nuitées fictives", "description": "Série mensuelle fictive", "status": "active",
                              "first_valid": "2024-01-31", "last_valid": "2026-07-31"}]}
QUALITE = {"fixture_fonds": [{"field": "NAV", "first_date": "2025-01-02", "last_date": "2026-08-31", "frequency": "quotidienne", "update_frequency": "quotidienne", "missing_active": []}],
           "fixture_hotel": [{"field": "nuitees", "first_date": "2024-01-31", "last_date": "2026-07-31", "frequency": "mensuelle", "update_frequency": "mensuelle", "missing_active": []}]}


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
        elif len(morceaux) == 3 and morceaux[2] == "series":
            ticker = parse_qs(url.query)["tickers"][0]
            if ticker == "ZZPANNE XX":
                self.send_response(500)
                self.end_headers()
                return
            time.sleep(DELAI.get(ticker, 0))
            jours = MENSUEL if ticker == "ZZHOT XX" else JOURS
            corps = {"dates": [j.isoformat() for j in jours], "tickers": [ticker], ticker: [valeur(ticker, j) for j in jours]}
        else:
            self.send_response(404)
            self.end_headers()
            return
        donnee = json.dumps(corps).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(donnee)


@pytest.fixture(scope="module")
def trame(tmp_path_factory):
    faux = ServeurLocal(("127.0.0.1", 0), _FauxDataLoader)
    threading.Thread(target=faux.serve_forever, daemon=True).start()
    serveur, adresse = _lancer_trame(tmp_path_factory.mktemp("trame"), f"http://127.0.0.1:{faux.server_address[1]}/api")
    yield adresse
    serveur.should_exit = True
    faux.shutdown()


# Projet : une slide avec les tableaux demandés (sans en-tête sauf mention), tous vides et non reliés.
CREER = """async ([tableaux, reporting]) => {
  const U = DeckMaker.utils;
  const cree = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom: 'Test sidebar V3 (fictif)', auteur: 'Test'})})).json();
  const p = await (await fetch('api/projets/' + cree.projectId)).json();
  if (reporting) p.reportingDate = reporting;
  const ids = [];
  tableaux.forEach((t, i) => {
    if (t.graphique) {   // graphique : parcours historique, inchangé
      const ch = U.createElement('chart');
      ch.layout = {x: 0.52, y: 0.5, width: 0.4, height: 0.4, rotation: 0};
      p.slides[0].elements.push(ch);
      ids.push(ch.elementId);
      return;
    }
    const tb = U.createElement('table');
    tb.name = t.nom;
    tb.layout = {x: 0.03 + 0.49 * (i % 2), y: 0.05 + 0.48 * Math.floor(i / 2), width: 0.45, height: 0.4, rotation: 0};
    tb.content.columns = Array.from({length: t.colonnes}, (_, c) => ({columnKey: 'c' + (c + 1), header: 'Col ' + (c + 1)}));
    tb.content.rows = Array.from({length: t.lignes}, (_, r) => ({rowKey: 'r' + (r + 1), cells: Object.fromEntries(
      tb.content.columns.map(c => [c.columnKey, {value: t.texte && r === 0 ? 'note' : null, bindingId: null}]))}));
    tb.style.columnStyles = Object.fromEntries(tb.content.columns.map(c => [c.columnKey, {align: 'right', widthRatio: null, format: {kind: 'number', decimals: 2, currency: null}}]));
    tb.style.showHeader = !!t.entete;
    tb.style.fontSizePt = 7;
    if (t.fusions) tb.content.merges = t.fusions;
    tb.bindings = [];
    p.slides[0].elements.push(tb);
    ids.push(tb.elementId);
  });
  const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
  return [p.projectId, ids];
}"""


@pytest.fixture
def ouvrir(navigateur, trame):
    contextes, erreurs = [], []

    def _ouvrir(tableaux, reporting="2026-08-31"):
        contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
        contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
        contexte.add_init_script("window.TRAME_PARIS_TODAY = '2026-08-31'")   # P10-26 : ancre PIT Paris déterministe = fin des données synthétiques
        page = contexte.new_page()
        page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.goto(f"{trame}/donnees")
        page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        projet, ids = page.evaluate(CREER, [tableaux, reporting])
        page.goto(f"{trame}/projets/{projet}")
        page.wait_for_selector(f"[data-dm-element-id='{ids[0]}']")
        contextes.append(contexte)
        return page, projet, ids

    yield _ouvrir
    for c in contextes:
        c.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


# -- aides ------------------------------------------------------------------------------------------------------

def sidebar(page):
    return page.locator(".dm-tdp")


def ouvrir_sidebar_clic_droit(page, element_id):
    element(page, element_id).click()
    element(page, element_id).click(button="right")
    page.locator(".dm-workspace-menu:not([aria-hidden=true]) .dm-workspace-menu__label").filter(has_text=re.compile(r"^Ouvrir Données$")).click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")


def cellule(page, nom):
    return sidebar(page).locator(f".dm-tdp-cell[aria-label^='{nom} ']")


def axe(page, genre, rang):
    return sidebar(page).locator(f".dm-tdp-axis[data-axis={genre}][data-val='{rang}']")


def relier(page, ticker):
    sidebar(page).locator("[data-act=link]").click()
    page.wait_for_selector(".dm-tdp[data-step=catalog] [data-input=catalog-search]")
    page.locator("[data-input=catalog-search]").fill(ticker)
    page.locator("[data-input=catalog-search]").press("Enter")
    # Catalogue P11-27 publié : groupe ticker replié, puis choix explicite de la série.
    sidebar(page).locator('[data-cs-action=expand]').first.click()
    sidebar(page).locator(f"[data-cs-series$='|{ticker}|NAV'], [data-cs-series$='|{ticker}|nuitees']").first.check()
    sidebar(page).locator(".dm-tdp-foot [data-act=next]").click()
    page.wait_for_selector(".dm-tdp[data-step=dates]")


def attendre_resultats(page):
    # P10-26 : étape Dates des tableaux du POC n°19 (résultats en pied de sidebar) ; ancienne étape conservée pour les textes
    page.wait_for_function("""() => { const n = document.querySelector('.dm-ds [data-ds=result]');
      if (n) return !/Lecture/.test(n.textContent);
      const r = [...document.querySelectorAll('.dm-tdp-date__res')]; return r.length && r.every(x => x.textContent && !x.textContent.startsWith('Lecture')); }""")


def valider(page):
    attendre_resultats(page)
    sidebar(page).locator("[data-act=apply]").click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")


def valeurs_slide(page, element_id):
    """{ 'r1|c1': texte affiché } du vrai tableau de la slide."""
    return page.evaluate("""id => Object.fromEntries([...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] td`)]
        .map(td => [td.dataset.dmRow + '|' + td.dataset.dmCol, td.textContent]))""", element_id)


def enregistrer_et_lire(page, projet):
    page.keyboard.press("Escape")
    page.locator(".dm-workspace-slide").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+s")
    page.wait_for_function("() => /Enregistré/.test(document.querySelector('.dm-workspace-savestate')?.textContent || '')")
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", projet)


def tableau(projet_json, element_id):
    return next(e for s in projet_json["slides"] for e in s["elements"] if e["elementId"] == element_id)


def fr(v):
    return f"{v:,.2f}".replace(",", " ").replace(".", ",").replace(" ", " ")


# -- TASK 18 / 19 : entrée unique, page 1, grilles dynamiques ----------------------------------------------------

def test_entree_page1_et_grilles_dynamiques(ouvrir):
    page, _, ids = ouvrir([{"nom": "T 2x6", "lignes": 2, "colonnes": 6}, {"nom": "T 7x7", "lignes": 6, "colonnes": 7, "entete": True},
                           {"nom": "T 10x12", "lignes": 10, "colonnes": 12}])
    attendus = {ids[0]: (2, 6, 12), ids[1]: (7, 7, 49), ids[2]: (10, 12, 120)}
    for eid, (lignes, colonnes, cibles) in attendus.items():
        ouvrir_sidebar_clic_droit(page, eid)
        assert sidebar(page).locator(".dm-tdp-axis[data-axis=row]").count() == lignes
        assert sidebar(page).locator(".dm-tdp-axis[data-axis=col]").count() == colonnes
        assert sidebar(page).locator(".dm-tdp-cell[data-cell]").count() == cibles
        assert sidebar(page).locator(".dm-tdp-step").count() == 3
        assert "Fermer" in sidebar(page).locator(".dm-tdp-close").inner_text()
    # P5 integration: the migrated first row is an ordinary automation target.
    ouvrir_sidebar_clic_droit(page, ids[1])
    assert sidebar(page).locator(".dm-tdp-cell--head").count() == 0
    assert cellule(page, "L1C1").is_enabled()
    assert axe(page, "row", 0).is_enabled()
    # ruban « Données » : même page 1, même pendant une configuration en cours
    cellule(page, "L2C1").click()
    sidebar(page).locator("[data-act=link]").click()
    page.wait_for_selector(".dm-tdp[data-step=catalog]")
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Données", exact=True).click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    # « Fermer l'onglet » ferme réellement le panneau
    sidebar(page).locator("[data-act=close]").click()
    page.wait_for_function("() => !document.querySelector('.dm-tdp')")


def test_selection_souris_clavier_et_slide(ouvrir):
    page, _, ids = ouvrir([{"nom": "T 7x7", "lignes": 7, "colonnes": 7}])
    ouvrir_sidebar_clic_droit(page, ids[0])
    choisies = lambda: sorted(sidebar(page).locator(".dm-tdp-cell.is-selected").evaluate_all("l => l.map(b => b.dataset.cell)"))
    cellule(page, "L1C1").click()
    assert choisies() == ["r1|c1"]
    cellule(page, "L3C3").click(modifiers=["Shift"])
    assert len(choisies()) == 9
    cellule(page, "L7C7").click(modifiers=["Control"])
    assert len(choisies()) == 10 and "r7|c7" in choisies()                    # non contiguë
    axe(page, "col", 1).click()
    assert choisies() == [f"r{i}|c2" for i in range(1, 8)]
    axe(page, "row", 4).click(modifiers=["Control"])
    assert len(choisies()) == 13
    # glisser L2C2 → L2C5
    a, b = cellule(page, "L2C2").bounding_box(), cellule(page, "L2C5").bounding_box()
    page.mouse.move(a["x"] + 5, a["y"] + 5); page.mouse.down(); page.mouse.move(b["x"] + 5, b["y"] + 5, steps=4); page.mouse.up()
    assert choisies() == ["r2|c2", "r2|c3", "r2|c4", "r2|c5"]
    # la sélection est aussi celle de la slide (surbrillance du vrai tableau)
    assert page.locator(f"[data-dm-element-id='{ids[0]}'] td.dm-workspace-cell--selected").count() == 4
    # clavier : Entrée sur une cellule, le focus reste sur elle après le rendu
    cellule(page, "L6C6").focus(); page.keyboard.press("Enter")
    assert choisies() == ["r6|c6"]
    assert page.evaluate("() => document.activeElement.dataset.cell") == "r6|c6"
    page.keyboard.press("Tab"); page.keyboard.press("Enter")                                  # cellule suivante au clavier
    assert choisies() == ["r6|c7"] and page.evaluate("() => document.activeElement.dataset.cell") == "r6|c7"


@pytest.mark.skip(reason="P10-26 : ancienne étape Dates (choix rapide, date du reporting, répartition) remplacée par le POC n°19 ; équivalents dans test_p10_26_sidebar_dates*.py")
def test_fusions_sans_cible_couverte(ouvrir):
    fusions = [{"rowKey": "r1", "columnKey": "c1", "rowSpan": 2, "colSpan": 2}, {"rowKey": "r4", "columnKey": "c3", "rowSpan": 1, "colSpan": 3}]
    page, projet, ids = ouvrir([{"nom": "Fusions", "lignes": 5, "colonnes": 5, "fusions": fusions}])
    ouvrir_sidebar_clic_droit(page, ids[0])
    assert sidebar(page).locator(".dm-tdp-cell[data-cell]").count() == 25 - 3 - 2
    assert sidebar(page).locator(".dm-tdp-cell[data-cell='r1|c2']").count() == 0
    axe(page, "col", 3).click()                                                # C4 traverse la fusion L4C3:C5
    assert "r4|c3" in sidebar(page).locator(".dm-tdp-cell.is-selected").evaluate_all("l => l.map(b => b.dataset.cell)")
    cellule(page, "L1C1").click()
    relier(page, "ZZF02 XX")
    sidebar(page).locator("[data-preset=report]").click()
    valider(page)
    t = tableau(enregistrer_et_lire(page, projet), ids[0])
    assert t["content"]["rows"][0]["cells"]["c1"]["value"] == valeur("ZZF02 XX", dt.date(2026, 8, 31))
    assert t["content"]["rows"][0]["cells"]["c2"]["bindingId"] is None        # couverte : jamais reliée
    assert len(t["bindings"]) == 1



def capture(page, nom):
    """Capture d'écran facultative (essai manuel) : dossier TRAME_CAPTURES_P5."""
    import os
    dossier = os.environ.get("TRAME_CAPTURES_P5")
    if dossier:
        page.screenshot(path=os.path.join(dossier, nom + ".png"))


@pytest.mark.skip(reason="P10-26 : ancienne étape Dates (choix rapide, date du reporting, répartition) remplacée par le POC n°19 ; équivalents dans test_p10_26_sidebar_dates*.py")
@pytest.mark.parametrize("theme", ["clair", "sombre"])
def test_capture_parcours(ouvrir, theme):
    page, projet, ids = ouvrir([{"nom": "Performance des fonds", "lignes": 10, "colonnes": 12}])
    if theme == "sombre":   # thème sombre de la charte (main.css) : la sidebar ne lit que les jetons communs
        page.evaluate("() => document.documentElement.setAttribute('data-theme', 'dark')")
    capture = lambda p, nom: globals()["capture"](p, theme + "_" + nom)
    ouvrir_sidebar_clic_droit(page, ids[0])
    axe(page, "row", 0).click()
    capture(page, "p1_grille")
    sidebar(page).locator("[data-act=link]").click()
    page.wait_for_selector(".dm-tdp[data-step=catalog]")
    capture(page, "p2_univers")
    sidebar(page).locator("[data-universe=fixture_fonds]").click()
    capture(page, "p2_series")
    page.locator(".dm-tdp-results tr[data-series$='|ZZF01 XX|NAV']").click()
    capture(page, "p2_choix")
    sidebar(page).locator(".dm-tdp-foot [data-act=next]").click()
    page.wait_for_selector(".dm-tdp[data-step=dates]")
    sidebar(page).locator("[data-input=dist-mode]").select_option("cols")
    sidebar(page).locator("[data-preset=report]").click()
    attendre_resultats(page)
    sidebar(page).locator("[data-act=preview]").click()
    page.wait_for_selector(".dm-workspace-cell--apercu")
    capture(page, "p3_visualiser")
    valider(page)
    capture(page, "p1_apres")


# -- valeurs attendues (calcul indépendant du code testé) ----------------------------------------------------------

def observee(ticker, demandee):
    """Dernière observation ≤ date demandée (aucun look-ahead)."""
    jours = MENSUEL if ticker == "ZZHOT XX" else JOURS
    return max(j for j in jours if j <= demandee)


def fin_de_mois(annee, mois):
    return dt.date(annee + (mois == 12), mois % 12 + 1, 1) - dt.timedelta(days=1)


def mois_avant(n, depuis=dt.date(2026, 8, 31)):   # règle fin de mois (le 31/08 est une fin de mois)
    m = depuis.year * 12 + depuis.month - 1 - n
    return fin_de_mois(m // 12, m % 12 + 1)


def relier_et_choisir(page, ticker, preset="report"):
    relier(page, ticker)
    if page.locator(".dm-ds [data-ds=perf]").count():   # P10-26 : même réglage (niveau) dans l'étape du POC n°19 ; « report » = Aujourd'hui (Paris)
        attendre_resultats(page)
        if page.locator(".dm-ds [data-ds=perf]").get_attribute("aria-checked") == "true":
            page.locator(".dm-ds [data-ds=perf]").click()
        page.locator(f".dm-ds [data-ds-preset='{'today' if preset == 'report' else preset}']").click()
        return
    sidebar(page).locator(f"[data-preset='{preset}']").click()


def etat_historique(page):
    return page.evaluate("() => ({annuler: document.querySelector('[data-ref=btnUndo]').disabled, sauve: document.querySelector('.dm-workspace-savestate').textContent})")


def texte_cellule(page, eid, ligne, colonne, attendu):
    page.wait_for_function("([id, r, c, v]) => document.querySelector(`[data-dm-element-id='${id}'] td[data-dm-row='${r}'][data-dm-col='${c}']`).textContent === v",
                           arg=[eid, ligne, colonne, attendu])


def chercher_et_choisir(page, ticker, champ="NAV"):
    page.locator("[data-input=catalog-search]").fill(ticker)
    page.locator("[data-input=catalog-search]").press("Enter")
    page.locator(f".dm-tdp-results tr[data-series$='|{ticker}|{champ}']").click()
    sidebar(page).locator(".dm-tdp-foot [data-act=next]").click()
    page.wait_for_selector(".dm-tdp[data-step=dates]")


def copie(t):
    return json.loads(json.dumps(t))


# -- TASK 22 : cas central 10 fonds × 12 mois -----------------------------------------------------------------------

@pytest.mark.skip(reason="P10-26 : commande « Répartition » abandonnée par arbitrage (20/11/2026) ; rétrocompatibilité des configurations réparties : test_p10_26_couverture.py")
def test_dix_fonds_douze_mois_sources_conservees_et_exception(ouvrir):
    page, projet, ids = ouvrir([{"nom": "10 fonds x 12 mois", "lignes": 10, "colonnes": 12}])
    ouvrir_sidebar_clic_droit(page, ids[0])
    for i, fonds in enumerate(FONDS):                            # une source par ligne
        axe(page, "row", i).click()
        relier_et_choisir(page, fonds)
        valider(page)
    sidebar(page).locator(".dm-tdp-axis[data-axis=all]").click()
    sidebar(page).locator("[data-act=dates]").click()           # dates seules : 120 cellules, sources conservées
    page.wait_for_selector(".dm-tdp[data-step=dates]")
    assert "Sources existantes conservées" in sidebar(page).locator(".dm-tdp-summary").inner_text()
    assert sidebar(page).locator(".dm-tdp-date").count() == 120
    sidebar(page).locator("[data-input=dist-mode]").select_option("cols")
    sidebar(page).locator("[data-preset=report]").click()       # C1 = août 2026, C2 = juillet, … C12 = septembre 2025
    valider(page)
    t = tableau(enregistrer_et_lire(page, projet), ids[0])
    liaisons = {b["bindingId"]: b for b in t["bindings"]}
    assert len(liaisons) == 120
    for i, rang in enumerate(t["content"]["rows"]):
        for j in range(12):
            cell = rang["cells"][f"c{j + 1}"]
            b = liaisons[cell["bindingId"]]
            demandee = mois_avant(j)
            assert b["seriesId"] == f"fixture_fonds|{FONDS[i]}|NAV", (i, j)
            assert b["dateRule"] == ({"kind": "report"} if j == 0 else {"kind": "offset", "n": j, "unit": "months"})
            assert b["observation"] == {"requested": demandee.isoformat(), "observed": observee(FONDS[i], demandee).isoformat()}
            assert cell["value"] == valeur(FONDS[i], observee(FONDS[i], demandee)), (i, j)
    assert t["style"]["columnStyles"]["c1"]["format"] == {"kind": "number", "decimals": 2, "currency": None}   # format conservé
    # exception sur UNE cellule (L3C5 → date précise) : les 119 autres restent identiques
    avant = t
    ouvrir_sidebar_clic_droit(page, ids[0])                    # l'enregistrement a désélectionné le tableau
    cellule(page, "L3C5").click()
    sidebar(page).locator("[data-act=dates]").click()
    page.wait_for_selector(".dm-tdp[data-step=dates]")
    sidebar(page).locator("[data-cell-mode='r3|c5']").select_option("fixed")
    page.locator("[data-cell-date='r3|c5']").fill("2026-01-15")
    page.locator("[data-cell-date='r3|c5']").dispatch_event("change")
    valider(page)
    apres = tableau(enregistrer_et_lire(page, projet), ids[0])
    cible = apres["content"]["rows"][2]["cells"]["c5"]
    b = next(x for x in apres["bindings"] if x["bindingId"] == cible["bindingId"])
    assert b["dateRule"] == {"kind": "fixed", "date": "2026-01-15"} and b["seriesId"] == f"fixture_fonds|{FONDS[2]}|NAV"
    assert cible["value"] == valeur(FONDS[2], dt.date(2026, 1, 15))

    def sans_cible(t_):
        x = copie(t_)
        bid = x["content"]["rows"][2]["cells"]["c5"]["bindingId"]
        x["content"]["rows"][2]["cells"]["c5"] = None
        x["bindings"] = [y for y in x["bindings"] if y["bindingId"] != bid]
        return x
    assert sans_cible(apres)["content"] == sans_cible(avant)["content"]
    assert sans_cible(apres)["bindings"] == sans_cible(avant)["bindings"]
    assert apres["style"] == avant["style"]


# -- TASK 23 : Visualiser ON / OFF / Annuler / fermeture / Valider, Undo, Redo, F5 -----------------------------------

@pytest.mark.skip(reason="P10-26 : ancienne étape Dates (choix rapide, date du reporting, répartition) remplacée par le POC n°19 ; équivalents dans test_p10_26_sidebar_dates*.py")
def test_visualiser_sans_ecriture_puis_valider_undo_redo_f5(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T 2x6", "lignes": 2, "colonnes": 6}])
    eid = ids[0]
    initial, hist = valeurs_slide(page, eid), etat_historique(page)
    ouvrir_sidebar_clic_droit(page, eid)
    axe(page, "row", 0).click()
    relier_et_choisir(page, "ZZF03 XX", "5d")
    attendre_resultats(page)
    sidebar(page).locator("[data-act=preview]").click()        # ON : valeurs dans le VRAI tableau
    page.wait_for_selector(".dm-workspace-cell--apercu")
    texte_cellule(page, eid, "r1", "c1", fr(valeur("ZZF03 XX", dt.date(2026, 8, 26))))   # 5 jours CALENDAIRES avant le 31/08
    assert page.locator(".dm-workspace-slide .dm-workspace-el--table").count() == 1     # aucun second tableau
    assert etat_historique(page) == hist                                                # ni historique ni « non enregistré »
    sidebar(page).locator("[data-preset='1m']").click()           # changement de date : aperçu actualisé
    attendu = fr(valeur("ZZF03 XX", dt.date(2026, 7, 31)))
    texte_cellule(page, eid, "r1", "c1", attendu)
    sidebar(page).locator("[data-act=preview]").click()        # OFF : état validé exact
    page.wait_for_function("() => !document.querySelector('.dm-workspace-cell--apercu')")
    assert valeurs_slide(page, eid) == initial
    sidebar(page).locator("[data-act=preview]").click()        # ON puis Annuler
    page.wait_for_selector(".dm-workspace-cell--apercu")
    sidebar(page).locator("[data-act=cancel]").click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    assert valeurs_slide(page, eid) == initial and etat_historique(page) == hist
    sidebar(page).locator("[data-act=link]").click()           # ON puis fermeture de l'onglet
    chercher_et_choisir(page, "ZZF03 XX")
    attendre_resultats(page)
    sidebar(page).locator("[data-act=preview]").click()
    page.wait_for_selector(".dm-workspace-cell--apercu")
    sidebar(page).locator("[data-act=close]").click()
    page.wait_for_function("() => !document.querySelector('.dm-workspace-cell--apercu') && !document.querySelector('.dm-tdp')")
    assert valeurs_slide(page, eid) == initial and etat_historique(page) == hist
    # Valider : une seule opération d'historique, aperçu éteint, retour à la grille, icônes de liaison
    ouvrir_sidebar_clic_droit(page, eid)
    axe(page, "row", 0).click()
    relier_et_choisir(page, "ZZF03 XX", "1m")
    attendre_resultats(page)
    sidebar(page).locator("[data-act=preview]").click()
    page.wait_for_selector(".dm-workspace-cell--apercu")
    valider(page)
    assert page.locator(".dm-workspace-cell--apercu").count() == 0
    assert sidebar(page).locator(".dm-tdp-cell.is-linked").count() == 6
    valide = valeurs_slide(page, eid)
    assert valide["r1|c1"] == attendu and valide["r2|c1"] == initial["r2|c1"]
    page.locator("[data-ref=btnUndo]").click()                  # Undo : tout revient en une fois
    assert valeurs_slide(page, eid) == initial
    page.locator("[data-ref=btnRedo]").click()
    assert valeurs_slide(page, eid) == valide
    t = tableau(enregistrer_et_lire(page, projet), eid)
    page.reload()                                               # F5
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] td")
    assert valeurs_slide(page, eid) == valide
    ouvrir_sidebar_clic_droit(page, eid)
    assert sidebar(page).locator(".dm-tdp-cell.is-linked").count() == 6
    cellule(page, "L1C1").click()
    infos = sidebar(page).locator(".dm-tdp-kv").inner_text()
    assert "1 mois avant" in infos and "31/07/2026" in infos and str(valeur("ZZF03 XX", dt.date(2026, 7, 31))) in infos
    assert t["content"]["rows"][1] == {"rowKey": "r2", "cells": {f"c{c}": {"value": None, "bindingId": None} for c in range(1, 7)}}


def test_changement_de_slide_pendant_l_apercu(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T 2x6", "lignes": 2, "colonnes": 6}])
    eid = ids[0]
    page.locator("[data-ref=btnAddSlide]").click()              # slide 2 (vide)
    page.locator(".dm-workspace-thumbs [data-dm-slide-id]").first.click()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{eid}']")
    initial, hist = valeurs_slide(page, eid), etat_historique(page)
    ouvrir_sidebar_clic_droit(page, eid)
    axe(page, "row", 0).click()
    relier_et_choisir(page, "ZZF04 XX")
    attendre_resultats(page)
    sidebar(page).locator("[data-act=preview]").click()
    page.wait_for_selector(".dm-workspace-cell--apercu")
    page.locator(".dm-workspace-thumbs [data-dm-slide-id]").nth(1).click()
    page.locator(".dm-workspace-thumbs [data-dm-slide-id]").first.click()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{eid}']")
    assert page.locator(".dm-workspace-cell--apercu").count() == 0
    assert valeurs_slide(page, eid) == initial and etat_historique(page) == hist


# -- TASK 21 : saisie invalide, champ vide, date future, valeurs absentes, série mensuelle ---------------------------

@pytest.mark.skip(reason="P10-26 : ancienne étape Dates (choix rapide, date du reporting, répartition) remplacée par le POC n°19 ; équivalents dans test_p10_26_sidebar_dates*.py")
def test_saisies_invalides_et_observations_absentes(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T 2x6", "lignes": 2, "colonnes": 6}])
    eid = ids[0]
    ouvrir_sidebar_clic_droit(page, eid)
    cellule(page, "L1C1").click()
    relier_et_choisir(page, "ZZF01 XX", "5d")
    n = page.locator("[data-cell-n='r1|c1']")
    for saisie, message in (("", "Nombre manquant"), ("-3", "entier"), ("abc", "entier")):   # champ vide ≠ 0 jour
        n.fill(saisie)
        n.dispatch_event("change")
        page.wait_for_function("m => document.querySelector('.dm-tdp-date__res').textContent.includes(m)", arg=message)
        sidebar(page).locator("[data-act=apply]").click()
        assert page.locator(".dm-tdp[data-step=dates]").count() == 1                         # validation refusée
    sidebar(page).locator("[data-cell-mode='r1|c1']").select_option("fixed")
    date = page.locator("[data-cell-date='r1|c1']")
    date.fill("2026-09-15")                                                                   # future : look-ahead refusé
    date.dispatch_event("change")
    page.wait_for_function("() => document.querySelector('.dm-tdp-date__res').textContent.includes('postérieure')")
    date.fill("2024-06-28")                                                                   # avant le premier point
    date.dispatch_event("change")
    page.wait_for_function("() => document.querySelector('.dm-tdp-date__res').textContent.includes('Aucune observation')")
    sidebar(page).locator("[data-act=apply]").click()
    assert page.locator(".dm-tdp[data-step=dates]").count() == 1
    sidebar(page).locator("[data-act=cancel]").click()
    # série mensuelle (dernier point au 31/07/2026)
    cellule(page, "L1C2").click()
    sidebar(page).locator("[data-act=link]").click()
    chercher_et_choisir(page, "ZZHOT XX", "nuitees")
    sidebar(page).locator("[data-preset='1m']").click()
    attendre_resultats(page)
    assert "31/07/2026" in page.locator(".dm-tdp-date__res").inner_text()                   # 31/08 − 1 mois = 31/07
    page.locator("[data-input=report-date]").fill("2026-10-28")
    page.locator("[data-input=report-date]").dispatch_event("change")
    sidebar(page).locator("[data-preset=report]").click()
    page.wait_for_function("() => document.querySelector('.dm-tdp-date__res').textContent.includes('trop ancienne')")
    assert "31/07/2026" in page.locator(".dm-tdp-date__res").inner_text()                   # dernière date disponible affichée
    sidebar(page).locator("[data-preset=latest]").click()                                     # Dernière : non bornée, signalée
    page.wait_for_function("() => document.querySelector('.dm-tdp-date__res').textContent.includes('ancienne')")
    valider(page)
    p = enregistrer_et_lire(page, projet)
    assert tableau(p, eid)["content"]["rows"][0]["cells"]["c2"]["value"] == 202607
    assert p["reportingDate"] == "2026-10-28"


# -- TASK 23 / 24 : confirmation de remplacement remise à zéro, texte protégé, cellules voisines intactes ------------

@pytest.mark.skip(reason="P10-26 : ancienne étape Dates (choix rapide, date du reporting, répartition) remplacée par le POC n°19 ; équivalents dans test_p10_26_sidebar_dates*.py")
def test_confirmation_par_operation_et_texte_protege(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T 2x6", "lignes": 2, "colonnes": 6, "texte": True}])
    eid = ids[0]
    ouvrir_sidebar_clic_droit(page, eid)
    cellule(page, "L2C1").click()
    relier_et_choisir(page, "ZZF01 XX")
    valider(page)
    relier_et_choisir(page, "ZZF02 XX")                        # nouvelle source sur la cellule reliée
    attendre_resultats(page)
    case = page.locator("[data-input=confirm-replace]")
    assert not case.is_checked()
    sidebar(page).locator("[data-act=apply]").click()
    assert "Confirmez le remplacement" in sidebar(page).inner_text()
    case.check()
    sidebar(page).locator(".dm-tdp-arrow[data-act=prev]").click()                            # retour au catalogue
    page.locator("[data-input=catalog-search]").fill("ZZF05")
    page.locator("[data-input=catalog-search]").press("Enter")
    page.locator(".dm-tdp-results tr[data-series$='|ZZF05 XX|NAV']").click()               # autre source : confirmation perdue
    sidebar(page).locator(".dm-tdp-foot [data-act=next]").click()
    attendre_resultats(page)
    assert not page.locator("[data-input=confirm-replace]").is_checked()
    sidebar(page).locator("[data-act=cancel]").click()
    relier_et_choisir(page, "ZZF02 XX")                                                       # nouvelle opération : à redonner
    attendre_resultats(page)
    assert not page.locator("[data-input=confirm-replace]").is_checked()
    sidebar(page).locator("[data-act=cancel]").click()
    cellule(page, "L1C3").click()                              # texte existant (« note ») : jamais écrasé sans confirmation
    relier_et_choisir(page, "ZZF01 XX")
    attendre_resultats(page)
    sidebar(page).locator("[data-act=apply]").click()
    assert page.locator(".dm-tdp[data-step=dates]").count() == 1
    page.locator("[data-input=confirm-text]").check()
    valider(page)
    t = tableau(enregistrer_et_lire(page, projet), eid)
    assert t["content"]["rows"][0]["cells"]["c3"]["value"] == valeur("ZZF01 XX", dt.date(2026, 8, 31))
    assert [t["content"]["rows"][0]["cells"][c]["value"] for c in ("c1", "c2", "c4", "c5", "c6")] == ["note"] * 5
    lien = next(b for b in t["bindings"] if b["bindingId"] == t["content"]["rows"][1]["cells"]["c1"]["bindingId"])
    assert lien["seriesId"] == "fixture_fonds|ZZF01 XX|NAV"                                  # jamais remplacée sans confirmation


# -- TASK 19 : plusieurs séries, consultation et Délier ---------------------------------------------------------------

def test_plusieurs_series_couleurs_consultation_et_delier(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T 2x6", "lignes": 2, "colonnes": 6}])
    eid = ids[0]
    ouvrir_sidebar_clic_droit(page, eid)
    cellule(page, "L1C1").click()
    cellule(page, "L2C3").click(modifiers=["Shift"])
    relier_et_choisir(page, "ZZF01 XX")
    valider(page)
    cellule(page, "L1C4").click()
    cellule(page, "L1C6").click(modifiers=["Shift"])
    relier_et_choisir(page, "ZZF07 XX")
    valider(page)
    couleurs = sidebar(page).locator(".dm-tdp-cell.is-linked").evaluate_all("l => l.map(b => b.style.getPropertyValue('--tdp-serie'))")
    assert len(couleurs) == 9 and len(set(couleurs)) == 2
    assert sidebar(page).locator(".dm-tdp-legend span").count() == 2
    assert sidebar(page).locator(".dm-tdp-badge--on").inner_text() == "9 reliées"
    cellule(page, "L1C5").click()
    # P6-01 (cahier N°1, modèle de carte) : cellule et nom de la série dans l'EN-TÊTE de la carte, description de la série
    # et valeur brute dans le tableau ; la consultation montre bien la série de la cellule choisie.
    carte = sidebar(page).locator(".dm-tdp-linked-card")
    assert carte.count() == 1 and carte.get_attribute("data-linked-cell") == "r1|c5"
    entete = carte.locator("header").inner_text()
    assert "L1C5" in entete and "Fonds fictif 07" in entete
    assert str(valeur("ZZF07 XX", dt.date(2026, 8, 31))) in carte.locator(".dm-tdp-kv").inner_text()
    sidebar(page).locator("[data-act=ask-unlink]").click()
    sidebar(page).locator("[data-act=unlink]").click()
    assert sidebar(page).locator(".dm-tdp-badge--on").inner_text() == "8 reliées"
    t = tableau(enregistrer_et_lire(page, projet), eid)
    c5 = t["content"]["rows"][0]["cells"]["c5"]
    b = next(x for x in t["bindings"] if x["bindingId"] == c5["bindingId"])
    assert b["seriesId"] is None and "dateRule" not in b and "observation" not in b
    assert c5["value"] == valeur("ZZF07 XX", dt.date(2026, 8, 31))                            # valeur gardée, statique


# -- TASK 20 : recherche 500 ms, aucun résultat, aucune présélection -----------------------------------------------

def test_recherche_differee_et_aucune_preselection(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T 2x6", "lignes": 2, "colonnes": 6}])
    ouvrir_sidebar_clic_droit(page, ids[0])
    cellule(page, "L1C1").click()
    sidebar(page).locator("[data-act=link]").click()
    page.wait_for_selector(".dm-tdp-universe")
    assert page.locator(".dm-tdp-results").count() == 0                                     # pas de liste complète d'emblée
    assert sidebar(page).locator(".dm-tdp-foot [data-act=next]").is_disabled()             # aucune série présélectionnée
    champ = page.locator("[data-input=catalog-search]")
    champ.press_sequentially("nuitees", delay=40)
    time.sleep(0.2)
    assert page.locator(".dm-tdp-results").count() == 0                                     # pas avant 500 ms
    page.wait_for_selector(".dm-tdp-results tr[data-series]", timeout=3000)
    assert page.locator(".dm-tdp-results tr[data-series]").count() == 1
    champ.fill("zzinconnu")
    page.wait_for_function("() => document.querySelector('[data-tdp-results]').textContent.includes('Aucune série')")
    champ.fill("hotellerie")                                                                  # recherche par univers
    page.wait_for_selector(".dm-tdp-results tr[data-series$='|ZZHOT XX|nuitees']")
    champ.fill("")
    sidebar(page).locator("[data-universe=fixture_fonds]").click()                          # univers : tuiles réduites, séries
    assert page.locator(".dm-tdp-universes.is-compact").count() == 1
    page.wait_for_selector(".dm-tdp-results tr[data-series]")
    assert page.locator(".dm-tdp-results tr[data-series]").count() == 12                  # 10 fonds + ZZLENT + ZZPANNE
    assert "Performance" not in sidebar(page).inner_text()                                  # aucun choix Valeur / Performance


# -- TASK 23 : réponses réseau inversées -----------------------------------------------------------------------------

@pytest.mark.skip(reason="P10-26 : ancienne étape Dates (choix rapide, date du reporting, répartition) remplacée par le POC n°19 ; équivalents dans test_p10_26_sidebar_dates*.py")
def test_reponse_lente_perimee_ignoree(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T 2x6", "lignes": 2, "colonnes": 6}])
    eid = ids[0]
    ouvrir_sidebar_clic_droit(page, eid)
    cellule(page, "L1C1").click()
    relier(page, "ZZLENT XX")                                    # réponse attendue dans 1,5 s
    sidebar(page).locator("[data-act=preview]").click()
    sidebar(page).locator(".dm-tdp-arrow[data-act=prev]").click()   # pendant l'attente : autre source, rapide
    chercher_et_choisir(page, "ZZF09 XX")
    attendre_resultats(page)
    sidebar(page).locator("[data-act=preview]").click()
    rapide = fr(valeur("ZZF09 XX", dt.date(2026, 8, 31)))
    texte_cellule(page, eid, "r1", "c1", rapide)
    time.sleep(2)                                                # la réponse lente arrive : elle ne doit rien écraser
    assert valeurs_slide(page, eid)["r1|c1"] == rapide
    assert "ZZF09 XX" in page.locator(".dm-tdp-date__src").inner_text()


# -- TASK 18 : les graphiques gardent leur parcours ; TASK 24 : largeur réglable ------------------------------------

def test_graphique_inchange_et_largeur_reglable(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T 2x6", "lignes": 2, "colonnes": 6}, {"graphique": True}])
    element(page, ids[1]).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Données", exact=True).click()
    page.wait_for_selector(".dm-workspace-panel .dm-cdp[data-step=grid]")                   # P9-06 : sidebar Données des graphiques
    assert page.locator(".dm-tdp[data-context=table]").count() == 0
    ouvrir_sidebar_clic_droit(page, ids[0])
    avant = page.locator(".dm-workspace-panel").bounding_box()["width"]
    b = page.locator(".atelier-poignee").bounding_box()
    page.mouse.move(b["x"] + 3, b["y"] + 200)
    page.mouse.down()
    page.mouse.move(b["x"] - 150, b["y"] + 200, steps=5)
    page.mouse.up()
    assert page.locator(".dm-workspace-panel").bounding_box()["width"] > avant + 100
    assert page.locator(".dm-workspace-canvas").bounding_box()["width"] >= 360               # la slide reste utilisable


def test_tableau_insere_ouvre_la_grille(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T 2x6", "lignes": 2, "colonnes": 6}])
    page.locator("[data-ref=btnAddSlide]").click()
    page.locator(".dm-workspace-slide__empty-actions button", has_text="Tableau").click()
    page.locator("form[aria-label='Insérer un tableau'] button[type=submit]").click()      # 3 × 3 par défaut
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    assert page.locator(".atelier-choix:not([hidden])").count() == 0                        # jamais l'ancien catalogue
    page.wait_for_timeout(400)                                                                # (l'ancien délai était de 160 ms)
    assert page.locator(".dm-tdp[data-step=grid]").count() == 1


# -- TASK 21 / 22 : référence fixe persistée (règle restée relative) et recalcul contrôlé du reporting --------------

@pytest.mark.skip(reason="P10-26 : ancienne étape Dates (choix rapide, date du reporting, répartition) remplacée par le POC n°19 ; équivalents dans test_p10_26_sidebar_dates*.py")
def test_reference_fixe_relative_et_changement_du_reporting(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T 2x6", "lignes": 2, "colonnes": 6}])
    eid = ids[0]
    ouvrir_sidebar_clic_droit(page, eid)
    cellule(page, "L1C1").click()
    cellule(page, "L1C3").click(modifiers=["Shift"])
    relier(page, "ZZF01 XX")
    sidebar(page).locator("[data-input=ref-mode]").select_option("custom")
    page.locator("[data-input=ref-date]").fill("2026-06-30")
    page.locator("[data-input=ref-date]").dispatch_event("change")
    sidebar(page).locator("[data-preset='3m']").click()
    valider(page)
    cellule(page, "L2C1").click()
    relier_et_choisir(page, "ZZF02 XX")                        # date du reporting dynamique
    valider(page)
    avant = tableau(enregistrer_et_lire(page, projet), eid)
    ouvrir_sidebar_clic_droit(page, eid)
    cellule(page, "L2C2").click()
    relier_et_choisir(page, "ZZF03 XX")
    page.locator("[data-input=report-date]").fill("2026-07-31")   # nouvelle date du reporting de la présentation
    page.locator("[data-input=report-date]").dispatch_event("change")
    page.wait_for_selector("[data-extra]")
    assert "1 autre(s) cellule(s)" in page.locator("[data-extra]").inner_text()
    valider(page)
    p = enregistrer_et_lire(page, projet)
    apres = tableau(p, eid)
    assert p["reportingDate"] == "2026-07-31"
    lien = {b["bindingId"]: b for b in apres["bindings"]}
    for c in ("c1", "c2", "c3"):                                # référence fixe : inchangées, règle toujours relative
        cell = apres["content"]["rows"][0]["cells"][c]
        assert lien[cell["bindingId"]]["dateRule"] == {"kind": "offset", "n": 3, "unit": "months", "reference": "2026-06-30"}
        assert lien[cell["bindingId"]]["observation"] == {"requested": "2026-03-31", "observed": "2026-03-31"}
        assert cell == avant["content"]["rows"][0]["cells"][c]
        assert cell["value"] == valeur("ZZF01 XX", dt.date(2026, 3, 31))
    c1 = apres["content"]["rows"][1]["cells"]["c1"]             # suit le reporting : recalculée au 31/07
    assert c1["value"] == valeur("ZZF02 XX", dt.date(2026, 7, 31))
    assert lien[c1["bindingId"]]["seriesId"] == "fixture_fonds|ZZF02 XX|NAV" and lien[c1["bindingId"]]["dateRule"] == {"kind": "report"}
    assert lien[c1["bindingId"]]["observation"] == {"requested": "2026-07-31", "observed": "2026-07-31"}
    assert apres["content"]["rows"][1]["cells"]["c2"]["value"] == valeur("ZZF03 XX", dt.date(2026, 7, 31))
    page.locator("[data-ref=btnUndo]").click()                  # une seule opération : tout revient, reporting compris
    assert enregistrer_et_lire(page, projet)["reportingDate"] == "2026-08-31"


# -- TASK 17 / 23 : panne du DataLoader -------------------------------------------------------------------------------

@pytest.mark.skip(reason="P10-26 : ancienne étape Dates (choix rapide, date du reporting, répartition) remplacée par le POC n°19 ; équivalents dans test_p10_26_sidebar_dates*.py")
def test_panne_du_dataloader_sans_valeur_inventee(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T 2x6", "lignes": 2, "colonnes": 6}])
    eid = ids[0]
    initial, hist = valeurs_slide(page, eid), etat_historique(page)
    ouvrir_sidebar_clic_droit(page, eid)
    cellule(page, "L1C1").click()
    relier_et_choisir(page, "ZZPANNE XX")
    attendre_resultats(page)
    assert "DataLoader" in page.locator(".dm-tdp-date__res").inner_text()
    sidebar(page).locator("[data-act=preview]").click()
    page.wait_for_selector(".dm-workspace-cell--apercu-erreur")
    assert valeurs_slide(page, eid) == initial                  # cellule en erreur : valeur validée gardée, signalée
    sidebar(page).locator("[data-act=apply]").click()
    assert page.locator(".dm-tdp[data-step=dates]").count() == 1
    assert "DataLoader" in sidebar(page).locator(".dm-tdp-notice--danger").inner_text()
    sidebar(page).locator("[data-act=cancel]").click()
    assert valeurs_slide(page, eid) == initial and etat_historique(page) == hist


@pytest.mark.parametrize("largeur,hauteur", [(1366, 768), (1920, 1080)])
def test_petit_et_grand_ecran(ouvrir, largeur, hauteur):
    page, projet, ids = ouvrir([{"nom": "T 10x12", "lignes": 10, "colonnes": 12}])
    page.set_viewport_size({"width": largeur, "height": hauteur})
    ouvrir_sidebar_clic_droit(page, ids[0])
    corps = "() => { const b = document.querySelector('.dm-tdp-body'); return b.scrollWidth <= b.clientWidth + 1; }"
    page.wait_for_function(corps, timeout=3000)   # pas de défilement horizontal (après l'animation d'ouverture)
    assert page.locator(".dm-workspace-canvas").bounding_box()["width"] >= 360                # slide utilisable
    assert sidebar(page).locator(".dm-tdp-close").is_visible()
    axe(page, "row", 0).click()
    relier_et_choisir(page, "ZZF01 XX")
    attendre_resultats(page)
    page.wait_for_function(corps, timeout=3000)
    sidebar(page).locator("[data-act=apply]").scroll_into_view_if_needed()
    assert sidebar(page).locator("[data-act=apply]").is_visible()
