"""TASK 10 (complément import) — hauteurs de lignes et fusions d'un tableau PowerPoint : source PPTX, JSON, rendu Trame.

Vraie application (Edge), vrai import par l'API (rendu LibreOffice remplacé par le faux rendu des tests serveur).
Tableau de 5 colonnes inégales et 7 lignes de hauteurs explicites inégales (en-tête compris) ; fusions représentables
(2 × 2, horizontale, verticale) et non représentables (traversant l'en-tête ; cellule couverte non vide), texte long,
une zone de texte indépendante. Les constats mesurés vont dans le fichier TRAME_CONSTATS (journal du rapport).
"""
import io
import json
import os

from pptx import Presentation
from pptx.util import Emu, Inches

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, enregistrer, noeud
from test_slides_masquees_import import importer  # noqa: F401 — import réel d'un .pptx, faux rendu

LARGEURS = [1.0, 2.0, 1.0, 1.5, 1.5]                       # pouces
HAUTEURS = [0.5, 0.3, 0.8, 0.3, 0.6, 0.4, 0.4]             # pouces, en-tête d'abord
TEXTES = [["Fonds", "Commentaire", "Perf.", "Risque", "Note"],
          ["", "court", "1,5", "Bloc H", ""],
          ["B", "texte long " * 6, "2,0", "3", "y"],
          ["C", "12,5", "", "4", "z"],
          ["D", "", "", "5", "w"],
          ["Bloc V", "e", "6,1", "f", "Haut"],
          ["", "g", "7,2", "h", "caché"]]
FUSIONS = [{"rowKey": "r1", "columnKey": "c4", "rowSpan": 1, "colSpan": 2},   # horizontale
           {"rowKey": "r3", "columnKey": "c2", "rowSpan": 2, "colSpan": 2},   # 2 × 2
           {"rowKey": "r5", "columnKey": "c1", "rowSpan": 2, "colSpan": 1}]   # verticale
COUVERTES = [("r1", "c5"), ("r3", "c3"), ("r4", "c2"), ("r4", "c3"), ("r6", "c1")]
LIRE = "id => fetch('api/projets/' + id).then(r => r.json())"


def pptx_tableau():
    pres = Presentation()
    pres.slide_width, pres.slide_height = Emu(12192000), Emu(6858000)
    d = pres.slides.add_slide(pres.slide_layouts[6])
    t = d.shapes.add_table(len(HAUTEURS), len(LARGEURS), Inches(0.5), Inches(0.5), Inches(sum(LARGEURS)), Inches(sum(HAUTEURS))).table
    for i, w in enumerate(LARGEURS):
        t.columns[i].width = Inches(w)
    for i, h in enumerate(HAUTEURS):
        t.rows[i].height = Inches(h)
    for (r0, c0), (r1, c1) in (((0, 0), (1, 0)), ((1, 3), (1, 4)), ((3, 1), (4, 2)), ((5, 0), (6, 0)), ((5, 4), (6, 4))):
        t.cell(r0, c0).merge(t.cell(r1, c1))
    for r, ligne in enumerate(TEXTES):                                       # textes posés APRÈS les fusions
        for c, v in enumerate(ligne):
            t.cell(r, c).text = v
    t.cell(1, 4).margin_left = Inches(0.3)
    z = d.shapes.add_textbox(Inches(9), Inches(0.5), Inches(3), Inches(0.6))
    z.name = "Note indépendante"
    z.text_frame.text = "Commentaire hors tableau"
    tampon = io.BytesIO()
    pres.save(tampon)
    return tampon.getvalue()


def tableau(p):
    return next(x for x in p["slides"][0]["elements"] if x["kind"] == "table")


