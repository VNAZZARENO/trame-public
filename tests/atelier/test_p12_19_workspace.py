"""P12-19 — règle de mise en évidence par POSITION dans le VRAI Workspace (interface du menu existant), tri réel (tableSort.plan),
priorité sur la règle par nom, restauration de la couleur permanente, position absente, Undo/Redo, F5, miniatures, export
PowerPoint natif (XML) et PDF (pixels). Réutilise la scène et les helpers de test_p11_10_workspace. Données synthétiques.

Scène : tableau « tf » ; r1 = en-tête déclaré ; r2..r5 = Fonds A..D → position 1 = Fonds A."""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess

import pytest
from playwright.sync_api import expect

from test_p11_10_workspace import (  # noqa: F401
    CF, carte, clic_vide, couleur, element, enregistrer, env, fermer_menu, gerer, ouvrir, ordre, projet, regle, rendu, rgb, td, valeurs,
)
from trame import mise_en_forme_conditionnelle as M

ROUGE, JAUNE = rgb("#FF0000"), rgb("#FFC000")

PUT = """async ([id, src]) => { const p = await (await fetch('api/projets/' + id)).json();
  const t = p.slides[0].elements.find(e => e.elementId === 'tf'); const next = (new Function('t', 'p', src))(t, p);
  if (next) p.slides[0].elements = p.slides[0].elements.map(e => e.elementId === 'tf' ? next : e);
  const r = await fetch('api/projets/' + id, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision, calculationContract: 'trame-calc-1'})});
  if (!r.ok) throw Error(await r.text()); }"""


def capture(page, nom):
    """Capture du Workspace réel, seulement si P12_19_CAPTURES désigne un dossier."""
    dossier = os.environ.get("P12_19_CAPTURES")
    if dossier:
        page.screenshot(path=os.path.join(dossier, nom + ".png"))


def ordonner(page, pid, cles):
    page.evaluate(PUT, [pid, "const by = Object.fromEntries(t.content.rows.map(r => [r.rowKey, r])); t.content.rows = " + str(cles) + ".map(k => by[k]);"])
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tf']")


def trier(page, pid, mode, colonne):
    page.evaluate(PUT, [pid, f"const r = DeckMaker.workspace.tableSort.plan(t, '{mode}', '{colonne}'); if (!r.ok) throw Error(r.message || 'tri refusé'); return r.element;"])
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tf']")


def fonds(page, nom):
    """Couleur de fond réellement rendue de la première cellule de la ligne dont le nom est `nom`."""
    r = rendu(page)
    cle = next(k for k, v in r.items() if k.endswith("|c1") and v["text"] == nom)
    return r[cle]["bg"], cle.split("|")[0]


def regles_modele(projet_json):
    return element(projet_json)["style"].get("conditionalRules", [])


def creer_regles(page):
    # règle par NOM (jaune) sur « Fonds B » puis règle par POSITION 1 (rouge), toutes deux par l'interface existante
    regle(page, "r3", "c1", "permanent", lambda m: (m.locator("[data-dm-cf=match]").select_option("text"),
                                                    expect(m).to_contain_text("exactement le nom renseigné"), couleur(page, m, "fill", "#FFC000")))
    regle(page, "r2", "c1", "permanent", lambda m: (m.locator("[data-dm-cf=match]").select_option("position"),
                                                    expect(m).to_contain_text("reste appliquée au numéro de ligne choisi"),
                                                    expect(m.locator("[data-dm-cf=position]")).to_have_value("1"), couleur(page, m, "fill", "#FF0000")))


def test_libelles_explicites_et_description(ouvrir, env):
    page, pid = ouvrir()
    m = None

    def verifier(menu):
        options = menu.locator("[data-dm-cf=match] option").all_inner_texts()
        # « Série DataLoader » (option historique) ne s'affiche en plus que pour un tableau lié à des séries
        assert [o for o in options if not o.startswith("Série DataLoader")] == ["Une donnée précise", "Un nom dans une colonne", "La position dans le tableau"], options
        capture(page, "01_menu_trois_regles")
        for valeur, texte in (("row", "identifiant stable"), ("text", "exactement le nom renseigné"), ("position", "numéro de ligne choisi")):
            menu.locator("[data-dm-cf=match]").select_option(valeur)
            expect(menu).to_contain_text(texte)

    regle(page, "r2", "c1", "permanent", verifier)


