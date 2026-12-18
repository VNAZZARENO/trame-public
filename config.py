"""Réglages de Trame, surchargés par l'environnement (TRAME_*)."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
FREQUENCES_TOLERANCE = ("daily", "weekly", "monthly", "quarterly", "semiannual", "annual", "irregular", "unknown")


ACTIF = ("1", "true", "yes", "oui", "on", "enabled")
INACTIF = ("0", "false", "no", "non", "off", "disabled")


def _active(nom: str) -> bool:
    """Réglage actif par défaut (D1 Phase 8). Absent ou vide : actif ; ACTIF / INACTIF sans casse ni espaces ;
    toute autre valeur : erreur de configuration explicite au démarrage, jamais d'activation silencieuse."""
    valeur = os.environ.get(nom, "").strip().lower()
    if not valeur or valeur in ACTIF:
        return True
    if valeur in INACTIF:
        return False
    raise ValueError(f"Configuration invalide : {nom}={os.environ.get(nom)!r}. Valeurs admises : "
                     f"{', '.join(ACTIF)} (actif) ou {', '.join(INACTIF)} (coupure d'urgence) ; absente = actif.")


def _tolerances(texte: str) -> dict:
    """Seuils lus dans l'environnement : entiers > 0 par fréquence connue ; toute autre saisie est ignorée."""
    try:
        lu = json.loads(texte) if texte.strip() else {}
    except ValueError:
        return {}
    if not isinstance(lu, dict):
        return {}
    return {k: v for k, v in lu.items() if k in FREQUENCES_TOLERANCE and isinstance(v, int) and not isinstance(v, bool) and v > 0}


def _entier_env(nom: str, defaut: int) -> int:
    """Entier > 0 lu dans l'environnement ; toute autre saisie garde la valeur par défaut."""
    try:
        v = int(os.environ.get(nom, "").strip())
    except ValueError:
        return defaut
    return v if v > 0 else defaut


ID_RACINE_EXCEL = r"[A-Za-z0-9_-]{1,40}"


def _racines_excel(texte: str) -> dict:
    """P9-12 : emplacements Excel autorisés, JSON {"identifiant": "chemin absolu"}. Absent ou vide : aucun emplacement,
    automatisation Excel inactive. Toute autre forme : erreur de configuration explicite au démarrage, jamais d'accès
    deviné. Les emplacements réels sont validés (copies ou fichiers publiés pour TRAME)."""
    import re
    if not texte.strip():
        return {}
    try:
        lu = json.loads(texte)
    except ValueError as exc:
        raise ValueError("Configuration invalide : TRAME_EXCEL_RACINES doit être un objet JSON "
                         '{"identifiant": "chemin absolu"}.') from exc
    if not isinstance(lu, dict) or not all(isinstance(k, str) and re.fullmatch(ID_RACINE_EXCEL, k) and isinstance(v, str)
                                           and v.strip() and os.path.isabs(v.strip()) for k, v in lu.items()):
        raise ValueError("Configuration invalide : TRAME_EXCEL_RACINES attend des identifiants [A-Za-z0-9_-]{1,40} "
                         "associés à des chemins absolus.")
    return {k: v.strip() for k, v in lu.items()}


