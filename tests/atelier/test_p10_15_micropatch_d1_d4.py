"""P10-15 micro-patch D1 à D4 — palettes de 1 à 12 couleurs, thèmes historiques intacts, contrôles sans effet masqués, isolation du projet réel (formules incluses).
Vrai Workspace, vrai moteur graphique, vrai endpoint /api/themes. Données et thèmes synthétiques."""
import copy
import json
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from test_p10_15_themes_graphiques import DLG, attrs_series, catalogue, champ, cles, ouvrir, type_, journal  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_personnalisation import atelier, enregistrer, noeud  # noqa: F401
from test_p6_batch02_textes import capture

COULEURS = ["#112233", "#445566", "#778899", "#AA0000", "#00AA00", "#0000AA", "#AAAA00", "#00AAAA", "#AA00AA", "#333333", "#666666", "#999999"]
TYPES = [("Colonnes", "series"), ("Courbes", "series"), ("Aires", "series"), ("Secteurs", "slice"), ("Combiné", "series"), ("Nuage", "series")]


def themes_catalogue(page, liste):
    cat = catalogue(page)
    cat["chartThemes"] = liste
    rep = page.evaluate("async c => { const r = await fetch('api/themes', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ catalog: c, base: c.revision }) }); return { ok: r.ok, body: await r.json() }; }", cat)
    assert rep["ok"], rep
    return rep["body"]


def recharger(page, ids):
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids['graphe']}']")


def choisir(page, tid):
    (page.locator(f"{DLG} [data-dm-th=lib-item][data-id='{tid}']") if tid else page.locator(f"{DLG} [data-dm-th=lib-new]")).click()   # P10-16 : panneau Mes thèmes


def nb(page, partie):
    return len({x["key"] for x in attrs_series(page, partie)})


def palette_card(page):
    return page.locator(DLG).locator(".dm-theme-charts__cardbody").nth(1)


def sauver(page):
    d = page.locator(DLG)
    d.get_by_role("button", name="Sauvegarder le thème").click()
    expect(d.locator("p[role=status]").last).to_contain_text("enregistré")


def dense(pal):
    return isinstance(pal, list) and 1 <= len(pal) <= 12 and all(isinstance(c, str) and len(c) == 7 and c[0] == "#" for c in pal)


def test_d1_palettes_de_1_a_12_couleurs_six_types(atelier):  # noqa: F811
    page, ids = atelier
    liste = [{"id": f"p{n}", "name": f"P{n}", "style": {"palette": COULEURS[:n]}} for n in (1, 2, 3, 8, 12)]
    themes_catalogue(page, liste)
    recharger(page, ids)
    d = ouvrir(page, ids)
    bilan = {}
    for n in (1, 2, 3, 8, 12):
        choisir(page, f"p{n}")
        for nom, partie in TYPES:
            type_(page, nom)
            assert nb(page, partie) == n, (n, nom)                                          # chaque couleur est représentée
            chips = d.locator(".dm-theme-charts__chips").get_by_role("button", name="Série " if nom != "Secteurs" else "Part ")
            assert chips.count() == n, (n, nom)
            assert palette_card(page).locator("input[aria-label^='" + ("Part" if nom == "Secteurs" else "Série") + "']").count() == n
            bilan[f"{n}-{nom}"] = n
        # dernière série : sélectionnable, couleur éditable, indice valide
        type_(page, "Colonnes")
        d.locator(".dm-theme-charts__chips").get_by_role("button", name=f"Série {n}", exact=True).click()
        assert champ(page, f"Couleur de la série {n}").input_value() == COULEURS[n - 1]
        assert d.locator(".dm-theme-charts__chips").get_by_role("button", name=f"Série {n + 1}", exact=True).count() == 0      # aucun indice inexistant
    # 12 séries : visuellement distinctes (hauteurs des barres différentes d'une série à l'autre)
    choisir(page, "p12")
    type_(page, "Colonnes")
    hauteurs = page.evaluate("""() => { const o = {}; document.querySelectorAll('.dm-theme-dialog .dm-theme-charts__stage svg [data-chart-part="series"][data-chart-key]').forEach(n => { (o[n.getAttribute('data-chart-key')] = o[n.getAttribute('data-chart-key')] || []).push(Math.round(parseFloat(n.getAttribute('height')))); }); return o; }""")
    assert len({json.dumps(v) for v in hauteurs.values()}) == 12, hauteurs                  # aucune série superposée
    capture(page, "P10-15-D1-douze-series")
    journal("p10_15_d1_bilan", {"series_par_palette_et_type": bilan, "hauteurs_12_series": hauteurs})


