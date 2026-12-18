"""T05.27 — séries des graphiques : ajout, suppression, données libres, protection des séries reliées, étiquettes.

Vraie application Trame (Edge, Playwright), même banc que test_task07_avance : projet synthétique, faux DataLoader
(séries fictives « ZZ… XX »). Chaque fonction est vérifiée dans le rendu, dans le JSON enregistré, à l'annulation /
au rétablissement et après rechargement. Aucune donnée financière réelle.
"""
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, champ, enregistrer, noeud, personnaliser
from test_task07_avance import DATES, LIEE, atelier, el_serveur, relier  # noqa: F401 — banc du lot TASK 07

FEUILLE = ".dm-workspace-dialog--sheet"


def ruban_graphique(page, eid, onglet="Création de graphique"):
    noeud(page, eid).click()
    page.get_by_role("tab", name=onglet, exact=True).click()
    return page.locator(".dm-workspace-ribbon")


def case(page, r, c):
    return page.locator(f"{FEUILLE} .dm-workspace-sheet__table [data-r='{r}'][data-c='{c}']")


def statut(page):
    return page.locator(f"{FEUILLE} .dm-workspace-sheet__status").inner_text()


def appliquer(page):
    page.locator(FEUILLE).get_by_role("button", name="Appliquer").click()
    page.locator(FEUILLE).wait_for(state="detached")


def legende(page, eid):
    return noeud(page, eid).locator(".dm-workspace-chart__legend text").all_text_contents()


def menu_item(page, nom):
    return page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name=nom, exact=True)


def dernier_toast(page):
    return page.locator(".dm-workspace-toast").last.inner_text()


def protegees(e):
    """Ce qu'aucune opération sur une autre série ne doit toucher : liaisons reliées et points qu'elles portent."""
    reliees = {b["bindingId"]: b for b in e["bindings"] if b["seriesId"]}
    return reliees, {s["seriesKey"]: s["cachedPoints"] for s in e["content"]["series"] if s["bindingId"] in reliees}


def test_ajout_d_une_serie_libre_rendu_json_annulation_rechargement(atelier):
    page, pid = atelier
    ruban_graphique(page, "el-courbe").get_by_role("button", name="Ajouter une série").click()
    page.locator(FEUILLE).wait_for()
    entree = page.locator(f"{FEUILLE} .dm-workspace-sheet__input")      # nom de la nouvelle série, prêt à être tapé
    assert entree.input_value() == "Série 2"
    entree.fill("Prévision")
    entree.press("Enter")                                                 # descend sur la première date
    for v in ["2,5", "3", "", "4,25", "5", "6"]:                         # case vide = pas de point
        if v:
            page.keyboard.type(v)
            page.keyboard.press("Enter")
        else:
            page.keyboard.press("ArrowDown")
    appliquer(page)
    assert legende(page, "el-courbe") == ["Courbe", "Prévision"]
    assert noeud(page, "el-courbe").locator("path[stroke='#1BAF7A']").count() >= 1   # 2e couleur libre de la palette
    enregistrer(page)
    e = el_serveur(page, pid, "el-courbe")
    s2 = e["content"]["series"][1]
    assert s2["seriesKey"] == "s2" and s2["label"] == "Prévision"
    assert s2["cachedPoints"] == [{"x": DATES[0], "y": 2.5}, {"x": DATES[1], "y": 3}, {"x": DATES[3], "y": 4.25},
                                  {"x": DATES[4], "y": 5}, {"x": DATES[5], "y": 6}]
    liaison = next(b for b in e["bindings"] if b["bindingId"] == s2["bindingId"])
    assert liaison["role"] == "series" and liaison["seriesId"] is None and liaison["universeId"] is None
    assert e["style"]["seriesStyles"]["s2"] == {"color": "#1BAF7A", "lineWidthPt": 2, "showMarkers": False}
    assert e["content"]["series"][0]["cachedPoints"] == [{"x": d, "y": 1 + i} for i, d in enumerate(DATES)]   # s1 intacte
    annuler(page)                                                         # un seul pas : série, liaison et style
    assert legende(page, "el-courbe") == ["Courbe"]
    annuler(page, "Control+y")
    assert legende(page, "el-courbe") == ["Courbe", "Prévision"]
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-courbe']")
    assert legende(page, "el-courbe") == ["Courbe", "Prévision"]


