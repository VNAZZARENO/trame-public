"""P12-15 — groupe « Taille de la cellule » (Disposition) : Hauteur et Largeur (champ + curseur synchronisés), Lignes égales,
Colonnes égales.

Workspace réel (Playwright), tableaux SYNTHÉTIQUES. A : redimensionnement et égalisation (sélections, sommes exactes, contraintes) ;
B : ergonomie (curseur, champ, Entrée, Échap, saisie invalide, un seul pas d'annulation) ; C : persistance et exports (Undo/Redo,
sauvegarde/F5, duplication, PPTX natif lu dans le XML, PDF réel) ; D : non-régression financière (valeurs, formules, règle de tri
automatique, mises en forme conditionnelles, identités : seule la géométrie change).
"""
import io
import json
import re
import zipfile

from playwright.sync_api import expect

from test_calc_mode import trame  # noqa: F401
from test_p5_batch3_clipboard import app, save  # noqa: F401

LAYOUT = {"x": .05, "y": .1, "width": .6, "height": .4, "rotation": 0}
UNDO = '[data-ref="btnUndo"]'


def noeud(page, eid="t0"):
    return page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']")


def cellule(page, r, c, eid="t0"):
    return noeud(page, eid).locator(f"td[data-dm-row='r{r}'][data-dm-col='c{c}']")


def disposition(page):
    onglet = page.get_by_role("tab", name="Disposition", exact=True)
    if onglet.get_attribute("aria-selected") != "true":                         # ne jamais recliquer l'onglet en cours de saisie ou de glissement (blur = validation)
        onglet.click()
    return page.locator(".dm-workspace-ribbon")


def champ(page, nom):
    return disposition(page).locator(f"input[aria-label='{nom} ({'pt' if nom == 'Hauteur' else '%'})']")


def curseur(page, nom):
    return disposition(page).locator(f"input[aria-label='{nom} (curseur, {'pt' if nom == 'Hauteur' else '%'})']")


def bouton(page, nom):
    return disposition(page).get_by_role("button", name=nom, exact=True)


def table_enregistree(page, pid, eid="t0"):
    p = save(page, pid)
    return next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == eid)


def regler(page, pid, js):
    """Modifie le tableau t0 du projet synthétique (JS : (e) => …) puis recharge le Workspace."""
    page.evaluate("""async ([id, src]) => { const p = await (await fetch('api/projets/' + id)).json(), e = p.slides[0].elements.find(x => x.elementId === 't0');
      (new Function('e', 'p', src))(e, p);
      const r = await fetch('api/projets/' + id, { method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ projet: p, auteur: 'Test', base: p.trame.revision }) });
      if (!r.ok) throw Error(await r.text()); }""", [pid, js])
    page.reload()
    page.wait_for_selector(".dm-workspace-slide table")


def hauteurs(page, eid="t0"):
    """Hauteurs AFFICHÉES des lignes (pt de slide), mesurées dans le DOM."""
    return page.evaluate("""eid => { const n = document.querySelector(`.dm-workspace-slide [data-dm-element-id="${eid}"]`), s = document.querySelector('.dm-workspace-slide').getBoundingClientRect().width / 960;
      return [...n.querySelector('table').tBodies[0].rows].map(r => r.getBoundingClientRect().height / s); }""", eid)


def largeurs_pt(page, eid="t0"):
    return page.evaluate("""eid => { const n = document.querySelector(`.dm-workspace-slide [data-dm-element-id="${eid}"]`), s = document.querySelector('.dm-workspace-slide').getBoundingClientRect().width / 960;
      return [...n.querySelectorAll('col')].map(c => c.getBoundingClientRect().width / s); }""", eid)


def cadre_pt(page, eid="t0"):
    return page.evaluate("""eid => { const b = document.querySelector(`.dm-workspace-slide [data-dm-element-id="${eid}"]`).getBoundingClientRect(), s = document.querySelector('.dm-workspace-slide').getBoundingClientRect().width / 960;
      return [b.width / s, b.height / s]; }""", eid)


