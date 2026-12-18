"""P10-16 (clôture) — panneau latéral « Mes thèmes » du POC n° 15 dans la VRAIE application TRAME (serveur isolé, vrais boutons et champs) :
liste visuelle par type, compteur, recherche, Nouveau thème, chargement protégé, Dupliquer (copie indépendante), Renommer (identifiant conservé),
Supprimer (confirmation V99), protections asynchrones, F5. Catalogues et présentation synthétiques."""
import copy
import json

from playwright.sync_api import expect

from test_p10_15_themes_graphiques import DLG, catalogue, champ, ouvrir, journal  # noqa: F401
from test_p10_15_micropatch_d1_d4 import recharger  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_personnalisation import atelier  # noqa: F401
from test_p6_batch02_textes import capture

TAB_A = {"id": "tab-a", "name": "Reporting marine", "zebra": True, "headerBackground": "#1D4274", "headerColor": "#FFFFFF", "bodyBackground": "#DDEEFF",
         "bodyBandBackground": "#EEF4FF", "bodyColor": "#101828", "fontSizePt": 12,
         "cells": [{"background": "#FFEEDD", "bold": True}] + [{} for _ in range(28)] + [{"borders": {"top": {"widthPt": 2, "dash": "solid", "color": "#AA0000"}}}]}
TAB_B = {"id": "tab-b", "name": "Thème été 2026 😀", "zebra": False, "headerBackground": "#FFFFFF", "headerColor": "#000000", "bodyBackground": "#FFFFFF",
         "bodyBandBackground": "#FFFFFF", "bodyColor": "#000000"}
TAB_LONG = dict(TAB_B, id="tab-long", name="Nom volontairement très long pour vérifier la lisibilité du panneau")
GR_A = {"id": "gr-a", "name": "Graphique bleu", "style": {"palette": ["#112233", "#445566"], "titleStyle": {"fontSizePt": 18},
                                                       "gridlines": {"value": {"color": "#AA0000", "widthPt": 2, "dash": "dash"}}, "gapWidthPct": 80}}
GR_B = {"id": "gr-b", "name": "Graphique rouge", "style": {"palette": ["#AA0000"]}}


def th(page, k):
    return page.locator(f"{DLG} [data-dm-th='{k}']")


def lib_item(page, tid):
    return page.locator(f"{DLG} [data-dm-th=lib-item][data-id='{tid}']")


def noms_liste(page):
    return [n.inner_text().split("\n")[0] for n in page.locator(f"{DLG} [data-dm-th=lib-item]").all()]


def decision(page):
    return page.get_by_role("alertdialog")


def preparer(page, ids, themes=(TAB_A, TAB_B), graphiques=(GR_A, GR_B)):
    cat = catalogue(page)
    cat["themes"], cat["chartThemes"] = [copy.deepcopy(t) for t in themes], [copy.deepcopy(t) for t in graphiques]
    ok = page.evaluate("async c => (await fetch('api/themes', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ catalog: c, base: c.revision }) })).ok", cat)
    assert ok, "catalogue synthétique refusé par le serveur"
    recharger(page, ids)


def instantane(page, ids):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", ids["projet"])


