"""Double collage (recette phase 3) — un Ctrl+V = exactement un nouveau tableau, vraie application (Edge).

Cause : Ctrl+V armait un collage de repli au tour suivant ; quand l'événement natif « paste » du même geste arrivait après
ce tour (Edge avec contrôle du presse-papiers), le repli ET l'événement collaient : 1 original + 2 copies. Le test
reproduit ce retard de façon déterministe : un seul keydown Ctrl+V, puis l'événement paste du même geste, immédiat ou
retardé.
1. Cellule, plage, tableau entier : +1 tableau par geste, paste immédiat ou retardé, et au vrai clavier.
2. Deux collages volontaires, source intacte, fusion et liaison gardées, Annuler / Rétablir d'un seul collage,
   enregistrement et rechargement ; menu « Coller », Ctrl+Maj+V et collage spécial (Ctrl+Alt+V) toujours actifs.
"""
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_personnalisation import annuler, enregistrer, noeud
from test_task07_avance import atelier, el_serveur, serveur, td  # noqa: F401
from test_tableaux_excel import bouton, onglet

CAPTURE = "() => { window.__html = null; window.addEventListener('copy', e => { window.__html = e.clipboardData.getData('text/html'); }); }"
TABLEAUX = "() => [...document.querySelectorAll('.dm-workspace-slide .dm-workspace-el--table')].map(n => n.getAttribute('data-dm-element-id'))"
GESTE = """async retard => {   // UN geste Ctrl+V ; son événement paste arrive tout de suite ou après le tour suivant
  document.body.focus();
  document.dispatchEvent(new KeyboardEvent('keydown', {key: 'v', ctrlKey: true, bubbles: true, cancelable: true}));
  const coller = () => { const dt = new DataTransfer(); dt.setData('text/html', window.__html); dt.setData('text/plain', 'x');
    document.body.dispatchEvent(new ClipboardEvent('paste', {clipboardData: dt, bubbles: true, cancelable: true})); };
  if (retard === null) coller(); else await new Promise(r => setTimeout(() => { coller(); r(); }, retard));
  await new Promise(r => setTimeout(r, 50));
}"""


def copier(page, geste):
    geste()
    page.keyboard.press("Control+c")
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})


def nombre(page):
    return len(page.evaluate(TABLEAUX))


def test_un_ctrl_v_un_tableau_cellule_plage_tableau_entier(atelier):
    page, pid = atelier
    page.evaluate(CAPTURE)
    gestes = (("cellule", lambda: td(page, "r1", "c1").click()),
              ("plage", lambda: (td(page, "r1", "c1").click(), td(page, "r2", "c2").click(modifiers=["Shift"]))),
              ("tableau entier", lambda: (td(page, "r1", "c1").click(), td(page, "r1", "c1").click(modifiers=["Alt"]))))
    initial = nombre(page)
    faits = []
    for nom, geste in gestes:
        copier(page, geste)
        assert page.evaluate("window.__html") and "deckmaker" in page.evaluate("window.__html").lower(), nom
        for retard in (None, 5, 60):                                         # immédiat, juste après le tour, bien plus tard
            avant = nombre(page)
            page.evaluate(GESTE, retard)
            assert nombre(page) == avant + 1, f"{nom}, paste retardé de {retard} ms : {nombre(page) - avant} tableau(x)"
        avant = nombre(page)
        page.keyboard.press("Control+v")                                     # vrai clavier
        page.wait_for_timeout(300)
        assert nombre(page) == avant + 1, f"{nom}, clavier"
        faits.append(nom)
        # Correctif du SCÉNARIO (Phase 8, intégration) : les 4 copies de ce geste se posent sur le tableau d'origine et
        # recouvraient la cellule r1/c1 que le geste suivant doit cliquer. On les retire par Annuler (un Ctrl+Z = un
        # collage, vérifié dans le test suivant), puis on contrôle le retour à l'état initial avant le geste suivant.
        page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
        for _ in range(4):
            page.keyboard.press("Control+z")
        page.wait_for_function(f"() => ({TABLEAUX})().length === {initial}")
        assert nombre(page) == initial, f"{nom} : retour à l'état initial avant le geste suivant"
    assert faits == ["cellule", "plage", "tableau entier"]                   # les trois scénarios ont réellement tourné