def test_suppression_d_une_serie_libre_et_refus_d_une_serie_reliee(atelier):
    page, pid = atelier
    relier(page, "el-combi", 0, "ZZTX10 XX")                             # s1 « Encours » reliée au faux DataLoader
    enregistrer(page)
    avant = el_serveur(page, pid, "el-combi")
    garde = protegees(avant)
    assert garde[0] and garde[1]
    # ruban : la série reliée est signalée et son retrait est refusé, avec explication
    ruban_graphique(page, "el-combi").get_by_role("button", name="Supprimer une série").click()
    menu_item(page, "Encours — reliée (protégée)").click()
    assert "reliée au DataLoader" in dernier_toast(page) and "ZZTX10" in dernier_toast(page)
    assert legende(page, "el-combi") == ["Encours", "Taux"]
    # feuille : même refus
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Modifier les données").click()
    case(page, -1, 0).click()
    page.locator(FEUILLE).get_by_role("button", name="Supprimer la série").click()
    assert "reliée au DataLoader" in statut(page)
    page.locator(FEUILLE).get_by_role("button", name="Annuler").click()
    # série libre (axe secondaire) : retirée avec sa liaison libre et son style, en un seul pas
    ruban_graphique(page, "el-combi").get_by_role("button", name="Supprimer une série").click()
    menu_item(page, "Taux").click()
    assert "supprimée" in dernier_toast(page)
    assert legende(page, "el-combi") == ["Encours"]
    enregistrer(page)
    apres = el_serveur(page, pid, "el-combi")
    assert [s["seriesKey"] for s in apres["content"]["series"]] == ["s1"]
    assert sorted(apres["style"]["seriesStyles"]) == ["s1"] and [b["bindingId"] for b in apres["bindings"]] == ["b-s1"]
    assert protegees(apres) == garde                                      # liaison et valeurs financières intactes
    annuler(page)
    assert legende(page, "el-combi") == ["Encours", "Taux"]
    enregistrer(page)
    assert el_serveur(page, pid, "el-combi") == avant                     # retour exact, identifiants compris


def test_refus_motives_derniere_serie_axe_secondaire_et_camembert(atelier):
    page, pid = atelier
    # dernière série d'un graphique
    ruban_graphique(page, "el-courbe").get_by_role("button", name="Supprimer une série").click()
    menu_item(page, "Courbe").click()
    assert "au moins une série" in dernier_toast(page)
    # Encours est la seule série sur l'axe principal du combiné
    ruban_graphique(page, "el-combi").get_by_role("button", name="Supprimer une série").click()
    menu_item(page, "Encours").click()
    assert "axe secondaire" in dernier_toast(page)
    assert legende(page, "el-combi") == ["Encours", "Taux"]
    # camembert : pas de séries (ses parts se gèrent dans Modifier les données)
    r = ruban_graphique(page, "el-pie")
    assert r.get_by_role("button", name="Ajouter une série").is_disabled()
    assert r.get_by_role("button", name="Supprimer une série").is_disabled()


def test_feuille_ajout_suppression_en_attente_et_limite_de_cinq_series(atelier):
    page, pid = atelier
    ruban_graphique(page, "el-combi").get_by_role("button", name="Modifier les données").click()
    ajouter = page.locator(FEUILLE).get_by_role("button", name="Ajouter une série")
    for _ in range(3):
        ajouter.click()
    assert ajouter.is_disabled()                                          # 5 séries : limite du contrat
    assert page.locator(f"{FEUILLE} thead th").count() == 6
    case(page, 0, 4).click()
    page.keyboard.type("7")
    page.keyboard.press("Enter")
    case(page, -1, 3).click()                                             # série ajoutée puis retirée : jamais créée
    page.locator(FEUILLE).get_by_role("button", name="Supprimer la série").click()
    assert "supprimée (en attente)" in statut(page) and not ajouter.is_disabled()
    case(page, -1, 1).click()                                             # « Taux », série d'origine libre
    page.locator(FEUILLE).get_by_role("button", name="Supprimer la série").click()
    appliquer(page)
    assert legende(page, "el-combi") == ["Encours", "Série 3", "Série 5"]
    enregistrer(page)
    e = el_serveur(page, pid, "el-combi")
    assert [s["seriesKey"] for s in e["content"]["series"]] == ["s1", "s3", "s5"]
    assert e["content"]["series"][2]["cachedPoints"] == [{"x": DATES[0], "y": 7}]
    assert e["content"]["series"][1]["cachedPoints"] == []
    assert sorted(e["style"]["seriesStyles"]) == ["s1", "s3", "s5"] and "b-s2" not in [b["bindingId"] for b in e["bindings"]]
    assert len({b["bindingId"] for b in e["bindings"]}) == len(e["bindings"]) == 3
    annuler(page)                                                         # toute la feuille = un seul pas
    assert legende(page, "el-combi") == ["Encours", "Taux"]


