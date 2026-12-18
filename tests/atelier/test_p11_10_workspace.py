"""P11-10 — mise en forme conditionnelle dans le VRAI Workspace (règles créées par le ruban), vrai moteur de formules, faux
DataLoader, classeur Excel SYNTHÉTIQUE, vrais exports PDF (Edge) et PowerPoint. Données exclusivement synthétiques.

Scène § 23 : tableau « tf » Fonds | VL | 5 jours | 1 mois | YTD (r1 = en-tête déclaré, r2..r5 = Fonds A..D, % en fraction),
VL reliée aux séries fixture_fonds|ZZF0k XX|NAV ; « tz » second tableau indépendant ; « tl » verrouillé avec fusion.
"""
from __future__ import annotations

import base64
import copy
import io
import json
import os
import re
import sys
import threading
import time
import zipfile
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pytest
import uvicorn
from playwright.sync_api import expect

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from excel_synthetique import ecrire_classeur  # noqa: E402
import test_phase5_sidebar_donnees as t5  # noqa: E402
from conftest import ServeurLocal, navigateur  # noqa: E402,F401
from config import Settings  # noqa: E402
from trame_api import creer_app  # noqa: E402
from test_p10_d7_dataloader import actualiser as actualiser_dl  # noqa: E402
from test_p10_d3_d4_d5_excel_workspace import actualiser as actualiser_xl, importer  # noqa: E402
from test_p11_10_mise_en_forme_conditionnelle import VECTEURS, erreurs as erreurs_py  # noqa: E402
from test_task24_menu_miniatures import commande  # noqa: E402
from trame import mise_en_forme_conditionnelle as M  # noqa: E402

PREUVES = os.environ.get("TRAME_P1110_PREUVES")
MENU = ".dm-workspace-menu:not(.dm-anim-sortie):not(.dm-workspace-menu--sub)"
SOUS = ".dm-workspace-menu--sub"
CF = ".dm-cfmenu"

CREER = """async () => {
  const U = DeckMaker.utils;
  const p = await (await fetch('api/projets', { method: 'POST', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ nom: 'P11-10 Mise en forme conditionnelle (synthétique)', auteur: 'Test' }) })).json();
  const projet = await (await fetch('api/projets/' + p.projectId)).json();
  function tableau(id, layout, rows, fmts) {
    const e = U.createElement('table'); e.elementId = id; e.layout = layout;
    const proto = structuredClone(e.style.columnStyles.c1);
    e.content.columns = fmts.map((f, i) => ({ columnKey: 'c' + (i + 1), header: 'Col ' + (i + 1) }));
    e.content.rows = rows.map((v, r) => ({ rowKey: 'r' + (r + 1),
      cells: Object.fromEntries(e.content.columns.map((c, ci) => [c.columnKey, { value: v[ci] === undefined ? null : v[ci], bindingId: null }])) }));
    e.style.columnStyles = Object.fromEntries(e.content.columns.map((c, i) => [c.columnKey, Object.assign(structuredClone(proto), { format: fmts[i], align: i ? 'right' : 'left' })]));
    e.bindings = [];
    return e;
  }
  const L = (x, y, w, h) => ({ x, y, width: w, height: h, rotation: 0 });
  const PCT = { kind: 'percent', decimals: 2, percentBasis: 'fraction' }, TXT = { kind: 'text' }, NUM = { kind: 'number', decimals: 2 };
  const tf = tableau('tf', L(.04, .1, .6, .5), [['Fonds', 'VL', '5 jours', '1 mois', 'YTD'], ['Fonds A', 101, -0.01, 0.02, 0.07],
    ['Fonds B', 102, 0.01, -0.02, 0.04], ['Fonds C', 103, 0, 0.03, -0.03], ['Fonds D', 104, -0.02, 0, -0.05]], [TXT, NUM, PCT, PCT, PCT]);
  tf.content.sort = { headerRows: ['r1'] };
  tf.style.rowStyles = { r1: { background: '#20395F', color: '#FFFFFF', bold: true } };
  tf.style.cellStyles = { r4: { c5: { background: '#CCCCCC' } } };   // personnalisation de base (Fonds C, YTD)
  for (let k = 1; k <= 4; k++) {
    tf.bindings.push({ bindingId: 'bv' + k, role: 'cell', seriesId: 'fixture_fonds|ZZF0' + k + ' XX|NAV', universeId: 'fixture_fonds',
      label: 'ZZF0' + k + ' XX · NAV', dateRule: { kind: 'report' } });
    tf.content.rows[k].cells.c2.bindingId = 'bv' + k;
  }
  const tz = tableau('tz', L(.68, .1, .28, .3), [['A', 'B'], [1, -1], [2, -2], [3, -3]], [TXT, NUM]);
  const tl = tableau('tl', L(.68, .55, .28, .25), [['Total', ''], [3, -4], [-1, 2]], [NUM, NUM]);
  tl.locked = true; tl.content.merges = [{ rowKey: 'r1', columnKey: 'c1', rowSpan: 1, colSpan: 2 }];
  projet.slides[0].elements = [tf, tz, tl];
  projet.calculationContract = 'trame-calc-1';   // pourcentages percentBasis 'fraction' : contrat de calcul (calculations.py)
  const r = await fetch('api/projets/' + p.projectId, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ projet, auteur: 'Test', base: projet.trame.revision, calculationContract: 'trame-calc-1' }) });
  if (!r.ok) throw Error(await r.text());
  return p.projectId;
}"""


