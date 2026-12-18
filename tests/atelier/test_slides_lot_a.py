"""T05.28 (lot A) — gestion des slides dans la vraie application Trame (Edge) : renommer, arrière-plan, sélection de
plusieurs slides, dupliquer / copier / coller / supprimer / déplacer un groupe, réutiliser des slides d'une autre
présentation. Contrat POC-2 inchangé (slide.name, slide.background).

Chaque fonction est vérifiée dans le rendu, dans le JSON enregistré sur le serveur, à l'annulation / au
rétablissement et après rechargement. Données synthétiques : séries fictives « ZZ… XX » du faux DataLoader
(test_panneau_donnees). Aucune donnée réelle.
"""
import base64
import copy
import json
import re

import pytest

from test_panneau_donnees import CELLULE, GRAPHE, trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import enregistrer

CREER = """async ([graphe, cellule, nom, taille]) => {
  const U = DeckMaker.utils;
  const cree = await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({nom, auteur: 'Test'})})).json();
  const p = await (await fetch('api/projets/' + cree.projectId)).json();
  if (taille) p.slideSize = taille;
  const s = ['A', 'B', 'C', 'D', 'E'].map((x, i) => ({slideId: 'sld-' + (i + 1), name: nom.slice(0, 3) + ' ' + x, background: '#FFFFFF', elements: []}));
  const tx = U.createElement('text');
  tx.layout = {x: 0.1, y: 0.1, width: 0.5, height: 0.2, rotation: 0};
  s[0].elements.push(tx);
  const ch = U.createElement('chart');
  ch.layout = {x: 0.05, y: 0.1, width: 0.5, height: 0.6, rotation: 0};
  Object.assign(ch.bindings[0], {label: 'Série graphe', seriesId: graphe, universeId: 'fixture_actions'});
  s[1].elements.push(ch);
  const tb = U.createElement('table');
  tb.layout = {x: 0.5, y: 0.1, width: 0.42, height: 0.4, rotation: 0};
  tb.bindings = [{bindingId: 'binding-cellule', role: 'cell', label: 'Cellule taux', seriesId: cellule, universeId: 'fixture_taux'}];
  tb.content.rows[0].cells.c2 = {value: 1.5, bindingId: 'binding-cellule'};
  s[2].elements.push(tb);
  const sh = U.createElement('shape');
  sh.locked = true;
  sh.name = 'Masque — bandeau';
  sh.layout = {x: 0, y: 0.9, width: 1, height: 0.1, rotation: 0};
  s[3].elements.push(sh);
  p.slides = s;
  const r = await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(await r.text());
  return p.projectId;
}"""
QUATRE_TIERS = {"aspectRatio": "4:3", "widthPt": 720, "heightPt": 540}


def creer(page, nom, taille=None):
    return page.evaluate(CREER, [GRAPHE, CELLULE, nom, taille])


@pytest.fixture
def banc(navigateur, trame):  # noqa: F811
    """(page, ids, ouvrir) : Workspace ouvert sur « Cible » ; « Source » (même format) et « Ancien 4:3 » existent aussi."""
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    ids = {"source": creer(page, "Source 16:9"), "quatre": creer(page, "Ancien 4:3", QUATRE_TIERS), "cible": creer(page, "Cible")}

    def ouvrir(cle):
        page.goto(f"{trame}/projets/{ids[cle]}")
        page.wait_for_selector(".dm-workspace-thumb")
        return page

    ouvrir("cible")
    yield page, ids, ouvrir
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


# -- aides ----------------------------------------------------------------------------------------------

def mini(page, i):
    return page.locator(".dm-workspace-thumbs__list .dm-workspace-thumb").nth(i)


def ordre(page):
    return page.eval_on_selector_all(".dm-workspace-thumbs__list .dm-workspace-thumb", "l => l.map(n => n.getAttribute('data-dm-slide-id'))")


def choisies(page):
    return page.eval_on_selector_all(".dm-workspace-thumbs__list .dm-workspace-thumb[aria-selected=true]", "l => l.map(n => n.getAttribute('data-dm-slide-id'))")


def active(page):
    return page.locator(".dm-workspace-thumb--active").get_attribute("data-dm-slide-id")


def serveur(page, pid):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)


