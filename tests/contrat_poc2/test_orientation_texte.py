"""T05.6 — Orientation du texte DANS sa zone (contrat poc-2 v1.4, style.textDirection), dans le Workspace monté.

L'orientation est un style de zone, distinct de la rotation de l'objet (layout.rotation) : la zone garde sa position et sa
taille, seul le sens d'écriture change (90° : vertical-rl ; 270° : sideways-lr ; empilé : vertical-lr + lettres droites).
Vérifié : modèle, rendu (sens des colonnes et des caractères, puces, retraits, interligne, espacements, alignements),
édition (clavier, souris, saisie, sélection partielle, mise en forme), zoom, sauvegarde et rechargement, historique,
copier-coller, intégrité du reste du projet.
"""
from __future__ import annotations

import pytest

from test_formatage_avance_texte import autres, coches, echelle, liste_projet
from test_ruban_task11 import choisir, historique, menu
from test_textes_riches import (LF, bouton, coller_dans_l_edition, editer, element, paras, projet, projet_texte,
                                valide)

MODES = {"rotate90": ("Faire pivoter tout le texte de 90°", "vertical-rl"),
         "rotate270": ("Faire pivoter tout le texte de 270°", "sideways-lr"),
         "stacked": ("Empilé", "vertical-lr")}
ZONE = ".dm-workspace-slide [data-dm-element-id=el-t]"
# touche qui avance d'un caractère, selon le sens d'écriture (navigation visuelle du navigateur)
AVANCE = {"rotate90": "ArrowDown", "rotate270": "ArrowUp", "stacked": "ArrowDown"}


def projet_oriente(mode, *lignes, rotation=0, zone=None):
    p = liste_projet() if not lignes else projet_texte(*lignes, zone=zone)
    el = p["slides"][0]["elements"][-1]
    if mode != "horizontal":
        el["style"]["textDirection"] = mode
    el["layout"] = {"x": 0.62, "y": 0.08, "width": 0.25, "height": 0.84, "rotation": rotation}
    return p


def orienter(page, libelle):
    page.click(".dm-workspace-ribbon button[aria-label='Orientation du texte']")
    menu(page, libelle)


def coches_orientation(page):
    page.click(".dm-workspace-ribbon button[aria-label='Orientation du texte']")
    c = page.eval_on_selector_all(".dm-workspace-menu:not([aria-hidden=true]) .dm-workspace-menu__item--checked .dm-workspace-menu__label",
                                  "ns => ns.map(n => n.textContent)")
    page.keyboard.press("Escape")
    return c


def mesure(page):
    """Cadre de la zone, mode d'écriture, cadres des paragraphes (zone simple : le bloc de texte unique), puces."""
    return page.evaluate("""z => { const w = document.querySelector(z), b = w.querySelector('.dm-workspace-text');
      const r = x => { const q = x.getBoundingClientRect(); return [q.x, q.y, q.width, q.height]; };
      const tps = [...b.querySelectorAll('.dm-workspace-tp')], blocs = tps.length ? tps : [b.querySelector('.dm-workspace-text__inner')];
      return { cadre: r(w), wm: getComputedStyle(b).writingMode, to: getComputedStyle(b).textOrientation,
               transform: getComputedStyle(w).transform, ps: blocs.map(r),
               marqueurs: tps.map(p => p.getAttribute('data-dm-marker')) }; }""", ZONE)


def caracteres(page, p, mot):
    """Cadres [x, y, l, h] de chaque caractère de `mot` dans le paragraphe p (premier passage qui le contient)."""
    return page.evaluate("""a => { const tps = document.querySelectorAll(a[0] + ' .dm-workspace-tp'); const out = [];
      const bloc = tps.length ? tps[a[1]] : document.querySelector(a[0] + ' .dm-workspace-text__inner');
      const walker = document.createTreeWalker(bloc, NodeFilter.SHOW_TEXT); let n;
      while ((n = walker.nextNode())) { const i = n.data.indexOf(a[2]); if (i === -1) continue;
        for (let k = 0; k < a[2].length; k++) { const rg = document.createRange(); rg.setStart(n, i + k); rg.setEnd(n, i + k + 1);
          const q = rg.getBoundingClientRect(); out.push([q.x, q.y, q.width, q.height]); } break; }
      return out; }""", [ZONE, p, mot])