@pytest.fixture(scope="module")
def env(tmp_path_factory):
    faux = ServeurLocal(("127.0.0.1", 0), t5._FauxDataLoader)
    threading.Thread(target=faux.serve_forever, daemon=True).start()
    racine = tmp_path_factory.mktemp("excel-p1110")
    old = os.environ.get("TRAME_PHASE6_CALCULATIONS")
    os.environ["TRAME_PHASE6_CALCULATIONS"] = "1"   # moteur de formules, comme test_calc_mode › trame
    try:
        reglages = Settings(data_dir=tmp_path_factory.mktemp("data-p1110"), dataloader_url=f"http://127.0.0.1:{faux.server_address[1]}/api")
        reglages.excel_racines = {"Recette": str(racine)}
        reglages.export_pdf = True
        reglages.export_pptx = True
        app = creer_app(reglages)
    finally:
        if old is None:
            os.environ.pop("TRAME_PHASE6_CALCULATIONS", None)
        else:
            os.environ["TRAME_PHASE6_CALCULATIONS"] = old
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    threading.Thread(target=srv.run, daemon=True).start()
    while not srv.started:
        time.sleep(0.05)
    yield {"base": f"http://127.0.0.1:{srv.servers[0].sockets[0].getsockname()[1]}", "racine": racine}
    srv.should_exit = True
    faux.shutdown()


@pytest.fixture
def ouvrir(navigateur, env):  # noqa: F811
    ctxs, erreurs = [], []

    def go(sombre=False, scene=True):
        ctx = navigateur.new_context(viewport={"width": 1600, "height": 1000})
        ctxs.append(ctx)
        ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
        if sombre:
            ctx.add_init_script("localStorage.setItem('trame-theme', 'dark')")
        page = ctx.new_page()
        page.on("pageerror", lambda e: erreurs.append(str(e)))
        page.goto(env["base"] + "/donnees")
        page.wait_for_function("window.DeckMaker && DeckMaker.utils && DeckMaker.conditionalFormat")
        if not scene:
            return page, None
        pid = page.evaluate(CREER)
        page.goto(env["base"] + "/projets/" + pid)
        page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tf']")
        return page, pid

    yield go
    for c in ctxs:
        c.close()
    assert not erreurs, erreurs


# --- aides ------------------------------------------------------------------------------------------------------
def preuve(page, nom, data=None):
    if not PREUVES:
        return
    d = Path(PREUVES)
    (d / "captures").mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(d / "captures" / f"{nom}.png"), animations="disabled")
    if data is not None:
        (d / "donnees").mkdir(parents=True, exist_ok=True)
        (d / "donnees" / f"{nom}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")


def clic_vide(page):
    b = page.locator(".dm-workspace-slide").bounding_box()
    page.mouse.click(b["x"] + b["width"] * .3, b["y"] + b["height"] * .88)   # zone vide de la slide (sous le tableau tf)


def td(page, rk, ck, eid="tf"):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}'] td[data-dm-row='{rk}'][data-dm-col='{ck}']")


def rgb(h):
    return f"rgb({int(h[1:3], 16)}, {int(h[3:5], 16)}, {int(h[5:7], 16)})"


def rendu(page, eid="tf"):
    """Rendu RÉEL de chaque cellule : styles inline posés par table-render.js (base + règles) et barre (data-dm-cf-bar)."""
    return page.evaluate("""eid => Object.fromEntries([...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${eid}'] td[data-dm-row]`)].map(td => {
      const b = (td.dataset.dmCfBar || '').split('|'), w = parseFloat(b[1]);
      const hex = c => 'rgb(' + [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16)).join(', ') + ')';
      return [td.dataset.dmRow + '|' + td.dataset.dmCol, { bg: td.style.backgroundColor, color: td.style.color, fw: td.style.fontWeight,
        bar: w > 0 ? [Math.round(parseFloat(b[0]) * 100) / 100, Math.round(w * 100) / 100, hex(b[2])] : null,
        zero: b.length > 3 && b[3] !== '', img: td.style.backgroundImage, text: td.textContent.replace(/[\\u00a0\\u202f]/g, ' ') }]; }))""", eid)

def ordre(page, eid="tf"):
    return page.evaluate("eid => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${eid}'] tr`)].map(tr => tr.querySelector('td').dataset.dmRow)", eid)


def projet(page, pid):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)


def element(p, eid="tf"):
    return next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == eid)


def enregistrer(page, pid):
    page.keyboard.press("Escape")
    clic_vide(page)
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url) as rep:
        page.keyboard.press("Control+s")
    assert rep.value.ok, rep.value.text()
    return projet(page, pid)


def valeurs(el):
    """Données financières enregistrées : valeurs, formules, liaisons (jamais modifiées par une règle)."""
    return {(r["rowKey"], k): (c.get("value"), json.dumps(c.get("formula"), sort_keys=True), c.get("bindingId")) for r in el["content"]["rows"] for k, c in r["cells"].items()}


def fermer_menu(page):
    if page.locator(CF).count():
        page.keyboard.press("Escape")
        expect(page.locator(CF)).to_have_count(0)


def ouvrir_menu(page, rk=None, ck=None, eid="tf"):
    fermer_menu(page)
    if rk:
        td(page, rk, ck, eid).click()
    page.get_by_role("button", name="Mise en forme conditionnelle", exact=True).click()
    expect(page.locator(CF)).to_be_visible()
    return page.locator(CF)


def couleur(page, m, cle, hexa):
    m.locator(f"[data-dm-cf={cle}]").click()
    page.locator(f".dm-palette [data-color='{hexa}']").first.click()
    expect(m.locator(f"[data-dm-cf={cle}]")).to_have_attribute("data-color", hexa)