def article(page, libelle):
    """Commande d'un menu ouvert, par son libellé exact (le nom accessible inclut aussi le raccourci)."""
    menu = page.locator(".dm-workspace-menu:not(.dm-anim-sortie)")
    return menu.locator(".dm-workspace-menu__item").filter(has=page.locator(".dm-workspace-menu__label", has_text=re.compile("^" + re.escape(libelle) + "$")))


def menu_slide(page, i, libelle):
    mini(page, i).click(button="right")
    article(page, libelle).click()


def dernier_toast(page):
    return page.locator(".dm-workspace-toast").last.inner_text()


def ruban(page, onglet):
    page.locator(".dm-workspace-ribbon").get_by_role("tab", name=onglet, exact=True).click()
    return page.locator(".dm-workspace-ribbon")


def annuler(page, touche="Control+z"):
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press(touche)


def identifiants(projet):
    """Tous les identifiants de slides, d'éléments et de liaisons (avec doublons éventuels)."""
    s = [d["slideId"] for d in projet["slides"]]
    e = [x["elementId"] for d in projet["slides"] for x in d["elements"]]
    b = [y["bindingId"] for d in projet["slides"] for x in d["elements"] for y in x["bindings"]]
    return s, e, b


def assert_uniques(projet):
    for liste in identifiants(projet):
        assert len(liste) == len(set(liste)), f"identifiant en double : {liste}"


def reliees(slide):
    return sorted((b["seriesId"], b["universeId"]) for e in slide["elements"] for b in e["bindings"] if b["seriesId"])


def sans_identites(slide):
    """Contenu d'une slide sans ses identifiants (pour comparer une copie à l'original)."""
    s = copy.deepcopy(slide)
    texte = json.dumps(s, sort_keys=True)
    ids = {s["slideId"]} | {e["elementId"] for e in s["elements"]} | {b["bindingId"] for e in s["elements"] for b in e["bindings"]}
    for i in sorted(ids, key=len, reverse=True):
        texte = texte.replace(json.dumps(i), '"ID"')
    return json.loads(texte)


def copie_systeme(page):
    """Événement « copy » natif sur la miniature active : HTML que recevrait le presse-papiers Windows."""
    return page.evaluate("""() => { const dt = new DataTransfer(); const t = document.querySelector('.dm-workspace-thumb--active');
        t.focus(); t.dispatchEvent(new ClipboardEvent('copy', { clipboardData: dt, bubbles: true, cancelable: true }));
        return { html: dt.getData('text/html'), text: dt.getData('text/plain') }; }""")


def coller_systeme(page, html, texte="x"):
    page.evaluate("""a => { const dt = new DataTransfer(); dt.setData('text/html', a[0]); dt.setData('text/plain', a[1]);
        const t = document.querySelector('.dm-workspace-thumb--active'); t.focus();
        t.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })); }""", [html, texte])


def charge(html):
    m = re.search(r'data-deckmaker-slides="([A-Za-z0-9+/=]+)"', html)
    assert m, html[:200]
    return json.loads(base64.b64decode(m.group(1)).decode("utf-8"))


def html_de(p):
    return '<div data-deckmaker-slides="' + base64.b64encode(json.dumps(p).encode("utf-8")).decode("ascii") + '"><p>x</p></div>'


# -- A. renommer -------------------------------------------------------------------------------------------

def champ_dialogue(page):
    return page.locator(".dm-workspace-overlay:not(.dm-anim-sortie) #dm-workspace-dialog-input")   # pas le dialogue qui se ferme


