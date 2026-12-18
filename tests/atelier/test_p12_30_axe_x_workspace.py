"""P12-30 — vrai Workspace : bloc « Disposition des libellés » sous « Limites », cadence mensuelle régulière, réglages persistés
(Annuler / Rétablir, F5, duplication), indépendance du zoom, recalcul au redimensionnement, données intactes, historique long."""
import datetime as dt
import os
from pathlib import Path

from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur
from test_p10_11_echelle_temporelle import fabriquer
from test_p10_11_menu_axes import MENU, element, enregistrer, ouvrir_menu

EID = "el-courbe"
DOSSIER = os.environ.get("TRAME_P12_30_PREUVES")


def quotidien(debut, fin):
    d, pts = dt.date.fromisoformat(debut), []
    while d <= dt.date.fromisoformat(fin):
        if d.weekday() < 5:
            pts.append((d.isoformat(), round(100 + len(pts) % 37 / 10, 2)))
        d += dt.timedelta(days=1)
    return pts


AN = quotidien("2025-12-01", "2026-11-30")
MOIS = ["janv", "févr", "mars", "avr", "mai", "juin", "juil", "août", "sept", "oct", "nov", "déc"]


def cap(page, nom, cible=None):
    if DOSSIER:
        Path(DOSSIER).mkdir(parents=True, exist_ok=True)
        (cible or page).screenshot(path=str(Path(DOSSIER) / f"{nom}.png"), animations="disabled")


def dispo(page, eid=EID):
    """(angle, police, unité, pas, état, libellés) réellement dessinés sur la slide."""
    g = page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] [data-dm-layout]")
    expect(g).to_have_count(1)
    a, f, u, s, ok = g.get_attribute("data-dm-layout").split("|")
    return int(a), float(f), u, int(s), ok, g.locator("text").all_text_contents()


def rangs(libelles):
    return [int(x.split()[1]) * 12 + MOIS.index(x.split()[0]) for x in libelles]


def regulier(libelles):
    return len({b - a for a, b in zip(rangs(libelles), rangs(libelles)[1:])}) <= 1


def regler(page, cle, valeur):
    page.locator(f"{MENU} [data-dm-ax={cle}]").select_option(valeur)


def mise_en_page(page, pid, largeur, hauteur):
    p = serveur(page, pid)                                                  # graphique testé seul sur la slide (captures lisibles)
    p["slides"][0]["elements"] = [e for e in p["slides"][0]["elements"] if e["elementId"] == EID]
    p["slides"][0]["elements"][0]["layout"].update(x=0.04, y=0.5, width=largeur, height=hauteur)
    r = page.request.put(page.url.split("/projets/")[0] + "/api/projets/" + pid, data={"projet": p, "auteur": "Test", "base": p["trame"]["revision"]})
    assert r.ok, r.text()
    page.reload()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")


