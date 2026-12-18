"""P11-17 (V162) — format automatique des cellules : un texte saisi ou collé dans une cellule au format numérique (Nombre, Pourcentage,
Devise) bascule cette cellule en Texte au lieu d'être refusé ; une valeur numérique compatible garde le format ; une cellule vidée garde
son format ; formules jamais lues comme du texte ; cellules reliées au DataLoader protégées. Vrai Workspace, serveur TRAME réel
(calcul activé sur le serveur), données synthétiques, vérification sur les valeurs BRUTES enregistrées.

Banc : tableau el-tab de test_task07_avance (c1 Nombre 2 déc., c2 Pourcentage 1 déc., c3 Devise EUR ; r1/c2 reliée au DataLoader)."""
import json

from test_calc_mode import calc, trame  # noqa: F401 — serveur TRAME de test (calcul activé) et faux DataLoader
from test_collage_formats_task03 import coller_dans, dernier_message, valeur
from test_personnalisation import annuler
from test_task07_avance import atelier, el_serveur, serveur, td  # noqa: F401
from test_p5_batch3_clipboard import app, save, tables, values, cell, copy_range  # noqa: F401
from test_p7_collage_special import special, toast, own  # noqa: F401
from test_tableaux_dimensions_bordures import enregistrer

TEXTE = {"kind": "text", "decimals": 0, "currency": None}
STYLE_R2C2 = {"bold": True, "color": "#C00000", "background": "#FFF2CC", "align": "right"}


def poser(page, pid):
    """État de départ : formats de colonne numériques + personnalisation graphique de r2/c2 (gras, couleur, fond)."""
    p = serveur(page, pid)
    e = next(x for x in p["slides"][0]["elements"] if x["elementId"] == "el-tab")
    cs = e["style"]["columnStyles"]
    cs["c1"]["format"] = {"kind": "number", "decimals": 2, "currency": None}
    cs["c2"]["format"] = {"kind": "percent", "decimals": 1, "currency": None}
    cs["c3"]["format"] = {"kind": "currency", "decimals": 2, "currency": "EUR"}
    e["style"]["cellStyles"] = {"r2": {"c2": dict(STYLE_R2C2)}}
    e["content"]["rows"][1]["cells"]["c1"]["value"] = 1234.5
    e["content"]["rows"][1]["cells"]["c3"]["value"] = 50
    r = page.request.put(page.url.split("/projets/")[0] + "/api/projets/" + pid, data={"projet": p, "auteur": "Test", "base": p["trame"]["revision"]})
    assert r.ok, r.text()
    page.reload()
    td(page, "r2", "c1").wait_for()
    return el_serveur(page, pid, "el-tab")


def cellule(e, row, col):
    return next(r for r in e["content"]["rows"] if r["rowKey"] == row)["cells"][col]


def format_cellule(e, row, col):
    return (((e["style"].get("cellStyles") or {}).get(row) or {}).get(col) or {}).get("format")


def format_effectif(e, row, col):
    return format_cellule(e, row, col) or e["style"]["columnStyles"][col]["format"]


def autres_cellules_identiques(avant, apres, sauf):
    for r in avant["content"]["rows"]:
        for c, cell in r["cells"].items():
            if (r["rowKey"], c) not in sauf:
                assert cellule(apres, r["rowKey"], c) == cell, (r["rowKey"], c)


def saisir(page, row, col, texte):
    td(page, row, col).click()
    page.keyboard.press("F2")
    page.wait_for_function("() => document.activeElement && document.activeElement.isContentEditable")
    page.keyboard.press("Control+a")
    if texte:
        page.keyboard.type(texte)
    else:
        page.keyboard.press("Backspace")
    page.keyboard.press("Enter")


def pas_d_erreur(page):
    textes = page.locator(".dm-workspace-toast__msg").all_inner_texts()
    assert not [t for t in textes if "attendu" in t or "refus" in t.lower() or "incompatible" in t], textes


# 1. Nombre → Texte -------------------------------------------------------------------------------------------------------

