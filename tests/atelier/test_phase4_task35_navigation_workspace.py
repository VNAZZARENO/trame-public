"""TASK 35 (phase 4) — navigation globale masquée pendant l'édition, « Retour à l'accueil » conservé.

Avant : dans le Workspace, la barre latérale globale restait affichée (repliée, 64 px) à côté de l'en-tête du Workspace.
Après : elle est masquée sur la seule page d'édition (html[data-atelier]) ; le bouton « Retour à l'accueil » de l'en-tête
reste l'accès explicite (confirmation, Enregistrer et quitter) ; le volet des miniatures est conservé ; l'ajustement du
canevas est recalculé sur la largeur rendue. Contrôles : grand et petit écran, F5, clavier (Tab, Entrée), autres pages
inchangées, enregistrement à la sortie. Vrai serveur Trame, Edge.
"""
import pytest

from banc_phase4 import projet_serveur, puts, trame, ws  # noqa: F401
from test_personnalisation import noeud


def mesures(page):
    return page.evaluate("""() => {
      const r = s => { const n = document.querySelector(s); if (!n) return null; const b = n.getBoundingClientRect(); return {x: b.x, y: b.y, w: b.width, h: b.height}; };
      const vis = s => { const n = document.querySelector(s); return !!n && n.getClientRects().length > 0 && getComputedStyle(n).visibility !== 'hidden'; };
      return {sidebar: vis('#sidebar'), burger: vis('#mobile-menu-toggle'), main: r('main.main'), canvas: r('.dm-workspace-canvas'),
              slide: r('.dm-workspace-slide'), thumbs: vis('.dm-workspace-thumbs'), back: vis('.dm-workspace-back'),
              scale: parseFloat(getComputedStyle(document.querySelector('.dm-workspace-slide')).getPropertyValue('--dm-workspace-scale')),
              largeur: innerWidth};
    }""")


def verifier(m):
    assert not m["sidebar"] and not m["burger"], "navigation globale masquée pendant l'édition"
    assert m["main"]["x"] == 0 and abs(m["main"]["w"] - m["largeur"]) <= 1, "le Workspace prend toute la largeur"
    assert m["thumbs"] and m["back"], "volet des miniatures et Retour à l'accueil conservés"
    c, s = m["canvas"], m["slide"]
    assert s["x"] >= c["x"] - 0.5 and s["x"] + s["w"] <= c["x"] + c["w"] + 0.5 and s["y"] + s["h"] <= c["y"] + c["h"] + 0.5, "slide ajustée au canevas"


@pytest.mark.parametrize("vue", [(1600, 950), (760, 600)], ids=["grand", "petit-ecran"])
def test_navigation_masquee_canevas_recalcule_et_f5(ws, vue):
    page, pid = ws(largeur=vue[0], hauteur=vue[1])
    m = mesures(page)
    verifier(m)
    # la place rendue est réellement utilisée : la barre réaffichée (attribut retiré) réduit le canevas et l'ajustement
    page.evaluate("() => document.documentElement.removeAttribute('data-atelier')")
    page.wait_for_timeout(600)                                                          # transition de la marge (0,15 s) et ResizeObserver
    avec_barre = mesures(page)
    page.evaluate("() => document.documentElement.setAttribute('data-atelier', '')")
    page.wait_for_function("w => Math.abs(document.querySelector('.dm-workspace-canvas').getBoundingClientRect().width - w) < 0.5", arg=m["canvas"]["w"])
    if vue[0] > 768:   # au-delà du point de rupture mobile, la barre occupait 64 px (en deçà, elle était déjà hors écran)
        assert m["canvas"]["w"] - avec_barre["canvas"]["w"] == pytest.approx(64, abs=1)
        assert m["scale"] >= avec_barre["scale"], "ajustement recalculé sur la largeur rendue"
    page.wait_for_function("s => parseFloat(getComputedStyle(document.querySelector('.dm-workspace-slide')).getPropertyValue('--dm-workspace-scale')) === s", arg=m["scale"])
    page.reload()                                                                       # F5
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-tab']")
    verifier(mesures(page))
    page.goto(page.url.split("/projets/")[0] + "/donnees")                              # autres pages : inchangées
    assert page.locator("#sidebar").is_visible() or vue[0] <= 768


