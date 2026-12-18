"""P11-10 PATCH V144 dans le VRAI Workspace : parité JS/Python (D1-D4), validation serveur réelle (D4), réutilisation d'une
clé après « copier une plage → coller comme nouveau tableau » (§ 9), unités incompatibles suspendues et réactivées par une
vraie action utilisateur, Workspace + miniatures + exports PDF / PPTX réels (D3). Données exclusivement synthétiques."""
from __future__ import annotations

import io
import json
import os
from pathlib import Path

from playwright.sync_api import expect

from test_p11_10_workspace import (CREER, carte, clic_vide, element, enregistrer, env, fermer_menu, gerer, menu_contextuel, ouvrir,  # noqa: F401
                                   ouvrir_menu, regle, rendu, rgb, td)
from test_p11_10_patch_v144 import CORPUS, VECTEURS_V144
from test_p11_10_mise_en_forme_conditionnelle import erreurs as erreurs_py
from trame import mise_en_forme_conditionnelle as M

PREUVES = os.environ.get("TRAME_P1110_V144_PREUVES")
NORMES = [[0.07, 2], [700, -2], [0.0701, 2], [1_000_000_000.5, 0], [1e-10, 0], [-1e-10, 0], [0.1 + 0.2, 0], [123456789012345678, 0], [1 / 3, 0],
          [2 / 3, 2], [-0.0, 0], [5e-324, 0], [1.7976931348623157e308, 0], [99999999999999999, 0], [0.29, 2], [1.005, 2], [1e21, 0], [1.23456e-198, 2],
          [-0.015, 2], [12.345, -2], [999999999999999.9, 0], [0.5, 0]]


def preuve(page, nom, data=None):
    if not PREUVES:
        return
    d = Path(PREUVES)
    (d / "captures").mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(d / "captures" / f"{nom}.png"), animations="disabled")
    if data is not None:
        (d / "donnees").mkdir(parents=True, exist_ok=True)
        (d / "donnees" / f"{nom}.json").write_text(json.dumps(data, ensure_ascii=False, indent=1, sort_keys=True, default=str), encoding="utf-8")


def projet(page, pid):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)


# --- D1 / D2 / D3 / D4 : parité JavaScript / Python ---------------------------------------------------------------
def test_parite_v144(ouvrir):
    page, _ = ouvrir(scene=False)
    js = page.evaluate("v => Object.fromEntries(Object.entries(v).map(([k, el]) => [k, DeckMaker.conditionalFormat.resolve(el)]))", VECTEURS_V144)
    py = {k: M.resoudre(el) for k, el in VECTEURS_V144.items()}
    assert json.loads(json.dumps(js)) == json.loads(json.dumps(py))
    nj = page.evaluate("l => l.map(([v, s]) => DeckMaker.conditionalFormat.normalize(v, s))", NORMES)
    npy = [M.normaliser(v, s) for v, s in NORMES]
    assert nj == npy, [(a, b, c) for a, b, c in zip(NORMES, nj, npy) if b != c]
    verdicts_js = page.evaluate("cas => cas.map(c => DeckMaker.conditionalFormat.validate(c).length === 0)", [c[1] for c in CORPUS])
    verdicts_py = [erreurs_py(c[1]) == [] for c in CORPUS]
    ecarts = [(c[0], a, b) for c, a, b in zip(CORPUS, verdicts_js, verdicts_py) if a != b]
    assert not ecarts, ecarts
    assert verdicts_py == [c[2] for c in CORPUS]
    preuve(page, "v144_00_parite", {"normalisation": [[v, s, r] for (v, s), r in zip(NORMES, npy)], "resolutions": py,
                                    "corpus": [[c[0], c[2], a, b] for c, a, b in zip(CORPUS, verdicts_js, verdicts_py)]})


# --- D4 : validation serveur réelle ---------------------------------------------------------------------------------
PUT = """async ([id, regles]) => {
  const p = await (await fetch('api/projets/' + id)).json();
  p.slides[0].elements.find(e => e.elementId === 'tf').style.conditionalRules = regles;
  const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision, calculationContract: 'trame-calc-1' }) });
  return [r.status, await r.text()];
}"""