def test_renommer_par_le_menu_et_f2_persistance_et_annulation(banc):
    page, ids, ouvrir = banc
    menu_slide(page, 1, "Renommer la slide…")
    champ = champ_dialogue(page)
    assert champ.input_value() == "Cib B" and champ.get_attribute("maxlength") == "120"
    champ.fill("  Synthèse \t  marché  ")                 # espaces et tabulation réduits
    champ.press("Enter")
    assert "Synthèse marché" in mini(page, 1).get_attribute("title")
    assert "Synthèse marché" in page.locator(".dm-workspace-statusbar__item").first.get_attribute("title")
    enregistrer(page)
    assert serveur(page, ids["cible"])["slides"][1]["name"] == "Synthèse marché"
    annuler(page)                                          # un seul pas
    assert "Cib B" in mini(page, 1).get_attribute("title")
    annuler(page, "Control+y")
    assert "Synthèse marché" in mini(page, 1).get_attribute("title")
    # F2 dans les miniatures, champ vidé : le nom est retiré (null), Échap annule sans rien changer
    mini(page, 2).click()
    page.keyboard.press("F2")
    champ_dialogue(page).press("Escape")
    assert "Cib C" in mini(page, 2).get_attribute("title")
    mini(page, 2).click()
    page.keyboard.press("F2")
    champ_dialogue(page).fill("   ")
    page.locator(".dm-workspace-overlay:not(.dm-anim-sortie) .dm-workspace-dialog").get_by_role("button", name="Renommer", exact=True).click()
    assert "retiré" in dernier_toast(page)
    enregistrer(page)
    page.reload()
    page.wait_for_selector(".dm-workspace-thumb")
    noms = [d["name"] for d in serveur(page, ids["cible"])["slides"]]
    assert noms[:3] == ["Cib A", "Synthèse marché", None]
    assert "Synthèse marché" in mini(page, 1).get_attribute("title")
    # règles du nom (module pur) : 120 caractères au plus, caractères de contrôle remplacés
    r = page.evaluate("() => { const S = DeckMaker.workspace.slideOps; return [S.normalizeName('x'.repeat(121)), S.normalizeName('a' + String.fromCharCode(7) + 'b'), S.normalizeName(null)]; }")
    assert r[0]["ok"] is False and "120" in r[0]["message"]
    assert r[1] == {"ok": True, "value": "a b"} and r[2] == {"ok": True, "value": None}


# -- B. arrière-plan ---------------------------------------------------------------------------------------

def fond_canvas(page):
    return page.locator(".dm-workspace-slide > .dm-workspace-slide-content").evaluate("n => n.style.background")


def test_arriere_plan_palette_partagee_liaisons_intactes_et_appliquer_a_tout(banc):
    page, ids, ouvrir = banc
    avant = serveur(page, ids["cible"])
    mini(page, 1).click()
    ruban(page, "Insertion").get_by_role("button", name="Arrière-plan de la slide", exact=True).click()
    palette = page.locator(".dm-palette")
    assert palette.get_attribute("aria-label") == "Arrière-plan de la slide"
    palette.locator(".dm-palette__sw[data-color='#F2F4F7']").first.click()
    assert fond_canvas(page).startswith("rgb(242, 244, 247)")
    enregistrer(page)
    apres = serveur(page, ids["cible"])
    assert apres["slides"][1]["background"] == "#F2F4F7" and apres["slides"][0]["background"] == "#FFFFFF"
    assert apres["slides"][1]["elements"] == avant["slides"][1]["elements"], "éléments et liaisons intacts"
    annuler(page)
    assert fond_canvas(page).startswith("rgb(255, 255, 255)")
    annuler(page, "Control+y")
    # « Appliquer ce fond à toutes les slides » : une seule annulation pour les 5 slides
    menu_slide(page, 1, "Appliquer ce fond à toutes les slides")
    enregistrer(page)
    assert {d["background"] for d in serveur(page, ids["cible"])["slides"]} == {"#F2F4F7"}
    annuler(page)
    enregistrer(page)
    fonds = [d["background"] for d in serveur(page, ids["cible"])["slides"]]
    assert fonds == ["#FFFFFF", "#F2F4F7", "#FFFFFF", "#FFFFFF", "#FFFFFF"]
    # couleur personnalisée sur deux slides sélectionnées, puis rechargement
    mini(page, 3).click()
    mini(page, 4).click(modifiers=["Control"])
    ruban(page, "Insertion").get_by_role("button", name="Arrière-plan de la slide", exact=True).click()
    assert page.locator(".dm-palette").get_attribute("aria-label") == "Arrière-plan des 2 slides"
    page.locator(".dm-palette").get_by_role("button", name="Autres couleurs…", exact=True).click()
    page.locator(".dm-palette__hex").fill("1d4274")
    page.locator(".dm-palette__hex").press("Enter")
    enregistrer(page)
    page.reload()
    page.wait_for_selector(".dm-workspace-thumb")
    fonds = [d["background"] for d in serveur(page, ids["cible"])["slides"]]
    assert fonds == ["#FFFFFF", "#F2F4F7", "#FFFFFF", "#1D4274", "#1D4274"]
    assert reliees(serveur(page, ids["cible"])["slides"][1]) == reliees(avant["slides"][1])


