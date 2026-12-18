"""T05.24 — rognage non destructif des images côté serveur : clé facultative style.crop.

`style.crop` = { left, top, right, bottom } : fractions de la largeur (left, right) et de la hauteur (top, bottom) de
l'image source, mesurées depuis chaque bord (a:srcRect de PowerPoint / 100 000) ; nombres finis de 0 à 1, les 4 clés
obligatoires et aucune autre, left + right ≤ 0,99 et top + bottom ≤ 0,99. Absent ou null : image entière.
Mêmes refus que contrats.js (parité : tests/contrat_poc2/test_images_rognage_contrat.py, mêmes valeurs).
Enregistrement réel par l'API (TestClient, dossier temporaire) : rien n'est écrit dans le vrai data/.
"""
import base64
import copy
import hashlib
import json
import math
from pathlib import Path

import pytest

from test_trame import PNG, client, reglages  # noqa: F401 — serveur Trame de test sur un dossier temporaire
from trame import poc2, projets

FIXTURES = Path(__file__).parent / "contrat_poc2" / "fixtures"
POC2 = json.loads((FIXTURES / "poc2_complet.json").read_text(encoding="utf-8"))
POC1 = json.loads((FIXTURES / "poc1_complet.json").read_text(encoding="utf-8"))
IMAGE = "el-p2-img-fichier"


def rognage(left=0, top=0, right=0, bottom=0):
    return {"left": left, "top": top, "right": right, "bottom": bottom}


# mêmes listes que le test navigateur (parité)
ROGNAGES_VALIDES = [None, rognage(), rognage(left=0.1), rognage(top=0.25), rognage(right=0.5), rognage(bottom=0.75),
                    rognage(0.1, 0.2, 0.3, 0.4), rognage(left=0.99), rognage(top=0.49, bottom=0.5),
                    rognage(0.5, 0.5, 0.49, 0.49), {"left": 0, "top": 0, "right": 0, "bottom": 1e-9}]
ROGNAGES_INVALIDES = [
    rognage(left=-0.01), rognage(top=1.01), rognage(left=1), rognage(left=0.5, right=0.5), rognage(top=0.6, bottom=0.4),
    rognage(right=0.995), {"left": 0, "top": 0, "right": 0}, {"left": 0.1, "top": 0, "right": 0, "bottom": 0, "x": 1},
    {"left": "0.1", "top": 0, "right": 0, "bottom": 0}, {"left": True, "top": 0, "right": 0, "bottom": 0},
    {"left": None, "top": 0, "right": 0, "bottom": 0}, {"l": 0.1, "t": 0, "r": 0, "b": 0}, [0.1, 0, 0, 0], "0.1",
    0.1, True, {},
]


def image(projet, eid=IMAGE):
    return next(e for d in projet["slides"] for e in d["elements"] if e["elementId"] == eid)


def avec_rognage(valeur, eid=IMAGE):
    projet = copy.deepcopy(POC2)
    image(projet, eid)["style"]["crop"] = valeur
    return projet


@pytest.mark.parametrize("valeur", ROGNAGES_VALIDES)
def test_rognage_valide_accepte(valeur):
    assert projets.erreurs(avec_rognage(valeur)) == []


@pytest.mark.parametrize("valeur", ROGNAGES_INVALIDES)
def test_rognage_invalide_refuse_avec_un_message_situe(valeur):
    erreurs = projets.erreurs(avec_rognage(valeur))
    assert erreurs and all(IMAGE in e and "style.crop" in e for e in erreurs), erreurs


@pytest.mark.parametrize("valeur", [math.nan, math.inf, -math.inf])
def test_rognage_non_fini_refuse(valeur):
    assert any("non fini" in e for e in projets.erreurs(avec_rognage(rognage(left=valeur))))


def test_rognage_sur_image_sans_fichier_et_image_integree():
    for eid in ("el-p2-img-vide", "el-p2-img-donnees"):
        assert projets.erreurs(avec_rognage(rognage(0.1, 0.1, 0.1, 0.1), eid)) == []
        assert projets.erreurs(avec_rognage(rognage(left=2), eid))


def test_cle_reservee_aux_images_sans_effet_ailleurs():
    """Les autres types ne sont pas concernés : leurs règles restent inchangées (aucun refus ajouté)."""
    projet = copy.deepcopy(POC2)
    for d in projet["slides"]:
        for e in d["elements"]:
            if e["kind"] == "shape":
                e["style"]["crop"] = "n'importe quoi"
    assert projets.erreurs(projet) == projets.erreurs(POC2) == []


def test_anciens_projets_sans_rognage_valides_et_migration_sans_ajout():
    assert projets.erreurs(POC2) == []
    migre, _ = poc2.migrer(POC1)
    assert projets.erreurs(migre) == []
    assert all("crop" not in (e.get("style") or {}) for d in migre["slides"] for e in d["elements"])


def test_erreur_d_image_et_de_rognage_signalees_ensemble():
    projet = avec_rognage(rognage(left=0.7, right=0.7))
    image(projet)["content"]["src"] = "https://exemple.org/x.png"
    erreurs = projets.erreurs(projet)
    assert any("content.src" in e for e in erreurs) and any("style.crop" in e for e in erreurs)


