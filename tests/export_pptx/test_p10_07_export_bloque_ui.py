"""P10-07 sécurité d'export — parcours réel dans le Workspace : la boîte « Contrôle avant export » présente le blocage (slide + graphique) et
ne propose AUCUN téléchargement ; après correction de la légende, le téléchargement est de nouveau proposé. Serveur réel, données synthétiques."""
from __future__ import annotations

import os
import re

from trame import conversion, projets
from test_p10_d12_d13_export import navigateur, _serveur, par_nom, reglages, source, sync_api   # noqa: F401


def projet(tmp, taille):
    r = reglages(tmp)
    src = tmp / "source.pptx"
    source(src)
    m, _ = conversion.convertir(r, src, None, src.name)
    col = par_nom(m)["COL"]
    col["style"].pop("layout", None)
    col["layout"].update(width=120 / 960, height=100 / 540)          # recette Office : cadre effectif 90 x 100 pt
    col["style"].update(showLegend=True, legendPosition="bottom", legendStyle={"fontSizePt": taille})
    return r, m


def ouvrir(navigateur, adresse, pid, nom):
    ctx = navigateur.new_context(viewport={"width": 1600, "height": 1000}, accept_downloads=True)
    ctx.add_init_script("localStorage.setItem('trame-nom', JSON.stringify('Test'))")
    page = ctx.new_page()
    page.goto(f"{adresse}/projets/{pid}")
    page.wait_for_selector(".dm-workspace-slide [data-dm-element-id]")
    page.locator("[data-ref=btnExport]").click()
    dialogue = page.locator(".dm-workspace-dialog")
    sync_api.expect(dialogue).to_contain_text(re.compile("Contrôle avant export PowerPoint|Export PowerPoint impossible"), timeout=20000)
    preuves = os.environ.get("TRAME_P6_AUDIT_DIR")
    if preuves:
        page.wait_for_timeout(800)
        dialogue.screenshot(path=os.path.join(preuves, f"P10-07-export-{nom}.png"))
    return ctx, dialogue


def test_dialogue_bloque_puis_autorise(navigateur, tmp_path):  # noqa: F811
    srv, r, adresse = _serveur(tmp_path / "srv")
    _, m = projet(tmp_path, 30)
    p = projets.creer(r, m, "Sécurité export")
    ctx, dialogue = ouvrir(navigateur, adresse, p["projectId"], "bloque")
    texte = dialogue.inner_text()
    nom = par_nom(m)["COL"]["name"]
    assert "Export PowerPoint impossible" in texte and "la légende est trop grande" in texte and nom in texte and "Slide 1" in texte, texte
    telecharger = dialogue.get_by_role("button", name=re.compile("télécharger", re.I))
    assert telecharger.count() == 0 or all(not telecharger.nth(i).is_enabled() for i in range(telecharger.count())), texte   # aucun téléchargement
    ctx.close()
    # correction : légende réduite → téléchargement proposé
    m2 = projets.lire(r, p["projectId"])
    par_nom(m2)["COL"]["style"]["legendStyle"] = {"fontSizePt": 9}
    p2 = projets.creer(r, m2, "Sécurité export corrigé")
    ctx, dialogue = ouvrir(navigateur, adresse, p2["projectId"], "autorise_apres_correction")
    assert "la légende est trop grande" not in dialogue.inner_text()
    sync_api.expect(dialogue.get_by_role("button", name=re.compile("(Confirmer et )?télécharger", re.I)).last).to_be_enabled()
    ctx.close()
    srv.should_exit = True