@dataclass
class Settings:
    data_dir: Path = field(default_factory=lambda: Path(os.environ.get("TRAME_DATA_DIR", BASE_DIR / "data")))
    port: int = field(default_factory=lambda: int(os.environ.get("TRAME_PORT", "7023")))
    # préfixe des adresses quand le proxy ne transmet pas X-Proxy-Prefix
    base_url: str = field(default_factory=lambda: os.environ.get("TRAME_BASE_URL", ""))
    dataloader_url: str = field(
        default_factory=lambda: os.environ.get("TRAME_DATALOADER_URL", "http://127.0.0.1:7016/api"))
    taille_max: int = 200 * 1024 * 1024   # octets, par présentation déposée
    taille_max_projet: int = 40 * 1024 * 1024   # octets, JSON d'un projet enregistré (images comprises)
    resolution: int = 110                 # points par pouce du rendu des diapositives
    duree_catalogue: int = 600            # secondes de cache du catalogue des séries du DataLoader
    # démonstration : DataLoader simulé en mémoire (trame/demo.py) et deck d'exemple importé au premier démarrage
    demo: bool = field(default_factory=lambda: os.environ.get("TRAME_DEMO", "").strip().lower() in ("1", "true", "oui"))
    # Moteur de formules (trame-calc-1) et sources de formules (trame-source-1) ACTIFS PAR DÉFAUT. Coupure d'urgence administrative
    # seulement, explicite : TRAME_PHASE6_CALCULATIONS=0 (ou false/non/off) ; sans rapport avec le bouton Calcul de
    # l'utilisateur. Le cache P7-12 garde ses propres règles (aucune persistance de données réelles).
    phase6_formula_sources: bool = field(default_factory=lambda: _active('TRAME_PHASE6_FORMULA_SOURCES'))
    phase6_calculations: bool = field(default_factory=lambda: _active('TRAME_PHASE6_CALCULATIONS'))
    # Phase 5 : ancienneté maximale (jours calendaires) d'une observation par fréquence, ex. '{"daily": 7, "monthly": 45}'.
    # Seuils non validés comme conventions métier : les fréquences absentes gardent le défaut de table-data.js.
    tolerances_observation: dict = field(default_factory=lambda: _tolerances(os.environ.get("TRAME_TOLERANCES_OBSERVATION", "")))
    # Export PDF : routes désactivées par défaut (TRAME_EXPORT_PDF=1) ; navigateur d'impression sans interface (Playwright).
    export_pdf: bool = field(default_factory=lambda: os.environ.get("TRAME_EXPORT_PDF", "").strip().lower() in ("1", "true", "oui"))
    export_pdf_navigateur: str = field(default_factory=lambda: os.environ.get("TRAME_EXPORT_PDF_NAVIGATEUR", "msedge").strip())
    export_pdf_delai: int = field(default_factory=lambda: _entier_env("TRAME_EXPORT_PDF_DELAI", 90))
    export_pdf_pages_max: int = field(default_factory=lambda: _entier_env("TRAME_EXPORT_PDF_PAGES_MAX", 500))
    export_pdf_taille_max: int = field(default_factory=lambda: _entier_env("TRAME_EXPORT_PDF_TAILLE_MAX", 200 * 1024 * 1024))
    # Export PowerPoint : routes désactivées par défaut (TRAME_EXPORT_PPTX=1).
    export_pptx: bool = field(default_factory=lambda: os.environ.get("TRAME_EXPORT_PPTX", "").strip().lower() in ("1", "true", "oui"))
    export_taille_max: int = field(default_factory=lambda: _entier_env("TRAME_EXPORT_TAILLE_MAX", 100 * 1024 * 1024))
    export_image_max: int = field(default_factory=lambda: _entier_env("TRAME_EXPORT_IMAGE_MAX", 25 * 1024 * 1024))
    export_slides_max: int = field(default_factory=lambda: _entier_env("TRAME_EXPORT_SLIDES_MAX", 500))
    export_objets_max: int = field(default_factory=lambda: _entier_env("TRAME_EXPORT_OBJETS_MAX", 20000))

    # P9-12 : automatisation Excel serveur. Lecture seule des classeurs placés sous ces racines (vide = inactive) ; limites
    # appliquées pendant la lecture et la décompression (octets réellement lus), pas aux tailles déclarées par l'archive.
    excel_racines: dict = field(default_factory=lambda: _racines_excel(os.environ.get("TRAME_EXCEL_RACINES", "")))
    # 09/12/2026 : objets Query (tableaux importés d'une requête Query, lien queryLink). Appels de serveur à serveur ;
    # TRAME_QUERY_URL vide = fonction coupée. TRAME_QUERY_PAGE : adresse de l'outil pour le navigateur (« Modifier dans Query »).
    query_url: str = field(default_factory=lambda: os.environ.get("TRAME_QUERY_URL", "http://127.0.0.1:7025").strip().rstrip("/"))
    query_page: str = field(default_factory=lambda: os.environ.get("TRAME_QUERY_PAGE", "/Query/").strip())
    excel_taille_max: int = field(default_factory=lambda: _entier_env("TRAME_EXCEL_TAILLE_MAX", 50 * 1024 * 1024))
    excel_partie_max: int = field(default_factory=lambda: _entier_env("TRAME_EXCEL_PARTIE_MAX", 150 * 1024 * 1024))
    excel_total_max: int = field(default_factory=lambda: _entier_env("TRAME_EXCEL_TOTAL_MAX", 400 * 1024 * 1024))

    @property
    def depots(self) -> Path:
        return self.data_dir / "depots"

    @property
    def projets(self) -> Path:
        return self.data_dir / "projets"

    @property
    def images(self) -> Path:
        return self.data_dir / "images"

    @property
    def modeles(self) -> Path:
        return self.data_dir / "modeles.json"

