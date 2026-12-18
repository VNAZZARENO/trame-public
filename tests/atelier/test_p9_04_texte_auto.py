"""P9-04 — zones de texte : le cadre grandit en hauteur quand le texte ne tient plus (9 - PHASE 9.md, BUG FEATURES N°5).

Vrai serveur Trame (banc_phase4.ws), données synthétiques. Trois alignements verticaux (haut, centre, bas) conservés ;
texte court : cadre inchangé ; texte long : cadre agrandi en hauteur seulement (largeur, position, styles inchangés) ;
texte raccourci : jamais de rétrécissement. Saisie en direct, taille de police, zone verrouillée (inchangée, signalée),
bas de la slide (plafonné, signalé, aucun texte perdu), groupe, plusieurs tailles de police, zoom, Undo/Redo, F5, export.
"""
import io
import os
import zipfile
from pathlib import Path

from lxml import etree
from playwright.sync_api import expect

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur
from test_selection_alignement import enregistrer
from test_p9_02_bordures_formes import exporter

H0 = 0.14
AJOUTS = """[['tx-haut', .03, .05, .28, %s, 'top', false], ['tx-centre', .36, .05, .28, %s, 'middle', false], ['tx-bas', .69, .05, .28, %s, 'bottom', false],
  ['tx-k', .03, .62, .28, .10, 'top', true], ['tx-bord', .36, .86, .28, .10, 'top', false], ['tx-g', .69, .62, .25, .10, 'top', false]]
  .map(([id, x, y, width, height, va, locked]) => { const e = U.createElement('text');
    Object.assign(e, {elementId: id, name: id, locked, layout: {x, y, width, height, rotation: 0}}); e.style.verticalAlign = va;
    e.style.fontSizePt = 14; e.content = {text: 'Court', paragraphs: [{runs: [{text: 'Court', style: {}}], level: 0, list: null}]};
    if (id === 'tx-g') Object.assign(e, {groupId: 'grp-p9', groupName: 'Groupe P9'}); return e; })
  .concat([Object.assign(U.createElement('shape'), {elementId: 'sh-g', name: 'sh-g', groupId: 'grp-p9', groupName: 'Groupe P9',
    layout: {x: .69, y: .75, width: .1, height: .08, rotation: 0}})])
  .concat([(() => { const e = U.createElement('text'); Object.assign(e, {elementId: 'tx-multi', name: 'tx-multi',
    layout: {x: .36, y: .55, width: .28, height: .08, rotation: 0}});
    e.content = {text: 'Grand titre\\npetit texte', paragraphs: [{runs: [{text: 'Grand titre', style: {fontSizePt: 30}}], level: 0, list: null},
      {runs: [{text: 'petit texte', style: {fontSizePt: 9}}], level: 0, list: null}]}; return e; })()])""" % (H0, H0, H0)
LONG = ("Validation et tests : priorité aux tests sur un vrai serveur Trame avec un vrai navigateur. Tester une longue "
        "chaîne, des paragraphes, le passage répété, le déplacement du curseur et les limites de la slide.")
NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main", "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}


def capture(page, nom):
    dossier = os.environ.get("TRAME_P9_PREUVES")
    if dossier:
        chemin = Path(dossier) / "captures"
        chemin.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(chemin / f"{nom}.png"), animations="disabled")


def els(page, pid):
    return {e["elementId"]: e for e in serveur(page, pid)["slides"][0]["elements"]}


def noeud(page, eid):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']")


def ouvrir_edition(page, eid):
    page.keyboard.press("Escape")
    if eid == "tx-g":   # membre d'un groupe (P8-04) : double-clic, lui seul modifiable sans dissocier
        noeud(page, eid).click(position={"x": 30, "y": 20})
        noeud(page, eid).dblclick(position={"x": 30, "y": 20})
    else:
        noeud(page, eid).click(position={"x": 6, "y": 6})
        page.keyboard.press("F2")
    page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{eid}'] .dm-workspace-text__inner[contenteditable]")
    page.keyboard.press("Control+a")


def saisir(page, eid, texte, valider=True):
    ouvrir_edition(page, eid)
    page.keyboard.type(texte)
    if valider:
        page.keyboard.press("Escape")
        page.wait_for_selector(f".dm-workspace-slide [data-dm-element-id='{eid}'] .dm-workspace-text__inner:not([contenteditable])")


