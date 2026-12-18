"""P10-17 — Surlignage généralisé des textes (BUG FEATURES N° 9, arbitrages du 23/11) dans la VRAIE application TRAME
(serveur isolé, faux DataLoader, données synthétiques). Un seul outil (Accueil › Police › Surlignage) :
- tableaux : cellule (liée DataLoader), plage avec cellule fusionnée et formule, tableau entier, « Aucun surlignage » — propriété
  cellStyles.highlightColor du TEXTE (span derrière les caractères), jamais le fond ; valeurs, formules, liaisons intactes ;
- plusieurs objets (zone de texte + forme + tableau) et un groupe sans dissociation : un seul pas d'annulation ;
- graphiques : titre d'axe (titleStyle, gras compris), graduations (labelStyle), étiquettes d'une série et d'un anneau (dataLabels),
  légende ; données, bornes, formats et fonds intacts ; Annuler / Rétablir ; enregistrement ; F5 ;
- contrats JS / Python (parité), anciens projets inchangés, export PowerPoint NATIF (a:highlight, aucune image) et export PDF.
Le surlignage de mots isolés DANS une cellule est une exclusion validée (non testée ici)."""
import base64
import io
import json
import os
import zipfile

os.environ.setdefault("TRAME_EXPORT_PPTX", "1")   # le serveur de test lit ces drapeaux à la construction de Settings
os.environ.setdefault("TRAME_EXPORT_PDF", "1")

from lxml import etree
from playwright.sync_api import expect

from test_p5_batch3_clipboard import app, trame, save, cell  # noqa: F401
from test_phase5_sidebar_donnees import sidebar, ouvrir_sidebar_clic_droit, cellule as grille
from test_p10_01_composants_graphiques import creer, graphe, element, cliquer, point_legende_hors_entree
from test_p10_01_correctifs_d1_d10 import modifier_el
from test_p10_06_workspace import onglet, bouton, NOEUD, RUBAN
from test_p6_batch02_textes import capture

JAUNE = "#FFFF00"
UNDO, REDO = "[data-ref='btnUndo']", "[data-ref='btnRedo']"
A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def maj(page, pid, js, attendre=".dm-workspace-slide [data-dm-element-id]"):
    """Modifie le projet enregistré (fragment JS sur p), puis recharge le Workspace."""
    page.evaluate("""async ([id, js]) => {
      const p = await (await fetch('api/projets/' + id)).json(), U = DeckMaker.utils;
      new Function('p', 'U', js)(p, U);
      const corps = { projet: p, auteur: 'Test', base: p.trame.revision };
      if (p.calculationContract) corps.calculationContract = p.calculationContract;
      if (p.formulaSourceContract) corps.formulaSourceContract = p.formulaSourceContract;
      const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corps) });
      if (!r.ok) throw Error(await r.text()); }""", [pid, js])
    page.reload()
    page.wait_for_selector(attendre)


def surligner(page):
    """Bouton principal Surlignage (Accueil › Police) : dernière couleur de la famille, jaune par défaut."""
    onglet(page, "Accueil")
    page.locator(f"{RUBAN} [aria-label='Surlignage'] .dm-workspace-color__main").first.click()


def aucun(page):
    onglet(page, "Accueil")
    page.locator(f"{RUBAN} [aria-label='Surlignage : choisir une couleur']").first.click()
    page.locator(".dm-palette .dm-palette__none").click()


def el(p, eid):
    return next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == eid)


def hl_cellules(t):
    return {(r, c): s.get("highlightColor") for r, cs in (t["style"].get("cellStyles") or {}).items() for c, s in cs.items() if s.get("highlightColor")}


def fond(page, eid, r, c):
    return cell(page, eid, r, c).evaluate("n => getComputedStyle(n).backgroundColor")


def span_hl(page, eid, r, c):
    return cell(page, eid, r, c).evaluate("n => { const s = n.querySelector('.dm-workspace-cell__hl'); return s ? [s.textContent, getComputedStyle(s).backgroundColor] : null; }")