def test_nombre_vers_texte_sans_message_et_sans_toucher_le_reste(atelier):
    page, pid = atelier
    avant = poser(page, pid)
    saisir(page, "r2", "c1", "Hors périmètre")
    pas_d_erreur(page)
    enregistrer(page)
    apres = el_serveur(page, pid, "el-tab")
    assert cellule(apres, "r2", "c1")["value"] == "Hors périmètre"                       # valeur brute : le texte tel que saisi
    assert format_cellule(apres, "r2", "c1") == TEXTE                                     # format de la CELLULE seule
    assert apres["style"]["columnStyles"]["c1"]["format"]["kind"] == "number"            # la colonne garde son format
    assert format_effectif(apres, "r3", "c1")["kind"] == "number"                         # cellule voisine inchangée
    autres_cellules_identiques(avant, apres, {("r2", "c1")})
    assert td(page, "r2", "c1").inner_text() == "Hors périmètre"


# 2. Pourcentage → Texte, personnalisations conservées ----------------------------------------------------------------------

def test_pourcentage_vers_texte_conserve_les_proprietes_graphiques(atelier):
    page, pid = atelier
    avant = poser(page, pid)
    saisir(page, "r2", "c2", "n.d.")
    pas_d_erreur(page)
    enregistrer(page)
    apres = el_serveur(page, pid, "el-tab")
    assert cellule(apres, "r2", "c2")["value"] == "n.d." and format_cellule(apres, "r2", "c2") == TEXTE
    style = apres["style"]["cellStyles"]["r2"]["c2"]
    assert {k: style[k] for k in STYLE_R2C2} == STYLE_R2C2                               # gras, couleur, fond, alignement conservés
    assert cellule(apres, "r2", "c2")["bindingId"] == cellule(avant, "r2", "c2")["bindingId"]
    autres_cellules_identiques(avant, apres, {("r2", "c2")})


# 3. Devise → Texte (y compris autre devise / unité incompatible : jamais amputé ni converti) --------------------------------

def test_devise_vers_texte_et_unites_incompatibles(atelier):
    page, pid = atelier
    poser(page, pid)
    saisir(page, "r2", "c3", "À confirmer")
    saisir(page, "r3", "c3", "100 $")                                                     # autre devise que EUR
    pas_d_erreur(page)
    enregistrer(page)
    apres = el_serveur(page, pid, "el-tab")
    assert cellule(apres, "r2", "c3")["value"] == "À confirmer" and format_cellule(apres, "r2", "c3") == TEXTE
    assert cellule(apres, "r3", "c3")["value"] == "100 $" and format_cellule(apres, "r3", "c3") == TEXTE   # texte, pas 100
    saisir(page, "r3", "c2", "5 €")                                                       # devise dans une colonne %
    enregistrer(page)
    apres = el_serveur(page, pid, "el-tab")
    assert cellule(apres, "r3", "c2")["value"] == "5 €" and format_cellule(apres, "r3", "c2") == TEXTE


# 4. Saisie numérique compatible : format conservé, aucune mise à l'échelle ----------------------------------------------------

def test_saisie_numerique_garde_le_format_et_les_valeurs_brutes(atelier):
    page, pid = atelier
    poser(page, pid)
    saisir(page, "r3", "c1", "1 234,5")
    saisir(page, "r3", "c2", "12,5 %")
    saisir(page, "r3", "c3", "99 EUR")
    saisir(page, "r2", "c2", "7,25")
    pas_d_erreur(page)
    enregistrer(page)
    apres = el_serveur(page, pid, "el-tab")
    assert [cellule(apres, "r3", c)["value"] for c in ("c1", "c2", "c3")] == [1234.5, 12.5, 99]    # ni 0,125 ni 1250
    assert cellule(apres, "r2", "c2")["value"] == 7.25
    for row, col in (("r3", "c1"), ("r3", "c2"), ("r3", "c3")):
        assert format_cellule(apres, row, col) is None                                    # aucun format de cellule créé : colonne conservée
    assert apres["style"]["columnStyles"]["c2"]["format"]["kind"] == "percent"
    assert format_cellule(apres, "r2", "c2") is None and apres["style"]["cellStyles"]["r2"]["c2"]["bold"] is True


