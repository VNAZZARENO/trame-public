"""P10-02 : suivi et annulation coopérative des exports PDF / PowerPoint.

Chaque export lancé depuis le Workspace porte un identifiant aléatoire `exportId` (32 hexadécimaux, tiré par le
navigateur). Le serveur l'enregistre pour la durée du traitement seulement (mémoire, aucun fichier), avec :
- l'étape réellement en cours (préparation, attente, génération, finalisation) et, pour PowerPoint, le nombre de
  slides déjà écrites sur le total (seule progression mesurable : jamais de pourcentage inventé) ;
- un signal d'annulation, vérifié par les moteurs entre deux étapes, entre deux slides et pendant les attentes.

Annuler = demander l'arrêt : le moteur lève `ExportAnnule` au point de contrôle suivant. Le suivi n'est retiré du
registre qu'APRÈS la fin réelle du traitement (dans son propre fil), d'où la preuve d'arrêt côté client : l'état
devient inconnu (404) seulement quand plus rien ne tourne. Aucune authentification dans TRAME (outil interne) :
l'identifiant, imprévisible et lié à la présentation, est la seule clé ; aucune liste des exports n'est exposée.
"""
from __future__ import annotations

import re
import threading
import time
from collections import OrderedDict
from contextlib import contextmanager
from dataclasses import dataclass, field

ID_EXPORT = re.compile(r"[0-9a-f]{32}")
ETAPES = ("preparation", "attente", "generation", "finalisation")
MAX_ACTIFS = 16   # garde-fou mémoire : au-delà, nouvel export refusé (503)


class ExportAnnule(Exception):
    """Annulation demandée : le traitement s'arrête au point de contrôle atteint, sans produire de fichier."""


class ExportDejaEnCours(Exception):
    """Identifiant déjà actif (double envoi) ou trop d'exports simultanés."""

    def __init__(self, message: str, statut: int):
        super().__init__(message)
        self.statut = statut


@dataclass
class Suivi:
    format: str
    projet_id: str
    export_id: str | None = None          # None : suivi local (ancien client sans identifiant), jamais enregistré
    etape: str = "preparation"
    fait: int | None = None
    total: int | None = None
    debut: float = field(default_factory=time.monotonic)
    _annule: threading.Event = field(default_factory=threading.Event)

    def annuler(self) -> None:
        self._annule.set()

    @property
    def annule(self) -> bool:
        return self._annule.is_set()

    def verifier(self) -> None:
        if self._annule.is_set():
            raise ExportAnnule("Export annulé.")

    def marquer(self, etape: str, fait: int | None = None, total: int | None = None) -> None:
        """Étape réelle atteinte (point de contrôle) : lève ExportAnnule si l'annulation est demandée."""
        self.verifier()
        self.etape, self.fait, self.total = etape, fait, total

    def attendre(self, secondes: float) -> bool:
        """Attente interruptible : True si l'annulation est arrivée pendant l'attente."""
        return self._annule.wait(secondes)

    def etat(self) -> dict:
        return {"exportId": self.export_id, "format": self.format, "etape": self.etape, "fait": self.fait,
                "total": self.total, "annulation": self.annule, "dureeSecondes": round(time.monotonic() - self.debut, 2)}


_actifs: dict[str, Suivi] = {}
_verrou = threading.Lock()
# Exports terminés récemment (identifiant -> présentation, format, instant) : une annulation tardive d'un export
# réellement connu (refus dans la fenêtre de contrôle) se distingue ainsi d'un identifiant jamais vu.
_termines: "OrderedDict[str, tuple[str, str, float]]" = OrderedDict()
TERMINES_S, TERMINES_MAX = 300, 64   # même durée que le cache PDF ; borné en mémoire


def ouvrir(export_id, projet_id: str, fmt: str) -> Suivi:
    """Enregistre l'export `export_id` (validé) ; sans identifiant : suivi local, annulable seulement par déconnexion."""
    if export_id is None:
        return Suivi(fmt, projet_id)
    if not isinstance(export_id, str) or not ID_EXPORT.fullmatch(export_id):
        raise ValueError("exportId : 32 caractères hexadécimaux minuscules attendus.")
    with _verrou:
        if export_id in _actifs:
            raise ExportDejaEnCours("Cet export est déjà en cours.", 409)
        if len(_actifs) >= MAX_ACTIFS:
            raise ExportDejaEnCours("Trop d'exports en cours sur le serveur : réessayez dans un instant.", 503)
        s = _actifs[export_id] = Suivi(fmt, projet_id, export_id)
    return s


def fermer(suivi: Suivi) -> None:
    if suivi.export_id is None:
        return
    with _verrou:
        if _actifs.get(suivi.export_id) is suivi:
            del _actifs[suivi.export_id]
            _termines[suivi.export_id] = (suivi.projet_id, suivi.format, time.monotonic())
            _termines.move_to_end(suivi.export_id)
            while len(_termines) > TERMINES_MAX:
                _termines.popitem(last=False)


def format_connu(projet_id: str, export_id: str) -> str | None:
    """Format de l'export `export_id` de CETTE présentation, s'il est en cours ou terminé depuis moins de
    TERMINES_S secondes ; None pour un identifiant inconnu (jamais vu, expiré ou d'une autre présentation)."""
    if not isinstance(export_id, str) or not ID_EXPORT.fullmatch(export_id):
        return None
    with _verrou:
        s = _actifs.get(export_id)
        if s is not None:
            return s.format if s.projet_id == projet_id else None
        t = _termines.get(export_id)
    if t is None or t[0] != projet_id or time.monotonic() - t[2] >= TERMINES_S:
        return None
    return t[1]


def _trouver(projet_id: str, export_id: str) -> Suivi | None:
    if not isinstance(export_id, str) or not ID_EXPORT.fullmatch(export_id):
        return None
    with _verrou:
        s = _actifs.get(export_id)
    return s if s is not None and s.projet_id == projet_id else None


def lire(projet_id: str, export_id: str) -> dict | None:
    s = _trouver(projet_id, export_id)
    return None if s is None else s.etat()


def annuler(projet_id: str, export_id: str) -> bool:
    """True si un export actif de CETTE présentation a reçu la demande d'arrêt."""
    s = _trouver(projet_id, export_id)
    if s is None:
        return False
    s.annuler()
    return True


def actifs() -> int:
    with _verrou:
        return len(_actifs)


# Suivi de l'export exécuté par le fil courant : les moteurs le lisent sans que leur signature change (les appels et
# les remplacements existants de export_pdf.generer / export_service.preparer restent valables).
_fil = threading.local()


def courant() -> Suivi | None:
    return getattr(_fil, "suivi", None)


@contextmanager
def actif(suivi: Suivi | None):
    precedent = courant()
    _fil.suivi = suivi
    try:
        yield suivi
    finally:
        _fil.suivi = precedent
