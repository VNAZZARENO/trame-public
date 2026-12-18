"""P10-18 correctifs D1 / D2 / D8 dans le VRAI Workspace (serveur Trame réel, moteur de formules, saisies au clavier).

D1 : en-tête saisi en 1re ligne (indiscernable d'une donnée) : refus explicite avec indication, puis case « 1re ligne =
     en-tête (fixe) » (content.sort.headerRows) : en-tête fixe au tri ; tableau sans en-tête : toutes les lignes triées.
D2 : tri automatique Aucun / Croissant / Décroissant dans le sous-menu Trier (tri immédiat, changement de sens et de
     colonne, désactivation sans mouvement, Annuler le tri qui coupe la règle, règle invalide, sélection ambiguë, F5).
D8 : plage devenue discontinue (SOMME réécrite en plages d'une ligne), références relatives / absolues / mixtes, texte
     littéral, fonction imbriquée refusée sans mutation, recalcul après modification, Annuler le tri, Annuler / Rétablir, F5.
"""
import os
import re
from pathlib import Path

from playwright.sync_api import expect

from test_calc_mode import trame  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_calc_valeur import td, table, valeur, vierge, saisir

MENU = ".dm-workspace-menu:not(.dm-anim-sortie):not(.dm-workspace-menu--sub)"
SOUS = ".dm-workspace-menu--sub"


def preuve(page, nom):
    if os.environ.get("TRAME_P10_PREUVES"):
        d = Path(os.environ["TRAME_P10_PREUVES"]) / "captures"
        d.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(d / f"{nom}.png"), animations="disabled")


def sous_menu_trier(page, r, c, plage=None):
    td(page, r, c).click()
    if plage:
        td(page, *plage).click(modifiers=["Shift"])
    td(page, r, c).click(button="right")
    expect(page.locator(MENU)).to_be_visible()
    page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True).hover()
    return page.locator(SOUS)


# P12-02 : un seul tri, toujours actif. Anciens libellés du tri automatique → libellés du menu unique (rôle indifférent :
# sens = menuitemradio, « Désactiver le tri » = menuitem, en-tête = menuitemcheckbox).
ALIAS = {"Croissant": "Tri croissant", "Décroissant": "Tri décroissant", "Aucun": "Désactiver le tri"}


def entree(sous, libelle):
    libelle = ALIAS.get(libelle, libelle)
    return sous.locator("[role^=menuitem]", has=sous.page.locator(".dm-workspace-menu__label", has_text=re.compile("^" + re.escape(libelle))))


def choisir(page, r, c, libelle, role="menuitem"):
    entree(sous_menu_trier(page, r, c), libelle).click()


def colonne(page, pid, c, n=4):
    return [valeur(page, pid, r, c)["value"] for r in range(1, n + 1)]


def regle(page, pid):
    return (table(page, pid)["content"].get("sort") or {}).get("auto")


def toast(page):
    return page.locator(".dm-workspace-toast").last


