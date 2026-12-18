"""T05.6 — Formatage avancé du texte dans le Workspace monté : barré, surlignage, interligne, espacement des caractères
et ombre (contrat poc-2 v1.4). L'orientation du texte est testée dans test_orientation_texte.py.

Ruban et clavier réels (Edge sans fenêtre), fixtures synthétiques du contrat poc-2. Chaque test vérifie le MODÈLE
(content.paragraphs, contrat § 4), le RENDU (styles calculés), l'historique et l'absence d'effet sur le reste du
projet (identifiants, liaisons, données des tableaux et graphiques).
"""
from __future__ import annotations

import pytest

from conftest import fixture
from test_ruban_task11 import choisir, historique, menu
from test_textes_riches import LF, bouton, couleur, editer, element, paras, projet, projet_texte, selectionner, valide

JAUNE, ROUGE = "#FFF4CC", "#B42318"


def autres(p, eid="el-t"):
    """Tous les éléments du projet sauf `eid` (tableaux, graphiques, liaisons, autres textes)."""
    return {e["elementId"]: e for s in p["slides"] for e in s["elements"] if e["elementId"] != eid}


def rendu(page, eid):
    """Paragraphes dessinés sur la slide : interligne, retrait, puce, et pour chaque passage (texte, barré, fond, graisse)."""
    return page.evaluate("""id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id=${id}] .dm-workspace-tp`)]
      .map(p => ({ lh: getComputedStyle(p).lineHeight, fs: parseFloat(getComputedStyle(p).fontSize), pad: p.style.paddingLeft,
                   marker: p.getAttribute('data-dm-marker'),
                   runs: [...p.querySelectorAll('.dm-workspace-tr')].map(s => [s.textContent, getComputedStyle(s).textDecorationLine,
                          getComputedStyle(s).backgroundColor, getComputedStyle(s).fontWeight]) }))""", eid)


def presse(page, nom):
    # le ruban suit la sélection sur `selectionchange` (asynchrone) : une image et une tâche passent avant la lecture,
    # sinon l'état d'une sélection intermédiaire peut être lu (course vue 2 fois sur 10 le 22/10)
    page.evaluate("() => new Promise(r => requestAnimationFrame(() => setTimeout(r, 0)))")
    return page.locator(f".dm-workspace-ribbon button[aria-label='{nom}']").get_attribute("aria-pressed")


def aucun_surlignage(page):
    page.click(".dm-workspace-ribbon button[aria-label='Surlignage : choisir une couleur']")
    page.click(".dm-palette .dm-palette__none")


def liste_projet():
    """Zone « el-t » : puce niveau 0, puce niveau 1 à retrait explicite, numéro, paragraphe avec saut de ligne."""
    p = projet_texte("un", "deux", "trois", "quatre")
    ps = p["slides"][0]["elements"][-1]["content"]["paragraphs"]
    ps[0]["list"] = {"type": "bullet"}
    ps[1].update(list={"type": "bullet", "char": "–"}, level=1, indent={"leftPt": 60, "firstLinePt": -20})
    ps[2]["list"] = {"type": "number", "format": "arabicPeriod", "start": 3}
    ps[3]["runs"] = [{"text": "quatre" + LF + "suite", "style": {"bold": True}}]
    p["slides"][0]["elements"][-1]["content"]["text"] = LF.join(["un", "deux", "trois", "quatre" + LF + "suite"])
    return p


# --- Barré -------------------------------------------------------------------------------------------------------

def test_barre_selection_partielle_conserve_les_autres_styles(workspace):
    page = workspace(projet_texte("alpha beta gamma"))
    avant = projet(page)
    editer(page, "el-t")
    selectionner(page, 0, 5)
    bouton(page, "Gras")
    selectionner(page, 6, 4)
    couleur(page, "Couleur du texte", ROUGE)
    selectionner(page, 0, 10)                       # « alpha beta » : gras + couleur déjà posés, barré ajouté
    bouton(page, "Barré")
    assert presse(page, "Barré") == "true"
    assert paras(page, "el-t") != avant            # pas encore validé : la session d'édition garde le modèle
    page.keyboard.press("Escape")
    assert [(r["text"], r["style"]) for r in paras(page, "el-t")[0]["runs"]] == [
        ("alpha", {"bold": True, "strike": True}), (" ", {"strike": True}),
        ("beta", {"color": ROUGE, "strike": True}), (" gamma", {})]
    assert element(page, "el-t")["content"]["text"] == "alpha beta gamma"
    r = rendu(page, "el-t")[0]["runs"]
    assert [x[1] for x in r] == ["line-through", "line-through", "line-through", "none"]
    assert r[0][3] == "700"
    assert autres(projet(page)) == autres(avant)
    historique(page, avant, projet(page))           # toute la session = une seule annulation


