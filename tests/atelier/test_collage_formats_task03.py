"""TASK 03 (phase 3, audit P18 / TM-044) — collage de texte entre cellules de formats différents.

Convention du contrat (UI_CONTRACTS.md § 5, décision 9) : une cellule stocke la VALEUR BRUTE ; le format ne fait que
l'afficher (pourcentage en points de % : 12.5 = « 12,5 % »). Une unité saisie ou collée (%, pb, devise) n'est acceptée
que si elle est celle du format de la colonne : sinon refus explicite et valeur précédente conservée — jamais un
nombre amputé de son symbole. Vérifications sur les valeurs brutes du JSON enregistré.

Banc de test_task07_avance : tableau el-tab (c1 « Fonds », c2 « Perf. », c3 « Note », formats texte), r1/c2 reliée.
"""
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler
from test_task07_avance import LIEE, atelier, el_serveur, serveur, td  # noqa: F401
from test_tableaux_dimensions_bordures import enregistrer
from test_tableaux_excel import onglet
from aides_ruban import RUBAN

COLLER = """([h, t]) => { const dt = new DataTransfer(); dt.setData('text/html', h); dt.setData('text/plain', t);
  document.activeElement.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })); }"""


def coller_dans(page, row, col, texte, html=""):
    """Édition de la cellule (F2), tout son texte sélectionné, collage, puis Entrée pour valider — comme un utilisateur."""
    td(page, row, col).click()
    page.keyboard.press("F2")
    page.wait_for_function("() => document.activeElement && document.activeElement.isContentEditable")
    page.keyboard.press("Control+a")
    page.evaluate(COLLER, [html, texte])
    page.keyboard.press("Enter")


def valeur(page, pid, row, col):
    e = el_serveur(page, pid, "el-tab")
    return next(r for r in e["content"]["rows"] if r["rowKey"] == row)["cells"][col]["value"]


def format_colonne(page, row, col, kind, devise=None):
    """Format de COLONNE (contrat v1.5) : colonne entière sélectionnée, de l'en-tête à la dernière ligne."""
    page.locator(f"[data-dm-element-id='el-tab'] td[data-dm-row='r0'][data-dm-col='{col}']").click()
    td(page, "r3", col).click(modifiers=["Shift"])
    onglet(page, "Accueil")
    page.locator(RUBAN).locator("select[aria-label='Format de nombre']").select_option(kind)
    if devise:
        page.locator(RUBAN).locator("select[aria-label='Devise']").select_option(devise)


def format_effectif(e, row, col):
    own = (((e["style"].get("cellStyles") or {}).get(row) or {}).get(col) or {}).get("format")
    return own or e["style"]["columnStyles"][col]["format"]


def dernier_message(page):
    return page.locator(".dm-workspace-toast__msg").last.inner_text()


def nb_elements(page, pid):
    return len(serveur(page, pid)["slides"][0]["elements"])


# -- 3. Pourcentage → cellule Texte (valeur numérique existante) : le texte reste tel quel ------------------------------------

def test_pourcentage_colle_dans_une_cellule_texte_reste_du_texte(atelier):
    page, pid = atelier
    assert valeur(page, pid, "r2", "c2") == 1.1                          # colonne Texte, valeur numérique
    coller_dans(page, "r2", "c2", "12,5 %")
    enregistrer(page)
    assert valeur(page, pid, "r2", "c2") == "12,5 %"                     # avant TASK 03 : 12.5 (symbole perdu en silence)
    coller_dans(page, "r2", "c2", "7")                                    # nombre seul : colonne texte, valeur texte (actuelle non numérique)
    enregistrer(page)
    assert valeur(page, pid, "r2", "c2") == "7"


# -- 1 et 6. Texte et unités → cellule Pourcentage : P11-17, la cellule bascule en Texte (plus de refus) ----------------------------

def test_texte_et_unites_dans_une_cellule_pourcentage_basculent_en_texte(atelier):
    page, pid = atelier
    format_colonne(page, "r2", "c2", "percent")
    enregistrer(page)
    for ligne, texte in (("r2", "ZZ Crédit"), ("r3", "1 234,50 €")):             # texte ordinaire, devise dans une colonne % (r1/c2 reliée : protégée)
        coller_dans(page, ligne, "c2", texte)
        assert "nombre attendu" not in dernier_message(page) and "incompatible" not in dernier_message(page)
    coller_dans(page, "r2", "c3", "12 pb")                                   # points de base dans une colonne texte
    enregistrer(page)
    assert valeur(page, pid, "r2", "c2") == "ZZ Crédit" and valeur(page, pid, "r3", "c2") == "1 234,50 €"   # valeur brute : texte tel que collé
    saved = el_serveur(page, pid, "el-tab")
    assert saved["style"]["cellStyles"]["r2"]["c2"]["format"]["kind"] == "text"                          # format de la cellule seule
    assert format_effectif(saved, "r1", "c2")["kind"] == "percent"                                       # cellule voisine (reliée) inchangée
    coller_dans(page, "r3", "c1", "1.234,5")                                  # séparateurs ambigus : gardé en texte
    coller_dans(page, "r3", "c2", "12,5 %")                                   # cellule déjà passée en Texte : reste du texte
    enregistrer(page)
    assert valeur(page, pid, "r3", "c2") == "12,5 %"


