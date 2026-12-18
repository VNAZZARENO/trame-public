"""P11-07 — marge intérieure horizontale par défaut des cellules de tableaux : 7,2 pt (0,1 po, marL/marR par défaut de PowerPoint) au lieu de 5 pt
quand AUCUNE marge n'est définie ; marges explicites (asymétriques) et explicitement nulles conservées ; marges verticales inchangées ; géométrie
(cadre, colonnes, lignes, fusions) et polices stables (P11-12) ; Workspace, miniatures, PPTX natif (XML marL/marR) et PDF ; import PPTX puis réimport
de l'export sans double application. Données synthétiques ; vrais exports. P11_07_NOASSERT=1 : mesure seule (journal sur le code V167)."""
import io
import json
import os
from pathlib import Path

os.environ.setdefault("TRAME_EXPORT_PPTX", "1")
os.environ.setdefault("TRAME_EXPORT_PDF", "1")

from pptx import Presentation  # noqa: E402
from pptx.util import Emu, Inches  # noqa: E402

from test_p5_batch3_clipboard import app, save, trame, tables, paste  # noqa: F401, E402
from test_tableaux_excel import onglet  # noqa: E402
from test_tableaux_dimensions_bordures import bordures, crayon  # noqa: E402
from test_bordures_visibles_task07 import zoom  # noqa: E402
from test_p11_12_stabilite_bordures import MESURE, ecarts_dom, tolere, html_excel, TEXTE, exporter, td, MINIATURE  # noqa: F401, E402
from test_slides_masquees_import import importer  # noqa: F401, E402

DOSSIER = Path(os.environ.get("P11_07_DOSSIER", "docs/verification/_v169"))
SANS_CONTROLE = bool(os.environ.get("P11_07_NOASSERT"))
PAD_DEFAUT_PT = 7.2
EMU_PT = 12700

CELLULES = """eid => { const n = document.querySelector("[data-dm-element-id='" + eid + "']"), t = n.querySelector('table');
  let s = 1; for (let a = t; a; a = a.parentElement) { const v = parseFloat(getComputedStyle(a).getPropertyValue('--dm-workspace-scale')); if (v) { s = v; break; } }
  const out = {};
  t.querySelectorAll('td').forEach(td => { const c = getComputedStyle(td), T = td.getBoundingClientRect(), r = document.createRange(); r.selectNodeContents(td);
    const R = r.getClientRects()[0];
    out[td.dataset.dmRow + '|' + td.dataset.dmCol] = {padL: +(parseFloat(c.paddingLeft) / s).toFixed(3), padR: +(parseFloat(c.paddingRight) / s).toFixed(3),
      padT: +(parseFloat(c.paddingTop) / s).toFixed(3), padB: +(parseFloat(c.paddingBottom) / s).toFixed(3), police: +(parseFloat(c.fontSize) / s).toFixed(3),
      align: c.textAlign, offL: R ? +((R.left - T.left) / s).toFixed(3) : null, offR: R ? +((T.right - R.right) / s).toFixed(3) : null,
      largeur: +(T.width / s).toFixed(2), fusion: td.rowSpan > 1 || td.colSpan > 1}; });
  return {scale: s, cellules: out}; }"""
MINI_CELLULES = """() => { const t = document.querySelector('.dm-workspace-thumbs table'); if (!t) return null;
  let s = 1; for (let a = t; a; a = a.parentElement) { const v = parseFloat(getComputedStyle(a).getPropertyValue('--dm-workspace-scale')); if (v) { s = v; break; } }
  const td = t.querySelector('td'), c = getComputedStyle(td); return {padL: +(parseFloat(c.paddingLeft) / s).toFixed(3), padR: +(parseFloat(c.paddingRight) / s).toFixed(3)}; }"""

PAD_ASYM = {"top": 2, "right": 12, "bottom": 2, "left": 3}
PAD_ZERO = {"top": 0, "right": 0, "bottom": 0, "left": 0}


def verifie(condition, *infos):
    if not SANS_CONTROLE:
        assert condition, infos


def proche(a, b, tol=0.06):
    return a is not None and abs(a - b) <= tol


