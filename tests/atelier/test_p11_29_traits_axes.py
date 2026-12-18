"""P11-29 — personnalisation des traits d'axes (X, Y principal, Y secondaire), données synthétiques, Workspace réel,
vrais exports PDF et PPTX. Un seul scénario regroupé (ressources)."""
import base64
import io
import json
import os
import shutil
import subprocess
from pathlib import Path

os.environ.setdefault("TRAME_EXPORT_PPTX", "1")   # lus à la construction de Settings du serveur de test
os.environ.setdefault("TRAME_EXPORT_PDF", "1")

from playwright.sync_api import expect  # noqa: E402
from pptx import Presentation  # noqa: E402
from PIL import Image  # noqa: E402

from test_p5_batch3_clipboard import app, save, trame  # noqa: F401, E402
from test_p11_26_ruban_series import V159, onglet  # noqa: E402

DOSSIER = Path("docs/verification/_v163")
LIRE = "id => fetch('api/projets/'+id).then(r=>r.json())"
NS = {"c": "http://schemas.openxmlformats.org/drawingml/2006/chart", "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
POPPLER = Path(os.environ.get("P11_POPPLER_PDFTOPPM") or shutil.which("pdftoppm") or "pdftoppm-introuvable")   # Poppler : variable P11_POPPLER_PDFTOPPM ou PATH

PREPARER = """async (id) => {
  const U = DeckMaker.utils, p = await (await fetch('api/projets/'+id)).json();
  const [d4, y2, xy] = p.slides[0].elements;
  d4.name = 'Trait'; d4.layout = { x: 0.03, y: 0.04, width: 0.45, height: 0.42, rotation: 0 };
  const neg = [-10, -5, 5, 10, -5, 5];                                                          // D2 : vraies valeurs négatives ET positives
  d4.content.series[0].cachedPoints.forEach((q, i) => { q.y = neg[i % neg.length]; });
  const xs = y2.content.series[0].cachedPoints.map(q => q.x), amp = [[10, 14, 11, 16, 12, 15], [120, 180, 90, 210, 150, 200]];
  y2.content.series.forEach((sr, k) => { sr.cachedPoints = xs.map((x, i) => ({ x, y: amp[k][i % 6] })); });   // D3 : deux séries non vides, amplitudes différentes
  y2.layout = { x: 0.52, y: 0.04, width: 0.45, height: 0.42, rotation: 0 };
  xy.name = 'Nuage'; xy.layout = { x: 0.03, y: 0.52, width: 0.45, height: 0.42, rotation: 0 };
  const bar = U.createElement('chart');
  bar.elementId = 'ch-bar'; bar.name = 'Barres'; bar.content.chartType = 'bar';
  bar.layout = { x: 0.52, y: 0.52, width: 0.45, height: 0.42, rotation: 0 };
  p.slides[0].elements = [d4, y2, xy, bar];
  const r = await fetch('api/projets/'+id, {method:'PUT', headers:{'Content-Type':'application/json'}, body: JSON.stringify({projet:p, auteur:'Test', base:p.trame.revision})});
  if (!r.ok) throw Error(await r.text());
}"""

METRIQUES = """id => {
  const root = document.querySelector('[data-dm-element-id=' + id + ']'), q = s => Array.from(root.querySelectorAll(s));
  const num = (l, k) => Number(l.getAttribute(k));
  return { lines: q('[data-dm-axis-line]').map(l => ({ horiz: num(l, 'y1') === num(l, 'y2'), style: l.getAttribute('style') || '' })),
           labels: q('.dm-workspace-chart__label').length, grid: q('[data-dm-grid]').length, text: root.textContent,
           ticks: q('.dm-workspace-chart__label:not(.dm-workspace-chart__label--y2)').map(t => t.textContent), ticks2: q('.dm-workspace-chart__label--y2').map(t => t.textContent),
           series: Array.from(new Set(q('[data-chart-key]').map(n => n.getAttribute('data-chart-key')))).sort(),
           zero: (() => { const z = q('.dm-workspace-chart__label').find(t => /^0([,.]0+)?$/.test(t.textContent.replace(/\\s/g, ''))); return z ? { y: Number(z.getAttribute('y')), fs: Number(z.getAttribute('font-size')) } : null; })(),
           linesY: q('[data-dm-axis-line]').map(l => Number(l.getAttribute('y1'))) };
}"""

EXPORT = """async ([id, kind, rev]) => {
  const body = kind === 'pptx' ? { revision: rev, confirmations: ['origine-indisponible'] } : { revision: rev, masquees: 'exclure' };
  const r = await fetch('api/projets/' + id + '/export.' + kind, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  if (!r.ok) throw Error(r.status + ' ' + await r.text());
  const b = new Uint8Array(await r.arrayBuffer()); let s = '';
  for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode.apply(null, b.subarray(i, i + 32768));
  return btoa(s);
}"""


def metriques(page, ident):
    return page.evaluate(METRIQUES, ident)


def ouvrir(page, ident, onglet_axe):
    page.keyboard.press("Escape")
    page.locator(f"[data-dm-element-id={ident}]").click(position={"x": 12, "y": 12})
    onglet(page)
    page.get_by_role("button", name="Axes", exact=True).click()
    page.locator(f"[data-dm-ax-tab={onglet_axe}]").click()


def trait(page, axe, cle):
    return page.locator(f"#dm-ax-{axe}-line-{cle}")


def couleur(page, axe, hexa):
    trait(page, axe, "color").click()
    pal = page.locator(".dm-palette")
    expect(pal).to_be_visible()
    pal.locator(".dm-palette__more").click()
    pal.locator(".dm-palette__hex").fill(hexa)
    pal.get_by_role("button", name="Appliquer", exact=True).click()
    expect(pal).to_have_count(0)


def trait_ooxml(chart, balise):
    """(balise de l'axe, c:delete, a:ln) de chaque axe de ce type."""
    out = []
    for ax in chart._chartSpace.xpath(f".//c:{balise}"):
        ln = ax.xpath("c:spPr/a:ln")[0]
        out.append({"delete": ax.xpath("c:delete/@val")[0], "crosses": (ax.xpath("c:crosses/@val") or [""])[0],
                    "w": ln.get("w"), "noFill": bool(ln.xpath("a:noFill")),
                    "rgb": (ln.xpath("a:solidFill/a:srgbClr/@val") or [None])[0],
                    "dash": (ln.xpath("a:prstDash/@val") or [None])[0],
                    "numFmt": bool(ax.xpath("c:numFmt")), "txPr": bool(ax.xpath("c:txPr")),
                    "tickLblPos": (ax.xpath("c:tickLblPos/@val") or [""])[0]})
    return out


def test_p11_29_traits_axes(app):
    DOSSIER.mkdir(parents=True, exist_ok=True)
    page, pid = app()
    page.evaluate(V159, pid)
    page.evaluate(PREPARER, pid)
    page.reload()
    page.wait_for_selector("[data-dm-element-id=ch-bar]")
    avant_proj = page.evaluate(LIRE, pid)
    contenu_avant = [e["content"] for e in avant_proj["slides"][0]["elements"]]
    page.screenshot(path=str(DOSSIER / "avant.png"))

    # --- A. graphiques existants chargés sans modification : apparence historique (aucune propriété line) ---
    for e in avant_proj["slides"][0]["elements"]:
        for axe in ("axisX", "axisY", "axisY2"):
            assert "line" not in (e["style"].get(axe) or {})
    base = {i: metriques(page, i) for i in ("ch-d4", "ch-y2", "ch-xy", "ch-bar")}
    assert [len(base[i]["lines"]) for i in ("ch-d4", "ch-y2", "ch-xy", "ch-bar")] == [1, 2, 2, 1]
    assert base["ch-d4"]["lines"][0]["horiz"] and all(l["style"] == "" for i in base for l in base[i]["lines"])

    def nums(ticks):
        out = []
        for t in ticks:
            try:
                out.append(float(t.replace("−", "-").replace(",", ".").replace(" ", "").replace(" ", "").replace(" ", "")))
            except ValueError:
                pass   # libellés de catégories (axe X)
        return out
    t4 = nums(base["ch-d4"]["ticks"])
    assert min(t4) < 0 < max(t4) and base["ch-d4"]["zero"]                                            # D2 : échelle réellement de part et d'autre de 0
    assert abs(base["ch-d4"]["linesY"][0] - (base["ch-d4"]["zero"]["y"] - base["ch-d4"]["zero"]["fs"] * 0.35)) < 1.0   # D2 : trait X exactement au croisement de 0
    assert base["ch-y2"]["series"] == ["s1", "s2"] and base["ch-y2"]["ticks"] and base["ch-y2"]["ticks2"]   # D3 : deux séries dessinées, deux échelles
    ech1 = nums(base["ch-y2"]["ticks"])
    ech2 = nums(base["ch-y2"]["ticks2"])
    assert max(ech2) > 10 * max(ech1) / 2 and max(ech1) >= 16 and max(ech2) >= 210                    # D3 : amplitudes différentes, chacune dans son échelle
    series_avant = {e["elementId"]: [(s["seriesKey"], [q["y"] for q in s["cachedPoints"]]) for s in e["content"]["series"]] for e in avant_proj["slides"][0]["elements"] if e["kind"] == "chart"}
    assert series_avant["ch-y2"][0][1] == [10, 14, 11, 16, 12, 15] and series_avant["ch-y2"][1][1] == [120, 180, 90, 210, 150, 200]
    assert series_avant["ch-d4"][0][1] == [-10, -5, 5, 10, -5, 5]

    # --- B. ligne à valeurs négatives : trait X (au croisement de 0) masqué SANS toucher valeurs, graduations, titres, quadrillage ---
    ouvrir(page, "ch-d4", "x")
    assert trait(page, "x", "show").is_checked() and page.locator("#dm-ax-y-line-show, [data-dm-ax-tab=y]").count() >= 1
    trait(page, "x", "show").uncheck()
    apres = metriques(page, "ch-d4")
    assert apres["lines"] == [] and apres["labels"] == base["ch-d4"]["labels"] and apres["grid"] == base["ch-d4"]["grid"] and apres["text"] == base["ch-d4"]["text"]
    assert apres["ticks"] == base["ch-d4"]["ticks"] and apres["zero"] == base["ch-d4"]["zero"]            # D2 : échelle, valeurs, graduations, quadrillage inchangés
    trait(page, "x", "show").check()
    trait(page, "x", "width").select_option("2.25")
    trait(page, "x", "dash").select_option("dash")
    couleur(page, "x", "#FF0000")
    x = metriques(page, "ch-d4")["lines"][0]
    assert x["horiz"] and "stroke:#FF0000" in x["style"] and "stroke-width:2.25" in x["style"] and "stroke-dasharray" in x["style"]
    page.locator("[data-dm-ax-tab=y]").click()
    assert not trait(page, "y", "show").is_checked()          # l'axe Y principal n'avait pas de trait : présence historique conservée
    trait(page, "y", "show").check()
    lignes = metriques(page, "ch-d4")["lines"]
    assert len(lignes) == 2 and lignes[0]["style"] == x["style"] and not lignes[1]["horiz"] and lignes[1]["style"] == ""    # trois traits indépendants
    # bps (V161) préservé : format de l'axe Y modifiable, trait inchangé
    page.locator("#dm-ax-y-format-kind").select_option("bps")
    assert len(metriques(page, "ch-d4")["lines"]) == 2 and "pb" in metriques(page, "ch-d4")["text"]
    # modes clair / sombre : trait automatique suit le thème, trait personnalisé inchangé
    page.screenshot(path=str(DOSSIER / "menu-axe-y.png"))
    clair = page.evaluate("() => Array.from(document.querySelectorAll('[data-dm-element-id=ch-d4] [data-dm-axis-line]')).map(l => getComputedStyle(l).stroke)")
    page.evaluate("document.documentElement.setAttribute('data-theme', 'dark')")
    sombre = page.evaluate("() => Array.from(document.querySelectorAll('[data-dm-element-id=ch-d4] [data-dm-axis-line]')).map(l => getComputedStyle(l).stroke)")
    page.screenshot(path=str(DOSSIER / "apres-sombre.png"))
    page.evaluate("document.documentElement.setAttribute('data-theme', 'light')")
    # le jeton --dm-chart-axis est identique dans les deux modes : traits automatiques et personnalisé visibles et inchangés
    assert clair == sombre and clair[0] == 'rgb(255, 0, 0)' and clair[1] not in ('none', '')
    # Undo / Redo
    page.keyboard.press("Escape")
    page.keyboard.press("Control+z")
    page.keyboard.press("Control+z")                           # défait le format bps puis l'affichage du trait Y
    assert len(metriques(page, "ch-d4")["lines"]) == 1
    page.keyboard.press("Control+y")
    page.keyboard.press("Control+y")
    assert len(metriques(page, "ch-d4")["lines"]) == 2 and "pb" in metriques(page, "ch-d4")["text"]

    # --- C. axe secondaire : trait Y2 indépendant (primaire et X intacts) ---
    ouvrir(page, "ch-y2", "y2")
    trait(page, "y2", "show").uncheck()
    m = metriques(page, "ch-y2")
    assert len(m["lines"]) == 1 and m["labels"] == base["ch-y2"]["labels"] and "Droite" in m["text"] and m["grid"] == base["ch-y2"]["grid"]
    assert m["ticks"] == base["ch-y2"]["ticks"] and m["ticks2"] == base["ch-y2"]["ticks2"] and m["series"] == ["s1", "s2"]   # D3 : deux échelles et deux séries conservées
    trait(page, "y2", "show").check()
    trait(page, "y2", "width").select_option("1.5")
    trait(page, "y2", "dash").select_option("dot")
    assert any("stroke-dasharray" in l["style"] for l in metriques(page, "ch-y2")["lines"]) and len(metriques(page, "ch-y2")["lines"]) == 2
    page.locator("[data-dm-ax-tab=x]").click()
    assert trait(page, "x", "dash").input_value() == "solid"   # X non touché
    trait(page, "x", "width").select_option("2.25")
    trait(page, "x", "dash").select_option("dash")
    page.locator("[data-dm-ax-tab=y]").click()
    trait(page, "y", "show").check()
    trait(page, "y", "width").select_option("1")
    m = metriques(page, "ch-y2")
    assert len(m["lines"]) == 3 and len({l["style"] for l in m["lines"]}) == 3                              # D3 : trois traits, trois apparences indépendantes
    assert m["ticks"] == base["ch-y2"]["ticks"] and m["ticks2"] == base["ch-y2"]["ticks2"] and m["series"] == ["s1", "s2"]

    # --- D. nuage de points ---
    ouvrir(page, "ch-xy", "x")
    trait(page, "x", "show").uncheck()
    page.locator("[data-dm-ax-tab=y]").click()
    trait(page, "y", "show").uncheck()
    m = metriques(page, "ch-xy")
    assert m["lines"] == [] and m["labels"] == base["ch-xy"]["labels"] and m["text"] == base["ch-xy"]["text"]

    # --- E. barres horizontales ---
    ouvrir(page, "ch-bar", "y")
    trait(page, "y", "show").check()
    assert len(metriques(page, "ch-bar")["lines"]) == 2
    page.locator("[data-dm-ax-tab=x]").click()
    trait(page, "x", "show").uncheck()
    m = metriques(page, "ch-bar")
    assert len(m["lines"]) == 1 and m["lines"][0]["horiz"] and m["labels"] == base["ch-bar"]["labels"]
    page.keyboard.press("Escape")

    # --- F. sauvegarde, données inchangées, F5 ---
    proj = save(page, pid)
    els = {e["elementId"]: e for e in proj["slides"][0]["elements"]}
    assert els["ch-d4"]["style"]["axisX"]["line"] == {"show": True, "widthPt": 2.25, "dash": "dash", "color": "#FF0000"}
    assert els["ch-d4"]["style"]["axisY"]["line"] == {"show": True} and els["ch-d4"]["style"]["axisY"]["format"]["kind"] == "bps"
    assert els["ch-y2"]["style"]["axisY2"]["line"] == {"show": True, "widthPt": 1.5, "dash": "dot"}
    assert els["ch-y2"]["style"]["axisX"]["line"] == {"widthPt": 2.25, "dash": "dash"} and els["ch-y2"]["style"]["axisY"]["line"] == {"show": True, "widthPt": 1}
    assert [(sr["seriesKey"], [q["y"] for q in sr["cachedPoints"]]) for sr in els["ch-y2"]["content"]["series"]] == series_avant["ch-y2"]   # D3 : données et identifiants
    assert els["ch-xy"]["style"]["axisX"]["line"] == {"show": False} and els["ch-xy"]["style"]["axisY"]["line"] == {"show": False}
    assert els["ch-bar"]["style"]["axisX"]["line"] == {"show": False} and els["ch-bar"]["style"]["axisY"]["line"] == {"show": True}
    assert [e["content"] for e in proj["slides"][0]["elements"]] == contenu_avant      # aucune donnée modifiée
    (DOSSIER / "projet-synthetique.json").write_text(json.dumps(proj, ensure_ascii=False), encoding="utf-8")
    page.reload()
    page.wait_for_selector("[data-dm-element-id=ch-bar]")
    assert len(metriques(page, "ch-d4")["lines"]) == 2 and "stroke:#FF0000" in metriques(page, "ch-d4")["lines"][0]["style"]
    m = metriques(page, "ch-y2")
    assert len(m["lines"]) == 3 and m["series"] == ["s1", "s2"] and m["ticks2"] == base["ch-y2"]["ticks2"] and m["ticks"] == base["ch-y2"]["ticks"]   # D3 : après F5
    assert metriques(page, "ch-xy")["lines"] == [] and len(metriques(page, "ch-bar")["lines"]) == 1
    page.screenshot(path=str(DOSSIER / "apres-clair.png"))

    # --- G. vrais exports : PPTX natif (OOXML) et PDF (rendu) ---
    rev = proj["trame"]["revision"]
    pptx = base64.b64decode(page.evaluate(EXPORT, [pid, "pptx", rev]))
    pdf = base64.b64decode(page.evaluate(EXPORT, [pid, "pdf", rev]))
    (DOSSIER / "p11-29.pptx").write_bytes(pptx)
    (DOSSIER / "p11-29.pdf").write_bytes(pdf)
    assert pdf[:4] == b"%PDF"
    prs = Presentation(io.BytesIO(pptx))
    charts = {sh.name: sh.chart for sh in prs.slides[0].shapes if sh.has_chart}
    assert len(charts) == 4 and not [sh for sh in prs.slides[0].shapes if sh.shape_type == 13]          # graphiques natifs, aucune image
    rapport = {}
    d4 = charts["Trait"]
    cat = trait_ooxml(d4, "catAx") or trait_ooxml(d4, "dateAx")
    val = trait_ooxml(d4, "valAx")
    rapport["Trait"] = {"x": cat, "y": val}
    assert cat[0]["rgb"] == "FF0000" and cat[0]["w"] == "28575" and cat[0]["dash"] == "dash" and cat[0]["delete"] == "0" and cat[0]["numFmt"] and cat[0]["txPr"]
    assert val[0]["rgb"] and val[0]["noFill"] is False and val[0]["delete"] == "0" and val[0]["numFmt"]
    ax2 = charts["Axes"]
    cat2, val2 = trait_ooxml(ax2, "catAx") or trait_ooxml(ax2, "dateAx"), trait_ooxml(ax2, "valAx")
    rapport["Axes"] = {"x": cat2, "val": val2}
    secondaire = [v for v in val2 if v["crosses"] == "max"][0]
    principal = [v for v in val2 if v["crosses"] != "max"][0]
    assert secondaire["dash"] == "sysDot" and secondaire["w"] == "19050" and secondaire["delete"] == "0"
    assert not principal["noFill"] and principal["w"] == "12700" and principal["dash"] is None      # Y principal : trait activé, 1 pt
    assert cat2[0]["w"] == "28575" and cat2[0]["dash"] == "dash"                                    # X : 2,25 pt en tirets
    vals = [[float(v) for v in ser.xpath("c:val//c:v/text()")] for ser in ax2._chartSpace.xpath(".//c:ser")]   # D3 : valeurs embarquées
    assert sorted(vals) == [[10.0, 14.0, 11.0, 16.0, 12.0, 15.0], [120.0, 180.0, 90.0, 210.0, 150.0, 200.0]]
    vals4 = [float(v) for v in d4._chartSpace.xpath(".//c:ser/c:val//c:v/text()")]
    assert vals4 == [-10.0, -5.0, 5.0, 10.0, -5.0, 5.0]                                              # D2 : valeurs négatives embarquées
    nuage = trait_ooxml(charts["Nuage"], "valAx")
    rapport["Nuage"] = nuage
    assert len(nuage) == 2 and all(v["noFill"] and v["delete"] == "0" and v["numFmt"] and v["tickLblPos"] != "none" for v in nuage)
    barres = charts["Barres"]
    bcat, bval = trait_ooxml(barres, "catAx"), trait_ooxml(barres, "valAx")
    rapport["Barres"] = {"cat": bcat, "val": bval}
    assert bcat[0]["noFill"] and bval[0]["rgb"] and not bval[0]["noFill"]
    (DOSSIER / "ooxml-traits.json").write_text(json.dumps(rapport, indent=1), encoding="utf-8")
    # PDF : le trait X rouge (2,25 pt, tirets) est bien dessiné
    if POPPLER.exists():
        sortie = DOSSIER / "p11-29-pdf"
        subprocess.run([str(POPPLER), "-r", "110", "-png", "-singlefile", str(DOSSIER / "p11-29.pdf"), str(sortie)], check=True)
        img = Image.open(str(sortie) + ".png").convert("RGB")
        rouges = sum(1 for px in img.getdata() if px[0] > 200 and px[1] < 70 and px[2] < 70)
        (DOSSIER / "pdf-pixels-rouges.txt").write_text(f"pixels rouges (trait X de « Trait ») : {rouges}\n", encoding="utf-8")
        assert rouges > 30
        # D3 : aucune rasterisation — le PDF ne contient aucune image (graphiques vectoriels)
        liste = subprocess.run([str(POPPLER.with_name("pdfimages.exe")), "-list", str(DOSSIER / "p11-29.pdf")], capture_output=True, text=True, check=True).stdout
        (DOSSIER / "pdf-images.txt").write_text(liste, encoding="utf-8")
        assert len([l for l in liste.splitlines()[2:] if l.strip()]) == 0, liste
