"""Étape 5 — TASK 01 (textes multistyles) et T05.5 (puces et listes numérotées), dans le Workspace monté.

Clavier et ruban réels (Edge sans fenêtre), fixtures synthétiques du contrat. Chaque test vérifie le MODÈLE
(content.paragraphs, contrat v1.2 § 4 et § 5), sa validité (validateProject) et, quand c'est utile, le rendu.
"""
from __future__ import annotations

import json

import pytest

from conftest import fixture

LF = chr(10)
SIMPLE = "el-p2-simple"        # « Titre simple\ndeuxième ligne », zone en gras 24 pt (poc2_complet.json)


def projet(page):
    return page.evaluate("() => window.__ws.getProject()")


def element(page, eid):
    return next(e for s in projet(page)["slides"] for e in s["elements"] if e["elementId"] == eid)


def paras(page, eid):
    return element(page, eid)["content"]["paragraphs"]


def runs(page, eid, i=0):
    return [(r["text"], r["style"]) for r in paras(page, eid)[i]["runs"]]


def valide(page):
    v = page.evaluate("() => DeckMaker.utils.validateProject(window.__ws.getProject())")
    assert v == {"ok": True, "errors": []}, v
    return True


def editer(page, eid):
    page.evaluate("id => window.__ws.selectElement(id)", eid)
    page.keyboard.press("F2")
    page.wait_for_selector(f"[data-dm-element-id={eid}] [contenteditable=true]")


def aller_debut(page):
    page.keyboard.press("Control+Home")


def selectionner(page, debut, longueur):
    """Depuis le début du texte : `debut` caractères, puis `longueur` sélectionnés."""
    aller_debut(page)
    for _ in range(debut):
        page.keyboard.press("ArrowRight")
    for _ in range(longueur):
        page.keyboard.press("Shift+ArrowRight")


def bouton(page, nom):
    page.click(f".dm-workspace-ribbon button[aria-label='{nom}']")


def couleur(page, libelle, hexa):
    """Palette intégrée du ruban (retour du 20/10) : flèche › Autres couleurs… › code HEX › Entrée."""
    page.click(f".dm-workspace-ribbon button[aria-label='{libelle} : choisir une couleur']")
    page.click(".dm-palette .dm-palette__more")
    page.fill(".dm-palette .dm-palette__hex", hexa)
    page.press(".dm-palette .dm-palette__hex", "Enter")


def en_edition(page, eid):
    return page.evaluate("id => !!document.querySelector(`[data-dm-element-id=${id}] [contenteditable=true]`)", eid)


def projet_texte(*lignes, zone=None):
    """Projet poc-2 complet avec une zone de texte simple supplémentaire « el-t » (slide 1)."""
    p = fixture("poc2_complet.json")
    st = {"fontFamily": "Calibri", "fontSizePt": 18, "bold": False, "italic": False, "underline": False,
          "color": "#101828", "align": "left", "verticalAlign": "top", "background": None}
    st.update(zone or {})
    p["slides"][0]["elements"].append({
        "elementId": "el-t", "kind": "text", "name": "Liste", "description": None,
        "layout": {"x": 0.05, "y": 0.82, "width": 0.5, "height": 0.15, "rotation": 0}, "locked": False,
        "detection": {"detected": True, "origin": "user-inserted"}, "bindings": [],
        "content": {"text": LF.join(lignes), "paragraphs": [{"runs": [{"text": t, "style": {}}], "level": 0, "list": None} for t in lignes]},
        "style": st})
    return p


# --- TASK 01 : plusieurs styles dans une même zone ---------------------------------------------------------------

