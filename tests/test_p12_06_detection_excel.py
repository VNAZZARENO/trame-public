"""P12-06 : détecter un tableau ou un graphique enregistré sans fermer Excel.

Classeurs synthétiques uniquement. TRAME ne fait que les lire. La logique V232 est rejouée
sur les mêmes octets pour les cas où elle ratait un objet pourtant présent.
"""
from __future__ import annotations

import hashlib
import io
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import excel_synthetique as X  # noqa: E402

from config import Settings  # noqa: E402
from trame import excel_source as E  # noqa: E402

RACINE_DEPOT = Path(__file__).resolve().parents[1]


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def reglages(racine: Path) -> Settings:
    s = Settings(data_dir=racine / "data")
    s.excel_racines = {"banc": str(racine)}
    return s


def classeur(chemin: Path, tables, charts=(), noms=(), cellules=None):
    cel = cellules or {"A1": ("s", "Lib"), "B1": ("s", "Val"), "A2": ("s", "A"), "B2": ("n", 1), "A3": ("s", "B"), "B3": ("n", 2)}
    X.ecrire_classeur(chemin, [{"name": "FEUILLET", "cells": cel, "tables": tables, "charts": list(charts)}], noms=noms)


def display_name(chemin: Path, affiche: str):
    """Écarte displayName du name, comme Excel peut le faire tant que le classeur reste ouvert."""
    import re
    brut = chemin.read_bytes()
    entree = zipfile.ZipFile(io.BytesIO(brut))
    sortie = io.BytesIO()
    with zipfile.ZipFile(sortie, "w") as z:
        for info in entree.infolist():
            data = entree.read(info.filename)
            if info.filename.startswith("xl/tables/table") and b"displayName=" in data:
                data = re.sub(br'displayName="[^"]*"', f'displayName="{affiche}"'.encode("ascii"), data, count=1)
            z.writestr(info, data)
    chemin.write_bytes(sortie.getvalue())


TABLE = [{"name": "TE555555T", "ref": "A1:B3", "columns": [(1, "Lib"), (2, "Val")]}]
CHART = [{"name": "TEST", "type": "column", "title": "Titre", "series": [
    {"name": "Val", "cat_ref": "FEUILLET!$A$2:$A$3", "val_ref": "FEUILLET!$B$2:$B$3"}]}]


def test_v232_rate_le_nom_interne_v233_le_lit(tmp_path):
    p = tmp_path / "ouvert.xlsx"
    classeur(p, TABLE, CHART)
    display_name(p, "TE555555T_")
    avant = sha(p)
    r = reglages(tmp_path)
    ins = E.inspecter(r, {"chemin": str(p)})
    tables = [o for o in ins["objets"] if o["type"] == "table"]
    assert tables[0]["name"] == "TE555555T_" and "TE555555T" in tables[0]["alias"]
    # V232 ne comparait que displayName : le nom montré par Excel (attribut name) était introuvable.
    assert not any(o["name"] == "TE555555T" and o["type"] == "table" for o in ins["objets"])
    lu = E.lire(r, {"chemin": str(p)}, [
        {"type": "table", "name": "TE555555T", "sheet": "FEUILLET"},
        {"type": "table", "name": "te555555t_", "sheet": "FEUILLET"},
        {"type": "chart", "name": "test", "sheet": "FEUILLET"},
    ])
    assert all(x["ok"] for x in lu["resultats"]), lu["resultats"]
    assert lu["resultats"][0]["objet"]["rows"][0]["cells"][1]["v"] == 1
    assert sha(p) == avant


def test_nom_defini_miroir_n_apparait_qu_une_fois(tmp_path):
    p = tmp_path / "miroir.xlsx"
    classeur(p, TABLE, noms=[("TE555555T", "FEUILLET!$A$1:$B$3", None, False),
                             ("AUTRE_PLAGE", "FEUILLET!$B$1:$B$3", None, False)])
    avant = sha(p)
    ins = E.inspecter(reglages(tmp_path), {"chemin": str(p)})
    noms = [(o["type"], o["name"]) for o in ins["objets"]]
    assert ("table", "TE555555T") in noms
    assert ("name", "TE555555T") not in noms
    assert ("name", "AUTRE_PLAGE") in noms
    assert sha(p) == avant


