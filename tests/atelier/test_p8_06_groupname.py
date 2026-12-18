"""P8-06 clôture (O2) — contrat du nom de groupe `groupName`, facultatif et porté par chaque membre.

Règle identique dans contrats.js (validGroupName, validateProject) et trame/projets.py (erreurs) :
null ou absent = pas de nom ; sinon texte non vide de 1 à 120 points de code, sans caractère de contrôle C0/C1 ni BOM ;
uniquement sur un membre de groupe ; même nom sur tous les membres ou sur aucun (jamais choisi au hasard).
"""
import copy
import json
import os

os.environ.setdefault("TRAME_EXPORT_PPTX", "1")

from test_panneau_donnees import trame  # noqa: F401
from test_selection_alignement import atelier, els_serveur, enregistrer, selection, vider, volet  # noqa: F401
from test_personnalisation import noeud
from test_task07_avance import serveur
from test_p8_02_multiobjets import exporter
from trame import projets

NOM = 'Nom <spécial> & "guillemets" é'


def groupe(model, noms):
    """shape-a et shape-b (contigus) en un groupe ; noms : valeurs de groupName (… = clé absente)."""
    m = copy.deepcopy(model)
    els = {e["elementId"]: e for e in m["slides"][0]["elements"]}
    for i, n in zip(("shape-a", "shape-b"), noms):
        els[i]["groupId"] = "grp-nom"
        els[i].pop("groupName", None)
        if n is not ...:
            els[i]["groupName"] = n
    return m, els