def test_validation_serveur_reelle(ouvrir):
    page, pid = ouvrir()
    invalide = [{"id": "cf1", "type": "threshold", "enabled": True, "columnKey": "c5", "op": "gt", "a": 0, "b": None, "unit": "pct", "scope": "cell",
                 "style": {"color": None, "bold": True}}]   # style.fill absent : accepté par le serveur V142
    statut, texte = page.evaluate(PUT, [pid, invalide])
    assert statut in (400, 409, 422) and "conditionalRules" in texte, (statut, texte)
    statut, texte = page.evaluate(PUT, [pid, [dict(invalide[0], style={"fill": None, "color": None, "bold": True})]])
    assert statut == 200, texte
    preuve(page, "v144_01_validation_serveur", {"refus": texte[:400] if statut != 200 else None})


# --- § 9 : clé réutilisée après « copier une plage → coller comme nouveau tableau » ------------------------------------
def test_reutilisation_cle_plage_collee(ouvrir):
    page, pid = ouvrir()
    regle(page, "r2", "c1", "permanent", lambda m: None, eid="tz")                    # ligne r2 de tz (valeurs 1 / -1), fond orange
    fermer_menu(page)
    orange = rgb("#E8AD29")
    assert rendu(page, "tz")["r2|c1"]["bg"] == orange
    td(page, "r3", "c1", "tz").click()
    td(page, "r4", "c2", "tz").click(modifiers=["Shift"])
    page.keyboard.press("Control+c")
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+v")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide .dm-workspace-el--table').length === 4")
    p = enregistrer(page, pid)
    nouveau = next(e for e in p["slides"][0]["elements"] if e["kind"] == "table" and e["elementId"] not in ("tf", "tz", "tl"))
    eid = nouveau["elementId"]
    regles = nouveau["style"].get("conditionalRules", [])
    preuve(page, "v144_02_plage_collee", {"lignes": [r["rowKey"] for r in nouveau["content"]["rows"]], "regles": regles})
    assert [r["rowKey"] for r in nouveau["content"]["rows"]] == ["r3", "r4"]
    for _ in range(2):                                                                # deux insertions : clés r1 puis r2 (fresh)
        menu_contextuel(page, "r3", "c1", "Lignes et colonnes", "Insérer une ligne en dessous", eid=eid)
    p = enregistrer(page, pid)
    copie = element(p, eid)
    cles = [r["rowKey"] for r in copie["content"]["rows"]]
    assert "r2" in cles                                                               # clé r2 réutilisée dans la copie…
    assert rendu(page, eid)["r2|c1"]["bg"] != orange                                  # …sans hériter de la règle de tz
    assert all(r.get("rowKey") is None for r in copie["style"].get("conditionalRules", []) if r["type"] == "permanent")
    assert element(p, "tz")["style"]["conditionalRules"][0]["rowKey"] == "r2" and rendu(page, "tz")["r2|c1"]["bg"] == orange   # source intacte
    preuve(page, "v144_03_insertion_sans_transfert", {"cles": cles, "regles": copie["style"].get("conditionalRules")})


