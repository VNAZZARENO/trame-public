"""P7-20 — dernier correctif de fidélité, dans le vrai Workspace (vrai import par l'API, Edge, données synthétiques) :
« 0 » et « 5 » affichés sans décimales, alignés à gauche comme dans la source, en-tête à la hauteur de la source,
fond et trait EXPLICITES de la cellule source rendus ; Save/F5 et Annuler/Rétablir conservent tout."""
import json
import os

from playwright.sync_api import expect

from test_slides_masquees_import import importer, trame  # noqa: F401
from test_task10_import_dimensions import LIRE, enregistrer, noeud, tableau
from tests.test_p7_20_import_cellules_vides import H, source_pptx

from test_p7_20_import_vides_workspace import mesure

STYLE = """([id, r, c]) => { const td = document.querySelector(`.dm-workspace-slide [data-dm-element-id='${id}']
  td[data-dm-row='${r}'][data-dm-col='${c}']`), s = getComputedStyle(td);
  return { texte: td.textContent, align: s.textAlign, fond: s.backgroundColor, bas: s.borderBottomWidth + ' ' + s.borderBottomColor }; }"""


def test_formats_alignement_entete_et_cellule_stylee(importer, tmp_path):
    page, importe, _, _ = importer
    src = tmp_path / "fidelite.pptx"
    source_pptx(src)
    m = importe(src.read_bytes(), "Fidelite.pptx")
    e = tableau(page.evaluate(LIRE, m["projet_id"]))
    eid, w = e["elementId"], page.evaluate(LIRE, m["projet_id"])["slideSize"]["widthPt"]
    noeud(page, eid).wait_for()
    lire = lambda r, c: page.evaluate(STYLE, [eid, r, c])   # noqa: E731
    avant = {"zero": lire("r1", "c3"), "cinq": lire("r3", "c3"), "stylee": lire("r3", "c2"), "mesure": mesure(page, eid, w)}
    assert avant["zero"]["texte"] == "0" and avant["cinq"]["texte"] == "5"                    # jamais « 0,00 » / « 5,00 »
    assert avant["zero"]["align"] == "left"                                                    # comme la source
    assert avant["stylee"]["fond"] == "rgb(245, 247, 250)"
    assert avant["stylee"]["bas"].startswith(("1.5px", "2px")) and "rgb(29, 66, 116)" in avant["stylee"]["bas"], avant
    assert abs(avant["mesure"]["lignes"][0] - H) <= 0.6, avant["mesure"]["lignes"]             # en-tête : 21,6 pt
    enregistrer(page); page.reload(); noeud(page, eid).wait_for()                               # Save / F5
    assert {"zero": lire("r1", "c3"), "cinq": lire("r3", "c3"), "stylee": lire("r3", "c2"),
            "mesure": mesure(page, eid, w)} == avant
    if os.environ.get("TRAME_CAPTURES"):                                                       # preuve de recette (facultatif)
        page.locator(".dm-workspace-slide").screenshot(path=os.path.join(os.environ["TRAME_CAPTURES"], "fidelite_trame_apres_f5.png"))
        with open(os.path.join(os.environ["TRAME_CAPTURES"], "fidelite_trame.json"), "w", encoding="utf-8") as f:
            json.dump(avant, f, ensure_ascii=False, indent=1)
    td = noeud(page, eid).locator("td[data-dm-row='r3'][data-dm-col='c3']")                    # saisie puis Annuler / Rétablir
    td.click()
    fx = page.get_by_role("textbox", name="Contenu de la cellule", exact=True)
    fx.fill("8"); page.keyboard.press("Enter")
    expect(td).to_have_text("8")
    td.click(); page.keyboard.press("Escape"); page.keyboard.press("Control+z")
    expect(td).to_have_text("5")
    page.keyboard.press("Control+y")
    expect(td).to_have_text("8")
    assert lire("r1", "c3")["texte"] == "0" and lire("r3", "c2") == avant["stylee"]
    # saisie décimale dans une colonne importée sans décimale : valeur BRUTE gardée ; depuis la clôture (D3), l'affichage
    # suit la saisie (format déduit de l'import, marqué auto)
    td.click(); fx.fill("7,25"); page.keyboard.press("Enter")
    expect(td).to_have_text("7,25")   # clôture D3 : format déduit de l'import, les décimales suivent la saisie
    enregistrer(page)
    e2 = tableau(page.evaluate(LIRE, m["projet_id"]))
    assert next(r for r in e2["content"]["rows"] if r["rowKey"] == "r3")["cells"]["c3"]["value"] == 7.25
