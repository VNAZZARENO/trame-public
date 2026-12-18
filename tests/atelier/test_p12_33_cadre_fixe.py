"""P12-33, mode CADRE FIXE dans le VRAI Workspace (classeurs .xlsx synthétiques, serveur local). Invariant contrôlé partout :
x, y, largeur, hauteur et rotation du tableau STRICTEMENT identiques ; le contenu dessiné tient dans le cadre, données complètes."""
import hashlib
import io
import os
import re
from pathlib import Path

import pytest
from playwright.sync_api import expect
from pptx import Presentation

import test_phase5_sidebar_donnees as t5
from p12_33_outils import GEO, actualiser, capture, champ, classeur, ecran, ecrire_classeur, feuille, lire, noeud, ouvrir_comparaison, selectionner, valeurs
from test_p12_22_robustesse_tableaux import regler
from test_p12_28_erreurs_cellules_ui import _exporter
from test_p10_d3_d4_d5_excel_workspace import attendre_statuts, env, importer, navigateur, page  # noqa: F401

LONG = "Commentaire de gestion volontairement long pour imposer plusieurs retours à la ligne"
BOUTON = "button[aria-label^='Cadre fixe']"


@pytest.fixture(scope="module", autouse=True)
def exports_actifs():
    """Exports PDF et PowerPoint activés sur le serveur isolé (créé ensuite par `env`)."""
    m = pytest.MonkeyPatch()
    m.setenv("TRAME_EXPORT_PPTX", "1")
    m.setenv("TRAME_EXPORT_PDF", "1")
    yield
    m.undo()


def fixer(pg, eid):
    selectionner(pg, eid)
    pg.locator(BOUTON).last.click()
    expect(pg.locator(noeud(eid))).to_have_class(re.compile("dm-workspace-el--fixedframe"))


def geo(e):
    return {k: e["layout"][k] for k in GEO}


def tient(pg, eid, mini=5):
    v = ecran(pg, eid)
    assert v["th"] <= v["h"] + 1 and v["tl"] <= v["l"] + 1, v
    assert v["police"] >= mini - .05, v
    return v


def demarrer(page, env, nom, nl=5, nc=5, hauteur=None, **k):  # noqa: F811
    f = env["racine"] / f"{nom}.xlsx"
    classeur(f, nl, nc, **k)
    pid, eid = importer(page, env, f.name, nom)
    if hauteur:
        champ(page, eid, "Hauteur", hauteur)
    fixer(page, eid)
    return f, pid, eid, lire(page, pid, eid)


@pytest.mark.parametrize("cas,etapes", [
    ("lignes", [(10, 5), (3, 5), (5, 5)]), ("colonnes", [(5, 10), (5, 3), (5, 5)]), ("deux", [(9, 8), (3, 3), (5, 5)])])
def test_excel_structure(page, env, cas, etapes):  # noqa: F811
    f, pid, eid, e0 = demarrer(page, env, "fixe_" + cas)
    capture(page, f"excel_{cas}_0_avant")
    cles = {tuple(x) for x in e0["excelLink"]["keys"]["rows"]}
    v0 = ecran(page, eid)
    for i, (nl, nc) in enumerate(etapes):
        classeur(f, nl, nc, delta=i + .25)
        brut = hashlib.sha256(f.read_bytes()).hexdigest()
        actualiser(page)
        e = lire(page, pid, eid)
        assert geo(e) == geo(e0) and e["fixedFrame"] is True
        assert len(e["content"]["rows"]) == nl + 1 and len(e["content"]["columns"]) == nc
        v = valeurs(e)
        assert [r[0] for r in v[1:]] == [f"Fonds {r + 1}" for r in range(nl)]
        assert v[nl][nc - 1] == pytest.approx(10 * nl + nc - 1 + i + .25)      # dernière cellule : aucune perte
        gardees = {tuple(x) for x in e["excelLink"]["keys"]["rows"]}
        assert {x for x in cles if int(x[0].split()[1]) <= min(nl, 3)} <= gardees   # identités des lignes conservées
        assert e["excelLink"]["automationId"] == e0["excelLink"]["automationId"]
        assert hashlib.sha256(f.read_bytes()).hexdigest() == brut               # classeur jamais écrit
        tient(page, eid)
        capture(page, f"excel_{cas}_{i + 1}_{nl}x{nc}")
    assert ecran(page, eid) == pytest.approx(v0, abs=.6)                         # retour à 5×5 : même dessin qu'au départ