def test_d1_d2_entete_declare_tri_automatique_complet(app):  # noqa: F811
    page, pid = vierge(app)
    for r, ligne in enumerate((("Indice", "Perf", "Poids"), ("CAC 40", "2", "30"), ("Nasdaq", "8", "10"), ("MSCI World", "4", "20")), start=1):
        for c, v in enumerate(ligne, start=1):
            saisir(page, r, c, v)
    td(page, 2, 1).click(); page.keyboard.press("Control+b")          # style de la ligne CAC 40 : doit la suivre
    t0 = table(page, pid) if save(page, pid) else None
    # D1 : sans déclaration, l'en-tête est une donnée texte : refus explicite, indication de la case, rien modifié
    choisir(page, 2, 2, "Tri décroissant")
    expect(toast(page)).to_contain_text("mélange textes et nombres")
    expect(toast(page)).to_contain_text("1re ligne = en-tête (fixe)")
    save(page, pid)
    assert table(page, pid) == t0
    preuve(page, "P10-18_D1_1_refus_avec_indication")
    page.keyboard.press("Escape")
    choisir(page, 2, 2, "1re ligne = en-tête (fixe)", role="menuitemcheckbox")
    choisir(page, 2, 2, "Tri décroissant")
    save(page, pid)
    assert colonne(page, pid, 1) == ["Indice", "Nasdaq", "MSCI World", "CAC 40"]
    assert table(page, pid)["content"]["sort"]["headerRows"] == [t0["content"]["rows"][0]["rowKey"]]
    preuve(page, "P10-18_D1_2_tri_decroissant_entete_fixe")
    choisir(page, 3, 2, "Tri croissant")
    save(page, pid)
    assert colonne(page, pid, 1) == ["Indice", "CAC 40", "MSCI World", "Nasdaq"]
    cac = next(r for r in t0["content"]["rows"] if r["cells"][t0["content"]["columns"][0]["columnKey"]]["value"] == "CAC 40")["rowKey"]
    assert table(page, pid)["content"]["rows"][1]["rowKey"] == cac and table(page, pid)["style"]["cellStyles"][cac]
    page.keyboard.press("Control+z"); save(page, pid)
    assert colonne(page, pid, 1) == ["Indice", "Nasdaq", "MSCI World", "CAC 40"]
    page.keyboard.press("Control+y"); save(page, pid)
    assert colonne(page, pid, 1) == ["Indice", "CAC 40", "MSCI World", "Nasdaq"]
    # F5 : en-tête déclaré et tri conservés ; « Désactiver le tri » (P12-02) garde l'ordre ACTUEL, sans restauration
    page.reload(); page.wait_for_selector(".dm-workspace-slide table")
    sous = sous_menu_trier(page, 2, 2)
    expect(sous.get_by_role("menuitemcheckbox", name="1re ligne = en-tête (fixe)")).to_have_attribute("aria-checked", "true")
    expect(sous.get_by_role("menuitemradio", name="Tri croissant")).to_have_attribute("aria-checked", "true")
    preuve(page, "P10-18_D2_1_sous_menu_trier_reglage_automatique")
    entree(sous, "Désactiver le tri").click()
    save(page, pid)
    assert colonne(page, pid, 1) == ["Indice", "CAC 40", "MSCI World", "Nasdaq"] and regle(page, pid) is None
    # D2 : activation croissante sur Perf = tri immédiat + règle
    choisir(page, 2, 2, "Croissant", role="menuitemradio")
    save(page, pid)
    perf, poids = t0["content"]["columns"][1]["columnKey"], t0["content"]["columns"][2]["columnKey"]
    assert colonne(page, pid, 1) == ["Indice", "CAC 40", "MSCI World", "Nasdaq"] and regle(page, pid) == {"columnKey": perf, "direction": "asc"}
    # changement de sens
    choisir(page, 2, 2, "Décroissant", role="menuitemradio")
    save(page, pid)
    assert colonne(page, pid, 1) == ["Indice", "Nasdaq", "MSCI World", "CAC 40"] and regle(page, pid) == {"columnKey": perf, "direction": "desc"}
    # changement de colonne (Poids croissant : Nasdaq 10, MSCI 20, CAC 30)
    choisir(page, 2, 3, "Croissant", role="menuitemradio")
    save(page, pid)
    assert colonne(page, pid, 1) == ["Indice", "Nasdaq", "MSCI World", "CAC 40"] and regle(page, pid) == {"columnKey": poids, "direction": "asc"}
    expect(sous_menu_trier(page, 2, 3).locator(".dm-workspace-menu__note")).to_have_text(re.compile("^Tri actif : C · .* · croissant$"))
    page.keyboard.press("Escape")
    # P12-02 : « Tri croissant » est le tri actif (plus de tri ponctuel distinct) : la règle suit la colonne et le sens choisis
    choisir(page, 2, 2, "Tri croissant")
    save(page, pid)
    assert colonne(page, pid, 1) == ["Indice", "CAC 40", "MSCI World", "Nasdaq"] and regle(page, pid) == {"columnKey": perf, "direction": "asc"}
    # Annuler / Rétablir de l'activation
    choisir(page, 2, 2, "Décroissant", role="menuitemradio")
    page.keyboard.press("Control+z"); save(page, pid)
    assert colonne(page, pid, 1) == ["Indice", "CAC 40", "MSCI World", "Nasdaq"] and regle(page, pid) == {"columnKey": perf, "direction": "asc"}
    page.keyboard.press("Control+y"); save(page, pid)
    assert colonne(page, pid, 1) == ["Indice", "Nasdaq", "MSCI World", "CAC 40"] and regle(page, pid) == {"columnKey": perf, "direction": "desc"}
    # règle invalide (colonne mêlant textes et nombres) : refus, tableau et règle précédente conservés, aucun historique
    saisir(page, 3, 4, "x"); saisir(page, 4, 4, "5")
    t1 = table(page, pid) if save(page, pid) else None
    choisir(page, 3, 4, "Croissant", role="menuitemradio")
    expect(toast(page)).to_contain_text("tri précédent conservé")
    save(page, pid)
    assert table(page, pid) == t1
    page.keyboard.press("Escape"); page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z"); save(page, pid)                  # annule la DERNIÈRE SAISIE (5), pas un tri fantôme
    assert valeur(page, pid, 4, 4)["value"] in ("", None) and regle(page, pid) == {"columnKey": perf, "direction": "desc"}
    # sélection ambiguë (deux colonnes) : réglage et tri désactivés avec raison
    sous = sous_menu_trier(page, 2, 2, plage=(3, 3))
    for nom, role in (("Tri croissant", "menuitemradio"), ("Tri décroissant", "menuitemradio")):
        b = sous.get_by_role(role, name=re.compile("^" + nom))
        expect(b).to_be_disabled()
        assert "une seule colonne" in b.get_attribute("title")
    page.keyboard.press("Escape")
    # désactivation : aucune ligne déplacée ; F5 : réglages conservés
    avant = colonne(page, pid, 1)
    choisir(page, 2, 2, "Aucun", role="menuitemradio")
    save(page, pid)
    assert colonne(page, pid, 1) == avant and regle(page, pid) is None
    choisir(page, 2, 2, "Décroissant", role="menuitemradio")
    save(page, pid)
    page.reload(); page.wait_for_selector(".dm-workspace-slide table")
    expect(sous_menu_trier(page, 2, 2).get_by_role("menuitemradio", name=re.compile("^Tri décroissant"))).to_have_attribute("aria-checked", "true")
    page.keyboard.press("Escape")
    # « Désactiver le tri » : l'ordre actuel est conservé (jamais d'ordre initial restauré), règle retirée, en-tête déclaré conservé
    avant = colonne(page, pid, 1)
    choisir(page, 2, 2, "Désactiver le tri")
    expect(toast(page)).to_contain_text("Tri désactivé")
    save(page, pid)
    assert colonne(page, pid, 1) == avant == ["Indice", "Nasdaq", "MSCI World", "CAC 40"] and regle(page, pid) is None
    assert table(page, pid)["content"]["sort"]["headerRows"] == [t0["content"]["rows"][0]["rowKey"]]


