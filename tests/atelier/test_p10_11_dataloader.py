"""P10-11 â€” actualisation DataLoader rÃ©elle (faux DataLoader synthÃ©tique Ã  la frontiÃ¨re HTTP, vrais moteurs de liaison et de
relecture) : une observation (octobre) apparaÃ®t aprÃ¨s actualisation ; graduations intelligentes recalculÃ©es sur la derniÃ¨re
observation rÃ©ellement prÃ©sente, limites manuelles jamais dÃ©placÃ©es, Ã©chelle d'un ancien graphique inchangÃ©e, identitÃ© des sÃ©ries
conservÃ©e. DonnÃ©es synthÃ©tiques uniquement (aucun accÃ¨s Bloomberg Live ni donnÃ©e de production)."""
import calendar
import json
import threading

import pytest

from test_panneau_donnees import (_FauxDataLoader, _lancer_trame, ServeurLocal, atelier, ouvrir_donnees, remplacer, choisir,  # noqa: F401
                                  valider, projet_serveur)
from test_p10_01_d9a_dataloader import ajouter, enregistrer, graphe_de

SERIE = "fixture_actions|ZZAP XX|PX_LAST"
ETAT = {"dernier_mois": 9, "dates": None}


class _FauxMensuel(_FauxDataLoader):
    """MÃªme faux DataLoader, mais /series publie des fins de mois 2026-01 â€¦ 2026-(dernier_mois) : le test Â« publie Â» octobre."""

    def do_GET(self):
        if "/series" not in self.path:
            return super().do_GET()
        mois = range(1, ETAT["dernier_mois"] + 1)
        dates = ETAT["dates"] or [f"2026-{m:02d}-{calendar.monthrange(2026, m)[1]:02d}" for m in mois]
        valeurs = [float(int(d[5:7]) * 100 + int(d[8:])) for d in dates] if ETAT["dates"] else [float(10 + m) for m in mois]   # valeur = mmjj (association vérifiable)
        corps = json.dumps({"dates": dates, "tickers": ["ZZAP XX"], "ZZAP XX": valeurs}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(corps)


@pytest.fixture(scope="module")
def trame(tmp_path_factory):
    from trame import donnees
    faux = ServeurLocal(("127.0.0.1", 0), _FauxMensuel)
    threading.Thread(target=faux.serve_forever, daemon=True).start()
    serveur, adresse = _lancer_trame(tmp_path_factory.mktemp("trame_p1011"), f"http://127.0.0.1:{faux.server_address[1]}/api")
    yield adresse
    serveur.should_exit = True
    faux.shutdown()
    donnees.vider_cache()


def actualiser(page, ids):
    from trame import donnees
    donnees.vider_cache()   # le serveur Trame relit le faux DataLoader
    page.reload()           # et le navigateur aussi (aucun cache de lecture conservé)
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id] svg")
    ouvrir_donnees(page, ids["graphe"])
    remplacer(page, 0)
    choisir(page, "ZZAP XX", SERIE)
    valider(page)
    return graphe_de(enregistrer(page, ids), ids["graphe"])


def nouvelle_fin(page, ids, iso):
    """La règle de dates de la liaison (6 observations finissant à `reference`) avance : équivaut à choisir une nouvelle date de fin
    dans la page Dates ; l'actualisation relit alors le faux DataLoader (qui a publié l'observation suivante)."""
    ajouter(page, ids, "const g = p.slides.flatMap(s => s.elements).find(e => e.kind === 'chart'); g.bindings[0].dateRule.reference = '%s';" % iso)