# -- C. sélection de plusieurs slides ----------------------------------------------------------------------

def test_ctrl_et_maj_clic_indication_visuelle_et_slide_active(banc):
    page, ids, ouvrir = banc
    mini(page, 0).click()
    mini(page, 2).click(modifiers=["Control"])
    assert choisies(page) == ["sld-1", "sld-3"] and active(page) == "sld-3"
    assert mini(page, 0).get_attribute("class").count("dm-workspace-thumb--selected") == 1
    assert "2 sélectionnées" in page.locator(".dm-workspace-thumbs__count").inner_text()
    assert "2 slides sélectionnées" in page.locator(".dm-workspace-statusbar__item").first.inner_text()
    assert page.locator(".dm-workspace-thumbs__list").get_attribute("aria-multiselectable") == "true"
    mini(page, 4).click(modifiers=["Shift"])                 # plage depuis la dernière slide cliquée (3)
    assert choisies(page) == ["sld-3", "sld-4", "sld-5"] and active(page) == "sld-5"
    mini(page, 3).click(modifiers=["Control"])               # retrait d'une slide de la plage
    assert choisies(page) == ["sld-3", "sld-5"]
    mini(page, 4).click(modifiers=["Control"])               # retrait de la slide active : la dernière restante devient active
    assert choisies(page) == ["sld-3"] and active(page) == "sld-3"
    mini(page, 2).click(modifiers=["Control"])               # la dernière slide sélectionnée reste sélectionnée
    assert choisies(page) == ["sld-3"]
    page.keyboard.press("Shift+ArrowDown")                   # Maj + flèches : plage au clavier
    page.keyboard.press("Shift+ArrowDown")
    assert choisies(page) == ["sld-3", "sld-4", "sld-5"]
    page.keyboard.press("Escape")                            # Échap : la slide active seule
    assert choisies(page) == ["sld-5"]
    page.keyboard.press("Control+a")                         # Ctrl+A dans les miniatures : toutes les slides
    assert choisies(page) == ["sld-1", "sld-2", "sld-3", "sld-4", "sld-5"]
    mini(page, 1).click()                                    # clic simple : une seule slide
    assert choisies(page) == ["sld-2"] and "sélectionnées" not in page.locator(".dm-workspace-thumbs__count").inner_text()
    mini(page, 0).click(modifiers=["Control"])               # changement de slide hors miniatures : une seule slide
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("PageDown")
    assert len(choisies(page)) == 1


def test_selection_des_slides_sans_effet_sur_les_objets_ni_les_raccourcis_de_la_slide(banc):
    page, ids, ouvrir = banc
    mini(page, 0).click()
    mini(page, 1).click(modifiers=["Control"])               # slides 1 et 2, slide 2 active (graphique)
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+a")                         # sur la slide : les objets, pas les slides
    assert choisies(page) == ["sld-1", "sld-2"]
    page.keyboard.press("Control+d")                         # duplique l'objet, pas les slides
    assert len(ordre(page)) == 5
    enregistrer(page)
    assert len(serveur(page, ids["cible"])["slides"][1]["elements"]) == 2
    page.keyboard.press("Delete")                            # supprime l'objet, pas les slides
    assert len(ordre(page)) == 5


# -- D. dupliquer, copier, coller, supprimer, déplacer --------------------------------------------------------

def test_dupliquer_plusieurs_slides_ordre_identifiants_liaisons_et_annulation(banc):
    page, ids, ouvrir = banc
    avant = serveur(page, ids["cible"])
    mini(page, 2).click()
    mini(page, 1).click(modifiers=["Control"])               # ordre de clic inversé : l'ordre de la présentation compte
    page.keyboard.press("Control+d")
    o = ordre(page)
    assert len(o) == 7 and o[:3] == ["sld-1", "sld-2", "sld-3"] and o[5:] == ["sld-4", "sld-5"]
    assert choisies(page) == o[3:5], "les copies sont sélectionnées"
    enregistrer(page)
    p = serveur(page, ids["cible"])
    assert_uniques(p)
    assert sans_identites(p["slides"][3]) == sans_identites(avant["slides"][1])
    assert sans_identites(p["slides"][4]) == sans_identites(avant["slides"][2])
    assert reliees(p["slides"][3]) == [(GRAPHE, "fixture_actions")] and reliees(p["slides"][4]) == [(CELLULE, "fixture_taux")]
    assert p["slides"][1] == avant["slides"][1] and p["slides"][2] == avant["slides"][2], "originaux inchangés"
    annuler(page)                                            # une seule annulation pour les deux copies
    assert ordre(page) == ["sld-1", "sld-2", "sld-3", "sld-4", "sld-5"]
    annuler(page, "Control+y")
    assert len(ordre(page)) == 7
    page.reload()
    page.wait_for_selector(".dm-workspace-thumb")
    assert len(ordre(page)) == 7