# -- enregistrement réel (API) ------------------------------------------------------------------------------------

def _nouveau(client, nom="Rognage"):  # noqa: F811
    cree = client.post("/api/projets", json={"nom": nom, "auteur": "Test"}).json()
    return client.get(f"/api/projets/{cree['projectId']}").json()


def _element(eid, src, crop, layout=None, fit="fill"):
    style = {"objectFit": fit}
    if crop is not None:
        style["crop"] = crop
    return {"elementId": eid, "kind": "image", "name": "Photo", "description": None,
            "layout": layout or {"x": 0.1, "y": 0.2, "width": 0.3, "height": 0.25, "rotation": 15}, "locked": False,
            "detection": {"detected": False, "origin": "user-inserted"}, "bindings": [],
            "content": {"src": src, "alt": "Photo", "fileName": "photo.png"}, "style": style}


def _enregistrer(client, projet):  # noqa: F811
    return client.put(f"/api/projets/{projet['projectId']}", json={"projet": projet, "auteur": "Test", "base": projet["trame"]["revision"]})


def test_rognage_enregistre_relu_et_image_source_intacte(client, reglages):  # noqa: F811
    projet = _nouveau(client)
    donnees = "data:image/png;base64," + base64.b64encode(PNG).decode()
    crop = rognage(0.125, 0.05, 0.2, 0.333333)
    projet["slides"][0]["elements"] += [_element("el-rogne", donnees, crop), _element("el-entier", donnees, None, fit="contain")]
    reponse = _enregistrer(client, projet)
    assert reponse.status_code == 200, reponse.text
    relu = client.get(f"/api/projets/{projet['projectId']}").json()
    rogne, entier = image(relu, "el-rogne"), image(relu, "el-entier")
    assert rogne["style"] == {"objectFit": "fill", "crop": crop}                   # valeurs exactes, aucune reprise
    assert entier["style"] == {"objectFit": "contain"}                             # aucune clé ajoutée
    assert rogne["layout"] == {"x": 0.1, "y": 0.2, "width": 0.3, "height": 0.25, "rotation": 15}
    # non destructif : un seul fichier, octets identiques à la source, pour l'image rognée comme pour l'autre
    assert rogne["content"]["src"] == entier["content"]["src"]
    nom = rogne["content"]["src"].split("/")[-1]
    assert (reglages.images / nom).read_bytes() == PNG
    assert client.get("/" + rogne["content"]["src"]).content == PNG


def test_rognage_invalide_refuse_par_l_api_422_sans_rien_ecrire(client):  # noqa: F811
    projet = _nouveau(client)
    projet["slides"][0]["elements"].append(_element("el-1", None, rognage(left=0.6, right=0.6)))
    avant = client.get(f"/api/projets/{projet['projectId']}").json()
    reponse = _enregistrer(client, projet)
    assert reponse.status_code == 422 and "style.crop" in reponse.json()["detail"]
    assert client.get(f"/api/projets/{projet['projectId']}").json() == avant


def test_reprendre_un_rognage_puis_le_retirer(client):  # noqa: F811
    """Rééditable : la partie masquée revient (le JSON ne garde que des fractions, jamais une image découpée)."""
    projet = _nouveau(client)
    projet["slides"][0]["elements"].append(_element("el-1", None, rognage(0.3, 0.3, 0.3, 0.3)))
    projet = _enregistrer(client, projet).json()
    image(projet, "el-1")["style"]["crop"] = rognage(0.1, 0, 0, 0)
    projet = _enregistrer(client, projet).json()
    assert image(projet, "el-1")["style"]["crop"] == rognage(0.1, 0, 0, 0)
    del image(projet, "el-1")["style"]["crop"]
    projet = _enregistrer(client, projet).json()
    assert "crop" not in image(projet, "el-1")["style"]


def test_duplication_et_modele_conservent_le_rognage(client, reglages):  # noqa: F811
    projet = _nouveau(client)
    crop = rognage(0.2, 0.1, 0, 0.4)
    projet["slides"][0]["elements"].append(_element("el-1", None, crop))
    _enregistrer(client, projet)
    copie = client.post(f"/api/projets/{projet['projectId']}/dupliquer", json={"auteur": "Test"}).json()
    duplique = client.get(f"/api/projets/{copie['projectId']}").json()
    el, = [e for e in duplique["slides"][0]["elements"] if e["kind"] == "image"]
    assert el["style"]["crop"] == crop and el["elementId"] != "el-1"
    lu = projets.lire(reglages, projet["projectId"])
    projets.enregistrer_modele(reglages, lu, "Modèle rogné", "Test")
    modele, = projets._lire(reglages.modeles, [])
    assert image(modele["snapshot"], "el-1")["style"]["crop"] == crop


def test_fixtures_communes_inchangees():
    """Aucune fixture partagée n'est modifiée par T05.24 (empreintes de référence)."""
    attendues = dict(reversed(ligne.split(" *")) for ligne in (FIXTURES / "EMPREINTES.txt").read_text().splitlines() if ligne)
    for nom, empreinte in attendues.items():
        assert hashlib.sha256((FIXTURES / nom).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == empreinte, nom