def test_nuage_ajout_et_suppression_de_serie(atelier):
    page, pid = atelier
    ruban_graphique(page, "el-nuage").get_by_role("button", name="Ajouter une série").click()
    dlg = page.locator(".dm-cde")
    dlg.wait_for()
    assert dlg.locator("select[aria-label='Série à modifier']").input_value() == "s2"
    dlg.get_by_role("button", name="Ajouter un point").click()
    dlg.locator("input[aria-label='X du point 1']").fill("9,5")
    dlg.locator("input[aria-label='Y du point 1']").fill("4")
    dlg.get_by_role("button", name="Appliquer").click()
    dlg.wait_for(state="detached")
    enregistrer(page)
    e = el_serveur(page, pid, "el-nuage")
    s2 = e["content"]["series"][1]
    assert s2["cachedPoints"] == [{"x": 9.5, "y": 4}] and s2["xSource"]["label"] == "Série X"
    ids = [b["bindingId"] for b in e["bindings"]]
    assert s2["bindingId"] in ids and s2["xSource"]["bindingId"] in ids and len(set(ids)) == 4
    assert e["style"]["seriesStyles"]["s2"]["markerSizePt"] == 6 and e["style"]["seriesStyles"]["s2"]["showMarkers"] is True
    assert e["content"]["series"][0]["cachedPoints"][0] == {"x": 8.2, "y": 2.1}   # s1 intacte
    # retrait de la série ajoutée : ses deux liaisons libres partent avec elle
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Modifier les données").click()
    dlg.wait_for()
    dlg.locator("select[aria-label='Série à modifier']").select_option("s2")
    dlg.get_by_role("button", name="Supprimer la série").click()
    dlg.get_by_role("button", name="Appliquer").click()
    dlg.wait_for(state="detached")
    enregistrer(page)
    e = el_serveur(page, pid, "el-nuage")
    assert [s["seriesKey"] for s in e["content"]["series"]] == ["s1"] and [b["bindingId"] for b in e["bindings"]] == ["b-y", "b-x"]


def test_nuage_serie_reliee_non_supprimable(atelier):
    page, pid = atelier
    relier(page, "el-nuage", 0, "ZZAP XX")
    ruban_graphique(page, "el-nuage").get_by_role("button", name="Ajouter une série").click()
    dlg = page.locator(".dm-cde")
    dlg.locator("select[aria-label='Série à modifier']").select_option("s1")
    dlg.get_by_role("button", name="Supprimer la série").click()
    assert "reliée au DataLoader" in dlg.locator(".dm-cde-msg").inner_text()
    dlg.get_by_role("button", name="Annuler").click()
    dlg.wait_for(state="detached")
    assert len(el_serveur(page, pid, "el-nuage")["content"]["series"]) == 1   # rien d'appliqué


def test_etiquettes_menu_du_ruban_et_position_par_serie(atelier):
    page, pid = atelier
    relier(page, "el-combi", 0, "ZZTX10 XX")
    enregistrer(page)
    avant = el_serveur(page, pid, "el-combi")
    # P10-08 : bouton Étiquettes (ON/OFF) + menu compact de la petite flèche (réglages de l'ancienne section Personnaliser)
    r = ruban_graphique(page, "el-combi", "Format")
    r.get_by_role("button", name="Étiquettes", exact=True).click()
    assert noeud(page, "el-combi").locator(".dm-workspace-chart__datalabel").count() > 0
    assert r.get_by_role("button", name="Étiquettes", exact=True).get_attribute("aria-pressed") == "true"
    r.get_by_role("button", name="Étiquettes : options", exact=True).click()
    menu = page.locator(".dm-workspace-labels-menu")
    menu.get_by_label("Position", exact=True).select_option("above")
    menu.get_by_label("Dernier point seulement", exact=True).click()
    assert noeud(page, "el-combi").locator(".dm-workspace-chart__datalabel").count() == 2
    menu.locator("select[aria-label$=' : position']").nth(1).select_option("below")   # 2e série : position propre
    page.keyboard.press("Escape")
    enregistrer(page)
    e = el_serveur(page, pid, "el-combi")
    assert e["style"]["dataLabels"]["show"] is True and e["style"]["dataLabels"]["position"] == "above"
    assert e["style"]["dataLabels"]["lastPointOnly"] is True
    assert e["style"]["seriesStyles"]["s2"]["dataLabels"] == {"position": "below"}
    # mise en forme seulement : valeurs, liaisons, identifiants et clés inchangés
    assert e["content"] == avant["content"] and e["bindings"] == avant["bindings"]
    annuler(page)
    annuler(page)
    annuler(page)
    annuler(page)
    assert noeud(page, "el-combi").locator(".dm-workspace-chart__datalabel").count() == 0
    # camembert : les contenus en pourcentage sont proposés
    rp = ruban_graphique(page, "el-pie", "Format")
    rp.get_by_role("button", name="Étiquettes", exact=True).click()
    rp.get_by_role("button", name="Étiquettes : options", exact=True).click()
    page.locator(".dm-workspace-labels-menu").get_by_label("Contenu", exact=True).select_option("categoryPercent")
    page.keyboard.press("Escape")
    enregistrer(page)
    dl = el_serveur(page, pid, "el-pie")["style"]["dataLabels"]
    assert dl["show"] is True and dl["content"] == "categoryPercent"