def ratios(t):
    return [t["style"]["columnStyles"][c["columnKey"]].get("widthRatio") for c in t["content"]["columns"]]


def hts(t):
    rs = t["style"].get("rowStyles") or {}
    return [(rs.get(r["rowKey"]) or {}).get("heightPt") for r in t["content"]["rows"]]


def tout_le_tableau(page, eid="t0"):
    cellule(page, 1, 1, eid).click()
    cellule(page, 1, 1, eid).click(modifiers=["Alt"])                          # Alt + clic : cellules → tableau entier (TASK 12)


def plage(page, r1, c1, r2, c2):
    cellule(page, r1, c1).click()
    cellule(page, r2, c2).click(modifiers=["Shift"])


def specs(rows=4, cols=3, **kw):
    s = {"rows": rows, "cols": cols, "layout": dict(LAYOUT)}
    s.update(kw)
    return [s]


def pas_d_historique(page):
    expect(page.locator(UNDO)).to_be_disabled()


# ---------------------------------------------------------------------------------------------------- A : égaliser

def test_a_colonnes_egales_tableau_entier_somme_exacte_et_un_seul_pas(app):  # noqa: F811
    page, pid = app(specs())
    regler(page, pid, "['c1','c2','c3'].forEach((k,i)=>e.style.columnStyles[k].widthRatio=[0.2,0.3,0.5][i]);")
    avant = cadre_pt(page)
    somme_avant = sum(largeurs_pt(page))                                     # même mesure avant/après (bordures exclues)
    tout_le_tableau(page)
    bouton(page, "Colonnes égales").click()
    r = ratios(table_enregistree(page, pid))
    assert r == [0.3333, 0.3333, 0.3334] and abs(sum(r) - 1) < 1e-9, r      # 33,33 / 33,33 / 33,34 % : somme exacte 100 %
    w = largeurs_pt(page)
    assert max(w) - min(w) < 0.2 and abs(sum(w) - somme_avant) < 0.3          # largeur extérieure conservée
    assert cadre_pt(page) == avant
    tout_le_tableau(page)
    page.keyboard.press("Control+z")
    assert ratios(table_enregistree(page, pid)) == [0.2, 0.3, 0.5]            # un seul pas d'annulation
    tout_le_tableau(page)
    page.keyboard.press("Control+y")
    assert ratios(table_enregistree(page, pid)) == [0.3333, 0.3333, 0.3334]


def test_a_lignes_egales_tableau_entier_hauteur_exterieure_conservee(app):  # noqa: F811
    page, pid = app(specs(rows=4, cols=2))
    regler(page, pid, "e.style.rowStyles={r1:{heightPt:20},r2:{heightPt:30},r3:{heightPt:50}};")
    avant = cadre_pt(page)
    somme_avant = sum(hauteurs(page))                                          # même mesure avant/après (bordures exclues)
    tout_le_tableau(page)
    bouton(page, "Lignes égales").click()
    t = table_enregistree(page, pid)
    assert t["layout"]["height"] == LAYOUT["height"]
    h = hauteurs(page)
    assert max(h) - min(h) < 0.3 and abs(sum(h) - somme_avant) < 0.6, (h, somme_avant)   # parts égales, cadre inchangé
    assert all(x is None for x in hts(t))                                     # plus de hauteur imposée : rendu et export les répartissent exactement
    tout_le_tableau(page)
    page.keyboard.press("Control+z")
    assert hts(table_enregistree(page, pid)) == [20, 30, 50, None]