def test_a_tableau_cellule_plage_fusion_tableau_entier_undo_f5(app):  # noqa: F811
    page, pid = app([{"rows": 3, "cols": 3, "link": True}])
    maj(page, pid, "const t = p.slides[0].elements[0];"
                   " t.content.rows[2].cells.c1 = { value: null, bindingId: null };"   # cellule couverte par la fusion : le contrat exige qu'elle soit vide
                   " t.content.merges = [{ rowKey: 'r2', columnKey: 'c1', rowSpan: 2, colSpan: 1 }];"
                   " p.calculationContract = 'trame-calc-1';"
                   " t.content.rows[2].cells.c3 = { value: null, bindingId: null, formula: DeckMaker.calculationModel.formula('=1+4') };"
                   " DeckMaker.calculationModel.recalculate(t, p.reportingDate, { force: true });"
                   " t.style.cellStyles = { r1: { c3: { background: '#DDEEFF', bold: true } } };")
    p0 = save(page, pid)
    t0 = el(p0, "t0")
    fonds0 = {k: fond(page, "t0", *k) for k in (("r1", "c2"), ("r1", "c3"), ("r2", "c1"), ("r3", "c3"))}
    # 1. une cellule liée (DataLoader) : surlignage du texte, fond et valeur intacts
    cell(page, "t0", "r1", "c2").click()
    surligner(page)
    t1 = el(save(page, pid), "t0")
    assert hl_cellules(t1) == {("r1", "c2"): JAUNE}
    assert t1["content"] == t0["content"] and t1["bindings"] == t0["bindings"]                       # valeurs, formule, liaison
    assert span_hl(page, "t0", "r1", "c2") == [cell(page, "t0", "r1", "c2").inner_text(), "rgb(255, 255, 0)"]
    assert fond(page, "t0", "r1", "c2") == fonds0[("r1", "c2")]                                       # jamais le fond de la cellule
    # 2. plage avec cellule fusionnée (r2:c1, 2 lignes) et cellule à formule (r3:c3)
    cell(page, "t0", "r2", "c1").click()
    cell(page, "t0", "r3", "c3").click(modifiers=["Shift"])
    surligner(page)
    t2 = el(save(page, pid), "t0")
    h2 = hl_cellules(t2)
    assert h2[("r2", "c1")] == h2[("r3", "c3")] == h2[("r2", "c3")] == h2[("r1", "c2")] == JAUNE and ("r1", "c3") not in h2
    assert t2["content"] == t0["content"] and t2["content"]["rows"][2]["cells"]["c3"]["formula"]["expr"] == "=1+4"
    assert t2["style"]["cellStyles"]["r1"]["c3"] == {"background": "#DDEEFF", "bold": True}           # autres propriétés intactes
    assert span_hl(page, "t0", "r2", "c1")[1] == "rgb(255, 255, 0)" and span_hl(page, "t0", "r3", "c3")[1] == "rgb(255, 255, 0)"
    assert {k: fond(page, "t0", *k) for k in fonds0} == fonds0
    capture(page, "P10-17-A-tableau-plage-fusion-formule")
    # 2b. aperçu P10-26 : le style enregistré, la formule et la liaison ne sont pas écrits ; le surlignage revient
    avant = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    ouvrir_sidebar_clic_droit(page, "t0")
    grille(page, "L1C2").click()
    sidebar(page).locator("[data-act=dates]").click()
    page.wait_for_selector(".dm-ds [data-ds=perf]")
    sidebar(page).locator(".dm-ds [data-ds-preset='1m']").click()
    page.wait_for_function("() => { const r = document.querySelector('.dm-ds [data-ds=result]'); return r && !/Lecture/.test(r.textContent); }")
    sidebar(page).locator("[data-act=preview]").click()
    page.wait_for_selector(".dm-workspace-cell--apercu")
    pendant = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    assert el(pendant, "t0")["style"]["cellStyles"] == el(avant, "t0")["style"]["cellStyles"]
    assert el(pendant, "t0")["content"] == el(avant, "t0")["content"] and el(pendant, "t0")["bindings"] == el(avant, "t0")["bindings"]
    sidebar(page).locator("[data-act=preview]").click()
    page.wait_for_function("() => !document.querySelector('.dm-workspace-cell--apercu')")
    assert span_hl(page, "t0", "r1", "c2")[1] == "rgb(255, 255, 0)" and span_hl(page, "t0", "r3", "c3")[1] == "rgb(255, 255, 0)"
    page.keyboard.press("Escape")
    # 3. Annuler / Rétablir (un pas par commande)
    page.locator(UNDO).click()
    assert span_hl(page, "t0", "r2", "c1") is None and span_hl(page, "t0", "r1", "c2") is not None
    page.locator(REDO).click()
    assert span_hl(page, "t0", "r2", "c1") is not None
    # 4. F5 : surlignage relu depuis le serveur
    save(page, pid)
    page.reload()
    page.wait_for_selector(".dm-workspace-slide td[data-dm-row='r2']")
    assert span_hl(page, "t0", "r3", "c3")[1] == "rgb(255, 255, 0)" and span_hl(page, "t0", "r1", "c3") is None
    # 5. « Aucun surlignage » sur une plage : la clé seule est retirée (gras et fond conservés)
    cell(page, "t0", "r1", "c1").click()
    cell(page, "t0", "r3", "c3").click(modifiers=["Shift"])
    aucun(page)
    t5 = el(save(page, pid), "t0")
    assert hl_cellules(t5) == {} and t5["style"]["cellStyles"]["r1"]["c3"] == {"background": "#DDEEFF", "bold": True}
    assert t5["content"] == t0["content"] and t5["bindings"] == t0["bindings"]
    # 6. tableau entier : la poignée de déplacement retire la plage de cellules (Échap désélectionne l'objet)
    cell(page, "t0", "r1", "c1").click()
    page.locator(".dm-workspace-slide [data-dm-element-id='t0'] .dm-workspace-handle--move").click()
    surligner(page)
    t6 = el(save(page, pid), "t0")
    assert {k for k, v in hl_cellules(t6).items() if v == JAUNE} >= {("r1", "c1"), ("r1", "c2"), ("r1", "c3"), ("r2", "c1"), ("r2", "c2"), ("r3", "c3")}
    assert t6["content"] == t0["content"] and t6["style"]["cellStyles"]["r1"]["c3"]["background"] == "#DDEEFF"
    capture(page, "P10-17-A-tableau-entier")