def regle(page, rk, ck, type_, regler=None, eid="tf"):
    m = ouvrir_menu(page, rk, ck, eid)
    m.locator(f"[data-dm-cf-type={type_}]").click()
    expect(m).to_have_attribute("data-dm-cf-mode", "editor")
    if regler:
        regler(m)
    m.locator("[data-dm-cf-action=apply]").click()
    expect(m).to_have_attribute("data-dm-cf-mode", "manage")
    return m


def gerer(page, eid="tf", rk="r3", ck="c1"):
    m = ouvrir_menu(page, rk, ck, eid)
    m.locator("[data-dm-cf-action=manage]").click()
    expect(m).to_have_attribute("data-dm-cf-mode", "manage")
    return m


def carte(m, rid):
    return m.locator(f"[data-dm-cf-rule='{rid}']")


def menu_contextuel(page, rk, ck, rubrique, libelle, eid="tf"):
    fermer_menu(page)
    td(page, rk, ck, eid).click()
    td(page, rk, ck, eid).click(button="right")
    expect(page.locator(MENU)).to_be_visible()
    page.locator(MENU).get_by_role("menuitem", name=rubrique, exact=True).hover()
    page.locator(SOUS).get_by_text(libelle, exact=True).click()


# --- 1. parité des moteurs JavaScript / Python --------------------------------------------------------------------
def test_parite_moteur_js(ouvrir):
    page, _ = ouvrir(scene=False)
    js = page.evaluate("v => Object.fromEntries(Object.entries(v).map(([k, el]) => [k, DeckMaker.conditionalFormat.resolve(el)]))", VECTEURS)
    py = {k: M.resoudre(el) for k, el in VECTEURS.items()}
    assert json.loads(json.dumps(js)) == json.loads(json.dumps(py))
    # validation : mêmes refus (nombre d'erreurs) sur des règles invalides représentatives
    from test_p11_10_mise_en_forme_conditionnelle import REGLES_FIN, seuil, rang, sign, perm_ligne, st
    cas = [REGLES_FIN, [seuil("between", 3, 1)], [rang(0)], [dict(sign(), extra=1)], [seuil("gt", 1, style=st())], [dict(perm_ligne("r1"), text="x")],
           [sign(rid="a"), sign(rid="a")], [{"id": "x", "type": "autre"}]]
    nb_js = page.evaluate("cas => cas.map(c => DeckMaker.conditionalFormat.validate(c).length)", cas)
    assert nb_js == [len(erreurs_py(c)) for c in cas] and nb_js[0] == 0 and all(nb_js[1:])
    preuve(page, "00_parite", {"vecteurs": list(VECTEURS), "resultats": py})


