"""P10-21 — application des thèmes enregistrés dans la VRAIE application TRAME (serveur isolé, faux DataLoader, données synthétiques) :
galerie du bouton « Thèmes » (Accueil) pour un tableau OU un graphique, application immédiate au clic (un pas d'annulation), favoris (cœur
distinct, persistants, partagés galerie / éditeur, entre présentations, renommage / duplication / suppression), « Gérer mes thèmes » = éditeur
existant, bug historique « Appliquer au tableau » (styles des cellules ignorés), priorité des personnalisations manuelles, deux thèmes successifs,
Undo / Redo, sauvegarde, F5, intégrité des données (valeurs, formules, liaisons DataLoader, séries, axes), exports PPTX natif / PDF,
résolutions 1920×1080 → 1024×768. Le test test_appliquer_au_tableau_applique_les_styles_des_cellules est AUSSI exécuté sur le parent V107
(reproduction du bug : il échoue là, avec les styles de cellule absents)."""
import base64
import copy
import io
import json
import os
import zipfile
from pathlib import Path

os.environ.setdefault("TRAME_EXPORT_PPTX", "1")   # lu à la construction de Settings du serveur de test
os.environ.setdefault("TRAME_EXPORT_PDF", "1")

import pytest  # noqa: E402
from playwright.sync_api import expect  # noqa: E402

from banc_final_phase4 import final_scene  # noqa: F401,E402
from test_panneau_donnees import trame  # noqa: F401,E402
from test_task07_avance import elements_de_test, td, serveur  # noqa: E402
from test_personnalisation import noeud  # noqa: E402
from test_tableaux_excel import onglet  # noqa: E402

RUBAN = ".dm-workspace-ribbon"
GAL = ".dm-workspace-menu:not(.dm-anim-sortie) .dm-themegallery"
DLG = "[role=dialog][aria-label='Thèmes personnalisés']"
UNDO, REDO = "[data-ref=btnUndo]", "[data-ref=btnRedo]"
DOSSIER = os.environ.get("TRAME_P10_PREUVES")


def grille():
    """Styles individuels 5 × 6 : 1re ligne (en-tête) marine, texte blanc, gras ; 1re colonne gris clair ; dernière ligne grasse avec bordure haute."""
    cells = [{} for _ in range(30)]
    for j in range(6):
        cells[j] = {"background": "#1D4274", "color": "#FFFFFF", "bold": True}
    for i in range(1, 5):
        cells[i * 6]["background"] = "#F2F4F7"
    for j in range(6):
        cells[24 + j].update({"bold": True, "borders": {"top": {"widthPt": 1.5, "dash": "solid", "color": "#344054"}}})
    return cells


TAB_A = {"id": "tab-a", "name": "Marine en-tête", "zebra": False, "headerBackground": "#FFFFFF", "headerColor": "#000000", "bodyBackground": "#FFFFFF",
         "bodyBandBackground": "#FFFFFF", "bodyColor": "#101828", "cells": grille()}
TAB_B = {"id": "tab-b", "name": "Crème simple", "zebra": False, "headerBackground": "#FFFFFF", "headerColor": "#000000", "bodyBackground": "#FFF8E5",
         "bodyBandBackground": "#FFF8E5", "bodyColor": "#344054", "fontSizePt": 12}
GR_A = {"id": "gr-a", "name": "Graphique sobre", "style": {"palette": ["#111111", "#C00000", "#0070C0"], "titleStyle": {"color": "#123456", "bold": True},
                                                        "lineWidthPt": 3, "gridlines": {"value": {"color": "#D0D5DD", "dash": "dash"}}}}
GR_B = {"id": "gr-b", "name": "Graphique vif", "style": {"palette": ["#7030A0"]}}


def cap(page, nom):
    if DOSSIER:
        d = Path(DOSSIER) / "captures"
        d.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(d / f"{nom}.png"), animations="disabled")


def elements():
    """Scène TASK 07 ; tableau MODERNE (sans clés d'en-tête historiques : aucune migration) : 3 × 3, cellule r1/c2 liée au faux DataLoader."""
    els = elements_de_test()
    tab = next(e for e in els if e["elementId"] == "el-tab")
    for k in ("headerBackground", "headerColor", "headerBold", "headerCellStyles", "bodyBandBackground"):
        tab["style"].pop(k, None)
    tab["style"].update({"showHeader": False, "zebra": False, "bodyBackground": "#FFFFFF", "bodyColor": "#101828"})
    return els