def test_gras_seulement_sur_la_selection_et_styles_conserves(workspace):
    page = workspace(fixture("poc2_complet.json"))
    editer(page, SIMPLE)
    selectionner(page, 6, 6)                       # « simple » (zone en gras : Ctrl+B le retire)
    page.keyboard.press("Control+b")
    selectionner(page, 0, 5)                       # « Titre »
    page.keyboard.press("Control+i")
    page.keyboard.press("Control+End")             # saisie ailleurs : les styles posés restent
    page.keyboard.type(" fin")
    page.keyboard.press("Escape")
    assert runs(page, SIMPLE, 0) == [("Titre", {"italic": True}), (" ", {}), ("simple", {"bold": False})]
    assert runs(page, SIMPLE, 1) == [("deuxième ligne fin", {})]
    assert element(page, SIMPLE)["content"]["text"] == "Titre simple" + LF + "deuxième ligne fin"
    valide(page)
    # rendu : la zone devient enrichie, chaque passage porte son style
    styles = page.eval_on_selector_all(f"[data-dm-element-id={SIMPLE}] .dm-workspace-tr",
                                       "ns => ns.map(n => [n.textContent, getComputedStyle(n).fontWeight, getComputedStyle(n).fontStyle])")
    assert ["Titre", "700", "italic"] in styles and ["simple", "400", "normal"] in styles


def test_toutes_les_proprietes_de_passage_par_le_ruban(workspace):
    page = workspace(fixture("poc2_complet.json"))
    editer(page, SIMPLE)
    selectionner(page, 0, 5)                       # « Titre »
    bouton(page, "Souligné")
    bouton(page, "Barré")
    page.select_option("select[aria-label=Police]", "Georgia")
    page.select_option("select[aria-label='Taille (pt)']", "32")
    couleur(page, "Couleur du texte", "#b42318")
    couleur(page, "Surlignage", "#fff4cc")
    assert en_edition(page, SIMPLE)                # le ruban n'a pas fermé l'édition
    selectionner(page, 6, 1)                       # « s »
    bouton(page, "Exposant")
    selectionner(page, 7, 1)                       # « i »
    bouton(page, "Indice")
    page.keyboard.press("Escape")
    r = runs(page, SIMPLE, 0)
    assert r[0] == ("Titre", {"color": "#B42318", "fontFamily": "Georgia", "fontSizePt": 32, "highlightColor": "#FFF4CC",
                              "strike": True, "underline": True})
    assert ("s", {"baseline": "super"}) in r and ("i", {"baseline": "sub"}) in r
    valide(page)


def test_curseur_seul_mot_entier_ou_style_pour_la_suite(workspace):
    page = workspace(projet_texte("alpha beta"))
    editer(page, "el-t")
    selectionner(page, 8, 0)                       # curseur dans « beta » : Ctrl+I met le mot entier en italique (PowerPoint)
    page.keyboard.press("Control+i")
    page.keyboard.press("End")
    page.keyboard.press("Control+b")               # curseur en fin de texte : le gras vaut pour la suite de la saisie
    page.keyboard.type(" gamma")
    page.keyboard.press("Escape")
    assert runs(page, "el-t") == [("alpha ", {}), ("beta", {"italic": True}), (" gamma", {"bold": True, "italic": True})]
    valide(page)


def test_paragraphes_saut_de_ligne_et_fusion(workspace):
    page = workspace(projet_texte("un deux"))
    editer(page, "el-t")
    selectionner(page, 3, 4)
    page.keyboard.press("Control+b")               # « deux » en gras
    selectionner(page, 3, 0)
    page.keyboard.press("Enter")                   # nouveau paragraphe : « deux » garde son gras
    page.keyboard.press("End")
    page.keyboard.press("Shift+Enter")             # saut de ligne DANS le paragraphe
    page.keyboard.type("trois")
    page.keyboard.press("Escape")
    p = paras(page, "el-t")
    assert [[(r["text"], r["style"]) for r in q["runs"]] for q in p] == [[("un ", {})], [("deux" + LF + "trois", {"bold": True})]]
    assert element(page, "el-t")["content"]["text"] == "un " + LF + "deux" + LF + "trois"
    editer(page, "el-t")
    aller_debut(page)
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Home")
    page.keyboard.press("Backspace")               # fusion des deux paragraphes, styles conservés
    page.keyboard.press("Escape")
    assert runs(page, "el-t") == [("un ", {}), ("deux" + LF + "trois", {"bold": True})]
    assert len(paras(page, "el-t")) == 1
    valide(page)


