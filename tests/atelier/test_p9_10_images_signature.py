"""P9-10 D4 — menu Coller : une image remplacée entre l'ouverture du menu et le clic est détectée sur son CONTENU.

Banc du collage spécial (serveur réel, Workspace). Le presse-papiers (Edge sans interface, partagé) est vidé au départ.
Images SVG synthétiques : A et B ont le même type et la même taille (vérifié par une vraie lecture), contenu différent ;
C a une autre taille. Un refus ne crée aucun objet et aucune entrée d'historique (bouton Annuler toujours désactivé).
"""
from playwright.sync_api import expect

from test_p7_collage_special import setup, trame  # noqa: F401
from test_p5_batch3_clipboard import app  # noqa: F401
from test_p9_10_coller_cellules import ARROW, toast, tuile, vider_presse_papiers

SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="40" height="20"><rect width="40" height="20" fill="#{}"/></svg>'
A, B, C = SVG.format("ff0000"), SVG.format("00ff00"), SVG.format("0000ff").replace('width="40" height="20">', 'width="40" height="20" opacity="1">')
REFUS = 'Le presse-papiers a changé depuis l’ouverture du menu Coller : rien n’a été collé.'
OBJETS = '.dm-workspace-slide [data-dm-element-id]'

ECRIRE = "s => navigator.clipboard.write([new ClipboardItem({'image/svg+xml': new Blob([s], {type: 'image/svg+xml'})})])"
LIRE = """async () => { const out = [];
  for (const it of await navigator.clipboard.read()) for (const t of it.types) { const b = await it.getType(t); out.push([t, b.size, await b.text()]); }
  return out; }"""


def ouvrir_menu(page):
    page.get_by_role('tab', name='Accueil', exact=True).click()
    page.locator(ARROW).click()
    expect(tuile(page, 'Coller')).to_be_enabled()


def test_p9_10_images_contenu_compare_au_clic(app):  # noqa: F811
    page, pid = setup(app)
    vider_presse_papiers(page)
    undo = page.locator('[data-ref="btnUndo"]')
    expect(undo).to_be_disabled()
    n0 = page.locator(OBJETS).count()
    # préconditions réelles : A et B même type, même taille, contenus différents ; C autre taille
    lus = {}
    for nom, svg in (("A", A), ("B", B), ("C", C)):
        page.evaluate(ECRIRE, svg)
        lus[nom] = page.evaluate(LIRE)
    assert [t for t, _, _ in lus["A"]] == ["image/svg+xml"] == [t for t, _, _ in lus["B"]], lus
    assert lus["A"][0][1] == lus["B"][0][1] and lus["A"][0][2] != lus["B"][0][2], lus
    assert lus["C"][0][1] != lus["A"][0][1], lus

    # 1. Deux images différentes, même type et même taille : refus, rien créé, aucun historique
    # 3. Image de taille différente : refus
    # 4. Image remplacée par du texte : refus
    remplacements = [(ECRIRE, B), (ECRIRE, C), ("t => navigator.clipboard.writeText(t)", "texte synthétique")]
    for script, valeur in remplacements:
        page.evaluate(ECRIRE, A)
        ouvrir_menu(page)
        page.evaluate(script, valeur)
        tuile(page, 'Coller').click()
        toast(page, REFUS)
        assert page.locator(OBJETS).count() == n0, valeur
        expect(undo).to_be_disabled()

    # 2. Deux images strictement identiques (réécrites entre l'ouverture et le clic) : collage autorisé, une entrée
    refus = page.locator('.dm-workspace-toast__msg', has_text=REFUS).count()
    page.evaluate(ECRIRE, A)
    ouvrir_menu(page)
    page.evaluate(ECRIRE, A)
    tuile(page, 'Coller').click()
    expect(page.locator(OBJETS)).to_have_count(n0 + 1)
    expect(undo).to_be_enabled()
    assert page.locator('.dm-workspace-toast__msg', has_text=REFUS).count() <= refus   # aucun nouveau refus
    page.keyboard.press('Control+z')
    expect(page.locator(OBJETS)).to_have_count(n0)
