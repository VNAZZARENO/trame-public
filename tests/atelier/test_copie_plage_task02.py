"""Copie de plage historique : P5-13 colle dans une cellule cible sélectionnée ;
sur le fond de la slide, elle crée un nouveau tableau indépendant.

Banc synthétique de test_task07_avance : tableau el-tab (en-tête + 3 lignes × 3 colonnes), cellule r1/c2 reliée à une
série fictive du faux DataLoader. Presse-papiers simulé par de vrais événements copy / paste (DataTransfer), comme
les autres tests de l'atelier : Edge sans interface n'atteint pas le presse-papiers Windows.
"""
import base64
import json

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, noeud
from test_task07_avance import CREER, LIEE, atelier, el_serveur, relier, serveur, td  # noqa: F401
from test_tableaux_dimensions_bordures import enregistrer
from test_tableaux_excel import bouton, onglet
from test_formes_t05_22 import choisir_focus
from aides_ruban import RUBAN

COPIER = """eid => { const dt = new DataTransfer(), n = document.querySelector(`[data-dm-element-id='${eid}']`);
  const ev = new ClipboardEvent('copy', { clipboardData: dt, bubbles: true, cancelable: true }); n.dispatchEvent(ev);
  return { html: dt.getData('text/html'), text: dt.getData('text/plain'), prevented: ev.defaultPrevented }; }"""
COLLER = """([h, t, cible]) => { const dt = new DataTransfer(); dt.setData('text/html', h); dt.setData('text/plain', t);
  const n = cible ? document.querySelector(cible) : document.activeElement;
  n.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })); }"""
CELLULE = "[data-dm-element-id='el-tab'] td[data-dm-row='{}'][data-dm-col='{}']"


def copier(page, eid="el-tab"):
    return page.evaluate(COPIER, eid)


def coller(page, clip, cible=None):
    if cible == ".dm-workspace-slide":
        page.locator('.dm-workspace-canvas').click(position={"x":5,"y":5})
    page.evaluate(COLLER, [clip["html"], clip["text"], cible])


def charge(clip):
    """Élément Deck Maker caché dans le HTML copié (base64), ou None."""
    if 'data-deckmaker-element="' not in clip["html"]:
        return None
    b64 = clip["html"].split('data-deckmaker-element="')[1].split('"')[0]
    return json.loads(base64.b64decode(b64).decode("utf-8"))


def tableaux(page, pid):
    return [e for e in serveur(page, pid)["slides"][0]["elements"] if e["kind"] == "table"]


def valeurs(e):
    return [[r["cells"][c["columnKey"]]["value"] for c in e["content"]["columns"]] for r in e["content"]["rows"]]


def source_intacte(avant, apres):
    """Le tableau source ne change jamais : contenu, style, liaisons, cadre."""
    assert {k: apres[k] for k in ("content", "style", "bindings", "layout")} == {k: avant[k] for k in ("content", "style", "bindings", "layout")}


# -- 1. Cellule unique collée sur un tableau actif (cible sélectionnée, puis en édition) ; Annuler / Rétablir --------------

