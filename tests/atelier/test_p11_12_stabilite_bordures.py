"""P11-12 — les opérations de bordure ne modifient jamais la géométrie d'un tableau (position, cadre, largeurs de colonnes, hauteurs de lignes,
fusions), dans le modèle ET au rendu. Tableau collé depuis Excel (HTML synthétique) et tableau créé dans TRAME ; données synthétiques ;
vrais exports PPTX et PDF. Cause racine : applyBorderStyle() / fitStyleChange() réajustaient (agrandissaient et remontaient) le cadre."""
import base64
import io
import json
import os
from pathlib import Path

os.environ.setdefault("TRAME_EXPORT_PPTX", "1")   # lus à la construction de Settings du serveur de test
os.environ.setdefault("TRAME_EXPORT_PDF", "1")

from pptx import Presentation  # noqa: E402

from test_p5_batch3_clipboard import app, save, trame, tables, paste  # noqa: F401, E402
from test_tableaux_excel import onglet  # noqa: E402
from test_tableaux_dimensions_bordures import bordures, crayon  # noqa: E402
from test_bordures_visibles_task07 import couleur_du_crayon, zoom  # noqa: E402

DOSSIER = Path(os.environ.get("P11_12_DOSSIER", "docs/verification/_v167"))
LIGNES = 28
MESURE = """eid => { const n = document.querySelector("[data-dm-element-id='" + eid + "']"), t = n.querySelector('table'), r = x => x.getBoundingClientRect();
  const s = r(document.querySelector('.dm-workspace-slide')), T = r(t), E = r(n), rows = [...t.rows], c0 = [...rows[0].cells];
  return {el: [E.x, E.y, E.width, E.height], table: [T.width, T.height], rows: rows.map(x => r(x).height), cols: c0.map(x => r(x).width),
          gridY: rows.map(x => r(x).top - T.top), gridX: c0.map(x => r(x).left - T.left), overflow: [T.bottom - E.bottom, T.right - E.right], slide: [s.width, s.height]}; }"""
EXPORT = """async ([id, kind, rev]) => {
  const body = kind === 'pptx' ? { revision: rev, confirmations: ['origine-indisponible'] } : { revision: rev, masquees: 'exclure' };
  const r = await fetch('api/projets/' + id + '/export.' + kind, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  if (!r.ok) throw Error(r.status + ' ' + await r.text());
  const b = new Uint8Array(await r.arrayBuffer()); let s = '';
  for (let i = 0; i < b.length; i += 32768) s += String.fromCharCode.apply(null, b.subarray(i, i + 32768));
  return btoa(s);
}"""
MINIATURE = "() => { const t = document.querySelector('.dm-workspace-thumbs table'); if (!t) return null; const r = t.getBoundingClientRect(); return [r.width, r.height]; }"
# Tolérances (px), toutes justifiées :
#  - cadre rendu / cadre enregistré : 0,01 (aucun arrondi n'intervient) ; largeur du tableau : 0,5 ;
#  - colonnes et lignes de grille (centre du trait) : au plus un demi-trait maximal (3 pt × échelle / 2) ; le trait est arrondi au pixel entier (line() / ROUND_PX) ;
#  - hauteur d'une ligne : 0,25 (arrondi des marges) + part de l'épaisseur du trait extérieur que le cadre fixe oblige à reprendre sur les lignes
#    sans hauteur imposée (frameBorderInsetPt : le demi-trait extérieur reste DANS le cadre) = 3 pt (épaisseur maximale de l'interface) / nombre de lignes ;
#  - grille verticale comparée en proportion de la hauteur du tableau (mêmes parts de cadre pour chaque ligne) ;
#  - débordement du tableau hors du cadre : 1 pixel.
TOL_ELEMENT, TOL_TABLE_W, TOL_PIXEL, TOL_LIGNE_BASE, TRAIT_MAX_PT = 0.01, 0.5, 1.05, 0.25, 3.0


def html_excel():
    lignes = []
    for i in range(1, LIGNES + 1):
        premiere = "<td class=xl65 rowspan=2>Bloc</td>" if i == 1 else ("" if i == 2 else f"<td class=xl65>Ligne {i}</td>")
        lignes.append(f"<tr height=20 style='height:15.0pt'>{premiere}" + "".join(f"<td class=xl66 x:num='{i * k}'>{i * k}</td>" for k in (1.5, 2.5, 0.3)) + "</tr>")
    return ("<html xmlns:x=\"urn:schemas-microsoft-com:office:excel\"><head><style>.xl65{font-size:8.0pt;font-family:Arial;text-align:left;}"
            ".xl66{font-size:8.0pt;font-family:Arial;text-align:right;mso-number-format:\"0.00\";}</style></head><body><table>" + "".join(lignes) + "</table></body></html>")


