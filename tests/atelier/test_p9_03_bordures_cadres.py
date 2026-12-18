"""P9-03 — bordures des zones de texte et des graphiques (9 - PHASE 9.md, BUG FEATURES N°3).

Vrai serveur Trame (banc_phase4.ws), données synthétiques. Décision (12/11) : les trois boutons des bordures
des tableaux (Accueil › Police : Bordures, Style des bordures, Couleur des bordures) servent aussi aux zones de texte et
aux graphiques. Bordures = aperçu du rectangle, quatre côtés cliquables, interrupteur ON/OFF (réglages conservés).
Modèle : style.frameBorder { enabled, sides, widthPt, dash, color } (facultatif, absent = aucune bordure).
"""
import os
from pathlib import Path

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import elements_de_test, serveur
from test_selection_alignement import enregistrer
from aides_ruban import choisir_couleur

AJOUTS = """[['tx-1', .05, .62, .26, .14, false], ['tx-2', .36, .62, .22, .12, false], ['tx-k', .62, .62, .16, .10, true]]
  .map(([id, x, y, width, height, locked]) => { const e = U.createElement('text');
    Object.assign(e, {elementId: id, name: id, locked, layout: {x, y, width, height, rotation: 0}}); return e; })
  .concat([Object.assign(U.createElement('shape'), {elementId: 'sh-1', name: 'sh-1', layout: {x: .82, y: .62, width: .12, height: .12, rotation: 0}})])"""
POLICE = ".dm-workspace-ribbon .dm-workspace-group[aria-label='Police']"
MENU = ".dm-workspace-menu:not([aria-hidden=true]):not(.dm-anim-sortie)"
ROUGE_GB = {"enabled": True, "sides": {"top": False, "right": False, "bottom": True, "left": True}, "widthPt": 2, "dash": "solid", "color": "#C00000"}


def capture(page, nom):
    dossier = os.environ.get("TRAME_P9_PREUVES")
    if dossier:
        chemin = Path(dossier) / "captures"
        chemin.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(chemin / f"{nom}.png"), animations="disabled")


def els(page, pid):
    return {e["elementId"]: e for e in serveur(page, pid)["slides"][0]["elements"]}


def choisir(page, *ids):
    page.keyboard.press("Escape")
    for i, eid in enumerate(ids):
        page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']").click(position={"x": 14, "y": 14}, modifiers=["Control"] if i else None)
    page.get_by_role("tab", name="Accueil", exact=True).click()


def bordures(page):
    page.locator(POLICE + " [aria-label='Bordures']").click()
    m = page.locator(MENU).last
    m.wait_for()
    return m


def style_menu(page, libelle):
    page.locator(POLICE + " [aria-label='Style des bordures']").click()
    m = page.locator(MENU).last
    m.locator(".dm-workspace-menu__item").filter(has=page.locator(".dm-workspace-menu__label", has_text=libelle)).first.click()


def calque(page, eid):
    """Bordures dessinées : {côté: (largeur px, style, couleur)} ou None sans calque."""
    return page.evaluate("""eid => { const n = document.querySelector(`.dm-workspace-slide [data-dm-element-id='${eid}'] .dm-workspace-el__frame-border`);
      if (!n) return null; const c = getComputedStyle(n), o = {};
      for (const s of ['Top', 'Right', 'Bottom', 'Left']) o[s.toLowerCase()] = [parseFloat(c['border' + s + 'Width']), c['border' + s + 'Style'], c['border' + s + 'Color']];
      return o; }""", eid)