def test_cellule_unique_vers_cible_active_et_en_edition_annuler_retablir(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    td(page, "r2", "c1").click()
    clip = copier(page)
    p = charge(clip)
    assert clip["prevented"] and p["cellRange"] is True
    assert valeurs(p["element"]) == [["ZZ Crédit"]] and p["element"]["style"]["showHeader"] is False
    td(page, "r1", "c3").click()                                        # tableau actif, cellule cible sélectionnée
    coller(page, clip, CELLULE.format("r1", "c3"))
    enregistrer(page)
    t = tableaux(page, pid)
    assert len(t) == 1
    apres = t[0]
    assert apres['content']['rows'][1]['cells']['c3']['value'] == 'ZZ Crédit'
    assert apres['content']['rows'][2]['cells']['c1'] == avant['content']['rows'][2]['cells']['c1']
    copied_bid=apres['content']['rows'][1]['cells']['c3']['bindingId']
    assert copied_bid not in {b['bindingId'] for b in avant['bindings']}
    assert [b for b in apres['bindings'] if b['seriesId']] == [b for b in avant['bindings'] if b['seriesId']]
    annuler(page)                                                       # un pas : cible et styles restaurés
    enregistrer(page)
    assert tableaux(page,pid) == [avant]
    annuler(page, "Control+y")
    enregistrer(page)
    assert tableaux(page,pid) == [apres]
    # Cellule cible en édition : le même collage reste dans le tableau.
    td(page, "r2", "c3").click()
    page.keyboard.press("F2")
    page.wait_for_function("() => document.activeElement && document.activeElement.isContentEditable")
    coller(page, clip)
    enregistrer(page)
    assert len(tableaux(page, pid)) == 1
    final=el_serveur(page,pid,'el-tab')
    assert final['content']['rows'][2]['cells']['c3']['value']=='ZZ Crédit'
    assert final['content']['rows'][2]['cells']['c1']==avant['content']['rows'][2]['cells']['c1']
    assert [b for b in final['bindings'] if b['seriesId']]==[b for b in avant['bindings'] if b['seriesId']]


# -- 2. Plage 2 × 3 : dimensions, valeurs, formats, styles ; plage avec l'en-tête -----------------------------------------

def test_plage_2x3_dimensions_valeurs_formats_styles_et_plage_avec_en_tete(atelier):
    page, pid = atelier
    td(page, "r1", "c2").click()
    onglet(page, "Accueil")
    page.locator(RUBAN).locator("select[aria-label='Format de nombre']").select_option("percent")
    td(page, "r1", "c1").click()
    page.keyboard.press("Control+b")
    enregistrer(page)
    avant = el_serveur(page, pid, "el-tab")
    # en-tête compris : en-tête affiché, intitulés repris
    page.locator("[data-dm-element-id='el-tab'] td[data-dm-row='r0'][data-dm-col='c1']").click()
    td(page, "r1", "c2").click(modifiers=["Shift"])
    p = charge(copier(page))
    assert p["element"]["style"]["showHeader"] is False and [c["header"] for c in p["element"]["content"]["columns"]] == ["Fonds", "Perf."]
    assert valeurs(p["element"]) == [["Fonds", "Perf."], ["ZZ Actions", 4.2]]
    td(page, "r1", "c1").click()
    td(page, "r2", "c3").click(modifiers=["Shift"])
    clip = copier(page)
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    coller(page, clip, ".dm-workspace-slide")
    enregistrer(page)
    copie = next(e for e in tableaux(page, pid) if e["elementId"] != "el-tab")
    assert len(copie["content"]["rows"]) == 2 and len(copie["content"]["columns"]) == 3           # ni plus, ni moins
    assert valeurs(copie) == valeurs(avant)[1:3] and copie["style"]["showHeader"] is False
    assert copie["style"]["cellStyles"]["r1"]["c2"]["format"]["kind"] == "percent"                # format propre recopié (v1.5)
    assert copie["style"]["columnStyles"]["c2"]["format"]["kind"] == "text"
    assert copie["style"]["cellStyles"]["r1"]["c1"]["bold"] is True
    assert abs(copie["layout"]["height"] - avant["layout"]["height"] * 2 / 4) < 1e-6              # 2 lignes affichées sur 4
    assert len(copie["bindings"]) == 6                                                             # les seules cellules gardées
    source_intacte(avant, el_serveur(page, pid, "el-tab"))


# -- 3. Fusions : complète copiée, partielle refusée ; sélection multiple refusée ------------------------------------------

def test_fusion_complete_copiee_partielle_refusee_et_selection_multiple_refusee(atelier):
    page, pid = atelier
    td(page, "r3", "c1").click()
    td(page, "r3", "c2").click(modifiers=["Shift"])
    onglet(page, "Disposition")
    bouton(page, "Fusionner les cellules").click()
    enregistrer(page)
    avant = el_serveur(page, pid, "el-tab")
    # deux plages (Ctrl + clic) : copie refusée, rien dans le presse-papiers
    td(page, "r1", "c1").click()
    td(page, "r2", "c3").click(modifiers=["Control"])
    refus = copier(page)
    assert refus["html"] == "" and refus["text"] == ""
    td(page, "r3", "c1").click()                                        # la sélection couvre la fusion entière
    clip = copier(page)
    p = charge(clip)
    assert p["element"]["content"]["merges"] == [{"rowKey": "r3", "columnKey": "c1", "rowSpan": 1, "colSpan": 2}]
    coller(page, clip, ".dm-workspace-slide")
    enregistrer(page)
    copie = next(e for e in tableaux(page, pid) if e["elementId"] != "el-tab")
    assert copie["content"]["merges"] == p["element"]["content"]["merges"] and len(copie["content"]["columns"]) == 2
    # fusion coupée par la plage (colonnes 2 et 3 de la ligne r3) : refus explicite, aucun découpage silencieux
    r = page.evaluate("e => DeckMaker.workspace.ops07.extractTableRange(e, { r0: 3, r1: 3, c0: 1, c1: 2 })", avant)
    assert r["ok"] is False and "fusionnée" in r["message"]
    source_intacte(avant, el_serveur(page, pid, "el-tab"))


# -- 4. Texte sélectionné dans une cellule : copie native et collage de texte inchangés ------------------------------------

def test_texte_dans_une_cellule_comportement_conserve(atelier):
    page, pid = atelier
    td(page, "r2", "c1").click()
    page.keyboard.press("F2")
    page.wait_for_function("() => document.activeElement && document.activeElement.isContentEditable")
    page.keyboard.press("Control+a")                                    # caractères de la cellule
    copie = page.evaluate("""() => { const dt = new DataTransfer();
      document.activeElement.dispatchEvent(new ClipboardEvent('copy', { clipboardData: dt, bubbles: true, cancelable: true }));
      return dt.getData('text/html'); }""")
    assert copie == ""                                                  # pas transformé en tableau : copie native du texte
    coller(page, {"html": "", "text": "Texte collé"})                   # texte simple : dans la cellule, comme avant
    page.keyboard.press("Enter")
    enregistrer(page)
    tab = el_serveur(page, pid, "el-tab")
    assert next(r for r in tab["content"]["rows"] if r["rowKey"] == "r2")["cells"]["c1"]["value"] == "Texte collé"
    assert len(tableaux(page, pid)) == 1


# -- 5 et 6. Autre présentation, sauvegarde, rechargement ; liaison DataLoader indépendante ---------------------------------

def test_entre_presentations_liaison_dataloader_independante_et_rechargement(atelier):
    page, pid = atelier
    adresse = page.url.split("/projets/")[0]
    avant = el_serveur(page, pid, "el-tab")
    td(page, "r1", "c2").click()                                        # r1/c2 est reliée (série fictive)
    clip = copier(page)
    pid_b = page.evaluate(CREER, [])
    page.goto(f"{adresse}/projets/{pid_b}")
    page.wait_for_selector(".dm-workspace-slide")
    coller(page, clip, ".dm-workspace-slide")
    enregistrer(page)
    page.reload()
    page.wait_for_selector(".dm-workspace-el--table")
    copie = tableaux(page, pid_b)[0]
    assert valeurs(copie) == [[4.2]] and len(copie["bindings"]) == 1
    lien = next(b for b in copie["bindings"] if b["seriesId"])
    source_lien = next(b for b in avant["bindings"] if b["seriesId"])
    assert (lien["seriesId"], lien["universeId"]) == (LIEE["seriesId"], LIEE["universeId"])       # même série externe
    assert lien["bindingId"] != source_lien["bindingId"]                                           # objet de liaison propre
    # la liaison de la COPIE est remplacée : la source garde la sienne
    relier(page, copie["elementId"], 0, "alpha")
    enregistrer(page)
    page.reload()
    page.wait_for_selector(".dm-workspace-el--table")
    relue = tableaux(page, pid_b)[0]
    assert next(b for b in relue["bindings"] if b["seriesId"])["seriesId"] != LIEE["seriesId"]
    source_intacte(avant, el_serveur(page, pid, "el-tab"))             # présentation d'origine : rien n'a changé


# -- 7. Non-régression rapide : tableau entier et objet copiés comme avant -------------------------------------------------

def test_tableau_entier_et_objet_copies_comme_avant(atelier):
    page, pid = atelier
    avant = el_serveur(page, pid, "el-tab")
    choisir_focus(page, "el-tab")                                       # le tableau entier (pas de cellules)
    clip = copier(page)
    p = charge(clip)
    assert "cellRange" not in p and len(p["element"]["content"]["rows"]) == 4
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    coller(page, clip, ".dm-workspace-slide")
    choisir_focus(page, "el-pie")
    clip_pie = copier(page, "el-pie")
    assert charge(clip_pie)["element"]["kind"] == "chart"
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    coller(page, clip_pie, ".dm-workspace-slide")
    enregistrer(page)
    elements = serveur(page, pid)["slides"][0]["elements"]
    assert sum(1 for e in elements if e["kind"] == "table") == 2 and sum(1 for e in elements if e.get("content", {}).get("chartType") == "pie") == 2
    copie = next(e for e in elements if e["kind"] == "table" and e["elementId"] != "el-tab")
    assert valeurs(copie) == valeurs(avant) and copie["style"]["showHeader"] is False
    source_intacte(avant, el_serveur(page, pid, "el-tab"))
