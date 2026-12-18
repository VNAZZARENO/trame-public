"""P7-20 — clôture (D1, D2, D3) dans le vrai Workspace (vrai import par l'API, Edge, données synthétiques).
D1 : marges et ancrage PowerPoint → mêmes hauteurs de ligne que PowerPoint (21,6 / 33,6 pt) ; le cadre ne grandit pas à
chaque rendu. D2 : style « Style moyen 2 » résolu (bandes, en-tête, traits blancs). D3 : les décimales d'une colonne
importée suivent la saisie ; un format choisi au ruban est respecté ; la valeur brute n'est jamais modifiée."""
import json
import os

import pytest
from playwright.sync_api import expect

from test_slides_masquees_import import importer, trame  # noqa: F401
from test_task10_import_dimensions import LIRE, enregistrer, noeud, tableau
from tests.test_p7_20_import_cellules_vides import source_pptx

SOURCE = [21.6, 33.6, 21.6, 21.6, 33.6, 21.6]   # hauteurs mesurées dans PowerPoint réel (16.0) pour cette source

MESURE = """([id, w]) => { const s = document.querySelector('.dm-workspace-slide').getBoundingClientRect().width / w;
  const n = document.querySelector(`.dm-workspace-slide [data-dm-element-id='${id}']`), cel = {};
  n.querySelectorAll('td').forEach(td => { const c = getComputedStyle(td); cel[td.dataset.dmRow + '|' + td.dataset.dmCol] = {
    texte: td.textContent, fond: c.backgroundColor, couleur: c.color, gras: c.fontWeight, ancre: c.verticalAlign,
    marges: [c.paddingTop, c.paddingRight, c.paddingBottom, c.paddingLeft].map(v => +(parseFloat(v) / s).toFixed(2)),
    bas: (+(parseFloat(c.borderBottomWidth) / s).toFixed(2)) + ' ' + c.borderBottomColor }; });
  return { lignes: [...n.querySelectorAll('tr')].map(t => +(t.getBoundingClientRect().height / s).toFixed(2)),
           tableau: +(n.querySelector('table').getBoundingClientRect().height / s).toFixed(2),
           cadre: +(n.getBoundingClientRect().height / s).toFixed(2), cellules: cel }; }"""


def capture(nom, donnees, page=None):
    d = os.environ.get("TRAME_CAPTURES")
    if not d:
        return
    with open(os.path.join(d, nom + ".json"), "w", encoding="utf-8") as f:
        json.dump(donnees, f, ensure_ascii=False, indent=1)
    if page is not None:
        page.locator(".dm-workspace-slide").screenshot(path=os.path.join(d, nom + ".png"))


@pytest.fixture(scope="module", autouse=True)
def calculs_actifs():
    """Modèle de calcul actif (formules persistées), comme test_calc_mode ; lu au lancement du serveur de test."""
    ancien = os.environ.get("TRAME_PHASE6_CALCULATIONS")
    os.environ["TRAME_PHASE6_CALCULATIONS"] = "1"
    yield
    if ancien is None:
        os.environ.pop("TRAME_PHASE6_CALCULATIONS", None)
    else:
        os.environ["TRAME_PHASE6_CALCULATIONS"] = ancien


@pytest.fixture
def importe_source(importer, tmp_path):
    page, importe, _, _ = importer
    src = tmp_path / "cloture.pptx"
    source_pptx(src)
    m = importe(src.read_bytes(), "Cloture.pptx")
    projet = page.evaluate(LIRE, m["projet_id"])
    e = tableau(projet)
    noeud(page, e["elementId"]).wait_for()
    return page, m["projet_id"], e, projet["slideSize"]["widthPt"]


def test_d1_d2_marges_ancrage_et_style_comme_powerpoint(importe_source):
    page, pid, e, w = importe_source
    eid = e["elementId"]
    avant = page.evaluate(MESURE, [eid, w])
    capture("cloture_trame_import", avant, page)
    assert all(abs(a - b) <= 0.6 for a, b in zip(avant["lignes"], SOURCE)), avant["lignes"]        # D1 : hauteurs PowerPoint
    c = avant["cellules"]
    assert c["r1|c3"]["texte"] == "0" and c["r3|c3"]["texte"] == "5"
    assert c["r1|c3"]["ancre"] == "top"                                                             # D1 : ancrage natif
    assert c["r1|c4"]["marges"][3] == pytest.approx(7.2 - 0.5, abs=0.15)                            # 7,2 pt moins le demi-trait
    assert (c["r1|c1"]["fond"], c["r2|c1"]["fond"]) == ("rgb(208, 216, 232)", "rgb(233, 237, 244)")   # D2 : bandes
    assert c["r0|c1"]["fond"] == "rgb(79, 129, 189)" and c["r0|c1"]["couleur"] == "rgb(255, 255, 255)" and c["r0|c1"]["gras"] == "700"
    assert c["r1|c1"]["couleur"] == "rgb(0, 0, 0)"
    assert c["r0|c1"]["bas"].endswith("rgb(255, 255, 255)") and float(c["r0|c1"]["bas"].split()[0]) >= 2.5   # filet 3 pt (arrondi au pixel)
    assert c["r3|c2"]["fond"] == "rgb(245, 247, 250)" and "rgb(29, 66, 116)" in c["r3|c2"]["bas"]  # explicite : prioritaire
    assert not avant["tableau"] > avant["cadre"] + 0.6, avant                                          # tout tient dans le cadre
    enregistrer(page); page.reload(); noeud(page, eid).wait_for()                                   # Save / F5
    apres = page.evaluate(MESURE, [eid, w])
    assert apres["lignes"] == avant["lignes"] and apres["cellules"] == avant["cellules"]
    assert tableau(page.evaluate(LIRE, pid))["layout"] == e["layout"]                              # aucune croissance répétée