def test_d1_ajout_suppression_modification_et_sauvegarde(atelier):  # noqa: F811
    page, ids = atelier
    themes_catalogue(page, [{"id": "u1", "name": "Une", "style": {"palette": ["#112233"]}}])
    recharger(page, ids)
    d = ouvrir(page, ids)
    choisir(page, "u1")
    ajout = d.get_by_role("button", name="+ Couleur")
    supprime = lambda i: d.get_by_role("button", name=f"Supprimer la couleur {i}", exact=True)
    assert supprime(1).is_disabled()                                                         # minimum : une couleur
    champ(page, "Couleur de la série 1").fill("#CC0000")                                     # première couleur
    champ(page, "Couleur de la série 1").press("Enter")
    for n in range(2, 13):
        ajout.click()
        assert nb(page, "series") == n
    assert ajout.is_disabled()                                                               # maximum : douze
    ajout.click(force=True)
    assert nb(page, "series") == 12 and palette_card(page).locator("input[aria-label^='Série']").count() == 12
    champ(page, "Couleur de la série 12").fill("#00CC00")                                    # dernière couleur
    champ(page, "Couleur de la série 12").press("Enter")
    type_(page, "Courbes")                                                                   # changement de type après modification
    assert nb(page, "series") == 12
    supprime(5).click()                                                                      # suppression intermédiaire
    assert nb(page, "series") == 11
    cols = [palette_card(page).get_by_label(f"Série {i}", exact=True).input_value() for i in range(1, 12)]
    assert cols[0] == "#CC0000" and cols[-1] == "#00CC00" and all(c and c.startswith("#") for c in cols)   # ordre conservé, aucun trou
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Série 11", exact=True).click()
    supprime(11).click()                                                                     # supprime la série sélectionnée : sélection rétablie
    assert nb(page, "series") == 10
    assert d.locator(".dm-theme-charts__badge").inner_text() in [f"Série {i}" for i in range(1, 11)]
    while nb(page, "series") > 1:
        supprime(1).click()
    assert supprime(1).is_disabled()                                                         # dernière couleur : suppression impossible
    supprime(1).click(force=True)
    assert nb(page, "series") == 1
    for _ in range(3):
        ajout.click()
    sauver(page)
    rec = next(t for t in catalogue(page)["chartThemes"] if t["id"] == "u1")
    assert dense(rec["style"]["palette"]) and len(rec["style"]["palette"]) == 4, rec
    recharger(page, ids)
    d = ouvrir(page, ids)
    choisir(page, "u1")
    assert nb(page, "series") == 4
    journal("p10_15_d1_ajout_suppression", rec)


def _theme_hist():
    return [{"id": "h-titre", "name": "Titre seul", "style": {"titleStyle": {"fontSizePt": 18}}},
            {"id": "h-legende", "name": "Légende seule", "style": {"legendStyle": {"color": "#445566"}}},
            {"id": "h-une", "name": "Une couleur", "style": {"palette": ["#112233"]}},
            {"id": "h-multi", "name": "Multi", "style": {"palette": ["#112233", "#445566"], "lineWidthPt": 2, "background": "#F2F4F7", "description": {"show": True, "position": "top"},
                                                         "dataLabels": {"show": True, "position": "above"}, "titleStyle": {"fontSizePt": 14, "bold": True}}},
            {"id": "h-vide", "name": "Vide", "style": {}}]


