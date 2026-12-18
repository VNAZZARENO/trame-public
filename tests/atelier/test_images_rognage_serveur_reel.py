"""T05.24 — rognage des images dans la vraie application Trame (Edge, serveur Trame de test sur un dossier temporaire,
faux DataLoader) : rogner au ruban, enregistrer (PUT réel, aucune reprise), fermer, rouvrir, reprendre le rognage,
dupliquer la présentation. Le JSON relu sur le serveur, le fichier image servi et le rendu (pixels) sont vérifiés ;
le graphique et le tableau reliés gardent leurs identifiants et leurs liaisons.
"""
import base64
import io

import pytest
from PIL import Image

from test_panneau_donnees import CELLULE, CREER_PROJET, GRAPHE, trame  # noqa: F401 — serveur Trame de test

COULEURS = [(220, 20, 60), (255, 140, 0), (240, 200, 0), (40, 170, 60),
            (30, 120, 230), (140, 50, 200), (20, 20, 20), (0, 170, 170)]


def grille():
    im = Image.new("RGB", (400, 200))
    for i, c in enumerate(COULEURS):
        im.paste(c, ((i % 4) * 100, (i // 4) * 100, (i % 4 + 1) * 100, (i // 4 + 1) * 100))
    tampon = io.BytesIO()
    im.save(tampon, "PNG")
    return tampon.getvalue()


PNG = grille()
AJOUTER_IMAGE = """async ([pid, src]) => {
  const p = await (await fetch('api/projets/' + pid)).json();
  const img = Object.assign(DeckMaker.utils.createElement('image'), {elementId: 'el-photo', name: 'Photo',
    layout: {x: 0.3, y: 0.62, width: 0.3, height: 0.3 * 960 / 540 / 2, rotation: 0}});
  img.content = {src: src, alt: 'Grille', fileName: 'grille.png'};
  img.style = {objectFit: 'fill'};
  p.slides[0].elements.push(img);
  const r = await fetch('api/projets/' + pid, {method: 'PUT', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})});
  if (!r.ok) throw new Error(r.status + ' ' + await r.text());
}"""


def serveur(page, pid):
    return page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", pid)


def photo(projet):
    return next(e for e in projet["slides"][0]["elements"] if e["kind"] == "image")   # une seule image (la copie la renomme)


def enregistrer(page):
    """Ctrl+S puis attente de l'état « enregistré ». Aucune reprise : un refus du serveur fait échouer le test."""
    with page.expect_response(lambda r: r.request.method == "PUT" and "/api/projets/" in r.url) as rep:
        page.keyboard.press("Control+s")
    assert rep.value.ok, ("HTTP", rep.value.status, rep.value.text()[:300])
    page.wait_for_function("() => !/non enregistr/i.test((document.querySelector('[data-ref=saveText]') || {}).textContent || '')")


def ouvrir(page, adresse, pid, eid="el-photo"):
    page.goto(f"{adresse}/projets/{pid}")
    page.wait_for_selector(f"[data-dm-element-id='{eid}'] img")
    page.add_style_tag(content=".dm-workspace-toasts { display: none !important; }")
    page.wait_for_function("e => [...document.querySelectorAll(`[data-dm-element-id=${e}] img`)].every(i => i.complete && i.naturalWidth)", arg=eid)


def choisir(page):
    page.evaluate("() => document.querySelector('[data-dm-element-id=el-photo]').scrollIntoView({block: 'center'})")
    page.locator("[data-dm-element-id='el-photo']").click()
    page.get_by_role("tab", name="Format de l'image", exact=True).click()


def tirer_poignee(page, sens, dx):
    b = page.locator(f".dm-crop__handle[data-crop-dir={sens}]").bounding_box()
    x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + dx, y, steps=8)
    page.mouse.up()


@pytest.fixture
def atelier(navigateur, trame):  # noqa: F811
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs = []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid, graphe, tableau = page.evaluate(CREER_PROJET, [GRAPHE, CELLULE])
    page.evaluate(AJOUTER_IMAGE, [pid, "data:image/png;base64," + base64.b64encode(PNG).decode()])
    ouvrir(page, trame, pid)
    yield page, pid, trame
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def pixels(page, crop, eid="el-photo"):
    """Lit au centre de chaque cellule visible la couleur affichée ; renvoie [(attendue, lue)]."""
    page.evaluate("e => document.querySelector(`[data-dm-element-id=${e}]`).focus()", eid)
    for _ in range(3):                                                          # panneau fermé, puis désélection
        if not page.locator(".dm-workspace-el--selected").count():
            break
        page.keyboard.press("Escape")
    page.wait_for_function("() => !document.querySelector('.dm-workspace-el--selected')")
    b = page.locator(f"[data-dm-element-id='{eid}']").bounding_box()
    img = Image.open(io.BytesIO(page.screenshot())).convert("RGB")
    kw, kh = 1 - crop["left"] - crop["right"], 1 - crop["top"] - crop["bottom"]
    sortie = []
    for i, couleur in enumerate(COULEURS):
        u, v = (((i % 4) + 0.5) / 4 - crop["left"]) / kw, (((i // 4) + 0.5) / 2 - crop["top"]) / kh
        if 0.05 < u < 0.95 and 0.05 < v < 0.95:
            sortie.append((couleur, img.getpixel((round(b["x"] + u * b["width"]), round(b["y"] + v * b["height"])))))
    return sortie


def proches(paires, tol=16):
    return all(all(abs(a - b) <= tol for a, b in zip(x, y)) for x, y in paires)


def test_rogner_enregistrer_rouvrir_reprendre_et_dupliquer(atelier):
    page, pid, adresse = atelier
    avant = serveur(page, pid)
    src = photo(avant)["content"]["src"]
    assert src.startswith("api/images/")                                     # donnée intégrée sortie du JSON
    fichier = page.evaluate("s => fetch(s).then(r => r.arrayBuffer()).then(b => Array.from(new Uint8Array(b)))", src)
    assert bytes(fichier) == PNG
    autres = {e["elementId"]: e for e in avant["slides"][0]["elements"] if e["elementId"] != "el-photo"}
    assert len(autres) == 2 and all(e["bindings"] for e in autres.values())

    # 1. rogner la colonne de droite, enregistrer
    choisir(page)
    page.locator('.dm-workspace-ribbon button[aria-label="Rogner"]').click()
    page.wait_for_selector(".dm-crop")
    largeur = page.locator(".dm-crop__frame").bounding_box()["width"]
    tirer_poignee(page, "e", -largeur * 0.25)
    page.keyboard.press("Enter")
    enregistrer(page)
    p1 = serveur(page, pid)
    c1 = photo(p1)["style"]["crop"]
    assert abs(c1["right"] - 0.25) < 0.012 and c1["left"] == c1["top"] == c1["bottom"] == 0
    assert photo(p1)["content"]["src"] == src and photo(p1)["elementId"] == "el-photo"   # source jamais remplacée
    assert {e["elementId"]: e for e in p1["slides"][0]["elements"] if e["elementId"] != "el-photo"} == autres

    # 2. fermer et rouvrir : le rognage est relu et rendu
    ouvrir(page, adresse, pid)
    assert page.locator("[data-dm-element-id='el-photo'] .dm-workspace-image-clip").count() == 1
    vus = pixels(page, c1)
    assert len(vus) == 6 and proches(vus), vus

    # 3. reprendre le rognage : la colonne masquée revient, la clé disparaît
    choisir(page)
    page.locator('.dm-workspace-ribbon button[aria-label="Rogner"]').click()
    page.wait_for_selector(".dm-crop")
    attendu = " ".join(str(round(c1[k] * 100, 1)).removesuffix(".0") for k in ("left", "top", "right", "bottom"))
    assert page.locator(".dm-crop").get_attribute("data-dm-crop") == attendu
    tirer_poignee(page, "e", largeur * 0.5)                                    # au-delà : bloqué au bord de l'image
    page.keyboard.press("Enter")
    enregistrer(page)
    p2 = serveur(page, pid)
    assert "crop" not in photo(p2)["style"] and photo(p2)["content"]["src"] == src
    assert abs(photo(p2)["layout"]["width"] - photo(avant)["layout"]["width"]) < 2e-4
    ouvrir(page, adresse, pid)
    assert page.locator("[data-dm-element-id='el-photo'] .dm-workspace-image-clip").count() == 0
    vus = pixels(page, {"left": 0, "top": 0, "right": 0, "bottom": 0})
    assert len(vus) == 8 and proches(vus), vus

    # 4. rogner de nouveau, enregistrer, dupliquer la présentation : la copie garde le rognage
    choisir(page)
    page.locator('.dm-workspace-ribbon button[aria-label="Rogner"]').click()
    page.wait_for_selector(".dm-crop")
    tirer_poignee(page, "w", largeur * 0.5)
    page.keyboard.press("Enter")
    enregistrer(page)
    c3 = photo(serveur(page, pid))["style"]["crop"]
    assert abs(c3["left"] - 0.5) < 0.012
    copie = page.evaluate("id => fetch('api/projets/' + id + '/dupliquer', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'}).then(r => r.json())", pid)
    duplique = serveur(page, copie["projectId"])
    assert photo(duplique)["style"]["crop"] == c3 and photo(duplique)["content"]["src"] == src
    assert photo(duplique)["elementId"] != "el-photo"                          # nouvel identifiant dans la copie
    ouvrir(page, adresse, copie["projectId"], photo(duplique)["elementId"])
    vus = pixels(page, c3, photo(duplique)["elementId"])
    assert len(vus) == 4 and proches(vus), vus
    final = serveur(page, pid)
    assert {e["elementId"]: e for e in final["slides"][0]["elements"] if e["elementId"] != "el-photo"} == autres

    # 5. page d'accueil : l'aperçu de la présentation dessine l'image rognée (image-crop.js chargé par accueil.html)
    page.goto(f"{adresse}/")
    page.wait_for_selector(f"[data-apercu='{pid}'] .dm-workspace-image-clip")
    assert not page.locator(f"[data-apercu='{pid}'] .dm-workspace-image-empty").count()