def test_barre_retire_sur_une_partie_et_souligne_garde(workspace):
    page = workspace(projet_texte("alpha beta"))
    editer(page, "el-t")
    selectionner(page, 0, 10)
    bouton(page, "Souligné")
    bouton(page, "Barré")
    selectionner(page, 6, 4)                        # « beta » barré partout : le bouton le retire
    assert presse(page, "Barré") == "true"
    bouton(page, "Barré")
    selectionner(page, 0, 10)                       # mélange : le bouton n'est pas enfoncé, un clic barre tout
    assert presse(page, "Barré") == "false"
    page.keyboard.press("Control+z")                # annulation dans la session : « beta » rebarré
    page.keyboard.press("Escape")
    assert [(r["text"], r["style"]) for r in paras(page, "el-t")[0]["runs"]] == [("alpha beta", {"strike": True, "underline": True})]
    page.keyboard.press("Control+z")
    assert paras(page, "el-t")[0]["runs"] == [{"text": "alpha beta", "style": {}}]
    valide(page)


def test_barre_zone_entiere_hors_edition_garde_listes_et_contenu(workspace):
    page = workspace(liste_projet())
    choisir(page, "el-t")
    avant = projet(page)
    bouton(page, "Barré")
    apres = paras(page, "el-t")
    assert all(r["style"].get("strike") is True for p in apres for r in p["runs"])
    for a, b in zip(avant["slides"][0]["elements"][-1]["content"]["paragraphs"], apres):
        assert {k: v for k, v in a.items() if k != "runs"} == {k: v for k, v in b.items() if k != "runs"}
        assert [r["text"] for r in a["runs"]] == [r["text"] for r in b["runs"]]
    assert apres[3]["runs"][0]["style"] == {"bold": True, "strike": True}
    assert all(x[1] == "line-through" for p in rendu(page, "el-t") for x in p["runs"])
    assert autres(projet(page)) == autres(avant)
    historique(page, avant, projet(page))


# --- Surlignage --------------------------------------------------------------------------------------------------

def test_surlignage_partiel_puis_retire(workspace):
    page = workspace(projet_texte("alpha beta gamma"))
    avant = projet(page)
    editer(page, "el-t")
    selectionner(page, 6, 4)
    bouton(page, "Italique")
    couleur(page, "Surlignage", JAUNE)
    selectionner(page, 0, 5)
    bouton(page, "Barré")
    page.keyboard.press("Escape")
    assert [(r["text"], r["style"]) for r in paras(page, "el-t")[0]["runs"]] == [
        ("alpha", {"strike": True}), (" ", {}), ("beta", {"highlightColor": JAUNE, "italic": True}), (" gamma", {})]
    fonds = [x[2] for x in rendu(page, "el-t")[0]["runs"]]
    assert fonds[2] == "rgb(255, 244, 204)" and fonds[0] == fonds[1] == fonds[3] == "rgba(0, 0, 0, 0)"
    milieu = projet(page)
    historique(page, avant, milieu)
    editer(page, "el-t")
    selectionner(page, 6, 4)
    aucun_surlignage(page)
    page.keyboard.press("Escape")
    assert [(r["text"], r["style"]) for r in paras(page, "el-t")[0]["runs"]] == [
        ("alpha", {"strike": True}), (" ", {}), ("beta", {"italic": True}), (" gamma", {})]
    historique(page, milieu, projet(page))


def test_surlignage_sur_plusieurs_paragraphes_et_saut_de_ligne(workspace):
    page = workspace(liste_projet())
    editer(page, "el-t")
    selectionner(page, 1, 6)                         # « n » + fin de « un » + « deux »… à cheval sur deux paragraphes
    couleur(page, "Surlignage", JAUNE)
    page.keyboard.press("Escape")
    ps = paras(page, "el-t")
    assert ps[0]["runs"] == [{"text": "u", "style": {}}, {"text": "n", "style": {"highlightColor": JAUNE}}]
    assert ps[1]["runs"] == [{"text": "deux", "style": {"highlightColor": JAUNE}}]
    assert ps[1]["list"] == {"type": "bullet", "char": "–"} and ps[1]["indent"] == {"leftPt": 60, "firstLinePt": -20}
    choisir(page, "el-t")
    couleur(page, "Surlignage", "#CCE5FF")          # zone sélectionnée : tous les passages, saut de ligne compris
    ps = paras(page, "el-t")
    assert ps[3]["runs"] == [{"text": "quatre" + LF + "suite", "style": {"bold": True, "highlightColor": "#CCE5FF"}}]
    assert element(page, "el-t")["content"]["text"] == LF.join(["un", "deux", "trois", "quatre" + LF + "suite"])
    valide(page)