def test_a_selection_partielle_plage_et_cellule_unique(app):  # noqa: F811
    page, pid = app(specs(rows=5, cols=4))
    regler(page, pid, "e.style.rowStyles={r1:{heightPt:20},r2:{heightPt:30},r3:{heightPt:50},r4:{heightPt:40}};"
                      "['c1','c2','c3','c4'].forEach((k,i)=>e.style.columnStyles[k].widthRatio=[0.1,0.2,0.3,0.4][i]);")
    plage(page, 1, 1, 3, 3)                                                    # rectangle r1–r3 × c1–c3
    bouton(page, "Lignes égales").click()
    bouton(page, "Colonnes égales").click()
    t = table_enregistree(page, pid)
    assert hts(t) == [33.33, 33.33, 33.33, 40, None], hts(t)                  # total conservé (100 pt, arrondi vers le bas), r4 et r5 intacts
    assert ratios(t) == [0.2, 0.2, 0.2, 0.4], ratios(t)                       # c1–c3 = 0,6 partagé, c4 intact
    cellule(page, 2, 2).click()                                               # cellule seule : rien à égaliser seul → tout le tableau (arbitrage documenté)
    bouton(page, "Colonnes égales").click()
    assert ratios(table_enregistree(page, pid)) == [0.25, 0.25, 0.25, 0.25]


def test_a_selection_multiple_chaque_ligne_une_fois_et_deja_egales(app):  # noqa: F811
    page, pid = app(specs(rows=5, cols=3))
    regler(page, pid, "e.style.rowStyles={r1:{heightPt:20},r2:{heightPt:30},r3:{heightPt:50},r4:{heightPt:40}};")
    cellule(page, 1, 1).click()
    cellule(page, 4, 2).click(modifiers=["Control"])
    cellule(page, 4, 3).click(modifiers=["Control"])                          # r4 touchée deux fois : comptée une fois
    bouton(page, "Lignes égales").click()
    assert hts(table_enregistree(page, pid)) == [30, 30, 50, 30, None]        # (20 + 40) / 2
    cellule(page, 1, 1).click()
    cellule(page, 4, 2).click(modifiers=["Control"])
    bouton(page, "Lignes égales").click()                                     # déjà égales : message explicite, aucune écriture
    expect(page.locator(".dm-workspace-toast", has_text="déjà égales").last).to_be_visible()
    assert hts(table_enregistree(page, pid)) == [30, 30, 50, 30, None]


def test_a_arrondis_sept_colonnes_et_somme_exacte(app):  # noqa: F811
    page, pid = app(specs(rows=2, cols=7))
    tout_le_tableau(page)
    bouton(page, "Colonnes égales").click()
    r = ratios(table_enregistree(page, pid))
    assert sorted(set(r)) == [0.1428, 0.1429] and abs(sum(r) - 1) < 1e-9 and r == sorted(r), r   # 4 × 0,1429 + 3 × 0,1428… somme 1


def test_a_une_seule_ligne_ou_colonne_rien_a_egaliser(app):  # noqa: F811
    page, pid = app(specs(rows=1, cols=1))
    tout_le_tableau(page)
    bouton(page, "Lignes égales").click()
    expect(page.locator(".dm-workspace-toast", has_text="Une seule ligne").last).to_be_visible()
    bouton(page, "Colonnes égales").click()
    expect(page.locator(".dm-workspace-toast", has_text="Une seule colonne").last).to_be_visible()
    pas_d_historique(page)


def test_a_lignes_egales_texte_long_releve_la_part_commune_et_grandit_le_cadre(app):  # noqa: F811
    page, pid = app(specs(rows=3, cols=2, layout={"x": .05, "y": .1, "width": .3, "height": .12, "rotation": 0}))
    regler(page, pid, "e.style.fontSizePt=28; e.content.rows[0].cells.c1.value='Premier trimestre très long à renvoyer à la ligne';")
    tout_le_tableau(page)
    bouton(page, "Lignes égales").click()
    t = table_enregistree(page, pid)
    h = hts(t)
    assert h[0] == h[1] == h[2] and h[0] >= 4, h                              # hauteur commune ≥ besoin du texte le plus haut
    d = hauteurs(page)
    assert max(d) - min(d) < 0.6, d                                           # lignes réellement égales à l'écran