def test_excel_aucune_derive_sur_12_actualisations(page, env):  # noqa: F811
    f, pid, eid, e0 = demarrer(page, env, "fixe_derive", hauteur=6)
    for i in range(12):
        classeur(f, [10, 5][i % 2], [5, 7, 5][i % 3] if i % 2 == 0 else 5, textes={"C3": LONG} if i % 4 == 0 else None, delta=i)
        actualiser(page)
        tient(page, eid)
    e = lire(page, pid, eid)
    assert geo(e) == geo(e0)
    h = lambda x: [x["style"]["rowStyles"][r["rowKey"]]["heightPt"] for r in x["content"]["rows"]]  # noqa: E731
    assert h(e) == pytest.approx(h(e0), abs=.05)
    r = lambda x: [x["style"]["columnStyles"][c["columnKey"]]["widthRatio"] for c in x["content"]["columns"]]  # noqa: E731
    assert r(e) == pytest.approx(r(e0), abs=.002)


def test_excel_valeurs_textes_pourcentages_erreurs(page, env):  # noqa: F811
    pct = {f"B{i}": ("n", .05 + i / 100, 1) for i in range(2, 7)}        # colonne en pourcentage (convention fixée à l'import)
    f, pid, eid, e0 = demarrer(page, env, "fixe_types", hauteur=8, textes=pct)
    classeur(f, 5, 5, textes={**pct, "C3": LONG, "B2": ("n", .1234, 1), "C4": ("n", 1234567.89, 3), "D4": ("e", "#N/A", 3), "D5": ("ec", "#DIV/0!", 3), "E2": "1 234 €"})
    actualiser(page)
    e = lire(page, pid, eid)
    assert geo(e) == geo(e0)
    v = valeurs(e)
    assert v[2][2] == LONG and v[1][4] == "1 234 €" and v[3][2] == pytest.approx(1234567.89) and v[1][1] == pytest.approx(12.34)
    dessin = page.locator(noeud(eid)).inner_text()
    assert "#N/A" in dessin and "#DIV/0!" in dessin and "retours à la ligne" in dessin and "12,34" in dessin.replace(" ", "")
    tient(page, eid)
    capture(page, "excel_types")


def test_excel_impossible_refuse_sans_rien_changer(page, env):  # noqa: F811
    """Sous 5 pt : tableau refusé en rouge AVANT validation, anciennes données intactes ; l'autre tableau reste actualisable."""
    f, pid, eid, e0 = demarrer(page, env, "fixe_impossible", hauteur=2.6)
    classeur(f, 40, 5, delta=3)
    ouvrir_comparaison(page)
    win = page.locator(".dm-xl-window")
    expect(win).to_contain_text("Cadre fixe")
    expect(win).to_contain_text("5 pt")
    expect(win).to_contain_text("NON appliquées")
    capture(page, "excel_impossible")
    assert page.locator("[data-validate]").is_disabled()
    page.keyboard.press("Escape")
    expect(page.locator(".dm-xl-dot--error").first).to_be_visible()
    page.locator(".dm-xl-close").click()
    assert lire(page, pid, eid) == e0
    champ(page, eid, "Hauteur", 12)                      # agrandi volontairement : nouvelle référence, l'actualisation passe
    e1 = lire(page, pid, eid)
    actualiser(page)
    e2 = lire(page, pid, eid)
    assert geo(e2) == geo(e1) and len(e2["content"]["rows"]) == 41
    tient(page, eid)