TEXTE = "\n".join(f"Ligne {i}\t{i * 1.5}\t{i * 2.5}\t{i * 0.3}" for i in range(1, LIGNES + 1))


def photo(page, pid, eid):
    p = save(page, pid)
    e = [x for x in tables(p) if x["elementId"] == eid][0]
    return {"layout": e["layout"], "rowStyles": e["style"].get("rowStyles"), "columnStyles": e["style"].get("columnStyles"), "merges": e["content"].get("merges"),
            "content": e["content"], "bindings": e["bindings"], "cellStyles": e["style"].get("cellStyles") or {}, "style": e["style"], "dom": page.evaluate(MESURE, eid),
            "revision": p["trame"]["revision"]}


def ecart_max(x, y):
    return max(abs(u - v) for u, v in zip(x, y))


def ecarts_dom(a, b):
    """Écarts ABSOLUS (augmentation comme diminution) entre deux mesures de rendu du même tableau."""
    ha, hb = a["table"][1], b["table"][1]
    return {"element": ecart_max(a["el"], b["el"]), "table_largeur": abs(a["table"][0] - b["table"][0]), "ligne": ecart_max(a["rows"], b["rows"]),
            "colonne": ecart_max(a["cols"], b["cols"]), "grille_x": ecart_max(a["gridX"], b["gridX"]),
            "grille_y_proportion": max(abs(u / hb - v / ha) for u, v in zip(b["gridY"], a["gridY"])) * ha,
            "debordement_apres": max(0.0, b["overflow"][0], b["overflow"][1]), "table_hauteur_vs_cadre": abs(hb - b["el"][3])}


def tolere(e, b, nom):
    if os.environ.get("P11_12_NOASSERT"):       # mode mesure seule (preuve avant correctif) : les écarts sont journalisés, rien n'est vérifié
        return
    echelle = b["slide"][1] / 540
    tol_ligne = TOL_LIGNE_BASE + TRAIT_MAX_PT * echelle / len(b["rows"])
    tol_grille = TRAIT_MAX_PT * echelle / 2 + 0.05   # une ligne de grille est le centre du trait : le rendu la déplace d'au plus un demi-trait
    assert e["element"] <= TOL_ELEMENT and e["table_largeur"] <= TOL_TABLE_W, (nom, e)
    assert e["ligne"] <= tol_ligne and e["colonne"] <= tol_grille and e["grille_x"] <= tol_grille and e["grille_y_proportion"] <= tol_grille, (nom, e, tol_ligne, tol_grille)
    assert e["debordement_apres"] <= TOL_PIXEL and e["table_hauteur_vs_cadre"] <= TOL_PIXEL, (nom, e)


def verifier(ref, cur, nom, journal):
    """Géométrie strictement identique : modèle exact ; rendu comparé en écarts ABSOLUS (augmentation comme diminution) :
    cadre, dimensions du tableau, chaque hauteur de ligne, chaque largeur de colonne, position de chaque ligne de grille, débordement."""
    assert cur["layout"] == ref["layout"], (nom, ref["layout"], cur["layout"])
    assert cur["rowStyles"] == ref["rowStyles"] and cur["columnStyles"] == ref["columnStyles"] and cur["merges"] == ref["merges"], nom
    assert cur["content"] == ref["content"] and cur["bindings"] == ref["bindings"], nom                      # données, formules, liaisons intactes
    b = cur["dom"]
    ecarts = ecarts_dom(ref["dom"], b)
    journal.append({"operation": nom, "layout": cur["layout"], "el": [round(v, 2) for v in b["el"]], "table": [round(v, 2) for v in b["table"]],
                    "debordement_px": [round(v, 2) for v in b["overflow"]], "ecarts_px": {k: round(v, 3) for k, v in ecarts.items()}})
    if os.environ.get("P11_12_DEBUG"):
        print("DBG", nom, {k: round(v, 3) for k, v in ecarts.items()}, "ref", [round(v, 1) for v in ref["dom"]["table"]], "cur", [round(v, 1) for v in b["table"]], flush=True)
    tolere(ecarts, b, nom)


def td(page, eid, row, col):
    return page.locator(f"[data-dm-element-id='{eid}'] td[data-dm-row='{row}'][data-dm-col='{col}']")


def choisir(page, eid, portee, cles):
    rows, cols = cles
    if portee == "tableau":
        td(page, eid, rows[0], cols[0]).click()
        td(page, eid, rows[0], cols[0]).click(modifiers=["Alt"])
    elif portee == "cellule":
        td(page, eid, rows[2], cols[1]).click()
    elif portee == "plage":
        td(page, eid, rows[2], cols[1]).click()
        td(page, eid, rows[4], cols[2]).click(modifiers=["Shift"])
    elif portee == "ligne":
        td(page, eid, rows[5], cols[0]).click()
        td(page, eid, rows[5], cols[-1]).click(modifiers=["Shift"])
    elif portee == "colonne":
        td(page, eid, rows[3], cols[2]).click()
        td(page, eid, rows[-1], cols[2]).click(modifiers=["Shift"])
    elif portee == "fusion":
        td(page, eid, rows[0], cols[0]).click()
        td(page, eid, rows[2], cols[2]).click(modifiers=["Shift"])