def test_p9_03_bordures_des_zones_de_texte_et_graphiques(ws):  # noqa: F811
    page, pid = ws(elements_de_test(), ajouts=AJOUTS)
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tx-1']")
    avant = els(page, pid)
    assert all("frameBorder" not in (e.get("style") or {}) for e in avant.values())   # ancien modèle : aucune bordure

    # 1. Zone de texte : trio de Police actif, menu Bordures = aperçu, quatre côtés, interrupteur OFF
    choisir(page, 'tx-1')
    for libelle in ("Bordures", "Style des bordures", "Couleur des bordures"):
        assert page.locator(POLICE + f" [aria-label='{libelle}']").first.is_enabled(), libelle
    m = bordures(page)
    cotes = m.locator(".dm-workspace-frame-picker__side")
    assert cotes.count() == 4 and m.locator(".dm-workspace-frame-picker__switch").get_attribute("aria-checked") == "false"
    # 2. Exemple du rapport : gauche et bas, rouge, 2 pt (le menu reste ouvert entre deux côtés)
    m.locator("[aria-label='Bordure gauche']").click()
    m.locator("[aria-label='Bordure bas']").click()
    assert [cotes.nth(i).get_attribute("aria-pressed") for i in range(4)] == ["false", "false", "true", "true"]   # haut, droite, bas, gauche
    page.keyboard.press("Escape")
    style_menu(page, "Épaisseur : 2 pt")
    choisir_couleur(page, "Couleur des bordures", "#C00000")
    enregistrer(page)
    assert els(page, pid)['tx-1']['style']['frameBorder'] == ROUGE_GB
    c = calque(page, 'tx-1')
    assert c['top'][1] == 'none' and c['right'][1] == 'none'
    assert c['left'][1] == c['bottom'][1] == 'solid' and c['left'][2] == c['bottom'][2] == 'rgb(192, 0, 0)' and c['left'][0] >= 2
    m = bordures(page)
    capture(page, "P9-03-menu-bordures-texte-gauche-bas")
    # 3. OFF puis ON : réglages conservés à l'identique
    inter = m.locator(".dm-workspace-frame-picker__switch")
    inter.click()
    assert inter.get_attribute("aria-checked") == "false" and calque(page, 'tx-1') is None
    page.keyboard.press("Escape")
    enregistrer(page)
    assert els(page, pid)['tx-1']['style']['frameBorder'] == dict(ROUGE_GB, enabled=False)
    m = bordures(page)
    assert [m.locator(".dm-workspace-frame-picker__side").nth(i).get_attribute("aria-pressed") for i in range(4)] == ["false", "false", "true", "true"]
    capture(page, "P9-03-menu-bordures-texte-off")
    m.locator(".dm-workspace-frame-picker__switch").click()
    page.keyboard.press("Escape")
    enregistrer(page)
    assert els(page, pid)['tx-1']['style']['frameBorder'] == ROUGE_GB
    tx1 = els(page, pid)['tx-1']
    assert {k: v for k, v in tx1.items() if k != 'style'} == {k: v for k, v in avant['tx-1'].items() if k != 'style'}
    assert {k: v for k, v in tx1['style'].items() if k != 'frameBorder'} == avant['tx-1']['style']

    # 4. Graphique : ON sans côté choisi = quatre côtés, puis pointillés ; données et séries intactes
    choisir(page, 'el-pie')
    m = bordures(page)
    m.locator(".dm-workspace-frame-picker__switch").click()
    page.keyboard.press("Escape")
    style_menu(page, "Pointillés")
    enregistrer(page)
    pie = els(page, pid)['el-pie']
    assert pie['style']['frameBorder'] == {"enabled": True, "sides": dict.fromkeys(("top", "right", "bottom", "left"), True), "widthPt": 1, "dash": "dotted", "color": "#1D2939"}
    assert pie['content'] == avant['el-pie']['content'] and pie['bindings'] == avant['el-pie']['bindings']
    assert all(v[1] == 'dotted' for v in calque(page, 'el-pie').values())

    # 5. Sélection multiple : texte, graphique, forme (compatibles) et tableau (ignoré) ; texte verrouillé compris
    choisir(page, 'el-tab', 'sh-1', 'tx-k', 'el-courbe', 'tx-2')
    style_menu(page, "Épaisseur : 3 pt")
    enregistrer(page)
    multi = els(page, pid)
    for eid in ('tx-2', 'tx-k', 'el-courbe'):
        fb = multi[eid]['style']['frameBorder']
        assert fb['enabled'] and fb['widthPt'] == 3 and all(fb['sides'].values()), eid
        assert multi[eid]['layout'] == avant[eid]['layout'] and multi[eid]['locked'] == avant[eid]['locked'], eid
    assert multi['sh-1']['style']['strokeWidthPt'] == 3 and multi['el-tab'] == avant['el-tab']
    capture(page, "P9-03-bordures-texte-et-graphiques")
    # Undo / Redo : la sélection multiple s'annule d'un seul pas
    page.keyboard.press("Escape")
    page.keyboard.press("Control+z")
    enregistrer(page)
    u = els(page, pid)
    assert all("frameBorder" not in u[eid]['style'] for eid in ('tx-2', 'tx-k', 'el-courbe')) and u['sh-1'] == avant['sh-1']
    page.keyboard.press("Control+y")
    enregistrer(page)
    final = els(page, pid)
    assert final == multi

    # 6. Duplication : la bordure suit la copie
    choisir(page, 'tx-1')
    page.keyboard.press("Control+d")
    enregistrer(page)
    copies = [e for e in els(page, pid).values() if e['elementId'] not in final and e['kind'] == 'text']
    assert len(copies) == 1 and copies[0]['style']['frameBorder'] == ROUGE_GB
    page.keyboard.press("Control+z")
    enregistrer(page)

    # 7. F5 : modèle et rendu conservés ; JS valide le projet
    page.reload(); page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tx-1']")
    assert els(page, pid) == final and calque(page, 'tx-1')['left'][2] == 'rgb(192, 0, 0)'
    assert page.evaluate("id => fetch('api/projets/' + id).then(r => r.json()).then(p => DeckMaker.utils.validateProject(p))", pid) == {"ok": True, "errors": []}


