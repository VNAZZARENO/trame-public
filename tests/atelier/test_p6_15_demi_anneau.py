"""P6-15 — graphique demi-anneau dans la vraie application Trame (FastAPI + Edge), faux DataLoader déterministe.

Insertion par la galerie, conversion depuis un camembert existant, épaisseur, couleurs, étiquettes, légende, taille,
données manuelles et part reliée, Annuler / Rétablir, enregistrement validé par le serveur et rechargement (F5).
Données entièrement synthétiques (parts d'exemple, séries fictives « ZZ… XX ») ; aucune donnée financière réelle.
Captures facultatives : TRAME_P6A2_AUDIT_DIR=<dossier hors dépôt>.
"""
import os
from pathlib import Path

from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, champ, enregistrer, noeud, personnaliser
from test_task07_avance import LIEE, NNBSP, atelier, el_serveur, modifier_donnees, panneau, relier, serveur  # noqa: F401


def capture(page, nom):
    dossier = os.environ.get("TRAME_P6A2_AUDIT_DIR")
    if dossier:
        chemin = Path(dossier) / "captures"
        chemin.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(chemin / f"{nom}.png"), animations="disabled")


def galerie(page, mode="insert"):
    if mode == "insert":
        page.get_by_role("tab", name="Insertion").click()
        page.locator(".dm-workspace-ribbon").get_by_role("button", name="Graphique").click()
        return page.get_by_role("dialog", name="Insérer un graphique")
    page.get_by_role("tab", name="Création de graphique").click()
    page.locator(".dm-workspace-ribbon").get_by_role("button", name="Modifier le type").click()
    return page.get_by_role("dialog", name="Modifier le type de graphique")


def demi(page, eid):
    return noeud(page, eid).locator(".dm-workspace-chart__pie--half")


def arcs_sous_le_diametre(page, eid):
    """Nombre de sommets de tracé situés sous le diamètre (y > centre) : 0 pour un vrai demi-anneau."""
    return page.evaluate("""eid => {
      const ps = [...document.querySelectorAll(`.dm-workspace-slide [data-dm-element-id='${eid}'] .dm-workspace-chart__pie path`)];
      const nums = ps.map(p => p.getAttribute('d').match(/-?\\d+(?:\\.\\d+)?(?:e-?\\d+)?/g).map(Number));
      const yBase = nums[0][1];
      return nums.reduce((n, v) => n + [v[1], v[8], v[10]].filter(y => y > yBase + 1e-6).length, 0); }""", eid)


def convertir(page, eid="el-pie"):
    """Camembert -> demi-anneau par le panneau Personnaliser : Type « Anneau » puis Forme « Demi-anneau » (2 pas)."""
    personnaliser(page, eid, "colors")
    champ(page, "content.chartType").locator("select").select_option("doughnut")
    champ(page, "style.pie.arc").locator("select").select_option("half")


def etiquettes(page, eid):
    return noeud(page, eid).locator(".dm-workspace-chart__datalabel").all_text_contents()


def legende(page, eid):
    return noeud(page, eid).locator(".dm-workspace-chart__legend text").all_text_contents()


def test_insertion_galerie_enregistrement_f5_annuler_retablir(atelier):
    page, pid = atelier
    avant = serveur(page, pid)
    g = galerie(page)
    g.get_by_role("button", name="Secteurs — Demi-anneau", exact=True).click()
    page.keyboard.press("Escape")
    eid = page.locator(".dm-workspace-slide [data-dm-element-id]").last.get_attribute("data-dm-element-id")
    assert demi(page, eid).count() == 1 and arcs_sous_le_diametre(page, eid) == 0
    assert noeud(page, eid).locator(".dm-workspace-chart__pie path").count() == 3
    capture(page, "P6-15-insertion")
    enregistrer(page)                                                         # le serveur valide la structure
    e = el_serveur(page, pid, eid)
    assert e["content"]["chartType"] == "doughnut" and e["style"]["pie"] == {"startAngleDeg": 0, "holeRatio": 0.5, "sort": "none", "arc": "half"}
    assert [(p["label"], p["value"]) for p in e["content"]["slices"]] == [("Part A", 40), ("Part B", 35), ("Part C", 25)]
    assert all(b["seriesId"] is None for b in e["bindings"])                  # exemple : aucune série reliée
    autres = [x for x in serveur(page, pid)["slides"][0]["elements"] if x["elementId"] != eid]
    assert autres == avant["slides"][0]["elements"]                           # aucun autre objet touché
    page.reload()
    page.wait_for_selector(f"[data-dm-element-id='{eid}']")
    assert demi(page, eid).count() == 1 and arcs_sous_le_diametre(page, eid) == 0
    annuler(page)                                                             # après F5 : l'historique repart de zéro
    assert noeud(page, eid).count() == 1
    # annuler / rétablir l'insertion dans une même session
    galerie(page).get_by_role("button", name="Secteurs — Demi-anneau", exact=True).click()
    page.keyboard.press("Escape")
    n = page.locator(".dm-workspace-slide .dm-workspace-chart__pie--half").count()
    assert n == 2
    annuler(page)
    assert page.locator(".dm-workspace-slide .dm-workspace-chart__pie--half").count() == 1
    annuler(page, "Control+y")
    assert page.locator(".dm-workspace-slide .dm-workspace-chart__pie--half").count() == 2