SCENARIO = [
    ("tableau", "Toutes les bordures"), ("tableau", "Épaisseur : 3 pt"), ("tableau", "Pointillés"), ("tableau", "Tirets"), ("tableau", "Trait continu"),
    ("tableau", "COULEUR"), ("tableau", "Bordure extérieure"), ("tableau", "Encadrement épais"), ("tableau", "Bordures intérieures"),
    ("tableau", "Bordures intérieures horizontales"), ("tableau", "Bordures intérieures verticales"), ("tableau", "Aucune bordure"),
    ("cellule", "Bordure inférieure épaisse"), ("cellule", "Toutes les bordures"), ("cellule", "Aucune bordure"),
    ("plage", "Bordure extérieure"), ("plage", "Épaisseur : 0,5 pt"), ("plage", "Toutes les bordures"),
    ("ligne", "Bordures haut et bas"), ("colonne", "Bordure gauche"), ("fusion", "Toutes les bordures"), ("fusion", "Encadrement épais"),
    ("tableau", "Bordures du tableau (rétablir)"),
]


def appliquer(page, operation, libelle):
    if libelle == "COULEUR":
        couleur_du_crayon(page, "#E4007C")
    elif libelle.startswith(("Épaisseur", "Pointillés", "Tirets", "Trait continu")):
        crayon(page, libelle)
    else:
        bordures(page, libelle)


def exporter(page, pid, rev, kind):
    return base64.b64decode(page.evaluate(EXPORT, [pid, kind, rev]))


def geometrie_pptx(octets):
    prs = Presentation(io.BytesIO(octets))
    t = [sh for sh in prs.slides[0].shapes if sh.has_table][0]
    return {"frame": [t.left, t.top, t.width, t.height], "cols": [c.width for c in t.table.columns], "rows": [r.height for r in t.table.rows]}


def scenario(page, pid, cas, journal, operations=None, minimum=15):
    operations = operations or SCENARIO
    eid = tables(save(page, pid))[0]["elementId"]
    ref = photo(page, pid, eid)
    cles = ([r["rowKey"] for r in ref["content"]["rows"]], [c["columnKey"] for c in ref["content"]["columns"]])
    assert ref["merges"], "le tableau de test doit contenir une fusion"
    pptx_avant = exporter(page, pid, ref["revision"], "pptx")
    mini_avant = page.evaluate(MINIATURE)
    refs_zoom = {}
    for z in (0.75, 1.5):                       # géométrie de référence à chaque palier de zoom, avant toute bordure
        zoom(page, z)
        refs_zoom[z] = page.evaluate(MESURE, eid)
    zoom(page, 1)
    ref["dom"] = refs_zoom[1] = page.evaluate(MESURE, eid)       # référence de rendu au zoom 100 % (l'échelle d'ouverture est celle de la fenêtre)
    onglet(page, "Accueil")
    precedent, changements = ref, 0
    for i, (portee, libelle) in enumerate(operations, 1):
        choisir(page, eid, portee, cles)
        appliquer(page, portee, libelle)
        cur = photo(page, pid, eid)
        if libelle == "Épaisseur : 3 pt":
            page.screenshot(path=str(DOSSIER / f"epaisseur-3pt-{cas}.png"))
        verifier(ref, cur, f"{i:02d} {portee} : {libelle}", journal)
        if json.dumps(cur["style"], sort_keys=True) != json.dumps(precedent["style"], sort_keys=True):
            changements += 1
        if portee == "cellule" and libelle == "Aucune bordure":      # cellules non concernées (à plus d'une case) : styles strictement inchangés
            avant = precedent["cellStyles"]
            for r in cles[0]:
                for c in cles[1]:
                    if abs(cles[0].index(r) - 2) > 1 or abs(cles[1].index(c) - 1) > 1:
                        assert (cur["cellStyles"].get(r) or {}).get(c) == (avant.get(r) or {}).get(c), (r, c)
        precedent = cur
    final = precedent
    assert changements >= minimum, changements
    # Undo / Redo : retour exact à l'état initial puis à l'état final, géométrie inchangée à chaque extrémité
    page.keyboard.press("Escape")
    for _ in range(changements):
        page.keyboard.press("Control+z")
    annule = photo(page, pid, eid)
    verifier(ref, annule, "undo complet", journal)
    assert annule["style"] == ref["style"], "Undo : style initial rétabli"
    page.keyboard.press("Escape")
    for _ in range(changements):
        page.keyboard.press("Control+y")
    refait = photo(page, pid, eid)
    verifier(ref, refait, "redo complet", journal)
    assert refait["style"] == final["style"], "Redo : style final rétabli"
    # zoom 75 % / 100 % / 150 % : géométrie rendue après toutes les bordures comparée à celle d'avant, au même zoom
    for z in (0.75, 1.5, 1):
        zoom(page, z)
        m = page.evaluate(MESURE, eid)
        e = ecarts_dom(refs_zoom.get(z, ref["dom"]), m)
        journal.append({"zoom": z, "ecarts_px": {k: round(v, 3) for k, v in e.items()}})
        tolere(e, m, f"zoom {z}")
    # sauvegarde et F5
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}']")
    zoom(page, 1)                                  # l'échelle d'ouverture dépend de la fenêtre : on compare au même zoom (100 %)
    onglet(page, "Accueil")
    rechargee = photo(page, pid, eid)
    verifier(ref, rechargee, "F5", journal)
    assert rechargee["style"] == final["style"]
    # miniature : le tableau y garde ses proportions
    mini_apres = page.evaluate(MINIATURE)
    if mini_avant and mini_apres:
        assert all(abs(x - y) <= 1.5 for x, y in zip(mini_avant, mini_apres)), (mini_avant, mini_apres)
    journal.append({"miniature_avant_apres": [mini_avant, mini_apres]})
    # exports réels : géométrie OOXML du tableau identique avant / après toutes les bordures ; PDF généré
    pptx_apres = exporter(page, pid, rechargee["revision"], "pptx")
    pdf = exporter(page, pid, rechargee["revision"], "pdf")
    (DOSSIER / f"p11-12-{cas}.pptx").write_bytes(pptx_apres)
    (DOSSIER / f"p11-12-{cas}.pdf").write_bytes(pdf)
    g0, g1 = geometrie_pptx(pptx_avant), geometrie_pptx(pptx_apres)
    assert g0 == g1, (g0, g1)
    assert pdf[:4] == b"%PDF"
    page.screenshot(path=str(DOSSIER / f"apres-{cas}.png"))
    journal.append({"export_pptx_avant_apres_identiques": True, "geometrie_pptx": g1, "pdf_octets": len(pdf), "changements_historique": changements})


