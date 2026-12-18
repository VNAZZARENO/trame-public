"""P9-12A : lecture sûre des classeurs Excel du serveur (classeurs SYNTHÉTIQUES uniquement, dossier temporaire)."""
from __future__ import annotations

import hashlib
import io
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent))
import excel_synthetique as X  # noqa: E402

from config import Settings  # noqa: E402
from trame import excel_source as E  # noqa: E402
from trame import projets  # noqa: E402
import trame_api  # noqa: E402

CLASSEUR = "Reporting_Synthetique.xlsx"


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


@pytest.fixture()
def env(tmp_path):
    racine = tmp_path / "recette"
    (racine / "Sous").mkdir(parents=True)
    X.reporting(racine / CLASSEUR)
    X.reporting(racine / "Sous" / "Copie.xlsm", xlsm=True)
    dehors = tmp_path / "dehors"
    dehors.mkdir()
    X.reporting(dehors / "Secret.xlsx")
    reglages = Settings(data_dir=tmp_path / "data")
    reglages.excel_racines = {"recette": str(racine)}
    empreintes = {p: sha(p) for p in (racine / CLASSEUR, racine / "Sous" / "Copie.xlsm", dehors / "Secret.xlsx")}
    yield reglages, racine, dehors
    for p, h in empreintes.items():   # intégrité : aucun classeur source modifié par TRAME
        assert sha(p) == h, f"classeur modifié : {p.name}"


def lire1(reglages, demande, chemin="recette\\" + CLASSEUR):
    return E.lire(reglages, {"chemin": chemin}, [demande])["resultats"][0]


# -- configuration et accès ------------------------------------------------------------------------------------

def test_inactif_sans_racine(tmp_path):
    r = Settings(data_dir=tmp_path)
    r.excel_racines = {}
    assert E.lister(r) == {"actif": False, "fichiers": [], "tronque": False}
    with pytest.raises(E.ErreurExcel) as exc:
        E.inspecter(r, {"chemin": "recette\\x.xlsx"})
    assert exc.value.statut == 403


def test_configuration_invalide_refusee(monkeypatch):
    from config import _racines_excel
    assert _racines_excel("") == {}
    for mauvais in ("[1]", '{"a b": "C:\\\\x"}', '{"ok": "relatif"}', "{pas du json"):
        with pytest.raises(ValueError):
            _racines_excel(mauvais)


def test_liste_limitee_aux_racines(env):
    reglages, racine, _ = env
    (racine / "~$Reporting_Synthetique.xlsx").write_bytes(b"verrou")
    (racine / "notes.txt").write_text("x")
    liste = E.lister(reglages)
    assert [f["display"] for f in liste["fichiers"]] == ["recette\\Reporting_Synthetique.xlsx", "recette\\Sous\\Copie.xlsm"]
    assert all(str(racine) not in json.dumps(f) for f in liste["fichiers"])   # aucun chemin absolu exposé


@pytest.mark.parametrize("chemin, statut", [
    ("recette\\..\\dehors\\Secret.xlsx", 403), ("recette\\Sous\\..\\..\\dehors\\Secret.xlsx", 403),
    ("autre\\Reporting_Synthetique.xlsx", 403), ("recette\\Reporting_Synthetique.xlsx:flux", 403),
    ("recette\\CON.xlsx", 403), ("recette\\Reporting_Synthetique.xls", 422), ("recette\\notes.txt", 422),
    ("recette\\~$Reporting_Synthetique.xlsx", 422), ("recette\\Absent.xlsx", 404), ("recette\\\\Reporting_Synthetique.xlsx", 403),
    ("C:\\Windows\\win.ini", 403), ("\\\\serveur\\partage\\x.xlsx", 403), ("recette\\Sous", 422)])
def test_chemins_refuses(env, chemin, statut):
    reglages, *_ = env
    with pytest.raises(E.ErreurExcel) as exc:
        E.inspecter(reglages, {"chemin": chemin})
    assert exc.value.statut == statut, str(exc.value)


