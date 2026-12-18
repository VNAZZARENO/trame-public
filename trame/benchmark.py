"""P11-36 — benchmark synthétique : contrôle STRICT de la configuration enregistrée et état d'automatisation (côté serveur).

Miroir de `static/js/atelier/benchmark-engine.js` (validateStored, statusOf) : le moteur financier reste dans le navigateur
(aperçu et recalcul à partir des séries lues du DataLoader) ; le serveur ne recalcule rien, il valide ce qui est enregistré,
l'exporte tel quel (courbes natives) et signale l'état d'automatisation à l'export (`pit.automatisations`).
"""
from __future__ import annotations

import math
import re
from datetime import date

CONTRAT = "trame-benchmark-1"
REBALANCEMENTS = ("daily", "monthly", "quarterly", "yearly", "none")
DEVISES = ("EUR", "USD", "GBP", "CHF", "JPY", "CAD", "AUD", "SEK", "NOK", "DKK")
NATURES = ("price", "total", "unknown")
PERIODES = ("ytd", "1y", "3y", "5y", "max", "custom")
CLES = ("contract", "name", "components", "rebalance", "currency", "period", "compare", "fx", "calc")
MAX_COMPOSANTS = 12
_JOUR = re.compile(r"(19|20|21)\d{2}-\d{2}-\d{2}")


def _jour(v) -> bool:
    if not (isinstance(v, str) and _JOUR.fullmatch(v)):
        return False
    try:
        date.fromisoformat(v)
        return True
    except ValueError:
        return False


def _serie(v) -> bool:
    return isinstance(v, str) and len(v.split("|")) == 3 and all(v.split("|"))


def _nombre(v) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