def catalogue(p):
    return p.evaluate("() => fetch('api/themes').then(r => r.json())")


def semer(p, themes=(TAB_A, TAB_B), graphiques=(GR_A, GR_B)):
    cat = catalogue(p)
    cat["themes"], cat["chartThemes"] = [copy.deepcopy(t) for t in themes], [copy.deepcopy(t) for t in graphiques]
    assert p.evaluate("async c => (await fetch('api/themes', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ catalog: c, base: c.revision }) })).ok", cat)


def maj(p, pid, js):
    """Modifie le projet enregistré (fragment JS sur p), puis recharge."""
    p.evaluate("""async ([id, js]) => { const p = await (await fetch('api/projets/' + id)).json();
      new Function('p', js)(p);
      const corps = { projet: p, auteur: 'Test', base: p.trame.revision };
      if (p.calculationContract) corps.calculationContract = p.calculationContract;
      const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corps) });
      if (!r.ok) throw Error(await r.text()); }""", [pid, js])
    p.reload()
    td(p, "r1", "c1").wait_for()


def el(p, pid, eid):
    return next(e for s in serveur(p, pid)["slides"] for e in s["elements"] if e["elementId"] == eid)


def enregistrer(p):
    p.keyboard.press("Escape")
    p.locator(".dm-workspace-slide").click(position={"x": 4, "y": 4})
    p.keyboard.press("Control+s")
    p.wait_for_function("() => /Enregistré/.test(document.querySelector('.dm-workspace-savestate')?.textContent || '')")


def choisir_tableau(p):
    td(p, "r2", "c2").click()


def choisir_graphique(p, eid="el-combi"):
    b = noeud(p, eid).bounding_box()
    p.mouse.click(b["x"] + 6, b["y"] + 6)


def ouvrir_galerie(p):
    onglet(p, "Accueil")
    p.locator(RUBAN).get_by_role("button", name="Thèmes", exact=True).click()
    g = p.locator(GAL)
    expect(g).to_be_visible()
    expect(g.locator(".dm-themegallery__empty", has_text="Chargement")).to_have_count(0)
    return g


def appliquer(g, tid):
    g.locator(f"[data-dm-tg-section=all] [data-dm-tg-apply='{tid}']").click()


def coeur(g, tid):
    return g.locator(f"[data-dm-tg-section=all] [data-dm-fav='{tid}']")


def favoris_locaux(p):
    return p.evaluate("() => JSON.parse(localStorage.getItem('dm-themes-favoris-v1') || 'null')")


def donnees(e):
    """Tout ce qu'un thème ne doit JAMAIS toucher."""
    st = e["style"]
    garde = {k: st.get(k) for k in ("columnStyles", "axisX", "axisY", "axisY2", "title", "showTitle", "showLegend", "legendPosition", "description", "layout", "chartMargins")}
    if e["kind"] == "chart":
        garde["axes"] = [{k: v for k, v in (st.get(a) or {}).items() if k != "labelStyle"} for a in ("axisX", "axisY")]
        garde.pop("axisX"); garde.pop("axisY")
    return json.dumps({"content": e["content"], "bindings": e.get("bindings"), "id": e["elementId"], "kind": e["kind"], "layout": e.get("layout"), "garde": garde}, sort_keys=True)


def cs(e, r, c):
    return ((e["style"].get("cellStyles") or {}).get(r) or {}).get(c) or {}