def test_choix_objet_v232_contre_v233():
    r = subprocess.run(["node", str(RACINE_DEPOT / "tests" / "p12_06_choix_objet.js"), str(RACINE_DEPOT)],
                       capture_output=True, text=True, timeout=30)
    assert r.returncode == 0, r.stdout + r.stderr


def test_verrou_exclusif_erreur_explicite_sans_donnee(tmp_path):
    p = tmp_path / "verrou.xlsx"
    classeur(p, TABLE)
    avant = sha(p)
    if sys.platform != "win32":
        pytest.skip("verrou Windows")
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    # lecture-écriture, aucun partage : comme un enregistrement exclusif
    h = k32.CreateFileW(str(p), 0x80000000 | 0x40000000, 0, None, 3, 0x80, None)
    assert h not in (None, wintypes.HANDLE(-1).value)
    try:
        with pytest.raises(E.ErreurExcel) as exc:
            E.inspecter(reglages(tmp_path), {"chemin": str(p)})
        assert exc.value.statut == 423
        assert "verrouill" in str(exc.value).lower()
    finally:
        k32.CloseHandle(h)
    assert sha(p) == avant


def test_partage_lecture_excel_n_empeche_pas_la_lecture(tmp_path):
    """Un détenteur qui partage la lecture (Excel laisse le fichier ouvert) ne doit pas bloquer TRAME."""
    p = tmp_path / "partage.xlsx"
    classeur(p, TABLE, CHART)
    avant = sha(p)
    if sys.platform != "win32":
        pytest.skip("partage Windows")
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    h = k32.CreateFileW(str(p), 0x80000000 | 0x40000000, 1, None, 3, 0x80, None)  # FILE_SHARE_READ seulement
    assert h not in (None, wintypes.HANDLE(-1).value)
    try:
        ins = E.inspecter(reglages(tmp_path), {"chemin": str(p)})
        assert any(o["type"] == "table" and o["name"] == "TE555555T" for o in ins["objets"])
        assert any(o["type"] == "chart" and o["name"] == "TEST" for o in ins["objets"])
    finally:
        k32.CloseHandle(h)
    assert sha(p) == avant


def test_suppression_explicite_et_fichier_inchange(tmp_path):
    p = tmp_path / "suppr.xlsx"
    classeur(p, TABLE)
    avant = sha(p)
    r = E.lire(reglages(tmp_path), {"chemin": str(p)}, [{"type": "chart", "name": "TEST", "sheet": "FEUILLET"}])
    assert r["resultats"][0]["ok"] is False
    assert "introuvable" in r["resultats"][0]["erreur"]
    assert sha(p) == avant


def _excel_libre():
    import psutil
    return {p.pid for p in psutil.process_iter(["name"]) if (p.info["name"] or "").lower() == "excel.exe"}


def instance_excel_independante(pid, avant_pids):
    """Vrai seulement si ce processus n'existait pas avant le banc."""
    return pid not in avant_pids


def relacher_excel(excel, pid, avant_pids, possede, classeurs=()):
    """Ferme uniquement l'instance créée par le banc. Une instance déjà ouverte n'est ni fermée ni modifiée."""
    if not possede or excel is None or pid in avant_pids:
        return False
    for livre in classeurs:
        try:
            if livre is not None:
                livre.Close(SaveChanges=False)
        except Exception:
            pass
    try:
        excel.Quit()
    except Exception:
        pass
    return True