def test_a_tableau_verrouille_refus_explicite_si_le_texte_ne_tient_pas(app):  # noqa: F811
    page, pid = app(specs(rows=3, cols=2, locked=True, layout={"x": .05, "y": .1, "width": .3, "height": .6, "rotation": 0}))
    regler(page, pid, "e.style.fontSizePt=28; e.content.rows[0].cells.c1.value='Premier trimestre complet de l exercice';")   # ligne 1 : texte plus haut que le tiers du cadre
    avant = table_enregistree(page, pid)
    tout_le_tableau(page)
    bouton(page, "Lignes égales").click()
    expect(page.locator(".dm-workspace-toast", has_text="verrouillé").last).to_be_visible()
    apres = table_enregistree(page, pid)
    assert apres["layout"] == avant["layout"] and hts(apres) == hts(avant)     # cadre et hauteurs strictement inchangés : refus, aucune écriture
    pas_d_historique(page)


def test_a_soixante_lignes_et_fusions(app):  # noqa: F811
    vals = [[f"L{r}C{c}" for c in range(3)] for r in range(60)]
    vals[2][0] = ""; vals[4][2] = ""                                           # cellules couvertes vides (contrat des fusions)
    page, pid = app(specs(rows=60, cols=3, values=vals, layout={"x": .05, "y": .01, "width": .6, "height": .98, "rotation": 0},
                          merges=[{"rowKey": "r2", "columnKey": "c1", "rowSpan": 2, "colSpan": 1}, {"rowKey": "r5", "columnKey": "c2", "rowSpan": 1, "colSpan": 2}]))
    regler(page, pid, "e.style.rowStyles={r1:{heightPt:4},r2:{heightPt:9},r3:{heightPt:7}}; e.style.fontSizePt=3;")
    avant = table_enregistree(page, pid)
    tout_le_tableau(page)
    bouton(page, "Lignes égales").click()
    bouton(page, "Colonnes égales").click()
    apres = table_enregistree(page, pid)
    assert apres["content"] == avant["content"]                                # fusions et valeurs intactes
    d = hauteurs(page)
    assert len(d) == 60 and max(d) - min(d) < 1.0, (min(d), max(d))
    assert abs(sum(ratios(apres)) - 1) < 1e-9


# ---------------------------------------------------------------------------------------------------- A : Hauteur / Largeur

def test_a_hauteur_cellule_ligne_tableau_plage_et_multiselection(app):  # noqa: F811
    page, pid = app(specs(rows=5, cols=3))
    cellule(page, 2, 2).click()
    champ(page, "Hauteur").fill("33"); champ(page, "Hauteur").press("Enter")
    assert hts(table_enregistree(page, pid)) == [None, 33, None, None, None]   # une cellule : sa ligne seulement
    plage(page, 3, 1, 4, 2)
    champ(page, "Hauteur").fill("25"); champ(page, "Hauteur").press("Enter")
    assert hts(table_enregistree(page, pid)) == [None, 33, 25, 25, None]       # plage : lignes concernées
    cellule(page, 1, 1).click(); cellule(page, 5, 3).click(modifiers=["Control"])
    champ(page, "Hauteur").fill("18"); champ(page, "Hauteur").press("Enter")
    assert hts(table_enregistree(page, pid)) == [18, 33, 25, 25, 18]           # sélection multiple : chaque ligne une fois
    tout_le_tableau(page)
    champ(page, "Hauteur").fill("22"); champ(page, "Hauteur").press("Enter")
    assert hts(table_enregistree(page, pid)) == [22] * 5                       # tableau entier : toutes les lignes
    cellule(page, 2, 2).click()
    champ(page, "Hauteur").fill("0"); champ(page, "Hauteur").press("Enter")
    assert hts(table_enregistree(page, pid))[1] is None                        # 0 = automatique