# ---------------------------------------------------------------------------------------------------------------------------------------
def test_appliquer_au_tableau_applique_les_styles_des_cellules(final_scene):  # noqa: F811
    """BUG HISTORIQUE : « Appliquer au tableau » de l'éditeur. Chemin d'ouverture de l'éditeur indépendant de la version (V107 : menu ; P10-21 : galerie)."""
    s = final_scene
    pid = s.create(elements())
    p = s.page
    semer(p)
    p.reload(); td(p, "r1", "c1").wait_for()
    t0 = el(p, pid, "el-tab")
    choisir_tableau(p)
    onglet(p, "Accueil")
    p.locator(RUBAN).get_by_role("button", name="Thèmes", exact=True).click()
    if p.locator(GAL).count():
        p.locator(GAL).locator("[data-dm-tg=manage]").click()
    else:
        p.get_by_role("menuitem", name="Thèmes personnalisés…", exact=True).click()
    d = p.locator(DLG)
    expect(d.locator("[data-dm-th=save]")).to_be_enabled()
    d.locator('[data-dm-th=lib-item][title="Marine en-tête"]').click()
    d.locator("[data-dm-th=apply]").click()
    expect(d).to_have_count(0)
    enregistrer(p)
    t1 = el(p, pid, "el-tab")
    s.capture("P10-21_bug_appliquer_au_tableau")
    if DOSSIER:
        cap(p, "P10-21_bug_appliquer_au_tableau")
    assert t1["content"] == t0["content"] and t1["bindings"] == t0["bindings"]                         # données et liaisons intactes
    assert t1["style"]["bodyColor"] == "#101828"
    # le thème a des styles individuels (en-tête marine) : ils DOIVENT arriver dans le tableau réel
    assert cs(t1, "r1", "c1") == {"background": "#1D4274", "color": "#FFFFFF", "bold": True}, t1["style"].get("cellStyles")
    assert cs(t1, "r2", "c1") == {"background": "#F2F4F7"} and cs(t1, "r3", "c2")["bold"] is True    # 1re colonne ; dernière ligne


