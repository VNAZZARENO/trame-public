"""Démonstration : DataLoader simulé en mémoire et deck d'exemple, sans réseau ni donnée réelle.

`dataloader(chemin)` répond aux cinq lectures de `donnees.py` (/universes, /labels, /universes/<u>/members,
/universes/<u>/quality, /universes/<u>/series) avec les formes du vrai DataLoader. Trois univers fictifs : actions
(cours quotidiens), indices (quotidiens) et macro (mensuelle). Valeurs déterministes : une marche aléatoire par
série, graine = crc32 du ticker ; la même série a les mêmes valeurs à chaque démarrage.

`deck_exemple()` construit un .pptx (python-pptx) avec des graphes et un tableau natifs ; `amorcer` le dépose au
premier démarrage, pour que la démo montre l'import (reconstruction en objets modifiables).
"""
from __future__ import annotations

import io
import math
import random
import zlib
from datetime import date, datetime, timedelta
from functools import lru_cache
from urllib.parse import parse_qs, urlparse
from zoneinfo import ZoneInfo

from fastapi import HTTPException

DEBUT = date(2019, 1, 2)
ETIQUETTES = [{"id": "actions", "libelle": "Actions"}, {"id": "indices", "libelle": "Indices"},
              {"id": "macro", "libelle": "Macroéconomie"}]
# univers → (nom, description, étiquettes, fréquence, membres [(ticker, nom, niveau initial, volatilité annuelle, dérive)])
UNIVERS = {
    "demo_actions": ("Actions fictives", "Huit sociétés fictives, cours de clôture quotidiens.", ["actions"], "quotidienne", [
        ("ALPH XX", "Alpha Industrie", 48.0, 0.24, 0.07), ("BETA XX", "Beta Énergie", 22.5, 0.30, 0.03),
        ("GAMM XX", "Gamma Santé", 131.0, 0.19, 0.09), ("DELT XX", "Delta Banque", 9.8, 0.28, 0.05),
        ("EPSI XX", "Epsilon Logiciels", 74.0, 0.33, 0.14), ("ZETA XX", "Zeta Télécom", 15.2, 0.20, 0.01),
        ("ETAL XX", "Eta Luxe", 412.0, 0.26, 0.10), ("THET XX", "Theta Chimie", 61.0, 0.22, 0.04)]),
    "demo_indices": ("Indices fictifs", "Deux indices actions fictifs, niveaux quotidiens.", ["indices", "actions"], "quotidienne", [
        ("DEMO50 Index", "Indice Démo 50", 3200.0, 0.17, 0.06),
        ("DEMOSC Index", "Indice Démo petites capitalisations", 1450.0, 0.21, 0.05)]),
    "demo_macro": ("Macro fictive", "Séries macroéconomiques fictives, fins de mois.", ["macro"], "mensuelle", [
        ("DEMOCPI Index", "Inflation fictive (glissement annuel, %)", 1.4, 0.0, 0.0),
        ("DEMOUNE Index", "Chômage fictif (%)", 8.6, 0.0, 0.0),
        ("DEMO10Y Govt", "Taux fictif à 10 ans (%)", 0.7, 0.0, 0.0)]),
}
CHAMP = "PX_LAST"


def _hier() -> date:
    return datetime.now(ZoneInfo("Europe/Paris")).date() - timedelta(days=1)