def test_clavier_retour_a_l_accueil_avec_enregistrement(ws):
    page, pid = ws()
    noeud(page, "el-pie").click()
    page.keyboard.press("ArrowRight")                                                    # une modification en attente
    x0 = next(e for e in projet_serveur(page, pid)["slides"][0]["elements"] if e["elementId"] == "el-pie")["layout"]["x"]
    premier = page.evaluate("""() => [...document.querySelectorAll('a[href], button, input, select, textarea, [tabindex]')]
      .filter(n => n.tabIndex >= 0 && !n.disabled && n.getClientRects().length && getComputedStyle(n).visibility !== 'hidden')[0].className""")
    assert "dm-workspace-back" in premier, "premier arrêt de tabulation : Retour à l'accueil (barre globale non atteignable)"
    page.locator(".dm-workspace-back").focus()
    page.keyboard.press("Enter")                                                     # clavier, objet encore sélectionné
    dialogue = page.locator(".dm-workspace-overlay:not(.dm-anim-sortie) .dm-workspace-dialog")
    assert "Des modifications n'ont pas été enregistrées." in dialogue.inner_text()
    with page.expect_navigation():
        dialogue.get_by_role("button", name="Enregistrer et quitter", exact=True).click()
    assert "/projets/" not in page.url, "retour à l'accueil"
    assert page.locator("#sidebar").is_visible(), "l'accueil garde sa navigation"
    x1 = next(e for e in projet_serveur(page, pid)["slides"][0]["elements"] if e["elementId"] == "el-pie")["layout"]["x"]
    assert x1 > x0, "Enregistrer et quitter : modification enregistrée"
    assert puts(page) and all(st == 200 for _, _, st in puts(page))


def test_touches_sur_un_bouton_du_ruban_cellule_ou_objet_selectionne(ws):
    """Contre-audit de l'agent 2 (R1) : une cellule sélectionnée, Entrée sur « Format pourcentage » ne faisait rien (la
    sélection de cellule descendait). Touches simples sur un bouton hors de la slide : effet natif, jamais sur les cellules
    ni sur l'objet sélectionné (Suppr ne vide rien, ne supprime rien)."""
    from banc_phase4 import scene_lot_b
    from test_tableaux_dimensions_bordures import enregistrer
    from test_tableaux_excel import onglet
    page, pid = scene_lot_b(ws)
    onglet(page, "Accueil")
    active = lambda: page.evaluate("() => { const c = document.querySelector('.dm-workspace-cell--active'); return c && c.dataset.dmRow + '/' + c.dataset.dmCol; }")
    td = lambda r, c: noeud(page, "el-tab").locator(f"td[data-dm-row='{r}'][data-dm-col='{c}']")
    td("r2", "c2").click()
    bouton = page.locator(".dm-workspace-ribbon").get_by_role("button", name="Format pourcentage", exact=True)
    bouton.focus()
    page.keyboard.press("Enter")                                                         # Entrée active le bouton
    assert active() == "r2/c2", "la sélection de cellule ne bouge pas"
    for touche in ("ArrowRight", "ArrowDown", "Delete", "Backspace"):
        bouton.focus()
        page.keyboard.press(touche)
        assert active() == "r2/c2", touche
    bouton.focus()
    page.keyboard.press("Tab")                                                           # Tab quitte le bouton, dans le ruban
    assert page.evaluate("() => !!document.activeElement.closest('.dm-workspace-ribbon')") and active() == "r2/c2"
    enregistrer(page)
    e = next(x for x in projet_serveur(page, pid)["slides"][0]["elements"] if x["elementId"] == "el-tab")
    assert e["style"]["cellStyles"]["r2"]["c2"]["format"]["kind"] == "percent", "format appliqué au clavier"
    assert e["content"]["rows"][1]["cells"]["c2"]["value"] == 1.1, "Suppr / Retour arrière sur le bouton : valeur intacte"
    decimales = e["style"]["cellStyles"]["r2"]["c2"]["format"]["decimals"]
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Ajouter une décimale", exact=True).focus()
    page.keyboard.press(" ")                                                             # Espace : activation native du bouton
    assert active() == "r2/c2"
    enregistrer(page)
    e = next(x for x in projet_serveur(page, pid)["slides"][0]["elements"] if x["elementId"] == "el-tab")
    assert e["style"]["cellStyles"]["r2"]["c2"]["format"]["decimals"] == decimales + 1 and e["content"]["rows"][1]["cells"]["c2"]["value"] == 1.1
    page.keyboard.press("Escape")
    noeud(page, "sh-a").click()                                                          # objet sélectionné
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Rechercher", exact=True).focus()   # présent pour tout objet
    page.keyboard.press("Delete")
    assert noeud(page, "sh-a").count() == 1, "Suppr sur un bouton du ruban ne supprime pas l'objet"
