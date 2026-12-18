"""P10-11 — menu « Axes » du ruban Création de graphique (vrai Workspace, banc synthétique) : ouverture sans sidebar, mesures,
réglages de l'axe X appliqués au graphique (libellés, graduations classiques / intelligentes), modèle (seules les propriétés
attendues changent), Undo/Redo, F5, graphique sans axe, accès aux commandes Y historiques (sidebar)."""
import json
import os
from pathlib import Path

from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur

DOSSIER = os.environ.get("TRAME_P10_PREUVES")
MENU = ".dm-workspace-menu--axes:not([inert])"   # un menu en animation de sortie (inert) peut coexister brièvement


def cap(page, nom):
    if DOSSIER:
        d = Path(DOSSIER) / "captures"
        d.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(d / f"{nom}.png"), animations="disabled")


def element(p, eid):
    return next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == eid)


def ouvrir_menu(page, eid):
    page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']").click()
    page.get_by_role("tab", name="Création de graphique", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Axes", exact=True).click()
    expect(page.locator(MENU)).to_be_visible()


def etiquettes_x(page, eid):
    return page.evaluate("""id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg .dm-workspace-chart__label text`)]
        .map(t => t.textContent).filter(t => /\\d|janv|févr|mars|avr|mai|juin|juil|août|sept|oct|nov|déc/i.test(t))""", eid)


def enregistrer(page, pid):
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url):
        page.locator("[data-ref=btnSave]").click()
    return serveur(page, pid)


def test_menu_dans_le_ruban_mesures_et_reglages_x(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-courbe']")
    avant = serveur(page, pid)
    ouvrir_menu(page, "el-courbe")
    assert page.locator(".dm-workspace-panel").count() == 0 or not page.locator(".dm-workspace-panel").is_visible()   # sidebar non ouverte
    m = page.evaluate("""() => { const b = document.querySelector('.dm-workspace-menu--axes').getBoundingClientRect(), s = document.querySelector('.dm-workspace-slide').getBoundingClientRect();
      const ov = Math.max(0, Math.min(b.right, s.right) - Math.max(b.left, s.left)) * Math.max(0, Math.min(b.bottom, s.bottom) - Math.max(b.top, s.top));
      return {w: Math.round(b.width), h: Math.round(b.height), x: Math.round(b.x), y: Math.round(b.y), vw: innerWidth, vh: innerHeight, slideMasquee: Math.round(ov / (s.width * s.height) * 1000) / 10}; }""")
    print("MESURE", json.dumps(m))
    assert m["x"] >= 0 and m["y"] >= 0 and m["x"] + m["w"] <= m["vw"] and m["y"] + m["h"] <= m["vh"]
    cap(page, "P10-11_1_menu_axes_x")
    # onglets X / Y uniquement (pas d'Y droit)
    assert page.locator(f"{MENU} [data-dm-ax-tab]").evaluate_all("ns => ns.map(n => n.textContent)") == ["Axe X", "Axe Y"]
    assert page.locator(f"{MENU} .dm-axesmenu__badge").inner_text() == "Dates"
    base = etiquettes_x(page, "el-courbe")
    page.locator(f"{MENU} [data-dm-ax=x-labelFormat]").select_option("day")
    expect(page.locator(MENU)).to_be_visible()                                     # le menu reste ouvert (aperçu direct)
    jours = etiquettes_x(page, "el-courbe")
    assert base != jours and all("/" in t and len(t) == 10 for t in jours), (base, jours)
    page.locator(f"{MENU} [data-dm-ax=x-title]").fill("Date"); page.locator(f"{MENU} [data-dm-ax=x-title]").press("Tab")
    page.locator(f"{MENU} [data-dm-ax=x-tickMode]").select_option("smart")
    page.locator(f"{MENU} [data-dm-ax=x-major-auto]").uncheck()
    page.locator(f"{MENU} [data-dm-ax=x-major-step]").fill("2"); page.locator(f"{MENU} [data-dm-ax=x-major-step]").press("Tab")
    ticks = page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] [data-dm-ticks=x] text`)].map(t => t.textContent)", "el-courbe")
    # 6 observations (30/04 … 30/09), pas de 2 mois ancré sur la dernière : 30/09, 31/07, 30/04→ 31/05
    assert ticks[-1] == "30/09/2026" and "31/07/2026" in ticks and "31/05/2026" in ticks and "30/04/2026" not in ticks, ticks
    cap(page, "P10-11_2_graduations_intelligentes")
    page.locator(f"{MENU} [data-dm-ax=x-tickMode]").select_option("classic")
    ticks_cl = page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] [data-dm-ticks=x] text`)].map(t => t.textContent)", "el-courbe")
    assert ticks_cl[0] == "30/04/2026" and "30/09/2026" not in ticks_cl, ticks_cl                          # classique : s'arrête avant la dernière
    cap(page, "P10-11_3_graduations_classiques")
    page.keyboard.press("Escape")
    expect(page.locator(MENU)).to_have_count(0)
    apres = enregistrer(page, pid)
    ax = element(apres, "el-courbe")["style"]["axisX"]
    assert ax["labelFormat"] == "day" and ax["title"] == "Date" and ax["ticks"]["mode"] == "classic" and ax["ticks"]["majorStep"] == 2
    # seules les propriétés attendues de style.axisX changent ; données et autres objets identiques
    a0 = element(avant, "el-courbe")
    a1 = json.loads(json.dumps(element(apres, "el-courbe")))
    assert a1["content"] == a0["content"] and a1["bindings"] == a0["bindings"]
    assert {k: v for k, v in a1["style"].items() if k != "axisX"} == {k: v for k, v in a0["style"].items() if k != "axisX"}
    assert [e for s in apres["slides"] for e in s["elements"] if e["elementId"] != "el-courbe"] == [e for s in avant["slides"] for e in s["elements"] if e["elementId"] != "el-courbe"]
    # Undo ×5 puis Redo ×5 ; F5
    n = 0
    while page.locator("[data-ref=btnUndo]").is_enabled():
        page.locator("[data-ref=btnUndo]").click(); n += 1
    assert n >= 6, n
    assert element(enregistrer(page, pid), "el-courbe")["style"]["axisX"] == a0["style"]["axisX"]
    for _ in range(n):
        page.locator("[data-ref=btnRedo]").click()
    assert element(enregistrer(page, pid), "el-courbe")["style"]["axisX"] == ax
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-courbe']")
    assert element(serveur(page, pid), "el-courbe")["style"]["axisX"] == ax
    assert all("/" in t for t in etiquettes_x(page, "el-courbe"))