# --- Commande, modèle, géométrie, historique ---------------------------------------------------------------------

@pytest.mark.parametrize("mode", list(MODES))
def test_orientation_par_le_ruban_geometrie_conservee(workspace, mode):
    libelle, wm = MODES[mode]
    page = workspace(projet_oriente("horizontal"))
    choisir(page, "el-t")
    avant = projet(page)
    m0 = mesure(page)
    assert m0["wm"] == "horizontal-tb" and coches_orientation(page) == ["Horizontal"]
    orienter(page, libelle)
    e = element(page, "el-t")
    assert e["style"]["textDirection"] == mode
    a = next(x for s in avant["slides"] for x in s["elements"] if x["elementId"] == "el-t")
    assert e["layout"] == a["layout"] and e["content"] == a["content"] and e["bindings"] == a["bindings"]
    assert {k: v for k, v in e["style"].items() if k != "textDirection"} == a["style"]
    m = mesure(page)
    assert m["wm"] == wm and m["cadre"] == m0["cadre"]                 # la zone ne bouge ni ne change de taille
    assert m["to"] == ("upright" if mode == "stacked" else "mixed")
    assert coches_orientation(page) == [libelle]
    assert autres(projet(page)) == autres(avant)
    historique(page, avant, projet(page))                               # une commande = une annulation
    orienter(page, "Horizontal")                                         # horizontal : la clé est retirée
    assert "textDirection" not in element(page, "el-t")["style"] and mesure(page)["wm"] == "horizontal-tb"
    valide(page)


def test_orientation_identique_sans_effet(workspace):
    page = workspace(projet_oriente("rotate90"))
    choisir(page, "el-t")
    avant = projet(page)
    orienter(page, MODES["rotate90"][0])
    assert projet(page) == avant and page.locator("button[aria-label='Annuler']").is_disabled()


def test_orientation_reservee_aux_zones_de_texte(workspace):
    page = workspace(projet_oriente("horizontal"))
    choisir(page, "el-p2-tab")                                           # tableau : Accueil façon Excel, pas de Paragraphe
    assert page.locator(".dm-workspace-ribbon button[aria-label='Orientation du texte']").count() == 0
    choisir(page, "el-p2-simple")
    assert page.locator(".dm-workspace-ribbon button[aria-label='Orientation du texte']").is_enabled()


# --- Rendu : colonnes, sens de lecture, listes, retraits, interligne, espacements ----------------------------------

def test_rotate90_colonnes_listes_retraits_interligne_espacements(workspace):
    p = projet_oriente("rotate90")
    ps = p["slides"][0]["elements"][-1]["content"]["paragraphs"]
    ps[0]["lineSpacing"] = {"mode": "multiple", "value": 2}
    ps[2]["spaceBeforePt"] = 12
    page = workspace(p)
    m, k = mesure(page), echelle(page)
    xs = [r[0] for r in m["ps"]]
    assert xs == sorted(xs, reverse=True)                                # colonnes de droite à gauche
    assert m["marqueurs"] == ["•", "–", "3.", None]
    assert abs(m["ps"][0][2] - 2 * m["ps"][1][2]) < 1.5                  # interligne 2 : colonne deux fois plus large
    assert abs((m["ps"][1][0] - (m["ps"][2][0] + m["ps"][2][2])) - 12 * k) < 1.5   # espacement avant : écart horizontal
    un, deux = caracteres(page, 0, "un"), caracteres(page, 1, "deux")
    # retraits dans le sens d'écriture (vers le bas) : texte à 27 pt (puce, niveau 0) et 60 pt (retrait explicite)
    assert abs((deux[0][1] - un[0][1]) - (60 - 27) * k) < 2
    assert all(b[1] > a[1] for a, b in zip(deux, deux[1:]))             # lecture de haut en bas
    quatre = caracteres(page, 3, "suite")                               # saut de ligne interne : 2e colonne du paragraphe
    assert quatre[0][0] < caracteres(page, 3, "quatre")[0][0]


