"""V145 — P11-18 / P11-19. Fenêtre Nom et description, cible d'automatisation, champs réels.

Le texte statique de départ est préparé. Les champs ne sont jamais injectés : ils naissent
du bouton Données. Données financières : faux DataLoader (ZZF01 XX), jamais de série réelle.
"""
import os
from pathlib import Path

import pytest
from playwright.sync_api import expect

from test_p5_batch3_clipboard import save
from test_p6_batch02_textes import OBJ, choisir_serie, creer_texte, editer, inner, resultat, runs0, selectionner, texte, valider
from test_personnalisation import PNG
from test_phase5_sidebar_donnees import trame  # noqa: F401

PREUVES = Path(os.environ.get("TRAME_V145_DIR", Path(__file__).resolve().parents[2] / "docs" / "verification" / "_v145_travail"))
DESC_IMAGE = "Légende historique de l'image — métadonnée distincte du texte de remplacement."
DESC_FORME = "Description historique de la forme, à conserver telle quelle."
ALT = "Texte de remplacement de l'image, indépendant de la description."
JOURNAL = []


def note(ligne):
    JOURNAL.append(ligne)
    PREUVES.mkdir(parents=True, exist_ok=True)
    with (PREUVES / "journal.txt").open("a", encoding="utf-8") as fh:
        fh.write(ligne + "\n")


def volet(page):
    onglet(page, "Accueil")
    ruban(page).get_by_role("button", name="Volet de sélection", exact=True).click()


def capture(page, nom):
    PREUVES.mkdir(parents=True, exist_ok=True)
    page.screenshot(path=str(PREUVES / (nom + ".png")), animations="disabled")


@pytest.fixture
def session(navigateur, trame):
    erreurs = []
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 1000})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    contexte.add_init_script("window.TRAME_PARIS_TODAY='2026-08-31'")
    page = contexte.new_page()
    page.on("pageerror", lambda e: erreurs.append(str(e)))

    def ouvrir():
        page.goto(trame + "/donnees")
        page.wait_for_function("window.DeckMaker && DeckMaker.utils")
        pid = page.evaluate("""async () => {
          const r = await fetch('api/projets', {method:'POST', headers:{'Content-Type':'application/json'},
            body: JSON.stringify({nom:'V145 synthetique', auteur:'Test'})});
          return (await r.json()).projectId;
        }""")
        page.goto(trame + "/projets/" + pid)
        page.wait_for_selector(".dm-workspace-slide")
        return pid

    yield page, ouvrir
    contexte.close()
    assert not erreurs, erreurs


def ruban(page):
    return page.locator(".dm-workspace-ribbon")


def onglet(page, nom):
    ruban(page).get_by_role("tab", name=nom, exact=True).click()


def projet_serveur(page, pid):
    return page.evaluate("id => fetch('api/projets/'+id).then(r => r.json())", pid)


def element_serveur(page, pid, eid):
    return next(e for s in projet_serveur(page, pid)["slides"] for e in s["elements"] if e["elementId"] == eid)


def sale(page):
    return "Modifications non enregistrées" in page.locator("[data-ref=saveText]").inner_text()


def fenetre(page):
    return page.get_by_role("dialog", name="Nom et description")


def lire_fenetre(page, eid, onglet_nom):
    page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']").click()
    onglet(page, onglet_nom)
    ruban(page).get_by_role("button", name="Nom et description", exact=True).click()
    dlg = fenetre(page)
    expect(dlg).to_be_visible()
    nom = dlg.get_by_role("textbox", name="Nom", exact=True).input_value()
    desc = dlg.get_by_role("textbox", name="Description", exact=True).input_value()
    assert page.locator(".dm-tdp").count() == 0
    return dlg, nom, desc