def test_panneau_present_deux_onglets_liste_compteur_actions(atelier):  # noqa: F811
    page, ids = atelier
    preparer(page, ids, themes=(TAB_A, TAB_B, TAB_LONG))
    ouvrir(page, ids)
    lib = th(page, "lib")
    expect(lib).to_be_visible()
    expect(lib).to_contain_text("Mes thèmes")
    assert th(page, "lib-search").get_attribute("placeholder") == "Rechercher…"
    assert th(page, "lib-new").inner_text().strip().endswith("Nouveau thème")
    expect(th(page, "lib-count")).to_have_text("2")                                                                    # catalogue chargé (asynchrone)
    assert noms_liste(page) == ["Graphique bleu", "Graphique rouge"]     # onglet Graphiques : thèmes graphiques triés
    assert lib_item(page, "gr-a").locator(".dm-themeedit__libswatch").count() == 2                                     # couleurs enregistrées
    for k in ("lib-duplicate", "lib-rename", "lib-remove"):
        expect(th(page, k)).to_be_disabled()                                                                         # aucun thème sélectionné
    assert page.locator(f"{DLG} select").locator("visible=true").count() == 0                                          # sélecteurs remplacés par le panneau
    capture(page, "mes-themes-graphiques")
    th(page, "tab-table").click()
    assert th(page, "lib-count").inner_text() == "3" and noms_liste(page)[0] == "Nom volontairement très long pour vérifier la lisibilité du panneau"
    assert "Thème de tableau" in lib_item(page, "tab-a").inner_text()
    largeur = page.evaluate("() => { const l = document.querySelector('.dm-theme-dialog [data-dm-th=lib]'), i = l.querySelector('[data-id=tab-long]'); return [l.getBoundingClientRect().width, i.scrollWidth <= i.clientWidth + 1, l.scrollWidth <= l.clientWidth + 1]; }")
    assert largeur[1] and largeur[2], largeur                                                                          # nom long sans débordement
    assert page.locator(f"{DLG} button", has_text="Supprimer le modèle").locator("visible=true").count() == 0         # doublon du pied retiré (remplacé par le panneau)
    expect(page.locator(f"{DLG} button", has_text="Appliquer au tableau").locator("visible=true")).to_have_count(1)    # hérité conservé (P10-21)
    capture(page, "mes-themes-tableaux")


def test_recherche_unicode_sans_modification(atelier):  # noqa: F811
    page, ids = atelier
    preparer(page, ids)
    avant = catalogue(page)
    ouvrir(page, ids)
    th(page, "tab-table").click()
    lib_item(page, "tab-a").click()
    s = th(page, "lib-search")
    s.fill("ÉTÉ")
    assert noms_liste(page) == ["Thème été 2026 😀"] and "1" in th(page, "lib-filtre").inner_text() and th(page, "lib-count").inner_text() == "2"
    assert th(page, "name").input_value() == "Reporting marine"                                                        # sélection inchangée
    s.fill("😀")
    assert noms_liste(page) == ["Thème été 2026 😀"]
    s.fill("introuvable")
    assert noms_liste(page) == [] and "Aucun résultat pour cette recherche." in th(page, "lib").inner_text()
    s.fill("")
    assert noms_liste(page) == ["Reporting marine", "Thème été 2026 😀"]
    assert catalogue(page) == avant
    preparer(page, ids, themes=(), graphiques=())
    ouvrir(page, ids)
    expect(th(page, "lib-count")).to_have_text("0")
    assert "Aucun thème enregistré" in th(page, "lib").inner_text()


def test_chargement_protege_et_nouveau_theme(atelier):  # noqa: F811
    page, ids = atelier
    preparer(page, ids)
    d = ouvrir(page, ids)
    lib_item(page, "gr-a").click()
    expect(lib_item(page, "gr-a")).to_have_attribute("aria-pressed", "true")
    assert d.get_by_label("Nom du thème graphique").input_value() == "Graphique bleu"
    champ(page, "Couleur de la série 1").fill("#00CC00")
    champ(page, "Couleur de la série 1").press("Enter")
    lib_item(page, "gr-b").click()
    expect(decision(page)).to_be_visible()
    decision(page).get_by_role("button", name="Revenir à l'édition").click()
    assert d.get_by_label("Nom du thème graphique").input_value() == "Graphique bleu" and lib_item(page, "gr-a").get_attribute("aria-pressed") == "true"
    th(page, "lib-new").click()
    decision(page).get_by_role("button", name="Abandonner").click()
    assert d.get_by_label("Nom du thème graphique").input_value() == "" and page.locator(f"{DLG} [data-dm-th=lib-item][aria-pressed=true]").count() == 0