# --- 2. scénario financier de référence (§ 23), créé par le ruban --------------------------------------------------
def test_scenario_financier_workspace(ouvrir, env):
    page, pid = ouvrir()
    base0 = projet(page, pid)
    donnees0 = valeurs(element(base0))
    rendu0 = rendu(page)                                                            # styles de base (thème, personnalisation)
    preuve(page, "01_scene_initiale")
    # bouton du ruban : Accueil › Styles de tableau, à côté de Thèmes
    td(page, "r2", "c3").click()
    groupe = page.get_by_role("button", name="Mise en forme conditionnelle", exact=True).locator("xpath=ancestor::*[contains(@class,'group')][1]")
    expect(groupe.get_by_role("button", name="Thèmes")).to_be_visible()

    # (1) couleur selon le signe sur 5 jours (c3)
    m = regle(page, "r2", "c3", "sign")
    expect(m.locator("[data-dm-cf-rule=cf1]")).to_contain_text("Couleur selon le signe")
    preuve(page, "02_signe_gestionnaire")
    r = rendu(page)
    assert r["r2|c3"]["color"] == rgb("#BC1D2B") and r["r2|c3"]["fw"] == "700"
    assert r["r3|c3"]["color"] == rgb("#167337") and r["r4|c3"]["color"] == "" and not r["r4|c3"]["bar"]   # zéro : style d'origine
    assert r["r1|c3"]["color"] == rgb("#FFFFFF")                                                         # en-tête déclaré intact

    # (2) barres de données sur 1 mois (c4) : colonne choisie dans l'éditeur
    def barres(m):
        m.locator("[data-dm-cf=ruleCol]").select_option("c4")
    regle(page, "r2", "c3", "bars", barres)
    r = rendu(page)
    w = round(2 / 3 * 50, 2)
    assert r["r3|c4"]["bar"][:2] == [round(50 - 50 * 2 / 3, 2), w] and r["r4|c4"]["bar"][:2] == [50, 50] and r["r5|c4"]["bar"] is None and r["r5|c4"]["zero"]
    assert r["r2|c4"]["text"] == "2,00 %" and r["r2|c4"]["bar"][2] == rgb("#83CFA1")                      # valeur lisible au-dessus
    preuve(page, "03_barres")

    # (3) mise en évidence permanente : Fonds A (clé de ligne) rouge, Fonds C (série DataLoader de la colonne VL) orange
    def perm_a(m):
        expect(m.locator("[data-dm-cf=match]")).to_have_value("row")
        expect(m.locator("[data-dm-cf=rowKey]")).to_have_value("r2")
        couleur(page, m, "fill", "#FF0000")
    regle(page, "r2", "c1", "permanent", perm_a)

    def perm_c(m):
        m.locator("[data-dm-cf=match]").select_option("series")
        expect(m.locator("[data-dm-cf=refCol]")).to_have_value("c2")
        m.locator("[data-dm-cf=seriesId]").select_option("fixture_fonds|ZZF03 XX|NAV")
        couleur(page, m, "fill", "#FFC000")
    regle(page, "r4", "c1", "permanent", perm_c)

    # (4) comparaison : YTD < -4 % (saisie en points de %) → texte rouge foncé + gras ; seuil invalide refusé sans mutation
    def seuil_ko(m):
        m.locator("[data-dm-cf=ruleCol]").select_option("c5")
        m.locator("[data-dm-cf=a]").fill("abc")
    mm = ouvrir_menu(page, "r5", "c5")
    mm.locator("[data-dm-cf-type=threshold]").click()
    seuil_ko(mm)
    mm.locator("[data-dm-cf-action=apply]").click()
    expect(mm.locator("[data-dm-cf-error]")).to_contain_text("seuil")
    mm.locator("[data-dm-cf-action=cancel]").click()
    expect(mm).to_have_attribute("data-dm-cf-mode", "menu")

    def seuil_ok(m):
        expect(m.locator("[data-dm-cf-field=a]")).to_contain_text("en %")
        m.locator("[data-dm-cf=a]").fill("-4")
        m.locator("[data-dm-cf=fillOn]").uncheck()
        couleur(page, m, "textColor", "#C00000")
        m.locator("[data-dm-cf=bold]").check()
    regle(page, "r5", "c5", "threshold", seuil_ok)

    # (5) Top 2 (fond vert, défaut) et Bottom 2 (gras seul) sur YTD
    regle(page, "r2", "c5", "rank", lambda m: m.locator("[data-dm-cf=n]").fill("2"))

    def bottom(m):
        m.locator("[data-dm-cf=dir]").select_option("bottom")
        m.locator("[data-dm-cf=n]").fill("2")
        m.locator("[data-dm-cf=fillOn]").uncheck()
        m.locator("[data-dm-cf=bold]").check()
    regle(page, "r2", "c5", "rank", bottom)

    # (6) échelle de couleurs 3 couleurs sur la VL (c2)
    regle(page, "r2", "c2", "heat")
    p = enregistrer(page, pid)
    regles = element(p)["style"]["conditionalRules"]
    assert [x["type"] for x in regles] == ["sign", "bars", "permanent", "permanent", "threshold", "rank", "rank", "heat"]
    assert regles[4]["a"] == -4 and regles[4]["unit"] == "pct" and regles[3]["match"] == "series"
    assert valeurs(element(p)) == donnees0                                         # aucune donnée, formule ou liaison modifiée
    assert element(p)["style"]["cellStyles"] == {"r4": {"c5": {"background": "#CCCCCC"}}}   # styles d'origine stockés à part, intacts
    r = rendu(page)
    preuve(page, "04_six_regles", {"regles": regles, "rendu": r})
    # priorités par propriété : Fonds A YTD = fond rouge (permanent, avant Top 2) ; Fonds C YTD = orange (avant base grise)
    assert r["r2|c5"]["bg"] == rgb("#FF0000") and r["r4|c5"]["bg"] == rgb("#FFC000")
    assert r["r3|c5"]["bg"] == rgb("#B8E3C4")                                       # Top 2 : Fonds A (7 %) et B (4 %)
    assert r["r5|c5"]["color"] == rgb("#C00000") and r["r5|c5"]["fw"] == "700"     # < -4 % : Fonds D (-5 %)
    assert r["r4|c5"]["fw"] == "700" and r["r4|c5"]["color"] == ""                  # Bottom 2 (gras seul) : C, D
    assert r["r2|c3"]["bg"] == rgb("#FF0000") and r["r2|c3"]["color"] == rgb("#BC1D2B") and r["r2|c4"]["bar"]   # cumul fond + texte + barre
    assert r["r2|c2"]["bg"] == rgb("#FF0000") and r["r3|c2"]["bg"] != rendu0["r3|c2"]["bg"]   # VL : permanent avant l'échelle ; B : échelle
    miniatures = page.locator("[data-dm-cf]").count() - page.locator(".dm-workspace-slide [data-dm-cf]").count()
    assert miniatures > 0, "miniatures sans mise en forme conditionnelle"

    # gestionnaire : désactiver / réactiver / réordonner / modifier puis annuler (aucune mutation) / supprimer + Undo/Redo
    m = gerer(page)
    preuve(page, "05_gestionnaire")
    carte(m, "cf3").locator("[data-dm-cf-action=toggle]").uncheck()
    expect(carte(m, "cf3")).to_have_class(re.compile("dm-cfmenu__card--off"))
    assert rendu(page)["r2|c5"]["bg"] == rgb("#B8E3C4")                              # règle suivante : Top 2
    carte(m, "cf3").locator("[data-dm-cf-action=toggle]").check()
    assert rendu(page)["r2|c5"]["bg"] == rgb("#FF0000")
    carte(m, "cf6").locator("[data-dm-cf-action=up]").click()
    carte(m, "cf6").locator("[data-dm-cf-action=up]").click()
    carte(m, "cf6").locator("[data-dm-cf-action=up]").click()                        # Top 2 au-dessus des mises en évidence
    assert rendu(page)["r2|c5"]["bg"] == rgb("#B8E3C4") and rendu(page)["r2|c3"]["bg"] == rgb("#FF0000")
    carte(m, "cf6").locator("[data-dm-cf-action=down]").click()
    carte(m, "cf6").locator("[data-dm-cf-action=down]").click()
    carte(m, "cf6").locator("[data-dm-cf-action=down]").click()
    assert rendu(page)["r2|c5"]["bg"] == rgb("#FF0000")
    avant_annuler = copy.deepcopy(enregistrer(page, pid))
    m = gerer(page)
    carte(m, "cf1").locator("[data-dm-cf-action=edit]").click()
    couleur(page, m, "pos", "#0070C0")
    m.locator("[data-dm-cf=bold]").uncheck()
    m.locator("[data-dm-cf-action=cancel]").click()
    expect(m).to_have_attribute("data-dm-cf-mode", "manage")
    assert enregistrer(page, pid) == avant_annuler or element(projet(page, pid))["style"] == element(avant_annuler)["style"]
    m = gerer(page)
    carte(m, "cf8").locator("[data-dm-cf-action=delete]").click()
    expect(carte(m, "cf8")).to_have_count(0)
    assert rendu(page)["r3|c2"]["bg"] == rendu0["r3|c2"]["bg"]                        # échelle retirée : style de base exact
    fermer_menu(page)
    clic_vide(page)
    page.keyboard.press("Control+z")
    expect(td(page, "r3", "c2")).to_have_attribute("data-dm-cf", "1")
    page.keyboard.press("Control+y")
    expect(td(page, "r3", "c2")).not_to_have_attribute("data-dm-cf", "1")
    page.keyboard.press("Control+z")
    expect(td(page, "r3", "c2")).to_have_attribute("data-dm-cf", "1")

    # tri réel (menu contextuel) : YTD croissant → les couleurs suivent les fonds, classements inchangés
    avant_tri = rendu(page)
    preuve(page, "06_avant_tri")
    menu_contextuel(page, "r3", "c5", "Trier", "Tri croissant")
    page.wait_for_function("() => document.querySelector(\".dm-workspace-slide [data-dm-element-id='tf'] tr:nth-child(2) td\").dataset.dmRow === 'r5'")
    assert ordre(page) == ["r1", "r5", "r4", "r3", "r2"]
    apres_tri = rendu(page)
    preuve(page, "07_apres_tri", {"avant": avant_tri, "apres": apres_tri})
    assert {k: v for k, v in apres_tri.items()} == avant_tri                          # même rendu par cellule (clé de ligne)

    # modification manuelle et formule : 5 jours de Fonds C (0) → positif ; 1 mois de Fonds D = formule =D3*2 (B -2 % × 2)
    fermer_menu(page)
    td(page, "r4", "c3").click(); page.keyboard.type("0,03"); page.keyboard.press("Enter")
    expect(td(page, "r4", "c3")).to_have_attribute("data-dm-cf", "1")
    assert rendu(page)["r4|c3"]["color"] == rgb("#167337")
    ligne_b = ordre(page).index("r3") + 1
    td(page, "r5", "c4").click(); page.keyboard.type(f"=D{ligne_b}*2"); page.keyboard.press("Enter")
    expect(td(page, "r5", "c4")).to_have_text("-4,00 %")
    r = rendu(page)
    assert r["r5|c4"]["bar"][:2] == [0, 50] and r["r3|c4"]["bar"][:2] == [25, 25]   # nouveau max absolu 4 % : barres recalculées

    # actualisation DataLoader synthétique de la VL : valeurs remplacées par la source, règles recalculées, identités stables
    vl = {"ZZF01 XX": 150.0, "ZZF02 XX": 300.0, "ZZF03 XX": 250.0, "ZZF04 XX": 100.0}

    def points(route):
        serie = parse_qs(urlparse(route.request.url).query).get("serie", [""])[0]
        t = serie.split("|")[1] if serie.count("|") == 2 else ""
        if t not in vl:
            return route.continue_()
        return route.fulfill(status=200, content_type="application/json", body=json.dumps({"points": [{"date": "2026-11-27", "value": vl[t]}]}))

    page.route("**/api/donnees/points?*", points)
    fermer_menu(page)
    actualiser_dl(page, "tf", "2026-11-30")
    page.keyboard.press("Escape")
    p = enregistrer(page, pid)
    assert [element(p)["content"]["rows"][i]["cells"]["c2"]["value"] for i in range(1, 5)] == [100.0, 250.0, 300.0, 150.0]   # ordre trié r5, r4, r3, r2
    r = rendu(page)
    assert r["r4|c2"]["bg"] == rgb("#FFC000") and r["r2|c2"]["bg"] == rgb("#FF0000")   # séries / clés : toujours Fonds C / Fonds A
    assert r["r3|c2"]["bg"] == rgb("#8BC99A") and r["r5|c2"]["bg"] == rgb("#E99797")   # échelle : max 300 (B), min 100 (D)
    preuve(page, "08_apres_actualisation_dataloader", r)

    # insertion d'une ligne sous Fonds B : nouvelle clé, aucune règle transférée, couleurs inchangées
    avant_ins = rendu(page)
    menu_contextuel(page, "r3", "c1", "Lignes et colonnes", "Insérer une ligne en dessous")
    p = enregistrer(page, pid)
    neuve = [x["rowKey"] for x in element(p)["content"]["rows"] if x["rowKey"] not in ("r1", "r2", "r3", "r4", "r5")]
    assert len(neuve) == 1 and not M.resoudre(element(p))["cells"].get(neuve[0], {}).get("c1")
    apres_ins = rendu(page)
    assert all(apres_ins[k]["bg"] == avant_ins[k]["bg"] for k in avant_ins if not k.endswith("|c3") and not k.endswith("|c4"))
    clic_vide(page)
    page.keyboard.press("Control+z")
    expect(td(page, neuve[0], "c1")).to_have_count(0)

    # colonnes : suppression de « 1 mois » (barres, confirmée) → règle inerte ; la colonne insérée (clé c4 réutilisée) ne la récupère jamais
    menu_contextuel(page, "r2", "c4", "Lignes et colonnes", "Supprimer la colonne")
    page.get_by_role("button", name="Supprimer les valeurs").click()
    expect(td(page, "r2", "c4")).to_have_count(0)
    menu_contextuel(page, "r2", "c3", "Lignes et colonnes", "Insérer une colonne à droite")
    p = enregistrer(page, pid)
    assert "c4" in [c["columnKey"] for c in element(p)["content"]["columns"]]       # clé c4 réutilisée par TRAME…
    bars_rule = next(x for x in element(p)["style"]["conditionalRules"] if x["type"] == "bars")
    assert bars_rule["columnKey"] is None and not page.locator(".dm-workspace-slide [data-dm-element-id='tf'] [data-dm-cf-bar]").count()   # …sans la règle
    m = gerer(page)
    expect(carte(m, "cf2").locator("[data-dm-cf-status]")).to_have_attribute("data-dm-cf-status", "missing-column")
    preuve(page, "09_colonne_supprimee_regle_inactive")
    fermer_menu(page)
    clic_vide(page)
    page.keyboard.press("Control+z"); page.keyboard.press("Control+z")              # insertion puis suppression annulées
    expect(page.locator(".dm-workspace-slide [data-dm-element-id='tf'] [data-dm-cf-bar]").first).to_be_visible()

    # second tableau indépendant : mise en évidence permanente d'une ligne NON reliée, suppression confirmée, clé r2 réutilisée
    regle(page, "r2", "c2", "sign", eid="tz")
    regle(page, "r2", "c1", "permanent", lambda m: couleur(page, m, "fill", "#FF0000"), eid="tz")
    assert rendu(page, "tz")["r2|c1"]["bg"] == rgb("#FF0000")
    menu_contextuel(page, "r2", "c1", "Lignes et colonnes", "Supprimer la ligne", eid="tz")
    page.get_by_role("button", name="Supprimer les valeurs").click()
    expect(td(page, "r2", "c1", "tz")).to_have_count(0)
    menu_contextuel(page, "r1", "c1", "Lignes et colonnes", "Insérer une ligne en dessous", eid="tz")
    p = enregistrer(page, pid)
    tz = element(p, "tz")
    assert [x["rowKey"] for x in tz["content"]["rows"]].count("r2") == 1            # clé r2 libérée puis réutilisée…
    assert tz["style"]["conditionalRules"][1]["rowKey"] is None and rendu(page, "tz")["r2|c1"]["bg"] != rgb("#FF0000")   # …sans la règle
    m = gerer(page, "tz", "r3", "c1")
    expect(carte(m, "cf2").locator("[data-dm-cf-status]")).to_have_attribute("data-dm-cf-status", "missing-row")
    preuve(page, "09b_ligne_supprimee_regle_inactive")
    fermer_menu(page)
    clic_vide(page)
    page.keyboard.press("Control+z"); page.keyboard.press("Control+z")
    expect(td(page, "r2", "c1", "tz")).to_have_text("1")
    assert rendu(page, "tz")["r2|c1"]["bg"] == rgb("#FF0000")                       # Undo : règle et ligne restaurées

    # tableau verrouillé avec fusion : règle graphique autorisée, valeurs non modifiables, aucune contamination
    regle(page, "r2", "c1", "bars", eid="tl")
    p = enregistrer(page, pid)
    assert [x["type"] for x in element(p, "tz")["style"]["conditionalRules"]] == ["sign", "permanent"]
    assert [x["type"] for x in element(p, "tl")["style"]["conditionalRules"]] == ["bars"] and element(p, "tl")["locked"] is True
    assert len(element(p)["style"]["conditionalRules"]) == 8
    rl = rendu(page, "tl")
    assert rl["r2|c1"]["bar"] and rl["r1|c1"]["bar"] is None and rl["r1|c1"]["text"] == "Total"   # fusion : texte ignoré
    assert rendu(page, "tz")["r3|c2"]["color"] == rgb("#BC1D2B")
    # sauvegarde, F5, réouverture : règles et rendu identiques ; données intactes hors modifications volontaires
    avant_f5 = rendu(page)
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tf'] [data-dm-cf]")
    assert rendu(page) == avant_f5
    p = projet(page, pid)
    d = valeurs(element(p))
    modifies = {("r4", "c3"), ("r5", "c4")} | {(k, "c2") for k in ("r2", "r3", "r4", "r5")}
    assert {k: v for k, v in d.items() if k not in modifies} == {k: v for k, v in donnees0.items() if k not in modifies}
    assert d[("r4", "c3")][0] > 0 and json.loads(d[("r5", "c4")][1])["expr"] == f"=D{ligne_b}*2"
    preuve(page, "10_apres_f5", {"regles": element(p)["style"]["conditionalRules"]})

    # duplication de slide : règles copiées, état indépendant
    regles_avant = element(p)["style"]["conditionalRules"]
    commande(page, 0, "Dupliquer la slide")
    p2 = enregistrer(page, pid)
    copie = p2["slides"][1]["elements"][0]
    assert copie["elementId"] != "tf" and copie["style"]["conditionalRules"] == regles_avant
    m = gerer(page, copie["elementId"])
    carte(m, "cf1").locator("[data-dm-cf-action=toggle]").uncheck()
    p2 = enregistrer(page, pid)
    assert element(p2, copie["elementId"])["style"]["conditionalRules"][0]["enabled"] is False
    assert element(p2)["style"]["conditionalRules"] == regles_avant                    # original intact : aucun état partagé
    preuve(page, "10b_slide_dupliquee")
    p = p2

    # exports réels : PDF (Edge sans interface) et PowerPoint natif
    rev = p["trame"]["revision"]
    rep = page.request.post(f"{env['base']}/api/projets/{pid}/export.pdf", data={"revision": rev})
    assert rep.ok, rep.text()
    pdf = rep.body()
    assert pdf[:5] == b"%PDF-"
    rep = page.request.post(f"{env['base']}/api/projets/{pid}/export.pptx", data={"revision": rev, "confirmations": []})
    assert rep.ok, rep.text()
    pptx = rep.body()
    if PREUVES:
        (Path(PREUVES) / "exports").mkdir(parents=True, exist_ok=True)
        (Path(PREUVES) / "exports" / "P11-10_synthetique.pdf").write_bytes(pdf)
        (Path(PREUVES) / "exports" / "P11-10_synthetique.pptx").write_bytes(pptx)
    verifier_pptx(pptx, element(p), regles_avant)
    preuve(page, "11_avant_export")