def test_chemin_absolu_sous_racine_accepte(env):
    reglages, racine, dehors = env
    ins = E.inspecter(reglages, {"chemin": str(racine / "Sous" / "Copie.xlsm")})
    assert ins["source"] == {"root": "recette", "path": "Sous/Copie.xlsm", "display": "recette\\Sous\\Copie.xlsm"}
    with pytest.raises(E.ErreurExcel):
        E.inspecter(reglages, {"chemin": str(dehors / "Secret.xlsx")})
    with pytest.raises(E.ErreurExcel):
        E.inspecter(reglages, {"root": "recette", "path": "../dehors/Secret.xlsx"})


@pytest.mark.skipif(sys.platform == "win32", reason="lettre de lecteur = identifiant d'emplacement hors Windows seulement")
def test_lettre_de_lecteur_vers_emplacement_hors_windows(env):
    reglages, racine, dehors = env
    reglages.excel_racines = {"X": str(racine)}
    for saisie in ("X:\\Sous\\Copie.xlsm", "x:/Sous/Copie.xlsm", '"X:\\Sous\\Copie.xlsm"'):
        assert E.inspecter(reglages, {"chemin": saisie})["source"]["display"] == "X\\Sous\\Copie.xlsm"
    for saisie, statut in (("X:\\..\\dehors\\Secret.xlsx", 403), ("X:\\Sous\\..\\..\\dehors\\Secret.xlsx", 403),
                           ("Y:\\Sous\\Copie.xlsm", 403), ("X:Sous\\Copie.xlsm", 403), ("X:\\CON.xlsx", 403)):
        with pytest.raises(E.ErreurExcel) as exc:
            E.inspecter(reglages, {"chemin": saisie})
        assert exc.value.statut == statut, saisie


@pytest.mark.skipif(sys.platform != "win32", reason="jonctions Windows")
def test_jonction_refusee(env):
    reglages, racine, dehors = env
    lien = racine / "Raccourci"
    subprocess.run(["cmd", "/c", "mklink", "/J", str(lien), str(dehors)], check=True, capture_output=True)
    try:
        with pytest.raises(E.ErreurExcel) as exc:
            E.inspecter(reglages, {"chemin": "recette\\Raccourci\\Secret.xlsx"})
        assert exc.value.statut == 403 and "jonction" in str(exc.value)
        assert all("Secret" not in f["display"] for f in E.lister(reglages)["fichiers"])
    finally:
        os.rmdir(lien)


# -- archive et XML hostiles -------------------------------------------------------------------------------------

def test_dtd_et_entites_refusees(env):
    reglages, racine, _ = env
    xxe = ('<?xml version="1.0"?><!DOCTYPE x [<!ENTITY e SYSTEM "file:///C:/Windows/win.ini">]>'
           f'<sst xmlns="{X.NS_S}"><si><t>&e;</t></si></sst>')
    X.reporting(racine / "XXE.xlsx", extra={"xl/sharedStrings.xml": xxe})
    with pytest.raises(E.ErreurExcel) as exc:
        E.lire(reglages, {"chemin": "recette\\XXE.xlsx"}, [{"type": "table", "name": "Tableau_Perf", "sheet": "Performances"}])
    assert "DTD" in str(exc.value)


def test_bombe_de_decompression_limitee_pendant_la_lecture(env):
    reglages, racine, _ = env
    enorme = f'<?xml version="1.0"?><sst xmlns="{X.NS_S}"><si><t>' + "0" * (8 * 1024 * 1024) + "</t></si></sst>"
    X.reporting(racine / "Bombe.xlsx", extra={"xl/sharedStrings.xml": enorme})
    assert (racine / "Bombe.xlsx").stat().st_size < 200 * 1024   # petit fichier, gros contenu
    reglages.excel_partie_max = 2 * 1024 * 1024
    with pytest.raises(E.ErreurExcel) as exc:
        E.lire(reglages, {"chemin": "recette\\Bombe.xlsx"}, [{"type": "table", "name": "Tableau_Perf", "sheet": "Performances"}])
    assert exc.value.statut == 413


