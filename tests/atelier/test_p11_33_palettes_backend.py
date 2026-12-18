"""P11-33 : palettes de couleurs personnalisées (persistance serveur, validation, révision, concurrence, rétrocompatibilité, aucune écriture dans les projets)."""
from __future__ import annotations

import copy
import json
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from config import Settings
from trame import projets, themes
from trame_api import creer_app


def _s(tmp_path):
    s = Settings(data_dir=tmp_path / "data")
    s.data_dir.mkdir(parents=True, exist_ok=True)
    return s


def _pal(i, name, colors):
    return {"id": i, "name": name, "colors": colors}


def test_enregistrement_normalise_dedoublonne_et_persiste(tmp_path):
    s = _s(tmp_path)
    themes.ajouter_pipette(s, "#112233")
    rev = themes.lire(s)["revision"]
    cat = themes.enregistrer_palettes_couleurs(s, rev, ["112233", "#112233", "#aabbcc"], [_pal("p1", "  Marque  ", ["#00843c", "00843C", " #ff0000 "])])
    assert cat["pipette"] == ["#112233", "#AABBCC"]
    assert cat["customPalettes"] == [_pal("p1", "Marque", ["#00843C", "#FF0000"])]
    assert cat["revision"] == rev + 1
    assert themes.lire(s) == cat                       # relu à froid depuis themes.json
    # enregistrement identique : aucune révision supplémentaire
    again = themes.enregistrer_palettes_couleurs(s, cat["revision"], cat["pipette"], cat["customPalettes"])
    assert again["revision"] == cat["revision"]


@pytest.mark.parametrize("custom,motif", [
    ([_pal("p1", "", ["#112233"])], "nom"),
    ([_pal("p1", "   ", ["#112233"])], "nom"),
    ([_pal("p1", "x" * 51, [])], "nom"),
    ([_pal("p1", "Pipette", [])], "nom"),
    ([_pal("p1", "pipette", [])], "nom"),
    ([_pal("p1", "Couleurs rapides", [])], "nom"),
    ([_pal("p1", "A", []), _pal("p2", "a", [])], "nom"),            # doublon insensible à la casse
    ([_pal("p1", "A", []), _pal("p1", "B", [])], "identifiant"),
    ([_pal("P 1", "A", [])], "identifiant"),
    ([_pal("p1", "A", ["rouge"])], "couleur"),
    ([_pal("p1", "A", ["#12345"])], "couleur"),
    ([_pal("p1", "A", [1])], "couleur"),
    ([_pal("p1", "A", ["#%06X" % i for i in range(101)])], "100"),
    ([{"id": "p1", "name": "A"}], "colors"),
    ([{"id": "p1", "name": "A", "colors": [], "extra": 1}], "colors"),
    (["texte"], "colors"),
    ([_pal("p%d" % i, "N%d" % i, []) for i in range(31)], "30"),
    ("pas une liste", "liste"),
])
def test_entrees_invalides_refusees_sans_ecriture(tmp_path, custom, motif):
    s = _s(tmp_path)
    avant = themes.lire(s)
    with pytest.raises(projets.ProjetInvalide):
        themes.enregistrer_palettes_couleurs(s, avant["revision"], [], custom)
    assert themes.lire(s) == avant
    assert not (s.data_dir / "themes.json").exists() or json.loads((s.data_dir / "themes.json").read_text("utf-8")) == avant


def test_revision_obsolete_refusee_aucun_ecrasement(tmp_path):
    s = _s(tmp_path)
    base = themes.lire(s)["revision"]
    a = themes.enregistrer_palettes_couleurs(s, base, [], [_pal("p1", "A", ["#111111"])])     # navigateur 1
    with pytest.raises(projets.Conflit):                                                      # navigateur 2 (même base) : refusé
        themes.enregistrer_palettes_couleurs(s, base, [], [_pal("p2", "B", ["#222222"])])
    assert themes.lire(s) == a
    # un prélèvement Pipette entre l'ouverture et l'enregistrement invalide aussi la base
    themes.ajouter_pipette(s, "#333333")
    with pytest.raises(projets.Conflit):
        themes.enregistrer_palettes_couleurs(s, a["revision"], [], a["customPalettes"])
    assert themes.lire(s)["pipette"] == ["#333333"]
    for mauvais in (None, "1", 1.0, True, -1):
        with pytest.raises(projets.ProjetInvalide):
            themes.enregistrer_palettes_couleurs(s, mauvais, [], [])


def test_ecritures_concurrentes_une_seule_gagne_sans_perte(tmp_path):
    s = _s(tmp_path)
    base = themes.lire(s)["revision"]

    def essai(i):
        try:
            themes.enregistrer_palettes_couleurs(s, base, [], [_pal("p%d" % i, "Palette %d" % i, ["#%06X" % (i + 1)])])
            return "ok"
        except projets.Conflit:
            return "conflit"

    with ThreadPoolExecutor(8) as ex:
        res = list(ex.map(essai, range(8)))
    assert res.count("ok") == 1 and res.count("conflit") == 7
    cat = themes.lire(s)
    assert len(cat["customPalettes"]) == 1 and cat["revision"] == base + 1