def test_p11_12_tableau_colle_depuis_excel(app):
    DOSSIER.mkdir(parents=True, exist_ok=True)
    page, pid = app()
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    paste(page, TEXTE, html_excel())
    journal = []
    scenario(page, pid, "colle", journal)
    (DOSSIER / "mesures-colle.json").write_text(json.dumps(journal, indent=1, ensure_ascii=False), encoding="utf-8")


def creer_tableau_trame(app, lignes, hauteur):
    valeurs = [["" if (r < 2 and 0 < c < 2) or (r == 1 and c == 0) else f"V{r}/{c}" for c in range(4)] for r in range(lignes)]   # cellules à couvrir : vides
    page, pid = app([{"rows": lignes, "cols": 4, "values": valeurs, "layout": {"x": 0.03, "y": 0.03 if hauteur > 0.8 else 0.1, "width": 0.4, "height": hauteur, "rotation": 0}}])
    eid = tables(save(page, pid))[0]["elementId"]
    td(page, eid, "r1", "c1").click()
    td(page, eid, "r2", "c2").click(modifiers=["Shift"])
    onglet(page, "Disposition")
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Fusionner les cellules", exact=True).click()
    return page, pid


def test_p11_12_tableau_cree_dans_trame(app):
    """Tableau TRAME avec lignes à hauteur de cadre répartie (12 lignes) : toutes les opérations, tous les traits, y compris 3 pt."""
    DOSSIER.mkdir(parents=True, exist_ok=True)
    page, pid = creer_tableau_trame(app, 12, 0.5)
    journal = []
    scenario(page, pid, "trame", journal)
    (DOSSIER / "mesures-trame.json").write_text(json.dumps(journal, indent=1, ensure_ascii=False), encoding="utf-8")


def test_p11_12_tableau_trame_compacte_traits_courants(app):
    """Cas du défaut résiduel V165 : 28 lignes exactement à leur hauteur minimale dans le cadre (rien à répartir), toutes les opérations,
    y compris 3 pt (épaisseur maximale de l'interface) : plus aucune ligne ne grandit."""
    DOSSIER.mkdir(parents=True, exist_ok=True)
    page, pid = creer_tableau_trame(app, LIGNES, float(os.environ.get("P11_12_H", "0.9321")))
    journal = []
    scenario(page, pid, "trame-compacte", journal)
    (DOSSIER / "mesures-trame-compacte.json").write_text(json.dumps(journal, indent=1, ensure_ascii=False), encoding="utf-8")