def test_annuler_retablir_pendant_puis_apres_l_edition(workspace):
    page = workspace(projet_texte("alpha"))
    avant = paras(page, "el-t")
    editer(page, "el-t")
    selectionner(page, 0, 5)
    page.keyboard.press("Control+b")
    page.keyboard.press("End")
    page.keyboard.type(" beta")
    page.keyboard.press("Control+z")               # annule la frappe (regroupée)
    assert page.evaluate("() => document.querySelector('[data-dm-element-id=el-t] [contenteditable]').textContent") == "alpha"
    page.keyboard.press("Control+z")               # annule le gras
    page.keyboard.press("Control+y")               # rétablit le gras
    page.keyboard.press("Escape")
    assert runs(page, "el-t") == [("alpha", {"bold": True})]
    assert page.evaluate("() => window.__ws.isDirty()") is True
    page.keyboard.press("Control+z")               # hors édition : toute la session s'annule en une fois
    assert paras(page, "el-t") == avant
    assert page.evaluate("() => window.__ws.isDirty()") is False
    page.keyboard.press("Control+y")
    assert runs(page, "el-t") == [("alpha", {"bold": True})]
    valide(page)


def test_session_sans_changement_ne_cree_pas_d_historique(workspace):
    page = workspace(fixture("poc2_complet.json"))
    editer(page, "el-p2-riche")
    page.keyboard.press("ArrowRight")
    page.keyboard.press("Escape")
    assert page.evaluate("() => window.__ws.isDirty()") is False
    assert page.evaluate("() => document.querySelector('[data-ref=btnUndo]').disabled") is True


# --- T05.5 : puces et listes numérotées ------------------------------------------------------------------------------

def marqueurs(page, eid):
    return page.eval_on_selector_all(f".dm-workspace-slide [data-dm-element-id={eid}] .dm-workspace-tp",
                                     "ns => ns.map(n => n.getAttribute('data-dm-marker'))")


def test_puces_numeros_niveaux_et_rendu(workspace):
    page = workspace(projet_texte("Europe", "France", "Allemagne", "Asie", "Japon"))
    editer(page, "el-t")
    page.keyboard.press("Control+a")
    bouton(page, "Numérotation")                   # 1. 2. 3. 4. 5.
    selectionner(page, 7, 0)                       # ligne « France »
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Home")
    page.keyboard.press("Shift+ArrowUp")           # France + Allemagne (début de paragraphe : Tab = niveau)
    page.keyboard.press("Tab")
    page.keyboard.press("Control+End")
    page.keyboard.press("Home")
    page.keyboard.press("Tab")                     # Japon au niveau 1
    page.keyboard.press("Escape")
    p = paras(page, "el-t")
    assert [(q["level"], q["list"]) for q in p] == [(0, {"type": "number"}), (1, {"type": "number"}), (1, {"type": "number"}),
                                                    (0, {"type": "number"}), (1, {"type": "number"})]
    assert marqueurs(page, "el-t") == ["1.", "1.", "2.", "2.", "1."]   # numérotation par niveau, reprise après le niveau 0
    valide(page)
    # puces sur les sous-niveaux, format a) sur la première liste
    editer(page, "el-t")
    selectionner(page, 7, 0)
    page.keyboard.press("Shift+ArrowDown")
    bouton(page, "Puces")
    page.keyboard.press("Escape")
    # puce par défaut du niveau 1 ; « Asie » CONTINUE la liste de niveau 0 (contrat § 5.4 : rien de niveau inférieur entre-temps)
    assert marqueurs(page, "el-t") == ["1.", "–", "–", "2.", "1."]
    assert [q["list"]["type"] for q in paras(page, "el-t")] == ["number", "bullet", "bullet", "number", "number"]
    valide(page)


