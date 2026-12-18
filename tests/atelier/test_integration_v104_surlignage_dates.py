"""Intégration Phase 10 V104 (P10-17 surlignage V103 + P10-25 dates des graphiques V102) — scénarios CROISÉS dans la vraie application
(serveur isolé, port éphémère, dossier temporaire, faux DataLoader synthétique ZZFnn ; horloge de Paris = 31/08/2026) :
A. graphique à deux séries : périodes / fréquences (commun hebdomadaire, s2 individuelle 3M trimestrielle) puis surlignage du titre, du titre d'axe,
   des graduations et des étiquettes ; liaisons, périodes, fréquences et points inchangés ; Annuler / Rétablir sur toute la pile ; F5 ; export PPTX natif.
B. tableau lié (P10-26) avec formule : surlignage des cellules, aperçu de dates ON / Annuler ; styles, formules, sources intacts ; F5.
Aides et fixtures des deux agents réutilisées telles quelles."""
import base64
import datetime as dt
import io
import json
import os
import zipfile

os.environ.setdefault("TRAME_EXPORT_PPTX", "1")   # lu à la construction de Settings du serveur de test
os.environ.setdefault("TRAME_EXPORT_PDF", "1")

from lxml import etree  # noqa: E402
from playwright.sync_api import expect  # noqa: E402

from test_p9_06_sidebar_graphiques import app, ouvrir_donnees, sidebar  # noqa: F401,E402
from test_phase5_sidebar_donnees import (  # noqa: F401,E402
    trame, ouvrir, ouvrir_sidebar_clic_droit, sidebar as volet_tableau, valeurs_slide, enregistrer_et_lire, tableau, etat_historique, cellule as grille)
from test_p9_07_catalogue_dates_graphiques import projet, graphique, liaison, enregistrer  # noqa: E402
from test_p9_07_cloture_d2_d4 import regles, ouvrir_dates  # noqa: E402
from test_p10_25_sidebar_dates_graphiques import ds, attendre, lignes, valider as valider_graphique, dernier_par, D, SEMAINE, TRIM, val  # noqa: E402
from test_p10_26_sidebar_dates import horloge, lier_niveau, valider as valider_tableau, attendre_lecture  # noqa: E402
from test_p10_26_apercu_formules import saisir  # noqa: E402
from test_p6_batch02_textes import capture  # noqa: E402

JAUNE = "#FFFF00"
RUBAN = ".dm-workspace-ribbon"
UNDO, REDO = "[data-ref=btnUndo]", "[data-ref=btnRedo]"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"


def noeud(eid):
    return f".dm-workspace-slide [data-dm-element-id='{eid}']"


def surligner(page):
    page.locator(RUBAN).get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(f"{RUBAN} [aria-label='Surlignage'] .dm-workspace-color__main").first.click()


def rects(page, eid, part, key=None):
    return page.locator(f"{noeud(eid)} rect[data-dm-hl-rect][data-chart-part='{part}']" + (f"[data-chart-key='{key}']" if key else "")).count()


def titre_surligne(page, eid):
    return page.locator(f"{noeud(eid)} [data-chart-part='title'] rect[fill='{JAUNE}']").count()


def temporel(e):
    """Tout ce que P10-25 possède : liaisons (source, période, fréquence), séries et points mis en cache."""
    return json.dumps({"bindings": e["bindings"], "series": e["content"].get("series")}, sort_keys=True)


def surlignages(e):
    st = e["style"]
    h = lambda o: (o or {}).get("highlightColor")  # noqa: E731
    return json.dumps({"title": h(st.get("titleStyle")), "axX": h((st.get("axisX") or {}).get("titleStyle")), "axY": h((st.get("axisY") or {}).get("labelStyle")),
                       "s2": h(((st.get("seriesStyles") or {}).get("s2") or {}).get("dataLabels"))}, sort_keys=True)


def maj_style(page, pid, eid, js):
    page.evaluate("""async ([id, eid, js]) => { const p = await (await fetch('api/projets/' + id)).json();
      const e = p.slides[0].elements.find(x => x.elementId === eid); new Function('e', js)(e);
      const r = await fetch('api/projets/' + id, {method: 'PUT', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})}); if (!r.ok) throw new Error(await r.text()); }""", [pid, eid, js])
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}']")