def specs():
    valeurs = [["Fusion", "", "12 345,68"], ["", "", "Ligne 2"], ["Un texte nettement plus long que sa colonne pour tester le renvoi", "Nbr", "9,5 %"],
               ["Dernière", "ligne", "0,00"]]
    cellules = {"r1": {"c1": {"align": "left"}, "c3": {"align": "right", "format": {"kind": "number", "decimals": 2, "currency": None}}},
                "r3": {"c1": {"align": "left"}, "c2": {"align": "center"}, "c3": {"align": "right"}}}
    base = {"rows": 4, "cols": 3, "values": valeurs}
    return [
        {**base, "layout": {"x": 0.03, "y": 0.05, "width": 0.46, "height": 0.30, "rotation": 0},                       # t0 : marge ABSENTE, fusion r1:r2 c1:c2
         "style": {"cellStyles": {**cellules, "r4": {"c3": {"paddingPt": {"top": 2, "right": 1, "bottom": 2, "left": 20}}}}},
         "merges": [{"rowKey": "r1", "columnKey": "c1", "rowSpan": 2, "colSpan": 2}]},
        {**base, "layout": {"x": 0.52, "y": 0.05, "width": 0.46, "height": 0.30, "rotation": 0},                       # t1 : marges EXPLICITES asymétriques
         "style": {"cellPaddingPt": PAD_ASYM, "cellStyles": cellules}},
        {**base, "layout": {"x": 0.03, "y": 0.45, "width": 0.46, "height": 0.30, "rotation": 0},                        # t2 : marges explicitement NULLES
         "style": {"cellPaddingPt": PAD_ZERO, "cellStyles": cellules}},
        {"rows": 3, "cols": 3, "values": [["AB", "Texte", "1"], ["CD", "Texte", "2"], ["EF", "Texte", "3"]],            # t3 : colonne étroite, marge absente
         "layout": {"x": 0.52, "y": 0.45, "width": 0.2, "height": 0.2, "rotation": 0}},
    ]


def photo(page, eid, journal, etiquette):
    d = {"dom": page.evaluate(MESURE, eid), **page.evaluate(CELLULES, eid)}
    journal.append({"etat": etiquette, "eid": eid, "scale": d["scale"], "dom": {k: d["dom"][k] for k in ("el", "table", "rows", "cols", "gridY", "gridX", "overflow")},
                    "cellules": d["cellules"]})
    return d


def geometrie_modele(p, eid):
    e = [x for x in tables(p) if x["elementId"] == eid][0]
    return {"layout": e["layout"], "rowStyles": e["style"].get("rowStyles"), "columnStyles": e["style"].get("columnStyles"), "merges": e["content"].get("merges"),
            "content": e["content"], "bindings": e["bindings"], "cellPaddingPt": e["style"].get("cellPaddingPt"), "cellStyles": e["style"].get("cellStyles")}


def marges_pptx(octets):
    """{indice de table: {(ligne, colonne): (marL, marR, marT, marB) en pt}} lus dans le XML des cellules."""
    prs = Presentation(io.BytesIO(octets))
    out = []
    for sh in prs.slides[0].shapes:
        if sh.has_table:
            m = {}
            for i, r in enumerate(sh.table.rows):
                for j, c in enumerate(r.cells):
                    pr = c._tc.tcPr
                    if pr is not None and pr.get("marL") is not None:          # cellules couvertes par une fusion : pas de marges propres
                        m[(i, j)] = tuple(int(pr.get(a)) / EMU_PT for a in ("marL", "marR", "marT", "marB"))
            out.append(m)
    return out


