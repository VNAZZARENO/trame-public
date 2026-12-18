"""TASK 19 (P03, TM-003) — nouvelle présentation depuis un modèle : galerie de l'accueil, copie indépendante.

Vraie application (Edge), serveur Trame de test sur un dossier temporaire (le fichier des modèles est relu pour
prouver que le modèle n'est jamais réécrit) et faux DataLoader. Création par l'API existante
POST /api/projets {modele_id} : nouvelles identités, liaisons conservées.
"""
import json
import threading

import pytest

from config import Settings
from conftest import ServeurLocal
from test_panneau_donnees import _FauxDataLoader, _lancer_trame
from test_task07_avance import CREER, elements_de_test

MODELE = """async ([pid, nom]) => {
  const p = await (await fetch('api/projets/' + pid)).json();
  const r = await fetch('api/modeles', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({projet: p, nom, auteur: 'Test'})});
  if (!r.ok) throw new Error(await r.text());
  return (await r.json()).templateId;
}"""
LIRE = "id => fetch('api/projets/' + id).then(r => r.json())"


@pytest.fixture(scope="module")
def serveur(tmp_path_factory):
    faux = ServeurLocal(("127.0.0.1", 0), _FauxDataLoader)
    threading.Thread(target=faux.serve_forever, daemon=True).start()
    dossier = tmp_path_factory.mktemp("trame_task19")
    srv, adresse = _lancer_trame(dossier, f"http://127.0.0.1:{faux.server_address[1]}/api")
    yield adresse, Settings(data_dir=dossier).modeles
    srv.should_exit = True
    faux.shutdown()


@pytest.fixture
def accueil(navigateur, serveur):
    url, fichier_modeles = serveur
    contexte = navigateur.new_context(viewport={"width": 1500, "height": 950})
    contexte.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = contexte.new_page()
    erreurs, creations = [], []
    page.on("pageerror", lambda e: erreurs.append(str(e)))
    page.on("request", lambda r: creations.append(r.post_data) if r.method == "POST" and r.url.endswith("/api/projets") else None)
    page.goto(f"{url}/")
    source = page.evaluate(CREER, elements_de_test())
    yield page, url, fichier_modeles, source, creations
    contexte.close()
    assert not erreurs, f"Erreurs JavaScript : {erreurs}"


def galerie(page, url):
    page.goto(f"{url}/")
    page.locator("#nouvelle").click()
    page.get_by_role("menuitem", name="Depuis un modèle de présentation…").click()
    page.wait_for_selector("#modale-modeles:not([hidden])")
    return page.locator("#modeles-galerie")


def snapshot(fichier, tid):
    return next(m for m in json.loads(fichier.read_text(encoding="utf-8")) if m["templateId"] == tid)["snapshot"]


def identites(p):
    els = [e for s in p["slides"] for e in s["elements"]]
    return ({s["slideId"] for s in p["slides"]}, {e["elementId"] for e in els}, {b["bindingId"] for e in els for b in e["bindings"]})


def meme_contenu_a_identites_pres(modele, copie):
    """Mêmes objets, styles, données et liaisons : seuls les identifiants (slides, éléments, liaisons) changent."""
    for em, ec in zip([e for s in modele["slides"] for e in s["elements"]], [e for s in copie["slides"] for e in s["elements"]]):
        assert [{k: v for k, v in b.items() if k != "bindingId"} for b in em["bindings"]] == \
               [{k: v for k, v in b.items() if k != "bindingId"} for b in ec["bindings"]]
        contenu = json.dumps(em["content"], sort_keys=True)
        for bm, bc in zip(em["bindings"], ec["bindings"]):                     # références remappées, une à une
            contenu = contenu.replace(json.dumps(bm["bindingId"]), json.dumps(bc["bindingId"]))
        assert json.loads(contenu) == ec["content"]
        assert (em["kind"], em["layout"], em["style"], em["name"]) == (ec["kind"], ec["layout"], ec["style"], ec["name"])