def test_surlignage_mixte_signale_dans_la_palette(workspace):
    p = projet_texte("alpha beta")
    p["slides"][0]["elements"][-1]["content"]["paragraphs"][0]["runs"] = [
        {"text": "alpha", "style": {"highlightColor": JAUNE}}, {"text": " beta", "style": {"highlightColor": "#CCE5FF"}}]
    page = workspace(p)
    choisir(page, "el-t")
    page.click(".dm-workspace-ribbon button[aria-label='Surlignage : choisir une couleur']")
    assert page.locator(".dm-palette .dm-palette__note").inner_text() == "Plusieurs couleurs dans la sélection."
    page.click(".dm-palette .dm-palette__none")       # « Aucun surlignage » sur toute la zone
    assert paras(page, "el-t")[0]["runs"] == [{"text": "alpha beta", "style": {}}]


# --- Interligne --------------------------------------------------------------------------------------------------

def test_interligne_zone_garde_listes_retraits_et_rendu(workspace):
    page = workspace(liste_projet())
    choisir(page, "el-t")
    avant = projet(page)
    simple = rendu(page, "el-t")
    bouton(page, "Interligne et espacement")
    menu(page, "2")
    ps = paras(page, "el-t")
    assert all(p["lineSpacing"] == {"mode": "multiple", "value": 2} for p in ps)
    for a, b in zip(avant["slides"][0]["elements"][-1]["content"]["paragraphs"], ps):
        assert {k: v for k, v in b.items() if k != "lineSpacing"} == a
    double = rendu(page, "el-t")
    for s, d in zip(simple, double):
        assert (s["pad"], s["marker"]) == (d["pad"], d["marker"])
        assert abs(float(d["lh"][:-2]) - 2 * float(s["lh"][:-2])) < 0.6   # 1,2 × taille × 2
    assert autres(projet(page)) == autres(avant)
    historique(page, avant, projet(page))
    bouton(page, "Interligne et espacement")
    menu(page, "1")                                   # simple : le réglage est retiré (forme normalisée)
    assert all("lineSpacing" not in p for p in paras(page, "el-t"))


def test_interligne_en_edition_seulement_les_paragraphes_de_la_selection(workspace):
    page = workspace(liste_projet())
    editer(page, "el-t")
    selectionner(page, 4, 1)                          # curseur dans « deux » (paragraphe 2)
    bouton(page, "Interligne et espacement")
    menu(page, "1,5")
    page.keyboard.press("Escape")
    assert [p.get("lineSpacing") for p in paras(page, "el-t")] == [None, {"mode": "multiple", "value": 1.5}, None, None]
    valide(page)


def options_interligne(page, saisie, valider="Appliquer"):
    bouton(page, "Interligne et espacement")
    menu(page, "Options d'interligne…")
    champ = page.locator("#dm-workspace-dialog-input")
    propose = champ.input_value()
    champ.fill(saisie)
    if valider == "Entrée":
        champ.press("Enter")
    elif valider == "Échap":
        champ.press("Escape")
    else:
        page.locator(".dm-workspace-dialog").get_by_role("button", name=valider, exact=True).click()
    return propose


def coches(page):
    """Libellés cochés du menu Interligne (ouvert puis refermé) ; un menu qui se referme (aria-hidden, 120 ms) est ignoré."""
    bouton(page, "Interligne et espacement")
    c = page.eval_on_selector_all(".dm-workspace-menu:not([aria-hidden=true]) .dm-workspace-menu__item--checked .dm-workspace-menu__label",
                                  "ns => ns.map(n => n.textContent)")
    page.keyboard.press("Escape")
    return c


def echelle(page):
    return page.evaluate("() => parseFloat(getComputedStyle(document.querySelector('.dm-workspace-slide [data-dm-element-id=el-t]')).getPropertyValue('--dm-workspace-scale'))")


@pytest.mark.parametrize("saisie,attendu", [("1,25", {"mode": "multiple", "value": 1.25}), ("14 pt", {"mode": "exact", "value": 14}),
                                            ("0.5", {"mode": "multiple", "value": 0.5}), (" 400PT ", {"mode": "exact", "value": 400})])
