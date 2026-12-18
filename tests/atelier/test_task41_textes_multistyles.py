"""TASK 41 (TM-021) — plusieurs styles coexistent dans une zone de texte, sans propagation ni perte.

Huit scénarios dans la vraie application Trame (Edge), projet créé par l'API : édition sur la slide, ruban, puis
contrôle exact des passages (runs) enregistrés sur le serveur, du rendu, de l'historique et du rechargement.
Segment C en « Aptos » : police absente de la liste du ruban, comme une police importée ; elle doit être conservée.
"""
import copy

import pytest

from aides_ruban import choisir_couleur
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, enregistrer, noeud
from test_task07_avance import CREER, _el, elements_de_test

A = {"fontFamily": "Arial", "fontSizePt": 12, "color": "#000000"}
B = {"fontFamily": "Calibri", "fontSizePt": 18, "color": "#C00000", "bold": True}
C = {"fontFamily": "Aptos", "fontSizePt": 14, "color": "#1F4E79", "italic": True}
MULTI = {"paragraphs": [{"runs": [{"text": "Alpha ", "style": dict(A)}, {"text": "Bravo ", "style": dict(B)},
                                  {"text": "Charlie", "style": dict(C)}], "level": 0, "list": None}],
         "text": "Alpha Bravo Charlie"}
LISTE = {"paragraphs": [
    {"runs": [{"text": "Premier ", "style": {"bold": True}}, {"text": "point", "style": {"color": "#C00000"}}], "level": 0, "list": {"type": "bullet"}},
    {"runs": [{"text": "Deuxième ", "style": {}}, {"text": "point", "style": {"italic": True}}], "level": 1, "list": {"type": "bullet"}},
    {"runs": [{"text": "Ligne A\nLigne B", "style": {"fontFamily": "Arial"}}], "level": 0, "list": None}],
    "text": "Premier point\nDeuxième point\nLigne A\nLigne B"}
ZONE = {"fontFamily": "Calibri", "fontSizePt": 16, "bold": False, "italic": False, "underline": False,
        "color": "#101828", "align": "left", "verticalAlign": "top", "background": None}
RUBAN = ".dm-workspace-ribbon"


def elements():
    els = [e for e in elements_de_test() if e["elementId"] in ("el-tab", "el-pie")]
    els.append(_el("el-multi", "text", (0.05, 0.5, 0.6, 0.15), copy.deepcopy(MULTI), dict(ZONE), []))
    els.append(_el("el-liste", "text", (0.05, 0.68, 0.6, 0.28), copy.deepcopy(LISTE), dict(ZONE), []))
    return els


@pytest.fixture
def atelier(navigateur, trame):  # noqa: F811
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER, elements())
    page.goto(f"{trame}/projets/{pid}")
    page.wait_for_selector("[data-dm-element-id='el-multi']")
    yield page, pid
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def contenu(page, pid, eid):
    p = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)
    return next(e for d in p["slides"] for e in d["elements"] if e["elementId"] == eid)["content"]


def runs(page, pid, eid, para=0):
    return [(r["text"], r["style"]) for r in contenu(page, pid, eid)["paragraphs"][para]["runs"]]


def editer(page, eid):
    noeud(page, eid).dblclick()
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] [contenteditable=true]")


def selectionner(page, debut, longueur):
    """Depuis le début de la zone : `debut` caractères, puis `longueur` caractères sélectionnés au clavier."""
    page.keyboard.press("Control+Home")
    for _ in range(debut):
        page.keyboard.press("ArrowRight")
    for _ in range(longueur):
        page.keyboard.press("Shift+ArrowRight")


def bouton(page, nom):
    return page.locator(RUBAN).get_by_role("button", name=nom, exact=True)


def liste(page, nom):
    return page.locator(f"{RUBAN} select[aria-label='{nom}']")


def accueil(page):
    page.locator(RUBAN).get_by_role("tab", name="Accueil", exact=True).click()


def rendu(page, eid):
    """Passages dessinés : texte, police, taille (px), couleur, graisse, italique, soulignement."""
    return noeud(page, eid).locator(".dm-workspace-tr").evaluate_all("""ns => ns.map(n => { const s = getComputedStyle(n);
      return [n.textContent, s.fontFamily.split(',')[0].replace(/["']/g, '').trim(), s.color, Number(s.fontWeight) >= 700,
              s.fontStyle === 'italic', s.textDecorationLine.includes('underline')]; })""")