# 1. Choix dans la galerie, création, ouverture ; copie indépendante, modèle et source inchangés ---------------------
def test_creation_depuis_un_modele_copie_independante(accueil):
    page, url, fichier, source, _ = accueil
    tid = page.evaluate(MODELE, [source, "Modèle TASK 19"])
    octets_modele, avant_source = fichier.read_bytes(), page.evaluate(LIRE, source)
    g = galerie(page, url)
    carte = g.locator(f"[data-choisir-modele='{tid}']")
    assert carte.locator("b").text_content() == "Modèle TASK 19"
    assert page.locator("#creer-depuis-modele").is_disabled()                 # rien de choisi : rien à créer
    carte.click()
    assert carte.get_attribute("aria-selected") == "true"
    page.locator("#creer-depuis-modele").click()
    page.wait_for_url(f"{url}/projets/prj-*")
    page.wait_for_selector("[data-dm-element-id]")                             # ouverte dans l'atelier
    nouveau = page.url.rsplit("/", 1)[1]
    copie = page.evaluate(LIRE, nouveau)
    assert nouveau != source and copie["name"] == "Modèle TASK 19" and copie["sourceKind"] == "template"
    assert all(not (a & b) for a, b in zip(identites(copie), identites(avant_source)))
    meme_contenu_a_identites_pres(snapshot(fichier, tid), copie)
    # la copie est modifiée et enregistrée : ni le modèle ni la présentation source ne bougent
    copie["slides"][0]["elements"][0]["content"]["rows"][0]["cells"]["c1"]["value"] = "Modifié dans la copie"
    r = page.evaluate("""async p => (await fetch('api/projets/' + p.projectId, {method: 'PUT', headers: {'Content-Type': 'application/json'},
        body: JSON.stringify({projet: p, auteur: 'Test', base: p.trame.revision})})).status""", copie)
    assert r == 200
    assert fichier.read_bytes() == octets_modele
    assert page.evaluate(LIRE, source) == avant_source


# 2. Deux créations distinctes, double-clic = une seule, liaisons intactes ; modèle disparu : erreur claire --------
def test_deux_creations_distinctes_et_modele_indisponible(accueil):
    page, url, fichier, source, creations = accueil
    tid = page.evaluate(MODELE, [source, "Modèle double"])
    modele = snapshot(fichier, tid)
    ids = []
    for fois in range(2):
        g = galerie(page, url)
        creations.clear()
        carte = g.locator(f"[data-choisir-modele='{tid}']")
        if fois == 0:                                                          # double-clic sur « Créer »…
            carte.click()
            page.locator("#creer-depuis-modele").dblclick()
        else:                                                                  # …ou sur la carte : une seule création
            carte.dblclick()
        page.wait_for_url(f"{url}/projets/prj-*")
        page.wait_for_selector("[data-dm-element-id]")
        assert len(creations) == 1 and json.loads(creations[0])["modele_id"] == tid
        ids.append(page.url.rsplit("/", 1)[1])
    a, b = (page.evaluate(LIRE, i) for i in ids)
    assert ids[0] != ids[1] and all(not (x & y) for x, y in zip(identites(a), identites(b)))
    for copie in (a, b):
        meme_contenu_a_identites_pres(modele, copie)
        cellule = copie["slides"][0]["elements"][0]["bindings"][1]             # cellule reliée à ZZTX10 XX
        assert (cellule["seriesId"], cellule["universeId"]) == ("fixture_taux|ZZTX10 XX|YIELD", "fixture_taux")
    assert snapshot(fichier, tid) == modele
    # modèle supprimé entre l'ouverture de la galerie et la création : refus clair, rien de créé, galerie à jour
    g = galerie(page, url)
    nb = len(page.evaluate("() => fetch('api/projets').then(r => r.json())"))
    page.evaluate("id => fetch('api/modeles/' + id, {method: 'DELETE'})", tid)
    autres = page.evaluate("() => fetch('api/modeles').then(r => r.json())")
    for m in autres:                                                           # galerie vide : message explicite attendu
        page.evaluate("id => fetch('api/modeles/' + id, {method: 'DELETE'})", m["templateId"])
    g.locator(f"[data-choisir-modele='{tid}']").click()
    page.locator("#creer-depuis-modele").click()
    etat = page.locator("#modeles-etat")
    etat.filter(has_text="n'existe plus").wait_for()
    assert "Aucune présentation n'a été créée" in etat.text_content()
    assert page.url.rstrip("/") == url and len(page.evaluate("() => fetch('api/projets').then(r => r.json())")) == nb
    assert "Aucun modèle disponible" in g.text_content() and page.locator("#creer-depuis-modele").is_disabled()