def exporter(page, pid, quoi, nom):
    p = projet(page, pid)
    b64 = page.evaluate("""async ([id, rev, quoi]) => { const r = await fetch('api/projets/' + id + '/export.' + quoi, { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ revision: rev, confirmations: ['origine-indisponible'] }) });
      if (!r.ok) return 'ERREUR ' + r.status + ' ' + await r.text();
      const b = new Uint8Array(await r.arrayBuffer()); let s = ''; for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000)); return btoa(s); }""",
                        [pid, p["trame"]["revision"], quoi])
    assert not b64.startswith("ERREUR"), b64
    blob = base64.b64decode(b64)
    d = os.environ.get("TRAME_P6_AUDIT_DIR")
    if d:
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, f"{nom}.{quoi}"), "wb") as f:
            f.write(blob)
    return blob


def test_a_graphique_periodes_frequences_puis_surlignages_undo_redo_f5_export(app):
    page, pid, ids = app()
    eid = ids["Combiné"]
    N = noeud(eid)
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    un_an = {"kind": "offset", "n": 1, "unit": "years"}
    regles(page, pid, eid, {"seriesId": "fixture_fonds|ZZF04 XX|NAV", "dateRule": un_an}, {"seriesId": "fixture_fonds|ZZF02 XX|NAV", "dateRule": un_an})
    maj_style(page, pid, eid, "e.style.title = 'Fonds synthétiques'; e.style.showTitle = true; e.style.axisX = Object.assign(e.style.axisX || {}, { title: 'Date' });"
                              " e.style.seriesStyles = e.style.seriesStyles || {}; e.style.seriesStyles.s2 = Object.assign(e.style.seriesStyles.s2 || {}, { dataLabels: { show: true } });")
    # étiquettes de s2 seulement : avec ~53 points hebdomadaires sur s1, la protection anti-chevauchement (protectLabels) masquerait toutes les étiquettes
    # 1. P10-25 : commun 1 an hebdomadaire ; s2 individuelle 3M trimestrielle
    ouvrir_dates(page, eid); page.wait_for_selector(".dm-cdp .dm-ds--chart [data-ds=presets] button"); attendre(page)
    d = sidebar(page)
    ds(page, "frequency").select_option("weekly"); attendre(page)
    ds(page, "scope").select_option(index=2)
    d.locator("[data-ds-preset='3m']").click(); ds(page, "frequency").select_option("quarterly"); attendre(page)
    ds(page, "scope").select_option("all"); attendre(page)
    hebdo, trim = dernier_par(D("2025-08-31"), D("2026-08-31"), SEMAINE), dernier_par(D("2026-05-31"), D("2026-08-31"), TRIM)
    assert lignes(page) == [f"{len(hebdo)} pts", f"{len(trim)} pts"] and len(trim) == 2
    assert d.locator(".dm-ds .resultline .rtype").all_inner_texts() == ["Commun · Hebdomadaire", "Perso. · Trimestrielle"]
    valider_graphique(page)
    g1 = graphique(enregistrer(page, pid), eid)
    b1, s1 = liaison(g1, "s1")
    b2, s2 = liaison(g1, "s2")
    assert b1["dateRule"] == un_an and b1["frequency"] == "weekly" and b1["seriesId"].endswith("ZZF04 XX|NAV")
    assert b2["dateRule"] == {"kind": "offset", "n": 3, "unit": "months"} and b2["frequency"] == "quarterly" and b2["seriesId"].endswith("ZZF02 XX|NAV")
    assert [p["x"] for p in s1["cachedPoints"]] == [j.isoformat() for j in hebdo] and [p["x"] for p in s2["cachedPoints"]] == [j.isoformat() for j in trim]
    assert [p["y"] for p in s1["cachedPoints"]] == [val(4, j) for j in hebdo] and [p["y"] for p in s2["cachedPoints"]] == [val(2, j) for j in trim]   # valeurs réelles, sans fuite entre séries
    t0 = temporel(g1)
    capture(page, "v104-A1-graphique-periodes-frequences")
    # 2. P10-17 : titre, titre d'axe X, graduations Y, étiquettes de s2 — quatre pas d'annulation
    page.keyboard.press("Escape")
    for cible in (f"{N} [data-chart-part='title'] text", f"{N} [data-chart-part='axisTitleX'] text", f"{N} text[data-chart-part='axisY']",
                  f"{N} text.dm-workspace-chart__datalabel[data-chart-key='s2']"):
        page.locator(N).click(position={"x": 6, "y": 6})                                                 # le graphique, puis son composant (parcours P10-17)
        page.wait_for_timeout(450)                                                                        # pas de double-clic (édition du titre)
        page.locator(cible).first.click()
        surligner(page)
    g2 = graphique(enregistrer(page, pid), eid)
    st = g2["style"]
    assert st["titleStyle"]["highlightColor"] == JAUNE and st["axisX"]["titleStyle"] == {"highlightColor": JAUNE}
    assert st["axisY"]["labelStyle"] == {"highlightColor": JAUNE} and st["seriesStyles"]["s2"]["dataLabels"] == {"show": True, "highlightColor": JAUNE}
    assert "dataLabels" not in (st["seriesStyles"].get("s1") or {})                                       # aucune fuite vers l'autre série
    assert temporel(g2) == t0                                                                             # périodes, fréquences, sources, points intacts
    n_y = page.locator(f"{N} text[data-chart-part='axisY']").count()
    assert titre_surligne(page, eid) == 1 and rects(page, eid, "axisTitleX") == 1 and rects(page, eid, "axisY") == n_y and rects(page, eid, "series", "s2") == len(trim)
    capture(page, "v104-A2-graphique-surlignages")
    h2 = surlignages(g2)
    # 3. Annuler x5 : les quatre surlignages puis l'opération Dates ; Rétablir x5 : état identique
    for _ in range(4):
        page.locator(UNDO).click()
    g3 = graphique(enregistrer(page, pid), eid)
    assert surlignages(g3) == json.dumps({"title": None, "axX": None, "axY": None, "s2": None}, sort_keys=True), surlignages(g3)
    assert temporel(g3) == t0                                                                             # l'annulation du surlignage ne touche pas aux dates
    page.locator(UNDO).click()
    g4 = graphique(enregistrer(page, pid), eid)
    assert "frequency" not in liaison(g4, "s1")[0] and liaison(g4, "s1")[0]["dateRule"] == un_an and liaison(g4, "s2")[0]["dateRule"] == un_an
    for _ in range(5):
        page.locator(REDO).click()
    g5 = graphique(enregistrer(page, pid), eid)
    assert temporel(g5) == t0 and surlignages(g5) == h2
    # 4. F5 : surlignages ET règles temporelles persistent ; étape Dates relue sans modification
    page.reload(); page.wait_for_selector(f"{N} svg")
    assert titre_surligne(page, eid) == 1 and rects(page, eid, "axisTitleX") == 1 and rects(page, eid, "axisY") == n_y and rects(page, eid, "series", "s2") == len(trim)
    g6 = projet(page, pid)
    assert temporel(graphique(g6, eid)) == t0 and surlignages(graphique(g6, eid)) == h2
    capture(page, "v104-A3-apres-F5")
    ouvrir_dates(page, eid); page.wait_for_selector(".dm-cdp .dm-ds--chart [data-ds=presets] button"); attendre(page)
    assert sidebar(page).locator(".dm-ds .resultline .rtype").all_inner_texts() == ["Commun · Hebdomadaire", "Perso. · Trimestrielle"]
    sidebar(page).locator("[data-act=cancel]").click(); page.wait_for_selector(".dm-cdp[data-step=grid]")
    assert projet(page, pid) == g6                                                                        # réouverture + Annuler : rien d'écrit
    # 5. export PowerPoint NATIF : surlignages présents, points = points mis en cache (fréquences respectées), aucune image
    blob = exporter(page, pid, "pptx", "v104-A-export")
    z = zipfile.ZipFile(io.BytesIO(blob))
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")]
    xml = etree.fromstring(z.read(next(n for n in z.namelist() if n.startswith("ppt/charts/chart") and n.endswith(".xml"))))
    hl = [h[0].get("val") for h in xml.iter(A + "highlight")]
    assert hl.count("FFFF00") >= 4, hl                                                                    # titre, titre d'axe, graduations, étiquettes s2
    nb = sorted(int(s.find(f"{C}val/{C}numRef/{C}numCache/{C}ptCount").get("val")) for s in xml.iter(C + "ser") if s.find(f"{C}val/{C}numRef/{C}numCache/{C}ptCount") is not None)
    assert nb and all(n >= len(trim) for n in nb), nb
    pdf = exporter(page, pid, "pdf", "v104-A-export")
    assert pdf[:5] == b"%PDF-" and len(pdf) > 5000
    assert not erreurs, erreurs


