"""P12-33 : outils communs aux tests de géométrie des tableaux Excel (vrai Workspace, classeurs .xlsx SYNTHÉTIQUES)."""
import os
from pathlib import Path

import test_phase5_sidebar_donnees as t5
from test_p10_d3_d4_d5_excel_workspace import attendre_statuts, ecrire_classeur

L = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
GEO = ("x", "y", "width", "height", "rotation")


def feuille(nl, nc, textes=None, delta=0.0, nom="Perf", table="T_Indices", autres=None):
    """nl lignes de données (+ en-tête) × nc colonnes ; `textes` : cellules imposées ({"C4": "texte" ou ("n", 1, style)})."""
    cel = {f"{L[c]}1": ("s", "Fonds" if c == 0 else f"Col {c}", 4) for c in range(nc)}
    for r in range(nl):
        cel[f"A{r + 2}"] = ("s", f"Fonds {r + 1}")
        for c in range(1, nc):
            cel[f"{L[c]}{r + 2}"] = ("n", 10 * (r + 1) + c + delta, 3)
    for ref, t in (textes or {}).items():
        cel[ref] = ("s", t) if isinstance(t, str) else t
    return {"name": nom, "cells": cel, "cols": [(1, nc, 14)], "heights": {r: 18 for r in range(1, nl + 2)},
            "tables": [{"name": table, "ref": f"A1:{L[nc - 1]}{nl + 1}", "columns": [(c + 1, "Fonds" if c == 0 else f"Col {c}") for c in range(nc)]}]}


def classeur(chemin, nl, nc, textes=None, delta=0.0):
    ecrire_classeur(chemin, [feuille(nl, nc, textes, delta)])


def noeud(eid):
    return f".dm-workspace-slide [data-dm-element-id='{eid}']"


def lire(pg, pid, eid):
    return t5.tableau(t5.enregistrer_et_lire(pg, pid), eid)


def ecran(pg, eid):
    """Mesures réelles à l'écran, en points de slide : cadre, tableau dessiné, police de la première cellule."""
    return pg.evaluate("""id => { const n = document.querySelector('.dm-workspace-slide [data-dm-element-id="' + id + '"]'), t = n.querySelector('table'),
      k = 960 / document.querySelector('.dm-workspace-slide').offsetWidth, p = [...t.querySelectorAll('td')].filter(x => x.textContent.trim()).map(x => parseFloat(getComputedStyle(x).fontSize) * k);
      return { l: n.offsetWidth * k, h: n.offsetHeight * k, tl: t.offsetWidth * k, th: t.offsetHeight * k, police: Math.min(...p), gauche: n.offsetLeft * k, haut: n.offsetTop * k }; }""", eid)


def selectionner(pg, eid):
    """Objet entier sélectionné (Alt + clic), onglet Disposition ouvert."""
    pg.keyboard.press("Escape")
    pg.locator(".dm-workspace-slide").click(position={"x": 5, "y": 5})
    pg.locator(noeud(eid) + " td").first.click(modifiers=["Alt"])
    pg.get_by_role("tab", name="Disposition", exact=True).click()


def champ(pg, eid, nom, valeur):
    selectionner(pg, eid)
    c = pg.locator(f"input[aria-label='{nom} ({'°' if nom == 'Rotation' else 'cm'})']").last
    c.fill(str(valeur).replace(".", ","))
    c.press("Enter")
    pg.wait_for_timeout(200)


def ouvrir_comparaison(pg):
    pg.locator("button.dm-xl-ribbon-btn").click()
    attendre_statuts(pg)
    pg.locator("[data-act=refresh]").click()
    pg.locator(".dm-xl-diff__row").first.wait_for(timeout=15000)
    pg.wait_for_timeout(200)


def actualiser(pg):
    ouvrir_comparaison(pg)
    pg.locator("[data-validate]").click()
    pg.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    toast = pg.locator(".dm-workspace-toast").last.inner_text()
    pg.locator(".dm-xl-close").click()
    return toast


def capture(pg, nom):
    if os.environ.get("TRAME_P12_33_PREUVES"):
        d = Path(os.environ["TRAME_P12_33_PREUVES"])
        d.mkdir(parents=True, exist_ok=True)
        pg.screenshot(path=str(d / f"{nom}.png"), animations="disabled")


def valeurs(e):
    return [[r["cells"][c["columnKey"]]["value"] for c in e["content"]["columns"]] for r in e["content"]["rows"]]