def test_galerie_tableau_application_favoris_undo_f5_donnees(final_scene):  # noqa: F811
    s = final_scene
    pid = s.create(elements())
    p = s.page
    semer(p)
    maj(p, pid, """const t = p.slides[0].elements.find(e => e.elementId === 'el-tab');
      p.calculationContract = 'trame-calc-1';
      t.bindings = t.bindings.filter(b => b.bindingId !== 'b-r3-c3');   // une cellule calculée n'a pas de liaison directe (contrat)
      t.content.rows[2].cells.c3 = { value: null, bindingId: null, formula: DeckMaker.calculationModel.formula('=1+4') };
      DeckMaker.calculationModel.recalculate(t, p.reportingDate, { force: true, projectId: p.projectId });   // portée réelle du projet (signature stable)
      t.style.cellStyles = { r2: { c2: { background: '#FF0000' } } };   // personnalisation manuelle (cellule)
      t.style.rowStyles = { r3: { color: '#00B050' } };                 // personnalisation manuelle (ligne)""")
    t0 = el(p, pid, "el-tab")
    assert t0["content"]["rows"][2]["cells"]["c3"]["formula"]["expr"] == "=1+4"
    hist0 = p.evaluate("() => document.querySelector('[data-ref=btnUndo]').disabled")
    choisir_tableau(p)
    g = ouvrir_galerie(p)
    # filtrage : thèmes de TABLEAU seulement ; miniatures = vrais styles ; thèmes de base ; Gérer mes thèmes
    noms = g.locator("[data-dm-tg-section=all] .dm-themegallery__name").all_inner_texts()
    assert noms == ["Crème simple", "Marine en-tête"], noms
    assert g.locator("[data-dm-tg-section=base] [data-dm-tg-base]").count() == 8 and g.locator("[data-dm-tg=manage]").count() == 1
    mini = g.locator("[data-dm-tg-section=all] [data-dm-tg-apply='tab-a'] .dm-themegallery__cell")
    assert mini.count() == 30 and mini.nth(0).evaluate("n => getComputedStyle(n).backgroundColor") == "rgb(29, 66, 116)" and mini.nth(6).evaluate("n => getComputedStyle(n).backgroundColor") == "rgb(242, 244, 247)"
    cap(p, "P10-21_galerie_tableau")
    # cœur : favori, sans application
    coeur(g, "tab-a").click()
    expect(coeur(g, "tab-a")).to_have_attribute("aria-pressed", "true")
    expect(g.locator("[data-dm-tg-section=favorites] [data-dm-tg-apply='tab-a']")).to_have_count(1)
    assert el(p, pid, "el-tab") == t0 and p.evaluate("() => document.querySelector('[data-ref=btnUndo]').disabled") == hist0   # rien appliqué, aucun historique
    assert favoris_locaux(p)["table"] == ["tab-a"]
    cap(p, "P10-21_galerie_tableau_favori")
    # clic sur la carte : application immédiate
    appliquer(g, "tab-a")
    expect(p.locator(GAL)).to_have_count(0)
    enregistrer(p)
    t1 = el(p, pid, "el-tab")
    assert donnees(t1) == donnees(t0) and t1["content"]["rows"][2]["cells"]["c3"]["formula"]["expr"] == "=1+4"   # valeurs, formule, liaison
    assert cs(t1, "r1", "c1") == {"background": "#1D4274", "color": "#FFFFFF", "bold": True}
    assert cs(t1, "r2", "c2") == {"background": "#FF0000"}                                           # manuel (cellule) prioritaire
    assert cs(t1, "r2", "c1") == {"background": "#F2F4F7"}
    assert "color" not in cs(t1, "r3", "c1") and cs(t1, "r3", "c1")["bold"] is True and t1["style"]["rowStyles"] == {"r3": {"color": "#00B050"}}   # manuel (ligne) prioritaire
    assert td(p, "r1", "c2").evaluate("n => getComputedStyle(n).backgroundColor") == "rgb(29, 66, 116)"   # rendu réel
    cap(p, "P10-21_tableau_theme_A")
    # second thème : B remplace A (styles de A retirés), manuels intacts
    choisir_tableau(p)
    g = ouvrir_galerie(p)
    expect(g.locator("[data-dm-tg-section=all] .dm-themegallery__card.is-applied [data-dm-tg-apply='tab-a']")).to_have_count(1)
    appliquer(g, "tab-b")
    enregistrer(p)
    t2 = el(p, pid, "el-tab")
    assert t2["style"]["bodyBackground"] == "#FFF8E5" and t2["style"]["fontSizePt"] == 12 and t2["style"]["cellStyles"] == {"r2": {"c2": {"background": "#FF0000"}}}
    assert donnees(t2) == donnees(t0)
    # Undo / Redo : un pas par application
    p.locator(UNDO).click(); enregistrer(p)
    assert el(p, pid, "el-tab")["style"] == t1["style"]
    p.locator(UNDO).click(); enregistrer(p)
    assert el(p, pid, "el-tab")["style"] == t0["style"]
    p.locator(REDO).click(); enregistrer(p)
    assert el(p, pid, "el-tab")["style"] == t1["style"]
    # F5 : thème et favori persistants
    p.reload(); td(p, "r1", "c1").wait_for()
    assert el(p, pid, "el-tab") == t1 or el(p, pid, "el-tab")["style"] == t1["style"]
    assert td(p, "r1", "c1").evaluate("n => getComputedStyle(n).backgroundColor") == "rgb(29, 66, 116)"
    choisir_tableau(p)
    g = ouvrir_galerie(p)
    expect(coeur(g, "tab-a")).to_have_attribute("aria-pressed", "true")
    # thème de base « Aucun thème » : même moteur (styles du thème retirés, manuels intacts)
    g.locator("[data-dm-tg-base='base-aucun']").click()
    enregistrer(p)
    t3 = el(p, pid, "el-tab")
    assert t3["style"]["cellStyles"] == {"r2": {"c2": {"background": "#FF0000"}}} and t3["style"]["bodyBackground"] == "#FFFFFF" and t3["style"]["bodyColor"] == "#000000"
    assert donnees(t3) == donnees(t0)


