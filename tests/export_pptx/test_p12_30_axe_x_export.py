"""P12-30 — disposition des libellés d'un axe X de dates : cadence régulière (moteur Python, port de axis-x.js), transmission native
explicite à PowerPoint (sélection exacte, angle, taille, zone de tracé), données et classeur financièrement intacts."""
import copy
import datetime as dt

import pytest

from test_p10_11_d3_d5_export import cache, classeur, export_complet, graphe, jour
from trame import axe_libelles as AL, projets


def ouvres(debut, fin):
    d = dt.date.fromisoformat(debut)
    while d <= dt.date.fromisoformat(fin):
        if d.weekday() < 5:
            yield d
        d += dt.timedelta(days=1)


QUOTIDIEN = [d.isoformat() for d in ouvres("2025-12-01", "2026-11-30")]
MENSUEL = [(dt.date(2025 + (m // 12), m % 12 + 1, 1) - dt.timedelta(days=1)).isoformat() for m in range(12, 36)]


def entree(dates, largeur=330.0, fmt="monthYear", **cles):
    jours = [AL.jour(dt.date.fromisoformat(d)) for d in dates]
    n = len(jours)
    libelle = lambda i: AL._date(jours[i]).strftime("%d/%m/%Y") if fmt == "day" else str(AL._date(jours[i]).year) if fmt == "year" \
        else f"{('janv', 'févr', 'mars', 'avr', 'mai', 'juin', 'juil', 'août', 'sept', 'oct', 'nov', 'déc')[AL._date(jours[i]).month - 1]} {AL._date(jours[i]).year % 100:02d}"
    return {"days": jours, "fmt": fmt, "ticks": None, "time": False, "xs": lambda extra: [30 + extra + i * (largeur - extra) / max(1, n - 1) for i in range(n)],
            "minX": 4, "maxX": largeur + 40, "edge": 2, "maxExtra": largeur * 0.15, "maxHeight": 60, "font": 8.5, "fixed": False, "minFont": 7,
            "angle": "auto", "density": "auto", "family": "Calibri", "bold": False, "label": libelle, **cles}


def mois(dates, d):
    return [AL._date(AL.jour(dt.date.fromisoformat(dates[i]))).year * 12 + AL._date(AL.jour(dt.date.fromisoformat(dates[i]))).month for i in d["indices"]]


@pytest.mark.parametrize("largeur", [90, 140, 220, 330, 600, 900])
@pytest.mark.parametrize("dates", [QUOTIDIEN, MENSUEL], ids=["quotidien", "mensuel"])
def test_cadence_mensuelle_toujours_reguliere_et_sans_doublon(largeur, dates):
    e = entree(dates, largeur)
    d = AL.disposer(e)
    m = mois(dates, d)
    ecarts = {b - a for a, b in zip(m, m[1:])}
    assert d["fit"] and len(ecarts) <= 1 and (not ecarts or next(iter(ecarts)) in (1, 2, 3, 4, 6, 12, 24)), (largeur, d["unit"], d["step"], m)
    libelles = [e["label"](i) for i in d["indices"]]
    assert len(set(libelles)) == len(libelles) and 7 <= d["font"] <= 8.5


def test_densite_croissante_avec_la_largeur_et_horizontal_si_possible():
    n = [len(AL.disposer(entree(QUOTIDIEN, w))["indices"]) for w in (90, 160, 330, 700)]
    assert n == sorted(n) and n[-1] == 12, n
    assert AL.disposer(entree(QUOTIDIEN, 700))["angle"] == 0
    petit = AL.disposer(entree(QUOTIDIEN, 200))
    assert petit["angle"] > 0 and len(petit["indices"]) > len(AL.disposer(entree(QUOTIDIEN, 200, angle=0))["indices"])


def test_mois_absents_jamais_inventes():
    trous = [d for d in QUOTIDIEN if d[:7] not in ("2026-04", "2026-05")]
    d = AL.disposer(entree(trous, 700))
    assert len(d["indices"]) == 10 and not {trous[i][:7] for i in d["indices"]} & {"2026-04", "2026-05"}


def test_dernier_libelle_prioritaire_ancre_la_cadence_sur_la_fin():
    d = AL.disposer(entree(QUOTIDIEN, 150, ticks={"mode": "smart", "keepLast": True}))
    assert d["indices"][-1] == len(QUOTIDIEN) - 1
    m = mois(QUOTIDIEN, d)
    assert len({b - a for a, b in zip(m, m[1:])}) == 1
    assert AL.disposer(entree(QUOTIDIEN, 150))["indices"][0] == 0


def test_reglages_manuels_respectes():
    for angle in (0, 30, 45, 60):
        assert AL.disposer(entree(QUOTIDIEN, 260, angle=angle))["angle"] == angle
    assert AL.disposer(entree(QUOTIDIEN, 260, fixed=True, font=11))["font"] == 11
    assert AL.disposer(entree(QUOTIDIEN, 260, minFont=8.5))["font"] == 8.5
    aeree, dense = (AL.disposer(entree(QUOTIDIEN, 600, density=x)) for x in ("sparse", "dense"))
    assert aeree["step"] >= 2 and len(dense["indices"]) >= len(AL.disposer(entree(QUOTIDIEN, 600))["indices"]) > len(aeree["indices"])


def test_intervalle_manuel_multiples_reguliers():
    d = AL.disposer(entree(QUOTIDIEN, 110, ticks={"mode": "classic", "majorStep": 2, "majorUnit": "months"}))
    assert d["step"] % 2 == 0 and set(d["indices"]) <= set(d["grid"])


def test_cas_limites_une_observation_et_place_insuffisante():
    assert AL.disposer(entree(["2026-01-31"]))["indices"] == [0]
    d = AL.disposer(entree(QUOTIDIEN, 5, maxHeight=1, angle=45))
    assert d["indices"] == [0] and not d["fit"] and d["font"] == 7


def axe_x(xml):
    return (xml.xpath(".//c:catAx") or xml.xpath(".//c:dateAx"))[0]


def rotation(axe):
    return axe.xpath("c:txPr/a:bodyPr")[0].get("rot"), axe.xpath("c:txPr/a:bodyPr")[0].get("wrap")


def etiquetes(xml):
    """Rangs dont le libellé est affiché par PowerPoint (formats par point du cache)."""
    return [int(p.get("idx")) for p in xml.xpath(".//c:ser[1]/c:cat//c:pt") if p.get("formatCode") != ";;;"]


def test_quotidien_par_observation_selection_exacte_axe_natif_et_donnees_intactes(tmp_path):
    pts = [(d, 100 + i / 10) for i, d in enumerate(QUOTIDIEN)]
    r, m, ch = graphe(tmp_path, [pts], {}, "line", nom="quot")
    avant = copy.deepcopy(ch["content"])
    xml, blob = export_complet(r, m)
    ax = axe_x(xml)
    assert ax.tag.endswith("catAx") and ax.xpath("c:auto/@val") == ["0"] and ax.xpath("c:tickLblSkip/@val") == ["1"]
    assert ax.xpath("c:numFmt/@sourceLinked") == ["1"] and rotation(ax)[1] == "none"
    visibles = etiquetes(xml)
    rangs = [int(QUOTIDIEN[i][:4]) * 12 + int(QUOTIDIEN[i][5:7]) for i in visibles]                 # un seul libellé par mois, cadence fixe
    assert len({b - a for a, b in zip(rangs, rangs[1:])}) == 1 and visibles[0] == 0, rangs
    assert [int(float(v)) for v in cache(xml, 0, "cat")] == [jour(d) for d in QUOTIDIEN]          # vraies dates, aucune retirée
    assert [float(v) for v in cache(xml, 0, "val")] == [y for _, y in pts]
    lignes = classeur(blob)[1:]
    assert len(lignes) == len(pts) and all(isinstance(l[0], dt.datetime) for l in lignes)
    assert ch["content"] == avant
    assert xml.xpath(".//c:plotArea/c:layout/c:manualLayout/c:layoutTarget/@val") == ["inner"]   # zone de tracé transmise


def test_mensuel_regulier_saut_natif_et_libelles_texte_historiques(tmp_path):
    r, m, _ = graphe(tmp_path, [[(d, i) for i, d in enumerate(MENSUEL)]], {}, "column", nom="mens")
    for s in m["slides"][0]["elements"]:
        if s["kind"] == "chart":
            s["layout"].update(width=0.3, height=0.4)
    xml, blob = export_complet(r, m)
    ax = axe_x(xml)
    assert int(ax.xpath("c:tickLblSkip/@val")[0]) >= 1 and not xml.xpath(".//c:ser/c:cat//c:pt[@formatCode]")
    assert [l[0] for l in classeur(blob)[1:3]] == ["déc 25", "janv 26"] and ax.xpath("c:txPr/a:bodyPr/@rot")


def test_temporel_cadence_et_angle_explicites(tmp_path):
    trois_ans = [d.isoformat() for d in ouvres("2023-12-01", "2026-11-30")]
    r, m, _ = graphe(tmp_path, [[(d, i) for i, d in enumerate(trois_ans)]], {"timeScale": "time"}, "line", nom="temps")
    xml, _ = export_complet(r, m)
    ax = axe_x(xml)
    assert ax.tag.endswith("dateAx") and ax.xpath("c:majorTimeUnit/@val") == ["months"] and int(ax.xpath("c:majorUnit/@val")[0]) >= 1
    assert rotation(ax)[0] in ("0", "-1800000", "-2700000", "-3600000") and rotation(ax)[1] == "none"


def test_reglages_du_modele_transmis_et_contrat(tmp_path):
    pts = [(d, i) for i, d in enumerate(QUOTIDIEN)]
    r, m, _ = graphe(tmp_path, [pts], {"labelLayout": {"angle": 60, "fontSizePt": 11}}, "line", nom="manuel")
    xml, _ = export_complet(r, m)
    ax = axe_x(xml)
    assert rotation(ax)[0] == "-3600000" and ax.xpath("c:txPr//a:defRPr/@sz") == ["1100"]
    for faux in ({"angle": 12}, {"density": "x"}, {"fontSizePt": 2}, {"autre": 1}):
        r2, m2, _ = graphe(tmp_path, [pts], {"labelLayout": faux}, "line", nom=f"faux{len(str(faux))}{list(faux)[0]}")
        with pytest.raises(projets.ProjetInvalide, match="labelLayout"):
            projets.creer(r2, m2, "refus")


def test_categories_horizontales_seulement_si_les_noms_tiennent(tmp_path):
    for nom, cats, attendu in (("courts", ["A", "B", "C"], "0"), ("longs", [f"Fonds Actions Europe Synthétique numéro {i}" for i in range(12)], "-2700000")):
        r, m, _ = graphe(tmp_path, [[(c, i + 1) for i, c in enumerate(cats)]], {}, "column", nom=nom, kind="category")
        xml, blob = export_complet(r, m)
        assert (axe_x(xml).xpath("c:txPr/a:bodyPr")[0].get("rot")) == attendu
        assert [l[0] for l in classeur(blob)[1:]] == cats                                     # noms complets, classeur intact


def test_nuage_libelles_aux_bords_meme_avec_valeurs_negatives(tmp_path):
    r, m, _ = graphe(tmp_path, [[(x, y) for x, y in ((-12.5, -4.0), (0.0, 2.5), (30.0, 9.0))]], {}, "scatter", nom="nuage", kind="number")
    xml, _ = export_complet(r, m)
    assert [a.xpath("c:tickLblPos/@val")[0] for a in xml.xpath(".//c:plotArea/c:valAx")] == ["low", "low"]


def test_une_seule_periode_affichable_rendu_historique(tmp_path):
    r, m, _ = graphe(tmp_path, [[("2026-01-01", 1), ("2026-01-02", 2), ("2026-01-31", 3)]], {"timeScale": "time"}, "line", nom="janvier")
    xml, _ = export_complet(r, m)
    ax = axe_x(xml)
    assert ax.tag.endswith("dateAx") and not ax.xpath("c:majorUnit") and not ax.xpath("c:txPr/a:bodyPr/@rot")


@pytest.mark.parametrize("largeur,maxi,police,angle", [(330, 20, 24, 60), (90, 20, 24, 60), (90, 30, 14, 30), (160, 25, 18, 45), (330, 12, 12, 0)])
def test_c1_reglages_manuels_jamais_modifies_en_petite_dimension(largeur, maxi, police, angle):
    d = AL.disposer(entree(QUOTIDIEN, largeur, maxHeight=maxi, fixed=True, font=police, angle=angle))
    assert (d["angle"], d["font"]) == (angle, police) and d["indices"]
    assert 0 < d["height"] <= max(maxi, police * 1.7)
    seul_angle = AL.disposer(entree(QUOTIDIEN, largeur, maxHeight=maxi, angle=angle))
    seule_police = AL.disposer(entree(QUOTIDIEN, largeur, maxHeight=maxi, fixed=True, font=police))
    assert seul_angle["angle"] == angle and seule_police["font"] == police


def test_c1_hauteur_supplementaire_avant_de_signaler_la_limite():
    d = AL.disposer(entree(QUOTIDIEN, 330, maxHeight=20, hardHeight=90, fixed=True, font=12, angle=60))
    assert d["fit"] and (d["angle"], d["font"]) == (60, 12) and 20 < d["height"] <= 90 and len(d["indices"]) > 1
    auto = AL.disposer(entree(QUOTIDIEN, 330))
    assert AL.disposer(entree(QUOTIDIEN, 330, hardHeight=200)) == auto               # disposition automatique inchangée


def test_a1_noms_longs_inclines_noms_complets_donnees_intactes(tmp_path):
    noms = [f"Fonds Diversifié Patrimoine {i}" for i in range(1, 9)]
    r, m, ch = graphe(tmp_path, [[(c, i + 1) for i, c in enumerate(noms)]], {}, "column", nom="noms", kind="category")
    avant = copy.deepcopy(ch["content"])
    xml, blob = export_complet(r, m)
    ax = axe_x(xml)
    assert ax.tag.endswith("catAx") and rotation(ax) == ("-2700000", "none") and ax.xpath("c:tickLblSkip/@val")
    assert cache(xml, 0, "cat") == noms and [l[0] for l in classeur(blob)[1:]] == noms
    assert ch["content"] == avant and not xml.xpath(".//c:ser/c:cat//c:pt[@formatCode]")


def test_a1_noms_complets_tenus_dans_la_zone_avant_toute_abreviation():
    o = {"labels": [f"Fonds Actions Europe Synthétique {i}" for i in range(8)], "left": 40, "right": 400, "minX": 4, "maxExtra": 108,
         "maxHeight": 105, "font": 8.5, "minFont": 7, "family": "Calibri", "bold": False}
    d = AL.disposer_noms(o)
    assert not d["cut"] and d["texts"] == o["labels"] and d["height"] <= o["maxHeight"] and 7 <= d["font"] <= 8.5
    assert AL.disposer_noms(dict(o, maxHeight=30, minFont=8.5))["font"] == 8.5      # taille choisie : jamais réduite