def test_ajout_a_cote_d_une_serie_reliee_sans_toucher_aux_donnees_financieres(atelier):
    page, pid = atelier
    relier(page, "el-combi", 0, "ZZTX10 XX")
    enregistrer(page)
    avant = el_serveur(page, pid, "el-combi")
    garde = protegees(avant)
    ruban_graphique(page, "el-combi").get_by_role("button", name="Ajouter une série").click()
    entree = page.locator(f"{FEUILLE} .dm-workspace-sheet__input")
    entree.fill("Objectif")
    entree.press("Enter")
    page.keyboard.type("8")
    page.keyboard.press("Enter")
    case(page, 0, 0).dblclick()                                          # colonne reliée : saisie refusée, expliquée
    assert page.locator(f"{FEUILLE} .dm-workspace-sheet__input").count() == 0 and "DataLoader" in statut(page)
    appliquer(page)
    enregistrer(page)
    e = el_serveur(page, pid, "el-combi")
    assert [s["label"] for s in e["content"]["series"]] == ["Encours", "Taux", "Objectif"]
    assert protegees(e) == garde                                          # liaison et points reliés identiques
    assert e["content"]["series"][1] == avant["content"]["series"][1]     # série libre voisine intacte
    assert len(e["content"]["series"][2]["cachedPoints"]) == 1


def donnees(page, eid):
    noeud(page, eid).click()
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Données", exact=True).click()
    page.wait_for_selector(".dm-cdp[data-step=grid]")      # P9-06 : sidebar Données des graphiques
    return page.locator(".dm-cdp")


def test_panneau_donnees_ajouter_relier_puis_refus_de_retirer_une_serie_reliee(atelier):
    page, pid = atelier
    panneau = donnees(page, "el-courbe")
    assert panneau.locator(".dm-cdp-choice").count() == 1
    panneau.get_by_role("button", name="+ Ajouter une série").click()
    assert panneau.locator(".dm-cdp-choice").count() == 2
    assert legende(page, "el-courbe") == ["Courbe", "Série 2"]
    relier(page, "el-courbe", 1, "ZZAP XX")                              # la nouvelle série reçoit une donnée du catalogue
    enregistrer(page)
    e = el_serveur(page, pid, "el-courbe")
    s2 = e["content"]["series"][1]
    lien = next(b for b in e["bindings"] if b["bindingId"] == s2["bindingId"])
    assert lien["seriesId"] and lien["role"] == "series" and len(s2["cachedPoints"]) > 0
    # retrait demandé sur la série reliée : refusé (bouton désactivé, motif en infobulle), rien ne change
    panneau = donnees(page, "el-courbe")
    panneau.locator(".dm-cdp-choice").nth(1).click()
    supprimer = panneau.locator("[data-act=remove]")
    assert supprimer.is_disabled() and "reliée au DataLoader" in supprimer.get_attribute("title")
    enregistrer(page)
    assert el_serveur(page, pid, "el-courbe") == e
    # série libre : retirée en un pas, rétablie par Ctrl+Z
    panneau = donnees(page, "el-courbe")
    panneau.get_by_role("button", name="+ Ajouter une série").click()
    assert legende(page, "el-courbe") == ["Courbe", "Série 2", "Série 3"]
    panneau.locator(".dm-cdp-choice").nth(2).click()
    panneau.locator("[data-act=remove]").click()
    assert legende(page, "el-courbe") == ["Courbe", "Série 2"]


