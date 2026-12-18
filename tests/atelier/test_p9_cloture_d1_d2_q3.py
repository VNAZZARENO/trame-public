"""Phase 9 batch 01, clôture — D1, D2, Q3 sur le vrai Workspace (serveur Trame réel, Edge, données synthétiques).

D1 : retirer le dernier côté d'une bordure de cadre ne coche jamais les quatre côtés (texte, graphique, sélection
     multiple) ; OFF / ON gardent la configuration ; Undo/Redo, F5.
D2 : un connecteur attaché à une zone de texte qui s'agrandit (P9-04) suit le cadre définitif dans la même transaction
     (bas et côté gauche) ; Undo/Redo, F5, export PowerPoint.
Q3 : contour d'une forme : OFF garde couleur, épaisseur, tirets (style.restoreStroke), ON les restitue ; tous les accès
     (Police › Bordures, Dessin › Contour « Sans contour ») synchronisés ; F5, Undo/Redo, duplication ; contrat 422.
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
from aides_ruban import choisir_couleur, ouvrir_palette

AUCUN = dict.fromkeys(("top", "right", "bottom", "left"), False)
TOUS = dict.fromkeys(("top", "right", "bottom", "left"), True)
TEXTES = """[['tx-1', .05, .62, .26, .14], ['tx-2', .36, .62, .22, .12]].map(([id, x, y, width, height]) => {
  const e = U.createElement('text'); Object.assign(e, {elementId: id, name: id, layout: {x, y, width, height, rotation: 0}}); return e; })
  .concat([Object.assign(U.createElement('shape'), {elementId: 'sh-1', name: 'sh-1', layout: {x: .82, y: .62, width: .12, height: .12, rotation: 0}})])"""
OBJETS_D2 = """(() => {
  const t = U.createElement('text'); Object.assign(t, {elementId: 'tx-c', name: 'tx-c', layout: {x: .40, y: .10, width: .20, height: .08, rotation: 0}});
  t.style.fontSizePt = 14; t.content = {text: 'Court', paragraphs: [{runs: [{text: 'Court', style: {}}], level: 0, list: null}]};
  const s = U.createElement('shape'); Object.assign(s, {elementId: 'sh-d', name: 'sh-d', layout: {x: .45, y: .80, width: .10, height: .10, rotation: 0}});
  const g = U.createElement('shape'); Object.assign(g, {elementId: 'sh-g', name: 'sh-g', layout: {x: .05, y: .10, width: .10, height: .10, rotation: 0}});
  return [t, s, g]; })()"""
# Connecteurs attachés posés par le moteur du Workspace (chargé sur la page de la présentation seulement)
ATTACHER = """async id => { const U = DeckMaker.utils, R = DeckMaker.workspace.render;
  const p = await (await fetch('api/projets/' + id)).json(); R.setSlideSize(U.slideSize(p));
  const e = Object.fromEntries(p.slides[0].elements.map(x => [x.elementId, x]));
  const lien = (cid, a, sa, b, sb) => { const c = U.createElement('shape'); c.elementId = cid; c.name = cid;
    c.content = {shapeType: 'connector', connector: {route: 'straight', start: {elementId: a.elementId, site: sa, exit: sa, x: 0, y: 0}, end: {elementId: b.elementId, site: sb, exit: sb, x: 1, y: 1}}};
    c.style = {fill: null, stroke: '#24528F', strokeWidthPt: 1}; R.connectors.place(c, R.connectors.anchor(a, sa).point, R.connectors.anchor(b, sb).point); return c; };
  p.slides[0].elements.push(lien('cx-bas', e['tx-c'], 'bottom', e['sh-d'], 'top'), lien('cx-gauche', e['tx-c'], 'left', e['sh-g'], 'right'));
  const r = await fetch('api/projets/' + id, {method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw Error(await r.text()); }"""


def els(page, pid):
    return {e["elementId"]: e for e in serveur(page, pid)["slides"][0]["elements"]}


def cotes(page, pid, eid):
    return els(page, pid)[eid]["style"].get("frameBorder")


def clic_cote(page, libelle):
    m = bordures(page)
    m.locator(f"[aria-label='Bordure {libelle}']").click()
    return m


def test_d1_dernier_cote_retire_jamais_quatre_cotes(ws):  # noqa: F811
    page, pid = ws(elements_de_test(), ajouts=TEXTES)
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tx-1']")
    # Zone de texte : gauche seul, puis gauche retiré → plus aucune bordure visible (jamais les quatre)
    choisir(page, 'tx-1')
    m = clic_cote(page, "gauche")
    m.locator("[aria-label='Bordure gauche']").click()                  # le menu reste ouvert
    assert all(m.locator(f"[aria-label='Bordure {c}']").get_attribute("aria-pressed") == "false" for c in ("haut", "droite", "bas", "gauche"))
    capture(page, "D1-dernier-cote-retire-menu")
    page.keyboard.press("Escape")
    enregistrer(page)
    fb = cotes(page, pid, 'tx-1')
    assert fb["sides"] == AUCUN, fb
    assert calque(page, 'tx-1') is None                                  # plus aucune bordure visible
    # Quatre côtés un par un, puis OFF / ON : configuration conservée
    m = bordures(page)
    for c in ("haut", "droite", "bas", "gauche"):
        m.locator(f"[aria-label='Bordure {c}']").click()
    m.locator(".dm-workspace-frame-picker__switch").click()             # OFF
    page.keyboard.press("Escape")
    enregistrer(page)
    assert cotes(page, pid, 'tx-1') == dict(fb, enabled=False, sides=TOUS)
    bordures(page).locator(".dm-workspace-frame-picker__switch").click()   # ON
    page.keyboard.press("Escape")
    enregistrer(page)
    assert cotes(page, pid, 'tx-1') == dict(fb, enabled=True, sides=TOUS)
    capture(page, "D1-quatre-cotes-un-par-un")
    # Graphique : bas seul puis retiré
    choisir(page, 'el-pie')
    m = clic_cote(page, "bas")
    m.locator("[aria-label='Bordure bas']").click()
    page.keyboard.press("Escape")
    enregistrer(page)
    assert cotes(page, pid, 'el-pie')["sides"] == AUCUN and calque(page, 'el-pie') is None
    # Sélection multiple : deux objets avec la seule bordure gauche ; retirer « gauche » ne coche rien d'autre
    for eid in ('tx-2', 'el-courbe'):
        choisir(page, eid)
        clic_cote(page, "gauche")
        page.keyboard.press("Escape")
    choisir(page, 'el-courbe', 'tx-2')
    clic_cote(page, "gauche")
    page.keyboard.press("Escape")
    enregistrer(page)
    assert cotes(page, pid, 'tx-2')["sides"] == AUCUN and cotes(page, pid, 'el-courbe')["sides"] == AUCUN
    # Undo / Redo (un pas pour la sélection multiple), F5
    page.keyboard.press("Escape")
    page.keyboard.press("Control+z")
    enregistrer(page)
    assert cotes(page, pid, 'tx-2')["sides"]["left"] and cotes(page, pid, 'el-courbe')["sides"]["left"]
    page.keyboard.press("Control+y")
    enregistrer(page)
    final = els(page, pid)
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tx-1']")
    assert els(page, pid) == final and final['tx-2']['style']['frameBorder']['sides'] == AUCUN


def extremites(page, pid):
    """Points d'attache des connecteurs (pt) et ancrages attendus sur la zone de texte, calculés par le moteur."""
    return page.evaluate("""async id => { const p = await (await fetch('api/projets/' + id)).json(), R = DeckMaker.workspace.render.connectors;
      DeckMaker.workspace.render.setSlideSize(DeckMaker.utils.slideSize(p));
      const e = Object.fromEntries(p.slides[0].elements.map(x => [x.elementId, x]));
      const pt = (c) => R.endPoint(e[c], e[c].content.connector.start);
      return {bas: [pt('cx-bas'), R.anchor(e['tx-c'], 'bottom').point], gauche: [pt('cx-gauche'), R.anchor(e['tx-c'], 'left').point]}; }""", pid)


def proches(a, b):
    return abs(a[0] - b[0]) < 0.5 and abs(a[1] - b[1]) < 0.5


def test_d2_connecteurs_suivent_l_agrandissement_meme_transaction(ws):  # noqa: F811
    page, pid = ws([], ajouts=OBJETS_D2)
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tx-c']")
    page.evaluate(ATTACHER, pid)
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='cx-bas']")
    avant = els(page, pid)
    x0 = extremites(page, pid)
    assert proches(*x0["bas"]) and proches(*x0["gauche"])
    saisir(page, 'tx-c', LONG)                                          # une seule modification : la saisie
    enregistrer(page)
    apres = els(page, pid)
    assert apres['tx-c']['layout']['height'] > avant['tx-c']['layout']['height']
    x1 = extremites(page, pid)
    assert proches(*x1["bas"]), ("bas", x1["bas"])                      # le connecteur suit le bas définitif
    assert proches(*x1["gauche"]), ("gauche", x1["gauche"])             # et le milieu du côté gauche
    assert x1["bas"][1][1] > x0["bas"][1][1] + 5
    assert apres['sh-d']['layout'] == avant['sh-d']['layout'] and apres['sh-g']['layout'] == avant['sh-g']['layout']
    capture(page, "D2-connecteurs-apres-agrandissement")
    # Undo : texte, cadre et connecteurs reviennent ensemble ; Redo : ensemble
    page.keyboard.press("Escape")
    page.keyboard.press("Control+z")
    enregistrer(page)
    assert els(page, pid) == avant
    page.keyboard.press("Control+y")
    enregistrer(page)
    assert els(page, pid) == apres
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tx-c']")
    assert els(page, pid) == apres and proches(*extremites(page, pid)["bas"])
    # Export : le connecteur natif part du bas de la zone de texte agrandie
    ns = {"p": "http://schemas.openxmlformats.org/presentationml/2006/main", "a": "http://schemas.openxmlformats.org/drawingml/2006/main"}
    xml = etree.fromstring(zipfile.ZipFile(io.BytesIO(exporter(page, pid))).read("ppt/slides/slide1.xml"))
    tx = xml.xpath("//p:sp[p:nvSpPr/p:cNvPr/@name='tx-c']/p:spPr/a:xfrm", namespaces=ns)[0]
    cx = xml.xpath("//p:cxnSp[p:nvCxnSpPr/p:cNvPr/@name='cx-bas']/p:spPr/a:xfrm", namespaces=ns)[0]
    bas_texte = int(tx.find("a:off", ns).get("y")) + int(tx.find("a:ext", ns).get("cy"))
    assert abs(int(cx.find("a:off", ns).get("y")) - bas_texte) < 12700


def test_q3_contour_forme_memorise_off_on(ws):  # noqa: F811
    page, pid = ws(elements_de_test()[:1], ajouts=TEXTES)
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='sh-1']")
    choisir(page, 'sh-1')
    choisir_couleur(page, "Couleur des bordures", "#C00000")
    style_menu(page, "Épaisseur : 2 pt")
    style_menu(page, "Pointillés")
    enregistrer(page)
    rouge = els(page, pid)['sh-1']['style']
    assert (rouge['stroke'], rouge['strokeWidthPt'], rouge['strokeDash']) == ('#C00000', 2, 'dotted')
    # OFF : contour invisible, réglages conservés
    inter = bordures(page).locator(".dm-workspace-frame-picker__switch")
    inter.click()
    capture(page, "Q3-contour-off-memorise")
    page.keyboard.press("Escape")
    enregistrer(page)
    off = els(page, pid)['sh-1']['style']
    assert off == dict(rouge, stroke=None, restoreStroke='#C00000'), off
    # F5 puis ON : restitution exacte
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='sh-1']")
    assert els(page, pid)['sh-1']['style'] == off
    choisir(page, 'sh-1')
    bordures(page).locator(".dm-workspace-frame-picker__switch").click()
    page.keyboard.press("Escape")
    enregistrer(page)
    assert els(page, pid)['sh-1']['style'] == rouge
    capture(page, "Q3-contour-on-restitue")
    # Undo / Redo de ON
    page.keyboard.press("Escape")
    page.keyboard.press("Control+z")
    enregistrer(page)
    assert els(page, pid)['sh-1']['style'] == off
    page.keyboard.press("Control+y")
    enregistrer(page)
    assert els(page, pid)['sh-1']['style'] == rouge
    # Accès historique synchronisé : Dessin › Contour « Sans contour » mémorise aussi ; Police › Bordures restitue
    choisir(page, 'sh-1')
    ouvrir_palette(page, "Contour").locator(".dm-palette__none").click()
    enregistrer(page)
    assert els(page, pid)['sh-1']['style'] == off
    assert bordures(page).locator(".dm-workspace-frame-picker__switch").get_attribute("aria-checked") == "false"
    page.keyboard.press("Escape")
    # Duplication pendant OFF : la copie garde la mémoire
    choisir(page, 'sh-1')
    page.keyboard.press("Control+d")
    enregistrer(page)
    copies = [e for e in els(page, pid).values() if e['kind'] == 'shape' and e['elementId'] != 'sh-1']
    assert len(copies) == 1 and copies[0]['style'] == off
    # Contrat : restoreStroke invalide refusé (JS et serveur, HTTP 422), valide accepté
    url = page.url.split("/projets/")[0] + f"/api/projets/{pid}"
    for valeur, attendu in (("rouge", [False, 422]), (5, [False, 422]), ("#12B76A", [True, 200])):
        p = page.request.get(url).json()
        next(x for x in p["slides"][0]["elements"] if x["elementId"] == 'sh-1')["style"]["restoreStroke"] = valeur
        js = page.evaluate("p => DeckMaker.utils.validateProject(p).ok", p)
        r = page.request.put(url, data={"projet": p, "auteur": "Test", "base": p["trame"]["revision"]})
        assert [js, r.status] == attendu, (valeur, js, r.status)