def test_d2_themes_historiques_intacts(atelier):  # noqa: F811
    page, ids = atelier
    hist = _theme_hist()
    rep = themes_catalogue(page, copy.deepcopy(hist))
    rev0 = rep["revision"]
    recharger(page, ids)
    d = ouvrir(page, ids)
    avant_json = {}
    for t in hist:
        choisir(page, t["id"])
        if t["id"] == "h-titre":
            assert nb(page, "series") == 3                                                    # aperçu : palette d'essai, jamais enregistrée
        for nom, partie in TYPES:                                                             # changement de type sans modification
            type_(page, nom)
        type_(page, "Colonnes")
        sauver(page)                                                                          # sauvegarde sans modification
        c = catalogue(page)
        assert c["chartThemes"] == hist, t["id"]                                              # catalogue strictement identique (thèmes, ordre, propriétés)
        assert c["revision"] == rev0                                                          # aucune écriture : révision intacte
        avant_json[t["id"]] = copy.deepcopy(next(x for x in c["chartThemes"] if x["id"] == t["id"]))
    # modification du nom uniquement
    choisir(page, "h-titre")
    d.get_by_label("Nom du thème graphique").fill("Titre seul renommé")
    sauver(page)
    c = catalogue(page)
    attendu = copy.deepcopy(hist)
    attendu[0]["name"] = "Titre seul renommé"
    assert c["chartThemes"] == attendu and "palette" not in c["chartThemes"][0]["style"]
    # modification d'une propriété textuelle seulement : aucune palette ajoutée
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Titre", exact=True).click()
    champ(page, "Couleur du texte").fill("#AA3300")
    champ(page, "Couleur du texte").press("Enter")
    sauver(page)
    st = next(t for t in catalogue(page)["chartThemes"] if t["id"] == "h-titre")["style"]
    assert st == {"titleStyle": {"fontSizePt": 18, "color": "#AA3300"}}, st
    # F5 puis nouvelle sauvegarde sans modification : identique
    avant = catalogue(page)
    recharger(page, ids)
    d = ouvrir(page, ids)
    choisir(page, "h-legende")
    sauver(page)
    assert catalogue(page) == avant
    # modification volontaire d'une couleur de palette : palette explicite, dense et valide
    choisir(page, "h-legende")
    champ(page, "Couleur de la série 1").fill("#CC0000")
    champ(page, "Couleur de la série 1").press("Enter")
    sauver(page)
    c = catalogue(page)
    st = next(t for t in c["chartThemes"] if t["id"] == "h-legende")["style"]
    assert st["legendStyle"] == {"color": "#445566"} and dense(st["palette"]) and st["palette"][0] == "#CC0000" and len(st["palette"]) == 3, st
    for autre in ("h-une", "h-multi", "h-vide"):                                              # autres thèmes conservés à l'identique
        assert next(t for t in c["chartThemes"] if t["id"] == autre) == next(t for t in hist if t["id"] == autre)
    assert [t["id"] for t in c["chartThemes"]] == [t["id"] for t in hist]                     # ordre conservé
    journal("p10_15_d2_themes_avant_apres", {"avant": hist, "apres": c["chartThemes"]})


def test_d4_controles_sans_effet_masques(atelier):  # noqa: F811
    page, ids = atelier
    d = ouvrir(page, ids)
    EPAIS, MARQ = "Épaisseur du trait (pt) — toutes les séries", "Taille des marqueurs (pt) — toutes les séries"
    chip = lambda n: d.locator(".dm-theme-charts__chips").get_by_role("button", name=n, exact=True).click()
    nombre = lambda lab: d.get_by_label(lab, exact=True).count()
    # nuage : pas d'épaisseur ; taille des marqueurs : effet réel
    type_(page, "Nuage")
    chip("Série 1")
    assert nombre(EPAIS) == 0 and nombre(MARQ) == 1
    champ(page, MARQ).fill("12")
    champ(page, MARQ).press("Enter")
    assert {x["r"] for x in attrs_series(page) if x["tag"] == "circle"} == {"6"}
    capture(page, "P10-15-D4-nuage-sans-epaisseur")
    # courbes et aires : épaisseur disponible, effet réel
    for nom in ("Courbes", "Aires"):
        type_(page, nom)
        chip("Série 1")
        assert nombre(EPAIS) == 1
        champ(page, EPAIS).fill("6")
        champ(page, EPAIS).press("Enter")
        sw = {x["sw"] for x in attrs_series(page) if x["tag"] == "path" and x["stroke"]}
        assert "6" in sw, (nom, sw)
    # combiné : colonnes (série 1) sans trait ; séries en ligne : épaisseur disponible
    type_(page, "Combiné")
    chip("Série 1")
    assert nombre(EPAIS) == 0
    chip("Série 2")
    assert nombre(EPAIS) == 1
    # secteurs : aucun
    type_(page, "Secteurs")
    chip("Part 1")
    assert nombre(EPAIS) == 0 and nombre(MARQ) == 0
    # conservation : Courbes -> Nuage -> Courbes
    type_(page, "Courbes")
    chip("Série 1")
    champ(page, EPAIS).fill("8")
    champ(page, EPAIS).press("Enter")
    type_(page, "Nuage")
    chip("Série 1")
    assert nombre(EPAIS) == 0
    type_(page, "Courbes")
    chip("Série 1")
    assert champ(page, EPAIS).input_value() == "8"
    sauver_nom = d.get_by_label("Nom du thème graphique")
    sauver_nom.fill("Trait 8")
    sauver(page)
    assert next(t for t in catalogue(page)["chartThemes"] if t["name"] == "Trait 8")["style"]["lineWidthPt"] == 8