def test_conversion_epaisseur_couleur_etiquettes_legende_taille(atelier):
    page, pid = atelier
    convertir(page)
    assert demi(page, "el-pie").count() == 1 and arcs_sous_le_diametre(page, "el-pie") == 0
    assert champ(page, "style.pie.startAngleDeg").count() == 0                # orientation fixe : pas d'angle proposé
    assert champ(page, "content.chartType").locator("select").input_value() == "doughnut"
    assert champ(page, "style.pie.arc").locator("select").input_value() == "half"
    epaisseur = champ(page, "style.pie.holeRatio").locator("input")
    assert "Épaisseur" in champ(page, "style.pie.holeRatio").inner_text() and epaisseur.input_value() == "50"
    epaisseur.fill("30")
    epaisseur.press("Enter")
    # couleur d'une part : palette partagée du panneau
    champ(page, "style.sliceStyles.p2.color").get_by_role("button").click()
    page.locator(".dm-palette [data-color='#96174B']").first.click()
    # P10-08 : étiquettes réglées par le bouton Étiquettes du ruban (section de la sidebar retirée)
    from test_p10_08_etiquettes import menu_etiquettes
    m = menu_etiquettes(page, noeud(page, "el-pie"))
    m.get_by_label("Afficher les étiquettes", exact=True).click()
    m.get_by_label("Contenu", exact=True).select_option("percent")
    page.keyboard.press("Escape")
    assert etiquettes(page, "el-pie") == [f"40{NNBSP}%", f"35{NNBSP}%", f"25{NNBSP}%"]   # total visible, sans part cachée
    assert legende(page, "el-pie") == ["Part A", "Part B", "Part C"]
    assert noeud(page, "el-pie").locator(".dm-workspace-chart__pie path[fill='#96174B']").count() == 1
    # taille : ruban Format, largeur et hauteur ; le demi-cercle reste dans le cadre
    noeud(page, "el-pie").click()
    page.get_by_role("tab", name="Format", exact=True).click()
    for nom, val in (("Largeur (cm)", "12"), ("Hauteur (cm)", "4")):
        f = page.locator(f".dm-workspace-ribbon input[aria-label='{nom}']")
        f.fill(val)
        f.press("Enter")
    cadre = page.evaluate("""() => { const s = document.querySelector(".dm-workspace-slide [data-dm-element-id='el-pie'] svg"), vb = s.viewBox.baseVal,
        b = s.querySelector('.dm-workspace-chart__pie').getBBox(); return [vb.width, vb.height, b.x, b.y, b.x + b.width, b.y + b.height]; }""")
    assert cadre[2] >= 0 and cadre[3] >= 0 and cadre[4] <= cadre[0] + 0.01 and cadre[5] <= cadre[1] + 0.01, cadre
    assert cadre[0] > 2.5 * cadre[1]                                          # format large : 12 × 4 cm
    capture(page, "P6-15-conversion-epaisseur-etiquettes")
    enregistrer(page)
    e = el_serveur(page, pid, "el-pie")
    assert e["content"]["chartType"] == "doughnut"
    assert e["style"]["pie"] == {"startAngleDeg": 0, "holeRatio": 0.7, "sort": "none", "arc": "half"}
    assert e["style"]["sliceStyles"]["p2"] == {"color": "#96174B"} and e["style"]["dataLabels"]["content"] == "percent"
    assert [p["value"] for p in e["content"]["slices"]] == [40, 35, 25]       # valeurs jamais modifiées
    largeur = e["layout"]["width"]
    # Annuler : taille (2 pas), étiquettes (2), couleur (1), épaisseur (1) ; puis tout rétablir
    for _ in range(6):
        annuler(page)
    enregistrer(page)
    assert el_serveur(page, pid, "el-pie")["style"]["pie"] == {"startAngleDeg": 0, "holeRatio": 0.5, "sort": "none", "arc": "half"}
    annuler(page)                                                             # la forme : retour à l'anneau complet
    enregistrer(page)
    e = el_serveur(page, pid, "el-pie")
    assert e["content"]["chartType"] == "doughnut" and "arc" not in e["style"]["pie"] and demi(page, "el-pie").count() == 0
    for _ in range(7):
        annuler(page, "Control+y")
    enregistrer(page)
    apres = el_serveur(page, pid, "el-pie")
    assert apres["style"]["pie"]["holeRatio"] == 0.7 and apres["layout"]["width"] == largeur
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-pie']")
    assert demi(page, "el-pie").count() == 1 and etiquettes(page, "el-pie") == [f"40{NNBSP}%", f"35{NNBSP}%", f"25{NNBSP}%"]
    capture(page, "P6-15-apres-F5")