def test_position_ui_tri_priorite_restauration_persistance(ouvrir, env):
    page, pid = ouvrir()
    avant = valeurs(element(projet(page, pid)))
    creer_regles(page)
    assert fonds(page, "Fonds A") == (ROUGE, "r2") and fonds(page, "Fonds B")[0] == JAUNE
    p = enregistrer(page, pid)
    regles = regles_modele(p)
    assert [r["id"] for r in regles] == ["cf1", "cf2"] and regles[1]["match"] == "position" and regles[1]["position"] == 1
    # réorganisation : Fonds B passe en position 1 → rouge (la position l'emporte sur le jaune permanent) ; Fonds A perd le rouge
    ordonner(page, pid, ["r1", "r3", "r2", "r4", "r5"])
    assert fonds(page, "Fonds B")[0] == ROUGE and fonds(page, "Fonds A")[0] != ROUGE
    # retour à l'ordre initial : Fonds B retrouve automatiquement son jaune permanent
    ordonner(page, pid, ["r1", "r2", "r3", "r4", "r5"])
    assert fonds(page, "Fonds B")[0] == JAUNE and fonds(page, "Fonds A")[0] == ROUGE
    # tris réels (module de tri) : la couleur suit la POSITION, pas la donnée
    trier(page, pid, "desc", "c2")
    assert ordre(page)[1] == "r5" and fonds(page, "Fonds D")[0] == ROUGE and fonds(page, "Fonds A")[0] != ROUGE
    trier(page, pid, "asc", "c2")
    assert fonds(page, "Fonds A")[0] == ROUGE and fonds(page, "Fonds D")[0] != ROUGE
    # miniature : même rendu
    miniature = page.locator(".dm-workspace-thumb__frame td[data-dm-row='r2'][data-dm-col='c1']").first
    assert miniature.evaluate("n => n.style.backgroundColor") == ROUGE
    # gestionnaire : la règle est lisible, modifiable ; position absente = conservée mais inactive
    m = gerer(page)
    expect(carte(m, "cf2")).to_contain_text("ligne n° 1")
    carte(m, "cf2").locator("[data-dm-cf-action=edit]").click()
    expect(m).to_have_attribute("data-dm-cf-mode", "editor")
    m.locator("[data-dm-cf=position]").fill("0")
    m.locator("[data-dm-cf-action=apply]").click()
    expect(m).to_have_attribute("data-dm-cf-mode", "editor")                   # valeur invalide refusée, rien enregistré
    m.locator("[data-dm-cf=position]").fill("9")
    m.locator("[data-dm-cf-action=apply]").click()
    expect(m).to_have_attribute("data-dm-cf-mode", "manage")
    expect(carte(m, "cf2").locator("[data-dm-cf-status=missing-row]")).to_contain_text("Position absente")
    assert all(v["bg"] != ROUGE for v in rendu(page).values())                  # règle inactive
    assert fonds(page, "Fonds B")[0] == JAUNE                                   # jaune permanent intact
    carte(m, "cf2").locator("[data-dm-cf-action=edit]").click()
    m.locator("[data-dm-cf=position]").fill("2")
    m.locator("[data-dm-cf-action=apply]").click()
    expect(m).to_have_attribute("data-dm-cf-mode", "manage")
    assert fonds(page, "Fonds B")[0] == ROUGE                                   # 2e ligne de données
    # Annuler / Rétablir
    fermer_menu(page)
    clic_vide(page)
    page.keyboard.press("Control+z")
    assert all(v["bg"] != ROUGE for v in rendu(page).values())
    page.keyboard.press("Control+y")
    assert fonds(page, "Fonds B")[0] == ROUGE
    # sauvegarde, F5 : règles et rendu conservés, données financières intactes
    p = enregistrer(page, pid)
    assert [r["id"] for r in regles_modele(p)] == ["cf1", "cf2"] and regles_modele(p)[1]["position"] == 2
    assert valeurs(element(p)) == avant
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tf']")
    assert fonds(page, "Fonds B")[0] == ROUGE
    # export PowerPoint natif : fond rouge écrit sur la ligne de position 2
    rep = page.request.post(f"{env['base']}/api/projets/{pid}/export.pptx", data={"revision": p["trame"]["revision"], "confirmations": []})
    assert rep.ok, rep.text()
    from pptx import Presentation
    from pptx.oxml.ns import qn
    prs = Presentation(io.BytesIO(rep.body()))
    tables = [sh for sh in prs.slides[0].shapes if sh.has_table]
    cible = next(t for t in tables if any(t.table.cell(i, 0).text_frame.text == "Fonds B" for i in range(len(t.table.rows))))
    attendu = M.resoudre(element(p))["cells"]
    lignes = {cible.table.cell(i, 0).text_frame.text: i for i in range(len(cible.table.rows))}
    fill_b = cible.table.cell(lignes["Fonds B"], 0)._tc.tcPr.find(qn("a:solidFill"))
    assert fill_b is not None and fill_b[0].get("val") == "FF0000", "fond rouge de la ligne Fonds B absent du PPTX"
    assert attendu["r3"]["c1"]["fill"] == "#FF0000"
    fill_a = cible.table.cell(lignes["Fonds A"], 0)._tc.tcPr.find(qn("a:solidFill"))
    assert fill_a is None or fill_a[0].get("val") != "FF0000"