def test_galerie_graphique_application_undo_f5_et_donnees(final_scene):  # noqa: F811
    s = final_scene
    pid = s.create(elements())
    p = s.page
    semer(p)
    p.reload(); td(p, "r1", "c1").wait_for()
    g0 = el(p, pid, "el-combi")
    choisir_graphique(p)
    g = ouvrir_galerie(p)
    noms = g.locator("[data-dm-tg-section=all] .dm-themegallery__name").all_inner_texts()
    assert noms == ["Graphique sobre", "Graphique vif"] and g.locator("[data-dm-tg-section=base]").count() == 0, noms   # thèmes GRAPHIQUES seulement
    barres = g.locator("[data-dm-tg-section=all] [data-dm-tg-apply='gr-a'] svg rect[fill='#111111']")
    assert barres.count() >= 1                                                                          # miniature : palette réelle du thème
    cap(p, "P10-21_galerie_graphique")
    appliquer(g, "gr-a")
    expect(p.locator(GAL)).to_have_count(0)
    enregistrer(p)
    g1 = el(p, pid, "el-combi")
    assert donnees(g1) == donnees(g0)                                                                   # séries, points, liaisons, axes, types
    ss = g1["style"]["seriesStyles"]
    assert ss["s1"]["color"] == "#111111" and ss["s2"]["color"] == "#C00000" and ss["s2"]["lineWidthPt"] == 3 and ss["s2"]["chartType"] == "line" and ss["s2"]["axis"] == "secondary"
    assert ss["s1"].get("lineWidthPt") == g0["style"]["seriesStyles"]["s1"].get("lineWidthPt")        # colonnes : pas d'épaisseur de ligne
    assert g1["style"]["titleStyle"] == {"color": "#123456", "bold": True} and g1["style"]["gridlines"]["value"] == {"color": "#D0D5DD", "dash": "dash"}
    assert noeud(p, "el-combi").locator("[data-chart-key='s1']").first.evaluate("n => getComputedStyle(n).fill") == "rgb(17, 17, 17)"   # rendu réel
    cap(p, "P10-21_graphique_theme_A")
    choisir_graphique(p)
    g = ouvrir_galerie(p)
    appliquer(g, "gr-b")
    enregistrer(p)
    g2 = el(p, pid, "el-combi")
    assert g2["style"]["seriesStyles"]["s1"]["color"] == "#7030A0" and g2["style"]["seriesStyles"]["s2"]["color"] == "#7030A0" and "titleStyle" not in g2["style"] and "gridlines" not in g2["style"]
    p.locator(UNDO).click(); enregistrer(p)
    assert el(p, pid, "el-combi")["style"] == g1["style"]
    p.locator(UNDO).click(); enregistrer(p)
    assert el(p, pid, "el-combi")["style"] == g0["style"]
    p.locator(REDO).click(); enregistrer(p)
    p.reload(); td(p, "r1", "c1").wait_for()
    assert el(p, pid, "el-combi")["style"] == g1["style"] and donnees(el(p, pid, "el-combi")) == donnees(g0)
    # graphique déjà personnalisé à la main : couleur manuelle conservée
    maj(p, pid, "const c = p.slides[0].elements.find(e => e.elementId === 'el-courbe'); c.style.seriesStyles.s1.color = '#ABCDEF';")
    choisir_graphique(p, "el-courbe")
    g = ouvrir_galerie(p)
    appliquer(g, "gr-a")
    enregistrer(p)
    c1 = el(p, pid, "el-courbe")
    assert c1["style"]["seriesStyles"]["s1"]["color"] == "#ABCDEF" and c1["style"]["seriesStyles"]["s1"]["lineWidthPt"] == 3 and c1["style"]["titleStyle"]["color"] == "#123456"