def test_b_plusieurs_objets_et_groupe_un_seul_pas(app):  # noqa: F811
    page, pid = app([{"rows": 2, "cols": 2, "layout": {"x": .55, "y": .1, "width": .35, "height": .3, "rotation": 0}}])
    maj(page, pid, """
      const zone = (e, txt) => { e.content = Object.assign({}, e.content, { text: txt, paragraphs: [{ runs: [{ text: txt, style: { bold: true } }], level: 0, list: null }] }); return e; };
      const tx = zone(U.createElement('text', { name: 'Zone' }), 'Zone de texte'); tx.elementId = 'tx'; tx.layout = { x: .05, y: .1, width: .3, height: .12, rotation: 0 };
      const sh = U.createElement('shape', { name: 'Rectangle' }); sh.elementId = 'sh'; sh.layout = { x: .05, y: .3, width: .3, height: .15, rotation: 0 };
      zone(sh, 'Texte de forme');
      const tg = zone(U.createElement('text', { name: 'Groupe A' }), 'Membre A'); tg.elementId = 'ga1'; tg.layout = { x: .05, y: .55, width: .25, height: .1, rotation: 0 };
      const tg2 = zone(U.createElement('text', { name: 'Groupe B' }), 'Membre B'); tg2.elementId = 'ga2'; tg2.layout = { x: .35, y: .55, width: .25, height: .1, rotation: 0 };
      tg.groupId = tg2.groupId = 'grp1'; tg.groupName = tg2.groupName = 'Groupe test';
      p.slides[0].elements.push(tx, sh, tg, tg2);""")
    p0 = save(page, pid)
    noeud = lambda eid: page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']")
    # 1. trois objets compatibles : une seule commande, un seul pas d'annulation
    noeud("tx").click()
    noeud("sh").click(modifiers=["Control"])
    noeud("t0").click(modifiers=["Control"], position={"x": 4, "y": 4})
    surligner(page)
    p1 = save(page, pid)
    for eid in ("tx", "sh"):
        assert [r["style"] for r in el(p1, eid)["content"]["paragraphs"][0]["runs"]] == [{"bold": True, "highlightColor": JAUNE}], eid
        assert el(p1, eid)["content"]["text"] == el(p0, eid)["content"]["text"] and el(p1, eid)["style"] == el(p0, eid)["style"]   # fond de forme intact
    assert set(hl_cellules(el(p1, "t0")).values()) == {JAUNE} and len(hl_cellules(el(p1, "t0"))) == 4
    assert el(p1, "t0")["content"] == el(p0, "t0")["content"]
    capture(page, "P10-17-B-multi-objets")
    noeud("tx").click()
    noeud("sh").click(modifiers=["Control"])
    noeud("t0").click(modifiers=["Control"], position={"x": 4, "y": 4})
    page.locator(UNDO).click()                                                                          # UN pas : tout revient
    p2 = save(page, pid)
    assert all(el(p2, e) == el(p0, e) for e in ("tx", "sh", "t0", "ga1", "ga2"))
    # 2. groupe sélectionné comme groupe : surligné sans dissociation
    noeud("ga1").click()
    surligner(page)
    p3 = save(page, pid)
    for eid in ("ga1", "ga2"):
        assert el(p3, eid)["content"]["paragraphs"][0]["runs"][0]["style"].get("highlightColor") == JAUNE and el(p3, eid)["groupId"] == "grp1"
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='ga2']")
    bg = page.locator(".dm-workspace-slide [data-dm-element-id='ga2'] .dm-workspace-tr").first.evaluate("n => getComputedStyle(n).backgroundColor")
    assert bg == "rgb(255, 255, 0)"
    capture(page, "P10-17-B-groupe-apres-F5")


