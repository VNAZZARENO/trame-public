"""P10-06 D5 (parité JS/Python de la mesure et de la mise en lignes) et D6 (style du titre repris à l'import). Données synthétiques."""
import json
import subprocess

from trame import conversion
from trame import export_graphiques as EG
from test_p10_01_composants_graphiques import NODE, RACINE, reglages, source, par_nom, exporter
from test_p10_06_d4_reimport import modele, reimporter

CAS = [("Wiii Mmé l", 18, "Arial", True, False), ("Éléphant à Zürich œuvre", 12, None, False, True), ("abc def ghi", 20, "Courier New", False, False),
       ("日本語 texte", 10, None, False, False), ("WWWW Verdana", 14, "Verdana", True, False), ("", 12, None, False, False)]
TEXTES = [("Un texte avec WWWWWWWWWWWWWWWWWW et de très longs mots accentués éééé", 14, 90, 4, (None, False, False)),
          ("Ligne un\nLigne deux plus longue que la première\nLigne trois", 11, 120, 6, ("Times New Roman", True, True)),
          ("iiiiiiii llllllll MMMMMMMM", 9, 60, 2, (None, False, False)), ("WWWWWWWWWWWWWWWWWWWWWWWWWWWWWW", 18, 100, 1, (None, False, False)),
          ("Texte", 150, 80, 1, (None, False, False)), ("a b", 30, 5, 3, (None, False, False))]


def test_d5_parite_js_python_mesure_et_lignes(tmp_path):
    f = tmp_path / "cas.json"
    f.write_text(json.dumps({"largeurs": CAS, "lignes": TEXTES}), encoding="utf-8")
    js = tmp_path / "parite.js"
    js.write_text("global.window = global; global.DeckMaker = {};\n"
                  f"require({json.dumps(str(RACINE / 'static/js/atelier/contrats.js'))}); require({json.dumps(str(RACINE / 'static/js/atelier/chart-render.js'))});\n"
                  "const R = DeckMaker.workspace.charts, c = JSON.parse(require('fs').readFileSync(process.argv[2], 'utf8'));\n"
                  "console.log(JSON.stringify({ largeurs: c.largeurs.map(a => R.modelWidth(a[0], a[1], { family: a[2], bold: a[3], italic: a[4] })),\n"
                  " lignes: c.lignes.map(a => R.wrapLines(a[0], a[1], a[2], a[3], { family: a[4][0], bold: a[4][1], italic: a[4][2] })) }));\n", encoding="utf-8")
    sortie = json.loads(subprocess.run([str(NODE), str(js), str(f)], capture_output=True, text=True, check=True, encoding="utf-8").stdout)
    for (t, taille, fam, gras, ital), w in zip(CAS, sortie["largeurs"]):
        assert abs(EG.largeur_texte(t, taille, fam, gras, ital) - w) < 1e-6, t
    for (t, taille, larg, n, look), lignes in zip(TEXTES, sortie["lignes"]):
        assert EG.coupe_lignes(t, taille, larg, n, look) == lignes, (t, lignes)
        for ligne in lignes:   # jamais plus large que la largeur demandée (sauf ligne vide)
            assert EG.largeur_texte(ligne, taille, *look) <= larg + 1e-6 or not ligne


def test_d5_blocs_dans_le_graphique_et_ligne_trop_haute_omise():
    st = {"fontSizePt": 11, "title": "W" * 30, "showTitle": True, "titleStyle": {"fontSizePt": 40},
          "description": {"show": True, "text": "Description " * 10, "position": "bottom", "style": {"fontSizePt": 35}}}
    box = {"top": 5.5, "bottom": 194.5, "left": 5.5, "right": 234.5}
    tx = EG.reserver_textes(st, 240, 200, box, 11)
    for k, v in tx.items():
        x, y, w, h = v["rect"]
        assert x >= 0 and y >= 0 and x + w <= 240 + 1e-6 and y + h <= 200 + 1e-6, (k, v["rect"])
    st["description"]["style"] = {"fontSizePt": 160}
    assert "description" not in EG.reserver_textes(st, 240, 200, {"top": 5.5, "bottom": 194.5, "left": 5.5, "right": 234.5}, 11)   # une ligne > graphique : omise


STYLE = {"fontFamily": "Arial", "fontSizePt": 18, "bold": False, "italic": True, "underline": True, "color": "#1D4274", "highlightColor": "#FFFF00", "align": "center"}


def test_d6_style_du_titre_aller_retour_et_titres_historiques(tmp_path):
    r, m = modele(tmp_path)
    els = par_nom(m)
    els["COL"]["style"].update(title="Titre perso", showTitle=True, titleStyle=dict(STYLE))
    els["LIG"]["style"].update(title="Titre historique", showTitle=True)
    els["CAM"]["style"].update(title="Perso partiel", showTitle=True, titleStyle={"color": "#C00000"}, description={"show": True, "text": "Desc"})
    els["CAM"]["description"] = "Accessibilité"
    retour = par_nom(reimporter(r, exporter(r, m), tmp_path))
    ts = retour["COL"]["style"]["titleStyle"]
    assert ts == {k: v for k, v in STYLE.items() if k != "fontFamily" or v != "Calibri"}, ts          # tout est récupéré, unités en points
    assert retour["COL"]["style"]["title"] == "Titre perso"
    assert "titleStyle" not in retour["LIG"]["style"]                                                  # titre historique : aucun style inventé
    assert retour["CAM"]["style"]["titleStyle"] == {"color": "#C00000"}
    assert retour["CAM"]["style"]["description"]["text"] == "Desc"                                     # description intacte
