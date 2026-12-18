"""T05.28 (lot C) — diapositives masquées d'un fichier PowerPoint, dans la vraie application (Edge), vrai import par l'API
(rendu LibreOffice remplacé par le faux rendu des tests serveur : une image par diapositive VISIBLE du fichier reçu).

Depuis le contrat v1.4, l'import les reprend ENTIÈREMENT (slide.hidden) : elles sont dans la présentation, identifiées
dans le volet et comptées, sans repère « non reprise ». Ancien import (manifeste sans `masquees_conservees`, simulé
en interceptant la route) : les slides masquées manquent vraiment, le repère de la barre d'état reste affiché."""
import base64
import json
import time

import pytest

from tests.test_trame import _faux_rendu, _pptx
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test (même processus) et faux DataLoader
from trame import lecture

DEPOSER = """async ([b64, nom]) => {
  const octets = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
  const f = new FormData();
  f.append('fichier', new Blob([octets]), nom);
  f.append('auteur', 'Test');
  const r = await fetch('api/depots', {method: 'POST', body: f});
  if (!r.ok) throw new Error(await r.text());
  return (await r.json()).id;
}"""


@pytest.fixture
def importer(navigateur, trame, monkeypatch):  # noqa: F811
    monkeypatch.setattr(lecture, "rendre", _faux_rendu)   # pas de LibreOffice : images factices
    contexte = navigateur.new_context(viewport={"width": 1600, "height": 900})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs, depots = [], []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.on("request", lambda r: depots.append(r.url) if "/api/depots/" in r.url and r.method == "GET" else None)
    page.goto(f"{trame}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")

    def importe(contenu, nom, ancien=False):
        depot = page.evaluate(DEPOSER, [base64.b64encode(contenu).decode("ascii"), nom])
        fin = time.time() + 60
        while time.time() < fin:   # une erreur HTTP (défaut Windows connu) fait échouer le test : aucun nouvel essai masqué
            m = page.evaluate("id => fetch('api/depots/' + id).then(r => r.json())", depot)
            if m["etat"] != "en_cours":
                break
            page.wait_for_timeout(1000)
        assert m["etat"] == "pret", (m.get("erreur"), m.get("avertissement"))
        if ancien:   # manifeste d'un import d'avant T05.28 : les slides masquées n'ont pas été reprises
            def ancien_manifeste(route):
                r = route.fetch()
                corps = r.json()
                corps.pop("masquees_conservees", None)
                route.fulfill(response=r, body=json.dumps(corps))
            page.route(f"**/api/depots/{depot}", ancien_manifeste)
        depots.clear()
        page.goto(f"{trame}/projets/{m['projet_id']}?import=1")
        page.wait_for_selector(".dm-workspace-thumb")
        return m

    yield page, importe, depots, trame
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def puce(page):
    return page.locator(".dm-workspace-import-chip")


def test_slide_masquee_reprise_identifiee_et_comptee(importer):
    page, importe, depots, base = importer
    m = importe(_pptx(masquer_la_deuxieme=True), "Masquée.pptx")
    assert [d["masquee"] for d in m["diapositives"]] == [False, True] and m["masquees_conservees"] is True
    minis = page.locator(".dm-workspace-thumb")
    assert minis.count() == 2, "la slide masquée est dans la présentation"
    assert "dm-workspace-thumb--hidden" in minis.nth(1).get_attribute("class") and "(masquée)" in minis.nth(1).get_attribute("aria-label")
    assert minis.nth(1).locator(".dm-workspace-thumb__hidden").count() == 1 and "dm-workspace-thumb--hidden" not in minis.nth(0).get_attribute("class")
    assert page.locator(".dm-workspace-thumbs__count").inner_text() == "(2 · 1 masquée)"
    projet = page.evaluate("id => fetch('api/projets/' + id).then(r => r.json())", m["projet_id"])
    masquee = projet["slides"][1]
    assert masquee["hidden"] is True and [e["kind"] for e in masquee["elements"]].count("image") == 2 and \
        [e["kind"] for e in masquee["elements"]].count("table") == 1, "contenu complet de la slide masquée"
    minis.nth(1).click()
    assert "(masquée)" in page.locator(".dm-workspace-statusbar__item").first.inner_text()
    page.wait_for_timeout(800)
    assert puce(page).is_hidden(), "import complet : aucun repère « non reprise »"
    assert not page.locator(".dm-workspace-toast", has_text="non reprise").count()


def test_ancien_import_repere_maintenu(importer):
    page, importe, depots, base = importer
    m = importe(_pptx(masquer_la_deuxieme=True), "Ancien.pptx", ancien=True)
    puce(page).wait_for(state="visible")
    assert puce(page).inner_text() == "PowerPoint : 1 slide masquée non reprise"
    explication = puce(page).get_attribute("title")
    assert "1 diapositive masquée (n° 2)" in explication and "importez de nouveau" in explication
    assert puce(page).get_attribute("aria-label") == explication and puce(page).get_attribute("tabindex") == "0"
    page.wait_for_function("[...document.querySelectorAll('.dm-workspace-toast')].some(t => t.textContent.includes('diapositive masquée (n° 2)'))")
    assert any(u.endswith("/api/depots/" + m["id"]) for u in depots), "manifeste lu par la route existante"
    page.goto(f"{base}/projets/{m['projet_id']}")   # nouvelle ouverture : repère toujours là, sans nouveau message
    page.wait_for_selector(".dm-workspace-thumb")
    puce(page).wait_for(state="visible")
    page.wait_for_timeout(500)
    assert not page.locator(".dm-workspace-toast", has_text="diapositive masquée").count()


def test_sans_slide_masquee_rien_n_est_affiche(importer):
    page, importe, depots, base = importer
    importe(_pptx(), "Visible.pptx")
    page.wait_for_timeout(800)
    assert puce(page).is_hidden() and page.locator(".dm-workspace-thumb").count() == 2
    assert page.locator(".dm-workspace-thumbs__count").inner_text() == "(2)"


def test_presentation_vierge_aucune_lecture_de_depot_et_depot_supprime(importer):
    page, importe, depots, base = importer
    m = importe(_pptx(masquer_la_deuxieme=True), "Supprimée.pptx", ancien=True)
    puce(page).wait_for(state="visible")
    # dépôt supprimé : manifeste introuvable (404) ; pas de repère inventé, une ligne en console, aucun nouvel essai
    consoles = []
    page.on("console", lambda c: consoles.append(c.text))
    page.unroute(f"**/api/depots/{m['id']}")
    assert page.evaluate("id => fetch('api/depots/' + id, {method: 'DELETE'}).then(r => r.status)", m["id"]) in (200, 204)
    depots.clear()
    page.reload()
    page.wait_for_selector(".dm-workspace-thumb")
    page.wait_for_timeout(1000)
    assert puce(page).is_hidden()
    assert len([u for u in depots if u.endswith("/api/depots/" + m["id"])]) == 1, "aucun nouvel essai"
    assert any("Manifeste d'import indisponible" in t for t in consoles)
    # présentation créée dans Trame : aucune lecture de dépôt
    pid = page.evaluate("""async () => (await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({nom: 'Vierge', auteur: 'Test'})})).json()).projectId""")
    depots.clear()
    page.goto(f"{base}/projets/{pid}")
    page.wait_for_selector(".dm-workspace-thumb")
    page.wait_for_timeout(800)
    assert puce(page).is_hidden() and not depots