def test_ancien_graphique_non_modifie_et_cas_particuliers(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    avant = serveur(page, pid)
    ouvrir_menu(page, "el-courbe")
    page.keyboard.press("Escape")
    assert serveur(page, pid)["slides"] == avant["slides"]                         # ouverture / fermeture : modèle inchangé
    assert not page.locator("[data-ref=btnUndo]").is_enabled()
    # nuage de points (xKind number) : décimales, limites numériques ; camembert : bouton désactivé
    ouvrir_menu(page, "el-nuage")
    assert page.locator(f"{MENU} .dm-axesmenu__badge").inner_text() == "Nombres"
    page.locator(f"{MENU} [data-dm-ax=x-min-auto]").uncheck()
    page.locator(f"{MENU} [data-dm-ax=x-min]").fill("7"); page.locator(f"{MENU} [data-dm-ax=x-min]").press("Tab")
    page.keyboard.press("Escape")
    assert element(enregistrer(page, pid), "el-nuage")["style"]["axisX"]["min"] == 7
    page.locator(".dm-workspace-slide [data-dm-element-id='el-pie']").click()
    page.get_by_role("tab", name="Création de graphique", exact=True).click()
    assert page.locator(".dm-workspace-ribbon").get_by_role("button", name="Axes", exact=True).is_disabled()
    # Y existant : commandes historiques toujours dans la sidebar Personnaliser › Axes
    page.locator(".dm-workspace-slide [data-dm-element-id='el-courbe']").click()
    ouvrir_menu(page, "el-courbe")
    page.locator(f"{MENU} [data-dm-ax-tab=y]").click()
    page.locator(f"{MENU} [data-dm-ax=y-title]").fill("Valeur"); page.locator(f"{MENU} [data-dm-ax=y-title]").press("Tab")
    page.keyboard.press("Escape")
    assert element(enregistrer(page, pid), "el-courbe")["style"]["axisY"]["title"] == "Valeur"
