"""P10-07 D3-B — réimport PowerPoint : la police GÉNÉRALE du graphique (c:chartSpace/c:txPr) est conservée dans style.fontFamily, au lieu de la
police du thème ; les composants qui en héritent (légende, titre, description) gardent donc la police réellement affichée par PowerPoint. Une police
de composant explicite reste personnalisée ; aucune police dans le fichier : héritage existant (thème). Contrôles : modèle importé, police EFFECTIVE
résolue (même règle que le rendu : style du composant || style.fontFamily || défaut), puis nouvel export. Fichiers d'entrée synthétiques produits par
l'export TRAME puis ajustés (police du thème, suppression des polices explicites) — ce ne sont pas des éditions PowerPoint."""
import io
import json
import os
import re
import zipfile

import pytest

from test_p10_01_composants_graphiques import par_nom, exporter, graphes_xml, NS
from test_p10_06_d4_reimport import modele, reimporter, reecrire

PARTIES = ("legende", "titre", "description")


def style_partie(st, partie):
    if partie == "legende":
        return st.get("legendStyle") or {}
    if partie == "titre":
        return st.get("titleStyle") or {}
    return (st.get("description") or {}).get("style") or {}


def police_effective(st, partie):
    """Règle du rendu (chart-render.js : styledAttrs / legendCtx ; texte hérité de root.style.fontFamily) : composant || graphique || défaut."""
    return style_partie(st, partie).get("fontFamily") or st.get("fontFamily") or "Calibri"


def theme_police(contenu, police):
    t = next(n for n in zipfile.ZipFile(io.BytesIO(contenu)).namelist() if re.match(r"ppt/theme/theme\d+\.xml$", n))
    return reecrire(contenu, t, lambda d: re.sub(rb'(<a:(?:major|minor)Font><a:latin typeface=")[^"]*"', rb'\g<1>' + police.encode() + b'"', d))


def sans_polices(contenu):
    """Aucune police explicite dans le graphique ni dans ses formes : seul le thème s'applique."""
    z = zipfile.ZipFile(io.BytesIO(contenu))
    for n in [n for n in z.namelist() if re.match(r"ppt/(charts|drawings)/\w+\.xml$", n)]:
        contenu = reecrire(contenu, n, lambda d: re.sub(rb"<a:(latin|ea|cs) typeface=\"[^\"]*\"/>", b"", d))
    return contenu


def produire(tmp_path, graphe_, composant, theme, partie):
    r, m = modele(tmp_path)
    col = par_nom(m)["COL"]
    st = col["style"]
    st.pop("layout", None)
    st.update(showLegend=True, legendPosition="bottom", title="Titre", showTitle=True, fontFamily=graphe_ or "Calibri")
    ts = {"bold": True} | ({"fontFamily": composant} if composant else {})
    if partie == "legende":
        st["legendStyle"] = ts
    elif partie == "titre":
        st["titleStyle"] = ts
    else:
        st["description"] = {"show": True, "text": "Description", "position": "bottom", "style": ts}
    pptx = theme_police(exporter(r, m), theme)
    if graphe_ is None:
        pptx = sans_polices(pptx)
    return r, pptx


CAS = [   # (police graphique, police composant (None = héritée), police thème, police effective attendue)
    ("Arial", "Arial", "Calibri", "Arial"),
    ("Arial", "Calibri", "Arial", "Calibri"),
    ("Calibri", "Arial", "Calibri", "Arial"),
    ("Arial", "Times New Roman", "Calibri", "Times New Roman"),
    ("Arial", None, "Calibri", "Arial"),
    (None, None, "Calibri", "Calibri"),
]


@pytest.mark.parametrize("partie", PARTIES)
@pytest.mark.parametrize("graphe_,composant,theme,attendu", CAS)
def test_d3b_police_effective_apres_import_et_reexport(tmp_path, partie, graphe_, composant, theme, attendu):
    r, pptx = produire(tmp_path, graphe_, composant, theme, partie)
    m = reimporter(r, pptx, tmp_path)
    st = par_nom(m)["COL"]["style"]
    eff = police_effective(st, partie)
    preuve = {"partie": partie, "graphe": graphe_, "composant": composant, "theme": theme, "attendu": attendu,
              "style.fontFamily": st.get("fontFamily"), "style_composant": style_partie(st, partie), "effective": eff}
    try:
        with open(os.path.join(os.environ.get("TRAME_P6_AUDIT_DIR", str(tmp_path)), "d3b_modeles_importes.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps(preuve, ensure_ascii=False) + "\n")
    except OSError:
        pass
    assert eff == attendu, preuve
    if graphe_:
        assert st.get("fontFamily") == graphe_, preuve                                    # police générale conservée (pas celle du thème)
    if composant in (None, graphe_):
        assert "fontFamily" not in style_partie(st, partie), preuve                       # héritée : aucune police ajoutée au composant
    # nouvel export : police générale et police du composant telles qu'importées
    z = zipfile.ZipFile(io.BytesIO(exporter(r, m)))
    g = graphes_xml(z)[1]["COL"]
    assert g.find("c:txPr/a:p/a:pPr/a:defRPr/a:latin", NS).get("typeface") == (graphe_ or theme)
    if partie == "legende":
        assert g.find("c:chart/c:legend/c:txPr/a:p/a:pPr/a:defRPr/a:latin", NS).get("typeface") == attendu
    elif partie == "titre":
        assert g.find("c:chart/c:title//a:r/a:rPr/a:latin", NS).get("typeface") == attendu
