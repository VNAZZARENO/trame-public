"""P10-18 correctif D11 — en-tête déclaré APRÈS un tri (arbitrage du 17/11 : la ligne déclarée en-tête reste en 1re
position, seules les autres lignes reprennent leur ordre initial). Vrai Workspace, moteur de formules, saisies au clavier.

A, B, C (valeurs 3, 1, 2) ; tri croissant → B, C, A ; « 1re ligne = en-tête (fixe) » sur B ; P12-02 : tri toujours actif, Désactiver le tri garde l'ordre.
Puis : Annuler / Rétablir, tris successifs, tri automatique, F5, désactivation de l'en-tête, déclaration avant tri ;
données, style et formules suivent leurs lignes.
"""
import os
from pathlib import Path

from test_calc_mode import trame  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_calc_valeur import saisir, table, valeur, vierge
from test_p10_d1_d2_d8_workspace import choisir, colonne, sous_menu_trier


def preuve(page, nom):
    if os.environ.get("TRAME_P10_PREUVES"):
        d = Path(os.environ["TRAME_P10_PREUVES"]) / "captures"
        d.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(d / f"{nom}.png"), animations="disabled")


def lignes(page, pid):
    """[(libellé, valeur, valeur de la formule)] dans l'ordre affiché (ligne vide exclue)."""
    t = table(page, pid)
    a, b, c = (x["columnKey"] for x in t["content"]["columns"][:3])
    return [(r["cells"][a]["value"], r["cells"][b]["value"], r["cells"][c]["value"]) for r in t["content"]["rows"] if r["cells"][a]["value"] != ""]


def entete(page, pid):
    return (table(page, pid)["content"].get("sort") or {}).get("headerRows")


def test_d11_entete_declare_apres_tri(app):  # noqa: F811
    page, pid = vierge(app)
    for r, (nom, v) in enumerate((("A", "3"), ("B", "1"), ("C", "2")), start=1):
        saisir(page, r, 1, nom); saisir(page, r, 2, v); saisir(page, r, 3, f"=B{r}*10")
    from test_calc_valeur import td
    td(page, 1, 1).click(); page.keyboard.press("Control+b")            # style de la ligne A
    save(page, pid)
    cle = {r["cells"][table(page, pid)["content"]["columns"][0]["columnKey"]]["value"]: r["rowKey"] for r in table(page, pid)["content"]["rows"]}
    A, B, C = [("A", 3, 30), ("B", 1, 10), ("C", 2, 20)]
    choisir(page, 1, 2, "Tri croissant"); save(page, pid)
    assert lignes(page, pid) == [B, C, A]
    choisir(page, 1, 2, "1re ligne = en-tête (fixe)", role="menuitemcheckbox"); save(page, pid)
    assert entete(page, pid) == [cle["B"]] and lignes(page, pid) == [B, C, A]      # déclaration APRÈS le tri : aucune ligne ne bouge
    page.keyboard.press("Control+z"); save(page, pid)
    assert entete(page, pid) is None and lignes(page, pid) == [B, C, A]
    page.keyboard.press("Control+y"); save(page, pid)
    assert entete(page, pid) == [cle["B"]]
    choisir(page, 2, 2, "Tri décroissant"); save(page, pid)                        # P12-02 : tri actif, la ligne déclarée reste en 1re position
    assert lignes(page, pid) == [B, A, C] and table(page, pid)["style"]["cellStyles"][cle["A"]]
    assert [valeur(page, pid, r, 3)["formula"]["expr"] for r in (1, 2, 3)] == ["=B1*10", "=B2*10", "=B3*10"]
    page.keyboard.press("Control+z"); save(page, pid)
    assert lignes(page, pid) == [B, C, A]
    page.keyboard.press("Control+y"); save(page, pid)
    assert lignes(page, pid) == [B, A, C]
    choisir(page, 2, 2, "Tri croissant"); save(page, pid)                          # tris successifs : en-tête fixe
    assert lignes(page, pid) == [B, C, A]
    page.reload(); page.wait_for_selector(".dm-workspace-slide table")             # F5 : en-tête et tri conservés
    sous = sous_menu_trier(page, 2, 2)
    assert sous.get_by_role("menuitemcheckbox", name="1re ligne = en-tête (fixe)").get_attribute("aria-checked") == "true"
    page.keyboard.press("Escape")
    choisir(page, 2, 2, "Désactiver le tri"); save(page, pid)                      # l'ordre actuel est conservé
    assert lignes(page, pid) == [B, C, A] and "auto" not in table(page, pid)["content"]["sort"]
    # désactivation de l'en-tête : aucune ligne déplacée ; le tri suivant porte alors sur toutes les lignes
    choisir(page, 1, 2, "1re ligne = en-tête (fixe)", role="menuitemcheckbox"); save(page, pid)
    assert lignes(page, pid) == [B, C, A] and entete(page, pid) is None
    choisir(page, 1, 2, "Tri décroissant"); save(page, pid)
    assert lignes(page, pid) == [A, C, B]
    choisir(page, 1, 2, "Désactiver le tri"); save(page, pid)
    assert lignes(page, pid) == [A, C, B]                                          # jamais d'ordre initial restauré
    # déclaration AVANT le tri : la 1re ligne (ici A) reste en place
    choisir(page, 1, 2, "1re ligne = en-tête (fixe)", role="menuitemcheckbox")
    choisir(page, 2, 2, "Tri croissant"); save(page, pid)
    assert lignes(page, pid) == [A, B, C]
    choisir(page, 2, 2, "Tri décroissant"); save(page, pid)
    assert lignes(page, pid) == [A, C, B]
    assert [valeur(page, pid, r, 3)["value"] for r in (1, 2, 3)] == [30, 20, 10]   # formules sur leurs lignes