@pytest.mark.skipif(not shutil.which("pdftoppm"), reason="pdftoppm indisponible")
def test_export_pdf_position(ouvrir, env, tmp_path):
    page, pid = ouvrir()
    creer_regles(page)
    p = enregistrer(page, pid)
    rep = page.request.post(f"{env['base']}/api/projets/{pid}/export.pdf", data={"revision": p["trame"]["revision"], "masquees": "exclure"})
    assert rep.ok, rep.text()
    (tmp_path / "p.pdf").write_bytes(rep.body())
    subprocess.run([shutil.which("pdftoppm"), "-r", "60", "-png", "-singlefile", str(tmp_path / "p.pdf"), str(tmp_path / "page")], check=True)
    from PIL import Image
    pixels = Image.open(tmp_path / "page.png").convert("RGB").getdata()
    rouges = sum(1 for c in pixels if c[0] > 200 and c[1] < 60 and c[2] < 60)
    assert rouges > 200, rouges                                                   # la ligne de position 1 est rouge dans le PDF


def test_tri_automatique_saisie_lignes_et_superposition(ouvrir, env):
    """Tri automatique réappliqué à la saisie, suppression / ajout de lignes, superposition fond + texte + gras."""
    page, pid = ouvrir()
    nom = {"id": "n1", "type": "permanent", "enabled": True, "match": "text", "text": "Fonds B", "refColumnKey": "c1",
           "scope": "row", "columnKey": None, "style": {"fill": "#FFC000", "color": "#0000FF", "bold": True}}
    pos = {"id": "p1", "type": "permanent", "enabled": True, "match": "position", "position": 1,
           "scope": "row", "columnKey": None, "style": {"fill": "#FF0000", "color": None, "bold": False}}
    page.evaluate(PUT, [pid, f"t.style.conditionalRules = {json.dumps([nom, pos])};"])
    # pose le tri AUTOMATIQUE (P12-02) sur la colonne saisissable c3 (c2 est liée au DataLoader)
    page.evaluate(PUT, [pid, "const r = DeckMaker.workspace.tableSort.planAuto(t, {columnKey: 'c3', direction: 'asc'}); if (!r.ok) throw Error(r.message); return r.element;"])
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tf']")
    assert ordre(page)[1] == "r5"
    assert fonds_ligne(page, 1)["bg"] == ROUGE
    # « actualisation » : la valeur de Fonds B devient la plus petite, le tri actif la remonte en position 1
    page.locator(".dm-workspace-slide [data-dm-element-id='tf'] td[data-dm-row='r3'][data-dm-col='c3']").click()
    page.keyboard.type("-9900")
    page.keyboard.press("Enter")
    expect(page.locator(".dm-workspace-slide [data-dm-element-id='tf'] td[data-dm-row='r3'][data-dm-col='c1']")).to_have_css("background-color", ROUGE)
    assert ordre(page)[1] == "r3"
    b = rendu(page)["r3|c1"]
    assert (b["bg"], b["color"]) == (ROUGE, rgb("#0000FF")) and b["fw"] in ("700", "bold"), b   # fond de position, texte et gras du nom
    capture(page, "02_position_sur_donnee_permanente")
    page.keyboard.press("Escape")
    clic_vide(page)
    page.keyboard.press("Control+z")                                      # annule la saisie et son tri
    expect(page.locator(".dm-workspace-slide [data-dm-element-id='tf'] td[data-dm-row='r3'][data-dm-col='c1']")).to_have_css("background-color", JAUNE)
    capture(page, "03_couleur_permanente_restauree")
    page.keyboard.press("Control+y")
    expect(page.locator(".dm-workspace-slide [data-dm-element-id='tf'] td[data-dm-row='r3'][data-dm-col='c1']")).to_have_css("background-color", ROUGE)
    enregistrer(page, pid)
    # position 3 puis suppression de lignes : inactive mais conservée ; lignes rendues : de nouveau active
    page.evaluate(PUT, [pid, "t.style.conditionalRules[1].position = 3; delete t.content.sort.auto;"])
    complet = element(projet(page, pid))                                  # tableau entier, pour le remettre ensuite
    # suppression des deux dernières lignes AVEC leurs liaisons et styles de cellule (sinon le serveur refuse le projet)
    page.evaluate(PUT, [pid, "t.content.rows = t.content.rows.slice(0, 3); delete t.style.cellStyles.r4;"
                             " const u = t.content.rows.flatMap(r => Object.values(r.cells).map(c => c.bindingId)); t.bindings = t.bindings.filter(b => u.includes(b.bindingId));"])
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tf']")
    assert all(v["bg"] != ROUGE for v in rendu(page).values())
    assert regles_modele(projet(page, pid))[1]["position"] == 3
    page.evaluate(PUT, [pid, f"return {json.dumps(complet)};"])
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tf']")
    assert fonds_ligne(page, 3)["bg"] == ROUGE
    capture(page, "04_position_3_apres_restauration")


def fonds_ligne(page, n):
    """Rendu de la 1re cellule de la n-ième ligne de données (la 1re ligne du tableau est l'en-tête déclaré)."""
    return rendu(page)[ordre(page)[n] + "|c1"]
