"""Catalogue interne de modèles de benchmarks, indépendant des sources de marché."""
import math
import re
from datetime import date
from calendar import monthrange
from uuid import uuid4

from . import fichiers, projets

MODELE = {"id", "name", "type", "rate", "method"}


def erreur(model):
    if (not isinstance(model, dict) or model.keys() != MODELE
            or model["type"] != "annual-target" or not isinstance(model["id"], str)
            or not re.fullmatch(r"[a-z0-9-]{1,64}", model["id"])
            or not isinstance(model["name"], str) or not model["name"].strip() or len(model["name"]) > 80):
        return "Modèle de benchmark invalide."
    rate, method = model["rate"], model["method"]
    if (type(rate) not in (int, float) or abs(rate) > 1.7976931348623157e308
            or not math.isfinite(rate) or method not in ("linear", "compound")
            or rate < -100 or (method == "compound" and rate == -100)):
        return "Taux annuel hors domaine pour cette convention."
    return None


def _duree(start, end):
    def anniversaire(year):
        return date(year, start.month, min(start.day, monthrange(year, start.month)[1]))
    year = end.year
    if anniversaire(year) > end:
        year -= 1
    low = anniversaire(year)
    if low == end:
        return year - start.year
    return year - start.year + (end - low).days / (anniversaire(year + 1) - low).days


def controler_serie(serie, contenu, style, err):
    config = serie["synthetic"]
    if (not isinstance(config, dict) or config.keys() != MODELE | {"rule", "frequency", "anchor"}
            or erreur({key: config[key] for key in MODELE}) or not projets.jour_iso(config["anchor"])
            or not isinstance(config["rule"], dict) or contenu.get("xKind") != "date"
            or contenu.get("chartType") not in ("line", "area", "column") or contenu.get("benchmark") or style.get("stacking")):
        err("Série synthétique invalide.")
        return
    erreurs = []
    projets._erreurs_dates_liaison({"role": "series", "seriesId": "synthetic", "dateRule": config["rule"],
                                  "frequency": config["frequency"]}, "Série synthétique", erreurs, "chart")
    if erreurs:
        err(erreurs[0])
        return
    styles = style.get("seriesStyles") or {}
    ss = styles.get(serie.get("seriesKey")) or {}
    axis = style.get("axisY2" if ss.get("axis") == "secondary" else "axisY") or {}
    fmt = axis.get("format") or {}
    base = style.get("rebase") is True
    if base and (ss.get("chartType") or contenu.get("chartType")) not in ("line", "area"):
        err("La base 100 du benchmark exige une courbe ou une aire.")
        return
    if not base and fmt.get("kind") != "percent":
        err("Axe de série synthétique : pourcentage attendu.")
        return
    pts = serie.get("cachedPoints")
    if not isinstance(pts, list) or not 2 <= len(pts) <= 5000:
        err("Série synthétique : de 2 à 5 000 dates attendues.")
        return
    start = previous = None
    r = config["rate"] / 100
    for p in pts:
        if not isinstance(p, dict) or not projets.jour_iso(p.get("x")) or type(p.get("y")) not in (int, float):
            err("Point synthétique invalide.")
            return
        current = date.fromisoformat(p["x"])
        if previous is not None and current <= previous:
            err("Dates synthétiques non ordonnées.")
            return
        start = start or current
        previous = current
        try:
            t = _duree(start, current)
            v = r * t if config["method"] == "linear" else math.expm1(t * math.log1p(r))
            expected = 100 * (1 + v) if base else v if fmt.get("percentBasis") == "fraction" else 100 * v
            if v < -1 or not math.isfinite(100 * v) or not math.isclose(p["y"], expected, rel_tol=1e-12, abs_tol=0.0):
                raise ValueError()
        except (ValueError, OverflowError):
            err("Point synthétique incompatible avec les paramètres enregistrés.")
            return


def lire(settings):
    with fichiers.verrou(settings.data_dir):
        return fichiers.lire_json(settings.data_dir / "series_synthetiques.json", {"revision": 0, "models": []})


def enregistrer(settings, model, base):
    if not isinstance(model, dict):
        raise projets.ProjetInvalide("Modèle de benchmark invalide.")
    model = dict(model)
    creation = model.get("id") is None
    if creation:
        model["id"] = uuid4().hex
    message = erreur(model)
    if message:
        raise projets.ProjetInvalide(message)
    model["name"] = model["name"].strip()
    path = settings.data_dir / "series_synthetiques.json"
    with fichiers.verrou(settings.data_dir):
        catalog = fichiers.lire_json(path, {"revision": 0, "models": []})
        if type(base) is not int or base != catalog["revision"]:
            raise projets.Conflit("Catalogue modifié. Rechargez les modèles avant de réessayer.")
        current = catalog["models"]
        if creation:
            if len(current) >= 500:
                raise projets.ProjetInvalide("Le catalogue contient déjà 500 modèles.")
            current.append(model)
        else:
            index = next((i for i, item in enumerate(current) if item["id"] == model["id"]), -1)
            if index < 0:
                raise projets.ProjetInvalide("Modèle introuvable.")
            current[index] = model
        catalog["revision"] += 1
        fichiers.ecrire_json(path, catalog)
        return catalog