def test_p8_06_contrat_groupname_parite_ancien_projet_copie_dissociation_export(atelier):
    page, pid = atelier
    model = serveur(page, pid)

    # 1. Parité navigateur / serveur sur les cas limites
    cas = {
        "sans_nom": ((..., ...), True), "null": ((None, None), True), "identique_speciaux": ((NOM, NOM), True),
        "emoji_120": (("😀" * 120,) * 2, True), "different": (("A", "B"), False), "partiel": (("A", ...), False),
        "vide": (("", ""), False), "blanc": (("   ", "   "), False), "trop_long": (("x" * 121,) * 2, False),
        "saut_ligne": (("a\nb",) * 2, False), "c1": (("\x85",) * 2, False), "bom": (("﻿",) * 2, False),
        "nombre": ((12, 12), False), "liste": ((["a"], ["a"]), False),
    }
    for nom, (noms, attendu) in cas.items():
        m, _ = groupe(model, noms)
        js = page.evaluate("p => DeckMaker.utils.validateProject(p).ok", m)
        py = not projets.erreurs(m)
        assert js == py == attendu, (nom, js, py)
    m, els = groupe(model, (..., ...))
    els["shape-c"]["groupName"] = "Orphelin"                               # nom sans groupe
    assert page.evaluate("p => DeckMaker.utils.validateProject(p).ok", m) is False and projets.erreurs(m)

    # 2. Refus explicite côté serveur : projet inchangé
    m, _ = groupe(model, ("A", "B"))
    r = page.request.put(page.url.split("/projets/")[0] + "/api/projets/" + pid, data={"projet": m, "base": model["trame"]["revision"], "auteur": "Test"})
    assert r.status == 422 and "groupName" in r.text()
    assert serveur(page, pid)["slides"] == model["slides"]

    # 3. Ancien projet : groupe sans groupName → chargé tel quel, libellé « Groupe 1 »
    m, _ = groupe(model, (..., ...))
    r = page.request.put(page.url.split("/projets/")[0] + "/api/projets/" + pid, data={"projet": m, "base": model["trame"]["revision"], "auteur": "Test"})
    assert r.ok, r.text()[:300]
    page.reload()
    page.wait_for_selector("[data-dm-element-id='shape-dessus']")
    pane, _ = volet(page)
    row = pane.locator(".dm-selpane__item--group")
    assert row.locator(".dm-selpane__name").inner_text() == "Groupe 1"
    assert not any("groupName" in e for e in serveur(page, pid)["slides"][0]["elements"])

    # 4. Renommer (caractères spéciaux affichés tels quels, sans HTML) ; nom refusé sans perte
    row.click()
    row.locator(".dm-selpane__name").dblclick()
    champ = pane.locator(".dm-selpane__rename")
    champ.fill("   ")
    champ.press("Enter")
    assert row.locator(".dm-selpane__name").inner_text() == "Groupe 1" and "Nom vide" in page.locator(".dm-workspace-toast").last.inner_text()
    row.locator(".dm-selpane__name").dblclick()
    champ.fill(NOM)
    champ.press("Enter")
    assert row.locator(".dm-selpane__name").inner_text() == NOM
    assert pane.locator(".dm-selpane__name spécial, .dm-selpane__name b").count() == 0
    enregistrer(page)
    nomme = els_serveur(page, pid)
    assert nomme["shape-a"]["groupName"] == nomme["shape-b"]["groupName"] == NOM

    # 5. Copier-coller du groupe renommé : même nom, nouveau groupId, originaux intacts
    noeud(page, "shape-a").click()
    page.keyboard.press("Control+c")
    page.keyboard.press("Control+v")
    page.wait_for_function("() => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length === 11")
    enregistrer(page)
    apres = els_serveur(page, pid)
    copies = [e for i, e in apres.items() if i not in nomme]
    assert len(copies) == 2 and all(c["groupName"] == NOM for c in copies)
    assert len({c["groupId"] for c in copies}) == 1 and copies[0]["groupId"] != nomme["shape-a"]["groupId"]
    assert {k: apres[k] for k in nomme} == nomme

    # 6. Ctrl+D sur un membre modifié seul : la copie quitte le groupe ET son nom (projet valide, enregistré)
    pane.locator(f".dm-selpane__item--child[data-selection-id='shape-a']").dblclick()
    noeud(page, "shape-a").focus()
    page.keyboard.press("Control+d")
    enregistrer(page)
    seul = [e for i, e in els_serveur(page, pid).items() if i not in apres]
    assert len(seul) == 1 and "groupId" not in seul[0] and "groupName" not in seul[0]
    noeud(page, seul[0]["elementId"]).focus()
    page.keyboard.press("Delete")

    # 7. Dissocier la copie : plus aucune métadonnée de nom ; supprimer un membre d'un groupe de deux : groupe et nom dissous
    noeud(page, copies[0]["elementId"]).click()
    page.keyboard.press("Control+Shift+g")
    enregistrer(page)
    libres = els_serveur(page, pid)
    assert all("groupId" not in libres[c["elementId"]] and "groupName" not in libres[c["elementId"]] for c in copies)
    pane.locator(".dm-selpane__item--child[data-selection-id='shape-b']").dblclick()
    noeud(page, "shape-b").focus()
    page.keyboard.press("Delete")
    enregistrer(page)
    reste = els_serveur(page, pid)
    assert "shape-b" not in reste and "groupId" not in reste["shape-a"] and "groupName" not in reste["shape-a"]
    page.locator(".dm-workspace-canvas").click(position={"x": 5, "y": 5})
    page.keyboard.press("Control+z")                                      # un seul Undo : membre, groupe et nom rétablis
    enregistrer(page)
    retour = els_serveur(page, pid)
    assert retour["shape-a"]["groupName"] == retour["shape-b"]["groupName"] == NOM

    # 8. F5 puis export : nom exact, échappé dans le XML ; aucune trace des repères d'édition
    page.reload()
    page.wait_for_selector("[data-dm-element-id='shape-dessus']")
    pane, _ = volet(page)
    assert pane.locator(".dm-selpane__item--group .dm-selpane__name").inner_text() == NOM
    xml = exporter(page, pid).read("ppt/slides/slide1.xml").decode("utf-8")
    assert 'name="Nom &lt;spécial&gt; &amp; &quot;guillemets&quot; é"' in xml
    modele = json.dumps(serveur(page, pid))
    assert "dm-group" not in modele and "group-member" not in modele and "dm-group" not in xml