def test_d3_fenetre_nom_description(session):
    page, ouvrir = session
    pid = ouvrir()
    ids = page.evaluate("""async ([id, png]) => {
      const U = DeckMaker.utils;
      const p = await (await fetch('api/projets/'+id)).json();
      const img = U.createElement('image');
      img.elementId = 'img-v145'; img.name = 'Photo historique'; img.description = %s;
      img.content = {src: png, alt: %s, fileName: 'photo.png'};
      img.layout = {x: 0.05, y: 0.08, width: 0.22, height: 0.28, rotation: 0};
      const forme = U.createElement('shape');
      forme.elementId = 'forme-v145'; forme.name = 'Rectangle historique'; forme.description = %s;
      forme.layout = {x: 0.4, y: 0.08, width: 0.22, height: 0.28, rotation: 0};
      p.slides[0].elements = [img, forme];
      const r = await fetch('api/projets/'+id, {method:'PUT', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({projet:p, auteur:'Test', base:p.trame.revision})});
      if (!r.ok) throw new Error(await r.text());
      return {image: img.elementId, forme: forme.elementId};
    }""" % (repr(DESC_IMAGE), repr(ALT), repr(DESC_FORME)), [pid, PNG])
    page.reload()
    page.wait_for_selector("[data-dm-element-id='img-v145']")
    assert not sale(page)
    avant = {e: element_serveur(page, pid, ids[e]) for e in ("image", "forme")}
    assert avant["image"]["description"] == DESC_IMAGE and avant["forme"]["description"] == DESC_FORME
    assert avant["image"]["content"]["alt"] == ALT

    dlg, nom, desc = lire_fenetre(page, ids["image"], "Format de l'image")
    assert nom == "Photo historique" and desc == DESC_IMAGE
    capture(page, "d3-fenetre-clair")
    dlg.get_by_role("button", name="Annuler", exact=True).click()
    expect(fenetre(page)).to_have_count(0)
    assert not sale(page)

    page.locator("[data-ref=btnTheme]").click()
    dlg, nom, desc = lire_fenetre(page, ids["forme"], "Format de la forme")
    assert nom == "Rectangle historique" and desc == DESC_FORME
    capture(page, "d3-fenetre-sombre")
    dlg.get_by_role("textbox", name="Nom").fill("   ")
    dlg.get_by_role("button", name="Valider", exact=True).click()
    expect(dlg.get_by_role("alert")).to_contain_text("Nom vide")
    assert not sale(page)
    dlg.get_by_role("textbox", name="Nom").fill("Rectangle renommé")
    dlg.get_by_role("textbox", name="Description").fill("Description modifiée de la forme")
    dlg.get_by_role("button", name="Annuler", exact=True).click()
    assert not sale(page)
    _, nom, desc = lire_fenetre(page, ids["forme"], "Format de la forme")
    assert nom == "Rectangle historique" and desc == DESC_FORME
    fenetre(page).get_by_role("button", name="Annuler").click()

    page.locator("[data-ref=btnTheme]").click()
    volet(page)
    page.wait_for_selector(".dm-workspace-panel--selection")
    page.locator(".dm-workspace-slide [data-dm-element-id='img-v145']").click()
    page.locator(".dm-workspace-slide [data-dm-element-id='forme-v145']").click()
    assert page.locator(".dm-workspace-panel--selection").count() == 1
    assert page.locator(".dm-tdp").count() == 0
    volet(page)
    assert not sale(page)
    _, _, desc_img = lire_fenetre(page, ids["image"], "Format de l'image")
    fenetre(page).get_by_role("button", name="Annuler").click()
    _, _, desc_forme = lire_fenetre(page, ids["forme"], "Format de la forme")
    fenetre(page).get_by_role("button", name="Annuler").click()
    assert desc_img == DESC_IMAGE and desc_forme == DESC_FORME
    assert element_serveur(page, pid, ids["image"])["description"] == DESC_IMAGE
    assert element_serveur(page, pid, ids["forme"])["description"] == DESC_FORME

    onglet(page, "Accueil")
    for eid in (ids["image"], ids["forme"]):
        page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']").click()
        expect(ruban(page).get_by_role("button", name="Données", exact=True)).to_be_disabled()
    assert page.locator(".dm-tdp").count() == 0

    dlg, _, _ = lire_fenetre(page, ids["image"], "Format de l'image")
    dlg.get_by_role("textbox", name="Nom").fill("Photo renommée")
    dlg.get_by_role("textbox", name="Description").fill("Description image modifiée")
    dlg.get_by_role("button", name="Valider", exact=True).click()
    expect(fenetre(page)).to_have_count(0)
    assert page.locator(".dm-tdp").count() == 0
    onglet(page, "Format de l'image")
    ruban(page).get_by_role("button", name="Texte de remplacement", exact=True).click()
    alt_dlg = page.get_by_role("dialog", name="Texte de remplacement")
    expect(alt_dlg.locator("input")).to_have_value(ALT)
    alt_dlg.get_by_role("button", name="Annuler", exact=True).click()
    page.locator("[data-ref=btnUndo]").click()
    assert not sale(page)
    retour = element_serveur(page, pid, ids["image"])
    assert retour["name"] == "Photo historique" and retour["description"] == DESC_IMAGE and retour["content"]["alt"] == ALT
    page.locator("[data-ref=btnRedo]").click()
    assert sale(page)
    saved = save(page, pid)
    img = next(e for e in saved["slides"][0]["elements"] if e["elementId"] == ids["image"])
    forme = next(e for e in saved["slides"][0]["elements"] if e["elementId"] == ids["forme"])
    assert img["name"] == "Photo renommée" and img["description"] == "Description image modifiée"
    assert img["content"]["alt"] == ALT and img["content"]["src"] == avant["image"]["content"]["src"]
    assert forme["description"] == DESC_FORME and forme["name"] == "Rectangle historique"
    page.reload()
    page.wait_for_selector("[data-dm-element-id='img-v145']")
    img = element_serveur(page, pid, ids["image"])
    assert img["name"] == "Photo renommée" and img["description"] == "Description image modifiée" and img["content"]["alt"] == ALT
    note("D3 fenêtre, annulation, conservation stricte, undo/redo, F5 : ok")