def test_favoris_persistants_editeur_renommage_duplication_suppression(final_scene):  # noqa: F811
    s = final_scene
    pid = s.create(elements())
    p = s.page
    semer(p)
    p.reload(); td(p, "r1", "c1").wait_for()
    choisir_tableau(p)
    g = ouvrir_galerie(p)
    coeur(g, "tab-b").click()
    # éditeur existant via « Gérer mes thèmes » : même mémoire de favoris (cœur dans « Mes thèmes »)
    g.locator("[data-dm-tg=manage]").click()
    d = p.locator(DLG)
    expect(d.locator("[data-dm-th=save]")).to_be_enabled()
    expect(d.locator(".dm-themeedit__librow [data-dm-fav='tab-b']")).to_have_attribute("aria-pressed", "true")
    expect(d.locator(".dm-themeedit__librow [data-dm-fav='tab-a']")).to_have_attribute("aria-pressed", "false")
    d.locator(".dm-themeedit__librow [data-dm-fav='tab-a']").click()                                   # favori depuis l'éditeur : ni chargement ni application
    assert d.locator("[data-dm-th=name]").input_value() == ""
    cap(p, "P10-21_editeur_coeurs")
    d.locator("[data-dm-th=close]").click()
    expect(d).to_have_count(0)
    assert sorted(favoris_locaux(p)["table"]) == ["tab-a", "tab-b"]
    # nouvelle présentation : favoris conservés (mémoire utilisateur, pas la présentation)
    pid2 = s.create(elements())
    choisir_tableau(p)
    g = ouvrir_galerie(p)
    favs = g.locator("[data-dm-tg-section=favorites] .dm-themegallery__name").all_inner_texts()
    assert favs == ["Crème simple", "Marine en-tête"], favs
    # renommage (même identifiant) : favori conservé ; duplication (nouvel identifiant) : non favori ; suppression : favori retiré
    p.keyboard.press("Escape")
    cat = catalogue(p)
    cat["themes"][0]["name"] = "Marine renommé"
    copie = copy.deepcopy(cat["themes"][0]); copie["id"] = "tab-a-copie"; copie["name"] = "Marine copie"
    cat["themes"] = [cat["themes"][0], copie]                                                            # tab-b supprimé
    assert p.evaluate("async c => (await fetch('api/themes', { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ catalog: c, base: c.revision }) })).ok", cat)
    choisir_tableau(p)
    g = ouvrir_galerie(p)
    assert g.locator("[data-dm-tg-section=favorites] .dm-themegallery__name").all_inner_texts() == ["Marine renommé"]
    expect(coeur(g, "tab-a-copie")).to_have_attribute("aria-pressed", "false")
    assert favoris_locaux(p)["table"] == ["tab-a"]                                                      # référence du thème supprimé retirée
    # F5 : toujours là ; retirer un favori
    p.reload(); td(p, "r1", "c1").wait_for()
    choisir_tableau(p)
    g = ouvrir_galerie(p)
    coeur(g, "tab-a").click()
    expect(g.locator("[data-dm-tg-section=favorites]")).to_have_count(0)
    assert favoris_locaux(p)["table"] == []
    assert el(p, pid2, "el-tab")["style"].get("appliedTheme") is None                                  # aucun thème appliqué par les cœurs


@pytest.mark.parametrize("w,h", [(1920, 1080), (1440, 900), (1280, 720), (1024, 768)])
def test_galerie_volumineuse_vide_resolutions_selection(final_scene, w, h):  # noqa: F811
    s = final_scene
    pid = s.create(elements())
    p = s.page
    p.set_viewport_size({"width": w, "height": h})
    beaucoup = [dict(copy.deepcopy(TAB_A), id=f"tab-{i:02d}", name=f"Thème {i:02d}") for i in range(60)]
    semer(p, beaucoup, ())
    p.reload(); td(p, "r1", "c1").wait_for()
    choisir_tableau(p)
    g = ouvrir_galerie(p)
    m = p.locator(".dm-workspace-menu--themes:not(.dm-anim-sortie)")
    b = m.bounding_box()
    assert b["x"] >= 0 and b["y"] >= 0 and b["x"] + b["width"] <= w + 1 and b["y"] + b["height"] <= h + 1, (b, w, h)   # jamais hors fenêtre
    assert g.locator("[data-dm-tg-section=all] .dm-themegallery__card").count() == 60
    assert g.locator(".dm-themegallery__body").evaluate("n => n.scrollHeight > n.clientHeight && getComputedStyle(n).overflowY === 'auto'")   # défilement interne
    assert g.locator("[data-dm-tg=manage]").is_visible()
    cap(p, f"P10-21_galerie_60_themes_{w}x{h}")
    g.locator("[data-dm-tg=search]").fill("59")
    assert g.locator("[data-dm-tg-section=all] .dm-themegallery__name").all_inner_texts() == ["Thème 59"]
    g.locator("[data-dm-tg=search]").fill("")
    derniere = g.locator("[data-dm-tg-section=all] [data-dm-tg-apply='tab-59']")
    derniere.scroll_into_view_if_needed()
    derniere.click()                                                                                     # dernière carte accessible
    enregistrer(p)
    assert el(p, pid, "el-tab")["style"]["appliedTheme"]["id"] == "tab-59"
    if (w, h) != (1024, 768):
        return
    # bibliothèque vide : état explicite, sans erreur
    semer(p, (), ())
    choisir_graphique(p)
    g = ouvrir_galerie(p)
    expect(g.locator(".dm-themegallery__empty")).to_contain_text("Aucun thème graphique enregistré")
    cap(p, "P10-21_galerie_vide_graphique")
    p.keyboard.press("Escape")
    expect(p.locator(GAL)).to_have_count(0)
    # plusieurs objets : bouton désactivé (aucune application multiple inventée) ; zone de texte / rien : pas de bouton Thèmes actif
    p.locator(".dm-workspace-slide").click(position={"x": 4, "y": 4})
    for eid in ("el-combi", "el-courbe"):                                                               # Ctrl + clic : sélection multiple (P8-02)
        noeud(p, eid).click(position={"x": 6, "y": 6}, modifiers=["Control"])
    expect(p.get_by_text("2 objets sélectionnés", exact=False).first).to_be_visible()                 # barre d'état
    onglet(p, "Accueil")
    bt = p.locator(RUBAN).get_by_role("button", name="Thèmes", exact=True)
    assert bt.count() == 0 or bt.is_disabled()
    p.locator(".dm-workspace-slide").click(position={"x": 4, "y": 4})
    bt = p.locator(RUBAN).get_by_role("button", name="Thèmes", exact=True)
    assert bt.count() == 0 or bt.is_disabled()


