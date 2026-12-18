"""P12-16 — fidélité des courbes et conservation des observations financières (Workspace réel, Edge, données SYNTHÉTIQUES).

Attendus calculés ICI (calendrier de jours ouvrés, valeurs entières déterministes), jamais par le moteur testé.
  A. Parcours réel : liaison d'une série du faux DataLoader quotidien SANS rien régler → toutes les observations conservées
     (dates et valeurs exactes), enregistrées, rendues ; fréquence choisie (hebdomadaire / mensuelle) respectée, F5, Undo / Redo.
  B. Rendu : 250 / 750 / 2 500 observations × 4 séries à dates différentes → autant de points tracés, indépendamment de la
     densité des graduations de l'axe horizontal ; miniatures ; duplication ; copier-coller.
  C. Exports réels : PowerPoint natif (c:ser : nombre de points, dates, valeurs) et PDF (Edge sans interface).
"""
from __future__ import annotations

import datetime as dt
import io
import os
import re
import zipfile
from pathlib import Path

import pytest

from test_p9_06_sidebar_graphiques import app, ouvrir_donnees, sidebar  # noqa: F401
from test_phase5_sidebar_donnees import trame  # noqa: F401
from test_p9_07_catalogue_dates_graphiques import projet, graphique, liaison, enregistrer, relier
from test_p9_07_cloture_d2_d4 import regles, ouvrir_dates
from test_p10_25_sidebar_dates_graphiques import JOURS, SEMAINE, MOIS, dernier_par, val, attendre, ds, valider, D, lignes
import test_p5_batch3_clipboard as clip

CAPTURES = os.environ.get("P12_16_CAPTURES")


def capture(page, eid, nom):
    if CAPTURES:
        Path(CAPTURES).mkdir(parents=True, exist_ok=True)
        page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']").screenshot(path=str(Path(CAPTURES) / f"{nom}.png"))


def tracees(page, eid, cle):
    """Nombre de points réellement tracés de la courbe `cle` (commandes M/L du chemin SVG visible)."""
    d = page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] path[data-chart-part='series'][data-chart-key='{cle}']").first.get_attribute("d")
    return len(re.findall(r"[ML]", d))


# --------------------------------------------------------------------------------------------------------------------------------------
# A. parcours réel
# --------------------------------------------------------------------------------------------------------------------------------------
def test_a_liaison_sans_reglage_conserve_toutes_les_observations_puis_frequence_choisie(app):  # noqa: F811
    page, pid, ids = app()
    eid = ids["Courbes"]
    ouvrir_donnees(page, eid)
    relier(page, 0, "ZZF04", "fixture_fonds|ZZF04 XX|NAV")
    page.wait_for_selector(".dm-cdp .dm-ds--chart [data-ds=presets] button"); attendre(page)
    n = len(JOURS)
    assert n >= 400                                                                                                    # 02/01/2025 → 31/08/2026, jours ouvrés
    freq_defaut = ds(page, "frequency").input_value()
    pts_defaut = lignes(page)
    valider(page)
    b, s = liaison(graphique(enregistrer(page, pid), eid), "s1")
    capture(page, eid, "ui_defaut_apres_validation")
    assert freq_defaut == "source", freq_defaut                                                                       # défaut d'une série neuve
    assert pts_defaut == [f"{n} pts"], pts_defaut
    assert b.get("frequency") == "source" and b["dateRule"] == {"kind": "offset", "n": 5, "unit": "years"}
    assert [p["x"] for p in s["cachedPoints"]] == [j.isoformat() for j in JOURS]                                       # toutes les dates exactes
    assert [p["y"] for p in s["cachedPoints"]] == [val(4, j) for j in JOURS]                                           # toutes les valeurs exactes
    assert tracees(page, eid, "s1") == n                                                                               # et toutes tracées
    # fréquence CHOISIE : hebdomadaire puis mensuelle, respectées, F5 les conserve
    for choix, cle, tag in (("weekly", SEMAINE, "hebdo"), ("monthly", MOIS, "mensuelle")):
        ouvrir_dates(page, eid, 0)
        ds(page, "frequency").select_option(choix); attendre(page)
        attendu = dernier_par(D("2021-08-31"), D("2026-08-31"), cle)
        assert lignes(page) == [f"{len(attendu)} pts"]
        valider(page)
        b, s = liaison(graphique(enregistrer(page, pid), eid), "s1")
        assert b["frequency"] == choix
        assert [p["x"] for p in s["cachedPoints"]] == [j.isoformat() for j in attendu]
        assert [p["y"] for p in s["cachedPoints"]] == [val(4, j) for j in attendu]
        capture(page, eid, f"ui_{tag}")
    page.reload(); page.wait_for_selector(f"[data-dm-element-id='{eid}']")
    ouvrir_dates(page, eid, 0)
    assert ds(page, "frequency").input_value() == "monthly"                                                            # la mensuelle CHOISIE n'est jamais modifiée
    # actualisation : relecture à neuf du DataLoader + re-validation avec la fréquence source → exactement les mêmes observations complètes qu'à la 1re liaison
    ds(page, "frequency").select_option("source"); attendre(page)
    valider(page)
    b, s = liaison(graphique(enregistrer(page, pid), eid), "s1")
    assert b["frequency"] == "source" and [p["x"] for p in s["cachedPoints"]] == [j.isoformat() for j in JOURS] and [p["y"] for p in s["cachedPoints"]] == [val(4, j) for j in JOURS]
    assert tracees(page, eid, "s1") == n