# 5. Cellule vidée : format conservé ----------------------------------------------------------------------------------------

def test_effacer_une_cellule_ne_change_pas_son_format(atelier):
    page, pid = atelier
    poser(page, pid)
    saisir(page, "r2", "c3", "")                                                          # saisie vidée
    td(page, "r2", "c1").click()
    page.keyboard.press("Delete")                                                         # effacement de la cellule sélectionnée
    enregistrer(page)
    apres = el_serveur(page, pid, "el-tab")
    assert cellule(apres, "r2", "c3")["value"] in ("", None)
    assert format_effectif(apres, "r2", "c3")["kind"] == "currency" and format_effectif(apres, "r2", "c1")["kind"] == "number"
    assert format_cellule(apres, "r2", "c3") is None
    # une cellule déjà passée en Texte reste en Texte quand on la vide (aucun retour automatique au format de colonne)
    saisir(page, "r3", "c1", "abc")
    saisir(page, "r3", "c1", "")
    enregistrer(page)
    apres = el_serveur(page, pid, "el-tab")
    assert cellule(apres, "r3", "c1")["value"] in ("", None) and format_cellule(apres, "r3", "c1") == TEXTE


# 6. Bloc mixte collé (nombres, textes, vides) : chaque cellule indépendamment ----------------------------------------------

def test_bloc_mixte_colle_cellule_par_cellule(atelier):
    page, pid = atelier
    avant = poser(page, pid)
    coller_dans(page, "r2", "c1", "5,5\tn/a\t1 000\nlibre\t\t9 $")
    assert "refusée" not in dernier_message(page)
    enregistrer(page)
    apres = el_serveur(page, pid, "el-tab")
    assert [cellule(apres, "r2", c)["value"] for c in ("c1", "c2", "c3")] == [5.5, "n/a", 1000]
    assert [cellule(apres, "r3", c)["value"] for c in ("c1", "c2", "c3")] == ["libre", "", "9 $"]
    assert format_cellule(apres, "r2", "c1") is None and format_cellule(apres, "r2", "c3") is None   # nombres : formats de colonne
    assert format_cellule(apres, "r2", "c2") == TEXTE and format_cellule(apres, "r3", "c1") == TEXTE and format_cellule(apres, "r3", "c3") == TEXTE
    assert format_cellule(apres, "r3", "c2") is None                                      # cellule vide : format conservé
    style = apres["style"]["cellStyles"]["r2"]["c2"]
    assert {k: style[k] for k in STYLE_R2C2} == STYLE_R2C2
    assert cellule(apres, "r1", "c2") == cellule(avant, "r1", "c2")                       # cellule reliée hors du bloc : intacte


# 7. Formules : jamais lues comme du texte ordinaire --------------------------------------------------------------------------

def test_formules_valides_et_invalides(atelier):
    page, pid = atelier
    avant = poser(page, pid)
    saisir(page, "r2", "c3", "=1+")                                                       # invalide : refusée, jamais enregistrée en texte
    assert "Formule invalide" in dernier_message(page)
    coller_dans(page, "r3", "c1", "=A1+B1	x")                                            # bloc : formule externe jamais lue comme du texte ordinaire
    assert "refusée" in dernier_message(page)
    enregistrer(page)
    apres = el_serveur(page, pid, "el-tab")
    assert cellule(apres, "r2", "c3") == cellule(avant, "r2", "c3") and cellule(apres, "r3", "c1") == cellule(avant, "r3", "c1")
    assert format_cellule(apres, "r2", "c3") is None and format_cellule(apres, "r3", "c1") is None   # aucune bascule en Texte
    saisir(page, "r2", "c3", "=1+1")                                                      # valide : formule calculée, format conservé
    enregistrer(page)
    apres = el_serveur(page, pid, "el-tab")
    c = cellule(apres, "r2", "c3")
    assert c["formula"]["expr"] == "=1+1" and c["value"] == 2
    assert format_effectif(apres, "r2", "c3")["kind"] == "currency" and format_cellule(apres, "r2", "c3") is None
    assert cellule(apres, "r3", "c1") == cellule(avant, "r3", "c1")