def geometrie(page, eid):
    """(haut, bas) du cadre et du texte à l'écran, en px."""
    return page.evaluate("""eid => { const n = document.querySelector(`.dm-workspace-slide [data-dm-element-id='${eid}']`);
      const i = n.querySelector('.dm-workspace-text__inner'), a = n.getBoundingClientRect(), b = i.getBoundingClientRect();
      return {cadre: [a.top, a.bottom], texte: [b.top, b.bottom]}; }""", eid)


def contient(page, eid):
    g = geometrie(page, eid)
    return g["texte"][0] >= g["cadre"][0] - 1 and g["texte"][1] <= g["cadre"][1] + 1


def toast(page, texte):
    expect(page.locator(".dm-workspace-toast", has_text=texte).last).to_be_visible()


def test_p9_04_cadre_agrandi_trois_alignements_jamais_reduit(ws):  # noqa: F811
    page, pid = ws([], ajouts=AJOUTS)
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tx-haut']")
    avant = els(page, pid)
    capture(page, "P9-04-1-textes-courts-trois-alignements")
    zones = ("tx-haut", "tx-centre", "tx-bas")

    # 1. Texte court : cadre inchangé
    for eid in zones:
        saisir(page, eid, "Court")
    enregistrer(page)
    assert all(els(page, pid)[eid]["layout"] == avant[eid]["layout"] for eid in zones)

    # 2. Texte long : le cadre suit pendant la saisie, puis le modèle est agrandi en hauteur seulement
    hauteurs = {}
    for eid in zones:
        ouvrir_edition(page, eid)
        page.keyboard.type(LONG)
        assert contient(page, eid), eid                                 # en direct (cadre orange autour du texte)
        if eid == "tx-haut":
            capture(page, "P9-04-2-saisie-en-cours-cadre-qui-suit")
        page.keyboard.press("Escape")
    enregistrer(page)
    long_ = els(page, pid)
    for eid in zones:
        l0, l1 = avant[eid]["layout"], long_[eid]["layout"]
        assert l1["height"] > H0 + 0.01 and {k: l1[k] for k in ("x", "y", "width", "rotation")} == {k: l0[k] for k in ("x", "y", "width", "rotation")}, eid
        assert long_[eid]["style"] == avant[eid]["style"], eid           # alignement vertical, police, couleurs
        assert contient(page, eid), eid
        hauteurs[eid] = l1["height"]
    assert len({round(h, 4) for h in hauteurs.values()}) == 1            # même texte, même hauteur quel que soit l'alignement
    capture(page, "P9-04-3-textes-longs-cadres-agrandis")

    # 3. Texte raccourci : le cadre ne se réduit pas ; l'alignement vertical place le texte dans le grand cadre
    for eid in zones:
        saisir(page, eid, "Court")
    enregistrer(page)
    court = els(page, pid)
    assert all(court[eid]["layout"]["height"] == hauteurs[eid] for eid in zones)
    g = {eid: geometrie(page, eid) for eid in zones}
    milieu = lambda p: (p[0] + p[1]) / 2
    assert g["tx-haut"]["texte"][0] - g["tx-haut"]["cadre"][0] < 12                       # haut
    assert abs(milieu(g["tx-centre"]["texte"]) - milieu(g["tx-centre"]["cadre"])) < 3      # centre
    assert g["tx-bas"]["cadre"][1] - g["tx-bas"]["texte"][1] < 12                          # bas
    capture(page, "P9-04-4-texte-raccourci-alignements-conserves")

    # 4. Undo / Redo : l'agrandissement s'annule avec le texte qui l'a provoqué (un seul pas)
    page.keyboard.press("Escape")
    for _ in range(3):
        page.keyboard.press("Control+z")                                # trois raccourcissements
    enregistrer(page)
    assert all(els(page, pid)[eid]["layout"]["height"] == hauteurs[eid] for eid in zones)
    page.keyboard.press("Control+z")                                    # texte long de tx-bas annulé avec son agrandissement
    enregistrer(page)
    u = els(page, pid)
    assert u["tx-bas"]["layout"] == avant["tx-bas"]["layout"] and u["tx-bas"]["content"]["text"] == "Court"
    for _ in range(4):
        page.keyboard.press("Control+y")
    enregistrer(page)
    assert els(page, pid) == court

    # 5. Taille de police augmentée (ruban) : le cadre suit
    saisir(page, "tx-centre", LONG)
    noeud(page, "tx-centre").click(position={"x": 6, "y": 6})
    page.get_by_role("tab", name="Accueil", exact=True).click()
    for _ in range(3):
        page.locator(".dm-workspace-ribbon [aria-label='Augmenter la taille']").click()
    enregistrer(page)
    assert els(page, pid)["tx-centre"]["layout"]["height"] > hauteurs["tx-centre"] and contient(page, "tx-centre")

    # 6. Zone verrouillée : taille inchangée, conflit signalé, texte conservé ; verrou intact
    saisir(page, "tx-k", LONG)
    toast(page, "Zone de texte verrouillée")
    enregistrer(page)
    k = els(page, pid)["tx-k"]
    assert k["layout"] == avant["tx-k"]["layout"] and k["locked"] is True and k["content"]["text"] == LONG

    # 7. Bas de la slide : cadre plafonné au bord (jamais déplacé), conflit signalé, texte conservé
    saisir(page, "tx-bord", LONG + " " + LONG)
    toast(page, "bas de la slide")
    enregistrer(page)
    b = els(page, pid)["tx-bord"]
    assert abs(b["layout"]["y"] + b["layout"]["height"] - 1) < 1e-6 and b["layout"]["y"] == avant["tx-bord"]["layout"]["y"]
    assert b["content"]["text"] == LONG + " " + LONG

    # 8. Groupe : la zone grandit, le groupe est conservé ; plusieurs tailles de police dans une même zone
    saisir(page, "tx-g", LONG)
    ouvrir_edition(page, "tx-multi")
    page.keyboard.press("End")
    page.keyboard.press("Control+End")
    page.keyboard.type(" suite")
    page.keyboard.press("Escape")
    enregistrer(page)
    fin = els(page, pid)
    assert fin["tx-g"]["layout"]["height"] > avant["tx-g"]["layout"]["height"] and fin["tx-g"]["groupId"] == "grp-p9"
    assert fin["tx-multi"]["layout"]["height"] > avant["tx-multi"]["layout"]["height"]
    assert contient(page, "tx-g") and contient(page, "tx-multi")
    capture(page, "P9-04-5-verrou-bas-de-slide-groupe-polices")

    # 9. Zoom : le cadre contient toujours le texte ; F5 : modèle et affichage conservés
    page.get_by_role("tab", name="Affichage", exact=True).click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Zoom avant", exact=True).click()
    assert all(contient(page, eid) for eid in ("tx-haut", "tx-centre", "tx-bas", "tx-g", "tx-multi"))
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tx-haut']")
    assert els(page, pid) == fin
    assert all(contient(page, eid) for eid in ("tx-haut", "tx-centre", "tx-bas", "tx-g", "tx-multi"))

    # 10. Export PowerPoint : zones de texte natives, hauteur du cadre agrandi, texte entier
    octets = exporter(page, pid)
    if os.environ.get("TRAME_P9_PREUVES"):
        (Path(os.environ["TRAME_P9_PREUVES"]) / "pptx").mkdir(parents=True, exist_ok=True)
        (Path(os.environ["TRAME_P9_PREUVES"]) / "pptx" / "P9-04_texte_auto.pptx").write_bytes(octets)
    xml = etree.fromstring(zipfile.ZipFile(io.BytesIO(octets)).read("ppt/slides/slide1.xml"))
    sp = xml.xpath("//p:sp[p:nvSpPr/p:cNvPr/@name='tx-centre']", namespaces=NS)[0]
    assert sp.find("p:nvSpPr/p:cNvSpPr", NS).get("txBox") == "1"
    assert "".join(sp.xpath(".//a:t/text()", namespaces=NS)) == LONG
    cy = int(sp.find("p:spPr/a:xfrm/a:ext", NS).get("cy"))
    assert abs(cy - fin["tx-centre"]["layout"]["height"] * 540 * 12700) < 12700   # slide 960 × 540 pt
