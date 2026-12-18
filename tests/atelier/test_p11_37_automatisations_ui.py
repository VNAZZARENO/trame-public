"""P11-37 A / C / D dans le VRAI Workspace (instance isolée, serveur et dossier de données privés, racine Excel de recette temporaire,
classeurs SYNTHÉTIQUES uniquement) :
 A. la page Excel est une fenêtre modale centrée ; slide, sélection et zoom intacts ; fenêtres secondaires au-dessus ; clair / sombre ;
 C. tableau à libellés identiques : proposition du mode par position, 140 -> 20 actualisé, personnalisations conservées,
    confirmation de dimensions, actualisations successives, Annuler / Rétablir, enregistrement + F5 ;
 D. fichier indisponible ou invalide, comparatif obsolète, annulation : données valides conservées, jamais de succès à tort.
Empreintes SHA-256 : TRAME n'écrit jamais dans un classeur source."""
import hashlib
import io
import json
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from playwright.sync_api import expect
from pptx import Presentation

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from test_p10_d3_d4_d5_excel_workspace import CREER, attendre_statuts, classeur, empreinte, env, page  # noqa: E402,F401
from test_p11_37_identite_position import _base, _classeur  # noqa: E402
from conftest import navigateur  # noqa: E402,F401
import test_phase5_sidebar_donnees as t5  # noqa: E402
from config import Settings  # noqa: E402
from trame import projets  # noqa: E402
from trame_api import creer_app  # noqa: E402

PREUVES = os.environ.get("TRAME_P11_37_PREUVES")


def cap(page, nom):
    if PREUVES:
        d = Path(PREUVES) / "captures"
        d.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(d / f"{nom}.png"), animations="disabled")


def journal(nom, donnees):
    if PREUVES:
        d = Path(PREUVES)
        d.mkdir(parents=True, exist_ok=True)
        (d / f"{nom}.json").write_text(json.dumps(donnees, ensure_ascii=False, indent=1, default=str), encoding="utf-8")


def ouvrir_projet(page, env):
    page.goto(f"{env['base']}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER)
    page.goto(f"{env['base']}/projets/{pid}")
    page.wait_for_selector(".dm-workspace-slide")
    return pid


def ouvrir_excel(page):
    page.locator("button.dm-xl-ribbon-btn").click()
    attendre_statuts(page)


def fermer_excel(page):
    page.locator(".dm-xl-close").click()
    page.wait_for_selector(".dm-xl-page", state="detached")


def lier(page, nom, fichier, feuille, objet):
    """Fenêtre « Lier un objet Excel » remplie comme un utilisateur (saisie réelle, perte de focus) ; renvoie la fenêtre."""
    win = page.locator(".dm-xl-window")
    win.locator("input[name=name]").fill(nom)
    champ = win.locator("input[name=file]")
    champ.click()
    page.keyboard.insert_text(fichier)
    page.keyboard.press("Tab")
    page.wait_for_function("() => document.querySelectorAll('#dm-xl-sheets option').length > 0", timeout=15000)
    win.locator("input[name=sheet]").fill(feuille)
    win.locator("input[name=object]").fill(objet)
    win.locator("input[name=object]").dispatch_event("input")
    page.wait_for_timeout(250)
    return win


def tab(p, eid):
    return next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == eid)


def lignes(p, eid):
    t = tab(p, eid)
    tete = t["excelLink"]["keys"]["headerRow"]
    return [r for r in t["content"]["rows"] if r["rowKey"] != tete]


def colonne(p, eid, i):
    t = tab(p, eid)
    ck = t["content"]["columns"][i]["columnKey"]
    return [r["cells"][ck]["value"] for r in lignes(p, eid)]


def lien(p):
    return next(e["excelLink"] for s in p["slides"] for e in s["elements"] if e.get("excelLink"))