GRAPHE_ETIQ = "e.style.dataLabels = { show: true, position: 'auto', content: 'value', format: null };"


def rects(page, part, key=None):
    sel = f"{NOEUD} rect[data-dm-hl-rect][data-chart-part='{part}']" + (f"[data-chart-key='{key}']" if key else "")
    return page.locator(sel).count()


def donnees_graphe(e):
    st = e["style"]
    return json.dumps({"content": e["content"], "bindings": e.get("bindings"), "bornes": [{k: (st.get(a) or {}).get(k) for k in ("min", "max", "format", "ticks", "labelFormat")} for a in ("axisX", "axisY")],
                       "fonds": [st.get("plotArea"), st.get("background"), st.get("chartArea")], "series": {k: {x: y for x, y in v.items() if x != "dataLabels"} for k, v in (st.get("seriesStyles") or {}).items()}}, sort_keys=True)


def test_c_graphique_titres_axes_graduations_etiquettes_legende(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe("ga", w=.6, h=.7)])
    modifier_el(page, pid, "ga", GRAPHE_ETIQ)
    e0 = element(page, pid, "ga")
    d0 = donnees_graphe(e0)
    assert page.locator(f"{NOEUD} rect[data-dm-hl-rect]").count() == 0                                # ancien graphique : rendu historique
    # 1. titre d'axe X : surlignage + gras (même vocabulaire que le titre), rien d'autre
    cliquer(page, "ga", .5, .5)
    page.locator(f"{NOEUD} [data-chart-part='axisTitleX'] text").click()
    surligner(page)
    bouton(page, "Gras").click()
    e1 = element(page, pid, "ga")
    assert e1["style"]["axisX"]["titleStyle"] == {"highlightColor": JAUNE, "bold": True} and e1["style"]["axisX"]["title"] == "Trimestre"
    assert rects(page, "axisTitleX") == 1
    # 2. graduations de l'axe Y (libellés générés) : un clic les sélectionne, tous surlignés
    cliquer(page, "ga", .5, .5)
    page.locator(f"{NOEUD} text[data-chart-part='axisY']").first.click()
    expect(page.locator(".dm-workspace-slide .dm-chart-sel").first).to_be_visible()
    surligner(page)
    e2 = element(page, pid, "ga")
    n_y = page.locator(f"{NOEUD} text[data-chart-part='axisY']").count()
    assert e2["style"]["axisY"]["labelStyle"] == {"highlightColor": JAUNE} and n_y >= 3 and rects(page, "axisY") == n_y
    # 3. étiquettes de la série s2 seulement (clic sur une étiquette = sa série)
    cliquer(page, "ga", .5, .5)
    page.locator(f"{NOEUD} text.dm-workspace-chart__datalabel[data-chart-key='s2']").first.click()
    surligner(page)
    e3 = element(page, pid, "ga")
    assert e3["style"]["seriesStyles"]["s2"]["dataLabels"] == {"highlightColor": JAUNE} and "dataLabels" not in e3["style"]["seriesStyles"]["s1"]
    assert rects(page, "series", "s2") == 4 and rects(page, "series", "s1") == 0
    # 4. légende (noms des séries)
    cliquer(page, "ga", .5, .5)
    lx, ly = point_legende_hors_entree(page, "ga")   # P12-31 : la légende entière = clic dans son cadre hors des entrées
    cliquer(page, "ga", lx, ly)
    surligner(page)
    e4 = element(page, pid, "ga")
    assert e4["style"]["legendStyle"] == {"highlightColor": JAUNE}
    assert donnees_graphe(e4) == d0                                                                   # données, bornes, formats, fonds intacts
    assert [s["label"] for s in e4["content"]["series"]] == ["Fonds A", "Fonds B"]
    capture(page, "P10-17-C-graphique-surlignages")
    # 5. Annuler / Rétablir : la légende seule
    page.locator(UNDO).click()
    assert "legendStyle" not in element(page, pid, "ga")["style"]
    page.locator(REDO).click()
    assert element(page, pid, "ga")["style"]["legendStyle"] == {"highlightColor": JAUNE}
    # 6. « Aucun surlignage » sur les graduations : clé retirée, labelStyle vide supprimé
    cliquer(page, "ga", .5, .5)
    page.locator(f"{NOEUD} text[data-chart-part='axisY']").first.click()
    aucun(page)
    assert "labelStyle" not in element(page, pid, "ga")["style"]["axisY"] and rects(page, "axisY") == 0
    page.locator(UNDO).click()
    save(page, pid)
    # 7. F5
    page.reload()
    page.wait_for_selector(f"{NOEUD} svg")
    assert rects(page, "axisTitleX") == 1 and rects(page, "axisY") == n_y and rects(page, "series", "s2") == 4
    assert page.locator(f"{NOEUD} [data-chart-part='axisTitleX'] text").evaluate("n => getComputedStyle(n).fontWeight") == "700"
    capture(page, "P10-17-C-graphique-apres-F5")


