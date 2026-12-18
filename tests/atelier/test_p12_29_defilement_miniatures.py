"""P12-29 : le volet des miniatures garde sa position de défilement lors de toute modification du contenu d'une slide.
Véritable Workspace, projet synthétique de 24 slides. Assertions sur scrollTop réel, la slide active et le contenu de la miniature."""
import pytest
from playwright.sync_api import expect

from test_phase5_sidebar_donnees import trame  # noqa: F401

N = 24
LISTE = ".dm-workspace-thumbs"   # conteneur défilant des miniatures (ul.dm-workspace-thumblist à l'intérieur)


@pytest.fixture
def ws(navigateur, trame):
    contexts, errors = [], []

    def start():
        ctx = navigateur.new_context(viewport={"width": 1500, "height": 800})
        contexts.append(ctx)
        ctx.add_init_script("localStorage.setItem('trame-nom',JSON.stringify('Test'))")
        page = ctx.new_page()
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.goto(trame + "/donnees")
        page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        pid = page.evaluate("""async n => {
          const c = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({nom: 'P12-29 miniatures (fictif)', auteur: 'Test'})})).json();
          const p = await (await fetch('api/projets/' + c.projectId)).json();
          p.slides = Array.from({length: n}, (_, i) => {
            const s = DeckMaker.utils.createBlankSlide(); const e = DeckMaker.utils.createElement('shape');
            e.elementId = 'sh' + i; e.name = 'sh' + i; e.layout = {x: 0.3, y: 0.3, width: 0.3, height: 0.3, rotation: 0};
            e.style.fill = '#' + ((i * 40 + 60) % 256).toString(16).padStart(2, '0') + '8844'; s.elements.push(e); return s; });
          const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
          if (!r.ok) throw Error(await r.text());
          return p.projectId; }""", N)
        page.goto(trame + "/projets/" + pid)
        page.wait_for_selector(".dm-workspace-slide")
        page.wait_for_selector(".dm-workspace-thumb")
        return page

    yield start
    for c in contexts:
        c.close()
    assert not errors, errors


def etat(page):
    return page.evaluate("""() => { const l = document.querySelector('.dm-workspace-thumb').closest('ul, ol, div[class*=thumb]');
      let n = l; while (n && n.scrollHeight <= n.clientHeight + 1) n = n.parentElement;
      const act = document.querySelector('.dm-workspace-thumb--active');
      return {scroll: n ? n.scrollTop : -1, max: n ? n.scrollHeight - n.clientHeight : -1,
              active: act ? act.getAttribute('data-dm-slide-id') : null,
              frame: act ? act.querySelector('.dm-workspace-thumb__frame').innerHTML.length + ':' +
                     (act.querySelector('.dm-workspace-el') ? act.querySelector('.dm-workspace-el').getAttribute('style') : '') : ''}; }""")


def conteneur_defilant(page, valeur):
    page.evaluate("""v => { const l = document.querySelector('.dm-workspace-thumb').closest('ul, ol, div[class*=thumb]');
      let n = l; while (n && n.scrollHeight <= n.clientHeight + 1) n = n.parentElement; n.scrollTop = v; }""", valeur)


def choisir_slide(page, index):
    page.locator(".dm-workspace-thumb").nth(index).click()
    page.wait_for_function("i => document.querySelectorAll('.dm-workspace-thumb')[i].classList.contains('dm-workspace-thumb--active')", arg=index)


def modifier_et_verifier(page, ref):
    """Nudge, suppression, Undo, Redo : la position du volet et la slide active ne bougent jamais."""
    page.locator(".dm-workspace-slide .dm-workspace-el").first.click()
    for nom, geste in (("nudge", lambda: page.keyboard.press("ArrowRight")), ("suppression", lambda: page.keyboard.press("Delete")),
                       ("undo", lambda: page.keyboard.press("Control+z")), ("redo", lambda: page.keyboard.press("Control+y"))):
        geste()
        page.wait_for_timeout(250)
        e = etat(page)
        assert e["active"] == ref["active"], (nom, e, ref)
        assert abs(e["scroll"] - ref["scroll"]) <= 1, (nom, e, ref)
        if nom == "undo":
            page.locator(".dm-workspace-slide .dm-workspace-el").first.click()   # l'objet restauré est de nouveau sélectionnable


def test_defilement_conserve_slide_visible(ws):
    page = ws()
    choisir_slide(page, 14)
    page.wait_for_timeout(300)
    ref = etat(page)
    assert ref["max"] > 100 and ref["scroll"] > 50, ref        # précondition : le volet défile réellement et n'est pas au début
    modifier_et_verifier(page, ref)


def test_defilement_conserve_slide_active_hors_de_vue(ws):
    page = ws()
    choisir_slide(page, 3)
    page.wait_for_timeout(300)
    conteneur_defilant(page, 10 ** 6)                            # l'utilisateur descend dans le volet : la slide active n'est plus visible
    page.wait_for_timeout(200)
    ref = etat(page)
    assert ref["scroll"] > 100 and ref["active"] is not None, ref
    modifier_et_verifier(page, ref)


def test_miniature_s_actualise_sans_deplacer_le_volet(ws):
    page = ws()
    choisir_slide(page, 10)
    page.wait_for_timeout(300)
    avant = etat(page)
    page.locator(".dm-workspace-slide .dm-workspace-el").first.click()
    for _ in range(6):
        page.keyboard.press("Shift+ArrowRight")
    page.wait_for_timeout(300)
    apres = etat(page)
    assert apres["frame"] != avant["frame"], (avant, apres)    # la miniature de la slide modifiée est bien redessinée
    assert apres["active"] == avant["active"] and abs(apres["scroll"] - avant["scroll"]) <= 1, (avant, apres)


def focaliser_miniature_active_sans_defiler(page):
    page.evaluate("() => document.querySelector('.dm-workspace-thumb--active').focus({preventScroll: true})")


def test_defilement_conserve_focus_dans_le_volet_undo_redo(ws):
    """Cas réel : le focus clavier est dans le volet (miniature active) ; Annuler / Rétablir re-dessinent le volet.
    Avant le correctif, la refocalisation faisait revenir le volet sur la slide active."""
    page = ws()
    choisir_slide(page, 3)
    page.wait_for_timeout(300)
    page.locator(".dm-workspace-slide .dm-workspace-el").first.click()
    page.keyboard.press("ArrowRight")                            # une modification à annuler
    page.wait_for_timeout(250)
    conteneur_defilant(page, 10 ** 6)                            # le volet est descendu : la slide active (4) n'est plus visible
    focaliser_miniature_active_sans_defiler(page)
    page.wait_for_timeout(200)
    ref = etat(page)
    assert ref["scroll"] > 100 and ref["active"] is not None, ref
    assert page.evaluate("() => !!document.activeElement.closest('.dm-workspace-thumb')"), "précondition : le focus est dans le volet"
    for nom, touche in (("undo", "Control+z"), ("redo", "Control+y")):
        page.keyboard.press(touche)
        page.wait_for_timeout(300)
        e = etat(page)
        assert e["active"] == ref["active"], (nom, e, ref)
        assert abs(e["scroll"] - ref["scroll"]) <= 1, (nom, e, ref)
        focaliser_miniature_active_sans_defiler(page)