def test_copier_coller_de_slides_dans_la_presentation(banc):
    page, ids, ouvrir = banc
    mini(page, 2).click()
    mini(page, 0).click(modifiers=["Control"])
    page.keyboard.press("Control+c")
    assert "2 slides copiées" in dernier_toast(page)
    mini(page, 4).click()
    page.keyboard.press("Control+v")
    o = ordre(page)
    assert len(o) == 7 and o[:5] == ["sld-1", "sld-2", "sld-3", "sld-4", "sld-5"]
    enregistrer(page)
    p = serveur(page, ids["cible"])
    assert_uniques(p)
    assert [d["name"] for d in p["slides"][5:]] == ["Cib A", "Cib C"], "ordre de la présentation conservé"
    assert reliees(p["slides"][6]) == [(CELLULE, "fixture_taux")]
    annuler(page)
    assert len(ordre(page)) == 5
    # menu de slide : Copier puis Coller
    menu_slide(page, 3, "Copier la slide")
    menu_slide(page, 0, "Coller")
    enregistrer(page)
    p = serveur(page, ids["cible"])
    assert [d["name"] for d in p["slides"]][:2] == ["Cib A", "Cib D"]
    assert p["slides"][1]["elements"][0]["locked"] is True, "élément verrouillé copié tel quel"


def test_copier_coller_entre_presentations_liaisons_verifiees(banc):
    page, ids, ouvrir = banc
    ouvrir("source")
    mini(page, 1).click()
    mini(page, 2).click(modifiers=["Shift"])
    presse = copie_systeme(page)
    assert "Slide 2 — Sou B" in presse["text"] and charge(presse["html"])["slideSize"]["widthPt"] == 960
    ouvrir("cible")
    mini(page, 0).click()
    coller_systeme(page, presse["html"])
    assert "2 liaison(s) aux données conservée(s) après vérification" in dernier_toast(page)
    o = ordre(page)
    assert len(o) == 7 and o[0] == "sld-1" and o[3:] == ["sld-2", "sld-3", "sld-4", "sld-5"]
    enregistrer(page)                                        # validation serveur (HTTP 200 exigé)
    p = serveur(page, ids["cible"])
    assert_uniques(p)
    assert [d["name"] for d in p["slides"][1:3]] == ["Sou B", "Sou C"]
    assert reliees(p["slides"][1]) == [(GRAPHE, "fixture_actions")] and reliees(p["slides"][2]) == [(CELLULE, "fixture_taux")]
    source = serveur(page, ids["source"])
    collees = {"slides": p["slides"][1:3]}
    for a, b in zip(identifiants(source), identifiants(collees)):
        assert not set(a) & set(b), "aucun identifiant repris de la source"


