"""P10-18 correctifs D14 / D15 : transitions de type Excel (date / texte / nombre / vide), changement de type détecté à valeur
affichée identique, aperçu cohérent, formats résiduels. Classeurs SYNTHÉTIQUES, VRAI lecteur Excel, modèle JavaScript réel
sans navigateur ; empreintes des classeurs avant / après."""
import hashlib
import json

from config import Settings
from trame import excel_source as E
from test_p10_d13_dates_mixtes_excel import ecrire
from test_p9_12_excel_modele import NODE, RACINE, _lancer, pytestmark  # noqa: F401

D = [("A", ("d", "2026-01-31")), ("B", ("d", "2026-02-01")), ("C", ("d", "2026-03-01"))]
CLASSEURS = {
    "DATES": D,
    "TXT": [D[0], ("B", ("s", "01/02/2026")), D[2]],                                   # même affichage, type texte
    "CODES": [("A", ("s", "31/01/2026")), ("B", ("s", "01/02/2026")), ("C", ("s", "01/03/2026"))],
    "NOMBRE": [D[0], ("B", ("n", 45000)), D[2]],
    "VIDE": [D[0], ("B", None), D[2]],
    "NOMBRES": [("A", ("n", 3)), ("B", ("n", 1)), ("C", ("n", 2))],
}


def test_types_excel_d14_d15(tmp_path):
    reglages = Settings(data_dir=tmp_path / "data")
    reglages.excel_racines = {"recette": str(tmp_path)}
    for nom, lignes in CLASSEURS.items():
        ecrire(tmp_path / f"{nom}.xlsx", lignes)
    empreintes = lambda: {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(tmp_path.glob("*.xlsx"))}  # noqa: E731
    avant = empreintes()
    sortie = {}
    for nom in CLASSEURS:
        res = E.lire(reglages, {"chemin": f"recette\\{nom}.xlsx"}, [{"type": "table", "name": "T_M", "sheet": "M"}])
        assert res["resultats"][0]["ok"], res
        sortie[nom] = {"source": res["source"], "sha": res["empreinte"]["sha256"], "obj": res["resultats"][0]["objet"]}
    assert [r["cells"][1]["k"] for r in sortie["TXT"]["obj"]["rows"]] == ["d", "s", "d"]
    chemin = tmp_path / "fixtures.json"
    chemin.write_text(json.dumps(sortie, ensure_ascii=False), encoding="utf-8")
    code, texte = _lancer(RACINE / "tests" / "p10_d14_d15_types_excel.js", RACINE, chemin)
    print(texte)
    assert code == 0 and "TOUT OK" in texte, texte
    assert empreintes() == avant