def test_d_anneau_etiquettes_et_contrats_js_python(app):  # noqa: F811
    from trame import poc2
    page, pid = app()
    creer(page, pid, [graphe("ga", kind="doughnut", w=.5, h=.6)])
    modifier_el(page, pid, "ga", "e.style.dataLabels = { show: true, position: 'auto', content: 'percent', format: null };")
    cliquer(page, "ga", .5, .5)
    page.locator(f"{NOEUD} [data-chart-part='slice'][data-chart-key='p1']").first.click()
    surligner(page)
    e = element(page, pid, "ga")
    assert e["style"]["dataLabels"]["highlightColor"] == JAUNE and e["style"]["dataLabels"]["show"] is True and e["content"]["slices"][0]["value"] == 50
    assert page.locator(f"{NOEUD} rect[data-dm-hl-rect]").count() == 3
    capture(page, "P10-17-D-anneau-etiquettes")
    # parité des contrats (cas acceptés / refusés identiques en JS et en Python)
    projet = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    base = el(projet, "ga")
    cas = [("style.dataLabels.highlightColor", "#00FF00", True), ("style.dataLabels.highlightColor", "jaune", False),
           ("style.axisX.titleStyle", {"highlightColor": "#00FF00", "bold": True, "fontSizePt": 14}, True),
           ("style.axisX.titleStyle", {"highlightColor": "#00FF00", "fond": 1}, False), ("style.axisX.titleStyle", {"fontSizePt": 999}, False)]
    for chemin, valeur, attendu in cas:
        x = json.loads(json.dumps(base))
        x["style"].setdefault("axisX", {"show": True, "title": None, "format": {"kind": "text", "decimals": 0, "currency": None}})
        cible, cles = x, chemin.split(".")
        for k in cles[:-1]:
            cible = cible.setdefault(k, {})
        cible[cles[-1]] = valeur
        err = []
        poc2.erreurs_element(x, err.append)
        js = page.evaluate("""([p, x]) => { const q = JSON.parse(JSON.stringify(p)); q.slides[0].elements = q.slides[0].elements.map(e => e.elementId === x.elementId ? x : e);
          return DeckMaker.utils.validateProject(q).errors || []; }""", [projet, x])
        assert (not err) == attendu and (not js) == attendu, (chemin, valeur, err, js)
    t = page.evaluate("() => { const t = DeckMaker.utils.createElement('table'); t.elementId = 'tt'; return t; }")
    rk, ck = t["content"]["rows"][0]["rowKey"], t["content"]["columns"][0]["columnKey"]
    for valeur, attendu in (("#ABCDEF", True), ("pas-une-couleur", False)):
        x = json.loads(json.dumps(t))
        x["style"]["cellStyles"] = {rk: {ck: {"highlightColor": valeur}}}
        err = []
        poc2.erreurs_element(x, err.append)
        js = page.evaluate("""([p, x]) => { const q = JSON.parse(JSON.stringify(p)); q.slides[0].elements.push(x); return DeckMaker.utils.validateProject(q).errors || []; }""", [projet, x])
        assert (not err) == attendu and (not js) == attendu, (valeur, err, js)