def donnees(page):
    onglet(page, "Accueil")
    ruban(page).get_by_role("button", name="Données", exact=True).click()


def champs(el):
    return [r for par in el["content"]["paragraphs"] for r in par["runs"] if "field" in r]


def test_d6_cible_et_d5_champs_reels(session):
    page, ouvrir = session
    pid = ouvrir()
    creer_texte(page, pid)
    assert ruban(page).get_by_role("button", name="Automatiser texte", exact=True).count() == 0
    volet(page)
    page.wait_for_selector(".dm-workspace-panel--selection")
    editer(page)
    selectionner(page, 3, 13)
    donnees(page)
    page.wait_for_selector(".dm-tdp[data-context=text]")
    etape = page.locator(".dm-tdp").get_attribute("data-step")
    note(f"D6 volet Sélection ouvert : étape reçue = {etape}")
    capture(page, "d6-cible-volet-ouvert")
    assert etape == "catalog", etape
    assert page.locator(".dm-workspace-panel--selection").count() == 0
    page.locator(".dm-tdp-universe").first.click()
    page.get_by_role("button", name="Dates et format ›", exact=True).click()
    page.wait_for_selector(".dm-tdp[data-step=dates]")
    assert "31/08/2026" in resultat(page)
    valider(page)
    el = texte(save(page, pid))
    r = runs0(el)
    assert r[1]["text"] == OBJ and r[1]["style"] == {"bold": True}
    f = r[1]["field"]
    assert f["value"] == "2026-08-31" and f["dateRule"] == {"kind": "report"} and f["bindingId"] is None
    assert f["fieldId"].startswith("fld-")
    assert r[0]["text"] == "Au " and r[2]["text"].startswith(", le fonds réalise")
    assert el["content"]["text"][23:30] == "+4,35 %"
    date_id = f["fieldId"]
    note(f"D5 date créée : {f['fieldId']} règle {f['dateRule']} valeur {f['value']}")

    page.locator(".dm-workspace-slide [data-dm-element-id=x0]").click()
    donnees(page)
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    page.locator("[data-field-card]").filter(has_text="Date (Trame)").locator("[data-act=field-edit]").click()
    page.wait_for_selector(".dm-tdp[data-step=dates]")
    page.locator("[data-preset='1m']").click()
    assert "31/07/2026" in resultat(page)
    valider(page)
    capture(page, "d5-carte-date")
    el = texte(save(page, pid))
    f = champs(el)[0]["field"]
    assert f["fieldId"] == date_id and f["value"] == "2026-07-31" and f["dateRule"] == {"kind": "offset", "n": 1, "unit": "months"}
    page.locator(".dm-workspace-slide [data-dm-element-id=x0]").click()
    donnees(page)
    page.locator("[data-field-card]").filter(has_text="Date (Trame)").locator("[data-act=field-edit]").click()
    page.locator("[data-preset='3m']").click()
    page.locator("[data-act=cancel]").click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    assert not sale(page)
    f = champs(texte(projet_serveur(page, pid)))[0]["field"]
    assert f["value"] == "2026-07-31" and f["dateRule"]["n"] == 1
    note("D5 modification date enregistrée, modification suivante annulée")

    assert page.locator(".dm-workspace-panel--selection").count() == 0
    editer(page)
    selectionner(page, 23, 30)
    donnees(page)
    page.wait_for_selector(".dm-tdp[data-context=text]")
    etape = page.locator(".dm-tdp").get_attribute("data-step")
    note(f"D6 volet Sélection fermé : étape reçue = {etape}")
    capture(page, "d6-cible-volet-ferme")
    assert etape == "catalog", etape
    choisir_serie(page, "ZZF01")
    assert "108,31" in resultat(page) and "31/08/2026" in resultat(page)
    capture(page, "d5-serie-dates")
    page.locator("[data-input=fmt-decimals]").fill("1")
    valider(page)
    el = texte(save(page, pid))
    trouvés = champs(el)
    assert len(trouvés) == 2 and len({x["field"]["fieldId"] for x in trouvés}) == 2
    date, serie = trouvés
    assert date["field"]["fieldId"] == date_id and date["field"]["value"] == "2026-07-31" and date["style"] == {"bold": True}
    assert serie["text"] == OBJ and serie["style"] == {"italic": True, "color": "#1F7A4D"}
    assert serie["field"]["value"] == 108.31 and serie["field"]["format"]["decimals"] == 1
    liaison = next(b for b in el["bindings"] if b["bindingId"] == serie["field"]["bindingId"])
    assert liaison["seriesId"] == "fixture_fonds|ZZF01 XX|NAV" and liaison["dateRule"] == {"kind": "report"}
    assert liaison["observation"] == {"requested": "2026-08-31", "observed": "2026-08-31"}
    assert ", le fonds réalise " in el["content"]["text"] and "2,18 %" in el["content"]["text"]
    note(f"D5 série : {liaison['seriesId']} valeur {serie['field']['value']} liaison {liaison['bindingId']}")
    serie_id, binding_id = serie["field"]["fieldId"], serie["field"]["bindingId"]
    page.locator(".dm-workspace-slide [data-dm-element-id=x0]").click()
    donnees(page)
    page.locator("[data-field-card]").filter(has_text="108.31").locator("[data-act=field-edit]").click()
    page.wait_for_selector(".dm-tdp[data-step=dates]")
    page.locator("[data-preset='1m']").click()
    assert "107,31" in resultat(page)
    valider(page)
    el = texte(save(page, pid))
    date, serie = champs(el)
    liaison = next(b for b in el["bindings"] if b["bindingId"] == binding_id)
    assert serie["field"]["fieldId"] == serie_id and serie["field"]["bindingId"] == binding_id
    assert serie["field"]["value"] == 107.31 and liaison["dateRule"] == {"kind": "offset", "n": 1, "unit": "months"}
    assert liaison["seriesId"] == "fixture_fonds|ZZF01 XX|NAV"
    assert liaison["observation"] == {"requested": "2026-07-31", "observed": "2026-07-31"}
    assert date["field"]["fieldId"] == date_id and date["field"]["value"] == "2026-07-31" and date["style"] == {"bold": True}
    assert serie["style"] == {"italic": True, "color": "#1F7A4D"}
    assert ", le fonds réalise " in el["content"]["text"] and "2,18 %" in el["content"]["text"]
    page.locator(".dm-workspace-slide [data-dm-element-id=x0]").click()
    donnees(page)
    page.locator("[data-field-card]").filter(has_text="107.31").locator("[data-act=field-edit]").click()
    page.locator("[data-preset='3m']").click()
    page.locator("[data-act=cancel]").click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    assert not sale(page)
    el = texte(projet_serveur(page, pid))
    assert champs(el)[1]["field"]["value"] == 107.31
    note("D5 champ financier modifié : 107.31, essai suivant annulé")
    snap = el
    page.locator(".dm-workspace-slide [data-dm-element-id=x0]").click()
    donnees(page)
    expect(page.locator("[data-field-card]")).to_have_count(2)
    capture(page, "d5-deux-cartes")
    page.locator("[data-field-card]").filter(has_text="107.31").locator("[data-act=field-delete]").click()
    page.locator("[data-act=field-confirm]").click()
    el = texte(save(page, pid))
    restants = champs(el)
    assert len(restants) == 1 and restants[0]["field"]["fieldId"] == date_id
    assert el["bindings"] == []
    assert "2,18 %" in el["content"]["text"]
    page.locator("[data-ref=btnUndo]").click()
    el = texte(save(page, pid))
    assert [x["field"]["fieldId"] for x in champs(el)] == [x["field"]["fieldId"] for x in champs(snap)]
    assert champs(el)[1]["field"]["value"] == 107.31 and champs(el)[1]["style"]["italic"] is True
    page.locator("[data-ref=btnRedo]").click()
    el = texte(save(page, pid))
    assert len(champs(el)) == 1
    page.locator("[data-ref=btnUndo]").click()
    final = save(page, pid)
    el = texte(final)
    assert len(champs(el)) == 2 and champs(el)[1]["field"]["value"] == 107.31
    page.reload()
    page.wait_for_selector("[data-dm-element-id=x0]")
    rechargé = texte(projet_serveur(page, pid))
    assert [x["field"]["fieldId"] for x in champs(rechargé)] == [x["field"]["fieldId"] for x in champs(el)]
    assert champs(rechargé)[0]["field"]["dateRule"] == {"kind": "offset", "n": 1, "unit": "months"}
    assert champs(rechargé)[1]["field"]["value"] == 107.31
    assert champs(rechargé)[1]["style"] == {"italic": True, "color": "#1F7A4D"}
    expect(inner(page)).to_contain_text("107,3")
    note("D5 deux champs, retrait, undo/redo, F5 : ok")