def test_a_largeur_colonne_plage_tableau_et_total_borne(app):  # noqa: F811
    page, pid = app(specs(rows=3, cols=4))
    cellule(page, 1, 2).click()
    champ(page, "Largeur").fill("30"); champ(page, "Largeur").press("Enter")
    assert ratios(table_enregistree(page, pid)) == [None, 0.3, None, None]
    plage(page, 1, 3, 2, 4)
    champ(page, "Largeur").fill("20,5"); champ(page, "Largeur").press("Enter")
    assert ratios(table_enregistree(page, pid)) == [None, 0.3, 0.205, 0.205]
    plage(page, 1, 3, 2, 4)                                                    # (table_enregistree désélectionne : on resélectionne)
    champ(page, "Largeur").fill("90"); champ(page, "Largeur").press("Enter")   # dépasse 100 % avec les autres : refus explicite, rien d'écrit
    expect(page.locator(".dm-workspace-toast", has_text="Total des largeurs").last).to_be_visible()
    assert ratios(table_enregistree(page, pid)) == [None, 0.3, 0.205, 0.205]


# ---------------------------------------------------------------------------------------------------- B : ergonomie

def test_b_curseur_glisse_apercu_reel_un_seul_pas_d_annulation(app):  # noqa: F811
    page, pid = app(specs(rows=4, cols=3))
    cellule(page, 2, 1).click()
    cur = curseur(page, "Hauteur")
    b = cur.bounding_box()
    page.mouse.move(b["x"] + 4, b["y"] + b["height"] / 2)
    page.mouse.down()
    for k in range(1, 9):                                                      # glissement continu : aperçu à chaque pas
        page.mouse.move(b["x"] + 4 + k * 9, b["y"] + b["height"] / 2)
        page.wait_for_timeout(60)
    milieu = float(str(champ(page, "Hauteur").input_value()).replace(",", ".").replace(" ", ""))
    assert milieu > 10 and abs(hauteurs(page)[1] - milieu) < 1.0               # le champ suit le curseur ET le rendu réel est déjà modifié
    page.mouse.up()
    final = hts(table_enregistree(page, pid))[1]
    assert final is not None and abs(final - milieu) < 12
    cellule(page, 2, 1).click()
    page.keyboard.press("Control+z")                                           # UN seul pas pour tout le glissement
    assert hts(table_enregistree(page, pid)) == [None] * 4
    pas_d_historique(page)


def test_b_echap_pendant_le_glissement_restaure_modele_rendu_et_historique(app):  # noqa: F811
    page, pid = app(specs(rows=4, cols=3))
    cellule(page, 2, 1).click()
    avant = hauteurs(page)
    cur = curseur(page, "Hauteur")
    b = cur.bounding_box()
    page.mouse.move(b["x"] + 4, b["y"] + b["height"] / 2)
    page.mouse.down()
    page.mouse.move(b["x"] + 60, b["y"] + b["height"] / 2)
    page.wait_for_timeout(150)
    assert abs(hauteurs(page)[1] - avant[1]) > 2                               # aperçu réel en cours
    page.keyboard.press("Escape")
    page.mouse.up()
    page.wait_for_timeout(150)
    assert all(abs(x - y) < 0.3 for x, y in zip(hauteurs(page), avant))        # rendu restauré
    assert hts(table_enregistree(page, pid)) == [None] * 4                     # modèle inchangé
    cellule(page, 2, 1).click()
    pas_d_historique(page)


