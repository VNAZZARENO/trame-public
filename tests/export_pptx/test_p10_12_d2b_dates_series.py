"""P10-12 (D2-B) — import des graphiques dont les séries n'ont pas les mêmes dates ou catégories : chaque valeur reste associée à SA
date (référence native c:cat de SA série), observation absente = aucun point (jamais zéro, jamais interpolée), affectation aux axes
conservée ; configuration dont l'alignement changerait le sens = reprise en image avec motif (aucun graphique natif trompeur).
Fichiers EXTERNES synthétiques : XML du graphique ET classeur embarqué modifiés ensemble (comme le contre-audit). Parcours
PPTX → import → export → réimport comparé sur les COUPLES (date, valeur), jamais seulement sur les listes de valeurs."""
import io
import json
import os
from datetime import date
from pathlib import Path

import pytest
from lxml import etree
from openpyxl import load_workbook
from pptx import Presentation

from test_p10_12_d1_d4_import import FIX, importer_fichier, exporter, reglages, C

PREUVES = Path(os.environ.get("TRAME_P10_PREUVES", "")) / "d2b" if os.environ.get("TRAME_P10_PREUVES") else None
JAN, FEV, MAR, AVR, MAI, JUN = "2026-01-01", "2026-02-01", "2026-03-01", "2026-04-01", "2026-05-01", "2026-06-01"


def serie_xl(iso):
    return float((date.fromisoformat(iso) - date(1899, 12, 30)).days)


def _ref(parent, tag, f, code, pts, nombre):
    """Référence native (c:numRef / c:strRef) + cache, positions absentes non écrites (observation manquante)."""
    for e in list(parent):
        parent.remove(e)
    ref = etree.SubElement(parent, C + tag)
    etree.SubElement(ref, C + "f").text = f
    cache = etree.SubElement(ref, C + ("numCache" if nombre else "strCache"))
    if nombre:
        etree.SubElement(cache, C + "formatCode").text = code
    etree.SubElement(cache, C + "ptCount").set("val", str(len(pts)))
    for i, v in enumerate(pts):
        if v is None:
            continue
        pt = etree.SubElement(cache, C + "pt")
        pt.set("idx", str(i))
        etree.SubElement(pt, C + "v").text = str(v)


def poser(chemin, sortie, series, texte=False, date_ax=False, formats=None):
    """series = {rang de série (0, 1, …): [(catégorie ou date ISO, valeur | None)]} : réécrit c:cat et c:val de ces séries (colonnes
    propres D/E, F/G, … du classeur) dans le XML ET dans le classeur embarqué. formats = {rang d'axe de valeurs: formatCode}."""
    prs = Presentation(chemin)
    gf = next(sh for sh in prs.slides[0].shapes if sh.has_chart)
    cs = gf.chart._chartSpace
    sers = list(cs.iter(C + "ser"))
    wb = load_workbook(io.BytesIO(gf.chart.part.chart_workbook.xlsx_part.blob))
    ws = wb.worksheets[0]
    for k, obs in series.items():
        col_c, col_v = "DFHJ"[k], "EGIK"[k]
        n = len(obs)
        cats = [c if texte else serie_xl(c) for c, _ in obs]
        _ref(sers[k].find(C + "cat"), "strRef" if texte else "numRef", f"Sheet1!${col_c}$2:${col_c}${n + 1}", "yyyy\\-mm\\-dd", cats, not texte)
        _ref(sers[k].find(C + "val"), "numRef", f"Sheet1!${col_v}$2:${col_v}${n + 1}", "General", [v for _, v in obs], True)
        ws[f"{col_c}1"], ws[f"{col_v}1"] = "Dates", sers[k].findtext(f"{C}tx//{C}v") or f"S{k}"
        for i, (c, v) in enumerate(obs, start=2):
            ws[f"{col_c}{i}"] = c if texte else date.fromisoformat(c)
            if not texte:
                ws[f"{col_c}{i}"].number_format = "yyyy-mm-dd"
            ws[f"{col_v}{i}"] = v
    for rang, code in (formats or {}).items():
        cs.xpath(".//c:valAx")[rang].find(C + "numFmt").set("formatCode", code)
    if date_ax:
        for ax in cs.xpath(".//c:catAx"):
            ax.tag = C + "dateAx"
    tampon = io.BytesIO()
    wb.save(tampon)
    gf.chart.part.chart_workbook.update_from_xlsx_blob(tampon.getvalue())
    prs.save(sortie)
    return sortie


def couples(ch):
    """{nom de série: [(date, valeur)]} et affectation aux axes."""
    st = ch["style"]["seriesStyles"]
    return ({s["label"]: [(p["x"], p["y"]) for p in s["cachedPoints"]] for s in ch["content"]["series"]},
            {s["label"]: st[s["seriesKey"]].get("axis", "primary") for s in ch["content"]["series"]})