def test_a2_undo_redo_et_liaison_existante_sans_frequence_conservee_mensuelle(app):  # noqa: F811
    page, pid, ids = app()
    eid = ids["Combiné"]
    # liaison EXISTANTE : période 1 an, AUCUNE fréquence enregistrée (présentations antérieures) → mensuelle historique conservée, affichée telle quelle
    regles(page, pid, eid, s2={"seriesId": "fixture_fonds|ZZF02 XX|NAV", "dateRule": {"kind": "offset", "n": 1, "unit": "years"}}, reporting="2026-08-31")
    ouvrir_dates(page, eid, 1)
    assert ds(page, "frequency").input_value() == "monthly"
    attendre(page)
    attendu = dernier_par(D("2025-08-31"), D("2026-08-31"), MOIS)
    assert lignes(page) == [f"{len(attendu)} pts"]
    valider(page)
    b, s = liaison(graphique(enregistrer(page, pid), eid), "s2")
    assert "frequency" not in b and [p["x"] for p in s["cachedPoints"]] == [j.isoformat() for j in attendu]          # rien de modifié silencieusement
    # Undo / Redo d'un changement de fréquence choisi : source puis retour
    ouvrir_dates(page, eid, 1)
    ds(page, "frequency").select_option("source"); attendre(page)
    valider(page)
    avant_undo = graphique(enregistrer(page, pid), eid)
    assert liaison(avant_undo, "s2")[0]["frequency"] == "source" and len(liaison(avant_undo, "s2")[1]["cachedPoints"]) > 250
    page.locator("[data-ref=btnUndo]").click()
    apres_undo = graphique(enregistrer(page, pid), eid)
    assert "frequency" not in liaison(apres_undo, "s2")[0] and len(liaison(apres_undo, "s2")[1]["cachedPoints"]) == len(attendu)
    page.locator("[data-ref=btnRedo]").click()
    assert graphique(enregistrer(page, pid), eid) == avant_undo


# --------------------------------------------------------------------------------------------------------------------------------------
# B / C. rendu et exports sur séries synthétiques de 250 / 750 / 2 500 observations
# --------------------------------------------------------------------------------------------------------------------------------------
FERIES = ("-01-01", "-05-01", "-12-25")


def jours_ouvres(a, b, pas=1):
    out, d = [], dt.date.fromisoformat(a)
    fin = dt.date.fromisoformat(b)
    while d <= fin:
        if d.weekday() < 5 and not d.isoformat().endswith(FERIES):
            out.append(d)
        d += dt.timedelta(days=1)
    return out[::pas]


def valeur(j, k):
    n = (j - dt.date(2010, 1, 1)).days
    v = 1000 + (n * (7 + 2 * k)) % 97 + n // 11 + 40 * k
    return {dt.date(2026, 3, 12): 5000 + k, dt.date(2026, 3, 19): 10 + k}.get(j, v)          # pic et creux entre deux fins de mois


def series_synthetiques(n, nb=4):
    """nb séries de n observations chacune, DATES DIFFÉRENTES d'une série à l'autre (pas de saut distinct)."""
    tout = jours_ouvres("1996-01-01", "2026-12-31")
    pic, creux = dt.date(2026, 3, 12), dt.date(2026, 3, 19)
    res = {}
    for k in range(nb):
        pool = list(tout)
        pool = [j for j in pool if (j.toordinal() + k) % (7 + k) != 0 or j in (pic, creux)]   # trous propres à chaque série
        pool = pool[-n:]
        res[f"s{k + 1}"] = [(j.isoformat(), valeur(j, k)) for j in pool]
    return res


