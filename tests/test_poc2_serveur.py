"""Parité serveur du contrat commun poc-2 v1.1 (§ 11.4, § 14) sur les fixtures de l'Agent 1, copiées sans modification."""
import copy
import hashlib
import json
from pathlib import Path

import pytest

from trame import poc2, projets

FIXTURES = Path(__file__).parent / "contrat_poc2" / "fixtures"


def charger(nom):
    return json.loads((FIXTURES / nom).read_text(encoding="utf-8"))


POC1, MIGRE, RAPPORT = charger("poc1_complet.json"), charger("poc1_complet.migre.json"), charger("poc1_complet.rapport.json")
POC2, INVALIDES, REFUS = charger("poc2_complet.json"), charger("poc2_invalides.json"), charger("poc1_refus.json")
CHAMPS_RAPPORT = ("slideId", "elementId", "path", "action", "before", "after")


def elements(projet):
    return {e["elementId"]: e for d in projet["slides"] for e in d["elements"]}


def test_fixtures_identiques_a_la_reference():
    """Empreintes de `EMPREINTES.txt`, fins de ligne ramenées à « \\n » (Git peut les convertir à l'extraction)."""
    attendues = dict(reversed(ligne.split(" *")) for ligne in (FIXTURES / "EMPREINTES.txt").read_text().splitlines() if ligne)
    assert len(attendues) == 6
    for nom, empreinte in attendues.items():
        assert hashlib.sha256((FIXTURES / nom).read_bytes().replace(b"\r\n", b"\n")).hexdigest() == empreinte, nom


# -- migration (§ 10) -------------------------------------------------------------------------------

def test_migration_egale_a_l_attendu_et_rapport_dans_l_ordre():
    migre, rapport = poc2.migrer(POC1)
    assert migre == MIGRE
    assert (rapport["from"], rapport["to"]) == ("poc-1", "poc-2")
    obtenu = [{k: c.get(k, "absent") for k in CHAMPS_RAPPORT} for c in rapport["changes"]]
    assert obtenu == [{k: c.get(k, "absent") for k in CHAMPS_RAPPORT} for c in RAPPORT["changes"]]
    assert [c["reason"] for c in rapport["changes"][1:]] == [c["reason"] for c in RAPPORT["changes"][1:]]


def test_migration_pure_et_idempotente():
    entree = copy.deepcopy(POC1)
    migre, _ = poc2.migrer(entree)
    assert entree == POC1                                   # entrée jamais modifiée
    deux, rapport = poc2.migrer(migre)
    assert deux == migre and rapport["changes"] == [] and deux is not migre


def test_migration_conserve_ids_liaisons_et_valeurs():
    """M5 et § 8 : aucun identifiant, aucune liaison, aucune valeur de donnée n'est touché."""
    avant, apres = elements(POC1), elements(poc2.migrer(POC1)[0])
    assert list(avant) == list(apres)
    assert [d["slideId"] for d in POC1["slides"]] == [d["slideId"] for d in MIGRE["slides"]]
    for eid, el in avant.items():
        assert apres[eid]["bindings"] == el["bindings"]
        if el["kind"] == "chart":
            assert apres[eid]["content"] == el["content"]
        if el["kind"] == "table":   # P5 : seule la ligne r0 (ex-en-tête, sans liaison) s'ajoute
            assert apres[eid]["content"]["columns"] == el["content"]["columns"]
            assert [r for r in apres[eid]["content"]["rows"] if r["rowKey"] != "r0"] == el["content"]["rows"]
    reliees = [b for e in apres.values() for b in e["bindings"] if b["seriesId"]]
    assert {b["seriesId"] for b in reliees} == {"fixture_actions|ZZAP XX|PX_LAST"} and len(reliees) == 2
    assert apres["el-p1-forme"]["x-extension"] == avant["el-p1-forme"]["x-extension"]   # clé inconnue conservée
    assert poc2.migrer(POC1)[0]["trame"] == POC1["trame"]