def test_taille_declaree_mensongere_sans_effet(env):
    """La limite porte sur les octets réellement lus : modifier la taille déclarée dans l'archive ne la contourne pas."""
    reglages, racine, _ = env
    X.reporting(racine / "Faux.xlsx", extra={"xl/sharedStrings.xml": f'<?xml version="1.0"?><sst xmlns="{X.NS_S}"><si><t>'
                                              + "1" * (3 * 1024 * 1024) + "</t></si></sst>"})
    brut = bytearray((racine / "Faux.xlsx").read_bytes())
    nom = b"xl/sharedStrings.xml"
    for marque in (b"PK\x01\x02", b"PK\x03\x04"):   # taille décompressée annoncée : 10 octets
        i = 0
        while (i := brut.find(marque, i)) != -1:
            decal = 24 if marque == b"PK\x01\x02" else 22
            lg = int.from_bytes(brut[i + (28 if marque == b"PK\x01\x02" else 26):i + (30 if marque == b"PK\x01\x02" else 28)], "little")
            debut_nom = i + (46 if marque == b"PK\x01\x02" else 30)
            if bytes(brut[debut_nom:debut_nom + lg]) == nom:
                brut[i + decal:i + decal + 4] = (10).to_bytes(4, "little")
            i += 4
    (racine / "Faux.xlsx").write_bytes(bytes(brut))
    reglages.excel_partie_max = 1024 * 1024
    with pytest.raises(E.ErreurExcel):
        E.lire(reglages, {"chemin": "recette\\Faux.xlsx"}, [{"type": "table", "name": "Tableau_Perf", "sheet": "Performances"}])


@pytest.mark.parametrize("contenu, message", [(b"\xd0\xcf\x11\xe0" + b"\0" * 600, "chiffré"), (b"PK\x03\x04pas une archive", "illisible"),
                                               (b"texte quelconque", "illisible")])
def test_fichiers_corrompus(env, contenu, message):
    reglages, racine, _ = env
    (racine / "Casse.xlsx").write_bytes(contenu)
    with pytest.raises(E.ErreurExcel) as exc:
        E.inspecter(reglages, {"chemin": "recette\\Casse.xlsx"})
    assert message in str(exc.value)


def test_relations_externes_jamais_suivies(env):
    reglages, racine, _ = env
    rels = (f'<?xml version="1.0"?><Relationships xmlns="{X.NS_PR}"><Relationship Id="rId1" Type="{X.RT}worksheet" Target="worksheets/sheet1.xml"/>'
            f'<Relationship Id="rId2" Type="{X.RT}worksheet" Target="worksheets/sheet2.xml"/><Relationship Id="rId3" Type="{X.RT}worksheet" Target="worksheets/sheet3.xml"/>'
            f'<Relationship Id="rId4" Type="{X.RT}styles" Target="styles.xml"/><Relationship Id="rId5" Type="{X.RT}theme" Target="theme/theme1.xml"/>'
            f'<Relationship Id="rId6" Type="{X.RT}sharedStrings" Target="sharedStrings.xml"/>'
            f'<Relationship Id="rId7" Type="{X.RT}externalLink" Target="file:///\\\\serveur\\partage\\autre.xlsx" TargetMode="External"/>'
            f'<Relationship Id="rId8" Type="{X.RT}worksheet" Target="../../../../Windows/win.ini"/></Relationships>')
    X.reporting(racine / "Externe.xlsx", extra={"xl/_rels/workbook.xml.rels": rels})
    ins = E.inspecter(reglages, {"chemin": "recette\\Externe.xlsx"})
    assert any("liaisons vers d'autres classeurs" in a for a in ins["avertissements"])
    noms = {o["name"]: o for o in ins["objets"]}
    assert noms["Nom_Externe"]["utilisable"] is False and "externe" in noms["Nom_Externe"]["motif"]


def test_fichier_modifie_pendant_la_lecture(env, monkeypatch):
    reglages, *_ = env
    vrai = os.stat

    def faux(p, *a, **k):
        st = vrai(p, *a, **k)
        if str(p).endswith(CLASSEUR):
            return os.stat_result((st.st_mode, st.st_ino, st.st_dev, st.st_nlink, st.st_uid, st.st_gid, st.st_size + 1,
                                   st.st_atime, st.st_mtime, st.st_ctime))
        return st
    monkeypatch.setattr(E.os, "stat", faux)
    with pytest.raises(E.ErreurExcel) as exc:
        E.inspecter(reglages, {"chemin": "recette\\" + CLASSEUR})
    assert exc.value.statut == 409