def rendu(page, eid):
    return page.evaluate("""id => { const s = document.querySelector('.dm-workspace-slide').getBoundingClientRect().width / 960;
      const n = document.querySelector(`.dm-workspace-slide [data-dm-element-id='${id}']`);
      return { lignes: [...n.querySelectorAll('tr')].map(t => +(t.getBoundingClientRect().height / s).toFixed(1)),
               colonnes: [...n.querySelectorAll('tbody tr:first-child td')].map(t => +(t.getBoundingClientRect().width / s).toFixed(1)),
               cadre: +(n.getBoundingClientRect().height / s).toFixed(1), cellules_corps: n.querySelectorAll('tbody td').length,
               fusions: [...n.querySelectorAll('td.dm-workspace-table__merged')].map(t => [t.dataset.dmRow, t.dataset.dmCol, t.rowSpan, t.colSpan]) }; }""", eid)


def valeurs(e):
    return {(r["rowKey"], k): (c["value"], c["bindingId"]) for r in e["content"]["rows"] for k, c in r["cells"].items()}


def test_import_sans_entete_premiere_ligne_visible(importer):
    page, importe, _, _ = importer
    pres = Presentation(io.BytesIO(pptx_tableau()))
    table = next(s.table for s in pres.slides[0].shapes if s.has_table)
    table.first_row = False
    data = io.BytesIO()
    pres.save(data)
    result = importe(data.getvalue(), "Sans-entete.pptx")
    before = tableau(page.evaluate(LIRE, result["projet_id"]))
    assert len(before["content"]["rows"]) == len(HAUTEURS)
    assert before["content"]["rows"][0]["cells"]["c1"]["value"] == "Fonds"
    node = noeud(page, before["elementId"])
    assert node.locator("thead").count() == 0
    assert node.locator("tbody tr").first.inner_text().startswith("Fonds")
    enregistrer(page)
    page.reload()
    noeud(page, before["elementId"]).wait_for()
    assert tableau(page.evaluate(LIRE, result["projet_id"])) == before


# 1. Import fidèle : hauteurs, largeurs, fusions représentables et non représentables, contenus ----------------------
def test_dimensions_et_fusions_importees_contre_la_source(importer):
    page, importe, _, _ = importer
    m = importe(pptx_tableau(), "Tableau.pptx")
    e = tableau(page.evaluate(LIRE, m["projet_id"]))
    st, v = e["style"], valeurs(e)
    noeud(page, e["elementId"]).wait_for()
    r = rendu(page, e["elementId"])
    if os.environ.get("TRAME_CONSTATS"):
        with open(os.environ["TRAME_CONSTATS"], "w", encoding="utf-8") as f:
            json.dump({"source": {"hauteurs_pt": [round(h * 72, 1) for h in HAUTEURS], "largeurs_pt": [round(w * 72, 1) for w in LARGEURS]},
                       "json": {"rowStyles": st.get("rowStyles"), "merges": e["content"].get("merges"),
                                "widthRatio": [st["columnStyles"][f"c{i}"]["widthRatio"] for i in range(1, 6)], "description": e["description"]},
                       "rendu": r}, f, ensure_ascii=False, indent=1)
    # largeurs (déjà fidèles) et hauteurs du corps : JSON = source, à 0,01 pt près
    assert [st["columnStyles"][f"c{i}"]["widthRatio"] for i in range(1, 6)] == [round(w / sum(LARGEURS), 4) for w in LARGEURS]
    assert all(abs(a - round(w * 72, 1)) <= 1.5 for a, w in zip(r["colonnes"], LARGEURS)), r["colonnes"]
    # clôture P7-20 (D2) : bandes du style PowerPoint de la source (Style moyen 2 - Accent 1), plus le gris par défaut
    expected_rows = {f"r{i}": {"heightPt": round(h * 72, 2), "background": "#D0D8E8" if i % 2 else "#E9EDF4"} for i, h in enumerate(HAUTEURS[1:], start=1)}
    expected_rows["r0"] = {"background": "#4F81BD", "color": "#FFFFFF", "bold": True, "heightPt": round(HAUTEURS[0] * 72, 2)}   # P7-20 : hauteur de l'en-tête de la source
    assert st["rowStyles"] == expected_rows
    # fusions représentables : JSON exact ; cellules couvertes vides, sans liaison ; contenus d'origine conservés
    assert e["content"]["merges"] == FUSIONS
    assert all(v[k] == (None, None) for k in COUVERTES)
    assert v[("r1", "c4")][0] == "Bloc H" and v[("r5", "c1")][0] == "Bloc V"
    assert v[("r3", "c2")][0] == 12.5 and v[("r3", "c2")][1] is not None              # origine chiffrée : reliable
    # non représentables : cellules séparées, AUCUN contenu supprimé, cas signalés
    assert v[("r5", "c5")][0] == "Haut" and v[("r6", "c5")][0] == "caché"
    assert e["content"]["columns"][0]["header"] == "Fonds" and v[("r1", "c1")] == ("", None)   # vide dans la source : vide (P7-20, A)
    assert "ligne 1, colonne 1 (touche la ligne d'en-tête)" in e["description"]
    assert "ligne 6, colonne 5 (cellules couvertes non vides : ligne 7, colonne 5, contenu conservé)" in e["description"]
    assert v[("r2", "c2")][0] == ("texte long " * 6).strip()                           # texte long intégral
    # rendu : fusions dessinées, cellules couvertes absentes, hauteurs du corps dans les proportions de la source
    assert sorted(r["fusions"]) == sorted([["r1", "c4", 1, 2], ["r3", "c2", 2, 2], ["r5", "c1", 2, 1]])
    assert r["cellules_corps"] == 7 * 5 - len(COUVERTES)
    # P7-20 (décision A) : une cellule VIDE de la source reste vide ("") ; plus de « Non renseigné » artificiel qui,
    # renvoyé à la ligne en 72 pt, agrandissait r1. Les proportions de la source valent de nouveau pour TOUTES les lignes.
    corps, attendu = r["lignes"][1:], [h * 72 for h in HAUTEURS[1:]]
    assert all(abs(a / sum(corps) - b / sum(attendu)) <= 0.02 for a, b in zip(corps, attendu)), (corps, attendu)
    assert abs(r["cadre"] - sum(HAUTEURS) * 72) <= 1.5