# 8. Cellule reliée au DataLoader : protégée en saisie et en collage ------------------------------------------------------------

def test_cellule_reliee_protegee(atelier):
    page, pid = atelier
    avant = poser(page, pid)
    td(page, "r1", "c2").click()
    page.keyboard.press("F2")
    assert "reliée" in dernier_message(page)                                              # saisie refusée (panneau Données)
    page.keyboard.press("Escape")
    coller_dans(page, "r1", "c1", "Texte libre\ttexte dans la liée")
    assert "protégée" in dernier_message(page)
    enregistrer(page)
    apres = el_serveur(page, pid, "el-tab")
    assert cellule(apres, "r1", "c1")["value"] == "Texte libre" and format_cellule(apres, "r1", "c1") == TEXTE
    assert cellule(apres, "r1", "c2") == cellule(avant, "r1", "c2") and format_cellule(apres, "r1", "c2") is None
    assert [b for b in apres["bindings"] if b["seriesId"]] == [b for b in avant["bindings"] if b["seriesId"]]


# 9. Undo / Redo (un pas), enregistrement et F5 -----------------------------------------------------------------------------------

def test_annuler_retablir_enregistrer_et_f5(atelier):
    page, pid = atelier
    avant = poser(page, pid)
    saisir(page, "r2", "c2", "à définir")
    enregistrer(page)
    assert format_cellule(el_serveur(page, pid, "el-tab"), "r2", "c2") == TEXTE
    annuler(page)                                                                          # un seul pas : valeur ET format reviennent
    enregistrer(page)
    apres = el_serveur(page, pid, "el-tab")
    assert cellule(apres, "r2", "c2") == cellule(avant, "r2", "c2") and format_cellule(apres, "r2", "c2") is None
    annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    td(page, "r2", "c2").wait_for()
    apres = el_serveur(page, pid, "el-tab")
    assert cellule(apres, "r2", "c2")["value"] == "à définir" and format_cellule(apres, "r2", "c2") == TEXTE
    assert td(page, "r2", "c2").inner_text() == "à définir"
    assert json.dumps(apres["style"]["cellStyles"]["r2"]["c2"], sort_keys=True).count("#C00000") == 1


# 10. Collage de plage (valeurs uniquement) : chaque cellule indépendamment ----------------------------------------------------

NUM = {"kind": "number", "decimals": 3, "currency": None}
PCT = {"kind": "percent", "decimals": 1, "currency": None}
EUR = {"kind": "currency", "decimals": 2, "currency": "EUR"}


def test_collage_de_valeurs_uniquement_texte_en_cellule_numerique(app):
    dst = {"cellStyles": {"r1": {"c1": {"bold": True, "format": NUM}, "c2": {"italic": True, "format": PCT}, "c3": {"background": "#FFFF00", "format": NUM}},
                          "r2": {"c1": {"format": EUR}, "c2": {"bold": True, "color": "#C00000", "format": PCT}, "c3": {"format": NUM}}}}
    page, pid = app([{"rows": 2, "cols": 3, "values": [["n/a", 12, None], [3.5, "à vérifier", None]]},
                     {"rows": 4, "cols": 4, "values": [[1, 2, 3, 4], [5, 6, 7, 8], [9, 10, 11, 12], [13, 14, 15, 16]], "style": dst,
                      "layout": {"x": .5, "y": .1, "width": .4, "height": .4, "rotation": 0}}])
    before = tables(save(page, pid))[1]
    page.evaluate("""()=>{window.__pasteEvents=[];document.addEventListener('paste',e=>__pasteEvents.push({trusted:e.isTrusted,types:[...e.clipboardData.types]}),true);
      window.__copyEvents=[];window.addEventListener('copy',e=>__copyEvents.push({trusted:e.isTrusted,html:e.clipboardData.getData('text/html')}))}""")
    copy_range(page, "t0", "r1", "c1", "r2", "c3")
    cell(page, "t1", "r1", "c1").click()
    special(page, "values")
    toast(page, "Valeurs collées")
    after = tables(save(page, pid))[1]
    assert values(after)[0][:2] == ["n/a", 12] and values(after)[1][:2] == [3.5, "à vérifier"] and values(after)[0][2] in ("", None) and values(after)[1][2] in ("", None)      # valeurs brutes
    assert own(after, "r1", "c1")["format"] == TEXTE and own(after, "r2", "c2")["format"] == TEXTE         # texte → Texte, cellule par cellule
    assert own(after, "r1", "c2")["format"] == PCT and own(after, "r2", "c1")["format"] == EUR              # nombres : formats de destination conservés
    assert own(after, "r1", "c3")["format"] == NUM and own(after, "r2", "c3")["format"] == NUM              # cellules vides : format conservé
    assert own(after, "r1", "c1")["bold"] is True and own(after, "r2", "c2")["color"] == "#C00000"          # personnalisations conservées
    assert values(after)[2:] == values(before)[2:]                                                         # autres lignes intactes
    page.keyboard.press("Control+z")
    after_undo = tables(save(page, pid))[1]
    assert values(after_undo) == values(before) and own(after_undo, "r1", "c1")["format"] == NUM


