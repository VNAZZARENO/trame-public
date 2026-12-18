"""Phase 10 — réunification : interactions entre développements validés séparément (aucune autre couverture).

A. Thème graphique appliqué par la galerie P10-21 (fond et zone de traçage sombres) + aperçu Data PATCH 3 : la slide prend le
   thème, l'aperçu de la sidebar Données reste sur fond blanc ; Annuler restaure le style d'origine.
B. Barre fx conditionnelle PATCH 1 + sidebar Données ouverte : rangées et colonnes de la grille du Workspace cohérentes
   (barre au-dessus du canevas seulement, panneau sur toute la hauteur), barre masquée sans hauteur hors cellule.
Serveur TRAME isolé, faux DataLoader, données exclusivement synthétiques."""
import re

from playwright.sync_api import expect

from test_p10_patch3_apercus_data_fond_blanc import app, noeud, ouvrir_donnees, verifier_blanc, SLIDE, trame  # noqa: F401
from test_patch1_barre_formule import scene, cellule, clic_objet, etat, masquee, visible, selectionnes  # noqa: F401

GAL = ".dm-workspace-menu:not(.dm-anim-sortie) .dm-themegallery"
THEME_NOIR = {"id": "gr-noir", "name": "Graphique noir", "style": {"palette": ["#111111", "#C00000"], "background": "#000000",
                                                                  "plotArea": {"background": "#808080"}}}


def test_theme_galerie_et_apercu_data_blanc(app):  # noqa: F811
    page, pid, ids, types = app("transparent")
    cat = page.evaluate("() => fetch('api/themes').then(r => r.json())")
    cat["chartThemes"] = [THEME_NOIR]
    assert page.evaluate("async c => (await fetch('api/themes', { method: 'PUT', headers: { 'Content-Type': 'application/json' },"
                         " body: JSON.stringify({ catalog: c, base: c.revision }) })).ok", cat)
    page.reload()
    page.wait_for_function("() => window.__ws && typeof __ws.getProject === 'function'")
    eid = ids["R column"]
    avant = page.evaluate(f"() => JSON.stringify(__ws.getProject().slides[0].elements.find(e => e.elementId === '{eid}').style)")
    b = noeud(page, eid).bounding_box()
    page.mouse.click(b["x"] + 6, b["y"] + 6)
    page.locator(".dm-workspace-ribbon [role=tab]", has_text="Accueil").first.click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Thèmes", exact=True).click()
    g = page.locator(GAL)
    expect(g).to_be_visible()
    g.locator("[data-dm-tg-section=all] [data-dm-tg-apply='gr-noir']").click()
    expect(page.locator(GAL)).to_have_count(0)
    s = page.evaluate(SLIDE, eid)
    assert s["fond"] == "#000000" and s["plot"]["fill"] == "#808080", ("thème non appliqué à la slide", s)
    a = ouvrir_donnees(page, eid)
    verifier_blanc(page, a, "aperçu Data après thème galerie")                  # PATCH 3 : l'aperçu reste blanc
    assert "#111111" in a["couleurs"], ("l'aperçu suit la palette du thème (séries)", a["couleurs"])
    page.keyboard.press("Escape")
    page.locator("[data-ref=btnUndo]").click()
    apres = page.evaluate(f"() => JSON.stringify(__ws.getProject().slides[0].elements.find(e => e.elementId === '{eid}').style)")
    assert apres == avant, "Annuler doit restaurer le style d'origine (une seule opération)"


def test_barre_fx_et_sidebar_donnees(scene):  # noqa: F811
    page, pid = scene()
    cellule(page, 2, 2).click()
    visible(page, "cellule active, panneau fermé", "B2")
    cellule(page, 2, 2).click(button="right")
    page.locator(".dm-workspace-menu:not([aria-hidden=true]) .dm-workspace-menu__label").filter(has_text=re.compile(r"^Ouvrir Données$")).click()
    expect(page.locator(".dm-workspace-panel")).to_be_visible()
    page.wait_for_function("() => !document.querySelector('.dm-workspace-panel').classList.contains('dm-workspace-panel--sortie')")
    page.wait_for_timeout(400)   # fin de l'animation d'ouverture de la colonne du panneau
    e = etat(page)
    geo = page.evaluate("""() => { const r = s => document.querySelector(s).getBoundingClientRect();
      const m = r('.dm-workspace-main'), b = document.querySelector('.dm-fx'), p = r('.dm-workspace-panel'), c = r('.dm-workspace-canvas');
      const bb = b && b.getClientRects().length ? b.getBoundingClientRect() : null;
      return { main: [m.top, m.bottom], panel: [p.left, p.top, p.bottom], canvas: [c.left, c.right, c.top],
               bar: bb && [bb.left, bb.right, bb.top, bb.bottom], panelMain: document.querySelector('.dm-workspace-main').classList.contains('dm-workspace-main--panel') }; }""")
    assert geo["panelMain"], geo
    assert abs(geo["panel"][1] - geo["main"][0]) <= 1 and abs(geo["panel"][2] - geo["main"][1]) <= 1, ("panneau sur toute la hauteur", geo)
    if e["visible"]:
        assert selectionnes(page)["cellules"] >= 1, ("barre visible sans cellule active", e)
        assert geo["bar"][0] >= geo["canvas"][0] - 1 and geo["bar"][1] <= geo["canvas"][1] + 1, ("barre limitée à la colonne du canevas", geo)
        assert geo["bar"][1] <= geo["panel"][0] + 1 and abs(geo["canvas"][2] - geo["bar"][3]) <= 1, ("canevas juste sous la barre, sans chevauchement", geo)
    else:
        assert e["barH"] == 0 and not e["fxClass"] and abs(geo["canvas"][2] - geo["main"][0]) <= 1, ("barre masquée : aucune hauteur", e, geo)
    clic_objet(page, "g0")
    masquee(page, "graphique sélectionné, panneau ouvert")
    geo2 = page.evaluate("() => { const p = document.querySelector('.dm-workspace-panel').getBoundingClientRect(), m = document.querySelector('.dm-workspace-main').getBoundingClientRect(); return [p.top, p.bottom, m.top, m.bottom]; }")
    assert abs(geo2[0] - geo2[2]) <= 1 and abs(geo2[1] - geo2[3]) <= 1, ("panneau toujours sur toute la hauteur", geo2)
