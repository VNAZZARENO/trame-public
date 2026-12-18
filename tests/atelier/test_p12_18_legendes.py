"""P12-18 — légendes dans le Workspace réel (données synthétiques).

Ancien graphique sans alignement : à gauche. Boutons Accueil › Paragraphe. Centrage des graphiques
insérés. Recalcul après police, taille, nom et séries. Verticale inchangée. Miniatures, F5, Undo,
duplication, PDF et PowerPoint natif.
"""
import io
import os
import subprocess
import zipfile
from pathlib import Path

from playwright.sync_api import expect

from test_phase5_sidebar_donnees import trame  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_p10_01_composants_graphiques import creer, graphe, noeud, sur, element, accueil  # noqa: F401

CAP = Path(os.environ.get("TRAME_P12_18_DIR", os.path.join(os.environ.get("TEMP", "."), "trame-p12-18")))
NOMS = ["Acme AM Global Fund", "R-co Valor R", "Carmignac Patrimoine", "Lazard Patrimoine SRI"]
TYPES = [
    "Courbes — Courbes", "Histogramme — Groupé", "Barres — Groupées", "Aires — Superposées",
    "Secteurs — Camembert", "Secteurs — Anneau", "Secteurs — Demi-anneau",
    "Nuage X / Y", "Colonnes + courbe, 2 axes",
]


def shot(page, name):
    dossier = CAP / "captures"
    dossier.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(dossier / f"{name}.png"), animations="disabled")


def poser(page, pid):
    page.evaluate("""async ([id, noms]) => {
      const p = await (await fetch('api/projets/' + id)).json();
      const e = DeckMaker.utils.createElement('chart', { name: 'Légendes' });
      e.elementId = 'g1';
      e.layout = { x: 0.08, y: 0.1, width: 0.36, height: 0.62, rotation: 0 };
      e.bindings = [];
      e.content = { chartType: 'line', xKind: 'category', series: noms.map((n, i) => ({
        seriesKey: 's' + (i + 1), label: n, bindingId: null,
        cachedPoints: [10, 12, 9, 14].map((v, k) => ({ x: 'T' + (k + 1), y: v + i })) })) };
      e.style.showTitle = true; e.style.title = 'Synthétique'; e.style.showLegend = true; e.style.legendPosition = 'bottom';
      delete e.style.legendStyle;
      e.style.seriesStyles = Object.fromEntries(noms.map((_, i) => ['s' + (i + 1), { color: ['#1F4E79', '#C45911', '#548235', '#2E75B6', '#833C0C'][i], lineWidthPt: 2, showMarkers: false }]));
      e.style.axisX = { show: true, title: null, format: { kind: 'text', decimals: 0, currency: null } };
      p.slides[0].elements = [e];
      const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
      if (!r.ok) throw Error(await r.text());
    }""", [pid, NOMS])
    page.reload()
    page.wait_for_selector('[data-dm-element-id="g1"] text[data-legend-key="s1"]')


def lire(page, eid="g1"):
    return page.evaluate("""(eid) => {
      const root = document.querySelector('.dm-workspace-slide [data-dm-element-id="' + eid + '"]');
      const g = root && root.querySelector('.dm-workspace-chart__legend');
      if (!g) return null;
      const texts = [...g.querySelectorAll('text[data-legend-key]')].map(t => {
        const b = t.getBBox();
        return { key: t.getAttribute('data-legend-key'), name: t.textContent, x: +t.getAttribute('x'), y: +t.getAttribute('y'), bx: b.x, bw: b.width };
      });
      return { align: g.getAttribute('data-legend-align'), cut: g.hasAttribute('data-legend-cut'), texts };
    }""", eid)


def rangees(info):
    groupes = {}
    for t in info["texts"]:
        groupes.setdefault(round(t["y"], 1), []).append(t)
    return [sorted(v, key=lambda t: t["x"]) for _, v in sorted(groupes.items())]


def sans_chevauchement(info):
    assert info["texts"] and not info["cut"]
    for row in rangees(info):
        for a, b in zip(row, row[1:]):
            assert a["bx"] + a["bw"] <= b["bx"] + 0.6, (a, b)
        for t in row:
            assert "…" not in t["name"]


def minx(info):
    return min(t["x"] for t in info["texts"])


def choisir(page, eid="g1"):
    accueil(page)
    noeud(page, eid).click(position={"x": 36, "y": 28}, force=True)
    page.mouse.click(*sur(page, noeud(page, eid).locator("text[data-legend-key]").first))


def bouton(page, label):
    return page.locator(f'button[aria-label="{label}"]')


