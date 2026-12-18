"""P12-33, mode NORMAL (sans Cadre fixe) : décision du 14/12/2026. Une actualisation Excel qui ne change que des valeurs
(mêmes lignes, mêmes colonnes) garde le cadre choisi dans Trame ; avant, il revenait à la taille naturelle (73,7 → 108,5 pt).
Conservé : le cadre suit toujours la structure (lignes ou colonnes ajoutées, retirées) et grandit pour un texte plus haut."""
import pytest

from p12_33_outils import GEO, actualiser, champ, classeur, ecran, lire, valeurs
from test_p10_d3_d4_d5_excel_workspace import env, importer, navigateur, page  # noqa: F401

LONG = "Commentaire de gestion volontairement long pour imposer plusieurs retours à la ligne dans la cellule"


@pytest.mark.parametrize("nom,valeur", [("Hauteur", 2.6), ("Hauteur", 9), ("Largeur", 8)])
def test_valeurs_seules_cadre_garde(page, env, nom, valeur):  # noqa: F811
    f = env["racine"] / f"normal_{nom}_{valeur}.xlsx"
    classeur(f, 5, 5)
    pid, eid = importer(page, env, f.name, "Normal")
    champ(page, eid, nom, valeur)
    avant, vu = lire(page, pid, eid), ecran(page, eid)
    for i in range(1, 4):
        classeur(f, 5, 5, delta=i + .5)
        actualiser(page)
        apres = lire(page, pid, eid)
        assert {k: apres["layout"][k] for k in GEO} == {k: avant["layout"][k] for k in GEO}
        assert valeurs(apres)[1][1] == pytest.approx(11 + i + .5)   # les nouvelles données sont bien là
        assert apres["style"] == avant["style"]
    assert ecran(page, eid) == pytest.approx(vu, abs=0.6)


def test_structure_et_texte_long_font_toujours_grandir(page, env):  # noqa: F811
    f = env["racine"] / "normal_structure.xlsx"
    classeur(f, 5, 5)
    pid, eid = importer(page, env, f.name, "Normal")
    h = [lire(page, pid, eid)["layout"]]
    for etape in (dict(nl=10, nc=5), dict(nl=3, nc=5), dict(nl=3, nc=5, textes={"C3": LONG}), dict(nl=3, nc=8, textes={"C3": LONG})):
        classeur(f, **etape)
        actualiser(page)
        h.append(lire(page, pid, eid)["layout"])
    assert h[1]["height"] > h[0]["height"] > h[2]["height"]
    assert h[3]["height"] > h[2]["height"] + .05 and h[3]["width"] == h[2]["width"]
    assert h[4]["width"] > h[3]["width"]
    vu = ecran(page, eid)
    assert vu["police"] == pytest.approx(11, abs=.2) and vu["th"] <= vu["h"] + 1