# 11. Exports PowerPoint et PDF : rendu des cellules passées en Texte et des cellules numériques conservé ------------------------

def _exporter(projet, fmt):
    import tempfile
    from pathlib import Path
    from fastapi.testclient import TestClient
    from config import Settings
    from trame import projets
    from trame_api import creer_app
    with tempfile.TemporaryDirectory() as tmp:
        r = Settings(data_dir=Path(tmp) / "data", dataloader_url="http://127.0.0.1:9/api", export_pdf=True, export_pptx=True)
        (r.data_dir / "images").mkdir(parents=True)
        cree = projets.creer(r, projet, "Format automatique")
        rep = TestClient(creer_app(r)).post(f"/api/projets/{cree['projectId']}/export.{fmt}",
                                            json={"revision": cree["trame"]["revision"], "confirmations": ["origine-indisponible"]})
        assert rep.status_code == 200, (rep.status_code, rep.text[:300])
        return rep.content


def test_exports_pptx_et_pdf_conservent_le_rendu(atelier):
    import io
    from pptx import Presentation
    page, pid = atelier
    poser(page, pid)
    saisir(page, "r2", "c1", "Hors périmètre")                                           # Nombre → Texte
    saisir(page, "r2", "c2", "n.d.")                                                      # Pourcentage → Texte (gras / couleur conservés)
    saisir(page, "r3", "c2", "12,5 %")                                                    # compatible : reste un pourcentage
    saisir(page, "r3", "c3", "99 EUR")                                                    # compatible : reste une devise
    enregistrer(page)
    projet = serveur(page, pid)
    prs = Presentation(io.BytesIO(_exporter(projet, "pptx")))
    table = next(sh for sh in prs.slides[0].shapes if sh.has_table and "el-tab" in sh.name).table
    lignes = [[c.text for c in row.cells] for row in table.rows]
    plat = [t.replace(" ", " ").replace(" ", " ") for ligne in lignes for t in ligne]
    assert "Hors périmètre" in plat and "n.d." in plat                                    # textes tels que saisis
    assert "12,5 %" in plat and any(t.startswith("99,00") and "€" in t for t in plat), plat   # formats numériques conservés
    cellule_nd = next(c for row in table.rows for c in row.cells if c.text == "n.d.")
    run = cellule_nd.text_frame.paragraphs[0].runs[0]
    assert run.font.bold is True and str(run.font.color.rgb) == "C00000"                  # personnalisation conservée à l'export
    pdf = _exporter(projet, "pdf")
    assert pdf[:5] == b"%PDF-" and len(pdf) > 2000
    try:
        from pypdf import PdfReader
        texte = " ".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(pdf)).pages)
        assert "Hors périmètre" in texte and "n.d." in texte
    except ImportError:
        pass