def test_donnees_manuelles_zero_negative_et_part_reliee(atelier):
    page, pid = atelier
    convertir(page)
    relier(page, "el-pie", 0, "ZZTX10 XX")                                    # part 1 : dernière valeur de la série fictive
    assert demi(page, "el-pie").count() == 1
    dlg = modifier_donnees(page, "el-pie")
    assert "demi-anneau" in dlg.locator(".dm-workspace-dialog__title").inner_text()
    v1 = dlg.locator("input[aria-label='Valeur de la part 1']")
    assert v1.is_disabled() and v1.input_value() == "12"                     # donnée reliée en lecture seule
    dlg.locator("input[aria-label='Valeur de la part 2']").fill("-5")
    dlg.get_by_role("button", name="Appliquer").click()
    assert "positive" in dlg.locator(".dm-cde-msg").inner_text()              # négative refusée, rien d'inventé
    dlg.locator("input[aria-label='Valeur de la part 2']").fill("0")
    dlg.locator("input[aria-label='Valeur de la part 3']").fill("")           # part sans valeur : ni zéro, ni dessin
    dlg.get_by_role("button", name="Appliquer").click()
    page.locator(".dm-cde").wait_for(state="detached")
    assert noeud(page, "el-pie").locator(".dm-workspace-chart__pie path").count() == 1
    assert arcs_sous_le_diametre(page, "el-pie") == 0
    enregistrer(page)
    e = el_serveur(page, pid, "el-pie")
    assert [p["value"] for p in e["content"]["slices"]] == [12.0, 0, None] and e["style"]["pie"]["arc"] == "half"
    assert next(b for b in e["bindings"] if b["bindingId"] == "b-p1")["seriesId"] == LIEE["seriesId"]
    annuler(page)
    enregistrer(page)
    assert [p["value"] for p in el_serveur(page, pid, "el-pie")["content"]["slices"]] == [12.0, 35, 25]
    # parts manuelles à zéro : seule la part reliée reste dessinée, en demi-cercle complet ; rien n'est inventé
    dlg = modifier_donnees(page, "el-pie")
    for i in (2, 3):
        dlg.locator(f"input[aria-label='Valeur de la part {i}']").fill("0")
    dlg.get_by_role("button", name="Appliquer").click()
    page.locator(".dm-cde").wait_for(state="detached")
    assert noeud(page, "el-pie").locator(".dm-workspace-chart__pie path").count() == 1   # seule la part reliée (12)


def test_galerie_changement_de_type_et_variantes_impossibles(atelier):
    page, pid = atelier
    noeud(page, "el-courbe").click()
    g = galerie(page, "change")
    assert g.get_by_role("button", name="Secteurs — Demi-anneau", exact=True).is_disabled()   # courbes -> secteurs : refusé
    page.keyboard.press("Escape")
    noeud(page, "el-pie").click()
    galerie(page, "change").get_by_role("button", name="Secteurs — Demi-anneau", exact=True).click()
    assert demi(page, "el-pie").count() == 1
    noeud(page, "el-pie").click()
    g = galerie(page, "change")
    assert g.get_by_role("button", name="Secteurs — Demi-anneau", exact=True).get_attribute("aria-pressed") == "true"
    g.get_by_role("button", name="Secteurs — Anneau", exact=True).click()
    assert demi(page, "el-pie").count() == 0 and noeud(page, "el-pie").locator(".dm-workspace-chart__pie path").count() == 3
    enregistrer(page)
    e = el_serveur(page, pid, "el-pie")
    assert e["content"]["chartType"] == "doughnut" and "arc" not in e["style"]["pie"]


def test_graphiques_existants_inchanges_apres_demi_anneau(atelier):
    page, pid = atelier
    ids = ["el-nuage", "el-combi", "el-courbe"]
    rendu = lambda: {i: noeud(page, i).locator("svg.dm-workspace-chart").evaluate("s => s.outerHTML") for i in ids}
    avant, json_avant = rendu(), {i: el_serveur(page, pid, i) for i in ids}
    convertir(page)
    enregistrer(page)
    assert rendu() == avant
    assert {i: el_serveur(page, pid, i) for i in ids} == json_avant
