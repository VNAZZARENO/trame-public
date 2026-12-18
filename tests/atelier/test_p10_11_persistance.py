"""P10-11 — persistance : duplication (réglages de l'axe X copiés, aucune référence partagée), graphique verrouillé (le cadenas
protège la géométrie : les réglages d'axe restent possibles, comme les autres réglages de style), ancien projet sans clé nouvelle
(rendu historique, aucune clé ajoutée par un simple affichage ou une sauvegarde)."""
import json

from banc_phase4 import ws  # noqa: F401
from test_panneau_donnees import trame  # noqa: F401
from test_task07_avance import serveur
from test_p10_11_echelle_temporelle import fabriquer, JAN
from test_p10_11_menu_axes import MENU, ouvrir_menu, element, enregistrer
from test_p10_11_complements import poser

REGLAGES = {"timeScale": "time", "labelFormat": "day", "title": "Date", "ticks": {"mode": "smart", "keepLast": True, "majorStep": 1, "majorUnit": "months"}}


def test_duplication_copie_les_reglages_sans_reference_partagee(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-courbe']")
    fabriquer(page, pid, "el-courbe", {"s1": JAN}, REGLAGES)
    avant = {e["elementId"] for s in serveur(page, pid)["slides"] for e in s["elements"]}
    page.locator(".dm-workspace-slide [data-dm-element-id='el-courbe']").click()
    page.keyboard.press("Control+d")
    page.wait_for_function("n => document.querySelectorAll('.dm-workspace-slide [data-dm-element-id]').length > n", arg=len(avant))
    p = enregistrer(page, pid)
    copie = next(e for s in p["slides"] for e in s["elements"] if e["elementId"] not in avant and e["kind"] == "chart")
    origine = element(p, "el-courbe")
    assert copie["style"]["axisX"] == origine["style"]["axisX"] and copie["style"]["axisX"]["timeScale"] == "time"
    # la copie est indépendante : modifier son axe ne touche pas l'original
    ouvrir_menu(page, copie["elementId"])
    page.locator(f"{MENU} [data-dm-ax=x-labelFormat]").select_option("full")
    page.keyboard.press("Escape")
    p2 = enregistrer(page, pid)
    assert element(p2, copie["elementId"])["style"]["axisX"]["labelFormat"] == "full"
    assert element(p2, "el-courbe")["style"]["axisX"] == origine["style"]["axisX"]


def test_graphique_verrouille_reglages_d_axe_et_geometrie(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-courbe']")
    fabriquer(page, pid, "el-courbe", {"s1": JAN}, {"timeScale": "time"})
    poser(page, pid, "el-courbe", lambda e: e.update(locked=True))
    avant = element(serveur(page, pid), "el-courbe")
    ouvrir_menu(page, "el-courbe")
    page.locator(f"{MENU} [data-dm-ax=x-labelFormat]").select_option("full")
    page.keyboard.press("Escape")
    apres = element(enregistrer(page, pid), "el-courbe")
    assert apres["layout"] == avant["layout"] and apres["locked"] is True and apres["content"] == avant["content"]   # géométrie et données intactes
    print("VERROUILLE labelFormat ->", apres["style"]["axisX"].get("labelFormat"))


def test_ancien_projet_sans_cle_nouvelle_reste_identique_apres_affichage_et_sauvegarde(ws):  # noqa: F811
    page, pid = ws()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-courbe']")
    avant = serveur(page, pid)
    ax0 = json.dumps(element(avant, "el-courbe")["style"]["axisX"], sort_keys=True)
    assert "timeScale" not in ax0 and "ticks" not in ax0
    ouvrir_menu(page, "el-courbe")                                                 # simple consultation du menu
    page.keyboard.press("Escape")
    page.locator("[data-ref=btnSave]").click()
    page.reload()
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id='el-courbe'] svg")
    assert json.dumps(element(serveur(page, pid), "el-courbe")["style"]["axisX"], sort_keys=True) == ax0