def test_instance_preexistante_nest_pas_fermee():
    class Faux:
        def __init__(self):
            self.quitte = 0
            self.fermes = 0

        def Quit(self):
            self.quitte += 1

    class Classeur:
        def __init__(self, faux):
            self.faux = faux

        def Close(self, SaveChanges=False):
            self.faux.fermes += 1

    connu = Faux()
    assert relacher_excel(connu, 17692, {17692}, False, (Classeur(connu),)) is False
    assert relacher_excel(connu, 17692, {17692}, True, (Classeur(connu),)) is False
    assert connu.quitte == 0 and connu.fermes == 0
    neuf = Faux()
    assert instance_excel_independante(50, {17692}) is True
    assert relacher_excel(neuf, 50, {17692}, True, ()) is True
    assert neuf.quitte == 1


def test_portee_exacte_et_plages_distinctes(tmp_path):
    p = tmp_path / "portee.xlsx"
    cel = {"A1": ("s", "Lib"), "B1": ("s", "Val"), "A2": ("s", "A"), "B2": ("n", 1), "A3": ("s", "B"), "B3": ("n", 2),
           "D1": ("s", "Lib"), "E1": ("s", "Val"), "D2": ("s", "X"), "E2": ("n", 9), "D3": ("s", "Y"), "E3": ("n", 8)}
    X.ecrire_classeur(p, [{"name": "FEUILLET", "cells": cel}], noms=[
        ("TEST", "FEUILLET!$A$1:$B$3", None, False),
        ("TEST", "FEUILLET!$D$1:$E$3", "FEUILLET", False),
    ])
    r = reglages(tmp_path)
    avant = sha(p)
    flou = E.lire(r, {"chemin": str(p)}, [{"type": "name", "name": "TEST", "sheet": "FEUILLET"}])
    assert flou["resultats"][0]["ok"] is False and "ambigu" in flou["resultats"][0]["erreur"]
    local = E.lire(r, {"chemin": str(p)}, [{"type": "name", "name": "TEST", "sheet": "FEUILLET", "scope": "FEUILLET"}])
    assert local["resultats"][0]["ok"] and local["resultats"][0]["objet"]["rows"][0]["label"] == "X"
    commun = E.lire(r, {"chemin": str(p)}, [{"type": "name", "name": "TEST", "sheet": "FEUILLET", "scope": None}])
    assert commun["resultats"][0]["ok"] and commun["resultats"][0]["objet"]["rows"][0]["label"] == "A"
    assert sha(p) == avant


def test_homonyme_plages_differentes(tmp_path):
    p = tmp_path / "homo.xlsx"
    classeur(p, TABLE, noms=[("TE555555T", "FEUILLET!$B$1:$B$3", None, False)])
    avant = sha(p)
    ins = E.inspecter(reglages(tmp_path), {"chemin": str(p)})
    par_type = {o["type"]: o for o in ins["objets"] if o["name"] == "TE555555T"}
    assert set(par_type) == {"table", "name"}
    assert par_type["table"]["detail"] != par_type["name"]["detail"]
    assert sha(p) == avant


