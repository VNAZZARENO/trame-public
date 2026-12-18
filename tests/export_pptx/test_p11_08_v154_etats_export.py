"""P11-08 PATCH V154 (D3) — avertissements d'export : états DISTINCTS des automatisations (à jour, périmée, jamais actualisée, en erreur, date
fixe), graphiques temporels sans observation enregistrée, champs date de texte, anciennes règles à `reference` inerte ; cohérence PPTX / PDF ;
informatif, non bloquant, modèle intact, aucune date inventée. Horloge Paris injectée ; données synthétiques."""
from __future__ import annotations

import copy

import pytest

from conftest import fixture_projet, sans_genres
from trame import regles_dates, pit

CODE = "donnees-a-actualiser"
JOUR = "2026-12-01"


@pytest.fixture
def jour(monkeypatch):
    monkeypatch.setattr(regles_dates, "_aujourd_hui_paris", lambda: JOUR)
    return JOUR


def lien(bid, regle, requise=None, observee=None, role="cell", **extra):
    b = {"bindingId": bid, "role": role, "label": bid, "seriesId": "fixture_fonds|ZZF01 XX|NAV", "universeId": "fixture_fonds", "dateRule": regle, **extra}
    if requise:
        b["observation"] = {"requested": requise, "observed": observee or requise}
    return b


def element(kind, eid, liaisons, **contenu):
    return {"elementId": eid, "kind": kind, "bindings": liaisons, "content": contenu or {}}


def projet(*elements, **champs):
    return {"slides": [{"slideId": "s1", "elements": list(elements)}], **champs}


def etats(p, jour=JOUR):
    return {(x["elementId"], x["bindingId"] or x["famille"]): x["etat"] for x in pit.automatisations(p, jour)}


def test_cinq_etats_distincts_et_graphiques_sans_observation():
    p = projet(
        element("table", "t", [lien("ok", {"kind": "report"}, JOUR, "2026-11-30"), lien("vieux", {"kind": "report"}, "2026-08-31"),
                               lien("neuf", {"kind": "offset", "n": 1, "unit": "months"}), lien("fixe", {"kind": "fixed", "date": "2026-06-30"}, "2026-06-30"),
                               lien("err", {"kind": "report"}, JOUR, "2026-12-03")]),
        element("chart", "g", [lien("gr-rel", {"kind": "ytd"}, role="series"),                                  # graphique temporel relatif SANS observation
                               lien("gr-fixe", {"kind": "offset", "n": 3, "unit": "months", "reference": "2026-06-30"}, role="series"),   # fin FIXE : indépendant du PIT
                               lien("gr-date", {"kind": "fixed", "date": "2026-06-30"}, role="series")]),
        element("chart", "p", [lien("part", {"kind": "report"}, "2026-08-31")]))                                 # camembert périmé
    assert etats(p) == {("t", "ok"): "a_jour", ("t", "vieux"): "perimee", ("t", "neuf"): "jamais", ("t", "fixe"): "fixe", ("t", "err"): "erreur",
                        ("g", "gr-rel"): "jamais", ("g", "gr-fixe"): "fixe", ("g", "gr-date"): "fixe", ("p", "part"): "perimee"}
    a = pit.avertissement(p, JOUR)
    assert a["niveau"] == "info" and a["code"] == CODE
    assert a["detail"] == {"a_jour": 1, "perimee": 2, "jamais": 2, "erreur": 1, "fixe": 3}
    assert "2 périmée(s)" in a["message"] and "2 jamais actualisée(s)" in a["message"] and "1 en erreur" in a["message"] and "3 à date fixe" in a["message"]


def test_ancienne_reference_manuelle_est_inerte_pour_cellule_texte_et_part():
    p = projet(element("table", "t", [lien("c", {"kind": "report", "reference": "2026-12-01"}, "2026-08-31")]))   # `reference` ne fige plus la règle
    assert etats(p) == {("t", "c"): "perimee"}
    assert etats(projet(element("table", "t", [lien("c", {"kind": "report", "reference": "2026-08-31"}, JOUR, "2026-11-30")]))) == {("t", "c"): "a_jour"}