@pytest.mark.parametrize("cas", REFUS["cas"], ids=[c["nom"] for c in REFUS["cas"]])
def test_migration_refusee_en_entier(cas):
    entree = copy.deepcopy(cas["projet"])
    with pytest.raises(poc2.MigrationRefusee):
        poc2.migrer(entree)
    assert entree == cas["projet"]


@pytest.mark.parametrize("texte", ["", "\n", "a", "Ligne 1\nLigne 2", "a\n\nb\n", "\n\n", "Texte\ttabulé", "€ — « »"])
def test_projection_inverse_de_depuis_texte(texte):
    assert poc2.vers_texte(poc2.depuis_texte(texte)) == texte


# -- validation (§ 9) --------------------------------------------------------------------------------

def test_projet_migre_et_projet_complet_valides():
    assert projets.erreurs(MIGRE) == []
    assert projets.erreurs(POC2) == []


def test_un_projet_poc1_non_migre_est_refuse():
    assert any("schemaVersion" in m for m in projets.erreurs(POC1))


def appliquer(cas):
    projet = copy.deepcopy(POC2)
    if cas["remplace"] == "racine":
        projet.update(copy.deepcopy(cas["valeur"]))
        return projet, ""
    diapo = next(d for d in projet["slides"] if d["slideId"] == cas["slideId"])
    if cas["remplace"] == "slide":
        projet["slides"][projet["slides"].index(diapo)] = copy.deepcopy(cas["valeur"])
        return projet, f"{cas['slideId']} "
    rang = next(i for i, e in enumerate(diapo["elements"]) if e["elementId"] == cas["valeur"]["elementId"])
    diapo["elements"][rang] = copy.deepcopy(cas["valeur"])
    return projet, f"{cas['slideId']}/{cas['valeur']['elementId']} :"


@pytest.mark.parametrize("cas", INVALIDES["cas"], ids=[c["nom"] for c in INVALIDES["cas"]])
def test_cas_invalide_refuse_avec_un_message_situe(cas):
    """Parité = même décision (§ 9.3) : refus, et au moins un message préfixé par la slide ou l'élément."""
    projet, prefixe = appliquer(cas)
    problemes = projets.erreurs(projet)
    assert problemes, f"accepté à tort : {cas['nom']}"
    assert any(m.startswith(prefixe) for m in problemes), problemes


def test_nombre_non_fini_refuse_partout():
    """G9 : non représentable en JSON strict, d'où un test serveur seulement (`json.loads` accepte NaN)."""
    brut = json.dumps(POC2).replace('"holeRatio": 0.5', '"holeRatio": NaN', 1).replace('"y": 3.1', '"y": -Infinity', 1)
    problemes = [m for m in projets.erreurs(json.loads(brut)) if "nombre non fini" in m]
    assert len(problemes) == 2 and "holeRatio" in problemes[0] and "cachedPoints[0].y" in problemes[1]


def test_projection_jamais_recalculee():
    """E1 : un `content.text` modifié seul est refusé ; `erreurs` ne réécrit rien."""
    projet = copy.deepcopy(POC2)
    elements(projet)["el-p2-simple"]["content"]["text"] = "Saisie hors paragraphes"
    avant = copy.deepcopy(projet)
    assert any("ne correspond pas aux paragraphes" in m for m in projets.erreurs(projet))
    assert projet == avant


@pytest.mark.parametrize("src, valide", [
    ("api/images/0123456789abcdef01234567.png", True), ("api/images/0123456789abcdef01234567.png\n", False),
    ("API/images/0123456789abcdef01234567.png", False), ("//exemple.invalid/a.png", False), ("../a.png", False),
    ("data:image/svg+xml;base64,PHN2Zy8+", True), ("data:image/png;charset=x,abc", False), (None, True), (12, False),
])
def test_adresse_d_image(src, valide):
    assert poc2.src_valide(src) is valide