def test_options_interligne_valeur_libre_toute_la_zone(workspace, saisie, attendu):
    page = workspace(liste_projet())
    choisir(page, "el-t")
    avant = projet(page)
    assert coches(page) == ["1"]
    assert options_interligne(page, saisie) == "1"
    ps = paras(page, "el-t")
    assert all(p["lineSpacing"] == attendu for p in ps)
    for a, b in zip(avant["slides"][0]["elements"][-1]["content"]["paragraphs"], ps):
        assert {k: v for k, v in b.items() if k != "lineSpacing"} == a
    if attendu["mode"] == "exact":                   # hauteur de ligne fixe : identique quelle que soit la taille du passage
        assert all(abs(float(p["lh"][:-2]) - attendu["value"] * echelle(page)) < 0.1 for p in rendu(page, "el-t"))
    assert autres(projet(page)) == autres(avant)
    historique(page, avant, projet(page))


def test_options_interligne_proposee_cochee_et_saisies_refusees(workspace):
    page = workspace(liste_projet())
    choisir(page, "el-t")
    bouton(page, "Interligne et espacement")
    menu(page, "1,5")
    assert coches(page) == ["1,5"]
    assert options_interligne(page, "14 pt", "Entrée") == "1,5"
    assert coches(page) == []                         # exact : aucun multiple coché
    fait = projet(page)
    for faux in ["0,4", "6", "0 pt", "401 pt", "1,5 cm", "abc"]:
        assert options_interligne(page, faux) == "14 pt"
        assert projet(page) == fait, faux
    assert any("Interligne attendu" in t for t in page.evaluate("() => toasts()"))
    options_interligne(page, "2", "Échap")
    options_interligne(page, "2", "Annuler")
    assert projet(page) == fait
    options_interligne(page, "1")                     # simple : réglage retiré
    assert all("lineSpacing" not in p for p in paras(page, "el-t"))
    valide(page)


def test_options_interligne_en_edition_garde_la_selection(workspace):
    page = workspace(liste_projet())
    editer(page, "el-t")
    selectionner(page, 9, 1)                          # curseur dans « trois » (paragraphe 3)
    assert options_interligne(page, "18 pt") == "1"
    assert coches(page) == []
    page.keyboard.type("X")                           # le curseur est revenu dans le texte, au même endroit
    page.keyboard.press("Escape")
    ps = paras(page, "el-t")
    assert [p.get("lineSpacing") for p in ps] == [None, None, {"mode": "exact", "value": 18}, None]
    assert element(page, "el-t")["content"]["text"].split(LF)[2] == "tXois"
    assert ps[2]["list"] == {"type": "number", "format": "arabicPeriod", "start": 3}
    valide(page)


def test_numerotation_commencer_a_en_edition_garde_la_selection(workspace):
    """Même dialogue que l'interligne (T05.5) : le numéro de départ va au paragraphe du curseur, pas au premier."""
    page = workspace(liste_projet())
    editer(page, "el-t")
    selectionner(page, 9, 1)                          # curseur dans « trois » (numéroté, départ 3)
    page.click(".dm-workspace-ribbon button[aria-label='Format de numérotation']")
    menu(page, "Commencer la numérotation à…")
    page.fill("#dm-workspace-dialog-input", "7")
    page.press("#dm-workspace-dialog-input", "Enter")
    page.keyboard.press("Escape")
    ps = paras(page, "el-t")
    assert ps[2]["list"] == {"type": "number", "format": "arabicPeriod", "start": 7}
    assert ps[0]["list"] == {"type": "bullet"}
    valide(page)


def test_interligne_mixte_aucune_coche_et_champ_vide(workspace):
    p = liste_projet()
    p["slides"][0]["elements"][-1]["content"]["paragraphs"][0]["lineSpacing"] = {"mode": "multiple", "value": 2}
    page = workspace(p)
    choisir(page, "el-t")
    assert coches(page) == []
    assert options_interligne(page, "", "Annuler") == ""


def test_copie_vers_word_porte_interligne_et_espacements(workspace):
    page = workspace(liste_projet())
    html = page.evaluate("""() => { const ps = [
        { runs: [{ text: 'a', style: { strike: true, highlightColor: '#FFF4CC' } }], level: 0, list: null, lineSpacing: { mode: 'multiple', value: 1.5 }, spaceBeforePt: 6 },
        { runs: [{ text: 'b', style: {} }], level: 0, list: null, lineSpacing: { mode: 'exact', value: 14 }, spaceAfterPt: 12 },
        { runs: [{ text: 'c', style: {} }], level: 0, list: null }];
      return DeckMaker.workspace.formatOps.paragraphsToHtml(ps, { fontFamily: 'Calibri', fontSizePt: 18, color: '#101828', align: 'left' }); }""")
    assert html.startswith('<p style="text-align:left;line-height:150%;margin-top:6pt">')
    assert '<p style="text-align:left;line-height:14pt;margin-bottom:12pt">' in html
    assert "text-decoration:line-through" in html and "background-color:#FFF4CC" in html
    assert html.endswith('<p style="text-align:left"><span style="font-family:\'Calibri\';font-size:18pt;color:#101828">c</span></p>')