def test_objet_verrouille_et_exports_natifs(final_scene):  # noqa: F811
    s = final_scene
    pid = s.create(elements())
    p = s.page
    semer(p)
    maj(p, pid, "p.slides[0].elements.find(e => e.elementId === 'el-courbe').locked = true;")
    c0 = el(p, pid, "el-courbe")
    choisir_graphique(p, "el-courbe")
    g = ouvrir_galerie(p)
    appliquer(g, "gr-a")
    expect(p.locator(".dm-toast, [role=status]").filter(has_text="verrouillé").first).to_be_visible()
    assert el(p, pid, "el-courbe") == c0                                                                # verrouillé : rien modifié
    p.keyboard.press("Escape")
    choisir_tableau(p)
    appliquer(ouvrir_galerie(p), "tab-a")
    choisir_graphique(p)
    appliquer(ouvrir_galerie(p), "gr-a")
    enregistrer(p)
    projet = serveur(p, pid)
    b64 = p.evaluate("""async ([id, rev]) => { const r = await fetch('api/projets/' + id + '/export.pptx', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ revision: rev, confirmations: ['origine-indisponible'] }) });
      if (!r.ok) return 'ERREUR ' + r.status + ' ' + await r.text();
      const b = new Uint8Array(await r.arrayBuffer()); let s = ''; for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000)); return btoa(s); }""",
                     [pid, projet["trame"]["revision"]])
    assert not b64.startswith("ERREUR"), b64
    z = zipfile.ZipFile(io.BytesIO(base64.b64decode(b64)))
    slide = z.read("ppt/slides/slide1.xml").decode("utf-8")
    charts = " ".join(z.read(n).decode("utf-8") for n in z.namelist() if n.startswith("ppt/charts/chart") and n.endswith(".xml"))
    assert "<a:tbl>" in slide and 'val="1D4274"' in slide and 'val="F2F4F7"' in slide                 # tableau NATIF avec les styles du thème
    assert 'val="111111"' in charts and 'val="C00000"' in charts and 'val="123456"' in charts          # graphique NATIF : palette, titre
    assert not [n for n in z.namelist() if n.startswith("ppt/media/") and "image" in n and n.endswith(".png") and "chart" in n]
    if DOSSIER:
        Path(DOSSIER).mkdir(parents=True, exist_ok=True)
        Path(DOSSIER, "P10-21_export.pptx").write_bytes(base64.b64decode(b64))
    pdf = p.evaluate("""async ([id, rev]) => { const r = await fetch('api/projets/' + id + '/export.pdf', { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ revision: rev, confirmations: ['origine-indisponible'] }) }); return [r.status, (await r.arrayBuffer()).byteLength]; }""", [pid, projet["trame"]["revision"]])
    assert pdf[0] == 200 and pdf[1] > 5000, pdf


