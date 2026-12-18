"""TASK 21 (P04b) — accueil : « Ouvrir » (dans Trame) et le PPTX d'origine (vrai fichier) sans ambiguïté.
Depuis le patch Exporter : le PPTX d'origine se télécharge depuis la fenêtre « Exporter » de chaque présentation.

Vraie application (Edge), vrai import par l'API (rendu LibreOffice remplacé par le faux rendu des tests serveur).
Le seul .pptx réel est le fichier importé d'origine : sans lui (présentation vierge), la commande est inactive et
dit pourquoi. Pas d'export PowerPoint côté serveur.
"""
from tests.test_trame import _pptx
from test_panneau_donnees import trame  # noqa: F401 — serveur Trame de test et faux DataLoader
from test_slides_masquees_import import importer  # noqa: F401 — import réel d'un .pptx, faux rendu

VIERGE = """async () => (await (await fetch('api/projets', {method: 'POST', headers: {'Content-Type': 'application/json'},
  body: JSON.stringify({nom: 'Vierge TASK 21', auteur: 'Test'})})).json()).projectId"""


def exporter(page, pid):
    """Ouvre la fenêtre « Exporter » d'une présentation de l'accueil."""
    page.locator(f"#recentes [data-id='{pid}']").get_by_text("Exporter", exact=True).click()
    fenetre = page.locator("#modale-export")
    fenetre.wait_for(state="visible")
    return fenetre


def accueil(page, url, vue):
    page.goto(f"{url}/")
    page.locator(f"[data-vue='{vue}']").first.click()
    page.wait_for_selector("#recentes [data-id]")


def test_ouvrir_et_telecharger_pptx_distincts(importer):
    page, importe, _, url = importer
    m = importe(_pptx(), "Rapport.pptx")
    telechargements = []
    page.on("download", lambda d: telechargements.append(d))
    for vue in ("catalogue", "lignes"):                                        # cartes, puis liste
        accueil(page, url, vue)
        ligne = page.locator(f"#recentes [data-id='{m['projet_id']}']")
        assert ligne.get_by_text(".pptx", exact=True).count() == 0                  # plus de lien « .pptx » ambigu
        fenetre = exporter(page, m['projet_id'])
        commande = fenetre.get_by_text("Télécharger le PPTX d'origine", exact=True)
        assert commande.count() == 1
        assert "/api/depots/" in commande.get_attribute("href") and commande.get_attribute("download") is not None
        assert "tel qu'importé" in commande.get_attribute("title")
        fenetre.locator(".modal-footer [data-fermer-export]").click()
        ouvrir = ligne.locator("a.carte-projet-nom") if vue == "catalogue" else ligne.get_by_role("link", name="Ouvrir", exact=True)
        assert ouvrir.get_attribute("href").endswith(f"/projets/{m['projet_id']}")
        ouvrir.click()                                                         # ouverture normale dans Trame
        page.wait_for_selector(".dm-workspace-thumb")
        assert page.url.endswith(f"/projets/{m['projet_id']}")
    assert telechargements == []                                               # ouvrir ne télécharge rien


def test_telechargement_reel_unique_ou_commande_inactive(importer):
    page, importe, _, url = importer
    contenu = _pptx()
    m = importe(contenu, "Rapport.pptx")
    vierge = page.evaluate(VIERGE)
    telechargements = []
    page.on("download", lambda d: telechargements.append(d))
    accueil(page, url, "catalogue")
    # importée : le vrai fichier, une seule fois, sans quitter l'accueil
    exporter(page, m['projet_id']).get_by_text("Télécharger le PPTX d'origine", exact=True).click()
    page.wait_for_timeout(1500)
    assert len(telechargements) == 1
    d = telechargements[0]
    assert d.suggested_filename == "Rapport.pptx"
    with open(d.path(), "rb") as f:
        recu = f.read()
    assert recu == contenu and recu[:2] == b"PK"                               # le .pptx importé, octet pour octet
    assert page.url.rstrip("/") == url.rstrip("/")
    page.keyboard.press("Escape")
    # vierge : aucun PPTX d'origine ; export PowerPoint coupé sur ce serveur : bouton masqué, aucun fichier, aucune navigation
    fenetre = exporter(page, vierge)
    assert fenetre.get_by_text("Télécharger le PPTX d'origine", exact=True).count() == 0
    b = fenetre.locator("[data-export-pptx]")
    assert b.is_hidden()
    page.wait_for_timeout(1000)
    assert len(telechargements) == 1 and page.url.rstrip("/") == url.rstrip("/")