def test_pourcentage_et_nombre_compatibles_gardent_le_format_de_colonne(atelier):
    page, pid = atelier
    format_colonne(page, "r2", "c2", "percent")
    coller_dans(page, "r2", "c2", "12,5 %")                               # même unité que le format : 12.5 points de %
    enregistrer(page)
    assert valeur(page, pid, "r2", "c2") == 12.5                          # ni 0,125, ni 1250 : aucune mise à l'échelle
    coller_dans(page, "r2", "c2", "3,4")
    enregistrer(page)
    assert valeur(page, pid, "r2", "c2") == 3.4
    assert format_effectif(el_serveur(page, pid, "el-tab"), "r2", "c2")["kind"] == "percent"            # format conservé, aucune bascule en Texte


# -- 2. Nombre → cellule Devise ------------------------------------------------------------------------------------------

def test_nombre_et_devises_dans_une_cellule_devise(atelier):
    page, pid = atelier
    format_colonne(page, "r2", "c3", "currency", "EUR")
    enregistrer(page)
    assert el_serveur(page, pid, "el-tab")["style"]["columnStyles"]["c3"]["format"]["currency"] == "EUR"
    coller_dans(page, "r2", "c3", "1 234,5")
    enregistrer(page)
    assert valeur(page, pid, "r2", "c3") == 1234.5
    coller_dans(page, "r2", "c3", "1 234,50 €")                           # symbole de la devise de la colonne : accepté
    coller_dans(page, "r3", "c3", "99 EUR")                               # code de la devise de la colonne : accepté
    enregistrer(page)
    assert (valeur(page, pid, "r2", "c3"), valeur(page, pid, "r3", "c3")) == (1234.5, 99)
    coller_dans(page, "r2", "c3", "100 $")                                # autre devise : P11-17, texte gardé tel quel (jamais 100 converti)
    coller_dans(page, "r3", "c3", "5 %")
    enregistrer(page)
    assert (valeur(page, pid, "r2", "c3"), valeur(page, pid, "r3", "c3")) == ("100 $", "5 %")


# -- 4. Contenu multistyle (HTML riche) → cellule : texte brut seulement, aucun tableau ni objet créé -------------------------

def test_contenu_multistyle_colle_en_texte_brut_sans_creer_d_objet(atelier):
    page, pid = atelier
    format_colonne(page, "r2", "c2", "percent")
    enregistrer(page)
    n = nb_elements(page, pid)
    coller_dans(page, "r2", "c2", "12,5 %", "<p><b>12</b>,<i>5</i> <span style='color:red'>%</span></p>")
    enregistrer(page)
    assert valeur(page, pid, "r2", "c2") == 12.5 and nb_elements(page, pid) == n


# -- 5. Cellule libre / cellule liée au DataLoader : la liaison n'est jamais remplacée -------------------------------------

def test_cellule_liee_jamais_remplacee_bloc_colle_sur_cellules_libres_et_liee(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    lien = next(b for b in avant["bindings"] if b["seriesId"])
    td(page, "r1", "c2").click()
    page.keyboard.press("F2")                                             # cellule reliée : pas d'édition (message)
    assert "reliée" in dernier_message(page)
    coller_dans(page, "r1", "c1", "Nouveau\t9,9 %")                       # bloc : r1/c1 libre, r1/c2 reliée
    assert "protégée" in dernier_message(page)                            # la cellule reliée est signalée, pas écrasée
    enregistrer(page)
    apres = el_serveur(page, pid, "el-tab")
    assert valeur(page, pid, "r1", "c1") == "Nouveau"
    assert valeur(page, pid, "r1", "c2") == valeur_avant(avant, "r1", "c2")  # valeur financière intacte
    assert next(b for b in apres["bindings"] if b["seriesId"]) == lien and lien["seriesId"] == LIEE["seriesId"]


def valeur_avant(e, row, col):
    return next(r for r in e["content"]["rows"] if r["rowKey"] == row)["cells"][col]["value"]


# -- 7. Annuler / Rétablir en un pas ; collage refusé = aucune entrée d'historique ; rechargement -------------------------

def test_annuler_retablir_un_pas_bascule_texte_et_rechargement(atelier):
    page, pid = atelier
    format_colonne(page, "r2", "c2", "percent")
    coller_dans(page, "r2", "c2", "12,5 %")
    coller_dans(page, "r2", "c2", "100 €")                                # P11-17 : bascule en Texte, un pas d'historique (valeur + format)
    enregistrer(page)
    assert valeur(page, pid, "r2", "c2") == "100 €"
    annuler(page)                                                         # annule la bascule : valeur ET format reviennent ensemble
    enregistrer(page)
    e = el_serveur(page, pid, "el-tab")
    assert valeur(page, pid, "r2", "c2") == 12.5 and format_effectif(e, "r2", "c2")["kind"] == "percent"
    annuler(page)
    enregistrer(page)
    assert valeur(page, pid, "r2", "c2") == 1.1
    annuler(page, "Control+y")
    annuler(page, "Control+y")
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab'] td")
    assert valeur(page, pid, "r2", "c2") == "100 €"
    e = el_serveur(page, pid, "el-tab")
    assert e["style"]["cellStyles"]["r2"]["c2"]["format"]["kind"] == "text"