def test_menus_de_liste_et_debut_de_numerotation(workspace):
    page = workspace(projet_texte("un", "deux", "trois"))
    editer(page, "el-t")
    page.keyboard.press("Control+a")
    bouton(page, "Format de numérotation")
    page.get_by_role("menuitem", name="A. B. C.", exact=True).click()   # has-text ignore la casse (a. b. c.)
    assert en_edition(page, "el-t")
    bouton(page, "Format de numérotation")
    page.click(".dm-workspace-menu button:has-text('Commencer la numérotation')")
    page.fill(".dm-workspace-dialog input", "3")
    page.click(".dm-workspace-dialog button:has-text('Appliquer')")
    page.keyboard.press("Escape")
    assert marqueurs(page, "el-t") == ["C.", "D.", "E."]
    assert paras(page, "el-t")[0]["list"] == {"type": "number", "format": "alphaUcPeriod", "start": 3}
    editer(page, "el-t")
    page.keyboard.press("Control+a")
    bouton(page, "Style de puce")
    page.get_by_role("menuitem", name="Puce « ✓ »", exact=True).click()
    page.keyboard.press("Escape")
    assert marqueurs(page, "el-t") == ["✓", "✓", "✓"]
    assert paras(page, "el-t")[1]["list"] == {"type": "bullet", "char": "✓"}
    valide(page)


def test_entree_continue_la_liste_et_la_termine_sur_une_puce_vide(workspace):
    page = workspace(projet_texte("premier"))
    editer(page, "el-t")
    bouton(page, "Puces")
    page.keyboard.press("End")
    page.keyboard.press("Enter")
    page.keyboard.type("second")
    page.keyboard.press("Enter")
    page.keyboard.press("Enter")                   # Entrée sur une puce vide : fin de la liste
    page.keyboard.type("hors liste")
    page.keyboard.press("Escape")
    p = paras(page, "el-t")
    assert [(q["runs"][0]["text"], q["list"]) for q in p] == [("premier", {"type": "bullet"}), ("second", {"type": "bullet"}),
                                                              ("hors liste", None)]
    editer(page, "el-t")
    aller_debut(page)
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Home")
    page.keyboard.press("Backspace")               # retour arrière en début de puce : la puce part, le texte reste
    page.keyboard.press("Escape")
    assert [(q["runs"][0]["text"], q["list"]) for q in paras(page, "el-t")] == [("premier", {"type": "bullet"}), ("second", None),
                                                                                 ("hors liste", None)]
    valide(page)


def test_styles_des_passages_conserves_par_les_listes(workspace):
    page = workspace(projet_texte("alpha beta"))
    editer(page, "el-t")
    selectionner(page, 6, 4)
    page.keyboard.press("Control+b")
    bouton(page, "Numérotation")
    bouton(page, "Augmenter le niveau")
    page.keyboard.press("Escape")
    p = paras(page, "el-t")[0]
    assert p["list"] == {"type": "number"} and p["level"] == 1
    assert [(r["text"], r["style"]) for r in p["runs"]] == [("alpha ", {}), ("beta", {"bold": True})]
    valide(page)


# --- Toute la zone (sélectionnée, hors édition) -------------------------------------------------------------------

def test_style_et_liste_sur_toute_la_zone(workspace):
    page = workspace(fixture("poc2_complet.json"))
    page.evaluate("id => window.__ws.selectElement(id)", "el-p2-riche")
    page.evaluate("id => document.querySelector(`.dm-workspace-slide [data-dm-element-id=${id}]`).focus()", "el-p2-riche")
    page.keyboard.press("Control+b")               # tout n'est pas en gras : tout le devient, passages compris
    el = element(page, "el-p2-riche")
    assert el["style"]["bold"] is True
    assert all("bold" not in r["style"] for q in el["content"]["paragraphs"] for r in q["runs"])
    bouton(page, "Aligner à droite")
    el = element(page, "el-p2-riche")
    assert el["style"]["align"] == "right" and all("align" not in q for q in el["content"]["paragraphs"])
    bouton(page, "Puces")
    assert all(q["list"] == {"type": "bullet"} or q["list"]["type"] == "bullet" for q in paras(page, "el-p2-riche"))
    valide(page)
    page.keyboard.press("Control+z")               # une commande = une entrée d'historique
    assert any(q["list"] and q["list"]["type"] == "number" for q in paras(page, "el-p2-riche"))


