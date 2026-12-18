"""P12-28 : VRAIES erreurs Excel produites par un Excel réel (instance DÉDIÉE, classeur SYNTHÉTIQUE), classeur ouvert puis fermé.

Aucun fichier de production, aucun Bloomberg. L'instance Excel est créée par ce test (DispatchEx) ; une instance déjà ouverte par
l'utilisateur ou une autre session n'est jamais ni utilisée ni fermée (comparaison des PID avant / après, comme P12-06).
Excel évalue de VRAIES formules : #DIV/0!, #N/A, #VALEUR!, #REF!, #NOMBRE!, #NOM?, #NUL!. TRAME lit seulement le fichier enregistré."""
import sys
import time

import pytest

from config import Settings
from trame import excel_source as E
from test_p12_06_detection_excel import _excel_libre, instance_excel_independante, relacher_excel, sha

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Excel Windows")

FORMULES = {  # cellule → (formule anglaise, code stocké dans le fichier)
    "B2": ("=1/0", "#DIV/0!"), "B3": ("=NA()", "#N/A"), "B4": ('=VALUE("abc")', "#VALUE!"), "B5": ('=INDIRECT("ZZ0")', "#REF!"),
    "B6": ("=SQRT(-1)", "#NUM!"), "B7": ("=NOMINCONNU+1", "#NAME?"), "B8": ("=A2 A3", "#NULL!"),
}


def lire(reglages, chemin, objet="T_REEL", feuille="F"):
    return E.lire(reglages, {"chemin": str(chemin)}, [{"type": "table", "name": objet, "sheet": feuille}])["resultats"][0]


def test_vraies_erreurs_excel_classeur_ouvert_puis_ferme(tmp_path):
    import pythoncom
    import win32com.client
    import win32process
    avant_pids = _excel_libre()
    pythoncom.CoInitialize()
    excel = win32com.client.DispatchEx("Excel.Application")
    pid = win32process.GetWindowThreadProcessId(int(excel.Hwnd))[1]
    if not instance_excel_independante(pid, avant_pids):
        excel = None
        pythoncom.CoUninitialize()
        pytest.skip("instance Excel non indépendante")
    excel.DisplayAlerts = False
    excel.Visible = False
    reglages = Settings(data_dir=tmp_path / "data")
    reglages.excel_racines = {"recette": str(tmp_path)}
    p = tmp_path / "reel.xlsx"
    wb = sh = lo = None
    try:
        wb = excel.Workbooks.Add()
        sh = wb.Worksheets(1)
        sh.Name = "F"
        sh.Range("A1:C1").Value2 = ("Fonds", "Valeur", "Niveau")
        for i in range(2, 9):
            sh.Cells(i, 1).Value2 = f"Fonds {i - 1}"
            sh.Cells(i, 3).Value2 = 100.0 + i
        for ref, (formule, _) in FORMULES.items():
            sh.Range(ref).Formula = formule
        sh.Range("B9").Value2 = 12.5
        sh.Range("A9").Value2 = "Fonds 8"
        sh.Range("C9").Value2 = 109.0
        sh.Range("B9").NumberFormat = "0.00"
        lo = sh.ListObjects.Add(1, sh.Range("A1:C9"), None, 1)
        lo.Name = "T_REEL"
        wb.SaveAs(str(p), FileFormat=51)
        empreinte = sha(p)

        # classeur OUVERT dans Excel : TRAME lit la dernière version enregistrée, erreurs typées comprises
        r = lire(reglages, p)
        assert r["ok"], r
        o = r["objet"]
        codes = {e["ref"]: e["code"] for e in o["cellErrors"]}
        assert codes == {ref: code for ref, (_, code) in FORMULES.items()}, codes
        assert all(o["rows"][i]["cells"][1]["k"] == "e" for i in range(7))
        assert o["rows"][7]["cells"][1] == {**o["rows"][7]["cells"][1], "k": "n", "v": 12.5}          # valeur valide voisine intacte
        assert [c["v"] for c in (row["cells"][2] for row in o["rows"])] == [102.0 + k for k in range(8)]   # colonne Niveau intacte
        assert o["cellErrorCount"] == 7 and "7 cellule(s) en erreur Excel" in o["warnings"][0]
        assert sha(p) == empreinte                                                                       # TRAME lit sans écrire

        # erreur → valeur valide dans Excel ; la valeur non enregistrée n'est pas lue (dernière version enregistrée)
        sh.Range("B2").Value2 = 321.5
        r2 = lire(reglages, p)
        assert r2["objet"]["rows"][0]["cells"][1]["k"] == "e" and r2["objet"]["rows"][0]["cells"][1]["v"] == "#DIV/0!"
        wb.Save()
        r3 = lire(reglages, p)["objet"]
        assert r3["rows"][0]["cells"][1]["k"] == "n" and r3["rows"][0]["cells"][1]["v"] == 321.5
        assert r3["cellErrorCount"] == 6 and "B2" not in {e["ref"] for e in r3["cellErrors"]}
        # valeur valide → erreur
        sh.Range("B9").Formula = "=1/0"
        wb.Save()
        r4 = lire(reglages, p)["objet"]
        assert r4["rows"][7]["cells"][1]["k"] == "e" and r4["rows"][7]["cells"][1]["v"] == "#DIV/0!" and r4["cellErrorCount"] == 7
        assert r4["signature"] != r3["signature"]
        # erreur → autre erreur
        sh.Range("B9").Formula = "=NA()"
        wb.Save()
        assert lire(reglages, p)["objet"]["rows"][7]["cells"][1]["v"] == "#N/A"
    finally:
        # classeur FERMÉ : même résultat depuis le fichier seul
        try:
            if wb is not None:
                wb.Save()
        except Exception:
            pass
        ferme = relacher_excel(excel, pid, avant_pids, True, (wb,))
        wb = sh = lo = None
        excel = None
        try:
            pythoncom.CoUninitialize()
        except Exception:
            pass
        if ferme:
            import gc
            gc.collect()
            for _ in range(150):
                if pid not in _excel_libre():
                    break
                time.sleep(0.1)
            else:   # dernier recours, UNIQUEMENT pour le processus créé par ce test (absent avant le banc)
                if pid not in avant_pids and pid in _excel_libre():
                    import ctypes
                    handle = ctypes.windll.kernel32.OpenProcess(1, False, pid)
                    if handle:
                        ctypes.windll.kernel32.TerminateProcess(handle, 1)
                        ctypes.windll.kernel32.CloseHandle(handle)
    ferme_lu = lire(reglages, p)
    assert ferme_lu["ok"] and ferme_lu["objet"]["rows"][7]["cells"][1]["v"] == "#N/A" and ferme_lu["objet"]["cellErrorCount"] == 7
    assert pid in avant_pids or pid not in _excel_libre()