def test_rotate270_et_empile_sens_de_lecture(workspace):
    page = workspace(projet_oriente("rotate270"))
    m = mesure(page)
    xs = [r[0] for r in m["ps"]]
    assert xs == sorted(xs)                                              # colonnes de gauche à droite
    c = caracteres(page, 2, "trois")
    assert all(b[1] < a[1] for a, b in zip(c, c[1:]))                   # lecture de bas en haut
    page = workspace(projet_oriente("stacked"))
    m = mesure(page)
    assert [r[0] for r in m["ps"]] == sorted(r[0] for r in m["ps"])
    c = caracteres(page, 2, "trois")
    assert all(b[1] > a[1] for a, b in zip(c, c[1:]))                   # lettres l'une sous l'autre
    assert max(x[0] + x[2] / 2 for x in c) - min(x[0] + x[2] / 2 for x in c) < 2   # sur un même axe
    assert all(x[3] < 2 * x[2] + 8 for x in c)                          # droites (non couchées) : cadre ni étroit ni allongé


def test_alignements_dans_le_cadre_du_texte_tourne(workspace):
    p = projet_oriente("rotate90", "alpha")
    page = workspace(p)
    choisir(page, "el-t")
    cadre = mesure(page)["cadre"]
    bouton(page, "Centrer")                                              # alignement : le long des lignes (vertical)
    c = caracteres(page, 0, "alpha")
    milieu_y = (c[0][1] + c[-1][1] + c[-1][3]) / 2
    assert abs(milieu_y - (cadre[1] + cadre[3] / 2)) < 4
    bouton(page, "Centrer verticalement")                                # ancrage : en travers des lignes (horizontal)
    r = mesure(page)["ps"][0]
    assert abs((r[0] + r[2] / 2) - (cadre[0] + cadre[2] / 2)) < 4
    bouton(page, "Aligner en bas")                                       # bas du cadre tourné = côté gauche de la zone
    r = mesure(page)["ps"][0]
    assert r[0] - cadre[0] < 12
    e = element(page, "el-t")
    assert e["style"]["align"] == "center" and e["style"]["verticalAlign"] == "bottom" and e["style"]["textDirection"] == "rotate90"


def test_orientation_et_rotation_de_l_objet_se_cumulent(workspace):
    page = workspace(projet_oriente("horizontal", rotation=30))
    choisir(page, "el-t")
    orienter(page, MODES["rotate90"][0])
    e, m = element(page, "el-t"), mesure(page)
    assert e["layout"]["rotation"] == 30 and e["style"]["textDirection"] == "rotate90"
    assert m["transform"] != "none" and m["wm"] == "vertical-rl"
    valide(page)


@pytest.mark.parametrize("zoom", ["0.5", "2"])
def test_rendu_proportionnel_au_zoom(workspace, zoom):
    page = workspace(projet_oriente("rotate90"))

    def relatif():
        m = mesure(page)
        x, y, w, h = m["cadre"]
        return [[round((r[0] - x) / w, 2), round((r[1] - y) / h, 2), round(r[2] / w, 2)] for r in m["ps"]]
    ref = relatif()
    page.select_option(".dm-workspace-zoom-value", zoom)
    page.wait_for_timeout(200)
    assert relatif() == ref


# --- Édition du texte vertical -----------------------------------------------------------------------------------

@pytest.mark.parametrize("mode", list(MODES))
def test_edition_clavier_selection_partielle_et_mise_en_forme(workspace, mode):
    page = workspace(projet_oriente(mode))
    avant = projet(page)
    editer(page, "el-t")
    page.keyboard.press("Control+Home")
    page.keyboard.press("Shift+" + AVANCE[mode])
    page.keyboard.press("Shift+" + AVANCE[mode])
    assert page.evaluate("() => getSelection().toString()") == "un"
    bouton(page, "Barré")
    page.keyboard.press("Control+End")
    page.keyboard.type(" fin")
    page.keyboard.press("Enter")
    page.keyboard.type("neuf")
    page.keyboard.press("Backspace")
    page.keyboard.press("Escape")
    ps = paras(page, "el-t")
    assert ps[0]["runs"] == [{"text": "un", "style": {"strike": True}}]
    assert [r["text"] for r in ps[3]["runs"]] == ["quatre" + LF + "suite fin"] and ps[4]["runs"][0]["text"] == "neu"
    assert ps[1]["indent"] == {"leftPt": 60, "firstLinePt": -20} and ps[2]["list"]["start"] == 3
    assert element(page, "el-t")["style"]["textDirection"] == mode
    assert element(page, "el-t")["layout"] == next(x for s in avant["slides"] for x in s["elements"] if x["elementId"] == "el-t")["layout"]
    historique(page, avant, projet(page))