# 1. Trois segments indépendants : seul le segment central change ------------------------------------------------
def test_trois_segments_seul_le_central_change(atelier):
    page, pid = atelier
    editer(page, "el-multi")
    selectionner(page, 6, 5)                                                   # « Bravo »
    accueil(page)
    liste(page, "Taille (pt)").select_option("24")
    page.keyboard.press("Escape")
    enregistrer(page)
    assert runs(page, pid, "el-multi") == [("Alpha ", A), ("Bravo", dict(B, fontSizePt=24)), (" ", B), ("Charlie", C)]
    assert contenu(page, pid, "el-multi")["text"] == "Alpha Bravo Charlie"


# 2. Police sur une sélection partielle, dans un segment à police importée ----------------------------------------
def test_police_sur_selection_partielle(atelier):
    page, pid = atelier
    editer(page, "el-multi")
    selectionner(page, 13, 3)                                                  # « har » de Charlie (Aptos)
    accueil(page)
    assert liste(page, "Police").input_value() == "Aptos"                      # police importée affichée, conservée
    liste(page, "Police").select_option("Georgia")
    page.keyboard.press("Escape")
    enregistrer(page)
    assert runs(page, pid, "el-multi") == [("Alpha ", A), ("Bravo ", B), ("C", C), ("har", dict(C, fontFamily="Georgia")), ("lie", C)]
    polices = [r[1] for r in rendu(page, "el-multi")]
    assert polices == ["Arial", "Calibri", "Aptos", "Georgia", "Aptos"]


# 3. Taille et couleur sur une partie du premier segment --------------------------------------------------------
def test_taille_et_couleur_partielles(atelier):
    page, pid = atelier
    editer(page, "el-multi")
    selectionner(page, 1, 3)                                                   # « lph »
    accueil(page)
    liste(page, "Taille (pt)").select_option("20")
    choisir_couleur(page, "Couleur du texte", "#2A78D6")
    page.keyboard.press("Escape")
    enregistrer(page)
    lph = dict(A, fontSizePt=20, color="#2A78D6")
    assert runs(page, pid, "el-multi") == [("A", A), ("lph", lph), ("a ", A), ("Bravo ", B), ("Charlie", C)]
    assert "".join(t for t, _ in runs(page, pid, "el-multi")) == "Alpha Bravo Charlie"


# 4. Gras, italique, souligné sur une sélection à cheval sur deux segments ---------------------------------------
def test_gras_italique_souligne_a_cheval(atelier):
    page, pid = atelier
    editer(page, "el-multi")
    selectionner(page, 9, 5)                                                   # « vo Ch » : fin de B, début de C
    accueil(page)
    bouton(page, "Souligné").click()
    bouton(page, "Italique").click()                                           # mixte (B non, C oui) : tout en italique
    page.keyboard.press("Escape")
    enregistrer(page)
    assert runs(page, pid, "el-multi") == [
        ("Alpha ", A), ("Bra", B), ("vo ", dict(B, underline=True, italic=True)),
        ("Ch", dict(C, underline=True)), ("arlie", C)]
    editer(page, "el-multi")
    selectionner(page, 9, 5)
    bouton(page, "Gras").click()                                               # mixte (B gras, C non) : tout en gras
    page.keyboard.press("Escape")
    enregistrer(page)
    r = runs(page, pid, "el-multi")
    assert r[2] == ("vo ", dict(B, underline=True, italic=True)) and r[3] == ("Ch", dict(C, underline=True, bold=True))
    assert r[0] == ("Alpha ", A) and r[-1] == ("arlie", C) and r[1] == ("Bra", B)


# 5. Retour en édition, curseur et focus --------------------------------------------------------------------------
def test_retour_en_edition_curseur_focus_et_saisie(atelier):
    page, pid = atelier
    editer(page, "el-multi")
    selectionner(page, 6, 5)
    accueil(page)
    bouton(page, "Gras").click()                                               # B : gras retiré (déjà gras)
    assert page.evaluate("() => !!document.activeElement.closest('[contenteditable=true]')")   # focus resté dans la zone
    assert page.evaluate("() => String(getSelection())") == "Bravo"            # sélection intacte
    page.keyboard.press("Escape")
    noeud(page, "el-pie").click()                                              # autre objet
    editer(page, "el-multi")                                                   # retour
    page.keyboard.press("Control+End")
    page.keyboard.type(" Delta")                                               # saisie en fin : style du dernier passage
    page.keyboard.press("Control+Home")
    page.keyboard.type("> ")                                                   # saisie au début : style du premier passage
    page.keyboard.press("Escape")
    enregistrer(page)
    sans_gras = {k: v for k, v in B.items() if k != "bold"}                    # égal au style de la zone : clé omise (T05.4)
    assert runs(page, pid, "el-multi") == [("> Alpha ", A), ("Bravo", sans_gras), (" ", B), ("Charlie Delta", C)]
    assert [d[3] for d in rendu(page, "el-multi")] == [False, False, True, False]