# --- Collage --------------------------------------------------------------------------------------------------------

def coller_dans_l_edition(page, texte, html=None):
    page.evaluate("""a => { const dt = new DataTransfer(); dt.setData('text/plain', a[0]); if (a[1]) dt.setData('text/html', a[1]);
        document.activeElement.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })); }""",
                  [texte, html])


def test_collage_externe_en_texte_brut_et_lignes_en_paragraphes(workspace):
    page = workspace(projet_texte("debut"))
    editer(page, "el-t")
    page.keyboard.press("Control+End")
    coller_dans_l_edition(page, " A" + LF + "B", '<b style="color:red">A</b><img src="x"><br>B')
    page.keyboard.press("Escape")
    assert [[(r["text"], r["style"]) for r in q["runs"]] for q in paras(page, "el-t")] == [[("debut A", {})], [("B", {})]]
    assert not page.query_selector(".dm-workspace-slide [data-dm-element-id=el-t] img, .dm-workspace-slide [data-dm-element-id=el-t] b")
    valide(page)


def test_copier_coller_interne_garde_les_styles(workspace):
    page = workspace(projet_texte("alpha beta"))
    editer(page, "el-t")
    selectionner(page, 6, 4)
    page.keyboard.press("Control+b")
    # copie : capture de ce que l'éditeur dépose dans le presse-papiers (événement copy synthétique)
    charge = page.evaluate("""() => { const dt = new DataTransfer();
        document.activeElement.dispatchEvent(new ClipboardEvent('copy', { clipboardData: dt, bubbles: true, cancelable: true }));
        return { texte: dt.getData('text/plain'), html: dt.getData('text/html') }; }""")
    assert charge["texte"] == "beta" and "data-deckmaker-text" in charge["html"]
    page.keyboard.press("Control+End")
    coller_dans_l_edition(page, charge["texte"], charge["html"])
    page.keyboard.press("Escape")
    assert runs(page, "el-t") == [("alpha ", {}), ("betabeta", {"bold": True})]
    valide(page)


def test_fragment_interne_invalide_colle_en_texte_brut(workspace):
    page = workspace(projet_texte("x"))
    editer(page, "el-t")
    page.keyboard.press("Control+End")
    piege = json.dumps({"deckmakerText": 1, "paragraphs": [{"runs": [{"text": "Y", "style": {"color": "url(https://exemple.invalid)"}}],
                                                             "level": 0, "list": None}]})
    b64 = page.evaluate("t => btoa(unescape(encodeURIComponent(t)))", piege)
    coller_dans_l_edition(page, "Y", f'<div data-deckmaker-text="{b64}">Y</div>')
    page.keyboard.press("Escape")
    assert runs(page, "el-t") == [("xY", {})]       # le style piégé n'entre pas
    valide(page)


# --- Enregistrement et rechargement -----------------------------------------------------------------------------

def test_enregistrement_puis_rechargement_sans_perte(workspace):
    page = workspace(projet_texte("Titre", "point un", "point deux"), serveur=True)
    editer(page, "el-t")
    selectionner(page, 0, 5)
    page.keyboard.press("Control+b")
    couleur(page, "Couleur du texte", "#2a78d6")
    page.keyboard.press("ArrowDown")
    page.keyboard.press("Home")
    page.keyboard.press("Shift+ArrowDown")
    bouton(page, "Puces")
    page.keyboard.press("Tab")
    page.keyboard.press("Control+s")               # Ctrl+S pendant l'édition : valide puis enregistre
    page.wait_for_function("() => window.__envois.length === 1")
    envoye = page.evaluate("() => window.__envois[0]")
    assert page.evaluate("p => DeckMaker.utils.validateProject(p).ok", envoye)
    attendu = element(page, "el-t")
    assert next(e for s in envoye["slides"] for e in s["elements"] if e["elementId"] == "el-t") == attendu
    rendu = marqueurs(page, "el-t")
    # rechargement : nouveau Workspace monté sur le projet envoyé (comme relu sur le serveur)
    page2 = workspace(json.loads(json.dumps(envoye)))
    assert element(page2, "el-t") == attendu
    assert marqueurs(page2, "el-t") == rendu == [None, "–", "–"]
    assert page2.eval_on_selector(".dm-workspace-slide [data-dm-element-id=el-t] .dm-workspace-tr", "n => [n.textContent, getComputedStyle(n).fontWeight]") == ["Titre", "700"]