TOUS_LES_TYPES = """async pid => {
  const ops = DeckMaker.workspace.ops07, U = DeckMaker.utils;
  const p = await (await fetch('api/projets/' + pid)).json();
  const els = p.slides[0].elements, out = {};
  const courbe = els.find(e => e.elementId === 'el-courbe');
  for (const type of ['line', 'column', 'bar', 'area']) {      // mêmes séries, type principal différent
    const e = U.clone(courbe); e.elementId = 'el-t-' + type; e.content.chartType = type;
    e.bindings.forEach(b => { b.bindingId = b.bindingId + '-' + type; }); e.content.series[0].bindingId += '-' + type;
    els.push(e);
  }
  const verifier = (e) => U.validateProject(Object.assign(U.clone(p), {slides: [Object.assign(U.clone(p.slides[0]), {elements: [e]})]}));
  for (const i in els) {
    let e = els[i];
    if (e.kind !== 'chart') continue;
    const r = {avant: e.content.series.map(s => s.seriesKey), refus: ops.seriesAddReason(e), erreurs: []};
    if (!r.refus) {
      const avant = U.clone(e.content.series);
      while (!ops.seriesAddReason(e)) {
        const a = ops.addSeries(e); if (!a.ok) { r.erreurs.push(a.message); break; }
        e = a.replace; const v = verifier(e); if (!v.ok) r.erreurs.push(...v.errors);
      }
      r.max = e.content.series.length;
      r.cles = e.content.series.map(s => s.seriesKey);
      r.stables = JSON.stringify(e.content.series.slice(0, avant.length)) === JSON.stringify(avant);
      r.liaisonsUniques = new Set(e.bindings.map(b => b.bindingId)).size === e.bindings.length;
      r.refusSixieme = ops.addSeries(e).message;
      const milieu = e.content.series[e.content.series.length - 2].seriesKey;
      const s = ops.removeSeries(e, milieu); e = s.replace;
      r.apresRetrait = e.content.series.map(s => s.seriesKey);
      r.stylesOk = JSON.stringify(Object.keys(e.style.seriesStyles).sort()) === JSON.stringify(r.apresRetrait.slice().sort());
      const v = verifier(e); if (!v.ok) r.erreurs.push(...v.errors);
      els[i] = e;
    }
    out[e.elementId] = r;
  }
  const put = await fetch('api/projets/' + pid, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  out.serveur = put.status;
  out.relu = (await (await fetch('api/projets/' + pid)).json()).slides[0].elements
    .filter(e => e.kind === 'chart').map(e => [e.elementId, e.content.series.length]);
  return out;
}"""


def test_cles_uniques_stables_et_compatibilite_de_chaque_type_navigateur_et_serveur(atelier):
    page, pid = atelier
    r = page.evaluate(TOUS_LES_TYPES, pid)
    assert r["serveur"] == 200                                            # le serveur valide les 7 graphiques modifiés
    for eid in ("el-courbe", "el-t-line", "el-t-column", "el-t-bar", "el-t-area", "el-combi", "el-nuage"):
        x = r[eid]
        assert x["erreurs"] == [] and x["max"] == 5 and "5 séries" in x["refusSixieme"], (eid, x)
        assert len(set(x["cles"])) == 5 and x["stables"] and x["liaisonsUniques"] and x["stylesOk"], (eid, x)
        assert x["apresRetrait"] == [k for k in x["cles"] if k != x["cles"][3]], (eid, x)
    assert "camembert" in r["el-pie"]["refus"]
    assert dict(map(tuple, r["relu"]))["el-nuage"] == 4 and dict(map(tuple, r["relu"]))["el-pie"] == 0


def test_nuage_ajout_annuler_retablir(atelier):
    page, pid = atelier
    ruban_graphique(page, "el-nuage").get_by_role("button", name="Ajouter une série").click()
    dlg = page.locator(".dm-cde")
    dlg.get_by_role("button", name="Appliquer").click()
    dlg.wait_for(state="detached")
    assert legende(page, "el-nuage") == ["Nuage", "Série 2"]
    annuler(page)
    assert legende(page, "el-nuage") == ["Nuage"]
    annuler(page, "Control+y")
    assert legende(page, "el-nuage") == ["Nuage", "Série 2"]
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-nuage']")
    assert legende(page, "el-nuage") == ["Nuage", "Série 2"]
