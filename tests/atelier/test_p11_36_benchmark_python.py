"""P11-36 — miroir Python du benchmark synthétique : contrôle strict de la configuration enregistrée, état d'automatisation, export.

Sans navigateur ni réseau : le moteur financier est en JavaScript (testé dans test_p11_36_moteur_financier.py) ; le serveur valide
seulement ce qui est enregistré et signale l'état à l'export.
"""
from __future__ import annotations

import copy

import pytest

from trame import benchmark, pit, poc2

CALC = {"state": "ok", "pit": "2026-12-02", "start": "2025-12-02", "end": "2026-12-02", "requestedStart": "2025-12-02", "requestedEnd": "2026-12-02",
        "observations": 261, "perf": 1.5, "warnings": [],
        "components": [{"seriesId": "u|A|PX_LAST", "lastObs": "2026-12-02", "lastValue": 1.0, "from": "2025-12-02", "to": "2026-12-02", "n": 261, "fp": "0123456789abcd"},
                       {"seriesId": "u|B|PX_LAST", "lastObs": "2026-12-02", "lastValue": 1.0, "from": "2025-12-02", "to": "2026-12-02", "n": 261, "fp": "0123456789abce"}],
        "others": [{"seriesId": "u|C|PX_LAST", "role": "compare", "lastObs": "2026-12-02", "lastValue": 1.0, "from": "2025-12-02", "to": "2026-12-02", "n": 261, "fp": "0123456789abcf"}]}
CFG = {"contract": "trame-benchmark-1", "name": "Mon benchmark", "rebalance": "monthly", "currency": "EUR", "period": {"kind": "1y"},
       "components": [{"seriesId": "u|A|PX_LAST", "weight": 60.5, "currency": "EUR", "nature": "total"},
                      {"seriesId": "u|B|PX_LAST", "weight": 39.5, "currency": "USD", "nature": "price"}],
       "compare": {"seriesId": "u|C|PX_LAST", "currency": "EUR", "nature": "total"},
       "fx": {"USD/EUR": {"seriesId": "fx|EURUSD|PX_LAST", "quote": "local_per_ref"}}, "calc": copy.deepcopy(CALC)}


def erreurs(cfg):
    out = []
    benchmark.controler(cfg, out.append)
    return out


def variante(**modif):
    c = copy.deepcopy(CFG)
    for cle, val in modif.items():
        if val is None:
            c.pop(cle, None)
        else:
            c[cle] = val
    return c


def test_configuration_valide_acceptee():
    assert erreurs(CFG) == []
    assert erreurs(variante(calc=None, compare=None)) == []


@pytest.mark.parametrize("cfg, morceau", [
    (variante(contract="x"), "contrat"),
    (variante(name="  "), "nom"),
    (variante(rebalance="weekly"), "fréquence"),
    (variante(currency="XXX"), "devise de référence"),
    (variante(period={"kind": "2y"}), "période"),
    (variante(period={"kind": "custom", "start": "2026-01-02", "end": "2025-01-02"}), "début avant fin"),
    (variante(period={"kind": "custom", "start": "2026-02-30", "end": "2026-03-01"}), "début et fin valides"),
    (variante(components=[]), "de 1 à 12"),
    (variante(fx={}), "change USD/EUR manquante"),
    (variante(compare={"seriesId": "mauvais", "currency": "EUR", "nature": "total"}), "compare"),
    (variante(extra=1), "clé inconnue"),
    (variante(calc={**CALC, "state": "autre"}), "trace"),
    (variante(calc={**CALC, "observations": 1}), "trace"),
])
def test_configurations_invalides_refusees(cfg, morceau):
    assert any(morceau in e for e in erreurs(cfg)), erreurs(cfg)


def test_composition_refusee_poids_doublon_et_somme():
    c = copy.deepcopy(CFG)
    c["components"][0]["weight"] = 50                       # somme 89,5 %
    assert any("somme des poids" in e for e in erreurs(c))
    c["components"][0]["weight"] = -5
    assert any("de 0 à 100" in e for e in erreurs(c))
    c = copy.deepcopy(CFG)
    c["components"][1]["seriesId"] = c["components"][0]["seriesId"]
    assert any("en double" in e for e in erreurs(c))
    c = copy.deepcopy(CFG)
    c["components"][0]["currency"] = None                  # jamais devinée
    assert any("devise inconnue" in e for e in erreurs(c))
    c = copy.deepcopy(CFG)
    c["components"][0]["weight"] = True                    # booléen refusé
    assert any("de 0 à 100" in e for e in erreurs(c))