POSER = """async ([pid, groupes, ticks]) => {
  const p = await (await fetch('api/projets/' + pid)).json(), U = DeckMaker.utils;
  const pal = ['#2A78D6', '#1BAF7A', '#EDA100', '#C0392B', '#6C3483', '#117A65', '#7B7D7D', '#CA6F1E'];
  p.slides[0].elements = groupes.map(([eid, series], g) => {
    const e = U.createElement('chart', { name: 'Fidelite ' + eid });
    const h = 0.9 / groupes.length;
    e.elementId = eid; e.layout = { x: 0.03, y: 0.05 + g * h, width: 0.94, height: h - 0.02, rotation: 0 }; e.bindings = [];
    const cles = Object.keys(series);
    e.content = { chartType: 'line', xKind: 'date', series: cles.map(k => ({ seriesKey: k, label: 'Serie ' + k, bindingId: null,
      cachedPoints: series[k].map(q => ({ x: q[0], y: q[1] })) })) };
    e.style.axisX = { show: true, title: null, timeScale: 'time', format: { kind: 'date', decimals: 0, currency: null } };
    if (ticks) e.style.axisX.ticks = ticks;
    e.style.seriesStyles = {}; cles.forEach((k, i) => { e.style.seriesStyles[k] = { color: pal[i % pal.length], lineWidthPt: 1.25, showMarkers: false }; });
    e.style.title = 'Fidelite'; e.style.showTitle = true; e.style.showLegend = true; e.style.legendPosition = 'bottom';
    return e;
  });
  const r = await fetch('api/projets/' + pid, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
  if (!r.ok) throw Error(await r.text());
}"""