def test_dupliquer_tableau_et_graphique_copies_independantes_f5(atelier):  # noqa: F811
    page, ids = atelier
    preparer(page, ids)
    avant_modele = instantane(page, ids)
    ouvrir(page, ids)
    th(page, "tab-table").click()
    lib_item(page, "tab-a").click()
    th(page, "lib-duplicate").click()
    assert th(page, "name").input_value() == "Reporting marine — copie" and catalogue(page)["themes"][0] == TAB_A      # rien d'écrit avant la sauvegarde
    page.locator(f"{DLG} [data-dm-th=grid] td[data-i='5']").click()
    th(page, "bold").click()                                                                                           # modification de la copie
    th(page, "save").click()
    expect(th(page, "status")).to_contain_text("enregistré")
    th(page, "tab-chart").click()
    lib_item(page, "gr-a").click()
    th(page, "lib-duplicate").click()
    page.locator(DLG).get_by_label("Nom du thème graphique").fill("Graphique bleu bis")
    page.locator(DLG).locator(".dm-theme-charts__chips").get_by_role("button", name="Série 2", exact=True).click()
    champ(page, "Couleur de la série 2").fill("#00AA00")
    champ(page, "Couleur de la série 2").press("Enter")
    page.locator(DLG).get_by_role("button", name="Sauvegarder le thème").locator("visible=true").click()
    expect(page.locator(f"{DLG} p[role=status]").last).to_contain_text("enregistré")
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['graphe']}']")
    c = catalogue(page)
    copie_t = next(t for t in c["themes"] if t["name"] == "Reporting marine — copie")
    assert next(t for t in c["themes"] if t["id"] == "tab-a") == TAB_A and copie_t["id"] != "tab-a"                     # original strictement inchangé, nouvel identifiant
    assert {k: v for k, v in copie_t.items() if k not in ("id", "name", "cells")} == {k: v for k, v in TAB_A.items() if k not in ("id", "name", "cells")}
    assert copie_t["cells"][0] == TAB_A["cells"][0] and copie_t["cells"][29] == TAB_A["cells"][29] and copie_t["cells"][5] == {"bold": True}
    copie_g = next(t for t in c["chartThemes"] if t["name"] == "Graphique bleu bis")
    assert next(t for t in c["chartThemes"] if t["id"] == "gr-a") == GR_A and copie_g["id"] != "gr-a"
    assert copie_g["style"]["palette"] == ["#112233", "#00AA00"] and copie_g["style"]["gridlines"] == GR_A["style"]["gridlines"] and copie_g["style"]["gapWidthPct"] == 80
    assert json.dumps(instantane(page, ids), sort_keys=True) == json.dumps(avant_modele, sort_keys=True)
    journal("mes_themes_duplication", c)


def test_renommer_identifiant_conserve_conflit_refuse(atelier):  # noqa: F811
    page, ids = atelier
    preparer(page, ids)
    d = ouvrir(page, ids)
    lib_item(page, "gr-b").click()
    th(page, "lib-rename").click()
    nom = d.get_by_label("Nom du thème graphique")
    assert page.evaluate("() => { const a = document.activeElement; return a && a.getAttribute('aria-label') === 'Nom du thème graphique' && a.selectionStart === 0 && a.selectionEnd === a.value.length; }")
    expect(page.locator(f"{DLG} p[role=status]").last).to_contain_text("Saisissez le nouveau nom")
    nom.fill("Graphique bleu")                                                                                          # nom déjà pris (POC : refusé)
    page.locator(DLG).get_by_role("button", name="Sauvegarder le thème").locator("visible=true").click()
    expect(page.locator(f"{DLG} p[role=status]").last).to_contain_text("existe déjà")
    assert next(t for t in catalogue(page)["chartThemes"] if t["id"] == "gr-b") == GR_B
    nom.fill("Graphique carmin")
    page.locator(DLG).get_by_role("button", name="Fermer", exact=True).locator("visible=true").click()
    expect(decision(page)).to_be_visible()                                                                               # renommage = modification non enregistrée
    decision(page).get_by_role("button", name="Sauvegarder", exact=True).click()
    expect(page.locator(DLG)).to_have_count(0)
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['graphe']}']")
    g = next(t for t in catalogue(page)["chartThemes"] if t["id"] == "gr-b")
    assert g == dict(GR_B, name="Graphique carmin")                                                                     # même identifiant, mêmes styles
    ouvrir(page, ids)
    th(page, "tab-table").click()
    lib_item(page, "tab-a").click()
    th(page, "lib-rename").click()
    th(page, "name").fill("Reporting océan")
    th(page, "save").click()
    expect(th(page, "status")).to_contain_text("enregistré")
    assert next(t for t in catalogue(page)["themes"] if t["id"] == "tab-a") == dict(TAB_A, name="Reporting océan")
    assert lib_item(page, "tab-a").inner_text().startswith("Reporting océan")