def test_edition_verticale_curseur_et_lignes_au_clavier(workspace):
    page = workspace(projet_oriente("rotate90"))
    avant = projet(page)
    editer(page, "el-t")
    page.keyboard.press("Control+Home")
    page.keyboard.press("ArrowDown")                                     # 90° : ↓ = caractère suivant
    page.keyboard.press("ArrowDown")
    page.keyboard.type("X")
    page.keyboard.press("ArrowLeft")                                     # ← = ligne suivante (colonne à gauche)
    page.keyboard.type("Y")                                              # « deux » est en retrait : début du paragraphe
    page.keyboard.press("Escape")
    assert [r["text"] for q in paras(page, "el-t") for r in q["runs"]][:2] == ["unX", "Ydeux"]
    historique(page, avant, projet(page))
    valide(page)


def test_double_clic_sur_un_mot_vertical_le_selectionne(workspace):
    page = workspace(projet_oriente("rotate90"))
    c = caracteres(page, 2, "trois")
    page.mouse.dblclick(c[2][0] + c[2][2] / 2, c[2][1] + c[2][3] / 2)
    page.wait_for_selector(ZONE + " [contenteditable=true]")
    assert page.evaluate("() => getSelection().toString()") == "trois"
    page.keyboard.press("Control+b")
    page.keyboard.press("Escape")
    assert paras(page, "el-t")[2]["runs"] == [{"text": "trois", "style": {"bold": True}}]


def test_saisie_longue_sans_redimensionner_la_zone(workspace):
    page = workspace(projet_oriente("rotate90"))
    layout0 = element(page, "el-t")["layout"]
    cadre0 = mesure(page)["cadre"]
    editer(page, "el-t")
    page.keyboard.press("Control+End")
    page.keyboard.type(" " + "mot " * 60)
    page.keyboard.press("Escape")
    assert element(page, "el-t")["layout"] == layout0 and mesure(page)["cadre"] == cadre0
    valide(page)


def test_copier_coller_depuis_un_texte_vertical(workspace):
    p = projet_oriente("rotate90")
    p["slides"][0]["elements"][-1]["content"]["paragraphs"][0]["runs"][0]["style"] = {"letterSpacingPt": 2, "shadow": True}
    page = workspace(p)
    editer(page, "el-t")
    page.keyboard.press("Control+Home")
    page.keyboard.press("Shift+ArrowDown")
    page.keyboard.press("Shift+ArrowDown")
    charge = page.evaluate("""() => { const dt = new DataTransfer();
        document.activeElement.dispatchEvent(new ClipboardEvent('copy', { clipboardData: dt, bubbles: true, cancelable: true }));
        return { texte: dt.getData('text/plain'), html: dt.getData('text/html') }; }""")
    assert charge["texte"] == "un" and "letter-spacing:2pt" in charge["html"] and "text-shadow" in charge["html"]
    page.keyboard.press("Escape")
    editer(page, "el-p2-simple")                                         # zone horizontale : styles des passages gardés
    page.keyboard.press("Control+End")
    coller_dans_l_edition(page, charge["texte"], charge["html"])
    page.keyboard.press("Escape")
    r = paras(page, "el-p2-simple")[-1]["runs"][-1]
    assert r["text"] == "un" and r["style"]["letterSpacingPt"] == 2 and r["style"]["shadow"] is True
    assert "textDirection" not in element(page, "el-p2-simple")["style"]   # l'orientation est celle de la zone, pas du texte
    valide(page)


# --- Enregistrement et rechargement -------------------------------------------------------------------------------

@pytest.mark.parametrize("mode", list(MODES))
def test_sauvegarde_et_rechargement_orientation(workspace, mode):
    page = workspace(projet_oriente("horizontal", rotation=-15), serveur=True)
    avant = projet(page)
    choisir(page, "el-t")
    orienter(page, MODES[mode][0])
    page.keyboard.press("Control+s")
    page.wait_for_function("() => __envois.length === 1")
    envoye = page.evaluate("() => __envois[0]")
    attendu = mesure(page)
    page2 = workspace(envoye)
    assert projet(page2) == envoye and mesure(page2) == attendu
    assert element(page2, "el-t")["style"]["textDirection"] == mode
    assert autres(envoye) == autres(avant)
    valide(page2)
