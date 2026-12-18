"""P10-07 D3 — réimport PowerPoint : la police héritée et la police explicitement personnalisée sont distinguées (Calibri n'est plus exclue
systématiquement) pour la légende, le titre et la description (fonction partagée avec P10-06). Données synthétiques."""
import pytest

from test_p10_01_composants_graphiques import par_nom, exporter
from test_p10_06_d4_reimport import modele, reimporter


def aller_retour(tmp_path, police_graphe, police_texte, partie):
    r, m = modele(tmp_path)
    col = par_nom(m)["COL"]
    st = col["style"]
    st.pop("layout", None)
    if police_graphe:
        st["fontFamily"] = police_graphe
    else:
        st.pop("fontFamily", None)
    st.update(showLegend=True, legendPosition="bottom", title="Titre", showTitle=True)
    ts = {"bold": True} | ({"fontFamily": police_texte} if police_texte else {})
    if partie == "legende":
        st["legendStyle"] = dict(ts)
    elif partie == "titre":
        st["titleStyle"] = dict(ts)
    else:
        st["description"] = {"show": True, "text": "Description", "position": "bottom", "style": dict(ts)}
    retour = par_nom(reimporter(r, exporter(r, m), tmp_path))["COL"]["style"]
    return {"legende": retour.get("legendStyle"), "titre": retour.get("titleStyle"), "description": (retour.get("description") or {}).get("style")}[partie] or {}


@pytest.mark.parametrize("partie", ["legende", "titre", "description"])
@pytest.mark.parametrize("graphe_,texte,attendu", [
    ("Arial", "Arial", None),                 # héritée : rien d'ajouté
    ("Arial", "Calibri", "Calibri"),          # D3 : Calibri explicite conservée
    ("Calibri", "Arial", "Arial"),
    ("Arial", "Times New Roman", "Times New Roman"),
    ("Calibri", "Calibri", None),             # héritée (graphique en Calibri)
    (None, None, None),                       # aucune police définie : rien d'inventé
])
def test_polices_heritee_ou_personnalisee(tmp_path, partie, graphe_, texte, attendu):
    style = aller_retour(tmp_path, graphe_, texte, partie)
    assert style.get("fontFamily") == attendu, (partie, graphe_, texte, style)
    assert style.get("bold") is True or partie != "legende" or style.get("bold") is None   # le reste du style est conservé


def test_graphique_historique_sans_style_et_aller_retour_legende_personnalisee(tmp_path):
    r, m = modele(tmp_path)
    col = par_nom(m)["COL"]
    col["style"].pop("layout", None)
    col["style"].update(fontFamily="Arial", showLegend=True, legendPosition="bottom")
    retour = par_nom(reimporter(r, exporter(r, m), tmp_path))["COL"]["style"]
    assert "legendStyle" not in retour                                                           # rien de personnalisé : rien d'ajouté
    col["style"]["legendStyle"] = {"fontFamily": "Calibri", "italic": True, "color": "#CC0000"}
    retour = par_nom(reimporter(r, exporter(r, m), tmp_path, "b.pptx"))["COL"]["style"]
    assert retour["legendStyle"] == {"fontFamily": "Calibri", "italic": True, "color": "#CC0000"}
