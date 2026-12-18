"""TASK 44 — aucune diapositive masquée ne disparaît à l'import d'un PPTX (contrat v1.4 : slide.hidden).

Vraie application (Edge), vrai import par l'API (rendu LibreOffice remplacé par le faux rendu des tests serveur :
une image par diapositive visible). PPTX de réception : « Un » visible, « Deux » masquée, « Trois » visible.
"""
import io

from pptx import Presentation
from pptx.util import Emu, Pt

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import enregistrer
from test_slides_masquees_import import importer  # noqa: F401 — import réel d'un .pptx, faux rendu

LIRE = "id => fetch('api/projets/' + id).then(r => r.json())"


def pptx_trois_slides():
    pres = Presentation()
    pres.slide_width, pres.slide_height = Emu(12192000), Emu(6858000)
    for texte in ("Un", "Deux", "Trois"):
        d = pres.slides.add_slide(pres.slide_layouts[6])
        zone = d.shapes.add_textbox(Emu(914400), Emu(914400), Emu(4572000), Emu(914400))
        zone.text_frame.text = texte
        zone.text_frame.paragraphs[0].runs[0].font.size = Pt(24)
        if texte == "Deux":
            d._element.set("show", "0")
    tampon = io.BytesIO()
    pres.save(tampon)
    return tampon.getvalue()


def textes(projet):
    return [" ".join(e["content"]["text"] for e in s["elements"] if e["kind"] == "text") for s in projet["slides"]]


def test_slide_masquee_conservee_ordre_edition_et_rechargement(importer):
    page, importe, _, base = importer
    m = importe(pptx_trois_slides(), "Masquée au milieu.pptx")
    assert [d["masquee"] for d in m["diapositives"]] == [False, True, False] and m["masquees_conservees"] is True
    p = page.evaluate(LIRE, m["projet_id"])
    assert textes(p) == ["Un", "Deux", "Trois"]                                # 3 slides, ordre du fichier
    assert [s.get("hidden") is True for s in p["slides"]] == [False, True, False]
    ids = [s["slideId"] for s in p["slides"]]
    assert len(set(ids)) == 3 and all(ids)
    assert page.evaluate("p => DeckMaker.utils.validateProject(p)", p) == {"ok": True, "errors": []}
    # miniatures et navigation : la slide masquée est là, signalée, et s'ouvre
    minis = page.locator(".dm-workspace-thumbs__list .dm-workspace-thumb")
    assert minis.count() == 3 and page.locator(".dm-workspace-thumbs__count").inner_text() == "(3 · 1 masquée)"
    assert ["dm-workspace-thumb--hidden" in (minis.nth(i).get_attribute("class") or "") for i in range(3)] == [False, True, False]
    minis.nth(1).click()
    assert "(masquée)" in page.locator(".dm-workspace-statusbar__item").first.inner_text()
    # édition de la slide masquée : son texte est modifié, enregistré, rechargé ; elle reste masquée et à sa place
    zone = page.locator(".dm-workspace-slide [data-dm-element-id]").filter(has_text="Deux").first
    zone.dblclick()
    page.wait_for_selector(".dm-workspace-slide [contenteditable=true]")
    page.keyboard.press("Control+End")
    page.keyboard.type(" modifiée")
    page.keyboard.press("Escape")
    enregistrer(page)
    page.reload()
    page.wait_for_selector(".dm-workspace-thumb")
    apres = page.evaluate(LIRE, m["projet_id"])
    assert textes(apres) == ["Un", "Deux modifiée", "Trois"]
    assert [s["slideId"] for s in apres["slides"]] == ids and [s.get("hidden") is True for s in apres["slides"]] == [False, True, False]
    assert apres["slides"][0] == p["slides"][0] and apres["slides"][2] == p["slides"][2]   # slides visibles intactes
    assert page.locator(".dm-workspace-thumbs__list .dm-workspace-thumb").count() == 3
    assert "dm-workspace-thumb--hidden" in page.locator(".dm-workspace-thumbs__list .dm-workspace-thumb").nth(1).get_attribute("class")
