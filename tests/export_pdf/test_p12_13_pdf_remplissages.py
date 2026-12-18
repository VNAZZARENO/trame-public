"""Recette du véritable PDF P12-13, à exécuter après autorisation Python."""
import subprocess

from PIL import Image

from conftest import fixture_projet, poppler
from test_export_pdf import pdf


COULEUR = (255, 0, 200)


def test_le_pdf_rend_uniquement_la_zone_active(client, enregistrer, tmp_path):
    p = fixture_projet()
    slide, chart = next((s, e) for s in p["slides"] for e in s["elements"]
                        if e["kind"] == "chart" and e["content"]["chartType"] == "line")
    # Les slides masquées ne deviennent pas des pages PDF.
    numero = str(sum(1 for item in p["slides"][:p["slides"].index(slide) + 1] if not item.get("hidden")))
    serie = chart["content"]["series"][0]
    serie["cachedPoints"] = [{"x": f"2026-01-0{i}", "y": y} for i, y in enumerate([-3, 5, 1, -6], 1)]
    chart["content"]["xKind"] = "date"
    chart["style"]["fillZones"] = [dict(id="zone-test", mode="under", seriesA=serie["seriesKey"],
                                        color="#FF00C8", opacity=100, enabled=False)]

    pixels = {}
    for enabled in (False, True):
        chart["style"]["fillZones"][0]["enabled"] = enabled
        response = pdf(client, enregistrer(p))
        assert response.status_code == 200 and response.content.startswith(b"%PDF-"), response.text
        source = tmp_path / f"zones-{enabled}.pdf"
        source.write_bytes(response.content)
        prefix = tmp_path / f"zones-{enabled}"
        subprocess.run([poppler("pdftoppm"), "-f", numero, "-l", numero, "-r", "90", "-png",
                        "-singlefile", str(source), str(prefix)], check=True)
        with Image.open(prefix.with_suffix(".png")) as image:
            pixels[enabled] = sum(pixel == COULEUR for pixel in image.convert("RGB").getdata())

    assert pixels[True] - pixels[False] > 100