# --- Compatibilité --------------------------------------------------------------------------------------------------

def test_zone_simple_rendu_inchange(workspace):
    page = workspace(fixture("poc2_complet.json"))
    dom = page.eval_on_selector(f".dm-workspace-slide [data-dm-element-id={SIMPLE}] .dm-workspace-text__inner",
                                "n => ({ noeuds: n.childNodes.length, type: n.firstChild.nodeType, texte: n.textContent })")
    assert dom == {"noeuds": 1, "type": 3, "texte": "Titre simple" + LF + "deuxième ligne"}   # un seul nœud texte, comme avant


def test_miniature_affiche_le_texte_enrichi(workspace):
    page = workspace(fixture("poc2_complet.json"))
    vignette = page.eval_on_selector("[data-ref=thumbList] .dm-workspace-thumb", "n => [n.querySelectorAll('.dm-workspace-tp').length, n.textContent]")
    assert vignette[0] >= 15 and "Chiffre d'affaires" in vignette[1]


def test_composition_native_relue_dans_le_modele(workspace):
    """Touches mortes / IME : le navigateur modifie le DOM ; le modèle est relu à la fin de la composition."""
    page = workspace(projet_texte("mot"))
    editer(page, "el-t")
    page.keyboard.press("Control+End")
    page.evaluate("""() => { const inner = document.querySelector('[data-dm-element-id=el-t] [contenteditable]');
        inner.dispatchEvent(new CompositionEvent('compositionstart', { bubbles: true }));
        const t = inner.querySelector('.dm-workspace-tr').firstChild; t.data = t.data + 'ê';
        inner.dispatchEvent(new CompositionEvent('compositionend', { bubbles: true, data: 'ê' })); }""")
    page.wait_for_timeout(50)
    page.keyboard.press("Escape")
    assert runs(page, "el-t") == [("motê", {})]
    valide(page)


def test_copier_coller_d_un_element_texte_enrichi(workspace):
    """Hors édition : l'élément copié (presse-papiers du navigateur) est recollé avec ses paragraphes, styles et listes."""
    page = workspace(fixture("poc2_complet.json"))
    page.evaluate("id => window.__ws.selectElement(id)", "el-p2-riche")
    page.focus(".dm-workspace-slide [data-dm-element-id=el-p2-riche]")
    charge = page.evaluate("""() => { const dt = new DataTransfer();
        document.activeElement.dispatchEvent(new ClipboardEvent('copy', { clipboardData: dt, bubbles: true, cancelable: true }));
        return { texte: dt.getData('text/plain'), html: dt.getData('text/html') }; }""")
    assert "data-deckmaker-element" in charge["html"]
    avant = {e["elementId"] for e in projet(page)["slides"][0]["elements"]}
    page.evaluate("""c => { const dt = new DataTransfer(); dt.setData('text/html', c.html); dt.setData('text/plain', c.texte);
        document.activeElement.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })); }""", charge)
    nouveaux = [e for e in projet(page)["slides"][0]["elements"] if e["elementId"] not in avant]
    assert len(nouveaux) == 1
    source, copie = element(page, "el-p2-riche"), nouveaux[0]
    assert copie["elementId"] != source["elementId"]
    assert copie["content"] == source["content"] and copie["style"] == source["style"]
    assert marqueurs(page, copie["elementId"]) == marqueurs(page, "el-p2-riche")
    valide(page)