DESC_TEXTE = "Note historique du commentaire."


def test_d7_description_texte_simple(session):
    page, ouvrir = session
    pid = ouvrir()
    creer_texte(page, pid)
    page.evaluate("""async ([id, desc]) => {
      const p = await (await fetch('api/projets/'+id)).json();
      p.slides[0].elements[0].description = desc;
      const r = await fetch('api/projets/'+id, {method:'PUT', headers:{'Content-Type':'application/json'},
        body: JSON.stringify({projet:p, auteur:'Test', base:p.trame.revision})});
      if (!r.ok) throw new Error(await r.text());
    }""", [pid, DESC_TEXTE])
    page.reload()
    page.wait_for_selector("[data-dm-element-id=x0]")
    avant = texte(projet_serveur(page, pid))
    assert avant["description"] == DESC_TEXTE and avant["name"] == "Commentaire de gestion"
    page.locator(".dm-workspace-slide [data-dm-element-id=x0] .dm-workspace-text__inner").click()
    expect(page.locator(".dm-workspace-statusbar__sel")).to_contain_text("Commentaire de gestion")
    onglet(page, "Accueil")
    expect(ruban(page).get_by_role("button", name="Données", exact=True)).to_be_disabled()
    page.locator("[data-tab=ctx-text]").click()
    ruban(page).get_by_role("button", name="Nom et description", exact=True).click()
    dlg = fenetre(page)
    expect(dlg).to_be_visible()
    assert page.locator(".dm-tdp").count() == 0
    assert dlg.get_by_role("textbox", name="Nom").input_value() == "Commentaire de gestion"
    assert dlg.get_by_role("textbox", name="Description").input_value() == DESC_TEXTE
    dlg.get_by_role("textbox", name="Nom").fill("Autre nom")
    dlg.get_by_role("button", name="Annuler", exact=True).click()
    assert not sale(page) and texte(projet_serveur(page, pid))["content"] == avant["content"]
    page.locator("[data-tab=ctx-text]").click()
    ruban(page).get_by_role("button", name="Nom et description", exact=True).click()
    dlg = fenetre(page)
    dlg.get_by_role("textbox", name="Nom").fill("Commentaire renommé")
    dlg.get_by_role("textbox", name="Description").fill("Description modifiée du texte")
    dlg.get_by_role("button", name="Valider", exact=True).click()
    expect(fenetre(page)).to_have_count(0)
    assert page.locator(".dm-tdp").count() == 0
    page.locator("[data-ref=btnUndo]").click()
    assert not sale(page)
    assert texte(projet_serveur(page, pid))["description"] == DESC_TEXTE
    page.locator("[data-ref=btnRedo]").click()
    saved = texte(save(page, pid))
    assert saved["name"] == "Commentaire renommé" and saved["description"] == "Description modifiée du texte"
    assert saved["content"]["paragraphs"] == avant["content"]["paragraphs"]
    page.reload()
    page.wait_for_selector("[data-dm-element-id=x0]")
    relu = texte(projet_serveur(page, pid))
    assert relu["name"] == "Commentaire renommé" and relu["description"] == "Description modifiée du texte"
    assert relu["content"]["paragraphs"] == avant["content"]["paragraphs"]
    editer(page)
    selectionner(page, 3, 13)
    donnees(page)
    page.wait_for_selector(".dm-tdp[data-step=catalog]")
    page.locator(".dm-tdp-universe").first.click()
    page.get_by_role("button", name="Dates et format ›", exact=True).click()
    valider(page)
    assert len(champs(texte(save(page, pid)))) == 1
    page.locator(".dm-workspace-slide [data-dm-element-id=x0]").click()
    page.locator("[data-tab=ctx-text]").click()
    ruban(page).get_by_role("button", name="Nom et description", exact=True).click()
    page.wait_for_selector(".dm-tdp[data-step=grid]")
    assert fenetre(page).count() == 0
    note("D7 texte simple : fenêtre, annulation, F5 ; texte automatisé : Données")