@pytest.mark.skipif(sys.platform != "win32", reason="verrou Windows")
def test_fichier_verrouille(env):
    import msvcrt
    reglages, racine, _ = env
    with open(racine / CLASSEUR, "r+b") as f:
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, (racine / CLASSEUR).stat().st_size)
        try:
            with pytest.raises(E.ErreurExcel) as exc:
                E.inspecter(reglages, {"chemin": "recette\\" + CLASSEUR})
            assert exc.value.statut in (403, 423)
        finally:
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, (racine / CLASSEUR).stat().st_size)


# -- objets détectés et valeurs ----------------------------------------------------------------------------------

def test_inspection_objets(env):
    reglages, *_ = env
    ins = E.inspecter(reglages, {"chemin": "recette\\" + CLASSEUR})
    o = {(x["type"], x["name"]): x for x in ins["objets"]}
    assert o[("table", "Tableau_Perf")]["detail"] == "A1:D5" and o[("chart", "Graphique_Perf")]["utilisable"]
    assert o[("name", "Plage_Locale")]["scope"] == "Performances"
    assert "dynamique" in o[("name", "Nom_Dynamique")]["motif"] and "discontinue" in o[("name", "Nom_Discontinu")]["motif"]
    assert ("name", "Nom_Cache") not in o
    assert len(ins["empreinte"]["sha256"]) == 64 and ins["avertissements"] == []


def test_tableau_typage_et_pourcentages(env):
    reglages, *_ = env
    r = lire1(reglages, {"type": "table", "name": "Tableau_Perf", "sheet": "Performances"})
    assert r["ok"], r
    t = r["objet"]
    assert [c["id"] for c in t["columns"]] == ["1", "2", "3", "4"] and [c["header"] for c in t["columns"]] == ["Fonds", "1M", "3M", "YTD"]
    a = t["rows"][0]
    assert a["label"] == "Fonds A"
    assert t["columns"][0]["scale"] == "none" and t["columns"][1]["scale"] == "percent"   # D2 : convention numérique exposée par colonne
    assert a["cells"][1] == {"k": "n", "v": 1.25, "fmt": {"kind": "percent", "decimals": 2}, "st": {"fontFamily": "Calibri", "fontSizePt": 11.0}}
    assert a["cells"][3]["v"] == 8.12 and a["cells"][3]["f"] == 1   # résultat de formule ENREGISTRÉ, jamais recalculé
    assert t["headerCells"][0]["st"]["background"] == "#1F4E79" and t["headerCells"][0]["st"]["bold"] is True
    assert a["cells"][0]["st"]["color"] == "#4472C4"   # couleur de thème (accent1) résolue


def test_erreurs_excel_bloomberg_et_formules_sans_resultat_refusees(env):
    """P12-28 : seule la formule SANS résultat enregistré (B5) reste bloquante ; l'erreur Excel B3 et le message Bloomberg B4
    sont désormais des données conservées telles quelles (voir test_p12_28_erreurs_cellules.py)."""
    reglages, *_ = env
    r = lire1(reglages, {"type": "table", "name": "Tableau_Erreurs", "sheet": "Erreurs"})
    assert r["ok"] is False
    assert {c["ref"]: c["probleme"] for c in r["cellules"]} == {"B5": "formule sans résultat enregistré"}
    assert "dernières données valides conservées" in r["erreur"]


def test_nom_defini_convention_entetes(env):
    reglages, racine, _ = env
    r = lire1(reglages, {"type": "name", "name": "Plage_Perf", "sheet": "Performances", "scope": None})
    assert r["ok"] and [c["id"] for c in r["objet"]["columns"]] == ["Fonds", "1M", "3M", "YTD"]
    loc = lire1(reglages, {"type": "name", "name": "Plage_Locale", "sheet": "Performances", "scope": "Performances"})
    assert loc["ok"] and len(loc["objet"]["columns"]) == 2
    for nom, motif in (("Nom_Dynamique", "dynamique"), ("Nom_Externe", "externe"), ("Nom_Discontinu", "discontinue")):
        x = lire1(reglages, {"type": "name", "name": nom, "sheet": "Performances", "scope": None})
        assert x["ok"] is False and motif in x["erreur"]
    feuille = {"name": "F", "cells": {"A1": ("s", "X"), "B1": ("s", "X"), "A2": ("n", 1), "B2": ("n", 2)}}
    X.ecrire_classeur(racine / "Doublons.xlsx", [feuille], noms=[("Plage", "F!$A$1:$B$2", None, False)])
    d = lire1(reglages, {"type": "name", "name": "Plage", "sheet": "F", "scope": None}, "recette\\Doublons.xlsx")
    assert d["ok"] is False and "uniques et non vides" in d["erreur"]


