"""P10-18 / P10-20 — tri des lignes depuis le nouveau menu contextuel, dans le vrai Workspace (10 - PHASE 10.md, N°10, N°12).

Serveur Trame réel avec le moteur de formules (TRAME_PHASE6_CALCULATIONS), données synthétiques saisies au clavier.
Exemple obligatoire de l'arbitrage 2A : =B1+B2 (CAC 40 + Nasdaq) suit ses données après un tri décroissant.
"""
import io
import os
import re
import tempfile
import zipfile
from pathlib import Path

from fastapi.testclient import TestClient
from playwright.sync_api import expect
from pptx import Presentation

from test_calc_mode import trame  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401
from test_calc_valeur import td, valeur, table, vierge, saisir

MENU = ".dm-workspace-menu:not(.dm-anim-sortie):not(.dm-workspace-menu--sub)"
SOUS = ".dm-workspace-menu--sub"


def clic_droit(page, r, c):
    td(page, r, c).click(button="right")
    expect(page.locator(MENU)).to_be_visible()


def trier(page, r, c, libelle):
    clic_droit(page, r, c)
    page.locator(MENU).get_by_role("menuitem", name="Trier", exact=True).hover()
    # P12-02 : sens de tri = choix exclusifs (menuitemradio) ; « Désactiver le tri » = menuitem
    page.locator(SOUS).locator("[role^=menuitem]", has=page.locator(".dm-workspace-menu__label", has_text=re.compile("^" + re.escape(libelle) + "$"))).click()


def colonne(page, pid, c):
    return [valeur(page, pid, r, c)["value"] for r in range(1, 5)]