def verifier_pptx(octets, el, regles):
    """Tableau PowerPoint NATIF (a:tbl dans un graphicFrame, aucune image), cellules modifiables, styles conditionnels écrits."""
    from lxml import etree
    from pptx import Presentation
    from pptx.oxml.ns import qn
    prs = Presentation(io.BytesIO(octets))
    s = prs.slides[0]
    assert not [sh for sh in s.shapes if sh.shape_type == 13], "image dans la slide"   # 13 = PICTURE
    tables = [sh for sh in s.shapes if sh.has_table]
    assert len(tables) == 3
    tab = max(tables, key=lambda t: len(t.table.columns))
    ids = [r["rowKey"] for r in el["content"]["rows"]]
    cols = [c["columnKey"] for c in el["content"]["columns"]]
    res = M.resoudre(el)["cells"]
    vus = {"grad": 0, "solid": 0, "texte": 0}
    for i, rk in enumerate(ids):
        for j, ck in enumerate(cols):
            cell = tab.table.cell(i, j)
            fx = res.get(rk, {}).get(ck, {})
            tcPr = cell._tc.tcPr
            if fx.get("bar"):
                g = tcPr.find(qn("a:gradFill"))
                assert g is not None, (rk, ck)
                b = fx["bar"]
                pos = [int(x.get("pos")) for x in g.iter(qn("a:gs"))]
                if b["width"]:
                    assert int(round(b["left"] * 1000)) in pos and int(round((b["left"] + b["width"]) * 1000)) in pos or b["left"] + b["width"] >= 49.6, (rk, ck, pos)
                vus["grad"] += 1
            elif fx.get("fill"):
                f = tcPr.find(qn("a:solidFill"))
                assert f is not None and f[0].get("val") == fx["fill"].lstrip("#"), (rk, ck)
                vus["solid"] += 1
            if fx.get("color"):
                runs = list(cell._tc.iter(qn("a:rPr")))
                assert runs and all(r.find(qn("a:solidFill"))[0].get("val") == fx["color"].lstrip("#") for r in runs), (rk, ck)
                vus["texte"] += 1
            texte = cell.text_frame.text
            assert texte == "" or isinstance(texte, str)
    assert vus["grad"] and vus["solid"] and vus["texte"], vus
    noms = {tab.table.cell(i, 0).text_frame.text for i in range(len(ids))}
    assert {"Fonds A", "Fonds B", "Fonds C", "Fonds D"} <= noms                       # contenu modifiable conservé (ordre trié)


