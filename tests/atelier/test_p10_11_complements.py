"""P10-11 — compléments : double-clic sur le titre d'axe (menu Axes, sans second moteur d'édition), décimales et limites
numériques, types d'axes (catégories ressemblant à des dates, zéros initiaux, graphique vide, nuage), intégrité des données."""
import json
import re

from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur
from test_p10_11_echelle_temporelle import fabriquer, JAN
from test_p10_11_menu_axes import MENU, ouvrir_menu, element, enregistrer


def poser(page, pid, eid, fn):
    p = serveur(page, pid)
    fn(element(p, eid))
    r = page.request.put(page.url.split("/projets/")[0] + "/api/projets/" + pid, data={"projet": p, "auteur": "Test", "base": p["trame"]["revision"]})
    assert r.ok, r.text()
    page.reload()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{eid}'] svg")


def labels(page, eid):
    return page.evaluate("id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${id}'] svg text.dm-workspace-chart__label, .dm-workspace-slide [data-dm-element-id='${id}'] svg .dm-workspace-chart__label text`)].map(t => t.textContent)", eid)


def test_double_clic_titre_axe_ouvre_le_menu_et_ecrit_au_meme_endroit(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-courbe']")
    fabriquer(page, pid, "el-courbe", {"s1": JAN}, {"title": "Date"})
    page.locator(".dm-workspace-slide [data-dm-element-id='el-courbe']").click()
    page.locator(".dm-workspace-slide [data-dm-element-id='el-courbe'] [data-chart-part=axisTitleX] text").dblclick()
    expect(page.locator(MENU)).to_be_visible()
    champ = page.locator(f"{MENU} [data-dm-ax=x-title]")
    expect(champ).to_be_focused()
    assert champ.input_value() == "Date"
    champ.fill("Période")
    champ.press("Tab")
    page.keyboard.press("Escape")
    assert element(enregistrer(page, pid), "el-courbe")["style"]["axisX"]["title"] == "Période"
    page.locator(".dm-workspace-slide [data-dm-element-id='el-courbe'] [data-chart-part=axisTitleX] text").dblclick()
    page.keyboard.press("Escape")
    # un double-clic ailleurs dans le graphique garde le comportement existant (aucun menu Axes)
    page.locator(".dm-workspace-slide [data-dm-element-id='el-courbe']").dblclick(position={"x": 5, "y": 5})
    expect(page.locator(MENU)).to_have_count(0)


def test_nuage_decimales_et_limites_numeriques_sans_perte_de_donnees(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-nuage']")
    avant = element(serveur(page, pid), "el-nuage")["content"]
    ouvrir_menu(page, "el-nuage")
    page.locator(f"{MENU} [data-dm-ax=x-decimals]").select_option("2")
    xs = [t for t in labels(page, "el-nuage") if re.fullmatch(r"\d+,\d+", t)]
    assert xs and any(re.fullmatch(r"\d+,\d{2}", t) for t in xs), xs
    page.locator(f"{MENU} [data-dm-ax=x-min-auto]").uncheck()
    page.locator(f"{MENU} [data-dm-ax=x-min]").fill("7"); page.locator(f"{MENU} [data-dm-ax=x-min]").press("Tab")
    page.locator(f"{MENU} [data-dm-ax=x-max-auto]").uncheck()
    page.locator(f"{MENU} [data-dm-ax=x-max]").fill("13"); page.locator(f"{MENU} [data-dm-ax=x-max]").press("Tab")
    page.wait_for_function("() => [...document.querySelectorAll(\"[data-dm-element-id='el-nuage'] svg text\")].some(t => t.textContent === '7,00')", timeout=3000)
    vals = [float(t.replace(",", ".")) for t in labels(page, "el-nuage") if re.fullmatch(r"\d+,\d{2}", t)]
    assert vals and min(vals) >= 7 and max(vals) <= 13, vals
    page.keyboard.press("Escape")
    e = element(enregistrer(page, pid), "el-nuage")
    assert e["content"] == avant                                                  # données jamais supprimées
    assert (e["style"]["axisX"]["min"], e["style"]["axisX"]["max"], e["style"]["axisX"]["format"]["decimals"]) == (7, 13, 2)
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-nuage'] svg")
    assert any(re.fullmatch(r"\d+,\d{2}", t) for t in labels(page, "el-nuage"))


def test_categories_ressemblant_a_des_dates_zeros_initiaux_et_vide(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-courbe']")
    # catégories textuelles qui ressemblent à des dates + zéros initiaux : type réel = catégories, texte jamais réinterprété
    fabriquer(page, pid, "el-courbe", {"s1": [("2026-01", 1), ("007", 2), ("010", 3), ("2026-02-30", 4)]}, {}, typ="column")

    def en_categories(e):
        e["content"]["xKind"] = "category"
        e["style"]["axisX"] = {"show": True, "title": None, "format": {"kind": "text", "decimals": 0, "currency": None}}
    poser(page, pid, "el-courbe", en_categories)
    ouvrir_menu(page, "el-courbe")
    assert page.locator(f"{MENU} .dm-axesmenu__badge").inner_text() == "Catégories"
    assert page.locator(f"{MENU} [data-dm-ax=x-timeScale]").count() == 0           # pas d'échelle temporelle sur des catégories
    txt = labels(page, "el-courbe")
    assert "007" in txt and "010" in txt and "2026-01" in txt, txt
    page.keyboard.press("Escape")
    # graphique vide : aucune exception, menu utilisable, rendu sans point
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    poser(page, pid, "el-courbe", lambda e: [s.update(cachedPoints=[]) for s in e["content"]["series"]])
    ouvrir_menu(page, "el-courbe")
    page.locator(f"{MENU} [data-dm-ax-tab=y]").click()
    page.keyboard.press("Escape")
    assert not erreurs, erreurs


def test_donnees_brutes_identiques_apres_reglages_axe_x(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-courbe']")
    fabriquer(page, pid, "el-courbe", {"s1": JAN}, {"timeScale": "time"})
    avant = json.dumps(element(serveur(page, pid), "el-courbe")["content"], sort_keys=True)
    ouvrir_menu(page, "el-courbe")
    page.locator(f"{MENU} [data-dm-ax=x-min-auto]").uncheck()
    page.locator(f"{MENU} [data-dm-ax=x-min]").fill("2026-01-02"); page.locator(f"{MENU} [data-dm-ax=x-min]").press("Tab")
    page.locator(f"{MENU} [data-dm-ax=x-timeScale]").select_option("index")
    page.keyboard.press("Escape")
    e = element(enregistrer(page, pid), "el-courbe")
    assert json.dumps(e["content"], sort_keys=True) == avant                      # la fenêtre masque l'affichage, jamais les données
    assert e["style"]["axisX"]["min"] == "2026-01-02" and e["style"]["axisX"]["timeScale"] == "index"
