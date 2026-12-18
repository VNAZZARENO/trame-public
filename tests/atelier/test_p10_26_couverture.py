"""P10-26 — couverture : rétrocompatibilité des anciennes configurations « Répartition » (arbitrage du 20/11/2026 : commande abandonnée,
lecture et moteur conservés). Les règles sont produites par le VRAI moteur historique (DM.tableData.distribute, une date par colonne), les valeurs par
TD.resolve sur les vrais points du faux DataLoader ; puis tout se fait dans l'interface réelle (« Appliquer à »)."""
import datetime as dt

from test_phase5_sidebar_donnees import (  # noqa: F401
    trame, ouvrir, sidebar, cellule, ouvrir_sidebar_clic_droit, enregistrer_et_lire, tableau, valeur, fr, valeurs_slide)
from test_p10_26_sidebar_dates import horloge, attendre_lecture, valider

POSER = """async ([id, eid]) => {
  const TD = DeckMaker.tableData, p = await (await fetch('api/projets/' + id)).json();
  const e = p.slides[0].elements.find(x => x.elementId === eid);
  const cols = e.content.columns.map(c => c.columnKey);
  const cells = cols.map((c, i) => ({ id: 'r1|' + c, row: 0, col: i }));
  const rules = TD.distribute(cells, { kind: 'report' }, { mode: 'cols', step: 1, unit: 'months', order: 'desc' }).rules;   // ancien moteur
  e.bindings = [];
  for (const [i, c] of cols.entries()) {
    const sid = 'fixture_fonds|ZZF0' + (i + 1) + ' XX|NAV', rule = TD.cleanRule(rules['r1|' + c]);
    const pts = (await (await fetch('api/donnees/points?serie=' + encodeURIComponent(sid) + '&n=5000&periodicite=brute')).json()).points;
    const r = TD.resolve(rule, pts, { frequency: 'daily' });
    const bid = 'bnd-rep-' + i;
    e.bindings.push({ bindingId: bid, role: 'cell', label: 'ZZF0' + (i + 1), seriesId: sid, universeId: 'fixture_fonds', dateRule: rule, observation: { requested: r.requested, observed: r.observed } });
    e.content.rows[0].cells[c] = { value: r.value, bindingId: bid };
  }
  const res = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
  if (!res.ok) throw new Error(await res.text());
  return cols.map(c => rules['r1|' + c]); }"""


def test_configuration_repartie_relue_conservee_et_modifiable_par_appliquer_a(ouvrir):
    page, projet, ids = ouvrir([{"nom": "T", "lignes": 1, "colonnes": 6}])
    horloge(page)
    regles = page.evaluate(POSER, [projet, ids[0]])
    assert [r.get("n", 0) for r in regles] == [0, 1, 2, 3, 4, 5]                           # une date par colonne (0 à 5 mois)
    page.reload(); page.wait_for_selector(f"[data-dm-element-id='{ids[0]}'] td")
    avant = tableau(enregistrer_et_lire(page, projet), ids[0])
    ouvrir_sidebar_clic_droit(page, ids[0])
    cellule(page, "L1C1").click(); cellule(page, "L1C6").click(modifiers=["Shift"])
    sidebar(page).locator("[data-act=dates]").click(); page.wait_for_selector(".dm-ds [data-ds=perf]"); attendre_lecture(page)
    d = sidebar(page)
    # relecture : chaque règle répartie est un réglage propre (« Perso. ») ; valeurs identiques aux valeurs enregistrées
    assert d.locator("[data-ds=scope] option").first.inner_text() == "Réglage commun (1/6)"
    types = d.locator(".resultline .rtype").all_inner_texts()
    assert types.count("Perso.") == 5 and types.count("Commun") == 1
    attendus = [fr(valeur(f"ZZF0{i + 1} XX", dt.date.fromisoformat(b["observation"]["observed"]))) for i, b in enumerate(avant["bindings"])]
    assert [t.replace(" ", " ").replace("\xa0", " ") for t in d.locator(".resultline .rvalue").all_inner_texts()] == attendus
    # validation sans modification : règles, observations et valeurs strictement conservées (aucune perte de configuration)
    valider(page)
    apres = tableau(enregistrer_et_lire(page, projet), ids[0])
    assert [b["dateRule"] for b in apres["bindings"]] == [b["dateRule"] for b in avant["bindings"]]
    assert [b["observation"] for b in apres["bindings"]] == [b["observation"] for b in avant["bindings"]]
    assert apres["content"]["rows"][0]["cells"] == avant["content"]["rows"][0]["cells"]
    # modification par « Appliquer à » : réglage commun 1M pour la colonne 1 seulement ; les cinq autres gardent leur date
    ouvrir_sidebar_clic_droit(page, ids[0])
    cellule(page, "L1C1").click(); cellule(page, "L1C6").click(modifiers=["Shift"])
    sidebar(page).locator("[data-act=dates]").click(); page.wait_for_selector(".dm-ds [data-ds=perf]"); attendre_lecture(page)
    d.locator("[data-ds-preset='1m']").click(); attendre_lecture(page)
    valider(page)
    fin = tableau(enregistrer_et_lire(page, projet), ids[0])
    assert fin["bindings"][0]["dateRule"] == {"kind": "offset", "n": 1, "unit": "months"}
    assert [b["dateRule"] for b in fin["bindings"][1:]] == [b["dateRule"] for b in avant["bindings"][1:]]


def test_panne_apres_enregistrement_n_ecrase_jamais_la_performance(ouvrir):
    """Équivalent P10-26 de test_obsolete_return_and_failed_refresh_never_overwrite_saved_performance (ancien « essai de variation »)."""
    from test_phase5_sidebar_donnees import relier
    from test_p10_26_sidebar_dates import resultat
    page, projet, ids = ouvrir([{"nom": "T", "lignes": 1, "colonnes": 2}])
    horloge(page)
    ouvrir_sidebar_clic_droit(page, ids[0])
    cellule(page, "L1C1").click(); relier(page, "ZZF01 XX"); attendre_lecture(page)
    sidebar(page).locator(".dm-ds [data-ds-preset='1m']").click(); attendre_lecture(page)
    valider(page)
    saved = enregistrer_et_lire(page, projet)
    page.route("**/api/donnees/points?**", lambda route: route.fulfill(status=502, json={"detail": "Panne FICTIVE"}))
    ouvrir_sidebar_clic_droit(page, ids[0])
    cellule(page, "L1C1").click(); sidebar(page).locator("[data-act=dates]").click()
    page.wait_for_selector(".dm-ds [data-ds=perf]"); attendre_lecture(page)
    assert resultat(page) == "Non disponible" and "DataLoader" in sidebar(page).locator("[data-ds=warn]").inner_text()
    assert sidebar(page).locator("[data-act=apply]").is_disabled()
    sidebar(page).locator("[data-act=cancel]").click(); page.wait_for_selector(".dm-tdp[data-step=grid]")
    page.unroute("**/api/donnees/points?**")
    after = enregistrer_et_lire(page, projet)
    assert after["slides"] == saved["slides"]