# --- Enregistrement et rechargement ---------------------------------------------------------------------------------

def test_sauvegarde_et_rechargement_barre_surlignage_interligne(workspace):
    page = workspace(liste_projet(), serveur=True)
    avant = projet(page)
    editer(page, "el-t")
    selectionner(page, 0, 2)
    bouton(page, "Barré")
    couleur(page, "Surlignage", JAUNE)
    page.keyboard.press("Escape")
    choisir(page, "el-t")
    bouton(page, "Interligne et espacement")
    menu(page, "1,5")
    page.keyboard.press("Control+s")
    page.wait_for_function("() => __envois.length === 1")
    envoye = page.evaluate("() => __envois[0]")
    attendu = rendu(page, "el-t")
    page2 = workspace(envoye)
    assert projet(page2) == envoye
    assert rendu(page2, "el-t") == attendu
    p = paras(page2, "el-t")
    assert p[0]["runs"] == [{"text": "un", "style": {"strike": True, "highlightColor": JAUNE}}]
    assert p[1]["lineSpacing"] == {"mode": "multiple", "value": 1.5} and p[1]["level"] == 1
    assert autres(envoye) == autres(avant)
    valide(page2)


# --- Espacement des caractères (v1.4, run.style.letterSpacingPt) ---------------------------------------------------

def espacement(page, libelle):
    page.click(".dm-workspace-ribbon button[aria-label='Espacement des caractères']")
    menu(page, libelle)


def coches_espacement(page):
    page.click(".dm-workspace-ribbon button[aria-label='Espacement des caractères']")
    c = page.eval_on_selector_all(".dm-workspace-menu:not([aria-hidden=true]) .dm-workspace-menu__item--checked .dm-workspace-menu__label",
                                  "ns => ns.map(n => n.textContent)")
    page.keyboard.press("Escape")
    return c


def autres_espacements(page, saisie, valider="Appliquer"):
    page.click(".dm-workspace-ribbon button[aria-label='Espacement des caractères']")
    menu(page, "Autres espacements…")
    champ = page.locator("#dm-workspace-dialog-input")
    propose = champ.input_value()
    champ.fill(saisie)
    if valider == "Entrée":
        champ.press("Enter")
    else:
        page.locator(".dm-workspace-dialog").get_by_role("button", name=valider, exact=True).click()
    return propose


def styles_calcules(page, eid="el-t"):
    """Par passage dessiné : (texte, letter-spacing, text-shadow, couleur, graisse)."""
    return page.evaluate("""id => [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id=${id}] .dm-workspace-tr`)]
      .map(s => { const c = getComputedStyle(s); return [s.textContent, c.letterSpacing, c.textShadow, c.color, c.fontWeight]; })""", eid)


def test_espacement_prereglages_selection_partielle_et_normal(workspace):
    page = workspace(projet_texte("alpha beta gamma"))
    avant = projet(page)
    editer(page, "el-t")
    selectionner(page, 6, 4)
    bouton(page, "Gras")
    couleur(page, "Couleur du texte", ROUGE)
    espacement(page, "Large (3 pt)")
    assert coches_espacement(page) == ["Large (3 pt)"]
    selectionner(page, 0, 5)
    assert coches_espacement(page) == ["Normal"]
    espacement(page, "Très serré (-3 pt)")
    page.keyboard.press("Escape")
    assert [(r["text"], r["style"]) for r in paras(page, "el-t")[0]["runs"]] == [
        ("alpha", {"letterSpacingPt": -3}), (" ", {}), ("beta", {"bold": True, "color": ROUGE, "letterSpacingPt": 3}), (" gamma", {})]
    k = echelle(page)
    s = styles_calcules(page)
    assert abs(float(s[2][1][:-2]) - 3 * k) < 0.05 and abs(float(s[0][1][:-2]) + 3 * k) < 0.05 and s[3][1] == "normal"
    assert s[2][3] == "rgb(180, 35, 24)" and s[2][4] == "700"
    milieu = projet(page)
    historique(page, avant, milieu)                                      # toute la session = une annulation
    choisir(page, "el-t")                                                # zone entière : coche absente (mélange), puis Normal
    assert coches_espacement(page) == []
    espacement(page, "Normal")
    assert all("letterSpacingPt" not in r["style"] for r in paras(page, "el-t")[0]["runs"])
    assert paras(page, "el-t")[0]["runs"][1]["style"] == {"bold": True, "color": ROUGE}
    historique(page, milieu, projet(page))


