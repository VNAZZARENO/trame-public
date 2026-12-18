"""Matrice synthétique Workspace → PDF/PPTX et régression du titre natif."""
import io
import json
import os
from pathlib import Path

import pytest
from pptx import Presentation

from test_p10_01_composants_graphiques import creer, graphe, noeud
from test_p5_batch3_clipboard import app, trame  # noqa: F401


@pytest.mark.parametrize("redimensionne", [False, True])
def test_titres_natifs(app, redimensionne):
    page, pid = app()
    largeur = .36 if redimensionne else .45
    creer(page, pid, [
        graphe("centre", "line", .03, .04, largeur, .42),
        graphe("gauche", "column", .52, .04, .43, .4),
        graphe("droite", "column", .03, .51, .45, .45),
        graphe("manuel", "doughnut", .53, .52, .37, .41),
    ])
    url = f"api/projets/{pid}"
    projet = page.evaluate("""async url => {
      const p = await (await fetch(url)).json();
      const [c, g, d, m] = p.slides[0].elements;
      const configs = [
        ['Titre court', 'center', 16, 'top', 'bottom'],
        ['Histogramme : variation des indices', 'left', 14, 'top', 'right'],
        ['Combiné de synthèse\\nDeux séries', 'right', 15, 'bottom', 'top'],
        ['Anneau déplacé', 'center', 13, 'top', 'left'],
      ];
      p.slides[0].elements.forEach((e, i) => {
        const [title, align, fontSizePt, titlePosition, legendPosition] = configs[i];
        Object.assign(e.style, {title, titlePosition, legendPosition,
          titleStyle: {align, fontSizePt, fontFamily: 'Calibri', color: '#A00050'}});
      });
      c.style.chartMargins = {mode: 'custom', left: 20, right: 8, top: 12, bottom: 8};
      g.style.axisX.show = false;
      d.style.seriesStyles.s2.chartType = 'line';
      m.style.layout = {title: {x: .28, y: .18}};
      const res = await fetch(url, {method: 'PUT', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
      if (!res.ok) throw Error(await res.text());
      return await (await fetch(url)).json();
    }""", url)
    page.reload()
    ids = ("centre", "gauche", "droite", "manuel")
    mesures = {}
    for eid in ids:
        title = noeud(page, eid).locator('[data-chart-part="title"]')
        title.wait_for()
        mesures[eid] = title.evaluate("""g => {
          const v = g.ownerSVGElement.viewBox.baseVal;
          return {w:v.width, h:v.height, lines:[...g.querySelectorAll('text')].map(t => ({
            x:+t.getAttribute('x'), y:+t.getAttribute('y'), w:t.getComputedTextLength(), text:t.textContent
          }))};
        }""")

    def export(extension):
        response = page.request.post(f"{page.url.rsplit('/projets/', 1)[0]}/{url}/export.{extension}",
                                     data={"revision": projet["trame"]["revision"]}, timeout=65000)
        assert response.ok, response.text()
        return response.body()

    pptx = export("pptx")
    dossier = os.environ.get("TRAME_P12_34_PREUVES")
    if dossier:
        prefixe = Path(dossier) / ("matrice-redim" if redimensionne else "matrice")
        page.locator(".dm-workspace-slide").screenshot(path=f"{prefixe}-workspace.png")
        page.locator(".dm-workspace-thumbs__list").screenshot(path=f"{prefixe}-miniatures.png")
        prefixe.with_suffix(".json").write_text(json.dumps(mesures, ensure_ascii=False, indent=2), encoding="utf-8")
        prefixe.with_suffix(".pptx").write_bytes(pptx)
        prefixe.with_suffix(".pdf").write_bytes(export("pdf"))

    slide = Presentation(io.BytesIO(pptx)).slides[0]
    charts = [sh.chart for sh in slide.shapes if sh.has_chart]
    assert len(charts) == 4
    for eid, chart, el in zip(ids, charts, projet["slides"][0]["elements"]):
        title = chart._chartSpace.xpath("c:chart/c:title")[0]
        x, y = (float(title.xpath(f"c:layout/c:manualLayout/c:{cle}/@val")[0]) for cle in ("x", "y"))
        le_rendu = mesures[eid]
        attendu = min(line["x"] for line in le_rendu["lines"])
        assert abs(x * le_rendu["w"] - attendu) <= 6, eid
        taille = el["style"]["titleStyle"]["fontSizePt"]
        assert abs(y * le_rendu["h"] - (le_rendu["lines"][0]["y"] - taille)) <= 2, eid
        assert set(title.xpath("c:tx/c:rich/a:p/a:r/a:rPr/@sz")) == {str(taille * 100)}
        assert chart.chart_title.text_frame.text == el["style"]["title"]
        assert len(le_rendu["lines"]) == (2 if eid == "droite" else 1)
