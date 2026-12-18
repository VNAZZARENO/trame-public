"""Phase 2 — interactions entre lots, côté serveur (réunification du 23/10/2026).

T05.22 × T05.28 : connecteurs dans les slides ET dans le décor d'une disposition (références contrôlées, copies de
projet et projets créés depuis un modèle remappés vers les copies). T05.22 × T05.6 × T05.24 × T05.23 : un même projet
porte texte avancé dans une forme, image rognée reliée par un connecteur, contour en tirets ; validation et
enregistrement réels (TestClient, dossier temporaire). Les cas sont aussi joués dans le navigateur (parité) :
tests/contrat_poc2/test_phase2_interactions_contrat.py.
"""
import copy

import pytest

from cas_formes_t05_22 import el
from cas_phase2 import projet_complet, sans_src
from test_trame import client, reglages  # noqa: F401 — serveur Trame de test sur un dossier temporaire
from trame import projets


def test_projet_complet_valide():
    assert projets.erreurs(projet_complet()) == []


@pytest.mark.parametrize("cible, message", [("el-absent", "orpheline"), ("el-t22-rect", "orpheline"), ("el-dL", "connecteur")])
def test_connecteur_du_decor_reference_controlee(cible, message):
    """Un connecteur du décor désigne un objet du MÊME décor : ni absent, ni objet d'une slide, ni connecteur."""
    p = projet_complet()
    p["layouts"][0]["decor"][2]["content"]["connector"]["end"]["elementId"] = cible
    erreurs = projets.erreurs(p)
    assert erreurs and all("lay-decor" in e or "layouts" in e or "el-dL" in e for e in erreurs), erreurs
    assert any(message in e for e in erreurs), erreurs


def test_copie_de_projet_connexions_vers_les_copies_slides_et_decor():
    source = projet_complet()
    copie = projets.copie(source)
    assert projets.erreurs(copie) == []
    decor = copie["layouts"][0]["decor"]
    ids = {e["name"]: e["elementId"] for e in decor}
    k = decor[2]["content"]["connector"]
    assert (k["start"]["elementId"], k["end"]["elementId"]) == (ids["el-dA"], ids["el-dB"])
    assert ids["el-dA"] != "el-dA"
    s3 = {e["name"]: e for e in copie["slides"][2]["elements"]}
    image = el(source, "el-p2-img-donnees")["name"]
    k2 = s3["el-t22-libre"]["content"]["connector"]
    assert k2["end"]["elementId"] == s3[image]["elementId"] != "el-p2-img-donnees"
    assert s3[image]["style"]["crop"] == el(source, "el-p2-img-donnees")["style"]["crop"]
    assert s3["el-t22-rect"]["content"] == el(source, "el-t22-rect")["content"]
    assert copie["slides"][2]["layoutId"] == "lay-decor"


def test_api_enregistrement_duplication_et_modele(client, reglages):  # noqa: F811
    projet_id = client.post("/api/projets", json={"nom": "Phase 2"}).json()["projectId"]
    p = {**projet_complet(), "projectId": projet_id}
    r = client.put(f"/api/projets/{projet_id}", json={"projet": p, "base": 0})
    assert r.status_code == 200, r.text
    relu = client.get(f"/api/projets/{projet_id}").json()
    for cle in ("layouts", "slides"):                                                   # relu sans perte (images intégrées
        assert sans_src(relu[cle]) == sans_src(p[cle]), cle                             # sorties en fichiers par le serveur)
    assert el(relu, "el-p2-img-donnees")["content"]["src"].startswith("api/images/")
    # duplication de projet
    double = client.get(f"/api/projets/{client.post(f'/api/projets/{projet_id}/dupliquer', json={}).json()['projectId']}").json()
    assert projets.erreurs(double) == []
    k = double["layouts"][0]["decor"][2]["content"]["connector"]
    assert {k["start"]["elementId"], k["end"]["elementId"]} == {e["elementId"] for e in double["layouts"][0]["decor"][:2]}
    # modèle puis présentation créée depuis le modèle
    modele = client.post("/api/modeles", json={"projet": relu, "nom": "Modèle phase 2"}).json()
    neuf = client.post("/api/projets", json={"modele_id": modele["templateId"]}).json()
    depuis = client.get(f"/api/projets/{neuf['projectId']}").json()
    assert projets.erreurs(depuis) == [] and depuis["sourceKind"] == "template"
    s3 = {e["name"]: e for e in depuis["slides"][2]["elements"]}
    lien = s3["el-t22-lien"]["content"]["connector"]
    assert lien["start"]["elementId"] == s3["Forme"]["elementId"] and lien["end"]["elementId"] == s3["el-t22-rect"]["elementId"]
    assert s3["el-t22-rect"]["elementId"] != "el-t22-rect"


def test_api_refuse_un_decor_avec_reference_orpheline_sans_toucher_au_fichier(client, reglages):  # noqa: F811
    projet_id = client.post("/api/projets", json={"nom": "Phase 2"}).json()["projectId"]
    p = {**projet_complet(), "projectId": projet_id}
    assert client.put(f"/api/projets/{projet_id}", json={"projet": p, "base": 0}).status_code == 200
    fichier = reglages.projets / f"{projet_id}.json"
    avant = fichier.read_bytes()
    q = copy.deepcopy(p)
    q["layouts"][0]["decor"][2]["content"]["connector"]["start"]["elementId"] = "el-absent"
    r = client.put(f"/api/projets/{projet_id}", json={"projet": q, "base": 1})
    assert r.status_code == 422 and "orpheline" in r.json()["detail"], r.text
    assert fichier.read_bytes() == avant