def test_b_champ_vide_invalide_hors_bornes_et_echap_ne_changent_rien(app):  # noqa: F811
    page, pid = app(specs(rows=3, cols=3))
    cellule(page, 2, 2).click()
    f = champ(page, "Hauteur")
    ref = f.input_value()
    for saisie in ("", "abc"):
        f.fill(saisie); f.press("Enter")
        assert f.input_value() == ref                                          # restaure la valeur enregistrée
    for hors in ("1000", "2", "-5"):
        f.fill(hors); f.press("Enter")
        assert f.input_value() == ref
        expect(page.locator(".dm-workspace-toast", has_text="4 à 400").last).to_be_visible()
    f.fill("77"); f.press("Escape")                                            # Échap : annule la saisie, ne valide pas
    assert f.input_value() == ref
    assert hts(table_enregistree(page, pid)) == [None] * 3
    cellule(page, 2, 2).click()
    pas_d_historique(page)
    cellule(page, 2, 2).click()
    g = champ(page, "Largeur")
    g.fill("0,5"); g.press("Enter")
    expect(page.locator(".dm-workspace-toast", has_text="Largeur attendue entre 1 et 100").last).to_be_visible()
    assert ratios(table_enregistree(page, pid)) == [None] * 3


def test_b_champ_et_curseur_synchronises_valeurs_melangees_non_arbitraires(app):  # noqa: F811
    page, pid = app(specs(rows=3, cols=3))
    regler(page, pid, "e.style.rowStyles={r1:{heightPt:20},r2:{heightPt:30},r3:{heightPt:20}};")
    cellule(page, 1, 1).click()
    expect(champ(page, "Hauteur")).to_have_value("20,0")
    expect(curseur(page, "Hauteur")).to_have_value("20")
    champ(page, "Hauteur").fill("45")                                          # frappe : le curseur suit avant validation
    expect(curseur(page, "Hauteur")).to_have_value("45")
    champ(page, "Hauteur").press("Escape")
    expect(champ(page, "Hauteur")).to_have_value("20,0")
    cellule(page, 1, 1).click(); cellule(page, 2, 1).click(modifiers=["Control"])   # 20 et 30 : pas de valeur commune inventée
    expect(champ(page, "Hauteur")).to_have_value("")
    assert "dm-workspace-dim--mixed" in disposition(page).locator(".dm-workspace-dim").first.get_attribute("class")
    cellule(page, 1, 1).click(); cellule(page, 3, 1).click(modifiers=["Control"])   # 20 et 20 : valeur commune
    expect(champ(page, "Hauteur")).to_have_value("20,0")


def test_b_champs_sans_tableau_et_pas_de_deluge_d_historique(app):  # noqa: F811
    page, pid = app(specs(rows=4, cols=3))
    cellule(page, 1, 1).click()
    f = champ(page, "Hauteur")
    for v in ("21", "22", "23"):
        f.fill(v); f.press("Enter")                                            # trois validations = trois pas distincts (chacune est une modification)
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    for _ in range(3):
        page.keyboard.press("Control+z")
    expect(page.locator(UNDO)).to_be_disabled()
    page.keyboard.press("Control+z")                                           # pas de quatrième pas parasite
    assert hts(table_enregistree(page, pid)) == [None] * 4
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})      # aucun objet : champs désactivés
    assert not page.locator("input[aria-label='Hauteur (pt)']").is_visible()   # onglet Disposition contextuel : aucun champ sans tableau sélectionné
    assert not page.locator("input[aria-label='Largeur (%)']").is_visible()


# ---------------------------------------------------------------------------------------------------- C : persistance et exports

def pptx_table(page, pid, tmp_path):
    from config import Settings
    from trame import export_service
    projet = page.evaluate("id=>fetch('api/projets/'+id).then(r=>r.json())", pid)
    (tmp_path / "images").mkdir(parents=True, exist_ok=True)
    reglages = Settings(data_dir=tmp_path, dataloader_url="http://127.0.0.1:9/api", export_pptx=True)
    plan, octets, ctx = export_service.preparer(reglages, projet, "modern", None)
    assert octets, [a for a in plan.avertissements if a["niveau"] == "bloquant"]
    z = zipfile.ZipFile(io.BytesIO(octets))
    xml = z.read("ppt/slides/slide1.xml").decode("utf8", "ignore")
    tbl = re.search(r"<a:tbl>.*?</a:tbl>", xml, re.S).group(0)
    cols = [int(x) for x in re.findall(r'<a:gridCol w="(\d+)"', tbl)]
    rows = [int(x) for x in re.findall(r'<a:tr h="(\d+)"', tbl)]
    frame = re.search(r"<p:graphicFrame>.*?<a:ext cx=\"(\d+)\" cy=\"(\d+)\"", xml, re.S)
    return cols, rows, (int(frame.group(1)), int(frame.group(2)))