def controler(cfg, err) -> None:
    """Appelle `err(message)` pour chaque écart (mêmes règles que validateStored côté navigateur)."""
    if not isinstance(cfg, dict):
        return err("content.benchmark : objet attendu")
    for cle in cfg:
        if cle not in CLES:
            err(f"content.benchmark : clé inconnue « {cle} »")
    if cfg.get("contract") != CONTRAT:
        err("content.benchmark.contract : contrat de benchmark inconnu")
    nom = cfg.get("name")
    if not (isinstance(nom, str) and nom.strip() and len(nom) <= 80):
        err("content.benchmark.name : nom de 1 à 80 caractères attendu")
    comps = cfg.get("components")
    if not (isinstance(comps, list) and 1 <= len(comps) <= MAX_COMPOSANTS):
        return err(f"content.benchmark.components : de 1 à {MAX_COMPOSANTS} séries attendues")
    vus, total = set(), 0.0
    for i, c in enumerate(comps):
        ch = f"content.benchmark.components[{i}]"
        if not isinstance(c, dict):
            err(f"{ch} : objet attendu")
            continue
        for cle in c:
            if cle not in ("seriesId", "weight", "currency", "nature", "levelConfirmed"):
                err(f"{ch} : clé inconnue « {cle} »")
        if "levelConfirmed" in c and not isinstance(c["levelConfirmed"], bool):
            err(f"{ch}.levelConfirmed : booléen attendu")
        if not _serie(c.get("seriesId")):
            err(f"{ch}.seriesId : identifiant univers|ticker|champ attendu")
        elif c["seriesId"] in vus:
            err(f"{ch}.seriesId : série en double")
        else:
            vus.add(c["seriesId"])
        p = c.get("weight")
        if not (_nombre(p) and 0 <= p <= 100):
            err(f"{ch}.weight : de 0 à 100 attendu (ni vente à découvert ni levier)")
        else:
            total += p
        if c.get("currency") not in DEVISES:
            err(f"{ch}.currency : devise inconnue")
        if c.get("nature") not in NATURES:
            err(f"{ch}.nature : price, total ou unknown attendu")
    if abs(total - 100) > 1e-7:
        err("content.benchmark.components : la somme des poids doit être égale à 100 %")
    if cfg.get("rebalance") not in REBALANCEMENTS:
        err("content.benchmark.rebalance : fréquence inconnue")
    if cfg.get("currency") not in DEVISES:
        err("content.benchmark.currency : devise de référence inconnue")
    per = cfg.get("period")
    if not (isinstance(per, dict) and per.get("kind") in PERIODES):
        err("content.benchmark.period : période inconnue")
    else:
        for cle in per:
            if cle not in ("kind", "start", "end"):
                err(f"content.benchmark.period : clé inconnue « {cle} »")
        if per["kind"] == "custom" and not (_jour(per.get("start")) and _jour(per.get("end")) and per["start"] < per["end"]):
            err("content.benchmark.period : début et fin valides, début avant fin")
    cmp_ = cfg.get("compare")
    if cmp_ is not None:
        if not (isinstance(cmp_, dict) and _serie(cmp_.get("seriesId")) and cmp_.get("currency") in DEVISES and cmp_.get("nature") in NATURES
                and set(cmp_) <= {"seriesId", "currency", "nature", "levelConfirmed"} and isinstance(cmp_.get("levelConfirmed", False), bool)):
            err("content.benchmark.compare : série, devise et nature valides attendues")
    fx = cfg.get("fx", {})
    if not isinstance(fx, dict):
        err("content.benchmark.fx : objet attendu")
    else:
        for paire, f in fx.items():
            if not (isinstance(f, dict) and _serie(f.get("seriesId")) and f.get("quote") in ("ref_per_local", "local_per_ref") and set(f) <= {"seriesId", "quote"}):
                err(f"content.benchmark.fx[{paire}] : série de change et sens valides attendus")
        ref = cfg.get("currency")
        for s in (comps if isinstance(comps, list) else []) + ([cmp_] if isinstance(cmp_, dict) else []):
            loc = s.get("currency") if isinstance(s, dict) else None
            if loc in DEVISES and ref in DEVISES and loc != ref and f"{loc}/{ref}" not in fx:
                err(f"content.benchmark.fx : série de change {loc}/{ref} manquante")
    calc = cfg.get("calc")
    if calc is not None:
        if not (isinstance(calc, dict) and calc.get("state") in ("ok", "partial") and all(_jour(calc.get(k)) for k in ("pit", "start", "end", "requestedStart", "requestedEnd"))
                and isinstance(calc.get("observations"), int) and not isinstance(calc.get("observations"), bool) and calc["observations"] >= 2
                and _nombre(calc.get("perf")) and isinstance(calc.get("components"), list) and isinstance(calc.get("warnings"), list)):
            err("content.benchmark.calc : trace du dernier calcul invalide")
        else:
            for r in calc["components"] + (calc["others"] if isinstance(calc.get("others"), list) else []):
                if not isinstance(r, dict):
                    err("content.benchmark.calc : trace d'une série invalide")
                elif "fp" in r and not (isinstance(r["fp"], str) and r["fp"] and isinstance(r.get("n"), int) and not isinstance(r.get("n"), bool) and r["n"] >= 1
                                        and _jour(r.get("from")) and _jour(r.get("to")) and r["from"] <= r["to"]):
                    err("content.benchmark.calc : empreinte historique invalide")


def empreintes(calc: dict) -> bool:
    """Chaque série de la trace porte-t-elle son empreinte historique ? (absente des benchmarks V156 : intégrité non certifiée)"""
    comps = calc.get("components")
    if not isinstance(comps, list) or not comps:
        return False
    autres = calc.get("others") if isinstance(calc.get("others"), list) else []
    return all(isinstance(r, dict) and isinstance(r.get("fp"), str) and r["fp"] and isinstance(r.get("n"), int) and _jour(r.get("from")) and _jour(r.get("to"))
               for r in comps + autres)


def relative(cfg: dict) -> bool:
    return isinstance(cfg.get("period"), dict) and cfg["period"].get("kind") != "custom"


def etat(cfg: dict, jour: str) -> str:
    """État de l'automatisation (valeurs de `pit.ETATS`). Jamais « à jour » si le calcul est partiel ; une période fixe ne masque ni une
    absence de calcul ni un calcul partiel (« erreur » : séries incomplètes ou anciennes, jamais certifié à jour)."""
    calc = cfg.get("calc")
    if not isinstance(calc, dict):
        return "jamais"
    if calc.get("state") != "ok":
        return "erreur"
    if not empreintes(calc):
        return "perimee"   # benchmark V156 : valeurs conservées, recalcul demandé avant de certifier l'intégrité historique
    if relative(cfg):
        return "a_jour" if calc.get("pit") == jour else "perimee"
    return "fixe"