def test_excel_globale_plusieurs_tableaux(page, env):  # noqa: F811
    """Deux tableaux d'un classeur sur la même slide, un seul en Cadre fixe : actualisation globale, un seul Ctrl+Z."""
    f = env["racine"] / "fixe_global.xlsx"
    ecrire_classeur(f, [feuille(4, 4), feuille(4, 4, nom="Autre", table="T_Autre")])
    pid, a = importer(page, env, f.name, "Global A")
    page.locator("button.dm-xl-ribbon-btn").click()
    attendre_statuts(page)
    page.locator("[data-act=import]").click()
    win = page.locator(".dm-xl-window")
    win.locator("input[name=name]").fill("Global B")
    win.locator("input[name=file]").fill(f"Recette\\{f.name}")
    win.locator("input[name=file]").dispatch_event("change")
    page.wait_for_function("() => document.querySelectorAll('#dm-xl-sheets option').length > 0", timeout=15000)
    win.locator("input[name=sheet]").fill("Autre")
    win.locator("input[name=object]").fill("T_Autre")
    win.locator("input[name=object]").dispatch_event("input")
    page.wait_for_timeout(250)
    win.locator("button[type=submit]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    attendre_statuts(page)
    page.locator(".dm-xl-close").click()
    p = t5.enregistrer_et_lire(page, pid)
    b = next(e["elementId"] for e in p["slides"][0]["elements"] if e.get("excelLink") and e["elementId"] != a)
    champ(page, b, "Haut", 1)
    fixer(page, b)
    a0, b0 = lire(page, pid, a), lire(page, pid, b)
    ecrire_classeur(f, [feuille(8, 4), feuille(8, 4, nom="Autre", table="T_Autre")])
    actualiser(page)
    a1, b1 = lire(page, pid, a), lire(page, pid, b)
    assert geo(b1) == geo(b0) and len(b1["content"]["rows"]) == 9
    assert a1["layout"]["height"] > a0["layout"]["height"] and "fixedFrame" not in a1     # mode normal : suit la structure
    page.keyboard.press("Escape")
    page.keyboard.press("Control+z")
    page.wait_for_timeout(300)
    assert lire(page, pid, a) == a0 and lire(page, pid, b) == b0


def test_excel_rotation_hors_slide_verrou(page, env):  # noqa: F811
    f, pid, eid, _ = demarrer(page, env, "fixe_rotation")
    champ(page, eid, "Rotation", 90)
    champ(page, eid, "Gauche", -3)
    lire(page, pid, eid)                                  # enregistré avant de verrouiller par le projet
    regler(page, pid, f"p.slides[0].elements.find(e => e.elementId === '{eid}').locked = true;")
    e0 = lire(page, pid, eid)
    assert e0["locked"] and e0["layout"]["x"] < 0 and e0["layout"]["rotation"] == 90
    for nl, nc in ((9, 6), (3, 5)):
        classeur(f, nl, nc, delta=2)
        actualiser(page)
        e = lire(page, pid, eid)
        assert geo(e) == geo(e0) and e["locked"] and len(e["content"]["rows"]) == nl + 1
        tient(page, eid)
    capture(page, "excel_rotation_hors_slide")


def test_interface_et_persistance(page, env):  # noqa: F811
    f = env["racine"] / "fixe_interface.xlsx"
    classeur(f, 5, 5)
    pid, eid = importer(page, env, f.name, "Performances")
    selectionner(page, eid)
    b = page.locator(BOUTON).last
    expect(b).to_have_attribute("aria-pressed", "false")                         # désactivé par défaut
    # immédiatement à droite du groupe « Taille et position »
    groupes = page.evaluate("""() => [...document.querySelectorAll('.dm-workspace-group')].filter(g => g.offsetParent).map(g => [g.getAttribute('aria-label'), g.getBoundingClientRect().left])""")
    noms = [g[0] for g in sorted(groupes, key=lambda g: g[1])]
    assert noms[noms.index("Taille et position") + 1] == "Cadre", noms
    contour = lambda: page.evaluate("s => getComputedStyle(document.querySelector(s)).getPropertyValue('--dm-color-selection').trim()", noeud(eid))  # noqa: E731
    or_ = contour()
    avant = lire(page, pid, eid)
    assert "fixedFrame" not in avant
    selectionner(page, eid)
    b.click()
    expect(b).to_have_attribute("aria-pressed", "true")
    assert contour().upper() == "#4FB3F0" != or_
    expect(page.locator(noeud(eid) + " .dm-workspace-el__tag")).to_contain_text("MODE CADRE FIXE")
    capture(page, "interface_clair")
    page.evaluate("document.documentElement.dataset.theme = 'dark'")
    page.wait_for_timeout(300)
    capture(page, "interface_sombre")
    page.evaluate("delete document.documentElement.dataset.theme")
    assert page.locator(".dm-workspace-slide .dm-workspace-el__fixed").count() == 1
    assert page.locator(".dm-workspace-thumbs .dm-workspace-el__fixed, .dm-workspace-thumbs .dm-workspace-el--fixedframe").count() == 0
    apres = lire(page, pid, eid)
    assert {k: v for k, v in apres.items() if k != "fixedFrame"} == avant          # activer ne touche à rien d'autre
    page.reload()
    page.wait_for_selector(noeud(eid))
    expect(page.locator(noeud(eid))).to_have_class(re.compile("fixedframe"))
    selectionner(page, eid)
    page.keyboard.press("Control+d")                                              # duplication : mode conservé
    p = t5.enregistrer_et_lire(page, pid)
    assert [e.get("fixedFrame") for e in p["slides"][0]["elements"] if e["kind"] == "table"] == [True, True]
    page.keyboard.press("Control+z")
    selectionner(page, eid)
    page.locator(BOUTON).last.click()
    assert lire(page, pid, eid) == avant                                          # désactivé : clé retirée
    page.keyboard.press("Control+z")
    assert lire(page, pid, eid)["fixedFrame"] is True
    page.keyboard.press("Control+y")
    assert lire(page, pid, eid) == avant


def test_redimensionnement_volontaire_nouvelle_reference(page, env):  # noqa: F811
    f, pid, eid, e0 = demarrer(page, env, "fixe_volontaire")
    champ(page, eid, "Hauteur", 7)
    champ(page, eid, "Largeur", 18)
    champ(page, eid, "Haut", 2)
    ref = lire(page, pid, eid)
    assert geo(ref) != geo(e0)
    somme = sum(s["heightPt"] for s in ref["style"]["rowStyles"].values())
    assert somme == pytest.approx(ref["layout"]["height"] * 540, abs=2)
    classeur(f, 9, 6, delta=1)
    actualiser(page)
    e = lire(page, pid, eid)
    assert geo(e) == geo(ref) and len(e["content"]["rows"]) == 10
    tient(page, eid)


def test_exports_natifs_position_et_aucun_indicateur(page, env):  # noqa: F811
    """PPTX natif et PDF réel avant / après une actualisation 5×5 → 10×7 : même position, mêmes dimensions, aucun repère du mode."""
    f, pid, eid, e0 = demarrer(page, env, "fixe_exports", hauteur=6)
    boites, sorties = [], Path(os.environ.get("TRAME_P12_33_PREUVES") or env["racine"]) / "exports"
    sorties.mkdir(parents=True, exist_ok=True)
    for etape in ("avant", "apres"):
        if etape == "apres":
            classeur(f, 10, 7, delta=4)
            actualiser(page)
        lire(page, pid, eid)
        projet = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
        pptx, pdf = _exporter(env["base"], projet, "pptx"), _exporter(env["base"], projet, "pdf")
        (sorties / f"{etape}.pptx").write_bytes(pptx)
        (sorties / f"{etape}.pdf").write_bytes(pdf)
        assert pdf[:4] == b"%PDF" and b"CADRE FIXE" not in pdf
        formes = [s for s in Presentation(io.BytesIO(pptx)).slides[0].shapes]
        t = next(s for s in formes if s.has_table)
        assert not any("CADRE FIXE" in (s.text_frame.text if s.has_text_frame else s.name).upper() for s in formes)
        boites.append((t.left, t.top, t.width, t.height))
        lignes, cols = [r.height for r in t.table.rows], [c.width for c in t.table.columns]
        assert (len(lignes), len(cols)) == ((6, 5) if etape == "avant" else (11, 7))
        assert sum(lignes) == pytest.approx(t.height, abs=12700) and sum(cols) == pytest.approx(t.width, abs=12700)
        polices = [r.font.size.pt for x in t.table.iter_cells() for p in x.text_frame.paragraphs for r in p.runs if r.font.size]
        assert min(polices) >= 5
    assert boites[0][:3] == pytest.approx(boites[1][:3], abs=200)               # 200 EMU = 0,016 pt
    assert boites[0][3] == pytest.approx(boites[1][3], abs=2540)                 # 0,2 pt : hauteurs arrondies au dixième par le réglage à la main d’AVANT
    l = e0["layout"]
    assert boites[1] == pytest.approx((l["x"] * 960 * 12700, l["y"] * 540 * 12700, l["width"] * 960 * 12700, l["height"] * 540 * 12700), abs=12700)


@pytest.mark.skipif(os.name != "nt", reason="partage de fichiers Windows")
def test_excel_classeur_enregistre_reste_ouvert(page, env):  # noqa: F811
    """Classeur enregistré mais encore ouvert (même partage de fichier qu'Excel : lecture seule pour les autres) : l'actualisation
    lit la dernière version enregistrée, cadre intact. Aucune instance d'Excel n'est utilisée."""
    import ctypes
    from ctypes import wintypes
    f, pid, eid, e0 = demarrer(page, env, "fixe_ouvert")
    classeur(f, 8, 6, delta=9)
    ouvrir = ctypes.windll.kernel32.CreateFileW
    ouvrir.restype = wintypes.HANDLE
    h = ouvrir(str(f), 0xC0000000, 1, None, 3, 0x80, None)      # lecture + écriture, FILE_SHARE_READ, OPEN_EXISTING
    assert h not in (None, wintypes.HANDLE(-1).value)
    try:
        with pytest.raises(PermissionError):
            f.open("r+b")
        actualiser(page)
    finally:
        ctypes.windll.kernel32.CloseHandle(wintypes.HANDLE(h))
    e = lire(page, pid, eid)
    assert geo(e) == geo(e0) and len(e["content"]["rows"]) == 9 and valeurs(e)[1][1] == pytest.approx(20)
    tient(page, eid)


def test_exports_rotation_et_police_reduite(page, env):  # noqa: F811
    """Tableau tourné et chargé : PPTX natif au même cadre, même rotation, police réduite mais >= 5 pt, sans repère du mode."""
    f, pid, eid, _ = demarrer(page, env, "fixe_exports_rotation", hauteur=6)
    champ(page, eid, "Rotation", 15)
    lire(page, pid, eid)                                  # enregistré (comme test_excel_rotation_hors_slide) avant l actualisation
    classeur(f, 17, 6, delta=1)
    actualiser(page)
    e = lire(page, pid, eid)
    assert e["layout"]["rotation"] == 15 and len(e["content"]["rows"]) == 18
    tient(page, eid)
    projet = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    pptx = _exporter(env["base"], projet, "pptx")
    sorties = Path(os.environ.get("TRAME_P12_33_PREUVES") or env["racine"]) / "exports"
    sorties.mkdir(parents=True, exist_ok=True)
    (sorties / "rotation.pptx").write_bytes(pptx)
    (sorties / "rotation.pdf").write_bytes(_exporter(env["base"], projet, "pdf"))
    t = next(s for s in Presentation(io.BytesIO(pptx)).slides[0].shapes if s.has_table)
    polices = [r.font.size.pt for x in t.table.iter_cells() for p in x.text_frame.paragraphs for r in p.runs if r.font.size]
    assert 5 <= min(polices) < 11, min(polices)
    assert (t.left, t.width) == pytest.approx((e["layout"]["x"] * 960 * 12700, e["layout"]["width"] * 960 * 12700), abs=12700)