def test_champs_date_des_textes():
    champ = lambda regle, valeur: {"paragraphs": [{"runs": [{"text": "x", "field": {"format": {"kind": "date"}, "dateRule": regle, "value": valeur, "bindingId": None}}]}]}  # noqa: E731
    assert etats(projet(element("text", "x", [], **champ({"kind": "report", "reference": "2026-08-31"}, "2026-08-31")))) == {("x", "text-date"): "perimee"}
    assert etats(projet(element("text", "x", [], **champ({"kind": "report"}, JOUR)))) == {("x", "text-date"): "a_jour"}
    assert etats(projet(element("text", "x", [], **champ({"kind": "fixed", "date": "2026-06-30"}, "2026-06-30")))) == {("x", "text-date"): "fixe"}
    assert etats(projet(element("text", "x", [], **champ({"kind": "report"}, None)))) == {("x", "text-date"): "jamais"}


def test_presentation_a_dates_fixes_ou_a_jour_sans_avertissement_et_mixte_avec():
    fixes = projet(element("table", "t", [lien("f1", {"kind": "fixed", "date": "2026-06-30"}, "2026-06-30"),
                                          lien("f2", {"kind": "fixed", "date": "2026-09-30"}, "2026-09-30", "2026-09-29")]))
    assert pit.avertissement(fixes, JOUR) is None and pit.avertissement(fixes, "2027-12-31") is None          # ne vieillit jamais
    ajour = projet(element("table", "t", [lien("a", {"kind": "report"}, JOUR, "2026-11-30")]))
    assert pit.avertissement(ajour, JOUR) is None
    mixte = projet(element("table", "t", [lien("a", {"kind": "report"}, JOUR, "2026-11-30"), lien("f", {"kind": "fixed", "date": "2026-06-30"}, "2026-06-30")]))
    assert pit.avertissement(mixte, JOUR) is None
    assert pit.avertissement(mixte, "2026-12-02")["detail"] == {"a_jour": 0, "perimee": 1, "jamais": 0, "erreur": 0, "fixe": 1}   # le lendemain : seule la relative


def test_aucune_modification_du_projet_ni_date_inventee():
    p = projet(element("chart", "g", [lien("gr", {"kind": "ytd"}, role="series")]), reportingDate="2026-08-31")
    avant = copy.deepcopy(p)
    a = pit.avertissement(p, JOUR)
    assert p == avant and a and "aucune enregistrée" in a["message"]                       # ancienne date manuelle : jamais une preuve
    assert all(x["enregistree"] is None for x in pit.automatisations(p, JOUR))              # aucune observation inventée


def test_export_pptx_et_pdf_meme_avertissement_non_bloquant(client, enregistrer, jour):
    base = sans_genres(fixture_projet(), "chart")
    p = enregistrer(base)
    avant = client.get(f"/api/projets/{p['projectId']}").json()
    rapport = client.post(f"/api/projets/{p['projectId']}/export/rapport", json={"revision": p["trame"]["revision"], "confirmations": []})
    assert rapport.status_code == 200, rapport.text
    pptx = [a for a in rapport.json()["avertissements"] if a["code"] == CODE]
    assert len(pptx) == 1 and pptx[0]["niveau"] == "info"
    controle = client.post(f"/api/projets/{p['projectId']}/export-pdf/controle", json={"revision": p["trame"]["revision"]})
    if controle.status_code == 200:                                                         # route PDF disponible dans cet environnement
        pdf = [a for a in controle.json()["avertissements"] if a["code"] == CODE]
        assert len(pdf) == 1 and pdf[0]["message"] == pptx[0]["message"] and pdf[0]["niveau"] == "info"   # même texte, même niveau
    assert client.get(f"/api/projets/{p['projectId']}").json() == avant                    # rien modifié