def x_ticks(page, eid):
    return page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] [data-dm-ticks=x] text`)].map(t => t.textContent)", eid)


def xs(g):
    return [p["x"] for p in g["content"]["series"][0]["cachedPoints"]]


def test_octobre_ajoute_graduations_intelligentes_recalculees_limites_manuelles_respectees(atelier):  # noqa: F811
    page, ids = atelier
    ETAT["dernier_mois"] = 9
    g0 = actualiser(page, ids)
    assert xs(g0) == ["2026-04-30", "2026-05-31", "2026-06-30", "2026-07-31", "2026-08-31", "2026-09-30"]   # fenêtre de lecture par défaut : 6 observations
    cle, couleur = g0["content"]["series"][0]["seriesKey"], g0["style"]["seriesStyles"][g0["content"]["series"][0]["seriesKey"]]["color"]
    ajouter(page, ids, """const g = p.slides.flatMap(s => s.elements).find(e => e.kind === 'chart');
      g.style.axisX = { show: true, title: null, format: { kind: 'date', decimals: 0, currency: null }, labelFormat: 'day', timeScale: 'time',
        ticks: { mode: 'smart', keepLast: true, majorStep: 2, majorUnit: 'months' } };""")
    ticks = x_ticks(page, ids["graphe"])
    assert ticks[-1] == "30/09/2026" and "31/07/2026" in ticks and "31/05/2026" in ticks and "30/04/2026" not in ticks, ticks
    # octobre publié par le DataLoader : l'actualisation lit la fenêtre suivante ; graduations ré-ancrées sur 31/10
    ETAT["dernier_mois"] = 10
    nouvelle_fin(page, ids, "2026-10-31")
    g1 = actualiser(page, ids)
    assert xs(g1) == xs(g0)[1:] + ["2026-10-31"]                                   # observations lues telles quelles, rien d'inventé
    assert [s["seriesKey"] for s in g1["content"]["series"]] == [cle] and g1["style"]["seriesStyles"][cle]["color"] == couleur
    assert g1["style"]["axisX"]["timeScale"] == "time" and g1["style"]["axisX"]["ticks"]["mode"] == "smart"   # réglages conservés
    ticks = x_ticks(page, ids["graphe"])
    assert ticks[-1] == "31/10/2026" and "31/08/2026" in ticks and "30/06/2026" in ticks and "30/09/2026" not in ticks, ticks
    # limite manuelle : jamais dÃ©placÃ©e par une nouvelle observation (octobre masquÃ© Ã  l'affichage, conservÃ© dans les donnÃ©es)
    ajouter(page, ids, """const g = p.slides.flatMap(s => s.elements).find(e => e.kind === 'chart'); g.style.axisX.max = '2026-09-30';""")
    ETAT["dernier_mois"] = 11
    nouvelle_fin(page, ids, "2026-11-30")
    g2 = actualiser(page, ids)
    assert xs(g2)[-2:] == ["2026-10-31", "2026-11-30"] and xs(g2)[0] == "2026-06-30" and g2["style"]["axisX"]["max"] == "2026-09-30"
    ticks = x_ticks(page, ids["graphe"])
    assert ticks[-1] == "30/09/2026" and not any(t.endswith("/10/2026") or t.endswith("/11/2026") for t in ticks), ticks
    assert not any(t.endswith("/2026") and t[3:5] > "11" for t in ticks)           # aucune date inventée (ni date du jour)
    # persistance : F5 et relecture serveur identiques
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id] svg")
    assert graphe_de(projet_serveur(page, ids), ids["graphe"])["style"]["axisX"] == g2["style"]["axisX"]
    assert x_ticks(page, ids["graphe"])[-1] == "30/09/2026"


def test_ancien_graphique_garde_son_echelle_apres_actualisation(atelier):  # noqa: F811
    page, ids = atelier
    ETAT["dernier_mois"] = 9
    actualiser(page, ids)
    ajouter(page, ids, """const g = p.slides.flatMap(s => s.elements).find(e => e.kind === 'chart');
      g.style.axisX = { show: true, title: null, format: { kind: 'date', decimals: 0, currency: null } };""")
    avant = graphe_de(projet_serveur(page, ids), ids["graphe"])["style"]["axisX"]
    assert "timeScale" not in avant and "ticks" not in avant
    ETAT["dernier_mois"] = 10
    nouvelle_fin(page, ids, "2026-10-31")
    g = actualiser(page, ids)
    assert xs(g)[-1] == "2026-10-31" and g["style"]["axisX"] == avant      # clé absente = échelle historique, jamais ajoutée
    ETAT["dernier_mois"] = 9



def test_d2_d4_dates_irregulieres_actualisation_ordre_association_limites_et_f5(atelier):  # noqa: F811
    import datetime as dt
    page, ids = atelier
    irreguliere = ["2026-01-05", "2026-01-06", "2026-02-27", "2026-03-31", "2026-04-02", "2026-04-30", "2026-05-29", "2026-06-02"]
    ETAT["dernier_mois"], ETAT["dates"] = 9, irreguliere[:6]
    try:
        actualiser(page, ids)
        ajouter(page, ids, """const g = p.slides.flatMap(s => s.elements).find(e => e.kind === 'chart');
          g.style.axisX = { show: true, title: null, format: { kind: 'date', decimals: 0, currency: null }, labelFormat: 'day', timeScale: 'time',
            ticks: { mode: 'classic' }, min: '2026-01-01' };""")
        ETAT["dates"] = irreguliere                                                        # deux nouvelles observations (publiées par le faux DataLoader)
        nouvelle_fin(page, ids, "2026-06-02")
        g = actualiser(page, ids)
        pairs = [(p["x"], p["y"]) for p in g["content"]["series"][0]["cachedPoints"]]
        assert len(pairs) >= 5 and {x for x, _ in pairs} <= set(irreguliere) and "2026-06-02" in {x for x, _ in pairs}, pairs   # observations réellement lues
        assert all(y == int(x[5:7]) * 100 + int(x[8:]) for x, y in pairs), pairs        # chaque valeur reste associée à SA date, rien d'inventé
        assert g["style"]["axisX"]["timeScale"] == "time" and g["style"]["axisX"]["min"] == "2026-01-01"   # mode et limite conservés
        trace = page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg path[data-chart-part=series][fill=none]`)].map(p => (p.getAttribute('d').match(/-?[0-9.]+ -?[0-9.]+/g) || []).map(s => +s.split(' ')[0]))", ids["graphe"])
        assert trace and all(a <= b + 1e-9 for t in trace for a, b in zip(t, t[1:]))      # tracé chronologique
        cx = trace[0]
        jours = [dt.date.fromisoformat(x).toordinal() for x, _ in pairs]
        assert len(cx) == len(pairs)
        for c, j in zip(cx, jours):                                                      # positions proportionnelles aux vrais jours
            assert abs((c - cx[0]) / (cx[-1] - cx[0]) - (j - jours[0]) / (jours[-1] - jours[0])) < 1e-3, (cx, jours)
        # D9 : étiquette « dernier point uniquement » sur la dernière observation actualisée (la plus récente), pas sur le dernier indice stocké
        ajouter(page, ids, """const g = p.slides.flatMap(s => s.elements).find(e => e.kind === 'chart'); g.style.dataLabels = { show: true, lastPointOnly: true, position: 'above' };""")
        lab = page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg text.dm-workspace-chart__datalabel`)].map(t => [+t.getAttribute('x'), t.textContent])", ids["graphe"])
        trace2 = page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg path[data-chart-part=series][fill=none]`)].map(p => (p.getAttribute('d').match(/-?[0-9.]+ -?[0-9.]+/g) || []).map(s => +s.split(' ')[0]))", ids["graphe"])
        assert len(lab) == 1 and abs(lab[0][0] - max(trace2[0])) < 0.6 and lab[0][1].startswith("6"), (lab, trace2)   # 06-02 → valeur 602
        page.reload()
        page.wait_for_selector(".dm-workspace-slide [data-dm-element-id] svg")
        assert graphe_de(projet_serveur(page, ids), ids["graphe"])["style"]["axisX"] == g["style"]["axisX"]    # F5
    finally:
        ETAT["dates"] = None
