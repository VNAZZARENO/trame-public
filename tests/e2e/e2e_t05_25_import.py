"""T05.25 — import réel d'un .pptx (vrai serveur Trame, vrai rendu LibreOffice s'il est installé) : chaque camembert ou
anneau lisible devient un graphique modifiable, valeurs exactes ; édition, enregistrement et rechargement dans Edge.

Usage : python e2e_t05_25_import.py <copie.pptx> [<dossier des captures>]
Port : variable TRAME_PORT (7031 par défaut, comme lancer_tests.ps1). Le serveur doit tourner sur un dossier de données
de TEST. Le fichier donné n'est jamais modifié (empreinte vérifiée) ; aucune réponse HTTP ≥ 500 n'est tolérée.
Valeurs attendues recalculées ici, indépendamment de trame.conversion, depuis le cache du fichier (python-pptx).
"""
import hashlib
import json
import os
import sys
import time
from decimal import Decimal
from pathlib import Path
from urllib.request import Request, urlopen

from playwright.sync_api import sync_playwright
from pptx import Presentation

BASE = f"http://127.0.0.1:{os.environ.get('TRAME_PORT', '7031')}"
SOURCE = Path(sys.argv[1])
CAPTURES = Path(sys.argv[2]) if len(sys.argv) > 2 else None
C = "{http://schemas.openxmlformats.org/drawingml/2006/chart}"
resultats, erreurs_500 = [], []


def verifier(nom, condition, detail=""):
    resultats.append(bool(condition))
    print(("PASS " if condition else "FAIL ") + nom + (f"  [{detail}]" if detail and not condition else ""))


def api(chemin, donnees=None, methode="GET", entetes=None):
    req = Request(BASE + chemin, data=donnees, method=methode, headers=entetes or {})
    with urlopen(req, timeout=600) as r:
        return json.loads(r.read())


def attendus(chemin):
    """({nom : (type, [(libellé, valeur attendue)])} des camemberts et anneaux représentables, [noms des autres])."""
    sortie, autres = {}, []
    for diapo in Presentation(str(chemin)).slides:
        if diapo._element.get("show") == "0":
            continue
        for forme in diapo.shapes:
            if not (getattr(forme, "has_chart", False) and forme.has_chart):
                continue
            try:
                nature = forme.chart.chart_type.name
            except Exception:
                continue
            if nature not in ("PIE", "PIE_EXPLODED", "DOUGHNUT", "DOUGHNUT_EXPLODED"):
                if "PIE" in nature or "DOUGHNUT" in nature:
                    autres.append(forme.name)
                continue
            series = list(forme.chart.plots[0].series)
            valeurs = list(series[0].values)
            if (nature.startswith("DOUGHNUT") and len(series) > 1) or not valeurs or len(valeurs) > 12:
                autres.append(forme.name)
                continue
            code = series[0]._element.findtext(f"{C}val/{C}numRef/{C}numCache/{C}formatCode") or ""
            noms = [str(c) for c in forme.chart.plots[0].categories]

            def attendu(v):
                if v is None or v < 0:
                    return None
                return float(Decimal(repr(float(v))) * 100) if "%" in code else v
            sortie[forme.name] = ("pie" if nature.startswith("PIE") else "doughnut",
                                  [(noms[i] if i < len(noms) else str(i + 1), attendu(v)) for i, v in enumerate(valeurs)])
    return sortie, autres


empreinte = hashlib.sha256(SOURCE.read_bytes()).hexdigest()
prevus, non_representables = attendus(SOURCE)
print(f"{SOURCE.name} : {len(prevus)} camembert(s) / anneau(x) attendu(s) : {sorted(prevus)}")
borne = "----trame-t05-25"
corps = (f"--{borne}\r\nContent-Disposition: form-data; name=\"auteur\"\r\n\r\nE2E T05.25\r\n"
         f"--{borne}\r\nContent-Disposition: form-data; name=\"fichier\"; filename=\"{SOURCE.name}\"\r\n"
         f"Content-Type: application/octet-stream\r\n\r\n").encode() + SOURCE.read_bytes() + f"\r\n--{borne}--\r\n".encode()
depot = api("/api/depots", corps, "POST", {"Content-Type": f"multipart/form-data; boundary={borne}"})
debut = time.time()
while True:
    manifeste = api(f"/api/depots/{depot['id']}")
    if manifeste["etat"] in ("pret", "echec") or time.time() - debut > 900:
        break
    time.sleep(1)
verifier("dépôt traité", manifeste["etat"] == "pret", manifeste.get("erreur"))
print(f"bilan {manifeste.get('bilan')} ; avertissement : {manifeste.get('avertissement')} ; {time.time() - debut:.0f} s")
pid = manifeste["projet_id"]
projet = api(f"/api/projets/{pid}")
par_nom = {}
for rang, d in enumerate(projet["slides"]):
    for e in d["elements"]:
        par_nom.setdefault(e["name"], []).append((rang, e))
for nom, (genre, parts) in prevus.items():
    trouves = [(r, e) for r, e in par_nom.get(nom, []) if e["kind"] == "chart" and e["content"].get("chartType") == genre]
    obtenu = trouves and [(p["label"], p["value"]) for p in trouves[0][1]["content"]["slices"]]
    verifier(f"« {nom} » : {genre} modifiable, parts et valeurs exactes", obtenu == [(l[:120], v) for l, v in parts], obtenu)