@pytest.mark.skipif(sys.platform != "win32", reason="Excel Windows")
def test_excel_reel_ouvert_detection_sans_fermeture(tmp_path):
    import pythoncom
    import win32com.client
    import win32process
    avant_pids = _excel_libre()
    pythoncom.CoInitialize()
    excel = win32com.client.DispatchEx("Excel.Application")
    pid = win32process.GetWindowThreadProcessId(int(excel.Hwnd))[1]
    possede = False
    p = tmp_path / "synthese.xlsx"
    wb = sh = lo = chart = wb2 = None
    if not instance_excel_independante(pid, avant_pids):
        excel = None
        pythoncom.CoUninitialize()
        pytest.skip("instance Excel non indépendante")
    possede = True
    excel.DisplayAlerts = False
    excel.Visible = False
    try:
        wb = excel.Workbooks.Add()
        sh = wb.Worksheets(1)
        sh.Name = "FEUILLET"
        sh.Range("A1:B3").Value2 = (("Lib", "Val"), ("A", 1), ("B", 2))
        lo = sh.ListObjects.Add(1, sh.Range("A1:B3"), None, 1)
        lo.Name = "TE555555T"
        chart = sh.Shapes.AddChart2(240, 51).Chart
        chart.SetSourceData(sh.Range("A1:B3"))
        chart.Parent.Name = "TEST"
        wb.SaveAs(str(p), FileFormat=51)
        r = reglages(tmp_path)
        ins = E.inspecter(r, {"chemin": str(p)})
        assert {o["name"] for o in ins["objets"] if o["type"] == "table"} == {"TE555555T"}
        assert {o["name"] for o in ins["objets"] if o["type"] == "chart"} == {"TEST"}
        empreinte = sha(p)
        sh.Range("B2").Value2 = 999   # non enregistré : TRAME doit garder la valeur sauvée
        lu = E.lire(r, {"chemin": str(p)}, [{"type": "table", "name": "TE555555T", "sheet": "FEUILLET"}])
        assert lu["resultats"][0]["ok"] and lu["resultats"][0]["objet"]["rows"][0]["cells"][1]["v"] == 1
        assert sha(p) == empreinte
        sh.Range("B2").Value2 = 7
        lo.Name = "TE_REN"
        chart.Parent.Name = "TEST_REN"
        sh.Range("A4").Value2 = "C"
        sh.Range("B4").Value2 = 3
        lo.Resize(sh.Range("A1:B4"))
        wb.Save()
        lu2 = E.lire(r, {"chemin": str(p)}, [
            {"type": "table", "name": "TE_REN", "sheet": "FEUILLET"},
            {"type": "chart", "name": "TEST_REN", "sheet": "FEUILLET"},
            {"type": "table", "name": "TE555555T", "sheet": "FEUILLET"},
        ])
        assert lu2["resultats"][0]["ok"] and lu2["resultats"][0]["objet"]["rows"][-1]["cells"][1]["v"] == 3
        assert lu2["resultats"][1]["ok"] and lu2["resultats"][1]["objet"]["name"] == "TEST_REN"
        assert lu2["resultats"][2]["ok"] is False and "introuvable" in lu2["resultats"][2]["erreur"]
        chart.Parent.Delete()
        wb.Save()
        lu3 = E.lire(r, {"chemin": str(p)}, [{"type": "chart", "name": "TEST_REN", "sheet": "FEUILLET"}])
        assert lu3["resultats"][0]["ok"] is False
        # plusieurs classeurs : un second fichier homonyme ne masque pas le premier
        p2 = tmp_path / "autre.xlsx"
        wb2 = excel.Workbooks.Add()
        try:
            wb2.Worksheets(1).Range("A1:B2").Value2 = (("Lib", "Val"), ("Z", 9))
            t2 = wb2.Worksheets(1).ListObjects.Add(1, wb2.Worksheets(1).Range("A1:B2"), None, 1)
            t2.Name = "TE_REN"
            wb2.SaveAs(str(p2), FileFormat=51)
            ins2 = E.inspecter(r, {"chemin": str(p2)})
            assert any(o["name"] == "TE_REN" and o["type"] == "table" for o in ins2["objets"])
            encore = E.inspecter(r, {"chemin": str(p)})
            assert any(o["name"] == "TE_REN" and o["sheet"] == "FEUILLET" for o in encore["objets"])
        finally:
            try:
                wb2.Close(SaveChanges=False)
            except Exception:
                pass
            wb2 = None
    finally:
        ferme = relacher_excel(excel, pid, avant_pids, possede, (wb2, wb))
        wb = wb2 = sh = lo = chart = None
        excel = None
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass
        if ferme:
            import time
            for _ in range(40):
                if pid not in _excel_libre():
                    break
                time.sleep(0.1)
            else:
                if pid not in avant_pids and pid in _excel_libre():
                    import ctypes
                    handle = ctypes.windll.kernel32.OpenProcess(1, False, pid)
                    if handle:
                        ctypes.windll.kernel32.TerminateProcess(handle, 1)
                        ctypes.windll.kernel32.CloseHandle(handle)
                    time.sleep(0.3)
            assert pid not in avant_pids and pid not in _excel_libre()
