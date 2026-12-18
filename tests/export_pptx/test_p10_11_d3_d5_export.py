"""P10-11 (D2, D3, D5, D6.2) — export PowerPoint natif : aucune observation perdue (dates dupliquées, valeurs manquantes), tracé
chronologique sans toucher au modèle, formats natifs sur l'axe par observation, intervalles numériques. Oracle indépendant : lecture
du XML du graphique ET du classeur Excel embarqué (openpyxl), comparée à une référence qui conserve les multiplicités."""
import copy
import datetime as dt
import io
from collections import Counter

from fastapi.testclient import TestClient
from openpyxl import load_workbook
from pptx import Presentation

from test_p10_11_import_echelle import importer, serie_excel, IRREGULIER
from trame import projets
from trame_api import creer_app


def graphe(tmp, points_par_serie, axe=None, genre="line", nom="g", kind="date", style=None):
    r, m, ch = importer(tmp, IRREGULIER, nom)
    base = ch["content"]["series"][0]
    series, liaisons = [], []
    for i, pts in enumerate(points_par_serie, start=1):
        s = copy.deepcopy(base)
        s["seriesKey"], s["label"] = f"s{i}", f"Série {i}"
        s["bindingId"] = projets.nouvel_id("bnd")
        liaisons.append({"bindingId": s["bindingId"], "role": "series", "label": f"Série {i}", "seriesId": None, "universeId": None})
        s["cachedPoints"] = [{"x": x, "y": y} for x, y in pts]
        series.append(s)
    ch["bindings"] = liaisons
    ch["content"]["series"], ch["content"]["chartType"], ch["content"]["xKind"] = series, genre, kind
    ch["style"]["seriesStyles"] = {s["seriesKey"]: {"color": "#1F77B4", "lineWidthPt": 2, "showMarkers": True} for s in series}
    ch["style"]["axisX"] = {"show": True, "title": None, "format": {"kind": "date" if kind == "date" else "number", "decimals": 1, "currency": None}, **(axe or {})}
    ch["style"].update(style or {})
    return r, m, ch


def cache(xml, rang_serie, bloc):
    """Valeurs du cache (cat ou val) indexées par c:idx, None si absente : ce que PowerPoint lirait."""
    ser = xml.xpath(".//c:ser")[rang_serie]
    n = int(ser.xpath(f"c:{bloc}//c:ptCount/@val")[0])
    sortie = [None] * n
    for pt in ser.xpath(f"c:{bloc}//c:pt"):
        sortie[int(pt.get("idx"))] = pt.xpath("c:v/text()")[0]
    return sortie


def classeur(blob):
    return [list(l) for l in load_workbook(io.BytesIO(blob)).active.iter_rows(values_only=True)]


def export_complet(r, m):
    p = projets.creer(r, m, "D3")
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    assert rep.status_code == 200, rep.text
    gf = next(sh for sh in Presentation(io.BytesIO(rep.content)).slides[0].shapes if sh.has_chart)
    return gf.chart._chartSpace, gf.chart.part.chart_workbook.xlsx_part.blob


def observations_xml(xml, rang):
    cats = [int(float(v)) for v in cache(xml, rang, "cat")]
    vals = cache(xml, rang, "val")
    return [(c, None if v is None else float(v)) for c, v in zip(cats, vals)]


def jour(s):
    return serie_excel(dt.date.fromisoformat(s))


def test_dates_dupliquees_toutes_les_observations_conservees_courbe_et_colonne(tmp_path):
    for genre in ("line", "column"):
        pts = [("2026-01-01", 1.0), ("2026-01-01", 9.0), ("2026-01-31", 3.0), ("2026-01-01", 1.0)]   # deux valeurs différentes + doublon strict
        r, m, ch = graphe(tmp_path, [pts], {"timeScale": "time"}, genre, nom=f"dup{genre}")
        xml, blob = export_complet(r, m)
        ref = Counter((jour(x), y) for x, y in pts)           # référence indépendante, multiplicités conservées
        assert Counter(observations_xml(xml, 0)) == ref, observations_xml(xml, 0)
        assert [o for o in observations_xml(xml, 0) if o[0] == jour("2026-01-01")] == [(jour("2026-01-01"), v) for v in (1.0, 9.0, 1.0)]   # ordre relatif conservé
        lignes = classeur(blob)[1:]
        assert Counter((serie_excel(l[0].date()), float(l[1])) for l in lignes) == ref        # classeur embarqué : même multiset
        assert xml.xpath(".//c:dateAx") and ch["content"]["series"][0]["cachedPoints"] == [{"x": x, "y": y} for x, y in pts]   # modèle intact