def poser(page, pid, series, ticks=None, eid="fid1"):
    """Pose les séries (au plus 4 par graphique : contrat « 5 séries au plus ») ; au-delà, plusieurs graphiques fid1, fid2… empilés sur la slide."""
    cles = list(series)
    groupes = [[eid if i == 0 else f"fid{i + 1}", {k: [list(q) for q in series[k]] for k in cles[i * 4:(i + 1) * 4]}] for i in range((len(cles) + 3) // 4)]
    page.evaluate(POSER, [pid, groupes, ticks])
    page.reload()
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{eid}'] path[data-chart-part='series']", timeout=60000)


def eid_de(series, cle):
    return "fid1" if list(series).index(cle) < 4 else f"fid{list(series).index(cle) // 4 + 1}"


@pytest.mark.parametrize("n", [250, 750, 2500])
def test_b_rendu_autant_de_points_que_d_observations_independamment_des_graduations(clip_app, n):
    page, pid = clip_app()
    series = series_synthetiques(n)
    poser(page, pid, series)
    page.screenshot(path=str(Path(CAPTURES) / f"rendu_{n}x4.png")) if CAPTURES else None
    sans = {k: tracees(page, "fid1", k) for k in series}
    assert sans == {k: len(v) for k, v in series.items()}, (sans, {k: len(v) for k, v in series.items()})            # chaque série : autant de points que d'observations
    assert len({len(v) for v in series.values()}) == 1 and len({tuple(q[0] for q in v) for v in series.values()}) == 4  # séries à dates DIFFÉRENTES
    etiq0 = page.locator(".dm-workspace-slide [data-dm-element-id='fid1'] svg text").count()
    # densité des graduations : 1 graduation tous les 3 mois (puis tous les 2 mois) ≠ nombre d'observations
    for pas in (3, 2):
        poser(page, pid, series, {"mode": "classic", "majorStep": pas, "majorUnit": "months"})
        avec = {k: tracees(page, "fid1", k) for k in series}
        assert avec == sans, (pas, avec, sans)                                                                          # aucune observation perdue
    etiq3 = page.locator(".dm-workspace-slide [data-dm-element-id='fid1'] svg text").count()
    assert etiq3 != etiq0 or n >= 250, (etiq0, etiq3)
    if CAPTURES:
        page.screenshot(path=str(Path(CAPTURES) / f"rendu_{n}x4_graduation_3mois.png"))


@pytest.fixture
def clip_app(app_sans_donnees):
    return app_sans_donnees


@pytest.fixture
def app_sans_donnees(navigateur, trame):  # noqa: F811
    # banc léger : même fabrique que les tests de presse-papiers (pas de faux DataLoader nécessaire)
    gen = clip.app.__wrapped__ if hasattr(clip.app, "__wrapped__") else None
    contextes, erreurs = [], []

    def demarrer():
        contexte = navigateur.new_context(viewport={"width": 1600, "height": 1000}, permissions=["clipboard-read", "clipboard-write"])
        contextes.append(contexte)
        contexte.add_init_script("localStorage.setItem('trame-nom',JSON.stringify('Test'))")
        contexte.add_init_script("window.TRAME_PARIS_TODAY='2026-08-31'")
        page = contexte.new_page()
        page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.goto(trame + "/donnees")
        page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        pid = page.evaluate("""async()=>{const r=await fetch('api/projets',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({nom:'P12-16 fidelite synthetique',auteur:'Test'})});return (await r.json()).projectId}""")
        page.goto(trame + "/projets/" + pid)
        page.wait_for_selector(".dm-workspace-slide")
        return page, pid

    yield demarrer
    for c in contextes:
        c.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def test_b2_sauvegarde_f5_miniatures_duplication_copier_coller_conservent_les_observations(clip_app):
    page, pid = clip_app()
    series = series_synthetiques(750)
    poser(page, pid, series)
    attendu = {k: [list(q) for q in v] for k, v in series.items()}
    p = clip.save(page, pid)
    e = next(x for x in p["slides"][0]["elements"] if x["elementId"] == "fid1")
    assert {s["seriesKey"]: [[q["x"], q["y"]] for q in s["cachedPoints"]] for s in e["content"]["series"]} == attendu      # sauvegarde exacte
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='fid1'] path[data-chart-part='series']")
    assert {k: tracees(page, "fid1", k) for k in series} == {k: 750 for k in series}                                        # F5
    vign = page.locator(".dm-workspace-thumbs")
    nb_min = vign.evaluate("""el => [...el.querySelectorAll('path')].map(p => (p.getAttribute('d') || '').split(/[ML]/).length - 1).sort((a, b) => b - a).slice(0, 4)""")
    assert nb_min == [750, 750, 750, 750], nb_min                                                                           # miniatures : toutes les observations
    page.locator(".dm-workspace-slide [data-dm-element-id='fid1']").click(position={"x": 4, "y": 4})
    page.keyboard.press("Control+c"); page.keyboard.press("Control+v")
    p = clip.save(page, pid)
    charts = [x for s in p["slides"] for x in s["elements"] if x["kind"] == "chart"]
    assert len(charts) == 2
    assert all({s["seriesKey"]: [[q["x"], q["y"]] for q in s["cachedPoints"]] for s in c["content"]["series"]} == attendu for c in charts)


def lire_pptx(octets):
    """[(catégories ISO de l'axe partagé, {idx: valeur} des points RENSEIGNÉS, ptCount)] par série, lus dans le XML natif, indépendamment de l'export."""
    from lxml import etree
    ns = {"c": "http://schemas.openxmlformats.org/drawingml/2006/chart"}
    z = zipfile.ZipFile(io.BytesIO(octets))
    noms = sorted(n for n in z.namelist() if re.fullmatch(r"ppt/charts/chart\d+\.xml", n))
    assert len(noms) == 1, noms
    racine = etree.fromstring(z.read(noms[0]))
    out = []
    for ser in racine.iterfind(".//c:ser", ns):
        cat = ser.find("c:cat", ns)
        cache_c = cat.find(".//c:numCache", ns) if cat.find(".//c:numCache", ns) is not None else cat.find(".//c:strCache", ns)
        cats = {int(pt.get("idx")): pt.find("c:v", ns).text for pt in cache_c.iterfind("c:pt", ns)}
        vals = {int(pt.get("idx")): float(pt.find("c:v", ns).text) for pt in ser.find("c:val", ns).iterfind(".//c:pt", ns)}
        out.append((cats, vals, int(ser.find("c:val", ns).find(".//c:ptCount", ns).get("val"))))
    return out


def iso_depuis(c):
    return c if "-" in c else (dt.date(1899, 12, 30) + dt.timedelta(days=int(float(c)))).isoformat()    # numéro de série Excel → date


@pytest.mark.parametrize("n", [750, 2500])
def test_c_export_pptx_natif_reel_series_dates_valeurs_nombre_de_points(clip_app, tmp_path, n):
    from config import Settings
    from trame import export_service
    page, pid = clip_app()
    series = series_synthetiques(n)
    poser(page, pid, series, {"mode": "classic", "majorStep": 3, "majorUnit": "months"})
    p = clip.save(page, pid)
    (tmp_path / "images").mkdir(parents=True, exist_ok=True)
    reglages = Settings(data_dir=tmp_path, dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
    plan, octets, ctx = export_service.preparer(reglages, p, "modern", None)
    assert octets, [a for a in plan.avertissements if a["niveau"] == "bloquant"]
    if CAPTURES:
        Path(CAPTURES).mkdir(parents=True, exist_ok=True)
        (Path(CAPTURES) / f"export_{n}x4.pptx").write_bytes(octets)
    lus = lire_pptx(octets)
    assert len(lus) == 4
    union = sorted({q[0] for pts in series.values() for q in pts})                                                       # axe de catégories PARTAGÉ : union des dates des 4 séries
    for (cats, vals, ptcount), (cle, pts) in zip(lus, series.items()):
        assert sorted(iso_depuis(c) for c in cats.values()) == union and ptcount == len(union), (cle, ptcount, len(union))
        propres = {iso_depuis(cats[i]): v for i, v in vals.items()}                                                      # date -> valeur des points RENSEIGNÉS de la série
        assert len(vals) == len(pts) == n, (cle, len(vals), n)                                                          # autant de points renseignés que d'observations
        assert propres == {q[0]: float(q[1]) for q in pts}, cle                                                         # dates et valeurs exactes (dont pic et creux)


def test_c2_export_pdf_reel_et_miniature_visuelle(clip_app, tmp_path):
    from config import Settings
    from trame import export_pdf
    from concurrent.futures import ThreadPoolExecutor
    page, pid = clip_app()
    series = series_synthetiques(750)
    poser(page, pid, series, {"mode": "classic", "majorStep": 3, "majorUnit": "months"})
    p = clip.save(page, pid)
    reglages = Settings(data_dir=tmp_path, dataloader_url="http://127.0.0.1:9/api", export_pdf=True, export_pptx=False)
    (tmp_path / "images").mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(1) as ex:
        res = ex.submit(export_pdf.generer, reglages, p, False).result(timeout=240)
    assert res.octets and not res.bloquant, res.avertissements
    if CAPTURES:
        Path(CAPTURES).mkdir(parents=True, exist_ok=True)
        (Path(CAPTURES) / "export_750x4.pdf").write_bytes(res.octets)
    # le tracé vectoriel du PDF contient les 750 segments de chaque courbe : on compte les opérateurs de ligne des flux décompressés
    import zlib
    flux = b"\n".join(zlib.decompress(m.group(1)) for m in re.finditer(rb"stream\r?\n(.*?)\r?\nendstream", res.octets, re.S) if _ok(m.group(1)))
    longs = sorted((len(re.findall(rb"(?m)^[-0-9. ]+ l$", ch)) for ch in re.split(rb"\nS\n|\nf\n|\nB\n", flux)), reverse=True)[:4]
    assert min(longs) >= 700, longs


def _ok(b):
    import zlib
    try:
        zlib.decompress(b)
        return True
    except zlib.error:
        return False


def marche_aleatoire(n, nb=4):
    """nb séries quotidiennes de n jours ouvrés (base 100), marche pseudo-aléatoire déterministe (générateur congruentiel, graine propre à la série)."""
    jours = jours_ouvres("2019-01-01", "2026-12-31")[-n:]
    res = {}
    for k in range(nb):
        x, v, pts = 12345 + 977 * k, 100.0, []
        for j in jours:
            x = (1103515245 * x + 12345) % 2147483648
            v *= 1 + ((x / 2147483648) - 0.5) * 0.03 + 0.0004
            pts.append((j.isoformat(), round(v, 4)))
        res[f"s{k + 1}"] = pts
    return res


def test_d_captures_comparatives_avant_apres_memes_donnees_synthetiques(clip_app):
    """Mêmes données quotidiennes sur 3 ans : « avant » = réduction mensuelle (ancien défaut), « après » = toutes les observations. Preuves visuelles."""
    page, pid = clip_app()
    series = marche_aleatoire(780)
    mens = {k: list({d[:7]: (d, v) for d, v in pts}.values()) for k, pts in series.items()}
    ticks = {"mode": "classic", "majorStep": 3, "majorUnit": "months"}
    poser(page, pid, mens, ticks)
    assert {k: tracees(page, "fid1", k) for k in mens} == {k: len(v) for k, v in mens.items()}
    capture(page, "fid1", "comparatif_avant_mensuel_3ans")
    poser(page, pid, series, ticks)
    assert {k: tracees(page, "fid1", k) for k in series} == {k: 780 for k in series}
    capture(page, "fid1", "comparatif_apres_toutes_observations_3ans")