@pytest.mark.parametrize("couleur, valide", [("#A1b2C3", True), (None, True), ("#FFFFFF\n", False), ("#FFF", False),
                                             ("red", False), ("", False), (True, False), (16711680, False)])
def test_couleur(couleur, valide):
    assert poc2.couleur_valide(couleur) is valide


# -- points non tranchés par le contrat v1.1, alignés sur contrats.js (test différentiel du 19/10, 0 écart sur 191 projets)

def _modifie(eid, fn):
    projet = copy.deepcopy(POC2)
    fn(elements(projet)[eid])
    return projet


@pytest.mark.parametrize("nom, eid, fn", [
    ("entrée de rowStyles null", "el-p2-tab", lambda e: e["style"]["rowStyles"].__setitem__("r1", None)),
    ("entrée de cellStyles null", "el-p2-tab", lambda e: e["style"]["cellStyles"]["r1"].__setitem__("c2", None)),
    ("sliceStyles sur une courbe", "el-p2-combine", lambda e: e["style"].__setitem__("sliceStyles", {})),
    ("pie sur une courbe", "el-p2-combine", lambda e: e["style"].__setitem__("pie", {"sort": "none"})),
    ("part sans bindingId", "el-p2-anneau", lambda e: e["content"]["slices"][0].pop("bindingId")),
    ("part sans value", "el-p2-anneau", lambda e: e["content"]["slices"][0].pop("value")),
    ("format sans currency", "el-p2-combine", lambda e: e["style"]["axisY2"]["format"].pop("currency")),
    ("xSource sans label", "el-p2-nuage", lambda e: e["content"]["series"][0]["xSource"].pop("label")),
])
def test_alignement_sur_le_navigateur_refus(nom, eid, fn):
    assert projets.erreurs(_modifie(eid, fn)), nom


def test_alignement_sur_le_navigateur_show_null_tolere():
    """`dataLabels.show` global : clé obligatoire (fixture), `null` toléré comme dans contrats.js."""
    assert projets.erreurs(_modifie("el-p2-combine", lambda e: e["style"]["dataLabels"].__setitem__("show", None))) == []


# -- duplication (§ 8 : nouveaux bindingId, mêmes seriesId, xSource et parts compris) -------------------

def test_copie_renomme_toutes_les_liaisons_et_garde_les_series():
    double = projets.copie(POC2)
    assert projets.erreurs(double) == []
    for avant, apres in zip(elements(POC2).values(), elements(double).values()):
        assert [b["seriesId"] for b in avant["bindings"]] == [b["seriesId"] for b in apres["bindings"]]
        assert not {b["bindingId"] for b in avant["bindings"]} & {b["bindingId"] for b in apres["bindings"]}
    nuage = next(e for e in elements(double).values() if e["content"].get("chartType") == "scatter")
    assert nuage["content"]["series"][0]["xSource"]["bindingId"] == nuage["bindings"][1]["bindingId"]
    assert nuage["content"]["series"][0]["cachedPoints"] == elements(POC2)["el-p2-nuage"]["content"]["series"][0]["cachedPoints"]


# -- contrat v1.3 : police par cellule (patch ergonomique des tableaux), parité avec contrats.js -----------

def _police_cellule(police, entete=False):
    def poser(e):
        e["style"]["cellStyles"]["r1"]["c2"]["fontFamily"] = police
        if entete:
            e["style"].setdefault("headerCellStyles", {}).setdefault("c1", {})["fontFamily"] = police
    return _modifie("el-p2-tab", poser)


def test_police_de_cellule_v13_acceptee_corps_et_en_tete():
    assert projets.erreurs(_police_cellule("Georgia", entete=True)) == []
    assert projets.erreurs(_police_cellule(None)) == []        # null = hérite du tableau


@pytest.mark.parametrize("police", ["", 'Ari"al', "A<b", "x" * 65, 12, True])
def test_police_de_cellule_invalide_refusee(police):
    assert projets.erreurs(_police_cellule(police)), police
