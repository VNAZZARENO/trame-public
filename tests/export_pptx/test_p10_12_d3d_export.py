"""P10-12 (D3-D) — export PowerPoint des graduations secondaires de l'axe Y quand l'intervalle personnalisé devient incompatible avec l'échelle :
repli AUTOMATIQUE réellement exporté (c:minorTickMark « out » ; c:minorUnit = principal ÷ 2 si le principal est manuel, sinon marques natives),
repli impossible = aucune marque + diagnostic cohérent ; réglage personnalisé conservé dans le modèle ; mode compatible inchangé."""
import json

from fastapi.testclient import TestClient

from test_p10_11_d3_d5_export import export_complet
from test_p10_12_axe_y_export import y_axe, scaling
from trame import projets
from trame_api import creer_app

PTS = [("2026-01-01", 1.0), ("2026-02-01", 2.0), ("2026-03-01", 1.5), ("2026-04-01", 4.0), ("2026-05-01", 3.0)]


def rapport(r, m):
    p = projets.creer(r, m, "D3D")
    return json.dumps(TestClient(creer_app(r)).post(f"/api/projets/{p['projectId']}/export/rapport", json={"revision": p["trame"]["revision"]}).json(), ensure_ascii=False)


def test_d3d_export_modes_effectifs(tmp_path):
    cas = [  # (axe Y, (majorUnit, minorUnit, minorTickMark), code de diagnostic attendu ou None)
        ({"min": 0, "max": 5, "ticks": {"majorStep": 1, "minorMode": "custom", "minorStep": 0.25}}, (["1.0"], ["0.25"], ["out"]), None),            # valide : personnalisé
        ({"min": 0, "max": 5, "ticks": {"majorStep": 1, "minorMode": "custom", "minorStep": 50}}, (["1.0"], ["0.5"], ["out"]), "intervalle-secondaire-y-repli"),   # repli = 1 ÷ 2
        ({"min": 0, "max": 5, "ticks": {"minorMode": "custom", "minorStep": 50}}, (None, [], ["out"]), "intervalle-secondaire-y-repli"),          # principal auto : intervalle résolu par TRAME (P11-30), marques natives
        ({"min": 0.5, "max": 1.5, "ticks": {"majorStep": 1, "minorMode": "custom", "minorStep": 5}}, (["1.0"], [], ["none"]), "intervalle-secondaire-y-impossible"),  # une seule graduation
        ({"min": 0, "max": 5, "ticks": {"majorStep": 1, "minorMode": "none"}}, (["1.0"], [], ["none"]), None),                                    # aucune
        ({"min": 0, "max": 5, "ticks": {"majorStep": 1, "minorMode": "auto"}}, (["1.0"], ["0.5"], ["out"]), None),                               # automatique inchangé
    ]
    for axe, attendu, code in cas:
        r, m, ch = y_axe(tmp_path, axe, [PTS])
        avant = json.dumps(ch["style"]["axisY"], sort_keys=True)
        _, _, maj, mino, tick = scaling(export_complet(r, m)[0])
        if attendu[0] is None:   # P11-30 : principal automatique = intervalle résolu par TRAME, écrit
            from trame.export_graphiques import echelle
            attendu = ([repr(float(echelle([y for _, y in PTS], False, axe.get("min"), axe.get("max"))[2]))],) + attendu[1:]
        assert (maj, mino, tick) == attendu, (axe, maj, mino, tick)
        rap = rapport(r, m)
        for c in ("intervalle-secondaire-y-repli", "intervalle-secondaire-y-impossible"):
            assert (c in rap) == (c == code), (axe, c)
        assert json.dumps(ch["style"]["axisY"], sort_keys=True) == avant                         # réglage personnalisé conservé (jamais remplacé par auto)


def test_d3d_parite_repli_avec_le_moteur():
    from trame.export_graphiques import mineur_y, pas_mineur_repli, etat_mineur_y   # fonctions ajoutées par le correctif D3-D
    # (bas, haut, pas) → repli : 2 graduations et plus = pas ÷ 2 ; aucune multiple dans la fenêtre = (haut − bas) ÷ 2 ; une seule = impossible
    assert pas_mineur_repli((0.0, 5.0, 1.0)) == 0.5
    assert pas_mineur_repli((0.5, 1.5, 1.0)) is None
    assert abs(pas_mineur_repli((0.2, 0.8, 1.0)) - 0.3) < 1e-12
    ax = {"ticks": {"minorMode": "custom", "minorStep": 2}}
    assert etat_mineur_y(ax, (0.0, 300.0, 100.0)) is None and mineur_y(ax, (0.0, 300.0, 100.0), True) == 2          # compatible : personnalisé
    assert etat_mineur_y(ax, (0.0, 0.5, 0.1)) == "repli" and abs(mineur_y(ax, (0.0, 0.5, 0.1), True) - 0.05) < 1e-12
    assert etat_mineur_y(ax, (0.0, 15.0, 5.0)) is None and mineur_y(ax, (0.0, 15.0, 5.0), False) == 2                # compatible à nouveau : restauré
    assert etat_mineur_y({"ticks": {"minorStep": 50}}, (0.0, 5.0, 1.0)) is None                                         # mode absent : convention historique
