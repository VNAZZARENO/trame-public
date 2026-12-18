"""P10-11 (D8, D10, D11) — export : empilement ambigu, échelle numérique valide avec bornes unilatérales, graduations secondaires
automatiques. Oracle indépendant : XML du graphique + classeur, avertissements du plan d'export (moteur réel `preparer`)."""
import math

import pytest

from test_p10_11_d3_d5_export import graphe, cache, export_complet, classeur
from test_p10_11_import_echelle import importer  # noqa: F401
from trame import export_graphiques as G, export_service, projets

DOUBLONS_A = [("2026-01-01", 1.0), ("2026-01-01", 9.0), ("2026-01-31", 3.0)]
B = [("2026-01-01", 4.0), ("2026-01-31", 5.0)]


def avertissements(r, m):
    p = projets.creer(r, m, "plan")
    plan, _, _ = export_service.preparer(r, projets.lire(r, p["projectId"]))
    return [a["code"] for a in plan.avertissements]


def empile(tmp, series, genre="column", mode="stacked", nom="emp"):
    r, m, ch = graphe(tmp, series, {"timeScale": "time"}, genre, nom=nom)
    ch["style"]["stacking"] = mode
    return r, m, ch


def test_d8_empilement_ambigu_bloque_l_export_donnees_intactes(tmp_path):
    for genre, mode in (("column", "stacked"), ("area", "stacked"), ("column", "percent")):
        r, m, ch = empile(tmp_path, [DOUBLONS_A, B], genre, mode, nom=f"amb{genre}{mode}")
        avant = [dict(p) for s in ch["content"]["series"] for p in s["cachedPoints"]]
        assert "empilement-ambigu" in avertissements(r, m)
        p = projets.creer(r, m, "blocage")
        plan, octets, _ = export_service.preparer(r, projets.lire(r, p["projectId"]))
        assert plan.bloquant and octets is None                                       # aucun fichier produit
        assert [dict(q) for s in ch["content"]["series"] for q in s["cachedPoints"]] == avant and len(avant) == 5   # modèle intact


def test_d8_meme_nombre_de_doublons_sans_association_demontree_reste_ambigu(tmp_path):
    a = [("2026-01-01", 1.0), ("2026-01-01", 2.0)]
    b = [("2026-01-01", 3.0), ("2026-01-01", 4.0)]
    r, m, _ = empile(tmp_path, [a, b], nom="memenb")
    assert "empilement-ambigu" in avertissements(r, m)


def test_d8_empilements_ordinaires_et_non_empiles_inchanges(tmp_path):
    ordinaire = [[("2026-01-01", 1.0), ("2026-01-31", 3.0)], [("2026-01-01", 4.0), ("2026-01-31", -5.0)], [("2026-01-01", None), ("2026-01-31", 2.0)]]
    r, m, _ = empile(tmp_path, ordinaire, nom="ord")                                  # valeurs négatives et manquantes, sans doublon
    assert "empilement-ambigu" not in avertissements(r, m)
    xml, _ = export_complet(r, m)
    assert len(xml.xpath(".//c:ser")) == 3 and xml.xpath(".//c:grouping/@val") == ["stacked"]
    r, m, _ = graphe(tmp_path, [DOUBLONS_A, B], {"timeScale": "time"}, "column", nom="nonemp")   # doublons sans empilement : D3 inchangé
    assert "empilement-ambigu" not in avertissements(r, m)
    xml, blob = export_complet(r, m)
    assert len(xml.xpath(".//c:ser")) == 2 and sum(1 for l in classeur(blob)[1:] if l[1] is not None) == 3


@pytest.mark.parametrize("mini,maxi,donnees", [(20, None, [1, 5, 10]), (None, 0, [1, 5, 10]), (4, 6, [1, 5, 10]), (None, -5, [1, 5, 10]),
                                               (7, 7, [1, 5, 10]), (10, 4, [1, 5, 10]), (None, None, [3, 3, 3]), (None, None, [0]),
                                               (-9, None, [-3, -2]), (None, 1e-9, [1e-12, 2e-12]), (5, None, [5])])
def test_d10_echelle_python_toujours_valide(mini, maxi, donnees):
    bas, haut, pas = G.echelle(donnees, False, mini, maxi)                           # ne lève jamais (math domain error)
    assert all(math.isfinite(v) for v in (bas, haut, pas)) and haut > bas and pas > 0
    if mini is not None:
        assert bas == mini                                                           # borne manuelle jamais modifiée
    if maxi is not None and not (mini is not None and mini >= maxi):
        assert haut == maxi


def test_d10_export_nuage_borne_unilaterale_et_incompatible(tmp_path):
    pts = [(1, 2.0), (5, 3.0), (10, 4.0)]
    for axe, attendu in (({"min": 20}, ("20.0", None)), ({"max": 0}, (None, "0.0"))):
        r, m, _ = graphe(tmp_path, [pts], axe, "scatter", nom="uni", kind="number")
        xml, _ = export_complet(r, m)
        ax = xml.xpath(".//c:valAx")[0]
        lo, hi = float(ax.xpath("c:scaling/c:min/@val")[0]), float(ax.xpath("c:scaling/c:max/@val")[0])
        assert hi > lo and (attendu[0] is None or ax.xpath("c:scaling/c:min/@val") == [attendu[0]]) and (attendu[1] is None or ax.xpath("c:scaling/c:max/@val") == [attendu[1]])
    r, m, _ = graphe(tmp_path, [pts], {"min": 10, "max": 4}, "scatter", nom="inc", kind="number")
    with pytest.raises(projets.ProjetInvalide, match="min doit être inférieur à max"):   # deux bornes manuelles incompatibles : validation explicite du contrat
        projets.creer(r, m, "inc")


def test_d11_secondaire_automatique_moitie_du_principal_et_ancien_inchange(tmp_path):
    pts = [(7, 1.0), (13, 3.0)]
    r, m, _ = graphe(tmp_path, [pts], {"min": 7, "max": 13, "ticks": {"majorStep": 2}}, "scatter", nom="auto", kind="number")
    ax = export_complet(r, m)[0].xpath(".//c:valAx")[0]
    assert ax.xpath("c:majorUnit/@val") == ["2.0"] and ax.xpath("c:minorUnit/@val") == ["1.0"]       # automatique (ticks présent, secondaire absent) = principal / 2
    r, m, _ = graphe(tmp_path, [pts], {"min": 7, "max": 13}, "scatter", nom="absent", kind="number")
    assert not export_complet(r, m)[0].xpath(".//c:valAx/c:minorUnit")                 # aucun objet ticks : comportement historique
