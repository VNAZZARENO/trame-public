"""Étape 3 — le Workspace avec le schéma poc-2 : ouverture d'un ancien projet (migration), saisie de texte,
zone riche protégée, collage d'un élément poc-1, projet poc-2 complet affiché sans erreur.
Workspace monté sans serveur Trame (aucun enregistrement), Edge sans fenêtre, fixtures synthétiques.
"""
from __future__ import annotations

import base64
import json

from conftest import fixture

LF = chr(10)


def projet(page):
    return page.evaluate("() => window.__ws.getProject()")


def valide(page):
    return page.evaluate("() => DeckMaker.utils.validateProject(window.__ws.getProject())")


def element(p, eid):
    return next(e for s in p["slides"] for e in s["elements"] if e["elementId"] == eid)


def test_ancien_projet_migre_a_l_ouverture(workspace):
    page = workspace(fixture("poc1_complet.json"))
    assert projet(page) == fixture("poc1_complet.migre.json")
    assert valide(page) == {"ok": True, "errors": []}
    toasts = page.evaluate("toasts()")
    assert any("6 valeur(s) non conforme(s) corrigée(s) à l'ouverture" in t for t in toasts), toasts
    assert not any("incohérences" in t for t in toasts), toasts
    rapport = page.evaluate("() => window.__erreurs.map(e => e.message)")
    assert any(m.startswith("Valeurs corrigées à l'ouverture (migration poc-1 → poc-2)") for m in rapport), rapport
    assert page.evaluate("() => window.__ws.isDirty()") is False


def test_projet_poc2_complet_affiche_sans_erreur(workspace):
    page = workspace(fixture("poc2_complet.json"))
    assert projet(page) == fixture("poc2_complet.json")
    assert page.evaluate("() => window.__erreurs.length") == 0
    assert page.evaluate("toasts()") == []
    for slide in ("sld-p2-01", "sld-p2-02", "sld-p2-03"):          # rendu de chaque slide (camemberts, nuage, combiné…)
        page.evaluate("id => window.__ws.selectSlide(id)", slide)
    page.evaluate("() => window.__ws.selectSlide('sld-p2-02')")
    # TASK 07 (Agent 2) : camembert, anneau et nuage sont dessinés ; plus aucun message provisoire.
    # L'anneau de la fixture n'a aucune valeur positive : « Aucune donnée à afficher » (D7), sur la slide et sa miniature.
    textes = page.eval_on_selector_all(".dm-workspace-chart__empty", "ns => ns.map(n => n.textContent)")
    assert textes and set(textes) == {"Aucune donnée à afficher"}
    assert page.locator(".dm-workspace-slide [data-dm-element-id='el-p2-anneau'] .dm-workspace-chart__empty").count() == 1
    assert page.locator(".dm-workspace-slide [data-dm-element-id='el-p2-pie'] .dm-workspace-chart__pie path").count() == 3
    assert page.locator(".dm-workspace-slide [data-dm-element-id='el-p2-nuage'] svg > circle").count() == 3
    assert "affichage à venir" not in page.locator(".dm-workspace-slide").inner_text()


def test_projet_illisible_affiche_tel_quel(workspace):
    p = fixture("poc1_complet.json")
    del p["slides"][0]["elements"][0]["content"]["text"]
    page = workspace(p)
    toasts = page.evaluate("toasts()")
    assert any("migration refusée" in t and "affichée telle quelle" in t for t in toasts), toasts
    assert projet(page)["schemaVersion"] == "poc-1"                   # rien n'a été modifié en silence


def editer_texte(page, eid, saisie):
    page.evaluate("id => window.__ws.selectElement(id)", eid)
    page.keyboard.press("F2")
    page.wait_for_selector("[contenteditable=true], [contenteditable=plaintext-only]")
    page.keyboard.press("Control+End")
    page.keyboard.type(saisie)
    page.keyboard.press("Escape")


def test_saisie_dans_un_texte_migre(workspace):
    page = workspace(fixture("poc1_complet.json"))
    editer_texte(page, "el-p1-titre", " ESSAI")
    e = element(projet(page), "el-p1-titre")
    assert e["content"]["text"] == "Synthèse mensuelle — fonds fictifs ESSAI"
    assert e["content"]["paragraphs"] == [{"runs": [{"text": "Synthèse mensuelle — fonds fictifs ESSAI", "style": {}}],
                                           "level": 0, "list": None}]
    assert valide(page)["ok"]
    page.keyboard.press("Control+z")
    assert element(projet(page), "el-p1-titre") == fixture("poc1_complet.migre.json")["slides"][0]["elements"][0]


def test_saisie_dans_une_zone_riche_sans_perte(workspace):
    """Étape 5 : une zone enrichie se modifie (avant : saisie refusée). Seuls le dernier passage et la projection changent ;
    les autres paragraphes, styles, listes et niveaux restent identiques (les champs facultatifs null sont normalisés)."""
    page = workspace(fixture("poc2_complet.json"))
    avant = element(projet(page), "el-p2-riche")
    editer_texte(page, "el-p2-riche", " ESSAI")
    attendu = json.loads(json.dumps(avant))
    dernier = attendu["content"]["paragraphs"][-1]
    for cle in [k for k, v in dernier.items() if v is None and k not in ("list",)]:
        del dernier[cle]
    dernier["runs"][-1]["text"] += " ESSAI"
    attendu["content"]["text"] += " ESSAI"
    assert element(projet(page), "el-p2-riche") == attendu
    affiche = page.eval_on_selector(".dm-workspace-slide [data-dm-element-id=el-p2-riche]", "n => n.textContent")
    assert "Niveau maximal ESSAI" in affiche and "Chiffre d'affaires" in affiche
    assert valide(page)["ok"]