def put_projet(s, pid, entree):
    """Enregistre DIRECTEMENT (hors navigateur : le banc refuse toute réponse >= 400 vue par la page) le projet dont la trace de el-combi reçoit
    l'écriture `entree` ; renvoie le statut HTTP (contrat serveur poc2)."""
    import urllib.error
    import urllib.parse
    import urllib.request
    projet = s.project(pid)
    c = next(e for sl in projet["slides"] for e in sl["elements"] if e["elementId"] == "el-combi")
    c["style"]["appliedTheme"]["owned"].append(entree)
    corps = {"projet": projet, "auteur": "Test", "base": projet["trame"]["revision"]}
    if projet.get("calculationContract"):
        corps["calculationContract"] = projet["calculationContract"]
    req = urllib.request.Request(urllib.parse.urljoin(s.url, "api/projets/" + pid), data=json.dumps(corps).encode("utf-8"), method="PUT",
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code


def test_contre_audit_v108_trace_hors_liste_blanche_refusee(final_scene):  # noqa: F811
    """Contre-audit V108 : une trace appliedTheme visant une propriété métier (axisY.min) ou le prototype est refusée par le serveur ET par le moteur
    du navigateur (aucune exception, aucune modification, aucune confirmation) ; la trace légitime reste utilisable (thème suivant, Undo, F5)."""
    s = final_scene
    pid = s.create(elements())
    p = s.page
    erreurs_js = []
    p.on("pageerror", lambda e: erreurs_js.append(str(e)))
    semer(p)
    maj(p, pid, "const c = p.slides[0].elements.find(e => e.elementId === 'el-combi'); c.style.axisY.min = 90;")
    choisir_graphique(p)
    appliquer(ouvrir_galerie(p), "gr-a")
    enregistrer(p)
    g1 = el(p, pid, "el-combi")
    assert g1["style"]["axisY"]["min"] == 90 and g1["style"]["appliedTheme"]["id"] == "gr-a"
    # 1. serveur : traces malveillantes refusées (422), projet enregistré inchangé
    for entree in ({"p": ["axisY", "min"], "h": True, "o": 55, "v": 90}, {"p": ["__proto__", "__proto__"], "h": True, "o": {}, "v": None},
                   {"p": ["axisY", "format"], "h": False, "v": 1}, {"p": ["seriesStyles", "s1", "axis"], "h": False, "v": "primary"}):
        assert put_projet(s, pid, entree) == 422, entree
        assert el(p, pid, "el-combi") == g1
    # 2. navigateur : moteur réel sur une trace falsifiée → refus explicite, aucune exception, aucune pollution, aucun pas d'annulation
    r = p.evaluate("""g => { const TA = DeckMaker.workspace.themeApply, out = [];
      [{ p: ['axisY', 'min'], h: true, o: 55, v: 90 }, { p: ['__proto__', '__proto__'], h: true, o: { pollue: 1 }, v: null }].forEach(x => {
        const e = JSON.parse(JSON.stringify(g)); e.style.appliedTheme.owned.push(x); const avant = JSON.stringify(e);
        const r = TA.chart(JSON.parse(JSON.stringify(e)), { id: 'gr-b', style: { palette: ['#7030A0'] } });
        out.push({ ok: r.ok, message: r.message, intact: JSON.stringify(e) === avant });
      });
      return { out, pollue: ({}).pollue === undefined }; }""", g1)
    assert r["pollue"] and all(x == {"ok": False, "message": "Trace du thème précédent invalide : aucune modification.", "intact": True} for x in r["out"]), r
    # 3. la trace légitime V108 reste utilisable : thème suivant (retrait de A), Undo, F5 ; bornes inchangées
    choisir_graphique(p)
    appliquer(ouvrir_galerie(p), "gr-b")
    enregistrer(p)
    g2 = el(p, pid, "el-combi")
    assert g2["style"]["seriesStyles"]["s1"]["color"] == "#7030A0" and "titleStyle" not in g2["style"] and g2["style"]["axisY"]["min"] == 90
    p.locator(UNDO).click(); enregistrer(p)
    p.reload(); td(p, "r1", "c1").wait_for()
    assert el(p, pid, "el-combi") == g1 and erreurs_js == [], erreurs_js
    cap(p, "P10-21_contre_audit_V108_trace_refusee")