@pytest.mark.parametrize("saisie,attendu", [("2,5", 2.5), ("-1,5 pt", -1.5), ("+3", 3), ("-10", -10), ("50 PT", 50), ("0,125", 0.13)])
def test_autres_espacements_valeur_libre(workspace, saisie, attendu):
    page = workspace(liste_projet())
    choisir(page, "el-t")
    avant = projet(page)
    assert autres_espacements(page, saisie) == "0"
    ps = paras(page, "el-t")
    assert all(r["style"].get("letterSpacingPt") == attendu for q in ps for r in q["runs"])
    for a, b in zip(avant["slides"][0]["elements"][-1]["content"]["paragraphs"], ps):   # listes, retraits, gras gardés
        assert {k: v for k, v in a.items() if k != "runs"} == {k: v for k, v in b.items() if k != "runs"}
        assert [dict(r["style"], letterSpacingPt=attendu) for r in a["runs"]] == [r["style"] for r in b["runs"]]
    assert autres(projet(page)) == autres(avant)
    historique(page, avant, projet(page))


def test_autres_espacements_proposee_et_saisies_refusees(workspace):
    page = workspace(projet_texte("alpha"))
    choisir(page, "el-t")
    espacement(page, "Très large (6 pt)")
    fait = projet(page)
    for faux in ["-11", "51", "abc", "3 cm", "1,5,2", "--2"]:
        assert autres_espacements(page, faux) == "6 pt"
        assert projet(page) == fait, faux
    assert any("Espacement attendu" in t for t in page.evaluate("() => toasts()"))
    autres_espacements(page, "2", "Annuler")
    assert projet(page) == fait
    autres_espacements(page, "0", "Entrée")                              # 0 = normal : clé retirée
    assert paras(page, "el-t")[0]["runs"] == [{"text": "alpha", "style": {}}]
    valide(page)


def test_autres_espacements_en_edition_garde_la_selection(workspace):
    page = workspace(projet_texte("alpha beta"))
    editer(page, "el-t")
    selectionner(page, 6, 4)
    autres_espacements(page, "4")
    page.keyboard.press("Escape")
    assert paras(page, "el-t")[0]["runs"] == [{"text": "alpha ", "style": {}}, {"text": "beta", "style": {"letterSpacingPt": 4}}]


@pytest.mark.parametrize("taille,valeur", [(40, -10), (18, 50), (8, -3)])
def test_espacement_aux_bornes_reste_editable(workspace, taille, valeur):
    """Bornes du contrat : rendu sans erreur, texte toujours saisissable et sélectionnable."""
    page = workspace(projet_texte("alpha beta", zone={"fontSizePt": taille}))
    choisir(page, "el-t")
    autres_espacements(page, str(valeur))
    largeur = page.evaluate("() => document.querySelector('.dm-workspace-slide [data-dm-element-id=el-t] .dm-workspace-tr').getBoundingClientRect().width")
    assert largeur > 0
    editer(page, "el-t")
    page.keyboard.press("Control+End")
    page.keyboard.type("Z")
    page.keyboard.press("Escape")
    assert paras(page, "el-t")[0]["runs"] == [{"text": "alpha betaZ", "style": {"letterSpacingPt": valeur}}]
    valide(page)


# --- Ombre du texte (v1.4, run.style.shadow) -----------------------------------------------------------------------

def test_ombre_selection_partielle_bascule_et_styles_conserves(workspace):
    page = workspace(projet_texte("alpha beta"))
    avant = projet(page)
    editer(page, "el-t")
    selectionner(page, 0, 5)
    couleur(page, "Couleur du texte", ROUGE)
    bouton(page, "Ombre du texte")
    assert presse(page, "Ombre du texte") == "true"
    selectionner(page, 0, 10)                                            # mélange : bouton relâché, un clic ombre tout
    assert presse(page, "Ombre du texte") == "false"
    bouton(page, "Ombre du texte")
    selectionner(page, 6, 4)
    bouton(page, "Ombre du texte")                                       # retirée sur « beta » seulement
    page.keyboard.press("Escape")
    assert [(r["text"], r["style"]) for r in paras(page, "el-t")[0]["runs"]] == [
        ("alpha", {"color": ROUGE, "shadow": True}), (" ", {"shadow": True}), ("beta", {})]
    k = echelle(page)
    s = styles_calcules(page)
    assert s[0][2].startswith("rgba(0, 0, 0, 0.43)") and s[2][2] == "none" and s[0][3] == "rgb(180, 35, 24)"
    decalage = [float(x[:-2]) for x in s[0][2].split(")")[1].split()]
    assert all(abs(a - b * k) < 0.05 for a, b in zip(decalage, [2.12, 2.12, 3]))
    historique(page, avant, projet(page))