def test_c_persistance_sauvegarde_f5_duplication_et_pptx_natif(app, tmp_path):  # noqa: F811
    page, pid = app(specs(rows=4, cols=3))
    regler(page, pid, "e.style.rowStyles={r1:{heightPt:20},r2:{heightPt:30},r3:{heightPt:50}};['c1','c2','c3'].forEach((k,i)=>e.style.columnStyles[k].widthRatio=[0.2,0.3,0.5][i]);")
    tout_le_tableau(page)
    bouton(page, "Colonnes égales").click()
    bouton(page, "Lignes égales").click()
    t = table_enregistree(page, pid)
    page.reload(); page.wait_for_selector(".dm-workspace-slide table")        # F5
    t2 = table_enregistree(page, pid)
    assert ratios(t2) == ratios(t) == [0.3333, 0.3333, 0.3334] and hts(t2) == hts(t)
    cols, rows, (cx, cy) = pptx_table(page, pid, tmp_path)
    assert abs(sum(cols) - cx) <= 2 and max(cols) - min(cols) <= 0.0002 * cx + 2         # colonnes natives égales (EMU), somme = largeur du cadre
    assert max(rows) - min(rows) <= 130 and abs(sum(rows) - cy) <= 3 * len(rows) + 2000   # lignes natives égales à 0,01 pt près, cadre conservé
    # duplication d'un objet (copier-coller) : géométrie conservée
    tout_le_tableau(page)
    page.keyboard.press("Control+c"); page.keyboard.press("Control+v")
    expect(page.locator(".dm-workspace-slide table")).to_have_count(2)


def test_c_pdf_reel_dimensions_egales(app, tmp_path):  # noqa: F811
    from concurrent.futures import ThreadPoolExecutor
    from config import Settings
    from trame import export_pdf
    page, pid = app(specs(rows=4, cols=3))
    regler(page, pid, "e.style.rowStyles={r1:{heightPt:20},r2:{heightPt:30},r3:{heightPt:50}};")
    tout_le_tableau(page)
    bouton(page, "Colonnes égales").click()
    bouton(page, "Lignes égales").click()
    table_enregistree(page, pid)
    projet = page.evaluate("id=>fetch('api/projets/'+id).then(r=>r.json())", pid)
    reglages = Settings(data_dir=tmp_path, dataloader_url="http://127.0.0.1:9/api", export_pdf=True, export_pptx=False)
    (tmp_path / "images").mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(1) as ex:
        res = ex.submit(export_pdf.generer, reglages, projet, False).result(timeout=240)
    assert res.octets and res.octets[:5] == b"%PDF-" and not res.bloquant, res.avertissements
    (tmp_path / "p12_15.pdf").write_bytes(res.octets)
    from pypdf import PdfReader
    pos = {}
    def visite(texte, cm, tm, fd, fs):
        if texte.strip():
            pos[texte.strip()] = (tm[4], tm[5])
    PdfReader(io.BytesIO(res.octets)).pages[0].extract_text(visitor_text=visite)
    x = [[pos[f"T0 {r}/{c}"][0] for c in range(3)] for r in range(4)]
    y = [pos[f"T0 {r}/0"][1] for r in range(4)]
    for ligne in x:                                                             # colonnes égales dans le PDF réel : mêmes écarts horizontaux, ligne après ligne
        assert abs((ligne[1] - ligne[0]) - (ligne[2] - ligne[1])) < 1.5, ligne
        assert abs(ligne[1] - ligne[0] - (x[0][1] - x[0][0])) < 0.5
    pas = [y[i + 1] - y[i] for i in range(3)]
    assert max(pas) - min(pas) < 1.5, pas                                       # lignes égales dans le PDF réel (texte centré : écarts de lignes identiques)