def test_supprimer_depuis_panneau_filtre_annulation_erreur(atelier):  # noqa: F811
    page, ids = atelier
    preparer(page, ids)
    avant = catalogue(page)
    ouvrir(page, ids)
    th(page, "lib-search").fill("rouge")
    lib_item(page, "gr-b").click()
    th(page, "lib-remove").click()
    expect(decision(page)).to_contain_text("Graphique rouge")
    decision(page).get_by_role("button", name="Annuler", exact=True).click()
    assert catalogue(page) == avant
    page.route("**/api/themes", lambda r: r.fulfill(status=500, content_type="application/json", body='{"detail": "erreur contrôlée"}') if r.request.method == "PUT" else r.continue_())
    th(page, "lib-remove").click()
    decision(page).get_by_role("button", name="Supprimer le thème", exact=True).click()
    expect(page.locator(f"{DLG} p[role=status]").last).to_contain_text("brouillon est conservé")
    assert catalogue(page) == avant and lib_item(page, "gr-b").count() == 1                                            # échec jamais présenté comme réussi
    page.unroute("**/api/themes")
    th(page, "lib-remove").click()
    decision(page).get_by_role("button", name="Supprimer le thème", exact=True).click()
    expect(page.locator(f"{DLG} p[role=status]").last).to_contain_text("supprimé")
    c = catalogue(page)
    assert c["chartThemes"] == [GR_A] and c["themes"] == avant["themes"] and lib_item(page, "gr-b").count() == 0
    th(page, "tab-table").click()
    assert th(page, "lib-search").input_value() == ""                                                                   # POC : recherche vidée au changement d'onglet
    lib_item(page, "tab-b").click()
    th(page, "lib-remove").click()
    decision(page).get_by_role("button", name="Supprimer le thème", exact=True).click()
    expect(th(page, "status")).to_contain_text("supprimé")
    assert catalogue(page)["themes"] == [TAB_A]


def test_panneau_verrouille_pendant_enregistrement(atelier):  # noqa: F811
    page, ids = atelier
    preparer(page, ids)
    d = ouvrir(page, ids)
    lib_item(page, "gr-a").click()
    d.get_by_label("Nom du thème graphique").fill("Graphique bleu 2")
    tenues = []
    page.route("**/api/themes", lambda r: tenues.append(r) if r.request.method == "PUT" else r.continue_())
    d.get_by_role("button", name="Sauvegarder le thème").locator("visible=true").click()
    for k in ("lib-new", "lib-duplicate", "lib-rename", "lib-remove"):
        expect(th(page, k)).to_be_disabled()
    expect(lib_item(page, "gr-b")).to_be_disabled()                                                                      # aucun remplacement du brouillon pendant l'enregistrement
    th(page, "lib-search").fill("rouge")                                                                               # la recherche reste possible (affichage seulement)
    assert [n.get_attribute("data-id") for n in page.locator(f"{DLG} [data-dm-th=lib-item]").all()] == ["gr-b"]
    th(page, "lib-search").fill("")
    tenues[0].continue_()
    expect(page.locator(f"{DLG} p[role=status]").last).to_contain_text("enregistré")
    expect(th(page, "lib-duplicate")).to_be_enabled()
    assert lib_item(page, "gr-a").inner_text().startswith("Graphique bleu 2") and catalogue(page)["chartThemes"][0]["name"] == "Graphique bleu 2"