def highlights(blob):
    """{partie: [(couleur, chemin court)]} des a:highlight d'un .pptx."""
    out = {}
    z = zipfile.ZipFile(io.BytesIO(blob))
    for n in z.namelist():
        if n.endswith(".xml") and (n.startswith("ppt/slides/slide") or n.startswith("ppt/charts/chart")):
            for h in etree.fromstring(z.read(n)).iter(A + "highlight"):
                chemin, e = [], h.getparent()
                while e is not None and len(chemin) < 6:
                    chemin.append(etree.QName(e).localname); e = e.getparent()
                out.setdefault(n.rsplit("/", 1)[-1], []).append((h[0].get("val"), "/".join(reversed(chemin))))
    return out


def exporter(page, pid, quoi):
    p = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    b64 = page.evaluate("""async ([id, rev, quoi]) => { const r = await fetch('api/projets/' + id + '/export.' + quoi, { method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ revision: rev, confirmations: ['origine-indisponible'] }) });
      if (!r.ok) return 'ERREUR ' + r.status + ' ' + await r.text();
      const b = new Uint8Array(await r.arrayBuffer()); let s = ''; for (let i = 0; i < b.length; i += 0x8000) s += String.fromCharCode.apply(null, b.subarray(i, i + 0x8000)); return btoa(s); }""",
                        [pid, p["trame"]["revision"], quoi])
    assert not b64.startswith("ERREUR"), b64
    blob = base64.b64decode(b64)
    d = os.environ.get("TRAME_P6_AUDIT_DIR")
    if d:
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, f"P10-17-E-export.{quoi}"), "wb") as f:
            f.write(blob)
    return blob