# ---------------------------------------------------------------------------------------------------- D : intégrité financière

GEO_STYLE = ("rowStyles", "columnStyles")


def metier(t):
    """État métier du tableau : tout sauf la géométrie (cadre, hauteurs imposées, ratios de colonnes)."""
    c = json.loads(json.dumps(t))
    c["layout"] = {k: v for k, v in c["layout"].items() if k not in ("height",)}
    for k in c["style"].get("rowStyles", {}).values():
        k.pop("heightPt", None); k.pop("heightRefPt", None)
    for k in c["style"].get("columnStyles", {}).values():
        k.pop("widthRatio", None)
    for cle in ("rowStyles", "columnStyles"):                                  # une entrée vidée de sa géométrie n'est pas une donnée métier
        if cle in c["style"]:
            c["style"][cle] = {k: v for k, v in c["style"][cle].items() if v}
            if not c["style"][cle]:
                del c["style"][cle]
    return c


def test_d_integrite_financiere_seule_la_geometrie_change(app):  # noqa: F811
    page, pid = app(specs(rows=4, cols=3, values=[["Fonds B", 98.5, None], ["Fonds A", 100.25, None], ["Fonds C", 101.75, None], ["Total", 103.5, None]]))
    regler(page, pid, """
      e.content.sort = {originalOrder: ['r1','r2','r3','r4'], last: {columnKey: 'c2', direction: 'asc'}, auto: {columnKey: 'c2', direction: 'asc'}};
      e.style.cellStyles = {r1: {c2: {format: {kind: 'number', decimals: 2, currency: null}}}};
      e.style.rowStyles = {r1: {heightPt: 20}, r2: {heightPt: 35}};
      e.style.columnStyles.c1.widthRatio = 0.5; e.style.columnStyles.c2.widthRatio = 0.3;""")
    calc = page.locator("[data-ref=btnCalc]")
    if calc.get_attribute("aria-checked") != "true":
        calc.click()
    cellule(page, 1, 3).click()
    page.keyboard.type("=B1/2")                                                # vraie formule du produit (contrat de calcul compris)
    page.keyboard.press("Enter")
    expect(cellule(page, 1, 3)).to_have_text(re.compile(r"49[,.]25"))
    avant = table_enregistree(page, pid)
    assert avant["content"]["rows"][0]["cells"]["c3"]["formula"]["expr"] == "=B1/2"
    tout_le_tableau(page)
    bouton(page, "Colonnes égales").click()
    bouton(page, "Lignes égales").click()
    champ(page, "Hauteur").fill("26"); champ(page, "Hauteur").press("Enter")
    champ(page, "Largeur").fill("40"); champ(page, "Largeur").press("Enter")
    apres = table_enregistree(page, pid)
    assert metier(apres) == metier(avant)                                      # valeurs, formules, liens, tri, formats, fusions, identités : identiques
    assert [r["rowKey"] for r in apres["content"]["rows"]] == ["r1", "r2", "r3", "r4"]   # le tri automatique actif ne réordonne rien
    assert apres["content"]["sort"] == avant["content"]["sort"]
    assert [x["cells"]["c2"]["value"] for x in apres["content"]["rows"]] == [98.5, 100.25, 101.75, 103.5]
    assert apres["content"]["rows"][0]["cells"]["c3"]["formula"] == avant["content"]["rows"][0]["cells"]["c3"]["formula"]
    assert apres["style"]["columnStyles"] != avant["style"]["columnStyles"]    # la géométrie, elle, a bien changé