def test_deux_collages_source_intacte_annuler_recharger_et_autres_chemins(atelier):
    page, pid = atelier
    td(page, "r3", "c1").click()                                             # fusion (liaisons libres, option B)
    td(page, "r3", "c3").click(modifiers=["Shift"])
    onglet(page, "Disposition")
    bouton(page, "Fusionner les cellules").click()
    enregistrer(page)
    source = el_serveur(page, pid, "el-tab")
    copier(page, lambda: (td(page, "r1", "c1").click(), td(page, "r3", "c1").click(modifiers=["Shift"])))   # plage avec fusion
    ids0 = page.evaluate(TABLEAUX)
    page.keyboard.press("Control+v")
    page.wait_for_timeout(300)
    page.keyboard.press("Control+v")                                         # second collage VOLONTAIRE
    page.wait_for_timeout(300)
    ids = page.evaluate(TABLEAUX)
    assert len(ids) == len(ids0) + 2
    enregistrer(page)
    p = serveur(page, pid)
    nouveaux = [e for e in p["slides"][0]["elements"] if e["elementId"] in ids and e["elementId"] not in ids0]
    assert len(nouveaux) == 2 and nouveaux[0]["elementId"] != nouveaux[1]["elementId"]
    for e in nouveaux:
        assert [[c["value"] for c in r["cells"].values()] for r in e["content"]["rows"]] == \
            [[c["value"] for c in r["cells"].values()] for r in source["content"]["rows"] if r["rowKey"] != "r0"], "valeurs de la plage"
        assert e["content"]["merges"] == source["content"]["merges"] and e["style"]["columnStyles"] == source["style"]["columnStyles"]
        assert [b["seriesId"] for b in e["bindings"] if b["seriesId"]] == [b["seriesId"] for b in source["bindings"] if b["seriesId"]]
        assert not {b["bindingId"] for b in e["bindings"]} & {b["bindingId"] for b in source["bindings"]}, "copie indépendante"
    assert el_serveur(page, pid, "el-tab") == source, "tableau source inchangé"
    annuler(page)                                                            # un Ctrl+Z = le dernier collage seul
    assert len(page.evaluate(TABLEAUX)) == len(ids0) + 1
    annuler(page, "Control+y")
    assert len(page.evaluate(TABLEAUX)) == len(ids0) + 2
    enregistrer(page)
    page.reload()
    page.wait_for_selector("[data-dm-element-id='el-tab']")
    assert sorted(page.evaluate(TABLEAUX)) == sorted(ids)
    # autres chemins : menu contextuel « Coller » (+1), Ctrl+Maj+V (texte seul, +1 zone), Ctrl+Alt+V (collage spécial)
    copier(page, lambda: td(page, "r1", "c1").click())
    avant = nombre(page)
    page.locator(".dm-workspace-slide").click(button="right", position={"x": 20, "y": 500})
    page.locator(".dm-workspace-menu:not(.dm-anim-sortie)").get_by_role("menuitem", name="Coller").first.click()
    page.wait_for_timeout(400)
    assert nombre(page) == avant + 1, "menu contextuel : un seul tableau"
    textes = page.locator(".dm-workspace-slide .dm-workspace-el--text").count()
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+Shift+v")
    page.wait_for_timeout(300)
    assert page.locator(".dm-workspace-slide .dm-workspace-el--text").count() == textes + 1 and nombre(page) == avant + 1
    page.keyboard.press("Control+Alt+v")                                     # aucun événement natif : le repli ouvre le choix
    page.get_by_role("dialog", name="Collage spécial").wait_for()