def instantane(page, ids):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", ids["projet"])


def test_isolation_formules_donnees_liaisons(atelier):  # noqa: F811
    """Présentation synthétique : graphique 2 séries + liaison + limites d'axe + tableau à VRAIE formule (moteur de calcul) ; l'éditeur de thèmes n'y change rien."""
    from test_calc_mode import calc
    from test_calc_valeur import saisir, td, valeur
    page, ids = atelier
    # limites d'axe + liaison synthétique (jamais interrogée) sur le graphique réel
    page.evaluate("""async ([id, eid]) => {
      const p = await (await fetch('api/projets/' + id)).json(); const e = p.slides.flatMap(s => s.elements).find(x => x.elementId === eid);
      e.style.axisY = Object.assign({}, e.style.axisY, { min: 0, max: 200 }); e.style.title = 'Titre perso'; e.style.showTitle = true;
      const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
      if (!r.ok) throw Error(await r.text()); }""", [ids["projet"], ids["graphe"]])
    recharger(page, ids)
    # tableau : deux nombres saisis, formule =A1+A2 construite par clics (calcul réel), formats numériques
    calc(page, True)
    saisir(page, 1, 1, "12.5")
    saisir(page, 2, 1, "7.5")
    td(page, 2, 2).click()
    page.keyboard.press("=")
    td(page, 1, 1).click()
    page.keyboard.type("+")
    td(page, 2, 1).click()
    page.keyboard.press("Enter")
    expect(td(page, 2, 2)).to_have_text("20")
    enregistrer(page)
    requetes = []
    page.on("request", lambda r: requetes.append((r.method, r.url)))
    avant = instantane(page, ids)
    t = next(e for e in avant["slides"][0]["elements"] if e["kind"] == "table")
    cel = t["content"]["rows"][1]["cells"][t["content"]["columns"][1]["columnKey"]]
    assert cel["formula"]["expr"] == "=A1+A2" and cel["value"] == 20 and cel["formula"]["error"] is None   # formule réelle + résultat calculé
    avant_json = json.dumps(avant, sort_keys=True)
    # éditeur : couleurs, textes, fonds, ajout / suppression de couleur, changement de type, sauvegarde du thème
    d = ouvrir(page, ids)
    champ(page, "Couleur de la série 1").fill("#CC0000")
    champ(page, "Couleur de la série 1").press("Enter")
    d.get_by_role("button", name="+ Couleur").click()
    d.get_by_role("button", name="Supprimer la couleur 2", exact=True).click()
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Titre", exact=True).click()
    champ(page, "Taille (pt)").fill("20")
    champ(page, "Taille (pt)").press("Enter")
    d.locator(".dm-theme-charts__chips").get_by_role("button", name="Fond global", exact=True).click()
    champ(page, "Couleur de fond").fill("#F2F4F7")
    champ(page, "Couleur de fond").press("Enter")
    type_(page, "Courbes")
    type_(page, "Nuage")
    d.get_by_label("Nom du thème graphique").fill("Isolation")
    sauver(page)
    page.keyboard.press("Escape")
    assert json.dumps(instantane(page, ids), sort_keys=True) == avant_json                      # modèle complet, révision incluse
    assert not [r for r in requetes if r[0] in ("PUT", "POST") and "/api/projets/" in r[1]]     # aucune écriture du projet
    assert not [r for r in requetes if "dataloader" in r[1].lower() or "/api/sources" in r[1].lower()]   # aucune requête DataLoader
    recharger(page, ids)
    apres = instantane(page, ids)
    assert json.dumps(apres, sort_keys=True) == avant_json
    t2 = next(e for e in apres["slides"][0]["elements"] if e["kind"] == "table")
    assert t2["content"]["rows"][1]["cells"][t2["content"]["columns"][1]["columnKey"]]["value"] == 20
    ch = next(e for e in apres["slides"][0]["elements"] if e["elementId"] == ids["graphe"])
    assert ch["style"]["axisY"]["min"] == 0 and ch["style"]["axisY"]["max"] == 200 and ch["bindings"] == next(e for e in avant["slides"][0]["elements"] if e["elementId"] == ids["graphe"])["bindings"]
    page.keyboard.press("Control+z")                                                            # Undo / Redo non affectés : rien à annuler après rechargement
    assert json.dumps(instantane(page, ids), sort_keys=True) == avant_json
    journal("p10_15_isolation_formules_avant", avant)
    journal("p10_15_isolation_formules_apres", apres)