# --- D3 : unités incompatibles (vraie action utilisateur), Workspace, miniatures, PDF, PPTX ---------------------------
def test_d3_unites_workspace_et_exports(ouvrir, env):
    page, pid = ouvrir()
    p0 = projet(page, pid)
    p0_tu = page.evaluate("""async id => {   // tableau tu (5 %, 100 %, 3 % en fraction) ajouté par l'API, règles créées au ruban
      const U = DeckMaker.utils, p = await (await fetch('api/projets/' + id)).json();
      const e = U.createElement('table'); e.elementId = 'tu'; e.layout = { x: .04, y: .66, width: .3, height: .25, rotation: 0 };
      const f = { kind: 'percent', decimals: 2, percentBasis: 'fraction' };
      e.content.columns = [{ columnKey: 'c1', header: 'Perf' }];
      e.content.rows = [0.05, 1, 0.03].map((v, i) => ({ rowKey: 'r' + (i + 1), cells: { c1: { value: v, bindingId: null } } }));
      e.style.columnStyles = { c1: Object.assign(structuredClone(Object.values(e.style.columnStyles)[0]), { format: f, align: 'right' }) };
      e.bindings = [];
      p.slides[0].elements.push(e);
      const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision, calculationContract: 'trame-calc-1' }) });
      return r.status;
    }""", pid)
    assert p0_tu == 200 and p0
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tu']")
    regle(page, "r1", "c1", "rank", lambda m: m.locator("[data-dm-cf=n]").fill("1"), eid="tu")
    regle(page, "r1", "c1", "bars", eid="tu")
    r = rendu(page, "tu")
    assert r["r2|c1"]["bg"] == rgb("#B8E3C4") and r["r2|c1"]["bar"]                  # compatibles : Top 1 = 100 %
    preuve(page, "v144_10_unites_compatibles", r)
    # vraie action : la cellule r2 passe au format Devise → colonne % + devise = incompatible
    fermer_menu(page)
    td(page, "r2", "c1", "tu").click()
    page.get_by_role("combobox", name="Format de nombre").select_option("currency")
    expect(td(page, "r2", "c1", "tu")).not_to_have_attribute("data-dm-cf", "1")
    r = rendu(page, "tu")
    assert all(not v["bar"] and v["bg"] != rgb("#B8E3C4") for v in r.values()), r
    m = gerer(page, "tu", "r1", "c1")
    for rid in ("cf1", "cf2"):
        expect(carte(m, rid).locator("[data-dm-cf-status]")).to_have_attribute("data-dm-cf-status", "incompatible-units")
    preuve(page, "v144_11_unites_incompatibles_gestionnaire")
    fermer_menu(page)
    assert page.locator("[data-dm-element-id='tu'] [data-dm-cf-bar]").count() == 0   # ni Workspace ni miniatures
    p = enregistrer(page, pid)
    tu = element(p, "tu")
    assert [x["type"] for x in tu["style"]["conditionalRules"]] == ["rank", "bars"]   # règles conservées
    assert [x["cells"]["c1"]["value"] for x in tu["content"]["rows"]] == [0.05, 1, 0.03]   # données intactes
    rev = p["trame"]["revision"]
    pdf = page.request.post(f"{env['base']}/api/projets/{pid}/export.pdf", data={"revision": rev})
    pptx = page.request.post(f"{env['base']}/api/projets/{pid}/export.pptx", data={"revision": rev, "confirmations": []})
    assert pdf.ok and pptx.ok, (pdf.text(), pptx.text())
    remplis = cellules_pptx(pptx.body())
    assert all(c["grad"] is None and c["solid"] in (None, "FFFFFF") for c in remplis), remplis   # règles suspendues : aucun style conditionnel
    if PREUVES:
        (Path(PREUVES) / "exports").mkdir(parents=True, exist_ok=True)
        (Path(PREUVES) / "exports" / "V144_unites_incompatibles.pdf").write_bytes(pdf.body())
        (Path(PREUVES) / "exports" / "V144_unites_incompatibles.pptx").write_bytes(pptx.body())
    # retour à des unités compatibles : réactivation automatique
    td(page, "r2", "c1", "tu").click()
    page.get_by_role("combobox", name="Format de nombre").select_option("percent")
    expect(td(page, "r2", "c1", "tu")).to_have_attribute("data-dm-cf", "1")
    p = enregistrer(page, pid)
    pptx2 = page.request.post(f"{env['base']}/api/projets/{pid}/export.pptx", data={"revision": p["trame"]["revision"], "confirmations": []})
    assert pptx2.ok
    remplis = cellules_pptx(pptx2.body())
    tu = element(p, "tu")   # r2 repassé en Pourcentage (points) : 1 % ; Top 1 = r1 (5 %), barre pleine largeur
    assert M.resoudre(tu)["status"] == {"cf1": "ok", "cf2": "ok"} and M.resoudre(tu)["cells"]["r1"]["c1"]["fill"] == "#B8E3C4"
    assert all(c["grad"] for c in remplis) and remplis[0]["grad"] == ["83CFA1", "83CFA1"], remplis   # barres réactivées dans le PPTX
    if PREUVES:
        (Path(PREUVES) / "exports" / "V144_unites_compatibles.pptx").write_bytes(pptx2.body())
    preuve(page, "v144_12_reactivation", rendu(page, "tu"))


def cellules_pptx(octets):
    """Tableau « tu » (1 colonne, 3 lignes) du PPTX natif (aucune image) : couleurs du dégradé (barres) ou fond uni de chaque cellule."""
    from pptx import Presentation
    from pptx.oxml.ns import qn
    s = Presentation(io.BytesIO(octets)).slides[0]
    assert not [sh for sh in s.shapes if sh.shape_type == 13]
    tab = next(sh for sh in s.shapes if sh.has_table and len(sh.table.columns) == 1 and len(sh.table.rows) == 3)
    out = []
    for i in range(3):
        tc = tab.table.cell(i, 0)._tc.tcPr
        g, f = tc.find(qn("a:gradFill")), tc.find(qn("a:solidFill"))
        out.append({"grad": [x[0].get("val") for x in g.iter(qn("a:gs"))] if g is not None else None, "solid": f[0].get("val") if f is not None else None})
    return out