def test_e_exports_pptx_natif_et_pdf_anciens_projets_intacts(app):  # noqa: F811
    page, pid = app()
    # ancien projet (aucune nouvelle propriété) : export sans a:highlight hors zone de texte
    creer(page, pid, [graphe("ga", x=.42, y=.05, w=.55, h=.8)])
    maj(page, pid, """const t = U.createElement('table'); t.elementId = 't0'; t.layout = { x: .03, y: .55, width: .35, height: .3, rotation: 0 }; p.slides[0].elements.push(t);
      const tx = U.createElement('text', { name: 'Zone' }); tx.elementId = 'tx'; tx.layout = { x: .03, y: .05, width: .35, height: .12, rotation: 0 };
      tx.content = { text: 'Zone surlignée', paragraphs: [{ runs: [{ text: 'Zone ', style: {} }, { text: 'surlignée', style: { highlightColor: '#FFFF00' } }], level: 0, list: null }] };
      p.slides[0].elements.push(tx);
      const g = p.slides[0].elements.find(e => e.elementId === 'ga'); g.style.dataLabels = { show: true, position: 'auto', content: 'value', format: null };""")
    avant = highlights(exporter(page, pid, "pptx"))
    assert list(avant) == ["slide1.xml"]                                                               # ancien graphique et tableau : aucun a:highlight
    assert [c for c, p in avant["slide1.xml"] if p.endswith("p/r/rPr")] == ["FFFF00"]                  # le mot surligné
    assert [c for c, p in avant["slide1.xml"] if "endParaRPr" in p] == ["FFFF00"]                      # la marque de paragraphe reprend le dernier passage
    # tous les nouveaux surlignages
    maj(page, pid, """const g = p.slides[0].elements.find(e => e.elementId === 'ga'), t = p.slides[0].elements.find(e => e.elementId === 't0');
      g.style.titleStyle = { highlightColor: '#FFFF00' };
      g.style.axisX.titleStyle = { highlightColor: '#FF00FF', italic: true }; g.style.axisY.titleStyle = { highlightColor: '#FF00FF' };
      g.style.axisX.labelStyle = { highlightColor: '#FFC000' }; g.style.axisY.labelStyle = { highlightColor: '#FFC000' };
      g.style.dataLabels.highlightColor = '#00FFFF'; g.style.seriesStyles.s2.dataLabels = { highlightColor: '#00FF00' };
      g.style.legendStyle = { highlightColor: '#00FF00' };
      const rk = t.content.rows[0].rowKey, ck = t.content.columns[0].columnKey; t.style.cellStyles = { [rk]: { [ck]: { highlightColor: '#FFFF00' } } };""")
    capture(page, "P10-17-E-workspace-avant-export")
    blob = exporter(page, pid, "pptx")
    h = highlights(blob)
    z = zipfile.ZipFile(io.BytesIO(blob))
    assert not [n for n in z.namelist() if n.startswith("ppt/media/")], "aucune image : tableau et graphique restent natifs"
    s1, ch = [c for c, _ in h["slide1.xml"]], dict(h).get(next(k for k in h if k.startswith("chart")), [])
    assert s1.count("FFFF00") == 3 and any("tc/txBody" in p for _, p in h["slide1.xml"])             # mot, marque de paragraphe, cellule native
    chemins = " | ".join(f"{c}:{p}" for c, p in ch)
    for attendu in ("FFFF00:title/tx/rich/p/r/rPr", "FF00FF:title/tx/rich/p/r/rPr", "FFC000:catAx/txPr/p/pPr/defRPr", "FFC000:valAx/txPr/p/pPr/defRPr",
                    "00FFFF:dLbls/txPr/p/pPr/defRPr", "00FF00:dLbls/txPr/p/pPr/defRPr", "00FF00:legend/txPr/p/pPr/defRPr"):
        assert attendu.split(":")[0] in chemins and any(c == attendu.split(":")[0] and p.endswith(attendu.split(":")[1]) for c, p in ch), (attendu, chemins)
    assert [c for c, p in ch].count("FF00FF") == 2                                                    # deux titres d'axes
    pdf = exporter(page, pid, "pdf")
    assert pdf[:5] == b"%PDF-" and len(pdf) > 5000
