"""Lecture et écriture sûres des fichiers JSON de Trame (TASK 18), sous Windows comme ailleurs.

Deux sources de conflit, deux réponses :
- Trame elle-même (requêtes simultanées, fil d'import, deuxième instance lancée sur le même dossier) : un verrou
  EXCLUSIF par dossier de données, à la fois entre fils (RLock) et entre processus (verrou de fichier du système, posé
  sur un fichier hors du dossier de données, donc hors OneDrive). Lectures et écritures le prennent toutes les deux :
  sous Windows, un fichier ouvert en lecture ne peut pas être remplacé (WinError 5), et inversement.
- Processus extérieurs (OneDrive, antivirus, indexation) qui ouvrent un fichier un court instant : aucun verrou ne les
  arrête ; quelques nouveaux essais bornés (environ 2 s), puis l'erreur explicite `FichierOccupe`.

L'écriture reste atomique : temporaire UNIQUE dans le même dossier, vidé sur disque, puis `os.replace`. En cas
d'échec, le fichier d'origine est intact et le temporaire est supprimé. Un nouvel essai n'est sûr que parce que la
décision (contrôle de révision) et l'écriture sont faites sous le même verrou : c'est aux appelants de les y placer.
"""
from __future__ import annotations

import errno
import hashlib
import json
import os
import shutil
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path

# délais entre les essais (s) : environ 2 s au total, assez pour un antivirus ou OneDrive, sans bloquer l'atelier
REPRISES = (0.02, 0.05, 0.1, 0.15, 0.25, 0.35, 0.5, 0.6)
ATTENTE_VERROU = 15.0   # une autre instance de Trame garde le verrou au plus le temps d'une écriture

_fil = threading.RLock()
_local = threading.local()


class FichierOccupe(OSError):
    """Fichier tenu par un autre programme au-delà des nouveaux essais : l'opération n'a pas abouti."""


def occupe(exc: BaseException) -> bool:
    """Refus d'accès temporaire de Windows (fichier ouvert ailleurs), à distinguer d'une vraie erreur."""
    return isinstance(exc, PermissionError) and (getattr(exc, "winerror", None) in (5, 32, 33) or exc.errno == errno.EACCES)


def avec_reprises(action, quoi: str):
    """Exécute `action()` ; refus d'accès temporaire : nouveaux essais bornés, puis `FichierOccupe`."""
    for attente in REPRISES + (None,):
        try:
            return action()
        except PermissionError as exc:
            if not occupe(exc):
                raise
            if attente is None:
                raise FichierOccupe(errno.EACCES, f"{quoi} : fichier occupé par un autre programme "
                                    "(OneDrive, antivirus…) malgré plusieurs essais") from exc
            time.sleep(attente)


# -- verrou exclusif (fils et processus) ----------------------------------------------------------------------

def _chemin_verrou(dossier: Path) -> Path:
    cle = hashlib.sha1(str(Path(dossier).resolve()).lower().encode("utf-8")).hexdigest()[:16]
    return Path(tempfile.gettempdir()) / f"trame-{cle}.verrou"   # hors du dossier de données (OneDrive)


def _poser_verrou_systeme(dossier: Path):
    poignee = open(_chemin_verrou(dossier), "a+b")
    fin = time.monotonic() + ATTENTE_VERROU
    while True:
        try:
            if sys.platform == "win32":
                import msvcrt
                poignee.seek(0)
                msvcrt.locking(poignee.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(poignee.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return poignee
        except OSError:
            if time.monotonic() > fin:
                poignee.close()
                raise FichierOccupe(errno.EACCES, "Données Trame occupées par une autre instance de Trame : "
                                    "opération non effectuée")
            time.sleep(0.05)


def _lever_verrou_systeme(poignee) -> None:
    try:
        if sys.platform == "win32":
            import msvcrt
            poignee.seek(0)
            msvcrt.locking(poignee.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(poignee.fileno(), fcntl.LOCK_UN)
    finally:
        poignee.close()


def _verrouiller(poignee) -> None:
    """P10.5-06 LOT B : pose NON bloquante du verrou du système sur `poignee` (OSError si déjà tenu)."""
    if sys.platform == "win32":
        import msvcrt
        poignee.seek(0)
        msvcrt.locking(poignee.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl
        fcntl.flock(poignee.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _deverrouiller(poignee) -> None:
    if sys.platform == "win32":
        import msvcrt
        poignee.seek(0)
        msvcrt.locking(poignee.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl
        fcntl.flock(poignee.fileno(), fcntl.LOCK_UN)


@contextmanager
def verrou(dossier: Path):
    """Section exclusive pour le dossier de données `dossier` ; réentrante dans un même fil."""
    with _fil:
        profondeur = getattr(_local, "profondeur", 0)
        poignee = _poser_verrou_systeme(dossier) if profondeur == 0 else None
        _local.profondeur = profondeur + 1
        try:
            yield
        finally:
            _local.profondeur = profondeur
            if poignee is not None:
                _lever_verrou_systeme(poignee)


# -- lecture et écriture --------------------------------------------------------------------------------------

def lire_json(chemin: Path, defaut):
    """Contenu JSON de `chemin`, `defaut` s'il n'existe pas. Un JSON illisible lève ValueError (jamais masqué)."""
    def lire():
        try:
            with open(chemin, encoding="utf-8") as f:
                return f.read()
        except FileNotFoundError:
            return None
    brut = avec_reprises(lire, f"Lecture de {Path(chemin).name}")
    return defaut if brut is None else json.loads(brut)


def ecrire_octets(chemin: Path, contenu: bytes) -> None:
    """Écriture atomique : temporaire unique du même dossier, vidé sur disque, puis remplacement (avec reprises)."""
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=chemin.parent, prefix=chemin.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(contenu)
            f.flush()
            os.fsync(f.fileno())
        avec_reprises(lambda: os.replace(tmp, chemin), f"Écriture de {chemin.name}")
    except BaseException:
        try:
            os.unlink(tmp)   # l'original est intact ; le temporaire ne doit pas rester
        except OSError:
            pass
        raise


def ecrire_json(chemin: Path, contenu, **options) -> None:
    ecrire_octets(chemin, json.dumps(contenu, ensure_ascii=False, **options).encode("utf-8"))


def supprimer(chemin: Path) -> None:
    avec_reprises(lambda: Path(chemin).unlink(), f"Suppression de {Path(chemin).name}")


def supprimer_dossier(dossier: Path) -> None:
    avec_reprises(lambda: shutil.rmtree(dossier), f"Suppression du dossier {Path(dossier).name}")