def coller(page, version, el):
    charge = json.dumps({"deckmaker": 1, "schemaVersion": version, "element": el}, ensure_ascii=False)
    html = '<div data-deckmaker-element="' + base64.b64encode(charge.encode("utf-8")).decode("ascii") + '"><p>x</p></div>'
    page.evaluate("""h => { const dt = new DataTransfer(); dt.setData('text/html', h); dt.setData('text/plain', 'x');
        document.body.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })); }""", html)


def test_collage_d_un_texte_poc1(workspace):
    page = workspace(fixture("poc2_complet.json"))
    source = fixture("poc1_complet.json")["slides"][1]["elements"][3]       # couleurs rgb() et "" → null (M4)
    page.evaluate("() => window.__ws.selectSlide('sld-p2-03')")
    coller(page, "poc-1", source)
    colle = projet(page)["slides"][2]["elements"][-1]
    assert colle["elementId"] != source["elementId"]
    assert colle["content"]["paragraphs"] == [{"runs": [{"text": source["content"]["text"], "style": {}}], "level": 0, "list": None}]
    assert colle["style"]["color"] is None and colle["style"]["background"] is None
    assert valide(page)["ok"]
    toasts = page.evaluate("toasts()")
    assert any("2 couleur(s) non valide(s) remplacée(s)" in t for t in toasts), toasts


def test_collage_d_une_image_poc1_externe(workspace):
    page = workspace(fixture("poc2_complet.json"))
    source = fixture("poc1_complet.json")["slides"][1]["elements"][2]       # src javascript: → null (M6)
    coller(page, "poc-1", source)
    colle = projet(page)["slides"][0]["elements"][-1]
    assert colle["kind"] == "image" and colle["content"]["src"] is None
    toasts = page.evaluate("toasts()")
    assert any("image d'une adresse externe non reprise" in t for t in toasts), toasts


def test_collage_d_une_version_inconnue_refuse(workspace):
    page = workspace(fixture("poc2_complet.json"))
    n = len(projet(page)["slides"][0]["elements"])
    coller(page, "poc-9", fixture("poc2_complet.json")["slides"][0]["elements"][1])
    assert len(projet(page)["slides"][0]["elements"]) == n
    assert any("autre version du modèle (poc-9)" in t for t in page.evaluate("toasts()"))


def test_insertion_d_une_zone_de_texte(workspace):
    page = workspace(fixture("poc2_complet.json"))
    n = len(projet(page)["slides"][0]["elements"])
    page.evaluate("() => window.__ws.selectElement(null)")
    page.evaluate("t => { const dt = new DataTransfer(); dt.setData('text/plain', t);"
                  " document.body.dispatchEvent(new ClipboardEvent('paste', { clipboardData: dt, bubbles: true, cancelable: true })); }",
                  "Ligne A" + LF + "Ligne B")
    els = projet(page)["slides"][0]["elements"]
    assert len(els) == n + 1
    assert els[-1]["content"]["text"] == "Ligne A" + LF + "Ligne B"
    assert [p["runs"][0]["text"] for p in els[-1]["content"]["paragraphs"]] == ["Ligne A", "Ligne B"]
    assert valide(page)["ok"]


def test_serveur_poc1_enregistrement_bloque(workspace):
    """Projet reçu en poc-1 = serveur pas encore à jour : rien n'est envoyé (sinon fichier « poc-1 » avec paragraphs)."""
    page = workspace(fixture("poc1_complet.json"), serveur=True)
    assert any("Serveur Trame pas encore à jour" in t for t in page.evaluate("toasts()"))
    editer_texte(page, "el-p1-titre", " ESSAI")
    page.keyboard.press("Control+s")
    page.wait_for_function("() => toasts().some(t => t.includes(\"La présentation n'a pas été enregistrée\"))")
    assert page.evaluate("() => window.__envois.length") == 0
    assert page.evaluate("() => window.__ws.isDirty()") is True             # la saisie reste dans la page


def test_serveur_poc2_enregistrement_normal(workspace):
    page = workspace(fixture("poc2_complet.json"), serveur=True)
    assert not any("pas encore à jour" in t for t in page.evaluate("toasts()"))
    editer_texte(page, "el-p2-simple", " ESSAI")
    page.keyboard.press("Control+s")
    page.wait_for_function("() => window.__envois.length === 1")
    envoye = page.evaluate("() => window.__envois[0]")
    assert envoye["schemaVersion"] == "poc-2"
    assert element(envoye, "el-p2-simple")["content"]["text"] == "Titre simple" + LF + "deuxième ligne ESSAI"
    assert page.evaluate("() => DeckMaker.utils.validateProject(window.__envois[0]).ok") is True