# 6. Liste à puces multistyle : puces, niveaux, sauts de ligne intacts -------------------------------------------
def test_liste_a_puces_multistyle(atelier):
    page, pid = atelier
    avant = contenu(page, pid, "el-liste")
    editer(page, "el-liste")
    selectionner(page, 14, 4)                                                  # « Deux » (paragraphe 2)
    accueil(page)
    bouton(page, "Souligné").click()
    page.keyboard.press("End")
    page.keyboard.press("Enter")                                               # nouvelle puce au même niveau
    page.keyboard.type("Troisième")
    page.keyboard.press("Escape")
    enregistrer(page)
    apres = contenu(page, pid, "el-liste")
    ps = apres["paragraphs"]
    assert [(p.get("list"), p.get("level")) for p in ps] == [({"type": "bullet"}, 0), ({"type": "bullet"}, 1), ({"type": "bullet"}, 1), (None, 0)]
    assert ps[0] == avant["paragraphs"][0]                                     # premier point strictement identique
    assert [(r["text"], r["style"]) for r in ps[1]["runs"]] == [("Deux", {"underline": True}), ("ième ", {}), ("point", {"italic": True})]
    assert ps[3]["runs"] == avant["paragraphs"][2]["runs"]                     # saut de ligne interne conservé
    assert apres["text"] == "Premier point\nDeuxième point\nTroisième\nLigne A\nLigne B"
    assert noeud(page, "el-liste").locator("[data-dm-marker]").count() == 3   # trois puces dessinées


# 7. Annuler / rétablir ---------------------------------------------------------------------------------------------
def test_annuler_retablir_styles_et_texte(atelier):
    page, pid = atelier
    editer(page, "el-multi")
    selectionner(page, 0, 5)                                                   # « Alpha »
    accueil(page)
    bouton(page, "Gras").click()
    page.keyboard.press("Escape")
    editer(page, "el-multi")
    selectionner(page, 13, 3)
    accueil(page)
    liste(page, "Police").select_option("Verdana")
    page.keyboard.press("Escape")
    enregistrer(page)
    fin = contenu(page, pid, "el-multi")
    annuler(page)                                                              # police annulée
    enregistrer(page)
    assert runs(page, pid, "el-multi") == [("Alpha", dict(A, bold=True)), (" ", A), ("Bravo ", B), ("Charlie", C)]
    annuler(page)                                                              # gras annulé : état d'origine exact
    enregistrer(page)
    assert contenu(page, pid, "el-multi") == MULTI
    annuler(page, "Control+y")
    annuler(page, "Control+y")
    enregistrer(page)
    assert contenu(page, pid, "el-multi") == fin


# 8. Sauvegarde, rechargement, runs JSON exacts et rendu ---------------------------------------------------------
def test_sauvegarde_rechargement_runs_exacts_et_rendu(atelier):
    page, pid = atelier
    editer(page, "el-multi")
    selectionner(page, 6, 5)
    accueil(page)
    choisir_couleur(page, "Couleur du texte", "#028282")
    page.keyboard.press("Escape")
    enregistrer(page)
    attendu = contenu(page, pid, "el-multi")
    assert [r["text"] for r in attendu["paragraphs"][0]["runs"]] == ["Alpha ", "Bravo", " ", "Charlie"]
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-multi']")
    enregistrer_avant = contenu(page, pid, "el-multi")
    assert enregistrer_avant == attendu                                        # rechargé à l'identique
    dessin = rendu(page, "el-multi")
    assert [d[0] for d in dessin] == ["Alpha ", "Bravo", " ", "Charlie"]
    assert dessin[1][2] == "rgb(2, 130, 130)" and dessin[2][2] == "rgb(192, 0, 0)"   # Bravo recoloré, espace non
    assert [d[3] for d in dessin] == [False, True, True, False] and [d[4] for d in dessin] == [False, False, False, True]
    assert [d[1] for d in dessin] == ["Arial", "Calibri", "Calibri", "Aptos"]
