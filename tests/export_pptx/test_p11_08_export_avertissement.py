"""P11-08 (arbitrage C2) — export PowerPoint réel : avertissement INFORMATIF quand des automatisations relatives ont été calculées à une
date de référence antérieure à aujourd'hui (Paris) ; aucun blocage, aucune actualisation, aucune lecture DataLoader, modèle intact ;
dates fixes jamais concernées ; ancienne date manuelle (sans marqueur) jamais présentée comme une actualisation. Horloge injectée."""
from __future__ import annotations

import copy
import io

import pytest
from pptx import Presentation

from conftest import fixture_projet, sans_genres
from trame import regles_dates

CODE = "donnees-a-actualiser"


@pytest.fixture
def jour(monkeypatch):
    monkeypatch.setattr(regles_dates, "_aujourd_hui_paris", lambda: "2026-12-01")
    return "2026-12-01"


def lier(projet, **modif):
    """Lien b-perf du tableau synthétique : règle et observation remplacées (dates fixes ou relatives)."""
    for s in projet["slides"]:
        for e in s["elements"]:
            for b in e.get("bindings") or []:
                if b.get("bindingId") == "b-perf":
                    b.update(modif)
    return projet


def tous(projet, **modif):
    """Toutes les liaisons automatisées du projet (tableau ET champ de texte du fixture)."""
    for s in projet["slides"]:
        for e in s["elements"]:
            for b in e.get("bindings") or []:
                if b.get("seriesId") and b.get("dateRule"):
                    b.update(copy.deepcopy(modif))
            for p in (e.get("content") or {}).get("paragraphs") or []:     # V154 : champs date des textes, évalués eux aussi
                for run in p.get("runs") or []:
                    f = run.get("field") or {}
                    if (f.get("format") or {}).get("kind") == "date" and "observation" in modif:
                        fixe = modif.get("dateRule", {}).get("kind") == "fixed"
                        f["dateRule"] = copy.deepcopy(modif["dateRule"]) if fixe else f["dateRule"]
                        f["value"] = modif["observation"]["requested"]
    return projet


def exporter(client, enregistrer, projet):
    p = enregistrer(projet)
    avant = client.get(f"/api/projets/{p['projectId']}").json()
    rapport = client.post(f"/api/projets/{p['projectId']}/export/rapport", json={"revision": p["trame"]["revision"], "confirmations": []})
    assert rapport.status_code == 200, rapport.text
    rep = client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"], "confirmations": []})
    assert rep.status_code == 200, rep.text                                                  # jamais bloqué
    assert Presentation(io.BytesIO(rep.content)).slides                                      # fichier valide
    assert client.get(f"/api/projets/{p['projectId']}").json() == avant                      # export : modèle strictement intact
    return [a for a in rapport.json()["avertissements"] if a["code"] == CODE], rapport.json()


def test_avertissement_quand_la_date_de_reference_a_change(client, enregistrer, jour):
    base = sans_genres(fixture_projet(), "chart")            # b-perf : règle « report », demandée et observée le 31/08, reportingDate manuelle 2026-08-31
    avert, _ = exporter(client, enregistrer, copy.deepcopy(base))
    assert len(avert) == 1 and avert[0]["niveau"] == "info"
    assert "01/12/2026" in avert[0]["message"] and "aucune enregistrée" in avert[0]["message"]      # l'ancienne date manuelle n'est pas une actualisation
    assert "31/08/2026" not in avert[0]["message"].split("Dernière actualisation complète :")[1]


def test_pas_d_avertissement_si_a_jour_ou_date_fixe(client, enregistrer, jour):
    base = sans_genres(fixture_projet(), "chart")
    avert, _ = exporter(client, enregistrer, tous(copy.deepcopy(base), observation={"requested": jour, "observed": "2026-11-27"}))
    assert avert == []                                                                       # calculée à la date de référence actuelle
    avert, _ = exporter(client, enregistrer, tous(copy.deepcopy(base), dateRule={"kind": "fixed", "date": "2026-08-31"}, observation={"requested": "2026-08-31", "observed": "2026-08-31"}))
    assert avert == []                                                                       # date fixe : indépendante du PIT


def test_metadonnee_de_derniere_actualisation_citee_avec_marqueur(client, enregistrer, jour):
    projet = sans_genres(fixture_projet(), "chart")
    projet.update(reportingDate="2026-11-30", pitContract="trame-pit-1")
    avert, _ = exporter(client, enregistrer, projet)
    assert len(avert) == 1 and "Dernière actualisation complète : 30/11/2026" in avert[0]["message"]
