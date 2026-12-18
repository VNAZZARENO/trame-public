"""T05.25 — camemberts et anneaux PowerPoint importés en graphiques modifiables (contrat poc-2 § 7.2).

Fichiers .pptx générés ici (python-pptx, XML retouché pour les cas que la bibliothèque n'écrit pas), convertis par
`trame.conversion`, puis par le vrai point de dépôt `/api/depots` (rendu LibreOffice simulé) et enregistrés par
`PUT /api/projets/{id}`. Valeurs comparées à l'égalité exacte : aucune valeur inventée, aucune arrondie.
"""
import copy
from datetime import date
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.util import Emu, Pt

from config import Settings
from trame import conversion, donnees, lecture, magasin, poc2, projets
from trame_api import creer_app
from test_trame import _faux_rendu, faux_dataloader

C = "http://schemas.openxmlformats.org/drawingml/2006/chart"
NS = {"c": C}
LARGEUR, HAUTEUR = Emu(12192000), Emu(6858000)


# -- fabrication des .pptx ------------------------------------------------------------------

def _presentation():
    pres = Presentation()
    pres.slide_width, pres.slide_height = LARGEUR, HAUTEUR
    return pres


def _graphe(pres, genre, categories, series, *, format_nombre=None, nom="Graphe", diapo=None):
    """Ajoute un graphe ; `series` : [(nom, valeurs)]. Renvoie l'objet python-pptx `chart`."""
    donnees_graphe = CategoryChartData(number_format=format_nombre) if format_nombre else CategoryChartData()
    donnees_graphe.categories = categories
    for nom_serie, valeurs in series:
        donnees_graphe.add_series(nom_serie, valeurs)
    diapo = diapo or pres.slides.add_slide(pres.slide_layouts[6])
    forme = diapo.shapes.add_chart(genre, LARGEUR // 4, HAUTEUR // 4, LARGEUR // 2, HAUTEUR // 2, donnees_graphe)
    forme.name = nom
    return forme.chart


def _xml(chart, balise, valeur):
    """Valeur de `c:<balise>` du tracé (firstSliceAng, holeSize : python-pptx les écrit toujours)."""
    chart.plots[0]._element.find(f"c:{balise}", NS).set("val", str(valeur))


def _renommer_trace(chart, balise):
    """Remplace le tracé (c:pieChart...) par `balise` : cas que python-pptx n'écrit ni ne lit (3D, secteurs de secteurs)."""
    trace = chart._chartSpace.find("c:chart/c:plotArea", NS)[0]
    trace.tag = f"{{{C}}}{balise}"


def _convertir(pres, tmp_path, reglages):
    chemin = tmp_path / "graphes.pptx"
    pres.save(chemin)
    projet, bilan = conversion.convertir(reglages, chemin, None, "graphes.pptx")
    assert projets.erreurs(projet) == []   # tout projet importé est valide pour le serveur (sinon : import refusé)
    return projet, bilan


def _elements(projet):
    return {e["name"]: e for d in projet["slides"] for e in d["elements"]}


@pytest.fixture
def reglages(tmp_path):
    return Settings(data_dir=tmp_path / "data")


@pytest.fixture
def client(reglages, monkeypatch):
    monkeypatch.setattr(lecture, "rendre", _faux_rendu)
    donnees.vider_cache()
    app = creer_app(reglages)
    app.state.lancer = lambda depot_id: magasin.traiter_depot(reglages, depot_id)
    app.state.dataloader = faux_dataloader
    return TestClient(app)


def _theme_accents(pres):
    theme = conversion.Theme(pres.slide_masters[0])
    return [theme.schema(f"accent{i}") for i in range(1, 7)]


# -- camembert et anneau simples --------------------------------------------------------------

def test_camembert_simple_devient_un_graphique_modifiable(tmp_path, reglages):
    pres = _presentation()
    _graphe(pres, XL_CHART_TYPE.PIE, ["Actions", "Obligations", "Monétaire"], [("Poids", (42.5, 37.0, 20.5))], nom="Allocation")
    projet, bilan = _convertir(pres, tmp_path, reglages)
    el = _elements(projet)["Allocation"]
    assert el["kind"] == "chart" and (bilan["en_image"], bilan["perdus"]) == (0, 0)   # T05.28 ajoute d'autres clés au bilan
    c, st = el["content"], el["style"]
    assert c["chartType"] == "pie" and c["xKind"] == "category" and c["series"] == []
    assert [(p["sliceKey"], p["label"], p["value"]) for p in c["slices"]] == [
        ("p1", "Actions", 42.5), ("p2", "Obligations", 37.0), ("p3", "Monétaire", 20.5)]
    # une liaison « cell » libre et distincte par part, référencée une fois
    assert [b["role"] for b in el["bindings"]] == ["cell"] * 3
    assert [p["bindingId"] for p in c["slices"]] == [b["bindingId"] for b in el["bindings"]]
    assert len({b["bindingId"] for b in el["bindings"]}) == 3
    assert all(b["seriesId"] is None and b["universeId"] is None for b in el["bindings"])
    # couleurs variées de PowerPoint : accents du thème, dans l'ordre des parts
    assert [st["sliceStyles"][k]["color"] for k in ("p1", "p2", "p3")] == _theme_accents(pres)[:3]
    assert st["pie"] == {"startAngleDeg": 0, "holeRatio": 0, "sort": "none"} and st["seriesStyles"] == {}
    assert el["detection"] == {"detected": True, "origin": "pptx-import"}
    assert el["description"].startswith("Camembert importé : 3 parts, valeurs du fichier")
    assert el["layout"]["x"] == pytest.approx(0.25) and el["layout"]["width"] == pytest.approx(0.5)


def test_anneau_trou_angle_couleurs_etiquettes_legende_titre(tmp_path, reglages):
    pres = _presentation()
    chart = _graphe(pres, XL_CHART_TYPE.DOUGHNUT, ["EUR", "USD", "GBP", "JPY"], [("Devises", (60, 25, 10, 5))], nom="Devises")
    couleurs = ["062406", "43A150", "BCDABC", "0C500C"]
    for point, hexa in zip(chart.plots[0].series[0].points, couleurs):
        point.format.fill.solid()
        point.format.fill.fore_color.rgb = RGBColor.from_string(hexa)
    _xml(chart, "holeSize", 65)
    _xml(chart, "firstSliceAng", 90)
    plot = chart.plots[0]
    plot.has_data_labels = True
    etiquettes = plot.data_labels
    etiquettes.show_value, etiquettes.show_percentage, etiquettes.show_category_name = False, True, True
    etiquettes.number_format, etiquettes.number_format_is_linked = "0.0%", False
    etiquettes.position = XL_LABEL_POSITION.OUTSIDE_END
    etiquettes.font.size = Pt(11)
    etiquettes.font.color.rgb = RGBColor(0x11, 0x22, 0x33)
    chart.has_legend = True
    chart.legend.position = XL_LEGEND_POSITION.BOTTOM
    chart.has_title = True
    chart.chart_title.text_frame.text = "Répartition par devise"
    projet, _ = _convertir(pres, tmp_path, reglages)
    el = _elements(projet)["Devises"]
    st = el["style"]
    assert el["content"]["chartType"] == "doughnut"
    assert [p["value"] for p in el["content"]["slices"]] == [60, 25, 10, 5]
    assert [v["color"] for v in st["sliceStyles"].values()] == ["#" + h for h in couleurs]
    assert st["pie"] == {"startAngleDeg": 90, "holeRatio": 0.65, "sort": "none"}
    assert st["dataLabels"] == {"show": True, "position": "outsideEnd", "content": "categoryPercent",
                                "format": {"kind": "percent", "decimals": 1, "currency": None},
                                "fontSizePt": 11.0, "color": "#112233", "lastPointOnly": False}
    assert st["showLegend"] and st["legendPosition"] == "bottom"
    assert st["showTitle"] and st["title"] == "Répartition par devise"


@pytest.mark.parametrize("taille,attendu,ecart", [(50, 0.5, False), (10, 0.1, False), (90, 0.9, False), (5, 0.1, True), (95, 0.9, True)])
def test_trou_de_l_anneau_borne_par_le_contrat(tmp_path, reglages, taille, attendu, ecart):
    pres = _presentation()
    chart = _graphe(pres, XL_CHART_TYPE.DOUGHNUT, ["A", "B"], [("S", (1, 2))], nom="Anneau")
    _xml(chart, "holeSize", taille)
    el = _elements(_convertir(pres, tmp_path, reglages)[0])["Anneau"]
    assert el["style"]["pie"]["holeRatio"] == attendu
    assert ("ramené entre 10 et 90 %" in el["description"]) is ecart


# -- valeurs : exactitude, pourcentages, cas limites --------------------------------------------

def test_valeurs_au_format_pourcentage_multipliees_par_cent_exactement(tmp_path, reglages):
    """Cas réel (FUND_E) : fractions au format 0.0 %, étiquettes « valeur » : 23,0 % comme dans PowerPoint."""
    brutes = (0.230395958459, 0.176554882635, 0.359266129413, 0.174672125279, 0.043936219257)
    pres = _presentation()
    chart = _graphe(pres, XL_CHART_TYPE.PIE, ["Énergie", "Technologies", "Efficacité", "Circulaire", "Autre"],
                    [("Poids", brutes)], format_nombre="0.0%", nom="Thèmes")
    chart.plots[0].has_data_labels = True
    chart.plots[0].data_labels.show_value = True
    projet, _ = _convertir(pres, tmp_path, reglages)
    el = _elements(projet)["Thèmes"]
    valeurs = [p["value"] for p in el["content"]["slices"]]
    assert valeurs == [float(Decimal(repr(v)) * 100) for v in brutes]
    assert valeurs[0] == 23.0395958459 and valeurs[4] == 4.3936219257   # pas d'écart binaire (0.2304 * 100)
    assert el["style"]["dataLabels"]["content"] == "value"
    assert el["style"]["dataLabels"]["format"] == {"kind": "percent", "decimals": 1, "currency": None}
    assert "valeurs au format % du fichier multipliées par 100" in el["description"]


def test_valeurs_sans_format_pourcentage_reprises_telles_quelles(tmp_path, reglages):
    pres = _presentation()
    _graphe(pres, XL_CHART_TYPE.PIE, ["A", "B"], [("S", (0.25, 0.75))], nom="Fractions")
    el = _elements(_convertir(pres, tmp_path, reglages)[0])["Fractions"]
    assert [p["value"] for p in el["content"]["slices"]] == [0.25, 0.75] and "multipliées" not in el["description"]


def test_valeurs_vides_nulles_et_negatives_sans_valeur_inventee(tmp_path, reglages):
    pres = _presentation()
    _graphe(pres, XL_CHART_TYPE.PIE, ["Plein", "Vide", "Zéro", "Négatif"], [("S", (10, None, 0, -5))], nom="Limites")
    el = _elements(_convertir(pres, tmp_path, reglages)[0])["Limites"]
    assert [(p["label"], p["value"]) for p in el["content"]["slices"]] == [("Plein", 10), ("Vide", None), ("Zéro", 0), ("Négatif", None)]
    assert "valeur négative -5 non reprise" in el["description"] and "1 part(s) sans valeur dans le fichier" in el["description"]
    assert len(el["bindings"]) == 4   # la part sans valeur reste une part, reliable plus tard


def test_format_pourcent_des_etiquettes_ne_change_pas_l_unite_des_valeurs(tmp_path, reglages):
    """Non-régression (22/10) : un format % posé sur les étiquettes ne fait pas de 60 une fraction à multiplier."""
    pres = _presentation()
    chart = _graphe(pres, XL_CHART_TYPE.PIE, ["A", "B"], [("S", (60, 40))], nom="Points")
    chart.plots[0].has_data_labels = True
    etiquettes = chart.plots[0].data_labels
    etiquettes.show_value, etiquettes.number_format, etiquettes.number_format_is_linked = True, "0%", False
    el = _elements(_convertir(pres, tmp_path, reglages)[0])["Points"]
    assert [p["value"] for p in el["content"]["slices"]] == [60, 40] and "multipliées" not in el["description"]
    assert el["style"]["dataLabels"]["format"]["kind"] == "number"
    assert "format % des étiquettes non repris" in el["description"]


# Convention des pourcentages (consigne du 22/10) : × 100 SEULEMENT si la donnée source est une fraction au format %.
#   cas « fraction »   : donnée 0,2304 au format 0.00 % -> 23,04 exactement (décimal), étiquette « 23,04 % » ;
#   cas « nombre »     : donnée 60 au format Standard   -> 60, aucune multiplication ;
#   cas « étiquettes » : donnée 60, seul l'affichage des étiquettes est au format %  -> 60, aucune multiplication,
#                        format % des étiquettes non repris et signalé.
CONVENTIONS = {
    "fraction": dict(valeurs=(0.2304, 0.7696), format_donnees="0.00%", format_etiquettes=None,
                     attendu=[23.04, 76.96], format_affiche={"kind": "percent", "decimals": 2, "currency": None}, signale="multipliées par 100"),
    "nombre": dict(valeurs=(60, 40), format_donnees=None, format_etiquettes=None,
                   attendu=[60, 40], format_affiche={"kind": "number", "decimals": 0, "currency": None}, signale=None),
    "etiquettes": dict(valeurs=(60, 40), format_donnees=None, format_etiquettes="0%",
                       attendu=[60, 40], format_affiche={"kind": "number", "decimals": 0, "currency": None}, signale="format % des étiquettes non repris"),
}


@pytest.mark.parametrize("cas", list(CONVENTIONS))
def test_convention_des_pourcentages_une_seule_fois_et_sans_perte(client, tmp_path, cas):
    c = CONVENTIONS[cas]
    pres = _presentation()
    chart = _graphe(pres, XL_CHART_TYPE.PIE, ["A", "B"], [("S", c["valeurs"])], format_nombre=c["format_donnees"], nom="Conv")
    chart.plots[0].has_data_labels = True
    etiquettes = chart.plots[0].data_labels
    etiquettes.show_value = True
    if c["format_etiquettes"]:
        etiquettes.number_format, etiquettes.number_format_is_linked = c["format_etiquettes"], False
    projet, _ = _deposer(client, pres, tmp_path)
    el = _elements(projet)["Conv"]
    # valeurs exactes (égalité stricte : 0.2304 * 100 vaudrait 23.040000000000003 en binaire)
    assert [p["value"] for p in el["content"]["slices"]] == c["attendu"]
    assert el["style"]["dataLabels"]["content"] == "value" and el["style"]["dataLabels"]["format"] == c["format_affiche"]
    assert ("multipliées par 100" in el["description"]) is (cas == "fraction")
    if c["signale"]:
        assert c["signale"] in el["description"]
    # jamais une seconde fois : ni par la migration, ni par l'enregistrement, ni par le rechargement
    assert poc2.migrer(projet)[0] == projet
    reponse = client.put(f"/api/projets/{projet['projectId']}", json={"projet": projet, "auteur": "Test", "base": projet["trame"]["revision"]})
    assert reponse.status_code == 200, reponse.text
    relu = _elements(client.get(f"/api/projets/{projet['projectId']}").json())["Conv"]
    assert [p["value"] for p in relu["content"]["slices"]] == c["attendu"]
    # liaisons DataLoader : libres, inchangées, une par part
    assert relu["bindings"] == el["bindings"] and all(b["seriesId"] is None and b["role"] == "cell" for b in relu["bindings"])


def test_toutes_les_valeurs_vides_restent_un_graphique_valide(tmp_path, reglages):
    pres = _presentation()
    _graphe(pres, XL_CHART_TYPE.DOUGHNUT, ["A", "B"], [("S", (None, None))], nom="Vide")
    el = _elements(_convertir(pres, tmp_path, reglages)[0])["Vide"]
    assert el["kind"] == "chart" and [p["value"] for p in el["content"]["slices"]] == [None, None]


def test_ordre_et_libelles_des_categories_conserves(tmp_path, reglages):
    noms = ["Zinc", "Argent", "Or", "Cuivre", "Étain", "Plomb", "Nickel"]
    pres = _presentation()
    _graphe(pres, XL_CHART_TYPE.PIE, noms, [("S", (7, 6, 5, 4, 3, 2, 1))], nom="Ordre")
    el = _elements(_convertir(pres, tmp_path, reglages)[0])["Ordre"]
    assert [p["label"] for p in el["content"]["slices"]] == noms
    assert [p["sliceKey"] for p in el["content"]["slices"]] == [f"p{i}" for i in range(1, 8)]
    # au-delà de six parts, PowerPoint reprend les accents : même cycle
    accents = _theme_accents(pres)
    assert [v["color"] for v in el["style"]["sliceStyles"].values()] == [accents[i % 6] for i in range(7)]


def test_categories_datees_en_iso(tmp_path, reglages):
    pres = _presentation()
    _graphe(pres, XL_CHART_TYPE.PIE, [date(2026, 6, 30), date(2026, 9, 30)], [("S", (1, 3))], nom="Dates")
    el = _elements(_convertir(pres, tmp_path, reglages)[0])["Dates"]
    assert [p["label"] for p in el["content"]["slices"]] == ["2026-06-30", "2026-09-30"]


def test_libelle_trop_long_coupe_et_signale(tmp_path, reglages):
    pres = _presentation()
    _graphe(pres, XL_CHART_TYPE.PIE, ["x" * 130, "B"], [("S", (1, 1))], nom="Long")
    el = _elements(_convertir(pres, tmp_path, reglages)[0])["Long"]
    assert el["content"]["slices"][0]["label"] == "x" * 120 and "libellé de la part 1 coupé à 120 caractères" in el["description"]


# -- limites du contrat : comportement explicite --------------------------------------------------

def test_douze_parts_au_plus_au_dela_en_image_avec_motif(tmp_path, reglages):
    pres = _presentation()
    _graphe(pres, XL_CHART_TYPE.PIE, [f"C{i}" for i in range(12)], [("S", tuple(range(1, 13)))], nom="Douze")
    _graphe(pres, XL_CHART_TYPE.PIE, [f"C{i}" for i in range(13)], [("S", tuple(range(1, 14)))], nom="Treize")
    projet, bilan = _convertir(pres, tmp_path, reglages)
    els = _elements(projet)
    assert els["Douze"]["kind"] == "chart" and len(els["Douze"]["content"]["slices"]) == 12
    assert els["Treize"]["kind"] == "image" and bilan["perdus"] == 1
    assert els["Treize"]["description"].startswith("Camembert de 13 parts (au plus 12) : non modifiable")


def test_anneau_a_plusieurs_series_en_image_camembert_premiere_serie(tmp_path, reglages):
    pres = _presentation()
    _graphe(pres, XL_CHART_TYPE.DOUGHNUT, ["A", "B"], [("2025", (1, 2)), ("2026", (3, 4))], nom="Anneaux")
    chart = _graphe(pres, XL_CHART_TYPE.PIE, ["A", "B"], [("2025", (1, 2))], nom="Camembert")
    # python-pptx n'écrit qu'une série de camembert : la seconde est ajoutée dans le XML (valeurs 3 et 4)
    ser = chart.plots[0]._element.find("c:ser", NS)
    seconde = copy.deepcopy(ser)
    for balise in ("c:idx", "c:order"):
        seconde.find(balise, NS).set("val", "1")
    for rang, v in enumerate(seconde.iterfind("c:val/c:numRef/c:numCache/c:pt/c:v", NS)):
        v.text = str(rang + 3)
    ser.addnext(seconde)
    els = _elements(_convertir(pres, tmp_path, reglages)[0])
    assert els["Anneaux"]["kind"] == "image"
    assert els["Anneaux"]["description"].startswith("Anneau à 2 séries (anneaux concentriques) : non modifiable")
    assert els["Camembert"]["kind"] == "chart" and [p["value"] for p in els["Camembert"]["content"]["slices"]] == [1, 2]
    assert "1 série(s) suivante(s) non reprise(s)" in els["Camembert"]["description"]


@pytest.mark.parametrize("balise,motif", [("pie3DChart", "Camembert 3D"), ("ofPieChart", "Secteurs de secteurs")])
def test_types_non_lus_restent_en_image_avec_leur_nom(tmp_path, reglages, balise, motif):
    pres = _presentation()
    _renommer_trace(_graphe(pres, XL_CHART_TYPE.PIE, ["A", "B"], [("S", (1, 2))], nom="Non lu"), balise)
    el = _elements(_convertir(pres, tmp_path, reglages)[0])["Non lu"]
    assert el["kind"] == "image" and el["description"].startswith(f"{motif} : non modifiable")


def test_eclatement_et_etiquettes_non_reprises_signales(tmp_path, reglages):
    pres = _presentation()
    chart = _graphe(pres, XL_CHART_TYPE.PIE_EXPLODED, ["A", "B"], [("S", (1, 2))], nom="Éclaté")
    serie = chart.plots[0].series[0]
    serie.data_labels.show_value, serie.data_labels.show_category_name = True, True   # étiquettes de la série
    serie.points[0].data_label.position = XL_LABEL_POSITION.CENTER   # réglage propre à une part (c:dLbl)
    el = _elements(_convertir(pres, tmp_path, reglages)[0])["Éclaté"]
    assert el["kind"] == "chart" and el["content"]["chartType"] == "pie"
    for motif in ("éclatement des parts non repris", "nom de catégorie non repris dans les étiquettes",
                  "réglages d'étiquettes propres à certaines parts non repris"):
        assert motif in el["description"]


def _etiquettes_par_part(chart, rangs):
    """Comme FUND_C (fichier ACME réel) : réglages de série à zéro, une étiquette par part (valeur, texte saisi « 42% »,
    position manuelle sur la première)."""
    serie = chart.plots[0].series[0]
    for rang in rangs:
        etiquette = serie.points[rang].data_label
        etiquette.has_text_frame = True                      # crée c:dLbl (showVal=1) avec un texte saisi
        etiquette.text_frame.text = f"{rang}%"
        etiquette.font.size = Pt(9)
    premiere = serie._element.find("c:dLbls/c:dLbl", NS)
    disposition = etree.Element(f"{{{C}}}layout")
    etree.SubElement(etree.SubElement(disposition, f"{{{C}}}manualLayout"), f"{{{C}}}x").set("val", "0.1")
    premiere.insert(1, disposition)                          # juste après c:idx, comme PowerPoint


def test_etiquettes_posees_part_par_part_reprises_si_communes(tmp_path, reglages):
    pres = _presentation()
    chart = _graphe(pres, XL_CHART_TYPE.DOUGHNUT, ["> 5 Mds €", "1 à 5 Mds €", "< 1 Md €"],
                    [("S", (0.4245, 0.3608, 0.2147))], format_nombre="0%", nom="Toutes")
    _etiquettes_par_part(chart, range(3))
    partielle = _graphe(pres, XL_CHART_TYPE.DOUGHNUT, ["A", "B", "C"], [("S", (1, 2, 3))], nom="Partielle")
    _etiquettes_par_part(partielle, range(2))                # la 3e part n'a pas d'étiquette : rien de commun
    els = _elements(_convertir(pres, tmp_path, reglages)[0])
    toutes = els["Toutes"]
    assert toutes["style"]["dataLabels"]["show"] is True and toutes["style"]["dataLabels"]["content"] == "value"
    assert toutes["style"]["dataLabels"]["format"] == {"kind": "percent", "decimals": 0, "currency": None}
    assert toutes["style"]["dataLabels"]["fontSizePt"] == 9.0
    for motif in ("étiquettes réglées part par part dans le fichier : réglage commun repris",
                  "texte saisi des étiquettes non repris (valeurs affichées)", "positions manuelles des étiquettes non reprises"):
        assert motif in toutes["description"]
    assert "propres à certaines parts" not in toutes["description"]
    assert els["Partielle"]["style"]["dataLabels"]["show"] is False
    assert "réglages d'étiquettes propres à certaines parts non repris" in els["Partielle"]["description"]


def test_etiquettes_masquees_et_sans_legende(tmp_path, reglages):
    pres = _presentation()
    chart = _graphe(pres, XL_CHART_TYPE.PIE, ["A", "B"], [("S", (1, 2))], nom="Sobre")
    chart.has_legend = False
    el = _elements(_convertir(pres, tmp_path, reglages)[0])["Sobre"]
    assert el["style"]["dataLabels"]["show"] is False and el["style"]["legendPosition"] == "none"
    assert not el["style"]["showLegend"]


def test_plusieurs_graphiques_et_types_existants_inchanges(tmp_path, reglages):
    pres = _presentation()
    diapo = pres.slides.add_slide(pres.slide_layouts[6])
    _graphe(pres, XL_CHART_TYPE.PIE, ["A", "B"], [("S", (1, 2))], nom="Camembert", diapo=diapo)
    _graphe(pres, XL_CHART_TYPE.DOUGHNUT, ["A", "B"], [("S", (3, 4))], nom="Anneau", diapo=diapo)
    _graphe(pres, XL_CHART_TYPE.LINE, ["2024", "2025"], [("Fonds", (1.0, 2.0))], nom="Courbe")
    _graphe(pres, XL_CHART_TYPE.COLUMN_CLUSTERED, ["2024", "2025"], [("Fonds", (0.1, 0.2))], format_nombre="0%", nom="Histogramme")
    els = _elements(_convertir(pres, tmp_path, reglages)[0])
    assert [els[n]["content"]["chartType"] for n in ("Camembert", "Anneau", "Courbe", "Histogramme")] == ["pie", "doughnut", "line", "column"]
    assert els["Courbe"]["content"]["series"][0]["cachedPoints"] == [{"x": "2024", "y": 1.0}, {"x": "2025", "y": 2.0}]
    assert "slices" not in els["Courbe"]["content"] and "pie" not in els["Courbe"]["style"]
    # l'histogramme garde l'ancienne règle : seul le format de l'AXE compte (ici « General ») -> valeurs inchangées
    assert [p["y"] for p in els["Histogramme"]["content"]["series"][0]["cachedPoints"]] == [0.1, 0.2]
    liaisons = [b["bindingId"] for e in els.values() for b in e["bindings"]]
    assert len(liaisons) == len(set(liaisons))   # aucune liaison partagée entre graphiques


# -- de bout en bout : dépôt, enregistrement, duplication -------------------------------------------

def _deposer(client, pres, tmp_path):
    chemin = tmp_path / "depot.pptx"
    pres.save(chemin)
    original = chemin.read_bytes()
    reponse = client.post("/api/depots", files={"fichier": ("Allocation.pptx", original, "application/octet-stream")},
                          data={"auteur": "Bruno"})
    assert reponse.status_code in (200, 201, 202)
    manifeste = client.get(f"/api/depots/{reponse.json()['id']}").json()
    assert manifeste["etat"] == "pret", manifeste
    assert chemin.read_bytes() == original   # le fichier source n'est pas modifié
    return client.get(f"/api/projets/{manifeste['projet_id']}").json(), manifeste


def test_depot_enregistrement_et_rechargement_par_le_serveur(client, tmp_path):
    pres = _presentation()
    _graphe(pres, XL_CHART_TYPE.DOUGHNUT, ["EUR", "USD"], [("S", (0.8, 0.2))], format_nombre="0%", nom="Devises")
    projet, manifeste = _deposer(client, pres, tmp_path)
    assert (manifeste["bilan"]["en_image"], manifeste["bilan"]["perdus"]) == (0, 0)
    el = _elements(projet)["Devises"]
    assert el["kind"] == "chart" and [p["value"] for p in el["content"]["slices"]] == [80.0, 20.0]
    # modification comme dans l'atelier : une valeur, un libellé, une couleur, le trou ; enregistrement réel
    modifie = copy.deepcopy(projet)
    e = _elements(modifie)["Devises"]
    e["content"]["slices"][0]["value"], e["content"]["slices"][1]["label"] = 75.5, "Dollar"
    e["style"]["sliceStyles"]["p2"]["color"], e["style"]["pie"]["holeRatio"] = "#AA0000", 0.4
    reponse = client.put(f"/api/projets/{projet['projectId']}", json={"projet": modifie, "auteur": "Bruno", "base": projet["trame"]["revision"]})
    assert reponse.status_code == 200, reponse.text
    relu = _elements(client.get(f"/api/projets/{projet['projectId']}").json())["Devises"]
    assert relu["content"] == e["content"] and relu["style"] == e["style"] and relu["bindings"] == e["bindings"]
    # valeur négative refusée par le serveur, sans écriture
    e["content"]["slices"][0]["value"] = -1
    refus = client.put(f"/api/projets/{projet['projectId']}", json={"projet": modifie, "auteur": "Bruno", "base": client.get(f"/api/projets/{projet['projectId']}").json()["trame"]["revision"]})
    assert refus.status_code == 422 and "slices[0]" in refus.json()["detail"]
    assert _elements(client.get(f"/api/projets/{projet['projectId']}").json())["Devises"]["content"]["slices"][0]["value"] == 75.5


def test_projet_importe_migration_idempotente(tmp_path, reglages):
    pres = _presentation()
    _graphe(pres, XL_CHART_TYPE.PIE, ["A", "B"], [("S", (1, 2))], nom="Camembert")
    projet, _ = _convertir(pres, tmp_path, reglages)
    migre, rapport = poc2.migrer(projet)
    assert migre == projet and rapport["changes"] == []


def test_duplication_renouvelle_les_liaisons_des_parts(client, tmp_path):
    pres = _presentation()
    _graphe(pres, XL_CHART_TYPE.PIE, ["A", "B", "C"], [("S", (1, 2, 3))], nom="Camembert")
    projet, _ = _deposer(client, pres, tmp_path)
    resume = client.post(f"/api/projets/{projet['projectId']}/dupliquer", json={"auteur": "Bruno"}).json()
    copie = client.get(f"/api/projets/{resume['projectId']}").json()
    a, b = _elements(projet)["Camembert"], _elements(copie)["Camembert"]
    assert [p["value"] for p in b["content"]["slices"]] == [1, 2, 3]
    assert not {x["bindingId"] for x in a["bindings"]} & {x["bindingId"] for x in b["bindings"]}
    assert [p["bindingId"] for p in b["content"]["slices"]] == [x["bindingId"] for x in b["bindings"]]
