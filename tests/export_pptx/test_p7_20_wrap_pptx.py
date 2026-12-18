"""P7-20 final — export PowerPoint : TOUTE cellule garde son texte intégral et ses sauts de ligne saisis (a:br) ; PowerPoint
renvoie nativement le texte d'une cellule ; les hauteurs sont mesurées avec les métriques de la police (comme le navigateur) ;
l'ancienne clé CellStyle.wrap est historique et ne change rien. Données synthétiques."""
from __future__ import annotations

import copy
import io

from pptx import Presentation
from pptx.oxml.ns import qn

from conftest import fixture_projet, sans_genres

LIGNES = ["Commentaire de gestion du trimestre", "Deuxième ligne saisie " + "très longue " * 12 + "fin.",
          "IdentifiantSansEspace" * 6]
TEXTE = "\n".join(LIGNES)


def preparer(wrap, texte=TEXTE):
    p = sans_genres(fixture_projet(), "chart")
    e = next(x for x in p["slides"][1]["elements"] if x["kind"] == "table")
    r, c = e["content"]["rows"][1], e["content"]["columns"][0]
    r["cells"][c["columnKey"]] = {"value": texte, "bindingId": None}
    if wrap is not None:   # clé historique (true ou false) : sans effet sur l'export
        e["style"].setdefault("cellStyles", {}).setdefault(r["rowKey"], {}).setdefault(c["columnKey"], {})["wrap"] = wrap
    return p, e


def exporter(client, enregistrer, projet):
    p = enregistrer(projet)
    rep = client.post(f"/api/projets/{p['projectId']}/export.pptx", json={"revision": p["trame"]["revision"]})
    assert rep.status_code == 200, rep.text
    table = next(sh for sh in list(Presentation(io.BytesIO(rep.content)).slides)[1].shapes if sh.has_table).table
    return p, table


def paragraphe(t):
    return t.cell(1, 0)._tc.find(qn("a:txBody")).find(qn("a:p"))


def test_toute_cellule_texte_integral_sauts_de_ligne_et_cle_historique_sans_effet(client, enregistrer):
    sorties = [exporter(client, enregistrer, preparer(w)[0]) for w in (None, True, False)]
    _, court = exporter(client, enregistrer, preparer(None, "x")[0])
    for p, t in sorties:
        para = paragraphe(t)
        assert len(para.findall(qn("a:br"))) == len(LIGNES) - 1                     # sauts de ligne saisis gardés
        assert [x.text for x in para.iter(qn("a:t"))] == LIGNES                      # aucun caractère perdu
        assert t.rows[1].height > court.rows[1].height                               # la ligne grandit avec le texte
        e = next(x for x in p["slides"][1]["elements"] if x["kind"] == "table")
        assert e["content"]["rows"][1]["cells"][e["content"]["columns"][0]["columnKey"]]["value"] == TEXTE   # valeur intacte
    assert len({tuple(r.height for r in t.rows) for _, t in sorties}) == 1           # wrap absent, true ou false : identique


# ---- finalisation : fusions verticales et fusions sans renvoi (parité avec table-render.js › naturalHeights) ----
VLONG = "Fusion verticale renvoyee " + "texte long " * 150 + "fin"   # assez long pour manquer de place


def fusion_verticale(wrap, texte: str = VLONG):
    p = sans_genres(fixture_projet(), "chart")
    e = next(x for x in p["slides"][1]["elements"] if x["kind"] == "table")
    rows, c = e["content"]["rows"], e["content"]["columns"][0]["columnKey"]
    for r in rows:
        r["cells"][c] = {"value": "x", "bindingId": None}
    rows[0]["cells"][c] = {"value": texte, "bindingId": None}
    rows[1]["cells"][c] = {"value": None, "bindingId": None}
    e["content"]["merges"] = [m for m in e["content"].get("merges", []) if m["columnKey"] != c and m["rowKey"] not in (rows[0]["rowKey"], rows[1]["rowKey"])]
    e["content"]["merges"].append({"rowKey": rows[0]["rowKey"], "columnKey": c, "rowSpan": 2, "colSpan": 1})
    if wrap:   # clé historique : sans effet
        e["style"].setdefault("cellStyles", {}).setdefault(rows[0]["rowKey"], {}).setdefault(c, {})["wrap"] = True
    return p


def test_fusion_verticale_lignes_agrandies_texte_integral(client, enregistrer):
    _, t_court = exporter(client, enregistrer, fusion_verticale(False, "x"))
    _, t_on = exporter(client, enregistrer, fusion_verticale(True))
    _, t_off = exporter(client, enregistrer, fusion_verticale(False))
    for t in (t_on, t_off):
        assert t.cell(0, 0).is_merge_origin and t.cell(0, 0).span_height == 2 and t.cell(1, 0).is_spanned
        assert "".join(x.text for x in t.cell(0, 0)._tc.iter(qn("a:t"))) == VLONG          # texte intégral
    deux = lambda t: t.rows[0].height + t.rows[1].height
    assert deux(t_on) > deux(t_court) and deux(t_on) == deux(t_off)   # la fusion porte son texte ; clé historique sans effet
