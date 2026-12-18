"""TASK 31 (P09b, T05.22) — texte saisi directement dans une forme : édition, multistyle, transformations.

Même banc que T05.22 (test_formes_rotation_styles.atelier : serveur Trame de test, données temporaires, faux
DataLoader). Le texte vit dans la forme elle-même (content.paragraphs), sans zone de texte superposée.
"""
from aides_ruban import choisir_couleur
from test_formes_rotation_styles import atelier, choisir, els, enregistrer  # noqa: F401
from test_formes_styles_avances import format_forme, intacts
from test_formes_t05_22 import RUBAN, centre, glisser, inserer, nouveaux, saisir
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, noeud

TITRE = {"fontFamily": "Georgia", "fontSizePt": 24, "color": "#B42318", "italic": True}


def runs(e, i):
    return [(r["text"], r["style"]) for r in e["content"]["paragraphs"][i]["runs"]]


def selectionner(page, debut, longueur):
    page.keyboard.press("Control+Home")
    for _ in range(debut):
        page.keyboard.press("ArrowRight")
    for _ in range(longueur):
        page.keyboard.press("Shift+ArrowRight")


def dessin(page, eid):
    """Passages dessinés DANS la forme : texte, police, couleur, italique."""
    return noeud(page, eid).locator(".dm-workspace-shape__text .dm-workspace-tr").evaluate_all(
        "ns => ns.map(n => { const s = getComputedStyle(n); return [n.textContent, s.fontFamily.split(',')[0].replace(/[\"']/g, '').trim(), s.color, s.fontStyle]; })")


# 1. Rectangle neuf : F2, saisie multiligne, styles sur une partie, reprise de l'édition ; aucun objet superposé ------
def test_texte_direct_dans_un_rectangle_multistyle_sans_objet_superpose(atelier):
    page, pid = atelier
    avant = els(page, pid)
    inserer(page, "Rectangle")
    enregistrer(page)
    fid = nouveaux(page, pid, avant)[0]
    choisir(page, fid)
    page.keyboard.press("F2")                                                  # F2 : édition directe dans la forme
    page.wait_for_selector(f"[data-dm-element-id='{fid}'] .dm-workspace-text__inner[contenteditable]")
    page.keyboard.type("Titre forme")
    page.keyboard.press("Enter")
    page.keyboard.type("Deuxième ligne")
    selectionner(page, 0, 5)                                                   # « Titre » seulement
    page.get_by_role("tab", name="Accueil", exact=True).click()
    page.locator(f"{RUBAN} select[aria-label='Police']").select_option("Georgia")
    page.locator(f"{RUBAN} select[aria-label='Taille (pt)']").select_option("24")
    choisir_couleur(page, "Couleur du texte", "#B42318")
    page.keyboard.press("Control+i")
    page.keyboard.press("Escape")
    noeud(page, fid).dblclick()                                                # reprise : modification partielle
    page.keyboard.press("Control+End")
    page.keyboard.type(" ajoutée")
    page.keyboard.press("Escape")
    enregistrer(page)
    apres = els(page, pid)
    assert nouveaux(page, pid, avant) == [fid]                                 # un seul objet : la forme, aucune zone superposée
    e = apres[fid]
    assert (e["kind"], e["content"]["shapeType"]) == ("shape", "rect")
    assert e["content"]["text"] == "Titre forme\nDeuxième ligne ajoutée"
    assert runs(e, 0) == [("Titre", TITRE), (" forme", {})] and runs(e, 1) == [("Deuxième ligne ajoutée", {})]
    d = dessin(page, fid)
    assert d[0] == ["Titre", "Georgia", "rgb(180, 35, 24)", "italic"] and d[1][0] == " forme" and d[1][1] != "Georgia"
    intacts(avant, apres)


# 2. Redimensionner, tourner, déplacer, dupliquer ; annuler / rétablir ; enregistrer / recharger ------------------
def test_texte_multistyle_d_une_forme_conserve_aux_transformations(atelier):
    page, pid = atelier
    avant = els(page, pid)
    choisir(page, "sh-rect")
    saisir(page, "sh-rect", "Gras ici", "Bleu là")
    page.keyboard.press("Control+Home")
    page.keyboard.press("Shift+End")
    page.keyboard.press("Control+b")                                           # ligne 1 en gras
    page.keyboard.press("Control+End")
    page.keyboard.press("Shift+Home")
    page.get_by_role("tab", name="Accueil", exact=True).click()
    choisir_couleur(page, "Couleur du texte", "#2A78D6")                       # ligne 2 en bleu
    page.keyboard.press("Escape")
    enregistrer(page)
    texte = els(page, pid)["sh-rect"]["content"]
    assert runs(els(page, pid)["sh-rect"], 0) == [("Gras ici", {"bold": True})]
    assert runs(els(page, pid)["sh-rect"], 1) == [("Bleu là", {"color": "#2A78D6"})]
    choisir(page, "sh-rect")                                                   # redimensionner, tourner, déplacer
    h = noeud(page, "sh-rect").locator(".dm-workspace-handle[data-dir='e']").bounding_box()
    glisser(page, (h["x"] + 4, h["y"] + 4), (h["x"] + 60, h["y"] + 4))
    choisir(page, "sh-rect")
    format_forme(page)
    champ = page.locator(f"{RUBAN} input[aria-label='Rotation (°)']")
    champ.fill("30")
    champ.press("Enter")
    x, y = centre(page, "sh-rect")
    glisser(page, (x, y), (x + 40, y + 30))
    enregistrer(page)
    e = els(page, pid)["sh-rect"]
    assert e["content"] == texte and e["layout"]["rotation"] == 30
    assert e["layout"]["width"] > avant["sh-rect"]["layout"]["width"] and e["layout"]["x"] != avant["sh-rect"]["layout"]["x"]
    choisir(page, "sh-rect")
    page.keyboard.press("Control+d")                                           # duplication : texte et styles, nouvel identifiant
    enregistrer(page)
    copie = [k for k in nouveaux(page, pid, avant)][0]
    c = els(page, pid)[copie]
    assert copie != "sh-rect" and c["content"] == texte and c["style"] == e["style"] and c["layout"]["rotation"] == 30
    annuler(page)                                                              # un pas : la copie disparaît
    enregistrer(page)
    assert copie not in els(page, pid) and els(page, pid)["sh-rect"]["content"] == texte
    annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{copie}']")
    e2 = els(page, pid)
    for k in ("sh-rect", copie):
        assert e2[k]["content"] == texte
        d = dessin(page, k)
        assert [x[0] for x in d] == ["Gras ici", "Bleu là"] and d[1][2] == "rgb(42, 120, 214)"
        assert noeud(page, k).locator(".dm-workspace-shape__text .dm-workspace-tr").first.evaluate("n => getComputedStyle(n).fontWeight") == "700"
    intacts(avant, {k: v for k, v in e2.items() if k != copie}, "sh-rect")