def test_p11_07_origines_trame_et_excel(app):
    DOSSIER.mkdir(parents=True, exist_ok=True)
    page, pid = app(specs())
    p0 = save(page, pid)
    ids = [x["elementId"] for x in tables(p0)]
    journal, avant = [], {i: geometrie_modele(p0, i) for i in ids}
    page.screenshot(path=str(DOSSIER / "apres-trame.png"))

    # 1) marge ABSENTE = 7,2 pt ; EXPLICITE conservée ; NULLE conservée ; marges verticales inchangées ; cellule à marge propre conservée
    z = photo(page, ids[0], journal, "t0 absente")["cellules"]
    for cle, c in z.items():
        if cle != "r4|c3":
            verifie(proche(c["padL"], PAD_DEFAUT_PT) and proche(c["padR"], PAD_DEFAUT_PT), ("absente", cle, c))
    # marge EXPLICITE : le demi-trait se pose dans la marge (P7-20) : marge rendue = marge demandée à un demi-trait (0,375 pt) près
    verifie(proche(z["r4|c3"]["padL"], 20, 0.5) and proche(z["r4|c3"]["padR"], 1, 0.5), ("cellule à marge propre conservée", z["r4|c3"]))
    verifie(all(c["police"] > 0 for c in z.values()))
    z1 = photo(page, ids[1], journal, "t1 explicite")["cellules"]
    verifie(all(proche(c["padL"], 3, 0.5) and proche(c["padR"], 12, 0.5) for c in z1.values()), ("explicite asymétrique conservée", z1))
    z2 = photo(page, ids[2], journal, "t2 nulle")["cellules"]
    verifie(all(c["padL"] <= 0.01 and c["padR"] <= 0.01 for c in z2.values()), ("explicitement nulle conservée", z2))
    # 2) alignements : le texte ne touche jamais le bord (distance ≥ marge) à gauche, au centre et à droite ; cellule fusionnée comprise
    verifie(z["r3|c1"]["align"] == "left" and z["r3|c1"]["offL"] >= PAD_DEFAUT_PT - 0.1, z["r3|c1"])
    verifie(z["r3|c2"]["align"] == "center" and z["r3|c2"]["offL"] >= PAD_DEFAUT_PT - 0.1 and z["r3|c2"]["offR"] >= PAD_DEFAUT_PT - 0.1, z["r3|c2"])
    verifie(z["r3|c3"]["align"] == "right" and z["r3|c3"]["offR"] >= PAD_DEFAUT_PT - 0.1, z["r3|c3"])
    verifie(z["r1|c1"]["fusion"] and proche(z["r1|c1"]["padL"], PAD_DEFAUT_PT) and z["r1|c1"]["offL"] >= PAD_DEFAUT_PT - 0.1, z["r1|c1"])
    verifie(z["r1|c3"]["align"] == "right" and z["r1|c3"]["offR"] >= PAD_DEFAUT_PT - 0.1, ("nombre financier", z["r1|c3"]))
    # 3) colonne étroite : comportement existant (marges compactées avant toute police) ; jamais de police réduite, texte dans la cellule
    z3 = photo(page, ids[3], journal, "t3 étroite")["cellules"]
    police_nominale = z["r3|c1"]["police"]
    for cle, c in z3.items():
        verifie(proche(c["police"], police_nominale, 0.35) and c["offL"] >= -0.1 and c["offR"] >= -0.1 and c["padL"] <= PAD_DEFAUT_PT + 0.06, (cle, c))

    # 4) bordures de 0,5 à 3 pt (P11-12) : marges horizontales, cadre, colonnes, lignes inchangés
    ref = photo(page, ids[0], journal, "t0 avant bordures")
    onglet(page, "Accueil")
    for largeur in ("Épaisseur : 0,5 pt", "Épaisseur : 1 pt", "Épaisseur : 1,5 pt", "Épaisseur : 2 pt", "Épaisseur : 3 pt"):
        td(page, ids[0], "r3", "c1").click()
        td(page, ids[0], "r3", "c1").click(modifiers=["Alt"])
        crayon(page, largeur)
        bordures(page, "Toutes les bordures")
        cur = photo(page, ids[0], journal, "t0 " + largeur)
        ecarts = ecarts_dom(ref["dom"], cur["dom"])
        journal[-1]["ecarts_px"] = {k: round(v, 3) for k, v in ecarts.items()}
        tolere(ecarts, cur["dom"], largeur)
        verifie(all(proche(c["padL"], PAD_DEFAUT_PT, 0.6) and proche(c["padR"], PAD_DEFAUT_PT, 0.6) for k, c in cur["cellules"].items() if k != "r4|c3"), (largeur, cur["cellules"]))
        verifie(all(abs(c["padT"] - ref["cellules"][k]["padT"]) <= 1.7 for k, c in cur["cellules"].items()), ("marges verticales", largeur))   # demi-trait P11-12 seulement
        verifie(all(proche(c["police"], ref["cellules"][k]["police"], 0.01) for k, c in cur["cellules"].items()), ("police stable", largeur))
    apres_bord = geometrie_modele(save(page, pid), ids[0])
    for cle in ("layout", "rowStyles", "columnStyles", "merges", "content", "bindings", "cellPaddingPt"):
        verifie(apres_bord[cle] == avant[ids[0]][cle], ("modèle stable", cle))

    # 5) Undo / Redo
    page.keyboard.press("Escape")
    for _ in range(5):
        page.keyboard.press("Control+z")
    verifie(page.evaluate(CELLULES, ids[0])["cellules"]["r3|c1"]["padL"] >= 0, "undo")
    for _ in range(5):
        page.keyboard.press("Control+y")
    r = page.evaluate(CELLULES, ids[0])["cellules"]["r3|c2"]
    verifie(proche(r["padL"], PAD_DEFAUT_PT, 0.6), ("redo", r))

    # 6) zoom 75 / 100 / 150 % : la marge reste de 7,2 pt (unité du modèle, pas de pixels écran)
    for zm in (0.75, 1, 1.5):
        zoom(page, zm)
        c = page.evaluate(CELLULES, ids[1])["cellules"]["r3|c1"]
        d0 = page.evaluate(CELLULES, ids[0])["cellules"]["r4|c1"]
        verifie(proche(c["padL"], 3, 0.5) and proche(c["padR"], 12, 0.5), ("explicite au zoom", zm, c))
        verifie(proche(d0["padL"], PAD_DEFAUT_PT, 0.6), ("défaut au zoom", zm, d0))
        journal.append({"zoom": zm, "t0_r4c1": d0, "t1_r3c1": c})
    zoom(page, 1)
    onglet(page, "Accueil")

    # 7) sauvegarde + F5, miniatures
    p1 = save(page, pid)
    for i in ids:
        verifie(geometrie_modele(p1, i)["layout"] == avant[i]["layout"], ("cadre stable", i))
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{ids[0]}']")
    zoom(page, 1)
    r = page.evaluate(CELLULES, ids[0])["cellules"]["r4|c1"]
    verifie(proche(r["padL"], PAD_DEFAUT_PT, 0.6), ("F5", r))
    mini = page.evaluate(MINI_CELLULES)
    journal.append({"miniature": mini})
    verifie(mini is not None and proche(mini["padL"], PAD_DEFAUT_PT, 0.6) and proche(mini["padR"], PAD_DEFAUT_PT, 0.6), ("miniature", mini))

    # 8) exports : marges réellement écrites dans le XML PowerPoint ; PDF
    rev = save(page, pid)["trame"]["revision"]
    pptx, pdf = exporter(page, pid, rev, "pptx"), exporter(page, pid, rev, "pdf")
    (DOSSIER / "p11-07-trame.pptx").write_bytes(pptx)
    (DOSSIER / "p11-07-trame.pdf").write_bytes(pdf)
    m = marges_pptx(pptx)
    journal.append({"pptx_marges_pt": [{f"{k[0]},{k[1]}": v for k, v in t.items()} for t in m]})
    verifie(pdf[:4] == b"%PDF")
    verifie(len(m) >= 3)
    if len(m) >= 3:
        verifie(all(proche(v[0], PAD_DEFAUT_PT, 0.01) and proche(v[1], PAD_DEFAUT_PT, 0.01) for k, v in m[0].items() if k != (3, 2)), ("PPTX : défaut", m[0]))
        verifie(m[0][(3, 2)][0] == 20 and m[0][(3, 2)][1] == 1, ("PPTX : cellule à marge propre", m[0][(3, 2)]))
        verifie(all(v[0] == 3 and v[1] == 12 for v in m[1].values()), ("PPTX : explicite", m[1]))
        verifie(all(v[0] == 0 and v[1] == 0 for v in m[2].values()), ("PPTX : nulle", m[2]))

    # 9) tableau collé depuis un HTML synthétique Excel : marge absente = 7,2 pt, tableau non agrandi
    page.evaluate("()=>{window.__pasteEvents=[];document.addEventListener('paste',e=>__pasteEvents.push({trusted:e.isTrusted,types:[...e.clipboardData.types]}),true)}")   # perdu au F5
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    paste(page, TEXTE, html_excel())
    p2 = save(page, pid)
    colle = [x for x in tables(p2) if x["elementId"] not in ids][0]
    zc = photo(page, colle["elementId"], journal, "collé Excel")["cellules"]
    verifie(all(proche(c["padL"], PAD_DEFAUT_PT, 0.6) and proche(c["padR"], PAD_DEFAUT_PT, 0.6) for c in zc.values()), ("collé", list(zc.values())[:2]))
    verifie(colle["style"].get("cellPaddingPt") is None, "le collage n'écrit aucune marge (aucune double application)")
    (DOSSIER / "mesures-trame-colle.json").write_text(json.dumps(journal, indent=1, ensure_ascii=False), encoding="utf-8")
    page.screenshot(path=str(DOSSIER / "apres-colle.png"))