def test_tri_exemple_obligatoire_formules_undo_f5_annuler(app):
    page, pid = vierge(app)
    for r, (nom, perf) in enumerate((("CAC 40", "2"), ("Nasdaq", "8"), ("MSCI World", "4")), start=1):
        saisir(page, r, 1, nom); saisir(page, r, 2, perf); saisir(page, r, 3, f"=B{r}*2")
    saisir(page, 1, 4, "=B1+B2")                      # CAC 40 + Nasdaq
    td(page, 1, 1).click(); page.keyboard.press("Control+b")   # style de cellule : doit suivre la ligne CAC 40
    saisir(page, 4, 4, "=INDEX(B1:B3;1)")              # sensible à l'ordre : le tri doit être refusé
    p0 = save(page, pid)
    t0 = table(page, pid)
    assert valeur(page, pid, 1, 4)["value"] == 10

    trier(page, 1, 2, "Tri décroissant")              # refus explicite : rien modifié, aucun historique
    expect(page.locator(".dm-workspace-toast").last).to_contain_text("Tri refusé")
    assert table(page, pid) == t0
    page.keyboard.press("Escape"); page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")                  # aucune entrée de tri : Ctrl+Z annule la dernière SAISIE (D4)
    save(page, pid)
    assert valeur(page, pid, 4, 4).get("formula") is None and colonne(page, pid, 1)[:3] == ["CAC 40", "Nasdaq", "MSCI World"]

    saisir(page, 4, 4, "=SOMME(B1:B3)")                # insensible à l'ordre : accepté
    trier(page, 1, 2, "Tri décroissant")
    save(page, pid)
    assert colonne(page, pid, 1) == ["Nasdaq", "MSCI World", "CAC 40", ""]
    assert [valeur(page, pid, r, 3)["formula"]["expr"] for r in (1, 2, 3)] == ["=B1*2", "=B2*2", "=B3*2"]
    assert valeur(page, pid, 3, 4)["formula"]["expr"] == "=B3+B1"     # toujours CAC 40 + Nasdaq
    assert valeur(page, pid, 3, 4)["value"] == 10
    assert valeur(page, pid, 4, 4)["formula"]["expr"] == "=SOMME(B1:B3)" and valeur(page, pid, 4, 4)["value"] == 14
    t = table(page, pid)
    assert t["content"]["sort"]["originalOrder"] == [r["rowKey"] for r in t0["content"]["rows"]]
    assert sorted(r["rowKey"] for r in t["content"]["rows"]) == sorted(r["rowKey"] for r in t0["content"]["rows"])

    saisir(page, 1, 2, "9")                            # modification après tri : recalcul sur les bonnes cellules
    save(page, pid)
    assert valeur(page, pid, 3, 4)["value"] == 11 and valeur(page, pid, 1, 3)["value"] == 18

    page.reload(); page.wait_for_selector(".dm-workspace-slide table")    # F5 puis Désactiver le tri (P12-02 : l'ordre ACTUEL est conservé)
    trier(page, 2, 2, "Désactiver le tri")
    save(page, pid)
    assert colonne(page, pid, 1) == ["Nasdaq", "MSCI World", "CAC 40", ""]
    assert valeur(page, pid, 1, 2)["value"] == 9                          # valeur modifiée conservée (jamais d'ancienne valeur)
    assert valeur(page, pid, 3, 4)["formula"]["expr"] == "=B3+B1" and valeur(page, pid, 3, 4)["value"] == 11
    assert "auto" not in (table(page, pid)["content"].get("sort") or {})

    trier(page, 1, 2, "Tri croissant")                 # un seul Annuler / Rétablir par tri
    page.keyboard.press("Control+z")
    p1 = save(page, pid)
    assert colonne(page, pid, 1) == ["Nasdaq", "MSCI World", "CAC 40", ""] and "auto" not in (table(page, pid)["content"].get("sort") or {})
    page.keyboard.press("Control+y")
    save(page, pid)
    assert colonne(page, pid, 1) == ["CAC 40", "MSCI World", "Nasdaq", ""]
    assert p0["slides"][0]["elements"][0]["elementId"] == p1["slides"][0]["elements"][0]["elementId"]
    p2 = save(page, pid)
    assert "sort" in table(page, pid)["content"]

    # Export PowerPoint natif du projet trié : ordre actuel, valeurs, style suivant sa ligne, aucune métadonnée de tri
    from config import Settings
    from trame import projets
    from trame_api import creer_app
    with tempfile.TemporaryDirectory() as tmp:
        r = Settings(data_dir=Path(tmp) / "data", dataloader_url="http://127.0.0.1:9/api", export_pdf=False, export_pptx=True)
        (r.data_dir / "images").mkdir(parents=True)
        cree = projets.creer(r, p2, "Tri P10-18")
        rep = TestClient(creer_app(r)).post(f"/api/projets/{cree['projectId']}/export.pptx",
                                            json={"revision": cree["trame"]["revision"], "confirmations": ["origine-indisponible"]})
        assert rep.status_code == 200, rep.text
        octets = rep.content
    t = next(sh for sh in Presentation(io.BytesIO(octets)).slides[0].shapes if sh.has_table).table
    corps = [[t.cell(i, j).text for j in range(4)] for i in range(len(t.rows)) if t.cell(i, 0).text in ("CAC 40", "MSCI World", "Nasdaq")]
    assert [l[0] for l in corps] == ["CAC 40", "MSCI World", "Nasdaq"]                 # ordre trié exporté
    assert [l[1] for l in corps] == ["2", "4", "9"] and corps[0][3] == "11"            # valeurs et résultat de =B..+B..
    i_cac = next(i for i in range(len(t.rows)) if t.cell(i, 0).text == "CAC 40")
    assert any(run.font.bold for p in t.cell(i_cac, 0).text_frame.paragraphs for run in p.runs)   # gras suivi
    xml = b"".join(zipfile.ZipFile(io.BytesIO(octets)).read(n) for n in zipfile.ZipFile(io.BytesIO(octets)).namelist() if n.endswith(".xml"))
    assert b"originalOrder" not in xml and b"dm-workspace" not in xml                  # ni métadonnée de tri, ni repère
    if os.environ.get("TRAME_P10_PREUVES"):
        Path(os.environ["TRAME_P10_PREUVES"], "P10-18_tri_export.pptx").write_bytes(octets)