def test_series_asymetriques_et_valeurs_manquantes_sans_perte(tmp_path):
    s1 = [("2026-01-01", 1.0), ("2026-01-01", 2.0), ("2026-01-02", None), ("2026-01-31", 5.0)]
    s2 = [("2026-01-01", 7.0), ("2026-01-31", 8.0), ("2026-01-31", 9.0)]
    r, m, _ = graphe(tmp_path, [s1, s2], {"timeScale": "time"}, "line", nom="asym")
    xml, blob = export_complet(r, m)
    for rang, pts in enumerate((s1, s2)):
        obtenu = Counter((c, v) for c, v in observations_xml(xml, rang) if v is not None)
        ref = Counter((jour(x), y) for x, y in pts if y is not None)
        assert obtenu == ref, (rang, obtenu, ref)
    lignes = classeur(blob)[1:]
    assert sum(1 for l in lignes if l[1] is not None) == 3 and sum(1 for l in lignes if l[2] is not None) == 3   # aucune valeur ajoutée


def test_dates_non_triees_trajectoire_chronologique_sans_desassocier_dates_et_valeurs(tmp_path):
    pts = [("2026-01-31", 3.0), ("2026-01-01", 1.0), ("2026-01-02", 2.0)]
    r, m, ch = graphe(tmp_path, [pts], {"timeScale": "time"}, "line", nom="nontrie")
    xml, _ = export_complet(r, m)
    assert observations_xml(xml, 0) == [(jour("2026-01-01"), 1.0), (jour("2026-01-02"), 2.0), (jour("2026-01-31"), 3.0)]   # chronologique, date/valeur associées
    assert [p["x"] for p in ch["content"]["series"][0]["cachedPoints"]] == ["2026-01-31", "2026-01-01", "2026-01-02"]   # ordre enregistré intact


def test_dates_decroissantes_croissantes_limites(tmp_path):
    for pts in ([("2026-03-01", 3.0), ("2026-02-01", 2.0), ("2026-01-01", 1.0)], [("2026-01-01", 1.0), ("2026-02-01", 2.0), ("2026-03-01", 3.0)]):
        r, m, _ = graphe(tmp_path, [pts], {"timeScale": "time", "min": "2026-02-01", "max": "2026-02-15"}, "line", nom="ord")
        xml, _ = export_complet(r, m)
        assert [c for c, _ in observations_xml(xml, 0)] == sorted(jour(x) for x, _ in pts)
        assert xml.xpath(".//c:dateAx/c:scaling/c:min/@val") == [str(jour("2026-02-01"))]
        assert len(observations_xml(xml, 0)) == 3                                             # aucune observation supprimée par les limites


def test_axe_par_observation_dates_reelles_et_format_natif(tmp_path):
    pts = [("2026-01-15", 1.0), ("2026-02-15", 2.0), ("2026-03-15", 3.0)]
    attendu = {"day": "dd/mm/yyyy", "monthYear": "mmm yy", "full": "mmmm yyyy", "year": "yyyy"}
    for cle, code in attendu.items():
        r, m, _ = graphe(tmp_path, [pts], {"timeScale": "index", "labelFormat": cle}, "line", nom="fmt" + cle)
        xml, blob = export_complet(r, m)
        assert xml.xpath(".//c:catAx") and not xml.xpath(".//c:dateAx")                      # le mode par observation reste catAx
        assert xml.xpath(".//c:catAx/c:numFmt/@formatCode") == [code] and xml.xpath(".//c:catAx/c:numFmt/@sourceLinked") == ["0"]
        assert xml.xpath(".//c:ser[1]/c:cat/c:numRef") and [int(float(v)) for v in cache(xml, 0, "cat")] == [jour(x) for x, _ in pts]
        assert [l[0].date() for l in classeur(blob)[1:]] == [dt.date.fromisoformat(x) for x, _ in pts]   # valeur brute du classeur = vraie date