INVALIDES = [
    {"enabled": True, "sides": {"top": True, "right": True, "bottom": True, "left": True}, "widthPt": 0, "dash": "solid", "color": "#000000"},
    {"enabled": True, "sides": {"top": True, "right": True, "bottom": True, "left": True}, "widthPt": 7, "dash": "solid", "color": "#000000"},
    {"enabled": True, "sides": {"top": True, "right": True, "bottom": True, "left": True}, "widthPt": 1, "dash": "double", "color": "#000000"},
    {"enabled": True, "sides": {"top": True, "right": True, "bottom": True}, "widthPt": 1, "dash": "solid", "color": "#000000"},
    {"enabled": True, "sides": {"top": True, "right": True, "bottom": True, "left": "oui"}, "widthPt": 1, "dash": "solid", "color": "#000000"},
    {"enabled": True, "sides": {"top": True, "right": True, "bottom": True, "left": True}, "widthPt": 1, "dash": "solid", "color": "rouge"},
    {"enabled": True, "sides": {"top": True, "right": True, "bottom": True, "left": True}, "widthPt": 1, "dash": "solid", "color": None},
    {"enabled": "oui", "sides": {"top": True, "right": True, "bottom": True, "left": True}, "widthPt": 1, "dash": "solid", "color": "#000000"},
    {"sides": {"top": True, "right": True, "bottom": True, "left": True}, "widthPt": 1, "dash": "solid", "color": "#000000"},
    {"enabled": True, "sides": {"top": True, "right": True, "bottom": True, "left": True}, "widthPt": 1, "dash": "solid", "color": "#000000", "radius": 2},
]


def test_p9_03_contrat_frameborder_js_python_422(ws):  # noqa: F811
    """Propriété invalide : refusée par contrats.js ET par le serveur (HTTP 422), sur un texte comme sur un graphique."""
    page, pid = ws(elements_de_test(), ajouts=AJOUTS)
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='tx-1']")
    url = page.url.split("/projets/")[0] + f"/api/projets/{pid}"
    valide = {"enabled": False, "sides": {"top": True, "right": False, "bottom": True, "left": False}, "widthPt": 0.5, "dash": "dashed", "color": "#12B76A"}
    for eid in ('tx-1', 'el-courbe'):
        for fb in INVALIDES + [valide]:
            p = page.request.get(url).json()
            next(x for x in p["slides"][0]["elements"] if x["elementId"] == eid)["style"]["frameBorder"] = fb
            js = page.evaluate("p => DeckMaker.utils.validateProject(p).ok", p)
            r = page.request.put(url, data={"projet": p, "auteur": "Test", "base": p["trame"]["revision"]})   # hors page : pas d'erreur console
            attendu = [True, 200] if fb is valide else [False, 422]
            assert [js, r.status] == attendu, (eid, fb, js, r.status, r.text()[:200])