def pptx_synthetique():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)
    d = prs.slides.add_slide(prs.slide_layouts[6])
    t = d.shapes.add_table(3, 3, Inches(0.5), Inches(0.5), Inches(6), Inches(1.8)).table
    for i in range(3):
        for j in range(3):
            t.cell(i, j).text = f"L{i}C{j}"
    t.cell(1, 1).margin_left = Inches(0.3)        # marge propre asymétrique : 21,6 pt à gauche
    t.cell(2, 2).margin_right = 0                 # explicitement nulle à droite
    b = io.BytesIO()
    prs.save(b)
    return b.getvalue()


def test_p11_07_import_pptx_et_reimport_sans_double_application(importer):
    DOSSIER.mkdir(parents=True, exist_ok=True)
    page, importe, _, _ = importer
    m = importe(pptx_synthetique(), "marges.pptx")
    lire = "id => fetch('api/projets/' + id).then(r => r.json())"
    p = page.evaluate(lire, m["projet_id"])
    e = [x for x in p["slides"][0]["elements"] if x["kind"] == "table"][0]
    st = e["style"]
    journal = [{"import": {"cellPaddingPt": st.get("cellPaddingPt"), "cellStyles": st.get("cellStyles")}}]
    verifie(st.get("cellPaddingPt") == {"top": 3.6, "right": 7.2, "bottom": 3.6, "left": 7.2}, ("marges PowerPoint par défaut importées", st.get("cellPaddingPt")))
    propres = {(r, c): v.get("paddingPt") for r, ligne in (st.get("cellStyles") or {}).items() for c, v in ligne.items() if v.get("paddingPt")}
    verifie(propres.get(("r1", "c2"), {}).get("left") == 21.6 and propres.get(("r2", "c3"), {}).get("right") == 0, ("marges propres importées", propres))
    page.wait_for_selector(f"[data-dm-element-id='{e['elementId']}']")
    mesure = page.evaluate(CELLULES, e["elementId"])["cellules"]
    journal.append({"rendu": mesure})
    verifie(proche(mesure["r0|c1"]["padL"], 7.2, 0.6) and proche(mesure["r1|c2"]["padL"], 21.6, 0.6), ("rendu : marges importées non remplacées", mesure))
    verifie(proche(mesure["r2|c3"]["padR"], 0, 0.01), ("rendu : marge nulle conservée", mesure["r2|c3"]))
    rev = p["trame"]["revision"]
    pptx = exporter(page, m["projet_id"], rev, "pptx")
    (DOSSIER / "p11-07-import.pptx").write_bytes(pptx)
    (DOSSIER / "p11-07-import.pdf").write_bytes(exporter(page, m["projet_id"], rev, "pdf"))
    marges = marges_pptx(pptx)[0]
    journal.append({"pptx_marges_pt": {f"{k[0]},{k[1]}": v for k, v in marges.items()}})
    verifie(marges[(0, 0)][:2] == (7.2, 7.2) and marges[(1, 1)][0] == 21.6 and marges[(2, 2)][1] == 0, ("export : marges exportées", marges))
    # réimport de l'export : mêmes marges (pas de cumul, pas de remplacement par le défaut)
    m2 = importe(pptx, "reimport.pptx")
    e2 = [x for x in page.evaluate(lire, m2["projet_id"])["slides"][0]["elements"] if x["kind"] == "table"][0]
    journal.append({"reimport": {"cellPaddingPt": e2["style"].get("cellPaddingPt"), "cellStyles": e2["style"].get("cellStyles")}})
    verifie(e2["style"].get("cellPaddingPt") == st.get("cellPaddingPt"), ("réimport : marge du tableau identique", e2["style"].get("cellPaddingPt")))
    propres2 = {(r, c): v.get("paddingPt") for r, ligne in (e2["style"].get("cellStyles") or {}).items() for c, v in ligne.items() if v.get("paddingPt")}
    verifie(propres2 == propres, ("réimport : marges propres identiques", propres2, propres))
    (DOSSIER / "mesures-import.json").write_text(json.dumps(journal, indent=1, ensure_ascii=False), encoding="utf-8")
    page.screenshot(path=str(DOSSIER / "apres-import.png"))
