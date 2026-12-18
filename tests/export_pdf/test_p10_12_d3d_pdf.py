"""P10-12 (D3-D) — export PDF (moteur du Workspace) : graduations secondaires EFFECTIVES quand l'intervalle personnalisé est incompatible
(repli automatique tracé = mêmes traits que le mode Automatique), repli impossible = aucun trait ; lecture par le lecteur de tracés vectoriels."""
from test_p10_12_axe_y_pdf import y, FMT, texte


def test_pdf_d3d_repli_automatique_effectif_et_impossible(client, enregistrer, tmp_path):
    from lecture_vecteurs import formes

    def traits(axe, nom):
        pdf = y(client, enregistrer, axe)
        texte(pdf, tmp_path, nom)                                                               # PDF réel joint aux preuves
        return sum(1 for f in formes(pdf) if f["type"] == "polyline" and len(f["pts"]) == 2 and f["stroke"])
    base = {"min": 0, "max": 20, "format": FMT("number", 0)}
    aucune = traits({**base, "ticks": {"majorStep": 5, "minorMode": "none"}}, "D3D_aucune")
    auto = traits({**base, "ticks": {"majorStep": 5, "minorMode": "auto"}}, "D3D_auto")
    perso = traits({**base, "ticks": {"majorStep": 5, "minorMode": "custom", "minorStep": 1}}, "D3D_perso_valide")
    repli = traits({**base, "ticks": {"majorStep": 5, "minorMode": "custom", "minorStep": 500}}, "D3D_repli_automatique")
    assert perso - aucune == 21 and auto - aucune == 4 and repli - aucune == 4, (aucune, auto, perso, repli)   # repli = 2,5 ; 7,5 ; 12,5 ; 17,5
    etroit = {"min": 0.5, "max": 1.5, "format": FMT("number", 1)}
    sans = traits({**etroit, "ticks": {"majorStep": 1, "minorMode": "none"}}, "D3D_etroit_aucune")
    impossible = traits({**etroit, "ticks": {"majorStep": 1, "minorMode": "custom", "minorStep": 5}}, "D3D_repli_impossible")
    assert impossible == sans, (sans, impossible)                                               # aucune graduation secondaire dessinée