def test_bloc_sous_limites_reglages_historique_f5_duplication(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}']")
    fabriquer(page, pid, EID, {"s1": AN}, marqueurs=False)
    mise_en_page(page, pid, 0.62, 0.45)
    avant = element(serveur(page, pid), EID)
    angle, police, unite, pas, ok, libelles = dispo(page)
    assert ok == "ok" and unite == "months" and regulier(libelles) and len(set(libelles)) == len(libelles) >= 4, libelles

    ouvrir_menu(page, EID)
    titres = page.locator(f"{MENU} .dm-axesmenu__coltitle").all_text_contents()
    assert titres.index("Disposition des libellés") == titres.index("Limites") + 1, titres
    boites = {t: page.locator(f"{MENU} .dm-axesmenu__coltitle", has_text=t).bounding_box() for t in ("Limites", "Disposition des libellés")}
    assert abs(boites["Limites"]["x"] - boites["Disposition des libellés"]["x"]) < 2 and boites["Disposition des libellés"]["y"] > boites["Limites"]["y"]
    for cle, attendu in (("x-layout-density", ["Automatique", "Aérée", "Dense"]), ("x-layout-fontmode", ["Automatique", "Personnalisée"]),
                         ("x-layout-angle", ["Automatique", "Horizontale (0°)", "Inclinée (30°)", "Inclinée (45°)", "Inclinée (60°)"])):
        assert page.locator(f"{MENU} [data-dm-ax={cle}] option").all_text_contents() == attendu
    assert page.locator(f"{MENU} [data-dm-ax=x-layout-font]").input_value() == "7"
    expect(page.locator(f"{MENU} [data-dm-ax=x-layout-effective]")).to_contain_text("Retenu :")
    cap(page, "menu_disposition")

    regler(page, "x-layout-angle", "60")
    assert dispo(page)[0] == 60
    regler(page, "x-layout-fontmode", "manual")
    regler(page, "x-layout-font", "11")
    assert dispo(page)[1] == 11
    regler(page, "x-layout-density", "sparse")
    a, f, _, _, _, aeres = dispo(page)
    assert (a, f) == (60, 11) and min(b - c for c, b in zip(rangs(aeres), rangs(aeres)[1:])) >= 2, aeres
    cap(page, "slide_60_aere", page.locator(".dm-workspace-slide"))
    page.keyboard.press("Escape")

    page.keyboard.press("Control+z")                                       # annule la densité seule
    assert dispo(page)[1] == 11 and len(dispo(page)[5]) > len(aeres)
    page.keyboard.press("Control+y")
    assert dispo(page)[5] == aeres

    p = enregistrer(page, pid)
    el = element(p, EID)
    assert el["style"]["axisX"]["labelLayout"] == {"angle": 60, "fontSizePt": 11, "density": "sparse"}
    assert el["content"] == avant["content"]                               # aucune donnée financière modifiée
    page.reload()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}'] svg")
    assert dispo(page)[5] == aeres and dispo(page)[:2] == (60, 11)

    connus = {e["elementId"] for s in p["slides"] for e in s["elements"]}
    page.locator(f".dm-workspace-slide [data-dm-element-id='{EID}']").click()
    page.keyboard.press("Control+d")
    page.wait_for_function("n => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length > n", arg=len(connus))
    p2 = enregistrer(page, pid)
    copie = next(e for s in p2["slides"] for e in s["elements"] if e["elementId"] not in connus)
    assert copie["style"]["axisX"]["labelLayout"] == el["style"]["axisX"]["labelLayout"]

    ouvrir_menu(page, copie["elementId"])                                  # retour à l'automatique : clé supprimée
    for cle in ("x-layout-angle", "x-layout-density", "x-layout-fontmode"):
        regler(page, cle, "auto")
    page.keyboard.press("Escape")
    p3 = enregistrer(page, pid)
    assert "labelLayout" not in element(p3, copie["elementId"])["style"]["axisX"]
    assert element(p3, EID)["style"]["axisX"]["labelLayout"] == el["style"]["axisX"]["labelLayout"]


def test_redimensionnement_recalcule_et_zoom_sans_effet(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}']")
    fabriquer(page, pid, EID, {"s1": quotidien("2023-12-01", "2026-11-30")}, marqueurs=False)   # 36 mois : la place disponible borne la densité
    nombres = []
    for largeur in (0.18, 0.4, 0.9):
        mise_en_page(page, pid, largeur, 0.4)
        angle, police, _, _, ok, libelles = dispo(page)
        assert ok == "ok" and regulier(libelles) and 7 <= police, (largeur, libelles)
        nombres.append(len(libelles))
        cap(page, f"largeur_{int(largeur * 100)}", page.locator(".dm-workspace-slide"))
    assert nombres == sorted(nombres) and nombres[0] < nombres[-1], nombres

    reference = dispo(page)
    for zoom in ("0.5", "1", "2"):
        page.locator("select:has(option[value=fit])").select_option(zoom)
        assert dispo(page) == reference, zoom
    page.set_viewport_size({"width": 1100, "height": 760})
    page.locator("select:has(option[value=fit])").select_option("fit")
    assert dispo(page) == reference


def test_historique_long_rapide_et_ancien_projet_sans_cle_nouvelle(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{EID}']")
    fabriquer(page, pid, EID, {"s1": quotidien("2006-12-01", "2026-11-30")}, marqueurs=False)
    mise_en_page(page, pid, 0.9, 0.4)
    angle, police, unite, pas, ok, libelles = dispo(page)
    assert ok == "ok" and len(libelles) == len(set(libelles)) >= 5, (unite, pas, libelles)
    duree = page.evaluate("""() => { const A = window.DeckMaker.workspace.axisX, n = 5200, days = [...Array(n).keys()].map(i => 13000 + i);
      const t = performance.now();
      A.layoutDates({days, fmt: 'monthYear', ticks: null, time: false, xs: e => days.map((d, i) => 30 + e + i * (800 - e) / (n - 1)),
        minX: 4, maxX: 840, edge: 2, maxExtra: 100, maxHeight: 62, font: 8.5, fixed: false, minFont: 7, angle: 'auto', density: 'auto',
        family: 'Calibri', bold: false, label: i => A.formatDate(days[i], 'monthYear')});
      return performance.now() - t; }""")
    print(f"layoutDates 5200 observations : {duree:.0f} ms ; retenu {unite}/{pas} {angle}° {police} pt")
    assert duree < 1500, duree
    enregistrer(page, pid)
    assert "labelLayout" not in element(serveur(page, pid), EID)["style"]["axisX"]
