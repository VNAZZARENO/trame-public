"""Phase 9 batch 01 — tests croisés P9-01 à P9-04 (vrai serveur Trame, Edge, données synthétiques).

- bordures du cadre (P9-03) et agrandissement automatique (P9-04) : la bordure suit le cadre agrandi, à l'écran et à
  l'export (lignes natives aux nouveaux bords) ;
- bordures et groupes (P8-04) : la sélection d'un groupe applique la bordure à ses membres compatibles, groupe conservé ;
- bordures et objet verrouillé : réglage appliqué, verrou et cadre intacts ;
- bordures et copier / coller : la copie garde sa bordure ;
- Repérage (P9-01) et personnalisation : contours du Repérage et bordures coexistent, rien n'est enregistré par le
  Repérage ; sauvegarde, F5 et export PowerPoint.
"""
import io
import zipfile

from lxml import etree

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, serveur
from test_selection_alignement import enregistrer
from test_p9_02_bordures_formes import exporter
from test_p9_03_bordures_cadres import bordures, calque, capture, choisir, style_menu
from test_p9_04_texte_auto import LONG, saisir

AJOUTS = """[['tx-b', .05, .62, .28, .10, false, null], ['tx-k', .38, .62, .20, .10, true, null], ['tx-g', .65, .62, .14, .10, false, 'grp-x']]
  .map(([id, x, y, width, height, locked, groupId]) => { const e = U.createElement('text');
    Object.assign(e, {elementId: id, name: id, locked, layout: {x, y, width, height, rotation: 0}});
    e.content = {text: 'Court', paragraphs: [{runs: [{text: 'Court', style: {}}], level: 0, list: null}]};
    if (groupId) Object.assign(e, {groupId, groupName: 'Groupe X'}); return e; })
  .concat([Object.assign(U.createElement('shape'), {elementId: 'sh-g', name: 'sh-g', groupId: 'grp-x', groupName: 'Groupe X',
    layout: {x: .82, y: .62, width: .12, height: .10, rotation: 0}})])"""
NS = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main", "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}


def els(page, pid):
    return {e["elementId"]: e for e in serveur(page, pid)["slides"][0]["elements"]}


def cote(page, libelle):
    bordures(page).locator(f"[aria-label='Bordure {libelle}']").click()
    page.keyboard.press("Escape")


def test_p9_croise_bordures_agrandissement_groupe_verrou_copie_reperage_export(ws):  # noqa: F811
    page, pid = ws(elements_de_test(), ajouts=AJOUTS)
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tx-b']")
    avant = els(page, pid)

    # 1. Bordure gauche + bas sur tx-b, puis texte long : le cadre grandit, la bordure du bas suit le nouveau bord
    choisir(page, 'tx-b')
    cote(page, "gauche")
    cote(page, "bas")
    saisir(page, 'tx-b', LONG)
    enregistrer(page)
    b = els(page, pid)['tx-b']
    assert b['layout']['height'] > avant['tx-b']['layout']['height'] and b['style']['frameBorder']['sides'] == {"top": False, "right": False, "bottom": True, "left": True}
    bas = page.evaluate("""() => { const n = document.querySelector(".dm-workspace-slide [data-dm-element-id='tx-b']");
      const f = n.querySelector('.dm-workspace-el__frame-border').getBoundingClientRect(), c = n.getBoundingClientRect(); return [f.bottom, c.bottom]; }""")
    assert abs(bas[0] - bas[1]) < 3                                   # calque de bordure = cadre agrandi

    # 2. Groupe : clic sur un membre = tout le groupe ; Style des bordures appliqué au texte et à la forme, groupe intact
    page.keyboard.press("Escape")
    page.locator(".dm-workspace-slide [data-dm-element-id='tx-g']").click(position={"x": 10, "y": 10})
    page.get_by_role("tab", name="Accueil", exact=True).click()
    style_menu(page, "Épaisseur : 1,5 pt")
    enregistrer(page)
    g = els(page, pid)
    assert g['tx-g']['style']['frameBorder']['widthPt'] == 1.5 and g['sh-g']['style']['strokeWidthPt'] == 1.5
    assert g['tx-g']['groupId'] == g['sh-g']['groupId'] == 'grp-x' and g['tx-g']['layout'] == avant['tx-g']['layout']

    # 3. Verrouillé : bordure appliquée, verrou et cadre intacts
    choisir(page, 'tx-k')
    cote(page, "haut")
    enregistrer(page)
    k = els(page, pid)['tx-k']
    assert k['locked'] is True and k['layout'] == avant['tx-k']['layout'] and k['style']['frameBorder']['sides']['top']

    # 4. Copier / coller : la copie garde sa bordure (nouvel identifiant)
    choisir(page, 'tx-b')
    page.keyboard.press("Control+c")
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+v")
    enregistrer(page)
    copies = [e for e in els(page, pid).values() if e['kind'] == 'text' and e['elementId'] not in g]
    assert len(copies) == 1 and copies[0]['style']['frameBorder'] == b['style']['frameBorder'] and copies[0]['content']['text'] == LONG

    # 5. Repérage ON : contours du Repérage et bordure du graphique coexistent ; OFF : la bordure reste ; rien d'enregistré
    choisir(page, 'el-courbe')
    bordures(page).locator(".dm-workspace-frame-picker__switch").click()
    page.keyboard.press("Escape")
    enregistrer(page)
    modele = els(page, pid)
    page.locator("[data-ref=btnDetect]").click()
    assert calque(page, 'el-courbe') is not None and page.evaluate(
        "() => document.querySelector(\".dm-workspace-slide [data-dm-element-id='el-courbe']\").classList.contains('dm-workspace-el--detected')")
    capture(page, "P9-X-reperage-et-bordures")
    page.locator("[data-ref=btnDetect]").click()
    assert calque(page, 'el-courbe') is not None and els(page, pid) == modele

    # 6. F5 puis export : texte agrandi + lignes natives aux bords agrandis ; graphique 4 côtés = contour natif
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tx-b']")
    assert els(page, pid) == modele
    z = zipfile.ZipFile(io.BytesIO(exporter(page, pid)))
    xml = etree.fromstring(z.read("ppt/slides/slide1.xml"))
    grp = xml.xpath("//p:grpSp[p:nvGrpSpPr/p:cNvPr/@name='tx-b (bordures)']", namespaces=NS)[0]
    sp = grp.find("p:sp", NS)
    y, cy = int(sp.find("p:spPr/a:xfrm/a:off", NS).get("y")), int(sp.find("p:spPr/a:xfrm/a:ext", NS).get("cy"))
    ligne_bas = next(l for l in grp.findall("p:cxnSp", NS) if l.find(".//p:cNvPr", NS).get("descr").startswith("TRAME:bordure:bottom:"))
    assert abs(int(ligne_bas.find("p:spPr/a:xfrm/a:off", NS).get("y")) - (y + cy)) <= 2
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")]
