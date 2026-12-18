"""P11-37 B : chemin Excel absolu entre guillemets, dans la VRAIE interface « Lier un objet Excel » (saisie réelle au clavier,
collage par insertion de texte, perte de focus réelle). Classeur SYNTHÉTIQUE dans une racine de recette temporaire : aucun
classeur de production, aucune racine réelle. Vérifie aussi que les champs Feuille et Nom de l'objet ne sont jamais remplis
par le chemin. Le test s'exécute à l'identique sur la version de départ (V173) et sur la version corrigée."""
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_p10_d3_d4_d5_excel_workspace import CREER, attendre_statuts, classeur, env, page  # noqa: E402,F401
from conftest import navigateur  # noqa: E402,F401
import test_phase5_sidebar_donnees as t5  # noqa: E402

PREUVES = os.environ.get("TRAME_P11_37_PREUVES")
JOURNAL = []


def cap(page, nom):
    if PREUVES:
        d = Path(PREUVES) / "captures"
        d.mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(d / f"{nom}.png"), animations="disabled")


def ouvrir_creation(page, env):
    page.goto(f"{env['base']}/donnees")
    page.wait_for_function("window.DeckMaker && DeckMaker.utils")
    pid = page.evaluate(CREER)
    page.goto(f"{env['base']}/projets/{pid}")
    page.wait_for_selector(".dm-workspace-slide")
    page.locator("button.dm-xl-ribbon-btn").click()
    attendre_statuts(page)
    page.locator("[data-act=import]").click()
    page.wait_for_selector(".dm-xl-window")
    return pid


def saisir_chemin(page, texte, mode="saisie"):
    """Saisie réelle : focus dans le champ, texte tapé ou collé (insertion), puis perte de focus (Tab) comme un utilisateur."""
    champ = page.locator(".dm-xl-window input[name=file]")
    champ.click()
    champ.press("Control+A")
    champ.press("Delete")
    if mode == "saisie":
        page.keyboard.type(texte, delay=0)
    else:
        page.keyboard.insert_text(texte)   # même événement `input` qu'un collage (Ctrl+V)
    page.keyboard.press("Tab")
    page.wait_for_timeout(700)


def etat(page):
    return page.evaluate("""() => { const w = document.querySelector('.dm-xl-window'); const v = n => w.querySelector('[name=' + n + ']').value;
        return { file: v('file'), sheet: v('sheet'), object: v('object'), msg: w.querySelector('.dm-xl-msg').textContent,
                 feuilles: [...document.querySelectorAll('#dm-xl-sheets option')].map(o => o.value),
                 objets: [...document.querySelectorAll('#dm-xl-objects option')].map(o => o.value) }; }""")


@pytest.fixture(scope="module")
def fichier(env):
    d = env["racine"] / "Dossier avec espaces"
    d.mkdir(parents=True, exist_ok=True)
    f = d / "TEST.xlsx"
    classeur(str(f), [("Fonds A", 1.0), ("Fonds B", 2.0)])
    return f


FORMES = {
    "droits": lambda p: '"' + p + '"',
    "droits-espaces-exterieurs": lambda p: '   "' + p + '"   ',
    "droits-espaces-dans-guillemets": lambda p: '" ' + p + ' "',
    "typographiques": lambda p: "“" + p + "”",
    "sans-guillemets": lambda p: p,
}


@pytest.mark.parametrize("forme", list(FORMES))
@pytest.mark.parametrize("mode", ["saisie", "collage"])
def test_chemin_accepte_champs_propres(page, env, fichier, forme, mode):
    pid = ouvrir_creation(page, env)
    page.locator(".dm-xl-window input[name=name]").fill("Chemin " + forme)
    saisir_chemin(page, FORMES[forme](str(fichier)), mode)
    e = etat(page)
    JOURNAL.append({"forme": forme, "mode": mode, "etat": e})
    cap(page, f"chemin-{forme}-{mode}")
    assert e["sheet"] == "" and e["object"] == "", e   # jamais le chemin dans Feuille / Nom de l'objet
    assert "Perf" in e["feuilles"], e
    assert not e["msg"].startswith("Emplacement") and "invalide" not in e["msg"], e
    page.locator(".dm-xl-window input[name=sheet]").fill("Perf")
    page.locator(".dm-xl-window input[name=object]").fill("T_Indices")
    page.locator(".dm-xl-window input[name=object]").dispatch_event("input")
    page.locator(".dm-xl-window button[type=submit]").click()
    page.wait_for_selector(".dm-xl-window", state="detached", timeout=15000)
    attendre_statuts(page)
    page.locator(".dm-xl-close").click()
    p = t5.enregistrer_et_lire(page, pid)
    lien = next(x["excelLink"] for x in p["slides"][0]["elements"] if x.get("excelLink"))
    assert lien["source"]["root"] == "Recette" and lien["source"]["path"] == "Dossier avec espaces/TEST.xlsx", lien["source"]


@pytest.mark.parametrize("saisie", ['"{p}', '{p}"', '""{p}""', "“{p}", "{p}”", "“{p}\"", '"{p}”', '"" ', '"'])
def test_guillemets_mal_apparies_refuses(page, env, fichier, saisie):
    ouvrir_creation(page, env)
    saisir_chemin(page, saisie.replace("{p}", str(fichier)), "collage")
    e = etat(page)
    JOURNAL.append({"refus": saisie, "etat": e})
    assert e["feuilles"] == [] and e["sheet"] == "" and e["object"] == "", e
    assert e["msg"], e   # un message explicite, jamais un classeur lu


def test_hors_racine_entre_guillemets_refuse(page, env, fichier, tmp_path):
    hors = tmp_path / "Hors racine.xlsx"
    classeur(str(hors), [("X", 1.0)])
    ouvrir_creation(page, env)
    saisir_chemin(page, '"' + str(hors) + '"', "collage")
    e = etat(page)
    JOURNAL.append({"hors_racine": True, "etat": e})
    assert e["feuilles"] == [] and "non autoris" in e["msg"], e
    assert str(tmp_path) not in e["msg"]   # le chemin du serveur n'est jamais renvoyé


def test_zz_ecrire_journal():
    if PREUVES:
        d = Path(PREUVES)
        d.mkdir(parents=True, exist_ok=True)
        (d / "journal-chemins-ui.json").write_text(json.dumps(JOURNAL, ensure_ascii=False, indent=1), encoding="utf-8")
