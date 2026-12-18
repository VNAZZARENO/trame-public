"""P10-10 dernier micro-patch — D2-B dans le VRAI moteur JavaScript : un titre manuel dont le coin est compatible mais dont le texte dépasse les marges est
signalé (data-margins-conflict) sans être déplacé ; titre compatible : aucun signalement ; positions enregistrées intactes. Données synthétiques."""
import json

from test_p5_batch3_clipboard import app, trame, save  # noqa: F401
from test_p10_01_composants_graphiques import creer, graphe, element
from test_p10_01_correctifs_d1_d10 import modifier_el
from test_p6_batch02_textes import capture
from test_p10_10_cloture import attrs, propre, MARGES

TITRE_LONG = "Titre très long qui dépasse largement à droite du graphique complet"


def preparer(page, pid, titre, lay, marges="e.style.chartMargins = { mode: 'custom', top: 30, right: 30, bottom: 30, left: 30 };"):
    modifier_el(page, pid, "ga", "e.style.title = %s; e.style.showTitle = true; %s e.style.layout = %s;" % (json.dumps(titre), marges, json.dumps(lay)))


def test_d2b_titre_manuel_debordant_signale_sans_deplacement(app):  # noqa: F811
    page, pid = app()
    creer(page, pid, [graphe("ga", w=320 / 960, h=220 / 540)])
    lay = {"title": {"x": 40 / 320, "y": 0.2}}                                                   # coin compatible (x >= 30 pt, y >= 30 pt)
    preparer(page, pid, TITRE_LONG, lay)
    assert attrs(page)["conflict"] == "title", attrs(page)                                       # texte dépassant à droite
    capture(page, "P10-10-D2B-titre-debordant")
    assert element(page, pid, "ga")["style"]["layout"] == lay                                    # position enregistrée strictement intacte
    preparer(page, pid, "Court", lay)
    assert propre(attrs(page)) == {}                                                             # entièrement compatible : aucun signalement
    preparer(page, pid, "Court", {"title": {"x": 40 / 320, "y": (220 - 30 - 2) / 220}})          # dépassement inférieur
    assert attrs(page)["conflict"] == "title"
    preparer(page, pid, TITRE_LONG, {"title": {"x": 0.0, "y": 0.2}})                             # coin hors marge gauche (comportement existant)
    assert attrs(page)["conflict"] == "title"
    modifier_el(page, pid, "ga", "delete e.style.layout;")                                       # retour volontaire à l'automatique
    assert propre(attrs(page)) == {}