def importer_position(page, env, fichier_rel, nom="TEST N°1", feuille="FEUILLE1", objet="TABLEAU_DE_TEST"):
    pid = ouvrir_projet(page, env)
    ouvrir_excel(page)
    page.locator("[data-act=import]").click()
    lier(page, nom, f"Recette\\{fichier_rel}", feuille, objet)
    page.locator(".dm-xl-window button[type=submit]").click()
    return pid


# ---------------------------------------------------------------------------------------------------------------- A
def test_a_fenetre_modale(page, env):
    fichier = env["racine"] / "ModaleA.xlsx"
    classeur(fichier, [("Indice A", 0.02), ("Indice B", 0.08)])
    pid = ouvrir_projet(page, env)
    ouvrir_excel(page)
    page.locator("[data-act=import]").click()
    lier(page, "Modale A", "Recette\\ModaleA.xlsx", "Perf", "T_Indices")
    page.locator(".dm-xl-window button[type=submit]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    attendre_statuts(page)
    fermer_excel(page)
    eid = next(e["elementId"] for e in t5.enregistrer_et_lire(page, pid)["slides"][0]["elements"] if e.get("excelLink"))
    # état de référence : sélection du tableau, zoom choisi
    page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']").click()
    # la barre de formule (P11-23) se met en place 500 ms après le clic (report voulu pour le double-clic) : on mesure la slide ensuite
    page.wait_for_timeout(800)
    page.wait_for_function("() => !document.querySelector('[data-dm-fx-attente]')")
    zoom = page.locator(".dm-workspace-statusbar select")
    zoom.select_option(index=3)
    page.wait_for_timeout(300)
    z0, sel0 = zoom.input_value(), page.locator(".dm-workspace-statusbar__sel").inner_text()
    stage0 = page.locator(".dm-workspace-slide").bounding_box()
    assert "Sélection" in sel0
    ouvrir_excel(page)
    # fenêtre modale centrée, voile, slide toujours visible derrière
    vp = page.viewport_size
    voile = page.locator(".dm-xl-page").bounding_box()
    assert voile["x"] == 0 and voile["y"] == 0 and voile["width"] == vp["width"] and voile["height"] == vp["height"]
    fen = page.locator(".dm-xl-main").bounding_box()
    assert abs(fen["x"] + fen["width"] / 2 - vp["width"] / 2) < 2 and abs(fen["y"] + fen["height"] / 2 - vp["height"] / 2) < 2, fen
    assert fen["height"] <= vp["height"] - 40 and fen["width"] <= vp["width"] - 30
    assert page.locator(".dm-workspace-slide").is_visible() and page.locator(".dm-workspace-slide").bounding_box() == stage0
    assert page.locator(".dm-xl-page").get_attribute("data-dm-ui-only") is not None
    assert page.locator(".dm-xl-main").get_attribute("aria-modal") == "true"
    for sel in (".dm-xl-stat", ".dm-xl-cards", "[data-act=refresh]", "[data-act=import]"):
        expect(page.locator(".dm-xl-main " + sel).first).to_be_visible()
    # bouton de fermeture gris neutre (jamais violet) en clair et en sombre
    couleurs = {}
    for theme in ("light", "dark"):
        page.evaluate("t => { document.documentElement.dataset.theme = t; }", theme)
        page.wait_for_timeout(150)
        c = page.evaluate("""() => { const b = getComputedStyle(document.querySelector('.dm-xl-close')); return [b.backgroundColor, b.color]; }""")
        couleurs[theme] = c
        rgb = [int(x) for x in re.findall(r"\d+", c[0])[:3]]
        assert max(rgb) - min(rgb) <= 24, (theme, c)    # gris : canaux voisins, pas de teinte violette
        cap(page, f"A-modale-{theme}")
    journal("A-couleurs-fermeture", couleurs)
    page.evaluate("() => { document.documentElement.dataset.theme = 'light'; }")
    # fenêtres secondaires au-dessus de la fenêtre principale (Importer, Modifier, Actualiser, Supprimer)
    for act, selecteur in (("import", "[data-act=import]"), ("edit", "[data-act=edit]"), ("delete", "[data-act=delete]"), ("refresh", "[data-act=refresh]")):
        page.locator(".dm-xl-main " + selecteur).first.click()
        fen2 = page.locator(".dm-xl-window").first
        expect(fen2).to_be_visible()
        b = fen2.bounding_box()
        top = page.evaluate("([x, y]) => !!document.elementFromPoint(x, y).closest('.dm-xl-window')", [b["x"] + b["width"] / 2, b["y"] + 30])
        assert top, f"{act} : la fenêtre secondaire n'est pas au premier plan"
        cap(page, f"A-secondaire-{act}")
        page.keyboard.press("Escape")
        page.wait_for_selector(".dm-xl-window", state="detached")
        expect(page.locator(".dm-xl-page")).to_be_visible()    # Échap ferme la secondaire seulement
    # défilement interne : fenêtre courte, le contenu défile, les boutons restent atteignables
    page.set_viewport_size({"width": 1000, "height": 430})
    page.wait_for_timeout(200)
    m = page.evaluate("() => { const s = document.querySelector('.dm-xl-inner'); const f = document.querySelector('.dm-xl-main').getBoundingClientRect(); return { sc: s.scrollHeight, ch: s.clientHeight, ov: getComputedStyle(s).overflowY, h: f.height }; }")
    assert m["ov"] in ("auto", "scroll") and m["sc"] > m["ch"] and m["h"] <= 430 - 40, m
    page.evaluate("() => { document.querySelector('.dm-xl-inner').scrollTop = 9999; }")
    assert page.evaluate("() => document.querySelector('.dm-xl-inner').scrollTop") > 0
    cap(page, "A-defilement-interne")
    page.set_viewport_size({"width": 1600, "height": 950})
    # fermetures : Échap, voile, bouton ; slide / sélection / zoom intacts à chaque fois
    for fermer in ("escape", "voile", "bouton"):
        if fermer == "escape":
            page.keyboard.press("Escape")
        elif fermer == "voile":
            page.locator(".dm-xl-page").click(position={"x": 5, "y": 5})
        else:
            page.locator(".dm-xl-close").click()
        page.wait_for_selector(".dm-xl-page", state="detached")
        assert zoom.input_value() == z0 and page.locator(".dm-workspace-statusbar__sel").inner_text() == sel0
        assert page.locator(".dm-workspace-slide").bounding_box() == stage0
        if fermer != "bouton":
            ouvrir_excel(page)
    cap(page, "A-apres-fermeture")


# ---------------------------------------------------------------------------------------------------------------- C
def modifier_classeur(fichier, **kw):
    lignes_ = kw.pop("lignes", _base())
    _classeur(str(fichier), lignes_)


def actualiser_dialogue(page):
    """Ouvre Actualiser les modifications ; renvoie la première ligne de comparaison (visible)."""
    ouvrir_excel(page)
    page.locator("[data-act=refresh]").click()
    ligne = page.locator(".dm-xl-diff__row").first
    expect(ligne).to_be_visible(timeout=15000)
    return ligne


def valider(page):
    page.locator("[data-validate]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    message = page.locator(".dm-workspace-toast").last.inner_text()
    fermer_excel(page)
    return message


def test_c_doublons_mode_par_position_parcours_complet(page, env):
    fichier = env["racine"] / "Doublons9.xlsx"
    _classeur(str(fichier), _base())
    pid = importer_position(page, env, "Doublons9.xlsx")
    # 1. libellés identiques : proposition explicite, rien n'est créé avant le choix
    boite = page.locator(".dm-xl-identity")
    expect(boite).to_be_visible(timeout=15000)
    texte = boite.inner_text()
    assert "libellés identiques" in texte and "Fonds A ×3" in texte and "par position" in texte and "1re ligne" in texte, texte
    assert page.locator(".dm-xl-window").count() == 1
    cap(page, "C-1-proposition-mode-position")
    boite.locator("[data-identity-position]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    attendre_statuts(page)
    expect(page.locator(".dm-xl-card [data-identity=position]")).to_have_text("Lignes identifiées par position")
    cap(page, "C-2-carte-mode-position")
    fermer_excel(page)
    p = t5.enregistrer_et_lire(page, pid)
    eid = next(e["elementId"] for e in p["slides"][0]["elements"] if e.get("excelLink"))
    assert lien(p)["identity"] == "position" and colonne(p, eid, 1) == [100, 110, 120, 130, 140, 150, 160, 170, 180]
    assert lien(p)["source"] == {"root": "Recette", "path": "Doublons9.xlsx", "sheet": "FEUILLE1", "objectType": "table", "objectName": "TABLEAU_DE_TEST", "scope": None}
    # 2. personnalisation TRAME (gras sur la ligne 1, cellule VL)
    ligne1 = lignes(p, eid)[0]["rowKey"]
    page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] td[data-dm-row='{ligne1}'][data-dm-col='c2']").click()
    page.keyboard.press("Control+b")
    p = t5.enregistrer_et_lire(page, pid)
    assert tab(p, eid)["style"]["cellStyles"][ligne1]["c2"].get("bold") is True
    # 3. la modification de la capture : 140 -> 20
    vl = list(zip(*_base()))
    nouvelles = _base(); nouvelles[4] = (nouvelles[4][0], 20, nouvelles[4][2])
    _classeur(str(fichier), nouvelles)
    ligne = actualiser_dialogue(page)
    expect(ligne.locator(".dm-xl-diff__sum")).to_contain_text("1 valeur modifiée")
    expect(ligne.locator("input[type=checkbox]")).to_be_checked()
    assert ligne.locator(".dm-xl-diff__warn").count() == 0          # mêmes dimensions : aucune confirmation inventée
    cap(page, "C-3-actualisation-140-vers-20")
    msg = valider(page)
    assert "actualisée" in msg, msg
    p = t5.enregistrer_et_lire(page, pid)
    assert colonne(p, eid, 1)[4] == 20 and tab(p, eid)["style"]["cellStyles"][ligne1]["c2"]["bold"] is True
    assert [r["rowKey"] for r in lignes(p, eid)][0] == ligne1
    # 4. actualisation répétée (rien à faire), puis deuxième modification
    ouvrir_excel(page)
    attendre_statuts(page)
    expect(page.locator(".dm-xl-card__status")).to_contain_text("Données identiques")
    fermer_excel(page)
    deux = list(nouvelles); deux[0] = (deux[0][0], 101, deux[0][2])
    _classeur(str(fichier), deux)
    ligne = actualiser_dialogue(page)
    expect(ligne.locator(".dm-xl-diff__sum")).to_contain_text("1 valeur modifiée")
    valider(page)
    p = t5.enregistrer_et_lire(page, pid)
    assert colonne(p, eid, 1)[0] == 101 and colonne(p, eid, 1)[4] == 20
    # 5. Annuler / Rétablir : une étape par actualisation
    page.keyboard.press("Control+z")
    p = t5.enregistrer_et_lire(page, pid)
    assert colonne(p, eid, 1)[0] == 100 and colonne(p, eid, 1)[4] == 20
    page.keyboard.press("Control+y")
    p = t5.enregistrer_et_lire(page, pid)
    assert colonne(p, eid, 1)[0] == 101
    # 6. F5 : liaison, mode, données et styles rechargés
    page.reload()
    page.wait_for_selector(".dm-workspace-slide")
    p = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    assert lien(p)["identity"] == "position" and colonne(p, eid, 1)[0] == 101 and tab(p, eid)["style"]["cellStyles"][ligne1]["c2"]["bold"] is True
    # 7. ligne ajoutée : confirmation obligatoire (case décochée, valider désactivé, aucun lieu affirmé)
    _classeur(str(fichier), deux + [("Fonds A", 190, 0.36)])
    ligne = actualiser_dialogue(page)
    expect(ligne.locator("input[type=checkbox]")).not_to_be_checked()
    expect(page.locator("[data-validate]")).to_be_disabled()
    avert = ligne.locator(".dm-xl-diff__warn").inner_text()
    assert "lignes : 9 → 10" in avert and "ne peut pas savoir où" in avert, avert
    cap(page, "C-4-ligne-ajoutee-confirmation")
    ligne.locator("input[type=checkbox]").check()
    expect(page.locator("[data-validate]")).to_be_enabled()
    valider(page)
    p = t5.enregistrer_et_lire(page, pid)
    assert len(lignes(p, eid)) == 10 and colonne(p, eid, 1)[-1] == 190 and colonne(p, eid, 1)[4] == 20
    # 8. comparatif obsolète : la source change entre la comparaison et la validation -> rien n'est appliqué
    _classeur(str(fichier), deux)                                    # retour à 9 lignes (confirmation de dimensions)
    ligne = actualiser_dialogue(page)
    ligne.locator("input[type=checkbox]").check()
    autre = list(deux); autre[2] = (autre[2][0], 777, autre[2][2])
    _classeur(str(fichier), autre)                                   # la source bouge pendant que la fenêtre est ouverte
    page.locator("[data-validate]").click()
    expect(page.locator(".dm-xl-msg")).to_contain_text("Aperçu obsolète", timeout=15000)
    expect(page.locator(".dm-xl-msg")).to_contain_text("Rien n'a été appliqué")
    cap(page, "C-5-comparatif-obsolete")
    page.locator(".dm-xl-window [data-cancel]").click()              # annulation : aucune donnée modifiée
    fermer_excel(page)
    p = t5.enregistrer_et_lire(page, pid)
    assert len(lignes(p, eid)) == 10 and colonne(p, eid, 1)[2] == 120   # dernières données valides conservées
    # 9. fichier indisponible : erreur explicite, données et liaison conservées
    fichier.rename(env["racine"] / "Doublons9.absent")
    ouvrir_excel(page)
    attendre_statuts(page)
    expect(page.locator(".dm-xl-card__status")).to_contain_text("Erreur")
    expect(page.locator(".dm-xl-card__status")).to_contain_text("introuvable")
    cap(page, "C-6-fichier-indisponible")
    fermer_excel(page)
    (env["racine"] / "Doublons9.absent").rename(fichier)
    # 10. fichier invalide (octets tronqués) : erreur explicite, aucun succès affiché
    octets = fichier.read_bytes()
    fichier.write_bytes(octets[: len(octets) // 3])
    ouvrir_excel(page)
    attendre_statuts(page)
    expect(page.locator(".dm-xl-card__status")).to_contain_text("Erreur")
    fermer_excel(page)
    fichier.write_bytes(octets)
    p = t5.enregistrer_et_lire(page, pid)
    assert lien(p)["identity"] == "position" and len(lignes(p, eid)) == 10
    # 11. export PowerPoint natif : aucune trace de la liaison
    with tempfile.TemporaryDirectory() as tmp:
        r = Settings(data_dir=Path(tmp) / "data", dataloader_url="http://127.0.0.1:9/api", export_pdf=False, export_pptx=True)
        (r.data_dir / "images").mkdir(parents=True)
        cree = projets.creer(r, p, "Position P11-37")
        rep = TestClient(creer_app(r)).post(f"/api/projets/{cree['projectId']}/export.pptx",
                                            json={"revision": cree["trame"]["revision"], "confirmations": ["origine-indisponible"]})
        assert rep.status_code == 200, rep.text
        octets_pptx = rep.content
    tb = next(sh for sh in Presentation(io.BytesIO(octets_pptx)).slides[0].shapes if sh.has_table).table
    assert len(tb.rows) == 11 and tb.cell(5, 1).text == "20"
    import zipfile
    z = zipfile.ZipFile(io.BytesIO(octets_pptx))
    xml = b"".join(z.read(n) for n in z.namelist() if n.endswith(".xml"))
    assert b"excelLink" not in xml and b"Doublons9" not in xml and b"Recette" not in xml and b'identity' not in xml
    if PREUVES:
        Path(PREUVES, "P11-37_position.pptx").write_bytes(octets_pptx)
    # 12. export PDF (moteur Workspace + Edge sans interface) : le tableau par position est rendu avec ses valeurs actualisées
    with tempfile.TemporaryDirectory() as tmp:
        r = Settings(data_dir=Path(tmp) / "data", dataloader_url="http://127.0.0.1:9/api", export_pdf=True, export_pptx=False)
        (r.data_dir / "images").mkdir(parents=True)
        cree = projets.creer(r, p, "Position P11-37 PDF")
        rep = TestClient(creer_app(r)).post(f"/api/projets/{cree['projectId']}/export.pdf",
                                            json={"revision": cree["trame"]["revision"], "confirmations": ["origine-indisponible"]})
        assert rep.status_code == 200, rep.text[:300]
        assert rep.content[:4] == b"%PDF" and len(rep.content) > 5000
        if PREUVES:
            Path(PREUVES, "P11-37_position.pdf").write_bytes(rep.content)


def test_c_ancienne_liaison_et_bascule_explicite(page, env):
    """Liaison par libellé (anciennes liaisons, libellés uniques) ; Excel introduit des doublons : refus explicite, aucun
    basculement silencieux ; bascule EXPLICITE dans Modifier ; puis actualisation, Annuler (retour au mode précédent)."""
    fichier = env["racine"] / "Ancienne.xlsx"
    uniques = [("Fonds A", 100, 0.05), ("Fonds B", 110, 0.08), ("Fonds C", 120, 0.12)]
    _classeur(str(fichier), uniques)
    pid = importer_position(page, env, "Ancienne.xlsx", nom="Ancienne")
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)       # pas de doublons : aucune proposition
    attendre_statuts(page)
    expect(page.locator(".dm-xl-card [data-identity=label]")).to_have_text("Lignes identifiées par libellé unique")
    fermer_excel(page)
    p = t5.enregistrer_et_lire(page, pid)
    eid = next(e["elementId"] for e in p["slides"][0]["elements"] if e.get("excelLink"))
    assert lien(p)["identity"] == "label"
    # ancienne liaison : on retire la clé (projet d'avant P11-37) par une sauvegarde directe, puis rechargement
    projet = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    e = tab(projet, eid)
    del e["excelLink"]["identity"]
    projet.pop("trame", None)
    rep = page.evaluate("""async ([id, p]) => { const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test' }) }); return [r.status, (await r.text()).slice(0, 200)]; }""", [pid, projet])
    assert rep[0] == 200, rep
    page.reload()
    page.wait_for_selector(".dm-workspace-slide")
    ouvrir_excel(page)
    attendre_statuts(page)
    expect(page.locator(".dm-xl-card [data-identity=label]")).to_be_visible()      # absent = par libellé unique
    expect(page.locator(".dm-xl-card__status")).to_contain_text("Données identiques")
    fermer_excel(page)
    # Excel introduit des libellés identiques ET modifie une valeur : refus explicite maintenu, mention du mode par position
    dups = [("Fonds A", 100, 0.05), ("Fonds A", 111, 0.08), ("Fonds C", 120, 0.12)]
    _classeur(str(fichier), dups)
    ouvrir_excel(page)
    attendre_statuts(page)
    st = page.locator(".dm-xl-card__status")
    expect(st).to_contain_text("Erreur")
    expect(st).to_contain_text("par position")
    cap(page, "C-7-ancienne-liaison-refus-explicite")
    page.locator("[data-act=refresh]").click()
    expect(page.locator(".dm-xl-diff__row input[type=checkbox]").first).to_be_disabled()
    page.locator(".dm-xl-window [data-cancel]").click()
    # bascule explicite dans Modifier l'automatisation
    page.locator("[data-act=edit]").first.click()
    assert page.locator(".dm-xl-window input[name=identity][value=label]").is_checked()
    page.locator(".dm-xl-window input[name=identity][value=position]").check()
    expect(page.locator(".dm-xl-window button[type=submit]")).to_be_enabled()
    cap(page, "C-8-modifier-mode-par-position")
    page.locator(".dm-xl-window button[type=submit]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    attendre_statuts(page)
    expect(page.locator(".dm-xl-card [data-identity=position]")).to_be_visible()
    fermer_excel(page)
    p = t5.enregistrer_et_lire(page, pid)
    assert lien(p)["identity"] == "position" and colonne(p, eid, 1) == [100, 110, 120]    # aucune donnée touchée par la bascule
    ligne = actualiser_dialogue(page)
    expect(ligne.locator(".dm-xl-diff__sum")).to_contain_text("2 valeurs modifiées")   # le libellé « Fonds B » devient « Fonds A » : en mode par position, c'est une valeur modifiée comme une autre
    valider(page)
    p = t5.enregistrer_et_lire(page, pid)
    assert colonne(p, eid, 1) == [100, 111, 120] and lien(p)["identity"] == "position"
    # retour par libellé refusé tant que des libellés sont identiques ; Annuler (Ctrl+Z) de l'actualisation puis de la bascule
    ouvrir_excel(page)
    page.locator("[data-act=edit]").first.click()
    page.locator(".dm-xl-window input[name=identity][value=label]").check()
    page.locator(".dm-xl-window button[type=submit]").click()
    expect(page.locator(".dm-xl-msg")).to_contain_text("Changement refusé")
    cap(page, "C-9-retour-libelle-refuse")
    page.locator(".dm-xl-window [data-cancel]").click()
    fermer_excel(page)
    page.keyboard.press("Control+z")      # annule l'actualisation
    p = t5.enregistrer_et_lire(page, pid)
    assert colonne(p, eid, 1) == [100, 110, 120] and lien(p)["identity"] == "position"
    page.keyboard.press("Control+z")      # annule la bascule de mode : retour à l'état de l'ancienne liaison (par libellé)
    p = t5.enregistrer_et_lire(page, pid)
    assert lien(p).get("identity", "label") == "label"
    page.keyboard.press("Control+y"); page.keyboard.press("Control+y")
    p = t5.enregistrer_et_lire(page, pid)
    assert lien(p)["identity"] == "position" and colonne(p, eid, 1) == [100, 111, 120]


def test_empreintes_classeurs_non_modifies_par_trame(page, env):
    """TRAME lit, compare, actualise et modifie des liaisons : le classeur source n'est jamais écrit (SHA-256 avant / après)."""
    fichier = env["racine"] / "Empreinte.xlsx"
    _classeur(str(fichier), _base())
    h = empreinte(fichier)
    pid = importer_position(page, env, "Empreinte.xlsx", nom="Empreinte")
    page.locator(".dm-xl-identity [data-identity-position]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    attendre_statuts(page)
    page.locator("[data-act=edit]").first.click()
    page.locator(".dm-xl-window input[name=name]").fill("Empreinte renommée")
    page.locator(".dm-xl-window button[type=submit]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    page.locator("[data-act=refresh]").click()
    expect(page.locator(".dm-xl-diff__row").first).to_be_visible(timeout=15000)
    page.locator(".dm-xl-window [data-cancel]").click()
    fermer_excel(page)
    assert empreinte(fichier) == h
    journal("empreinte-classeur-test", {"sha256_avant": h, "sha256_apres": empreinte(fichier)})