def tableau(nom, attendu, obtenu, axes):
    """Preuve : Série | date originale | valeur originale | date réimportée | valeur réimportée | axe."""
    if PREUVES is None:
        return
    PREUVES.mkdir(parents=True, exist_ok=True)
    lignes = ["| Série | Date originale | Valeur originale | Date réimportée | Valeur réimportée | Axe |", "|---|---|---|---|---|---|"]
    for s, obs in attendu.items():
        recu = obtenu.get(s, [])
        for i, (d, v) in enumerate(obs):
            d2, v2 = recu[i] if i < len(recu) else ("—", "—")
            lignes.append(f"| {s} | {d} | {v} | {d2} | {v2} | {axes.get(s)} |")
    (PREUVES / f"{nom}.md").write_text("\n".join(lignes) + "\n", encoding="utf-8")


def parcours(tmp_path, nom, series, attendu, axes_attendus=None, **kw):
    """PPTX externe → import → export → réimport ; couples (date, valeur) identiques à chaque étape."""
    r = reglages(tmp_path)
    f = poser(FIX / "Y10_historique_deux_axes.pptx", tmp_path / f"{nom}.pptx", series, **kw)
    m, charts = importer_fichier(r, f)
    assert len(charts) == 1, [e["kind"] for s in m["slides"] for e in s["elements"]]
    obtenu, axes = couples(charts[0])
    tableau(nom, attendu, obtenu, axes)
    assert obtenu == attendu, obtenu
    assert axes == (axes_attendus or {"Série 1": "primary", "Série 2": "secondary"}), axes
    g = exporter(r, m, tmp_path, f"{nom}_reexport")
    m2, (ch2,) = importer_fichier(r, g)
    obtenu2, axes2 = couples(ch2)
    tableau(f"{nom}_apres_export_reimport", attendu, obtenu2, axes2)
    assert obtenu2 == attendu and axes2 == axes, obtenu2
    if PREUVES is not None:
        PREUVES.mkdir(parents=True, exist_ok=True)
        (PREUVES / f"{nom}.pptx").write_bytes(f.read_bytes())
        (PREUVES / f"{nom}_reexport.pptx").write_bytes(g.read_bytes())
        (PREUVES / f"{nom}_modele_reimporte.json").write_text(json.dumps(ch2, ensure_ascii=False, indent=1), encoding="utf-8")
    return charts[0], ch2


S1 = [(JAN, 1.0), (FEV, 2.0), (MAR, 1.5)]


def test_d2b_dates_communes(tmp_path):
    s2 = [(JAN, 1000.0), (FEV, 2500.0), (MAR, 1800.0)]                                            # mêmes dates, valeurs différentes
    ch, _ = parcours(tmp_path, "communes", {0: S1, 1: s2}, {"Série 1": S1, "Série 2": s2})
    assert "mêmes dates" not in ch["description"]                                                 # chemin historique : aucun diagnostic


def test_d2b_dates_entierement_differentes_cas_du_contre_audit(tmp_path):
    s2 = [(AVR, 1000.0), (MAI, 2500.0), (JUN, 1800.0)]
    ch, ch2 = parcours(tmp_path, "differentes", {1: s2}, {"Série 1": S1, "Série 2": s2})          # 1 000 ↔ avril (jamais janvier)
    assert ch["content"]["xKind"] == "date" and "mêmes dates" in ch["description"]


def test_d2b_dates_partiellement_communes(tmp_path):
    s2 = [(FEV, 1000.0), (MAR, 2500.0), (AVR, 1800.0)]
    parcours(tmp_path, "partielles", {1: s2}, {"Série 1": S1, "Série 2": s2})


def test_d2b_nombre_d_observations_different(tmp_path):
    s2 = [(JAN, 10.0), (FEV, 20.0), (MAR, 30.0), (AVR, 40.0), (MAI, 50.0), (JUN, 60.0)]          # 6 observations contre 3 (jamais tronquées)
    parcours(tmp_path, "nombre", {1: s2}, {"Série 1": S1, "Série 2": s2})


def test_d2b_categories_textuelles_differentes(tmp_path):
    s1, s2 = [("A", 1.0), ("B", 2.0), ("C", 1.5)], [("C", 1000.0), ("D", 2500.0)]
    ch, _ = parcours(tmp_path, "texte", {0: s1, 1: s2}, {"Série 1": s1, "Série 2": s2}, texte=True)
    assert ch["content"]["xKind"] == "category"