for nom in non_representables:
    els = [e for _, e in par_nom.get(nom, [])]
    verifier(f"« {nom} » non représentable : image signalée, aucune donnée inventée",
             els and all(e["kind"] == "image" and "non modifiable" in (e["description"] or "") for e in els), [e["kind"] for e in els])
cible = next(((r, e) for nom in prevus for r, e in par_nom.get(nom, []) if e["kind"] == "chart"), None)

with sync_playwright() as p:
    nav = p.chromium.launch(channel="msedge", headless=True)
    page = nav.new_page(viewport={"width": 1600, "height": 1000})
    erreurs_js = []
    page.on("pageerror", lambda e: erreurs_js.append(str(e)))
    page.on("response", lambda r: erreurs_500.append(f"{r.status} {r.url}") if r.status >= 500 else None)
    page.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('E2E T05.25'))")
    page.goto(f"{BASE}/projets/{pid}")
    page.wait_for_selector(".dm-workspace-slide")
    if cible is not None:
        rang, el = cible
        eid = el["elementId"]
        page.locator("[data-ref=thumbList] .dm-workspace-thumb").nth(rang).click()
        noeud = page.locator(f".dm-workspace-slide [data-dm-element-id='{eid}']")
        noeud.wait_for()
        verifier("objet dessiné (SVG), pas une image", noeud.locator("img").count() == 0 and noeud.locator(".dm-workspace-chart__pie path").count() > 0)
        if CAPTURES:
            CAPTURES.mkdir(parents=True, exist_ok=True)
            page.locator(".dm-workspace-slide").screenshot(path=str(CAPTURES / f"{SOURCE.stem[:40]}_import.png"))
            # rendu LibreOffice de la même diapositive (référence visuelle), si le serveur en a produit un
            rendu = Path(os.environ.get("TRAME_DATA_DIR", "")) / "depots" / depot["id"] / "diapositives" / f"{rang + 1:03d}.png"
            if os.environ.get("TRAME_DATA_DIR") and rendu.exists():
                (CAPTURES / f"{SOURCE.stem[:40]}_rendu_libreoffice.png").write_bytes(rendu.read_bytes())
        noeud.click()
        page.get_by_role("tab", name="Accueil").click()
        page.locator(".dm-workspace-ribbon").get_by_role("button", name="Modifier les données").click()
        dlg = page.locator(".dm-cde")
        dlg.wait_for()
        dlg.locator("input[aria-label='Valeur de la part 1']").fill("50")
        dlg.locator("input[aria-label='Nom de la part 1']").fill("Catégorie E2E")
        dlg.get_by_role("button", name="Appliquer").click()
        dlg.wait_for(state="detached")
        legende = noeud.locator(".dm-workspace-chart__legend")   # SVG : text_content (inner_text ne vaut que pour le HTML)
        if el["style"].get("showLegend") and el["style"].get("legendPosition") != "none":
            # un nom trop long pour la colonne de légende est coupé par « … » (rendu commun, limite préexistante)
            textes = legende.locator("text").all_text_contents() if legende.count() == 1 else []
            visible = bool(textes) and (textes[0] == "Catégorie E2E" or (textes[0].endswith("…") and "Catégorie E2E".startswith(textes[0][:-1])))
            verifier("modification visible (légende, 1re part renommée)", visible, textes)
        else:
            verifier("graphique sans légende dans le fichier : aucune légende ajoutée", legende.count() == 0)
        with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url) as rep:
            page.keyboard.press("Control+s")
        verifier("enregistrement accepté par le serveur", rep.value.ok, rep.value.status)
        apres = api(f"/api/projets/{pid}")
        relu = next(e for d in apres["slides"] for e in d["elements"] if e["elementId"] == eid)
        verifier("valeur et catégorie modifiées enregistrées, autres parts intactes",
                 [(p["label"], p["value"]) for p in relu["content"]["slices"]]
                 == [("Catégorie E2E", 50)] + [(p["label"], p["value"]) for p in el["content"]["slices"][1:]])
        autres = lambda p: [(d["slideId"], e) for d in p["slides"] for e in d["elements"] if e["elementId"] != eid]
        verifier("tous les autres objets du projet identiques (contenu, style, liaisons, identifiants)", autres(apres) == autres(projet))
        verifier("liaisons et couleurs inchangées", relu["bindings"] == el["bindings"] and relu["style"]["sliceStyles"] == el["style"]["sliceStyles"])
        page.reload()
        page.wait_for_selector(".dm-workspace-slide")
        page.locator("[data-ref=thumbList] .dm-workspace-thumb").nth(rang).click()   # le rechargement revient à la 1re slide
        noeud.wait_for()
        verifier("après rechargement : toujours un graphique dessiné", noeud.locator(".dm-workspace-chart__pie path").count() > 0)
        if CAPTURES:
            page.locator(".dm-workspace-slide").screenshot(path=str(CAPTURES / f"{SOURCE.stem[:40]}_apres_edition.png"))
    verifier("aucune erreur JavaScript", not erreurs_js, erreurs_js)
    nav.close()

verifier("aucune réponse HTTP ≥ 500", not erreurs_500, erreurs_500)
verifier("fichier source inchangé", hashlib.sha256(SOURCE.read_bytes()).hexdigest() == empreinte)
print(f"\n{sum(resultats)}/{len(resultats)} vérifications réussies")
sys.exit(0 if all(resultats) else 1)