def test_aller_retour_catax_dates_numeriques_reste_catax_et_par_observation(tmp_path):
    from trame import conversion
    pts = [("2026-01-15", 1.0), ("2026-02-15", 2.0), ("2026-03-15", 3.0)]
    r, m, _ = graphe(tmp_path, [pts], {"timeScale": "index", "labelFormat": "full"}, "line", nom="aller")
    p = projets.creer(r, m, "AR")
    rep = TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"], "confirmations": ["origine-indisponible"]})
    src = tmp_path / "aller.pptx"
    src.write_bytes(rep.content)
    m2, _ = conversion.convertir(r, src, None, src.name)
    ch2 = next(e for s in m2["slides"] for e in s["elements"] if e["kind"] == "chart")
    ax = ch2["style"]["axisX"]
    assert ch2["content"]["xKind"] == "date" and ax["timeScale"] == "index" and ax["labelFormat"] == "full", ax
    assert [p["x"] for p in ch2["content"]["series"][0]["cachedPoints"]] == [x for x, _ in pts]


def test_projet_ancien_sans_cle_garde_les_libelles_texte(tmp_path):
    pts = [("2026-01-15", 1.0), ("2026-02-15", 2.0)]
    r, m, _ = graphe(tmp_path, [pts], {}, "line", nom="ancien")
    xml, _ = export_complet(r, m)
    assert xml.xpath(".//c:catAx") and xml.xpath(".//c:ser[1]/c:cat/c:strRef") and xml.xpath(".//c:catAx/c:numFmt/@formatCode") == ["General"]


def test_limites_dates_par_observation_non_natives_rien_supprime(tmp_path):
    pts = [("2026-01-15", 1.0), ("2026-02-15", 2.0), ("2026-03-15", 3.0)]
    r, m, _ = graphe(tmp_path, [pts], {"timeScale": "index", "labelFormat": "monthYear", "min": "2026-02-01", "max": "2026-02-28"}, "line", nom="limidx")
    xml, _ = export_complet(r, m)
    assert len(cache(xml, 0, "cat")) == 3 and not xml.xpath(".//c:catAx/c:scaling/c:min")   # LIMITE ACCEPTÉE : non natif, rien supprimé


def test_nuage_intervalles_principal_et_secondaire_natifs(tmp_path):
    pts = [(7, 1.0), (10, 2.0), (13, 3.0)]
    for tk, majeur, mineur in (({"majorStep": 2, "minorStep": 1}, "2.0", "1.0"), ({"majorStep": 0.5}, "0.5", "0.25"),
                               ({"majorStep": 0.0000001}, None, "auto")):
        r, m, ch = graphe(tmp_path, [pts], {"min": 7, "max": 13, "ticks": tk}, "scatter", nom="xy", kind="number")
        xml, _ = export_complet(r, m)
        ax = xml.xpath(".//c:valAx")[0]
        assert ax.xpath("c:scaling/c:min/@val") == ["7.0"] and ax.xpath("c:scaling/c:max/@val") == ["13.0"]
        if majeur:
            assert ax.xpath("c:majorUnit/@val") == [majeur]
        else:
            assert float(ax.xpath("c:majorUnit/@val")[0]) >= 1.0                              # invalide / excessif → automatique
        if mineur == "auto":                                                                   # D11 : secondaire automatique = principal / 2
            assert float(ax.xpath("c:minorUnit/@val")[0]) == float(ax.xpath("c:majorUnit/@val")[0]) / 2
        else:
            assert ax.xpath("c:minorUnit/@val") == ([mineur] if mineur else [])


def test_intervalle_invalide_refuse_par_le_contrat(tmp_path):
    import pytest
    pts = [(7, 1.0), (13, 3.0)]
    for tk in ({"majorStep": -1}, {"minorStep": 0}, {"majorStep": float("nan")}):
        r, m, _ = graphe(tmp_path, [pts], {"min": 7, "max": 13, "ticks": tk}, "scatter", nom="xyinv", kind="number")
        with pytest.raises(projets.ProjetInvalide):
            projets.creer(r, m, "inv")


def test_echelle_y_des_seuls_points_de_la_fenetre_de_dates(tmp_path):
    """07/12/2026 : courbe arrêtée à une date de fin (axisX.max) : l'échelle Y exportée suit les points visibles, comme
    TRAME (chart-render.js xyModel), et non les observations postérieures restées dans le classeur."""
    pts = [("2026-01-01", 10.0), ("2026-02-01", 11.0), ("2026-03-01", 12.0), ("2026-04-01", 1000.0)]
    r, m, _ = graphe(tmp_path, [pts], {"timeScale": "time", "max": "2026-03-01"}, "line", nom="fenY")
    xml, _ = export_complet(r, m)
    haut = float(xml.xpath(".//c:valAx/c:scaling/c:max/@val")[0])
    assert 12.0 <= haut < 100.0, haut
    assert len(observations_xml(xml, 0)) == 4   # aucune observation supprimée