# --- 3. actualisation Excel synthétique : identités par clé de ligne et nom exact -------------------------------------
def classeur(chemin, lignes):
    cel = {"A1": ("s", "Fonds", 4), "B1": ("s", "Perf", 4)}
    for r, (nom, v) in enumerate(lignes, start=2):
        cel[f"A{r}"] = ("s", nom)
        cel[f"B{r}"] = ("n", v, 1)
    ecrire_classeur(chemin, [{"name": "Perf", "cells": cel, "tables": [{"name": "T_Fonds", "ref": f"A1:B{len(lignes) + 1}",
                                                                          "columns": [(1, "Fonds"), (2, "Perf")]}]}])


def test_excel_actualisation_identites(ouvrir, env):
    page, _ = ouvrir(scene=False)
    fichier = env["racine"] / "Fonds.xlsx"
    classeur(fichier, [("Alpha", 0.02), ("Beta", -0.01), ("Gamma", 0.05)])
    pid, eid = importer(page, env, "Fonds.xlsx", "Fonds", objet="T_Fonds")
    p = t5.enregistrer_et_lire(page, pid)
    el = element(p, eid)
    cle = {lb: k for lb, k in el["excelLink"]["keys"]["rows"]}
    tete = el["excelLink"]["keys"]["headerRow"]
    # règles créées par le ruban : Alpha (clé de ligne) rouge, Gamma (nom exact) orange, signe + barres sur Perf
    regle(page, cle["Alpha"], "c1", "permanent", lambda m: couleur(page, m, "fill", "#FF0000"), eid=eid)

    def gamma(m):
        m.locator("[data-dm-cf=match]").select_option("text")
        m.locator("[data-dm-cf=text]").fill("Gamma")
        couleur(page, m, "fill", "#FFC000")
    regle(page, cle["Gamma"], "c1", "permanent", gamma, eid=eid)
    regle(page, cle["Alpha"], "c2", "sign", eid=eid)
    regle(page, cle["Alpha"], "c2", "bars", eid=eid)
    fermer_menu(page)
    p = t5.enregistrer_et_lire(page, pid)
    donnees_avant = valeurs(element(p, eid))
    preuve(page, "20_excel_avant")
    # Excel : ordre et valeurs modifiés → couleurs attachées aux mêmes fonds, signe et barres recalculés
    classeur(fichier, [("Gamma", -0.04), ("Alpha", 0.01), ("Beta", 0.03)])
    actualiser_xl(page, "")
    r = rendu(page, eid)
    assert r[cle["Alpha"] + "|c1"]["bg"] == rgb("#FF0000") and r[cle["Gamma"] + "|c1"]["bg"] == rgb("#FFC000")
    assert r[cle["Gamma"] + "|c2"]["color"] == rgb("#BC1D2B") and r[cle["Beta"] + "|c2"]["color"] == rgb("#167337")
    assert r[cle["Gamma"] + "|c2"]["bar"][:2] == [0, 50] and r[tete + "|c2"]["bar"] is None
    preuve(page, "21_excel_apres_reordonnancement", r)
    # Alpha et Gamma disparaissent : règles inactives, jamais transférées à Beta
    classeur(fichier, [("Beta", 0.03)])
    actualiser_xl(page, "")
    r = rendu(page, eid)
    assert r[cle["Beta"] + "|c1"]["bg"] in ("", rgb("#FFFFFF")) or "fill" not in M.resoudre(element(t5.enregistrer_et_lire(page, pid), eid))["cells"].get(cle["Beta"], {}).get("c1", {})
    # réapparition : Gamma (nom exact) retrouve sa couleur ; Alpha (nouvelle clé de ligne attribuée par Excel) reste inactive
    classeur(fichier, [("Beta", 0.03), ("Alpha", 0.02), ("Gamma", 0.01)])
    actualiser_xl(page, "")
    p = t5.enregistrer_et_lire(page, pid)
    el = element(p, eid)
    cle2 = {lb: k for lb, k in el["excelLink"]["keys"]["rows"]}
    res = M.resoudre(el)
    assert res["cells"][cle2["Gamma"]]["c1"]["fill"] == "#FFC000"
    assert res["cells"].get(cle2["Alpha"], {}).get("c1", {}).get("fill") is None   # clé orpheline à la disparition : jamais rattachée
    assert next(x for x in el["style"]["conditionalRules"] if x["type"] == "permanent" and x["match"] == "row")["rowKey"] is None
    assert "fill" not in res["cells"].get(cle2["Beta"], {}).get("c1", {})
    assert len(el["style"]["conditionalRules"]) == 4                                   # erreurs d'actualisation : règles jamais supprimées
    preuve(page, "22_excel_reapparition", {"statuts": res["status"], "cles_avant": cle, "cles_apres": cle2})