@pytest.mark.parametrize("zoom", ["0.5", "2"])
def test_ombre_proportionnelle_au_zoom(workspace, zoom):
    p = projet_texte("alpha")
    p["slides"][0]["elements"][-1]["content"]["paragraphs"][0]["runs"][0]["style"] = {"shadow": True, "letterSpacingPt": 2}

    def rapport():
        s, k = styles_calcules(page)[0], echelle(page)
        return round(float(s[2].split(")")[1].split()[0][:-2]) / k, 2), round(float(s[1][:-2]) / k, 2)
    page = workspace(p)
    assert rapport() == (2.12, 2)
    page.select_option(".dm-workspace-zoom-value", zoom)
    page.wait_for_timeout(200)
    assert rapport() == (2.12, 2)


def test_ombre_et_espacement_zone_entiere_hors_edition(workspace):
    page = workspace(liste_projet())
    choisir(page, "el-t")
    avant = projet(page)
    bouton(page, "Ombre du texte")
    espacement(page, "Serré (-1,5 pt)")
    ps = paras(page, "el-t")
    assert all(r["style"].get("shadow") is True and r["style"].get("letterSpacingPt") == -1.5 for q in ps for r in q["runs"])
    assert element(page, "el-t")["content"]["text"] == avant["slides"][0]["elements"][-1]["content"]["text"]
    assert [(q["level"], q["list"]) for q in ps] == [(q["level"], q["list"]) for q in avant["slides"][0]["elements"][-1]["content"]["paragraphs"]]
    assert autres(projet(page)) == autres(avant)
    page.keyboard.press("Control+z")                                     # deux commandes = deux annulations
    page.keyboard.press("Control+z")
    assert projet(page) == avant


def test_effacer_la_mise_en_forme_retire_espacement_et_ombre(workspace):
    p = projet_texte("alpha beta")
    p["slides"][0]["elements"][-1]["content"]["paragraphs"][0]["runs"] = [
        {"text": "alpha ", "style": {"shadow": True, "letterSpacingPt": 4, "italic": True}}, {"text": "beta", "style": {"letterSpacingPt": -2}}]
    page = workspace(p)
    editer(page, "el-t")
    selectionner(page, 0, 3)                                             # sélection partielle : « alp » seulement
    bouton(page, "Effacer la mise en forme")
    page.keyboard.press("Escape")
    assert paras(page, "el-t")[0]["runs"] == [{"text": "alp", "style": {}}, {"text": "ha ", "style": {"shadow": True, "letterSpacingPt": 4, "italic": True}},
                                              {"text": "beta", "style": {"letterSpacingPt": -2}}]
    choisir(page, "el-t")
    bouton(page, "Effacer la mise en forme")                            # zone : toutes les clés de passage retirées
    assert paras(page, "el-t")[0]["runs"] == [{"text": "alpha beta", "style": {}}]
    valide(page)


def test_pinceau_copie_espacement_et_ombre_vers_une_autre_zone(workspace):
    p = projet_texte("cible")
    p["slides"][0]["elements"][1]["content"]["paragraphs"][0]["runs"] = [
        {"text": "Titre simple", "style": {"shadow": True, "letterSpacingPt": 1.5}}]
    page = workspace(p)
    choisir(page, "el-p2-simple")
    bouton(page, "Reproduire la mise en forme")
    page.locator(".dm-workspace-slide [data-dm-element-id=el-t]").dispatch_event("pointerdown", {"button": 0})
    r = paras(page, "el-t")[0]["runs"][0]
    assert r["text"] == "cible" and r["style"].get("shadow") is True and r["style"].get("letterSpacingPt") == 1.5
    valide(page)


def test_recherche_et_remplacement_garde_espacement_et_ombre(workspace):
    p = projet_texte("alpha beta")
    p["slides"][0]["elements"][-1]["content"]["paragraphs"][0]["runs"] = [
        {"text": "alpha ", "style": {"letterSpacingPt": 2}}, {"text": "beta", "style": {"shadow": True}}]
    p["slides"][0]["elements"][-1]["style"]["textDirection"] = "rotate90"
    page = workspace(p)
    page.keyboard.press("Control+h")
    page.get_by_label("Rechercher dans les slides", exact=True).fill("beta")
    page.get_by_label("Remplacer par", exact=True).fill("gamma")
    page.get_by_role("button", name="Remplacer tout", exact=True).click()
    e = element(page, "el-t")
    assert e["content"]["paragraphs"][0]["runs"] == [{"text": "alpha ", "style": {"letterSpacingPt": 2}}, {"text": "gamma", "style": {"shadow": True}}]
    assert e["style"]["textDirection"] == "rotate90"
    valide(page)