def test_refus_des_transferts_non_verifiables(banc):
    page, ids, ouvrir = banc
    ouvrir("source")
    mini(page, 1).click()
    base = charge(copie_systeme(page)["html"])
    ouvrir("cible")

    def essai(p, attendu):
        avant = ordre(page)
        coller_systeme(page, html_de(p))
        assert attendu in dernier_toast(page), dernier_toast(page)
        assert ordre(page) == avant, "rien n'est inséré"

    autre = copy.deepcopy(base)
    autre["source"]["key"] = "http://autre-instance:9999"
    essai(autre, "autre instance Trame")
    univers = copy.deepcopy(base)
    univers["slides"][0]["elements"][0]["bindings"][0]["universeId"] = "fixture_taux"
    essai(univers, "univers incohérent")
    inconnue = copy.deepcopy(base)
    inconnue["slides"][0]["elements"][0]["bindings"][0]["seriesId"] = "serie-inconnue"
    essai(inconnue, "inconnue du DataLoader")
    moitie = copy.deepcopy(base)
    moitie["slides"][0]["elements"][0]["bindings"][0]["universeId"] = None
    essai(moitie, "incomplète")
    format_ = copy.deepcopy(base)
    format_["slideSize"] = QUATRE_TIERS
    essai(format_, "Format de slide incompatible")
    version = copy.deepcopy(base)
    version["schemaVersion"] = "poc-9"
    essai(version, "autre version du modèle")
    # sans liaison reliée, une slide d'une autre instance est acceptée ; couleurs et images douteuses écartées
    libre = copy.deepcopy(base)
    libre["source"]["key"] = "http://autre-instance:9999"
    for b in libre["slides"][0]["elements"][0]["bindings"]:
        b["seriesId"] = b["universeId"] = None
    libre["slides"][0]["background"] = "red; background-image: url(https://exemple.invalid/x.png)"
    image =page.evaluate("() => { const e = DeckMaker.utils.createElement('image'); e.content.src = 'javascript:alert(1)'; return e; }")
    libre["slides"][0]["elements"] = [libre["slides"][0]["elements"][0], image]
    coller_systeme(page, html_de(libre))
    t = dernier_toast(page)
    assert "Slide insérée" in t and "image(s) d'adresse externe non reprise(s)" in t and "couleur(s) non valide(s)" in t
    enregistrer(page)
    p = serveur(page, ids["cible"])
    nouvelle = p["slides"][1]
    assert nouvelle["background"] is None and nouvelle["elements"][1]["content"]["src"] is None and not reliees(nouvelle)


def test_supprimer_un_groupe_toutes_les_slides_et_annuler(banc):
    page, ids, ouvrir = banc
    mini(page, 1).click()
    mini(page, 2).click(modifiers=["Shift"])
    page.keyboard.press("Delete")
    dialogue = page.locator(".dm-workspace-overlay:not(.dm-anim-sortie) .dm-workspace-dialog")   # pas le dialogue qui se ferme
    texte = dialogue.inner_text()
    assert "Supprimer 2 slides ?" in texte and "(n° 2, 3)" in texte and "2 liaison(s) aux données" in texte
    dialogue.get_by_role("button", name="Supprimer", exact=True).click()
    assert ordre(page) == ["sld-1", "sld-4", "sld-5"] and active(page) == "sld-4"
    annuler(page)
    assert ordre(page) == ["sld-1", "sld-2", "sld-3", "sld-4", "sld-5"]
    mini(page, 0).click()
    page.keyboard.press("Control+a")
    page.keyboard.press("Delete")
    dialogue = page.locator(".dm-workspace-overlay:not(.dm-anim-sortie) .dm-workspace-dialog")
    assert "Ce sont toutes les slides" in dialogue.inner_text()
    dialogue.get_by_role("button", name="Supprimer", exact=True).click()
    assert len(ordre(page)) == 1 and ordre(page)[0] not in ("sld-1", "sld-2", "sld-3", "sld-4", "sld-5")
    enregistrer(page)
    p = serveur(page, ids["cible"])
    assert len(p["slides"]) == 1 and p["slides"][0]["elements"] == []
    annuler(page)
    assert ordre(page) == ["sld-1", "sld-2", "sld-3", "sld-4", "sld-5"]
    # suppression annulée par Échap : rien ne change
    mini(page, 4).click()
    page.keyboard.press("Delete")
    page.keyboard.press("Escape")
    assert len(ordre(page)) == 5


def test_deplacer_un_groupe_clavier_menu_et_glisser_deposer(banc):
    page, ids, ouvrir = banc
    mini(page, 0).click()
    mini(page, 1).click(modifiers=["Shift"])
    page.keyboard.press("Alt+ArrowDown")
    assert ordre(page) == ["sld-3", "sld-1", "sld-2", "sld-4", "sld-5"] and choisies(page) == ["sld-1", "sld-2"]
    page.keyboard.press("Alt+ArrowUp")
    page.keyboard.press("Alt+ArrowUp")                       # déjà en tête : sans effet
    assert ordre(page) == ["sld-1", "sld-2", "sld-3", "sld-4", "sld-5"]
    mini(page, 0).click(button="right")
    assert article(page, "Monter").is_disabled()
    page.keyboard.press("Escape")
    menu_slide(page, 1, "Descendre")
    assert ordre(page) == ["sld-3", "sld-1", "sld-2", "sld-4", "sld-5"]
    annuler(page)
    assert ordre(page) == ["sld-1", "sld-2", "sld-3", "sld-4", "sld-5"]
    # glisser-déposer du groupe (slides 1 et 3) après la slide 5
    mini(page, 0).click()
    mini(page, 2).click(modifiers=["Control"])
    mini(page, 2).drag_to(mini(page, 4), target_position={"x": 40, "y": 70})
    assert ordre(page) == ["sld-2", "sld-4", "sld-5", "sld-1", "sld-3"]
    enregistrer(page)
    assert [d["slideId"] for d in serveur(page, ids["cible"])["slides"]] == ["sld-2", "sld-4", "sld-5", "sld-1", "sld-3"]