def test_d1_tableau_sans_entete_toutes_lignes_triees(app):  # noqa: F811
    page, pid = vierge(app)
    for r, v in enumerate(("5", "1", "3", "2"), start=1):
        saisir(page, r, 1, v)
    choisir(page, 1, 1, "Tri croissant")
    save(page, pid)
    assert colonne(page, pid, 1) == [1, 2, 3, 5]
    assert "headerRows" not in table(page, pid)["content"]["sort"]


def test_d8_formules_plages_discontinues_absolues_texte_refus_undo_f5(app):  # noqa: F811
    page, pid = vierge(app)
    for r, v in enumerate(("2", "8", "4"), start=1):
        saisir(page, r, 1, v)
    saisir(page, 1, 2, "=SOMME(A1:A2)")         # CAC + Nasdaq : deviendra discontinue
    saisir(page, 2, 2, "=MOYENNE(A2:A3)")
    saisir(page, 3, 2, "=$A$1*10+A$2")          # absolue et mixte
    saisir(page, 1, 3, '=SI(A1>3;"A1";"B2")')   # textes littéraux jamais réécrits
    saisir(page, 2, 3, "=MIN(A1:A3)+MAX(A1:A3)+NB(A1:A3)")
    save(page, pid)
    t0 = table(page, pid)
    v0 = {r["rowKey"]: {k: c.get("value") for k, c in r["cells"].items()} for r in t0["content"]["rows"]}
    choisir(page, 1, 1, "Tri décroissant")      # 8, 4, 2, vide
    save(page, pid)
    t = table(page, pid)
    assert colonne(page, pid, 1) == [8, 4, 2, ""]
    exprs = [(valeur(page, pid, r, 2).get("formula") or {}).get("expr") for r in range(1, 5)]
    assert exprs == ["=MOYENNE(A1:A2)", "=$A$3*10+A$1", "=SOMME(A1:A1;A3:A3)", None]
    assert [(valeur(page, pid, r, 3).get("formula") or {}).get("expr") for r in (1, 3)] == ["=MIN(A1:A3)+MAX(A1:A3)+NB(A1:A3)", '=SI(A3>3;"A1";"B2")']
    v1 = {r["rowKey"]: {k: c.get("value") for k, c in r["cells"].items()} for r in t["content"]["rows"]}
    assert v1 == v0                              # chaque cellule logique garde exactement sa valeur
    preuve(page, "P10-18_D8_1_formules_apres_tri")
    # recalcul après modification d'une valeur (Nasdaq 8 -> 6) : chaque formule lit toujours les bonnes cellules
    saisir(page, 1, 1, "6")
    save(page, pid)
    assert [valeur(page, pid, r, 2)["value"] for r in (1, 2, 3)] == [5, 26, 8]   # MOYENNE(6;4), 2*10+6, SOMME(6;2)
    # fonction imbriquée sensible : refus sans mutation ni historique
    saisir(page, 4, 3, "=SOMME(SI(A1:A3>2;1;0))")
    t2 = table(page, pid) if save(page, pid) else None
    choisir(page, 1, 1, "Tri croissant")
    expect(toast(page)).to_contain_text("Tri refusé")
    save(page, pid)
    assert table(page, pid) == t2
    page.keyboard.press("Escape"); page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z"); save(page, pid)                     # annule la saisie de la formule, pas un tri
    assert valeur(page, pid, 4, 3).get("formula") is None
    # Annuler / Rétablir d'un tri avec formules, puis F5 et Désactiver le tri (P12-02 : ordre actuel conservé)
    choisir(page, 1, 1, "Tri croissant")
    save(page, pid)
    assert colonne(page, pid, 1) == [2, 4, 6, ""]
    page.keyboard.press("Control+z"); save(page, pid)
    assert colonne(page, pid, 1) == [6, 4, 2, ""]
    page.keyboard.press("Control+y"); save(page, pid)
    assert colonne(page, pid, 1) == [2, 4, 6, ""]
    page.reload(); page.wait_for_selector(".dm-workspace-slide table")
    choisir(page, 1, 1, "Désactiver le tri")
    save(page, pid)
    assert colonne(page, pid, 1) == [2, 4, 6, ""] and regle(page, pid) is None
    assert valeur(page, pid, 1, 2)["formula"]["expr"] == "=SOMME(A3:A3;A1:A1)"      # plage fractionnée suivant ses cellules logiques
    assert [valeur(page, pid, r, 2)["value"] for r in (1, 2, 3)] == [8, 26, 5]      # mêmes valeurs par cellule logique, ordre trié conservé