def test_graphique_series_dates_couleurs(env):
    reglages, *_ = env
    r = lire1(reglages, {"type": "chart", "name": "Graphique_Perf", "sheet": "Performances"})
    assert r["ok"], r
    g = r["objet"]
    assert g["chartType"] == "line" and g["xKind"] == "date"
    assert [s["name"] for s in g["series"]] == ["Fonds A", "Benchmark"]
    assert g["series"][0]["points"][0] == {"x": "2023-12-31", "y": 100.0} and g["series"][0]["color"] == "#1F4E79"
    assert g["style"]["title"] == "Performance cumulée" and g["style"]["legendPosition"] == "bottom"
    p = lire1(reglages, {"type": "chart", "name": "Graphique_Alloc", "sheet": "Allocation"})["objet"]
    assert p["chartType"] == "pie" and [s["value"] for s in p["slices"]] == [45.0, 35.0, 20.0]
    assert p["slices"][0]["color"] == "#4472C4" and p["style"]["dataLabels"]["content"] == "percent"


def test_graphique_combine_axe_secondaire_et_refus(env):
    reglages, racine, _ = env
    cel = {"A1": ("s", "Cat"), "B1": ("s", "S1"), "C1": ("s", "S2")}
    for i in range(2, 6):
        cel[f"A{i}"], cel[f"B{i}"], cel[f"C{i}"] = ("s", f"T{i}"), ("n", i), ("n", 0.01 * i, 1)
    ser = lambda col: {"name_ref": f"F!${col}$1", "cat_ref": "F!$A$2:$A$5", "val_ref": f"F!${col}$2:${col}$5"}  # noqa: E731
    graphes = [{"name": "Combo", "type": "column", "plots": [{"type": "column", "series": [ser("B")]},
                                                             {"type": "line", "series": [ser("C")], "secondary": True}]},
               {"name": "Six", "type": "line", "series": [ser("B")] * 6},
               {"name": "Radar", "type": "radarChart", "series": [ser("B")]},
               {"name": "Double", "type": "line", "series": [ser("B")]}, {"name": "Double", "type": "line", "series": [ser("C")]},
               {"name": "TexteDansValeurs", "type": "line", "series": [{"name_ref": "F!$B$1", "cat_ref": "F!$A$2:$A$5", "val_ref": "F!$A$2:$A$5"}]}]
    X.ecrire_classeur(racine / "Graphes.xlsx", [{"name": "F", "cells": cel, "charts": graphes}])
    lu = E.lire(reglages, {"chemin": "recette\\Graphes.xlsx"}, [{"type": "chart", "name": n, "sheet": "F"}
                                                                for n in ("Combo", "Six", "Radar", "Double", "TexteDansValeurs")])["resultats"]
    combo = lu[0]["objet"]
    assert combo["chartType"] == "column" and combo["series"][1]["chartType"] == "line" and combo["series"][1]["axis"] == "secondary"
    assert combo["style"]["axisY2"]["format"]["kind"] == "percent" and combo["series"][1]["points"][0]["y"] == 2.0
    assert combo["series"][0]["scale"] == "plain" and combo["series"][1]["scale"] == "percent"   # D2
    assert "au plus 5" in lu[1]["erreur"] and "radar" in lu[2]["erreur"] and "en double" in lu[3]["erreur"]
    assert "texte dans une série" in lu[4]["erreur"]


def test_avertissement_recalcul_et_date1904(env):
    reglages, racine, _ = env
    X.ecrire_classeur(racine / "Recalc.xlsx", [{"name": "F", "cells": {"A1": ("s", "D"), "A2": ("n", 0, 2)},
                                                 "tables": [{"name": "T", "ref": "A1:A2", "columns": [(1, "D")]}]}],
                      recalcul=True, date1904=True)
    res = E.lire(reglages, {"chemin": "recette\\Recalc.xlsx"}, [{"type": "table", "name": "T", "sheet": "F"}])
    assert any("recalcul complet" in a for a in res["avertissements"])
    cellule = res["resultats"][0]["objet"]["rows"][0]["cells"][0]
    assert (cellule["k"], cellule["v"]) == ("d", "1904-01-01")


