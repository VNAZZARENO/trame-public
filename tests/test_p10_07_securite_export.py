"""P10-07 — sécurité d'export : une légende automatique qui compromet la visibilité des données BLOQUE l'export PowerPoint (route HTTP réelle :
422, aucun fichier) ; les légendes normales, les noms longs, les légendes masquées restent exportables ; après correction, l'export repasse ;
le modèle enregistré n'est jamais modifié. Données synthétiques."""
import json
import os

import pytest
from fastapi.testclient import TestClient

from trame import projets
from trame_api import creer_app
from test_p10_01_composants_graphiques import par_nom
from test_p10_06_d4_reimport import modele

PREUVES = os.environ.get("TRAME_P6_AUDIT_DIR")


def tenter(r, m, nom):
    """Crée le projet, tente le VRAI export (rapport puis fichier) ; renvoie (statut, en-têtes, corps, rapport, modèle avant, modèle après)."""
    pid = projets.creer(r, m, "P10-07 sécurité")["projectId"]
    avant = projets.lire(r, pid)
    client = TestClient(creer_app(r))
    corps = {"revision": avant["trame"]["revision"], "confirmations": ["origine-indisponible"]}
    rapport = client.post(f"/api/projets/{pid}/export/rapport", json=corps).json()
    rep = client.post(f"/api/projets/{pid}/export.pptx", json=corps)
    apres = projets.lire(r, pid)
    if PREUVES:
        with open(os.path.join(PREUVES, "reponses_http_export.jsonl"), "a", encoding="utf-8") as f:
            f.write(json.dumps({"cas": nom, "statut": rep.status_code, "type": rep.headers.get("content-type"), "taille": len(rep.content),
                                "detail": rep.json().get("detail") if rep.status_code != 200 else None, "exportable": rapport.get("exportable"),
                                "codes": [(a["niveau"], a["code"], a.get("elementId")) for a in rapport.get("avertissements", []) if "legende" in a["code"]],
                                "modele_identique": apres == avant}, ensure_ascii=False) + "\n")
    return rep, rapport, avant, apres


def regler(m, w=None, h=None, style=None, labels=None, nom="COL"):
    el = par_nom(m)[nom]
    el["style"].pop("layout", None)
    el["style"].update(showLegend=True, legendPosition="bottom")
    if w:
        el["layout"].update(width=w / 960, height=h / 540)   # mêmes fichiers que la recette Office (cadres effectifs 180 x 160 et 90 x 100 pt)
    if style:
        el["style"].update(style)
    for s, lab in zip(el["content"]["series"], labels or ()):
        s["label"] = lab
    return el


CAS = [   # nom, réglages, bloqué attendu
    ("office_cas1_240x160_legende40", dict(w=240, h=160, style={"legendStyle": {"fontSizePt": 40}}), True),
    ("office_cas2_120x100_legende30", dict(w=120, h=100, style={"legendStyle": {"fontSizePt": 30}}), True),
    ("legende_normale", dict(), False),
    ("legende_normale_petit_graphique", dict(w=240, h=160), False),
    ("nom_long_ellipse", dict(labels=("Allocation stratégique long terme multi-actifs internationale " * 3, "W" * 60)), False),
    ("legende_masquee_volontairement", dict(w=120, h=100, style={"legendStyle": {"fontSizePt": 30}, "showLegend": False}), False),
    ("graphique_agrandi", dict(w=720, h=420, style={"legendStyle": {"fontSizePt": 40}}), False),
    ("taille_legende_reduite", dict(w=240, h=160, style={"legendStyle": {"fontSizePt": 12}}), False),
    # verticale : colonne bornée à 35 % de la largeur → zone de tracé préservée, noms coupés : avertissement seulement
    ("legende_droite_40_non_bloquante", dict(w=240, h=160, style={"legendStyle": {"fontSizePt": 40}, "legendPosition": "right"}), False),
]


@pytest.mark.parametrize("nom, reglage, bloque", CAS, ids=[c[0] for c in CAS])
def test_securite_export_legende(tmp_path, nom, reglage, bloque):
    r, m = modele(tmp_path)
    el = regler(m, **reglage)
    rep, rapport, avant, apres = tenter(r, m, nom)
    assert apres == avant                                                                       # modèle enregistré strictement identique
    codes = [(a["niveau"], a["code"], a.get("elementId")) for a in rapport["avertissements"]]
    if bloque:
        assert rep.status_code == 422 and "presentationml" not in (rep.headers.get("content-type") or ""), (nom, rep.status_code)
        assert ("bloquant", "legende-donnees-illisibles", el["elementId"]) in codes and rapport["exportable"] is False
        detail = rep.json()["detail"]
        assert "Slide 1" in detail and el["name"] in detail and "la légende est trop grande" in detail, detail
    else:
        assert rep.status_code == 200 and rep.content[:2] == b"PK", (nom, rep.status_code, rep.text[:300])
        assert not any(c[1] == "legende-donnees-illisibles" for c in codes) and rapport["exportable"] is True


def test_plusieurs_graphiques_un_critique_puis_correction(tmp_path):
    r, m = modele(tmp_path)
    col = regler(m, w=120, h=100, style={"legendStyle": {"fontSizePt": 30}})
    for autre in ("LIG", "BAR"):
        regler(m, nom=autre)
    rep, rapport, avant, apres = tenter(r, m, "plusieurs_graphiques_un_critique")
    bloquants = [a for a in rapport["avertissements"] if a["niveau"] == "bloquant"]
    assert rep.status_code == 422 and sorted({a["elementId"] for a in bloquants}) == [col["elementId"]]    # seul le graphique critique est désigné
    assert col["name"] in rep.json()["detail"] and apres == avant
    # correction par l'utilisateur (taille de légende), nouvelle tentative : export livré
    col["style"]["legendStyle"] = {"fontSizePt": 9}
    rep2, rapport2, _a, _b = tenter(r, m, "apres_correction")
    assert rep2.status_code == 200 and rep2.content[:2] == b"PK" and rapport2["exportable"] is True
    if PREUVES:
        open(os.path.join(PREUVES, "pptx_valide_apres_correction.pptx"), "wb").write(rep2.content)