# --- 4. modes clair et sombre, zoom : menu, éditeur, gestionnaire ----------------------------------------------------
def test_modes_clair_sombre_et_zoom(ouvrir):
    for sombre in (False, True):
        page, pid = ouvrir(sombre=sombre)
        nom = "sombre" if sombre else "clair"
        regle(page, "r2", "c3", "sign")
        regle(page, "r2", "c4", "bars")
        m = ouvrir_menu(page, "r2", "c5")
        preuve(page, f"30_menu_{nom}")
        m.locator("[data-dm-cf-type=permanent]").click()
        preuve(page, f"31_editeur_{nom}")
        m.locator("[data-dm-cf-action=cancel]").click()
        m.locator("[data-dm-cf-action=manage]").click()
        preuve(page, f"32_gestionnaire_{nom}")
        box = m.bounding_box()
        assert box and box["x"] >= 0 and box["y"] >= 0 and box["x"] + box["width"] <= 1600 and box["y"] + box["height"] <= 1000
        fermer_menu(page)
        largeur = td(page, "r3", "c4").bounding_box()["width"]
        for libelle in ("Zoom avant", "Zoom avant", "Zoom arrière"):   # niveaux de zoom réels (barre d'état)
            page.locator(f"button[aria-label='{libelle}']:visible, button[title='{libelle}']:visible").first.click()
            r = rendu(page)
            assert r["r2|c3"]["color"] == rgb("#BC1D2B") and r["r3|c4"]["bar"] == [round(50 - 50 * 2 / 3, 2), round(50 * 2 / 3, 2), rgb("#EE929A")]
        assert td(page, "r3", "c4").bounding_box()["width"] != largeur                 # le zoom a réellement changé, barres en %
        preuve(page, f"33_zoom_{nom}")
        if sombre:
            continue
        # effacements du POC : colonne (règles de ligne entière conservées), puis tableau entier ; confirmation explicite
        regle(page, "r2", "c3", "permanent")
        m = ouvrir_menu(page, "r3", "c3")
        effacer = m.locator("[data-dm-cf-action=clear-column]")
        effacer.click()
        expect(effacer).to_contain_text("Confirmer")
        effacer.click()
        p = enregistrer(page, pid)
        assert [x["type"] for x in element(p)["style"]["conditionalRules"]] == ["bars", "permanent"]   # signe (c3) effacé, ligne entière gardée
        m = ouvrir_menu(page, "r3", "c3")
        tout = m.locator("[data-dm-cf-action=clear-all]")
        tout.click()
        expect(tout).to_contain_text("Confirmer")
        tout.click()
        p = enregistrer(page, pid)
        assert "conditionalRules" not in element(p)["style"] and rendu(page)["r2|c3"]["color"] == ""
        clic_vide(page)
        page.keyboard.press("Control+z")                                               # effacement annulable
        expect(td(page, "r3", "c4")).to_have_attribute("data-dm-cf-bar", re.compile(r"\|"))