def test_etat_automatisation():
    jour = "2026-12-02"
    assert benchmark.etat(variante(calc=None), jour) == "jamais"
    assert benchmark.etat(CFG, jour) == "a_jour"
    assert benchmark.etat(CFG, "2026-12-03") == "perimee"
    partiel = variante(calc={**CALC, "state": "partial"})
    assert benchmark.etat(partiel, jour) == "erreur"                     # jamais « à jour » si partiel
    fixe = variante(period={"kind": "custom", "start": "2025-06-02", "end": "2025-12-31"})
    assert benchmark.etat(fixe, "2030-01-01") == "fixe"                  # période fixe : indépendante de la date
    assert benchmark.etat({**fixe, "calc": {**CALC, "state": "partial"}}, jour) == "erreur"   # …mais ne masque pas un calcul partiel
    assert benchmark.etat(variante(period={"kind": "custom", "start": "2025-06-02", "end": "2025-12-31"}, calc=None), jour) == "jamais"


def projet(cfg):
    return {"slides": [{"slideId": "s1", "elements": [{"elementId": "e1", "kind": "chart", "content": {"benchmark": cfg, "series": [], "bindings": []}}]}]}


def test_entree_automatisations_et_avertissement_export():
    jour = "2026-12-02"
    lignes = [a for a in pit.automatisations(projet(CFG), jour) if a["famille"] == "benchmark"]
    assert len(lignes) == 1 and lignes[0]["etat"] == "a_jour" and lignes[0]["voulue"] == jour and lignes[0]["elementId"] == "e1"
    perimee = [a for a in pit.automatisations(projet(CFG), "2026-12-05") if a["famille"] == "benchmark"][0]
    assert perimee["etat"] == "perimee" and "benchmark synthétique Mon benchmark" in perimee["label"]
    partiel = [a for a in pit.automatisations(projet(variante(calc={**CALC, "state": "partial"})), jour) if a["famille"] == "benchmark"][0]
    assert partiel["etat"] == "erreur" and "(partiel)" in partiel["label"]
    jamais = [a for a in pit.automatisations(projet(variante(calc=None)), jour) if a["famille"] == "benchmark"][0]
    assert jamais["etat"] == "jamais"


def test_controle_du_graphique_du_projet():
    """Le contrôle poc2 d'un graphique appelle le contrôle strict du benchmark (aucune configuration invalide ne passe à l'enregistrement)."""
    mauvais = copy.deepcopy(CFG)
    mauvais["rebalance"] = "inconnu"
    contenu = {"chartType": "line", "xKind": "category", "series": [], "bindings": [], "benchmark": mauvais}
    messages = []
    poc2._controler_graphe(contenu, {}, messages.append)
    assert any("content.benchmark.rebalance" in m for m in messages), messages
    contenu["benchmark"] = copy.deepcopy(CFG)
    messages = []
    poc2._controler_graphe(contenu, {}, messages.append)
    assert not any("content.benchmark" in m for m in messages), messages


# --- V158 : confirmation de compatibilité, empreinte historique, benchmark V156 ------------------------------------------
def sans_empreintes(calc):
    c = copy.deepcopy(calc)
    for r in c["components"] + c.get("others", []):
        for cle in ("from", "to", "n", "fp"):
            r.pop(cle, None)
    return c


def test_v158_confirmation_de_compatibilite_validee_strictement():
    c = variante()
    c["components"][0].update(nature="unknown", levelConfirmed=True)
    c["compare"] = {**c["compare"], "nature": "unknown", "levelConfirmed": False}
    assert erreurs(c) == []
    c["components"][0]["levelConfirmed"] = "oui"
    assert any("levelConfirmed" in e for e in erreurs(c))
    c = variante()
    c["compare"]["levelConfirmed"] = 1
    assert any("compare" in e for e in erreurs(c))


def test_v158_empreintes_historiques_validees():
    c = variante()
    c["calc"]["components"][0]["fp"] = ""
    assert any("empreinte" in e for e in erreurs(c))
    c = variante()
    c["calc"]["others"][0]["n"] = 0
    assert any("empreinte" in e for e in erreurs(c))
    c = variante()
    c["calc"]["components"][1]["from"], c["calc"]["components"][1]["to"] = "2026-12-02", "2025-12-02"
    assert any("empreinte" in e for e in erreurs(c))
    assert erreurs(variante(calc=sans_empreintes(CALC))) == []      # un calcul V156 (sans empreinte) reste enregistrable


def test_v158_benchmark_v156_sans_empreinte_jamais_a_jour_valeurs_conservees():
    jour = "2026-12-02"
    ancien = variante(calc=sans_empreintes(CALC))
    assert benchmark.etat(ancien, jour) == "perimee"                  # recalcul demandé avant de certifier l'intégrité historique
    fixe = variante(period={"kind": "custom", "start": "2025-06-02", "end": "2025-12-31"}, calc=sans_empreintes(CALC))
    assert benchmark.etat(fixe, jour) == "perimee"
    assert benchmark.etat(variante(calc=sans_empreintes({**CALC, "state": "partial"})), jour) == "erreur"
    ligne = [a for a in pit.automatisations(projet(ancien), jour) if a["famille"] == "benchmark"][0]
    assert ligne["etat"] == "perimee"
    assert benchmark.etat(CFG, jour) == "a_jour"                      # avec empreintes : inchangé