def test_d2b_plusieurs_series_d_un_meme_groupe_aux_categories_differentes(tmp_path):
    """Le fichier historique porte une série par groupe : on ajoute une 3e série au groupe principal (copie XML) aux dates propres."""
    r = reglages(tmp_path)
    prs = Presentation(FIX / "Y10_historique_deux_axes.pptx")
    cs = next(sh for sh in prs.slides[0].shapes if sh.has_chart).chart._chartSpace
    import copy
    s1 = cs.xpath(".//c:lineChart")[0].find(C + "ser")
    s3 = copy.deepcopy(s1)
    s3.find(C + "idx").set("val", "2"), s3.find(C + "order").set("val", "2")
    s3.find(f"{C}tx//{C}v").text = "Série 3"
    s1.addnext(s3)
    base = tmp_path / "groupe.pptx"
    prs.save(base)
    s3_obs = [(FEV, 7.0), (MAR, 8.0), (AVR, 9.0)]
    s2 = [(JAN, 1000.0), (FEV, 2500.0), (MAR, 1800.0)]
    f = poser(base, tmp_path / "groupe2.pptx", {1: s3_obs})                                       # rang 1 = la 3e série (2e du groupe principal)
    m, (ch,) = importer_fichier(r, f)
    obtenu, axes = couples(ch)
    attendu = {"Série 1": S1, "Série 3": s3_obs, "Série 2": s2}
    tableau("meme_groupe", attendu, obtenu, axes)
    assert obtenu == attendu and axes == {"Série 1": "primary", "Série 3": "primary", "Série 2": "secondary"}, (obtenu, axes)
    m2, (ch2,) = importer_fichier(r, exporter(r, m, tmp_path, "meme_groupe_reexport"))
    assert couples(ch2) == (obtenu, axes)


def test_d2b_observations_manquantes_et_zeros_valides(tmp_path):
    s2 = [(AVR, 0.0), (MAI, None), (JUN, 1800.0)]                                                 # zéro valide conservé ; mai absent (jamais 0)
    attendu = {"Série 1": S1, "Série 2": [(AVR, 0.0), (JUN, 1800.0)]}
    _, ch2 = parcours(tmp_path, "manquantes", {1: s2}, attendu)
    assert all(p["y"] is not None for s in ch2["content"]["series"] for p in s["cachedPoints"])


def test_d2b_deux_axes_formats_financiers_differents(tmp_path):
    s2 = [(AVR, 1000.0), (MAI, 2500.0), (JUN, 1800.0)]
    ch, ch2 = parcours(tmp_path, "formats", {1: s2}, {"Série 1": S1, "Série 2": s2}, formats={0: '#,##0.0" %"', 1: '#,##0" €"'})
    for c in (ch, ch2):
        assert c["style"]["axisY"]["format"]["kind"] == "percent" and c["style"]["axisY2"]["format"] == {"kind": "currency", "decimals": 0, "currency": "EUR"}


def test_d2b_axe_de_dates_natif_dates_entrelacees(tmp_path):
    """c:dateAx : chaque point est placé à SA date (ordre chronologique) — représentable nativement, aucune réassociation."""
    s1, s2 = [(JAN, 1.0), (MAR, 1.5)], [(FEV, 1000.0), (AVR, 2500.0)]
    ch, _ = parcours(tmp_path, "date_ax", {0: s1, 1: s2}, {"Série 1": s1, "Série 2": s2}, date_ax=True)
    assert ch["style"]["axisX"].get("timeScale") == "time"


def test_d2b_graphique_classique_un_seul_axe_inchange(tmp_path):
    r = reglages(tmp_path)
    _, (ch,) = importer_fichier(r, FIX / "Y1_auto.pptx")
    obtenu, axes = couples(ch)
    assert len(obtenu) == 1 and [v for _, v in next(iter(obtenu.values()))] == [1.0, 2.0, 1.5, 4.0, 3.0] and set(axes.values()) == {"primary"}
    assert "mêmes dates" not in ch["description"]


@pytest.mark.parametrize("nom,series,texte,motif", [
    ("ordre_contradictoire", {0: [("A", 1.0), ("B", 2.0), ("C", 3.0)], 1: [("C", 10.0), ("A", 30.0)]}, True, "ordre des catégories contradictoire"),
    ("dates_entrelacees", {0: [(JAN, 1.0), (MAR, 3.0)], 1: [(FEV, 10.0)]}, False, "entrelacées"),
    ("categorie_repetee", {1: [("A", 10.0), ("A", 20.0)]}, True, "répétée"),
])
def test_d2b_configurations_non_representables_reprises_en_image(tmp_path, nom, series, texte, motif):
    r = reglages(tmp_path)
    if nom == "categorie_repetee":
        series = {0: [("A", 1.0), ("B", 2.0)], **series}
    f = poser(FIX / "Y10_historique_deux_axes.pptx", tmp_path / f"{nom}.pptx", series, texte=texte)
    m, charts = importer_fichier(r, f)
    assert charts == []                                                                           # aucun graphique natif trompeur
    img = next(e for s in m["slides"] for e in s["elements"] if e["kind"] == "image")
    assert motif in img["description"] and "repris en image" in img["description"], img["description"]
    if PREUVES is not None:
        PREUVES.mkdir(parents=True, exist_ok=True)
        (PREUVES / f"repli_{nom}.pptx").write_bytes(f.read_bytes())
        (PREUVES / f"repli_{nom}.json").write_text(json.dumps(img, ensure_ascii=False, indent=1), encoding="utf-8")