def test_copie_vers_word_porte_espacement_et_ombre(workspace):
    page = workspace(liste_projet())
    html = page.evaluate("""() => DeckMaker.workspace.formatOps.paragraphsToHtml([
        { runs: [{ text: 'a', style: { letterSpacingPt: -1.5, shadow: true } }, { text: 'b', style: { shadow: false } }], level: 0, list: null }],
        { fontFamily: 'Calibri', fontSizePt: 18, color: '#101828', align: 'left' })""")
    assert "letter-spacing:-1.5pt;text-shadow:2.12pt 2.12pt 3pt rgba(0,0,0,0.43)" in html
    assert html.count("text-shadow") == 1


def test_sauvegarde_et_rechargement_espacement_et_ombre(workspace):
    page = workspace(liste_projet(), serveur=True)
    avant = projet(page)
    editer(page, "el-t")
    selectionner(page, 0, 2)
    bouton(page, "Ombre du texte")
    autres_espacements(page, "2,5")
    page.keyboard.press("Escape")
    page.keyboard.press("Control+s")
    page.wait_for_function("() => __envois.length === 1")
    envoye = page.evaluate("() => __envois[0]")
    attendu = styles_calcules(page)
    page2 = workspace(envoye)
    assert projet(page2) == envoye and styles_calcules(page2) == attendu
    assert paras(page2, "el-t")[0]["runs"] == [{"text": "un", "style": {"shadow": True, "letterSpacingPt": 2.5}}]
    assert autres(envoye) == autres(avant)
    valide(page2)


# --- Contrat v1.4 côté navigateur (même jeu que tests/test_t05_6_serveur.py) --------------------------------------------

V14_VALIDES = [("run", "letterSpacingPt", v) for v in (-10, -1.5, 0, 2.5, 50, None)] + \
    [("run", "shadow", v) for v in (True, False, None)] + \
    [("zone", "textDirection", v) for v in ("horizontal", "rotate90", "rotate270", "stacked", None)] + [("zone", "autofit", True)]
V14_INVALIDES = [("run", "letterSpacingPt", v) for v in (-10.01, -11, 50.5, 100, "2", True)] + \
    [("run", "shadow", v) for v in ("true", 1, {"blurPt": 3})] + \
    [("zone", "textDirection", v) for v in ("vertical", "Rotate90", "", 90, True)] + \
    [("zone", "align", "middle"), ("zone", "verticalAlign", "center"), ("zone", "fontSizePt", 4001), ("zone", "bold", "true"),
     ("zone", "fontFamily", "Arial}"), ("run", "textDirection", "rotate90")]


def _variante(ou, cle, valeur):
    p = fixture("poc2_complet.json")
    el = next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == "el-p2-vertical")
    (el["content"]["paragraphs"][0]["runs"][1]["style"] if ou == "run" else el["style"])[cle] = valeur
    return p


@pytest.mark.parametrize("ou,cle,valeur", V14_VALIDES)
def test_contrat_v14_valeurs_acceptees(contrat, ou, cle, valeur):
    v = contrat.evaluate("p => DeckMaker.utils.validateProject(p)", _variante(ou, cle, valeur))
    assert v == {"ok": True, "errors": []}, v


@pytest.mark.parametrize("ou,cle,valeur", V14_INVALIDES)
def test_contrat_v14_valeurs_refusees(contrat, ou, cle, valeur):
    v = contrat.evaluate("p => DeckMaker.utils.validateProject(p)", _variante(ou, cle, valeur))
    assert not v["ok"] and any(cle in e for e in v["errors"]), v


def test_contrat_v14_projet_sans_les_nouvelles_cles_inchange(contrat):
    """Compatibilité : la fixture poc-2 v1.3 (sans zone verticale) reste valide et normalisée à l'identique."""
    p = fixture("poc2_complet.json")
    p["slides"][2]["elements"] = [e for e in p["slides"][2]["elements"] if e["elementId"] != "el-p2-vertical"]
    assert contrat.evaluate("p => DeckMaker.utils.validateProject(p)", p) == {"ok": True, "errors": []}
    zone = next(e for e in p["slides"][0]["elements"] if e["elementId"] == "el-p2-riche")
    sortie = contrat.evaluate("ps => DeckMaker.utils.text.normalize(ps)", zone["content"]["paragraphs"])
    assert all("letterSpacingPt" not in r["style"] and "shadow" not in r["style"] for q in sortie for r in q["runs"])