def test_alignements_recalcul_exports_et_types(app, tmp_path):  # noqa: F811
    page, pid = app()
    page.set_default_timeout(20000)
    poser(page, pid)
    avant = lire(page)
    shot(page, "01-avant-gauche-clair")
    sans_chevauchement(avant)
    assert avant["align"] == "left" and len(rangees(avant)) >= 2
    assert [t["key"] for row in rangees(avant) for t in row] == [f"s{i}" for i in range(1, len(NOMS) + 1)]
    ys = sorted({round(t["y"], 1) for t in avant["texts"]})
    shot(page, "01-avant-gauche-clair")
    choisir(page)
    expect(bouton(page, "Aligner à gauche")).to_have_attribute("aria-pressed", "true")
    expect(bouton(page, "Centrer")).to_have_attribute("aria-pressed", "false")
    expect(bouton(page, "Justifier")).to_be_disabled()
    bouton(page, "Centrer").click()
    centre = lire(page)
    sans_chevauchement(centre)
    assert centre["align"] == "center" and minx(centre) > minx(avant) + 2
    assert sorted({round(t["y"], 1) for t in centre["texts"]}) == ys
    assert element(page, pid, "g1")["style"]["legendStyle"]["align"] == "center"
    points = element(page, pid, "g1")["content"]["series"]
    assert [[p["y"] for p in s["cachedPoints"]] for s in points] == [[10 + i, 12 + i, 9 + i, 14 + i] for i in range(len(NOMS))]
    choisir(page)
    page.keyboard.press("Control+z")
    assert lire(page)["align"] == "left"
    page.keyboard.press("Control+y")
    assert lire(page)["align"] == "center"
    choisir(page)
    bouton(page, "Aligner à droite").click()
    droite = lire(page)
    sans_chevauchement(droite)
    assert droite["align"] == "right" and minx(droite) > minx(centre) + 2
    bouton(page, "Aligner à gauche").click()
    assert abs(minx(lire(page)) - minx(avant)) < 0.6
    choisir(page)
    bouton(page, "Centrer").click()
    choisir(page)
    bouton(page, "Augmenter la taille").click()
    gros = lire(page)
    assert gros["align"] == "center"
    if not gros["cut"]:
        sans_chevauchement(gros)
    assert element(page, pid, "g1")["style"]["legendStyle"]["fontSizePt"] > 9
    cliquer_poignee(page)
    retreci = lire(page)
    if retreci["texts"] and not retreci["cut"]:
        sans_chevauchement(retreci)
    renommer(page)
    ajout = lire(page)
    assert any(t["name"] == "Libelle renomme" for t in ajout["texts"])
    sans_chevauchement(ajout)
    ajouter_serie(page)
    avec = lire(page)
    assert any(t["name"] == "Serie ajoutee longue" for t in avec["texts"])
    sans_chevauchement(avec)
    supprimer_serie(page)
    assert all(t["name"] != "Serie ajoutee longue" for t in lire(page)["texts"])
    position(page, "Gauche")
    vert = lire(page)
    assert vert["align"] == "left" and len(rangees(vert)) == len(vert["texts"])
    choisir(page)
    expect(bouton(page, "Centrer")).to_be_disabled()
    expect(bouton(page, "Aligner à droite")).to_be_disabled()
    position(page, "Bas")
    assert lire(page)["align"] == "center"
    sauve = save(page, pid)
    libelles = [s["label"] for e in sauve["slides"][0]["elements"] if e["elementId"] == "g1" for s in e["content"]["series"]]
    assert "Libelle renomme" in libelles and "Serie ajoutee longue" not in libelles
    page.reload()
    page.wait_for_selector('[data-dm-element-id="g1"] text[data-legend-key]')
    relu = lire(page)
    assert relu["align"] == "center" and any(t["name"] == "Libelle renomme" for t in relu["texts"])
    assert element(page, pid, "g1")["style"]["legendStyle"]["align"] == "center"
    sans_chevauchement(lire(page))
    shot(page, "02-apres-centre-clair")
    page.locator("[data-ref='btnTheme']").click()
    shot(page, "03-apres-centre-sombre")
    page.locator("[data-ref='btnTheme']").click()
    exporter(page, pid, tmp_path)
    noeud(page, "g1").click(position={"x": 36, "y": 28}, force=True)
    page.keyboard.press("Control+d")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length >= 2")
    assert page.locator(".dm-workspace-thumbs [data-legend-align='center']").count() >= 1
    for label in TYPES:
        inserer(page, label)
    projet = save(page, pid)
    graphiques = [e for s in projet["slides"] for e in s["elements"] if e["kind"] == "chart" and e["elementId"] != "g1"]
    assert len(graphiques) >= len(TYPES)
    for e in graphiques:
        assert e["style"].get("legendStyle", {}).get("align") == "center", e.get("name")
        if e["style"].get("showLegend"):
            noeud(page, e["elementId"]).scroll_into_view_if_needed()
            info = lire(page, e["elementId"])
            if info:
                assert info["align"] == "center"
                if info["texts"] and not info["cut"]:
                    sans_chevauchement(info)