def _jours(frequence: str) -> list[date]:
    fin, d, sortie = _hier(), DEBUT, []
    if frequence == "mensuelle":   # dernier jour de chaque mois terminé
        while True:
            suivant = date(d.year + d.month // 12, d.month % 12 + 1, 1)
            if suivant - timedelta(days=1) > fin:
                return sortie
            sortie.append(suivant - timedelta(days=1)); d = suivant
    while d <= fin:
        if d.weekday() < 5:
            sortie.append(d)
        d += timedelta(days=1)
    return sortie


@lru_cache(maxsize=64)
def _serie(univers: str, ticker: str, jour: str) -> tuple[tuple[str, ...], tuple[float, ...]]:
    """(dates, valeurs) d'une série ; `jour` (hier) dans la clé du cache : la série s'allonge chaque jour."""
    _, _, _, frequence, membres = UNIVERS[univers]
    _, _, niveau, vol, derive = next(m for m in membres if m[0] == ticker)
    alea = random.Random(zlib.crc32(ticker.encode()))
    jours = _jours(frequence)
    valeurs, x = [], niveau
    if frequence == "quotidienne":   # marche géométrique : rendement journalier ~ N(dérive, vol)
        dt = 1 / 252
        for _ in jours:
            x *= math.exp((derive - vol * vol / 2) * dt + vol * math.sqrt(dt) * alea.gauss(0, 1))
            valeurs.append(round(x, 2))
    else:   # macro : processus autorégressif autour d'un niveau qui glisse lentement
        cible = niveau
        for i, _ in enumerate(jours):
            cible = niveau + (1.6 if "CPI" in ticker else 1.2 if "10Y" in ticker else -1.4) * math.sin(i / 40)
            x = x + 0.25 * (cible - x) + alea.gauss(0, 0.12)
            valeurs.append(round(x, 2))
    return tuple(d.isoformat() for d in jours), tuple(valeurs)


def _univers_ou_404(nom: str):
    if nom not in UNIVERS:
        raise HTTPException(404, f"Univers inconnu : {nom}")
    return UNIVERS[nom]


def dataloader(chemin: str, delai: float = 0):
    """Remplace `app.state.dataloader` : mêmes chemins et mêmes formes que l'API du DataLoader."""
    url = urlparse(chemin)
    morceaux = url.path.strip("/").split("/")
    hier = _hier().isoformat()
    if morceaux == ["universes"]:
        return [{"universe": u, "name": nom, "description": desc, "labels": etiquettes, "in_store": True, "data_age_bd": 1,
                 "last_run": {"status": "ok", "finished_at": f"{hier}T22:00:00+01:00"}}
                for u, (nom, desc, etiquettes, _, _) in UNIVERS.items()]
    if morceaux == ["labels"]:
        return ETIQUETTES
    if len(morceaux) == 3 and morceaux[0] == "universes":
        u = morceaux[1]
        _, _, _, frequence, membres = _univers_ou_404(u)
        if morceaux[2] == "members":
            return [{"ticker": t, "name": nom, "description": "Série fictive (démonstration)", "status": "active",
                     "first_valid": _serie(u, t, hier)[0][0], "last_valid": _serie(u, t, hier)[0][-1]}
                    for t, nom, *_ in membres]
        if morceaux[2] == "quality":
            dates = _serie(u, membres[0][0], hier)[0]
            return [{"field": CHAMP, "first_date": dates[0], "last_date": dates[-1], "frequency": frequence,
                     "update_frequency": "quotidienne", "missing_active": []}]
        if morceaux[2] == "series":
            q = parse_qs(url.query)
            champ, ticker = (q.get("field") or [""])[0], (q.get("tickers") or [""])[0]
            if champ != CHAMP or ticker not in {m[0] for m in membres}:
                return {"dates": [], "tickers": []}
            dates, valeurs = _serie(u, ticker, hier)
            return {"dates": list(dates), "tickers": [ticker], ticker: list(valeurs)}
    raise HTTPException(404, f"Chemin inconnu du DataLoader de démonstration : {chemin}")


# -- deck d'exemple -----------------------------------------------------------------------------------------------------

def deck_exemple() -> bytes:
    """Petit deck 16:9 : titre, courbe, barres, tableau et anneau, avec des valeurs fictives figées."""
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
    from pptx.util import Inches, Pt

    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    titre_seul = prs.slide_layouts[5]

    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = "Revue de marché"
    s.placeholders[1].text = "Démonstration · toutes les données sont fictives"

    def titre(slide, texte):
        slide.shapes.title.text = texte
        slide.shapes.title.text_frame.paragraphs[0].runs[0].font.size = Pt(30)

    mois = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]
    s = prs.slides.add_slide(titre_seul); titre(s, "Indices fictifs, base 100")
    d = CategoryChartData(); d.categories = mois
    d.add_series("Indice Démo 50", (100, 101.8, 103.1, 102.2, 104.9, 106.3, 105.1, 107.8, 108.4, 110.2, 109.7, 112.0))
    d.add_series("Indice Démo petites capitalisations", (100, 99.1, 101.4, 103.9, 102.8, 105.6, 107.9, 106.2, 109.8, 111.5, 113.1, 115.4))
    g = s.shapes.add_chart(XL_CHART_TYPE.LINE, Inches(0.7), Inches(1.6), Inches(8.2), Inches(5.3), d).chart
    g.has_legend, g.legend.position, g.legend.include_in_layout = True, XL_LEGEND_POSITION.BOTTOM, False
    zone = s.shapes.add_textbox(Inches(9.2), Inches(1.8), Inches(3.6), Inches(4.5)).text_frame
    zone.word_wrap = True
    zone.text = "Commentaire"
    for ligne in ("Les deux indices progressent sur l'année.", "Les petites capitalisations finissent devant.",
                  "Reliez ces courbes au catalogue de démonstration : « Données » dans le Workspace."):
        p = zone.add_paragraph(); p.text = ligne; p.font.size = Pt(14)

    s = prs.slides.add_slide(titre_seul); titre(s, "Performance par société (fictive, %)")
    d = CategoryChartData(); d.categories = ["Alpha", "Beta", "Gamma", "Delta", "Epsilon", "Zeta", "Eta", "Theta"]
    d.add_series("Année", (7.2, -3.1, 11.4, 4.8, 18.9, -0.6, 9.7, 2.3))
    d.add_series("Trimestre", (1.9, -2.2, 3.5, 0.4, 6.1, 1.2, -1.4, 0.8))
    g = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.7), Inches(1.6), Inches(11.9), Inches(5.4), d).chart
    g.has_legend, g.legend.position, g.legend.include_in_layout = True, XL_LEGEND_POSITION.BOTTOM, False

    s = prs.slides.add_slide(titre_seul); titre(s, "Indicateurs fictifs")
    lignes = [("Société", "Cours", "Var. 1 an", "PER"), ("Alpha Industrie", "51,46", "7,2 %", "14,1"),
              ("Gamma Santé", "145,93", "11,4 %", "21,7"), ("Epsilon Logiciels", "87,99", "18,9 %", "33,0"),
              ("Eta Luxe", "451,96", "9,7 %", "27,4"), ("Zeta Télécom", "15,11", "-0,6 %", "11,2")]
    t = s.shapes.add_table(len(lignes), 4, Inches(0.7), Inches(1.7), Inches(8.0), Inches(3.6)).table
    for i, ligne in enumerate(lignes):
        for j, v in enumerate(ligne):
            t.cell(i, j).text = v
    d = CategoryChartData(); d.categories = ["Actions", "Obligations", "Monétaire", "Autres"]
    d.add_series("Allocation", (0.58, 0.27, 0.10, 0.05))
    g = s.shapes.add_chart(XL_CHART_TYPE.DOUGHNUT, Inches(9.0), Inches(1.5), Inches(3.9), Inches(4.2), d).chart
    g.has_legend, g.legend.position, g.legend.include_in_layout = True, XL_LEGEND_POSITION.BOTTOM, False

    sortie = io.BytesIO(); prs.save(sortie)
    return sortie.getvalue()


def amorcer(reglages, lancer) -> str | None:
    """Premier démarrage de la démo (ni dépôt ni présentation) : dépose le deck d'exemple. Renvoie l'id du dépôt."""
    import shutil

    from trame import magasin, projets
    if magasin.lister_depots(reglages) or projets.lister(reglages):
        return None
    if not (shutil.which("soffice") and shutil.which("pdftoppm")):   # l'import aboutit ; seuls les aperçus d'origine manquent
        print("Démo : LibreOffice (soffice) ou pdftoppm absent : import sans rendu des diapositives d'origine.")
    manifeste = magasin.creer_depot(reglages, "revue-de-marche-demo.pptx", deck_exemple(), "Démo")
    lancer(manifeste["id"])
    return manifeste["id"]