def test_prelevements_pipette_concurrents_avec_palettes_personnalisees(tmp_path):
    s = _s(tmp_path)
    cat = themes.enregistrer_palettes_couleurs(s, 0, [], [_pal("p1", "Marque", ["#00843C"])])
    couleurs = ["#%06X" % (0x100000 + i) for i in range(12)]
    with ThreadPoolExecutor(6) as ex:
        list(ex.map(lambda c: themes.ajouter_pipette(s, c), couleurs))
    final = themes.lire(s)
    assert sorted(final["pipette"]) == sorted(couleurs)
    assert final["customPalettes"] == cat["customPalettes"]      # les prélèvements ne touchent jamais les palettes personnalisées


def test_put_themes_sans_champ_ne_perd_ni_pipette_ni_palettes(tmp_path):
    s = _s(tmp_path)
    themes.ajouter_pipette(s, "#445566")
    cat = themes.enregistrer_palettes_couleurs(s, themes.lire(s)["revision"], ["#445566"], [_pal("p1", "Marque", ["#00843C"])])
    ancien_client = {k: v for k, v in copy.deepcopy(cat).items() if k not in ("pipette", "customPalettes")}
    ancien_client["activePalette"] = "contraste"
    res = themes.enregistrer(s, ancien_client, cat["revision"])
    assert res["activePalette"] == "contraste"
    assert res["pipette"] == ["#445566"] and res["customPalettes"] == cat["customPalettes"]


def test_retrocompatibilite_themes_json_existant(tmp_path):
    s = _s(tmp_path)
    ancien = {k: v for k, v in themes._DEFAULT.items()}   # catalogue d'avant P11-32 : ni pipette ni customPalettes
    (s.data_dir / "themes.json").write_text(json.dumps(ancien), "utf-8")
    lu = themes.lire(s)
    assert "customPalettes" not in lu and "pipette" not in lu
    vide = themes.enregistrer_palettes_couleurs(s, 0, [], [])          # rien à changer : aucune écriture, aucune révision
    assert vide["revision"] == 0 and "customPalettes" not in vide
    cat = themes.enregistrer_palettes_couleurs(s, 0, [], [_pal("p1", "A", [])])
    assert cat["customPalettes"] == [_pal("p1", "A", [])] and cat["revision"] == 1
    # catalogue invalide : champ inconnu toujours refusé
    with pytest.raises(projets.ProjetInvalide):
        themes.validate({**ancien, "inconnu": 1})


def test_aucune_ecriture_dans_les_projets(tmp_path):
    s = _s(tmp_path)
    p = projets.creer(s, projets.vierge("Synthèse P11-33"), "test")
    dossier = s.data_dir / "projets" / p["projectId"]
    avant = {f.relative_to(dossier).as_posix(): f.read_bytes() for f in dossier.rglob("*") if f.is_file()}
    cat = themes.enregistrer_palettes_couleurs(s, 0, [], [_pal("p1", "A", ["#111111"])])
    themes.ajouter_pipette(s, "#222222")
    cat = themes.enregistrer_palettes_couleurs(s, themes.lire(s)["revision"], ["#222222"], [_pal("p1", "Renommée", ["#111111", "#333333"])])
    themes.enregistrer_palettes_couleurs(s, cat["revision"], ["#222222"], [])    # suppression de la palette
    apres = {f.relative_to(dossier).as_posix(): f.read_bytes() for f in dossier.rglob("*") if f.is_file()}
    assert apres == avant


def test_endpoint_http(tmp_path):
    s = _s(tmp_path)
    c = TestClient(creer_app(s))
    cat = c.get("/api/themes").json()
    r = c.put("/api/themes/palettes-couleurs", json={"base": cat["revision"], "pipette": [], "customPalettes": [_pal("p1", "Marque", ["#00843c"])]})
    assert r.status_code == 200 and r.json()["customPalettes"][0]["colors"] == ["#00843C"]
    # base obsolète : 409 et rien d'écrit
    r2 = c.put("/api/themes/palettes-couleurs", json={"base": cat["revision"], "pipette": [], "customPalettes": []})
    assert r2.status_code == 409
    assert c.get("/api/themes").json()["customPalettes"][0]["name"] == "Marque"
    # entrée invalide : 4xx, rien d'écrit
    rev = c.get("/api/themes").json()["revision"]
    r3 = c.put("/api/themes/palettes-couleurs", json={"base": rev, "pipette": [], "customPalettes": [_pal("p1", "Pipette", [])]})
    assert 400 <= r3.status_code < 500 and r3.status_code != 409
    assert c.get("/api/themes").json()["revision"] == rev
    # le catalogue complet, relu puis renvoyé tel quel par l'ancien chemin, reste valide
    cat2 = c.get("/api/themes").json()
    assert c.put("/api/themes", json={"catalog": cat2, "base": cat2["revision"]}).status_code == 200