def valeur(page, pid, rk, ck):
    e = tableau(page.evaluate(LIRE, pid))
    return next(r for r in e["content"]["rows"] if r["rowKey"] == rk)["cells"][ck]["value"]


def saisir(page, td, texte):
    td.click()
    fx = page.get_by_role("textbox", name="Contenu de la cellule", exact=True)
    fx.fill(texte); page.keyboard.press("Enter")


def test_d3_decimales_suivent_la_saisie_format_ruban_respecte(importe_source):
    page, pid, e, _ = importe_source
    eid = e["elementId"]
    td = noeud(page, eid).locator("td[data-dm-row='r3'][data-dm-col='c3']")   # « 5 » importé : format déduit, 0 décimale
    expect(td).to_have_text("5")
    vu = {}
    for saisie, attendu in (("7,25", "7,25"), ("7,125", "7,125"), ("0,005", "0,005"), ("-12,50", "-12,50"), ("7", "7"),
                            ("-12,50", "-12,50")):
        saisir(page, td, saisie)
        expect(td).to_have_text(attendu)                                         # aucune troncature ni arrondi silencieux
        vu[saisie] = td.text_content()
    td.click(); page.keyboard.press("Escape"); page.keyboard.press("Control+z")
    expect(td).to_have_text("7")                                                   # Annuler : saisie précédente, son format
    page.keyboard.press("Control+y")
    expect(td).to_have_text("-12,50")
    enregistrer(page); page.reload(); noeud(page, eid).wait_for()                 # Save / F5
    td = noeud(page, eid).locator("td[data-dm-row='r3'][data-dm-col='c3']")
    expect(td).to_have_text("-12,50")
    assert valeur(page, pid, "r3", "c3") == -12.5                                   # valeur brute exacte
    zero = noeud(page, eid).locator("td[data-dm-row='r1'][data-dm-col='c3']")
    expect(zero).to_have_text("0")                                                 # autres cellules inchangées
    # format CHOISI au ruban : respecté, la saisie ne le change plus ; la valeur brute reste exacte
    td.click()
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Réduire les décimales", exact=True).click()
    expect(td).to_have_text("-12,5")
    saisir(page, td, "3,14159")
    expect(td).to_have_text("3,1")
    enregistrer(page)
    assert valeur(page, pid, "r3", "c3") == 3.14159
    fmt = tableau(page.evaluate(LIRE, pid))["style"]["cellStyles"]["r3"]["c3"]["format"]
    assert fmt == {"kind": "number", "decimals": 1, "currency": None}               # explicite : plus de marque auto
    capture("cloture_d3_saisies", vu, page)


def test_d3_resultat_de_formule_qui_change(importe_source):
    page, pid, e, _ = importe_source
    eid = e["elementId"]
    cellule = lambda rk: noeud(page, eid).locator(f"td[data-dm-row='{rk}'][data-dm-col='c3']")   # noqa: E731
    assert page.evaluate("() => !!(window.DeckMaker.calculationModel && window.DeckMaker.calculationModel.enabled())")
    saisir(page, cellule("r5"), "=C4*1,5")                                          # C4 = « 5 » (ligne r3, en-tête = ligne 1)
    expect(cellule("r5")).to_have_text("7,5")                                       # format déduit : 1 décimale affichée
    saisir(page, cellule("r3"), "7")
    expect(cellule("r5")).to_have_text("10,5")                                      # résultat qui change : jamais arrondi
    saisir(page, cellule("r3"), "6")
    expect(cellule("r5")).to_have_text("9")
    saisir(page, cellule("r3"), "6,12")                                             # (« 6,123 » : nombre ambigu, gardé en texte)
    expect(cellule("r5")).to_have_text("9,18")
    enregistrer(page); page.reload(); noeud(page, eid).wait_for()
    expect(cellule("r5")).to_have_text("9,18")
    assert abs(valeur(page, pid, "r5", "c3") - 9.18) < 1e-9