def test_macro_jamais_executee_xlsm_lu(env):
    reglages, *_ = env
    r = lire1(reglages, {"type": "table", "name": "Tableau_Perf", "sheet": "Performances"}, "recette\\Sous\\Copie.xlsm")
    assert r["ok"]


# -- contrat excelLink (Python) -----------------------------------------------------------------------------------

def _element_lie():
    return {"elementId": "el-1", "kind": "table", "layout": {"x": 0.1, "y": 0.1, "width": 0.3, "height": 0.2}, "bindings": [],
            "content": {"columns": [{"columnKey": "c1", "header": "A"}], "rows": [{"rowKey": "r1", "cells": {"c1": {"value": 1, "bindingId": None}}}]},
            "style": {"showHeader": False, "zebra": False},
            "excelLink": {"automationId": "axl-abc", "name": "Perf", "kind": "table",
                          "source": {"root": "recette", "path": "Sous/Copie.xlsm", "sheet": "F", "objectType": "table", "objectName": "T", "scope": None},
                          "keys": {"columns": [["1", "c1"]], "rows": [["A", "r1"]], "headerRow": None}, "lastRefresh": None}}


def test_contrat_liaison_excel():
    el = _element_lie()
    sortie = []
    projets.erreurs_liaison_excel(el, sortie.append)
    assert sortie == []
    for chemin, valeur, attendu in ((("source", "path"), "C:/x.xlsx", "chemin relatif"), (("source", "path"), "../x.xlsx", "chemin relatif"),
                                    (("kind",), "chart", "kind"), (("keys", "columns"), [["1", "zz"]], "clé TRAME inconnue"),
                                    (("automationId",), "x", "automationId")):
        e = json.loads(json.dumps(el))
        cible = e["excelLink"]
        for k in chemin[:-1]:
            cible = cible[k]
        cible[chemin[-1]] = valeur
        sortie = []
        projets.erreurs_liaison_excel(e, sortie.append)
        assert any(attendu in m for m in sortie), (chemin, sortie)
    e = json.loads(json.dumps(el))
    e["bindings"] = [{"bindingId": "b1", "role": "cell", "seriesId": "S", "universeId": "U"}]
    sortie = []
    projets.erreurs_liaison_excel(e, sortie.append)
    assert any("une seule source" in m for m in sortie)


def test_copie_renouvelle_identite_automatisation():
    projet = projets.vierge("P")
    projet["slides"][0]["elements"].append(_element_lie())
    assert not [m for m in projets.erreurs(projet) if "excelLink" in m]
    c = projets.copie(projet)
    assert c["slides"][0]["elements"][0]["excelLink"]["automationId"] != "axl-abc"
    projet["slides"][0]["elements"].append(dict(_element_lie(), elementId="el-2"))
    assert any("automation dupliqué" in m for m in projets.erreurs(projet))


# -- routes ------------------------------------------------------------------------------------------------------

def test_routes(env):
    reglages, *_ = env
    client = TestClient(trame_api.creer_app(reglages))
    assert client.get("/api/excel/fichiers").json()["actif"] is True
    r = client.post("/api/excel/inspecter", json={"source": {"chemin": "recette\\..\\dehors\\Secret.xlsx"}})
    assert r.status_code == 403
    r = client.post("/api/excel/lire", json={"source": {"root": "recette", "path": CLASSEUR},
                                             "objets": [{"type": "chart", "name": "Graphique_Perf", "sheet": "Performances"}]})
    assert r.status_code == 200 and r.json()["resultats"][0]["ok"]
    assert str(reglages.excel_racines["recette"]) not in r.text
    inactif = Settings(data_dir=reglages.data_dir)
    inactif.excel_racines = {}
    c2 = TestClient(trame_api.creer_app(inactif))
    assert c2.post("/api/excel/inspecter", json={"source": {"chemin": "recette\\x.xlsx"}}).status_code == 403