def cliquer_poignee(page):
    noeud(page, "g1").click(position={"x": 36, "y": 28}, force=True)
    h = page.locator('.dm-workspace-slide [data-dm-element-id="g1"] .dm-workspace-handle[data-dir="e"]').bounding_box()
    page.mouse.move(h["x"] + 4, h["y"] + 4)
    page.mouse.down()
    page.mouse.move(h["x"] - 80, h["y"] + 4, steps=6)
    page.mouse.up()


def renommer(page):
    choisir(page)
    page.mouse.dblclick(*sur(page, noeud(page, "g1").locator('text[data-legend-key="s3"]')))
    page.keyboard.press("Control+a")
    page.keyboard.type("Libelle renomme")
    page.keyboard.press("Enter")
    page.wait_for_selector("text=Libelle renomme")


def ajouter_serie(page):
    noeud(page, "g1").click(position={"x": 36, "y": 28}, force=True)
    page.get_by_role("tab", name="Création de graphique", exact=True).click()
    page.get_by_role("button", name="Ajouter une série", exact=True).click()
    page.wait_for_selector(".dm-workspace-sheet")
    page.keyboard.type("Serie ajoutee longue")
    page.get_by_role("button", name="Appliquer", exact=True).click()
    page.wait_for_selector("text=Serie ajoutee longue")


def supprimer_serie(page):
    noeud(page, "g1").click(position={"x": 36, "y": 28}, force=True)
    page.get_by_role("tab", name="Création de graphique", exact=True).click()
    page.get_by_role("button", name="Supprimer une série", exact=True).click()
    page.get_by_text("Serie ajoutee longue", exact=True).last.click()
    page.wait_for_function("() => ![...document.querySelectorAll('.dm-workspace-slide text[data-legend-key]')].some(t => t.textContent === 'Serie ajoutee longue')")


def position(page, libelle):
    noeud(page, "g1").click(position={"x": 36, "y": 28}, force=True)
    page.locator('[data-tab="ctx-chart-format"]').click()
    page.locator('button[aria-label="Légende : position"]').click()
    page.locator(".dm-workspace-menu").get_by_text(libelle, exact=True).click()


def inserer(page, label):
    page.keyboard.press("Escape")
    page.get_by_role("tab", name="Insertion", exact=True).click()
    page.get_by_role("button", name="Graphique", exact=True).click()
    page.get_by_role("button", name=label, exact=True).click()
    page.wait_for_timeout(200)


def exporter(page, pid, tmp_path):
    from config import Settings
    from trame import export_pdf, export_service
    projet = save(page, pid)
    (tmp_path / "images").mkdir(parents=True, exist_ok=True)
    reglages = Settings(data_dir=tmp_path, dataloader_url="http://127.0.0.1:9/api", export_pptx=True, export_pdf=True)
    plan, octets, _ctx = export_service.preparer(reglages, projet, "modern", None)
    assert octets and not any(a["niveau"] == "bloquant" for a in plan.avertissements), plan.avertissements
    dossier = CAP / "exports"
    dossier.mkdir(parents=True, exist_ok=True)
    (dossier / "legendes.pptx").write_bytes(octets)
    z = zipfile.ZipFile(io.BytesIO(octets))
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")]
    xmls = [z.read(n).decode("utf-8") for n in z.namelist() if n.startswith("ppt/charts/chart")]
    assert any("Libelle renomme" in x for x in xmls)
    for x in xmls:
        if "<c:legend" not in x:
            continue
        legende = x.split("<c:legend")[1].split("</c:legend>")[0]
        assert "algn=" not in legende
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(1) as ex:
        res = ex.submit(export_pdf.generer, reglages, projet, False).result(timeout=240)
    assert res.octets and not res.bloquant, res.avertissements
    (dossier / "legendes.pdf").write_bytes(res.octets)
    png = dossier / "pdf"
    subprocess.run(["pdftoppm", "-png", "-r", "60", "-f", "1", "-l", "1", str(dossier / "legendes.pdf"), str(png)], check=False)