# 2. Intégrité : édition, annuler / rétablir, enregistrement, rechargement ; objet indépendant intact -----------------
def test_tableau_importe_editable_et_conserve(importer):
    page, importe, _, _ = importer
    m = importe(pptx_tableau(), "Tableau.pptx")
    pid = m["projet_id"]
    avant = page.evaluate(LIRE, pid)
    e0 = tableau(avant)
    eid = e0["elementId"]
    note0 = next(x for x in avant["slides"][0]["elements"] if x["name"] == "Note indépendante")
    td = noeud(page, eid).locator("td[data-dm-row='r2'][data-dm-col='c5']")
    td.click()
    td.dblclick()
    page.keyboard.press("Control+a")
    page.keyboard.type("Y modifié")
    page.keyboard.press("Enter")
    enregistrer(page)

    def controler(valeur):
        p = page.evaluate(LIRE, pid)
        e = tableau(p)
        attendu = dict(valeurs(e0))
        attendu[("r2", "c5")] = (valeur, e0["content"]["rows"][2]["cells"]["c5"]["bindingId"])
        assert valeurs(e) == attendu                                                   # seule la cellule éditée change
        assert e["content"]["merges"] == FUSIONS and e["style"]["rowStyles"] == e0["style"]["rowStyles"]
        assert e["style"]["columnStyles"] == e0["style"]["columnStyles"] and e["bindings"] == e0["bindings"]
        assert e["layout"] == e0["layout"] and e["elementId"] == eid
        assert next(x for x in p["slides"][0]["elements"] if x["name"] == "Note indépendante") == note0
    controler("Y modifié")
    annuler(page)
    enregistrer(page)
    controler("y")
    annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}']")
    controler("Y modifié")
    r = rendu(page, eid)
    assert len(r["fusions"]) == 3 and r["cellules_corps"] == 7 * 5 - len(COUVERTES)