def test_non_regression_d1_d2_d4_v131(session):
    page, ouvrir = session
    pid = ouvrir()
    ids = page.evaluate("""async ([id, png]) => {
      const U = DeckMaker.utils, p = await (await fetch('api/projets/'+id)).json();
      const tb = U.createElement('table'); tb.elementId = 'tb-v145'; tb.layout = {x:0.03,y:0.08,width:0.34,height:0.28,rotation:0};
      const tx = U.createElement('text'); tx.elementId = 'tx-v145'; tx.layout = {x:0.4,y:0.08,width:0.25,height:0.12,rotation:0};
      const ch = U.createElement('chart'); ch.elementId = 'ch-v145'; ch.layout = {x:0.03,y:0.45,width:0.4,height:0.4,rotation:0};
      const img = U.createElement('image'); img.elementId = 'im-v145'; img.description = 'Description image stable';
      img.content = {src: png, alt: 'Alt stable', fileName: 'a.png'}; img.layout = {x:0.68,y:0.08,width:0.14,height:0.18,rotation:0};
      const forme = U.createElement('shape'); forme.elementId = 'sh-v145'; forme.description = 'Description forme stable';
      forme.layout = {x:0.84,y:0.08,width:0.12,height:0.18,rotation:0};
      p.slides[0].elements = [tb, tx, ch, img, forme];
      const r = await fetch('api/projets/'+id,{method:'PUT',headers:{'Content-Type':'application/json'},
        body:JSON.stringify({projet:p,auteur:'Test',base:p.trame.revision})});
      if (!r.ok) throw new Error(await r.text());
      return {table:'tb-v145', text:'tx-v145', chart:'ch-v145', image:'im-v145', shape:'sh-v145'};
    }""", [pid, PNG])
    page.reload()
    page.wait_for_selector("[data-dm-element-id=ch-v145]")
    page.locator(".dm-workspace-slide [data-dm-element-id=ch-v145]").click()
    onglet(page, "Accueil")
    ruban(page).get_by_role("button", name="Personnaliser", exact=True).click()
    page.wait_for_selector(".dm-panel-customize")
    page.locator(".dm-workspace-slide [data-dm-element-id=im-v145]").click()
    page.wait_for_function("() => !document.querySelector('.dm-workspace-main--panel')")
    assert page.locator(".dm-tdp").count() == 0
    note("D1 image après Personnaliser : panneau fermé")

    volet(page)
    page.wait_for_selector(".dm-workspace-panel--selection")
    page.locator(".dm-workspace-slide [data-dm-element-id=sh-v145]").click()
    assert page.locator(".dm-workspace-panel--selection").is_visible()
    _, _, desc_img = lire_fenetre(page, ids["image"], "Format de l'image")
    fenetre(page).get_by_role("button", name="Annuler").click()
    _, _, desc_forme = lire_fenetre(page, ids["shape"], "Format de la forme")
    fenetre(page).get_by_role("button", name="Annuler").click()
    assert desc_img == "Description image stable" and desc_forme == "Description forme stable"
    assert page.locator(".dm-workspace-panel--selection").count() == 1 and not sale(page)
    note("D2 volet Sélection maintenu, descriptions strictement identiques")
    volet(page)

    page.locator(".dm-workspace-slide [data-dm-element-id=tb-v145]").click()
    donnees(page)
    page.wait_for_selector(".dm-tdp")
    page.locator(".dm-workspace-slide [data-dm-element-id=tx-v145]").click()
    page.wait_for_function("() => !document.querySelector('.dm-workspace-main--panel')")
    page.locator(".dm-workspace-slide [data-dm-element-id=tx-v145]").click(button="right")
    item = page.locator(".dm-workspace-menu button", has_text="Ouvrir Données")
    expect(item).to_be_disabled()
    page.keyboard.press("Escape")
    note("D4 texte simple : Données fermé et commande inactive")

    page.locator(".dm-workspace-slide [data-dm-element-id=tb-v145] td").first.click()
    donnees(page)
    page.wait_for_selector(".dm-tdp")
    page.locator(".dm-workspace-slide").click(position={"x": 4, "y": 4})
    page.wait_for_timeout(400)
    assert page.locator(".dm-workspace-main--panel").count() == 0
    note("V131 désélection : Données fermé")