def test_b_tableau_surlignage_dates_apercu_formule_f5(ouvrir):
    erreurs = []
    page, pid, ids = ouvrir([{"nom": "T", "lignes": 2, "colonnes": 3}])
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    eid = ids[0]
    horloge(page)
    saisir(page, eid, "r1", "c3", "=A1*2")
    page.keyboard.press("Escape")
    ouvrir_sidebar_clic_droit(page, eid)
    lier_niveau(page, "L1C1", "ZZF01 XX")
    valider_tableau(page)
    page.keyboard.press("Escape")
    j0 = enregistrer_et_lire(page, pid)
    t0 = tableau(j0, eid)
    # 1. surlignage de la cellule liée et de la cellule à formule (plage A1:C1)
    cel = lambda r, c: page.locator(f"{noeud(eid)} td[data-dm-row='{r}'][data-dm-col='{c}']")  # noqa: E731
    cel("r1", "c1").click(); cel("r1", "c3").click(modifiers=["Shift"])
    surligner(page)
    t1 = tableau(enregistrer_et_lire(page, pid), eid)
    hl = {(r, c) for r, cs in (t1["style"].get("cellStyles") or {}).items() for c, s in cs.items() if s.get("highlightColor") == JAUNE}
    assert hl == {("r1", "c1"), ("r1", "c2"), ("r1", "c3")}
    assert t1["content"] == t0["content"] and t1["bindings"] == t0["bindings"]                         # valeurs, formule, liaison, règle de date
    assert t1["content"]["rows"][0]["cells"]["c3"]["formula"]["expr"] == "=A1*2"
    v1 = valeurs_slide(page, eid)
    capture(page, "v104-B1-tableau-surligne")
    # 2. Dates du tableau : aperçu ON (formule recalculée dans la copie d'affichage), puis Annuler : aucune écriture
    hist = etat_historique(page)
    ouvrir_sidebar_clic_droit(page, eid)
    grille(page, "L1C1").click()
    volet_tableau(page).locator("[data-act=dates]").click(); page.wait_for_selector(".dm-ds [data-ds=perf]"); attendre_lecture(page)
    volet_tableau(page).locator(".dm-ds [data-ds-preset='1m']").click(); attendre_lecture(page)
    volet_tableau(page).locator("[data-act=preview]").click()
    page.wait_for_selector(".dm-workspace-cell--apercu")
    va = valeurs_slide(page, eid)
    assert va["r1|c1"] != v1["r1|c1"] and va["r1|c3"] != v1["r1|c3"]                                      # aperçu : formule recalculée
    capture(page, "v104-B2-apercu-dates-surlignage")
    assert etat_historique(page) == hist and tableau(projet(page, pid), eid) == t1                          # aperçu : aucune écriture (lecture serveur seule)
    volet_tableau(page).locator("[data-act=preview]").click()                                                    # aperçu OFF
    page.wait_for_function("() => !document.querySelector('.dm-workspace-cell--apercu')")
    assert page.locator(f"{noeud(eid)} td .dm-workspace-cell__hl").count() == 3                             # surlignage rendu de nouveau
    volet_tableau(page).locator("[data-act=cancel]").click(); page.wait_for_selector(".dm-tdp[data-step=grid]")
    page.keyboard.press("Escape")
    assert valeurs_slide(page, eid) == v1
    t2 = tableau(enregistrer_et_lire(page, pid), eid)
    assert t2 == t1                                                                                        # styles, formules, sources intacts
    # 3. F5
    page.add_init_script("window.TRAME_PARIS_TODAY = '2026-08-31'")
    page.reload(); page.wait_for_selector(f"{noeud(eid)} td")
    assert valeurs_slide(page, eid) == v1 and tableau(enregistrer_et_lire(page, pid), eid) == t1
    assert page.locator(f"{noeud(eid)} td .dm-workspace-cell__hl").count() == 3
    capture(page, "v104-B3-apres-F5")
    assert not erreurs, erreurs