# -- E. réutiliser des slides d'une autre présentation -----------------------------------------------------------

def test_reutiliser_des_slides_meme_format_et_refus_4_3(banc):
    page, ids, ouvrir = banc
    mini(page, 0).click()
    ruban(page, "Insertion").get_by_role("button", name="Réutiliser des slides", exact=True).click()
    dlg = page.locator(".dm-slide-reuse")
    choix = dlg.locator("select")
    page.wait_for_function("document.querySelector('.dm-slide-reuse select') && !document.querySelector('.dm-slide-reuse select').disabled")
    valeurs = choix.locator("option").evaluate_all("l => l.map(o => o.value)")
    assert ids["source"] in valeurs and ids["quatre"] in valeurs and ids["cible"] not in valeurs, "la présentation ouverte n'est pas proposée"
    choix.select_option(value=ids["quatre"])
    statut = dlg.locator(".dm-slide-reuse__status")
    statut.filter(has_text="incompatible").wait_for()
    assert "4:3 (720 × 540 pt)" in statut.inner_text() and "16:9 (960 × 540 pt)" in statut.inner_text()
    assert dlg.locator(".dm-slide-reuse__item").count() == 0 and dlg.get_by_role("button", name=re.compile("^Insérer")).is_disabled()
    choix.select_option(value=ids["source"])
    dlg.locator(".dm-slide-reuse__item").first.wait_for()
    assert dlg.locator(".dm-slide-reuse__item").count() == 5
    dlg.locator(".dm-slide-reuse__item input").nth(2).check()
    dlg.locator(".dm-slide-reuse__item input").nth(1).check()
    dlg.get_by_role("button", name="Insérer 2 slides").click()
    assert dlg.count() == 0
    assert "2 slides insérées en position 2 à 3" in dernier_toast(page)
    enregistrer(page)
    p = serveur(page, ids["cible"])
    assert_uniques(p)
    assert [d["name"] for d in p["slides"]] == ["Cib A", "Sou B", "Sou C", "Cib B", "Cib C", "Cib D", "Cib E"]
    assert reliees(p["slides"][1]) == [(GRAPHE, "fixture_actions")]
    annuler(page)                                            # une seule annulation
    assert len(ordre(page)) == 5
    # Échap : fermeture sans rien modifier
    ruban(page, "Insertion").get_by_role("button", name="Réutiliser des slides", exact=True).click()
    page.locator(".dm-slide-reuse").wait_for()
    page.keyboard.press("Escape")
    assert page.locator(".dm-slide-reuse").count() == 0 and len(ordre(page)) == 5


# -- non-régression des raccourcis ----------------------------------------------------------------------------------

def test_raccourcis_existants_inchanges(banc):
    page, ids, ouvrir = banc
    mini(page, 0).click()
    page.keyboard.press("Control+m")                         # nouvelle slide après la slide active
    assert len(ordre(page)) == 6 and choisies(page) == [ordre(page)[1]]
    mini(page, 0).click()
    page.keyboard.press("ArrowDown")                          # flèches : une slide à la fois
    assert choisies(page) == [ordre(page)[1]]
    # sur la slide : Ctrl+C copie l'objet (pas les slides), Suppr supprime l'objet
    mini(page, 2).click()
    page.locator(".dm-workspace-slide .dm-workspace-el").first.click()
    page.keyboard.press("Control+c")
    assert "Élément copié" in dernier_toast(page)
    page.keyboard.press("Control+v")
    assert "collé" in dernier_toast(page).lower() and len(ordre(page)) == 6
    page.keyboard.press("Delete")
    assert len(ordre(page)) == 6