def test_menu_contextuel_structure_sans_mutation_clavier_petit_ecran(app):
    page, pid = vierge(app)
    saisir(page, 1, 1, "a"); saisir(page, 2, 1, "b")
    avant = save(page, pid)
    puts = []
    page.on("request", lambda r: puts.append(r.url) if r.method == "PUT" else None)
    td(page, 1, 1).click(); td(page, 2, 2).click(modifiers=["Shift"])    # plage A1:B2
    td(page, 2, 2).click(button="right")                                  # clic droit dans la plage : conservée
    expect(page.locator(".dm-workspace-slide .dm-workspace-cell--selected")).to_have_count(4)
    menu = page.locator(MENU)
    rapides = menu.locator(".dm-workspace-menu__quickbtn")
    assert rapides.evaluate_all("ns => ns.map(n => n.getAttribute('aria-label'))") == ["Couper", "Copier", "Coller", "Dupliquer", "Supprimer"]
    assert menu.get_by_role("menuitem", name="Options de collage (collage spécial, valeurs, formules, objets…)").count() == 1
    for libelle in ("Modifier le texte", "Ouvrir Données", "Trier", "Lignes et colonnes", "Organiser", "Sélection et outils"):
        expect(menu.get_by_role("menuitem", name=re.compile("^" + re.escape(libelle)))).to_be_visible()
    hauteur = menu.bounding_box()["height"]
    assert hauteur < 330, hauteur                                          # compact (ancien menu : > 800 px)
    # sous-menus : contenu historique conservé
    attendus = {"Lignes et colonnes": ["Supprimer les cellules sélectionnées", "Insérer une ligne au-dessus", "Insérer une ligne en dessous",
                                       "Insérer une colonne à gauche", "Insérer une colonne à droite", "Supprimer la ligne", "Supprimer la colonne"],
                "Organiser": ["Premier plan", "Arrière-plan", "Pivoter de 90° à gauche", "Pivoter de 90° à droite", "Distribuer horizontalement", "Distribuer verticalement"],
                "Sélection et outils": ["Sélectionner tout", "Volet de sélection", "Rechercher", "Remplacer"]}
    for cat, libelles in attendus.items():
        menu.get_by_role("menuitem", name=cat, exact=True).hover()
        sous = page.locator(SOUS)
        expect(sous).to_have_count(1)
        noms = sous.get_by_role("menuitem").all_inner_texts()
        for l in libelles:
            assert any(n.startswith(l) for n in noms), (cat, l, noms)
        b = sous.bounding_box()
        assert b["x"] >= 0 and b["y"] >= 0 and b["x"] + b["width"] <= 1600 and b["y"] + b["height"] <= 1000
    # clavier : ↓ jusqu'à Trier, → ouvre, ↓ puis Échap revient à la ligne parente, Échap ferme
    menu.get_by_role("menuitem", name="Trier", exact=True).hover()     # plage sur 2 colonnes : tri indisponible, raison affichée
    assert "une seule colonne" in page.locator(SOUS).get_by_role("menuitemradio", name="Tri croissant", exact=True).get_attribute("title")
    page.keyboard.press("Escape")
    td(page, 1, 1).click(); td(page, 1, 1).click(button="right")         # cellule seule
    expect(page.locator(".dm-workspace-slide .dm-workspace-cell--selected")).to_have_count(1)
    menu.get_by_role("menuitem", name="Trier", exact=True).focus()
    page.keyboard.press("ArrowRight")
    expect(page.locator(SOUS).get_by_role("menuitemradio", name="Tri croissant", exact=True)).to_be_focused()
    page.keyboard.press("ArrowLeft")
    expect(menu.get_by_role("menuitem", name="Trier", exact=True)).to_be_focused()
    expect(page.locator(SOUS)).to_have_count(0)
    page.keyboard.press("Escape")
    expect(page.locator(MENU)).to_have_count(0)
    assert table(page, pid) == next(e for e in avant["slides"][0]["elements"] if e["kind"] == "table")   # ouverture sans mutation
    assert not puts
    # petit écran, clic droit près du bord droit et du bas : menu et sous-menu entièrement visibles
    page.set_viewport_size({"width": 700, "height": 520})
    box = td(page, 2, 2).bounding_box()
    page.mouse.click(box["x"] + box["width"] - 2, box["y"] + 2, button="right")
    m = page.locator(MENU).bounding_box()
    assert m["x"] >= 0 and m["y"] >= 0 and m["x"] + m["width"] <= 700 and m["y"] + m["height"] <= 520
    page.locator(MENU).get_by_role("menuitem", name="Organiser", exact=True).hover()
    s = page.locator(SOUS).bounding_box()
    assert s["x"] >= 0 and s["y"] >= 0 and s["x"] + s["width"] <= 700 and s["y"] + s["height"] <= 520
