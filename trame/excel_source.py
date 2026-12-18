"""P9-12 : lecture SÛRE des classeurs Excel du serveur (automatisation spéciale).

Règles absolues :
- Lecture seule, côté serveur, sous les racines de `TRAME_EXCEL_RACINES` uniquement (vide = fonction inactive). Le
  navigateur ne donne jamais un chemin libre : « racine\\chemin relatif », ou un chemin absolu qui tombe lexicalement
  sous une racine. Traversées, liens symboliques, jonctions, flux NTFS, noms de périphériques : refusés.
- Aucun programme lancé (ni Excel, ni COM, ni LibreOffice), aucune macro, aucun recalcul, aucune liaison externe suivie,
  aucune écriture. Le classeur est lu une fois en mémoire ; son SHA-256 sert d'empreinte.
- Archive : limites appliquées aux octets RÉELLEMENT décompressés (pas aux tailles déclarées), nombre de parties borné,
  noms en double refusés. XML : sans DTD, sans entité externe, sans réseau.
- Valeurs : celles ENREGISTRÉES dans le fichier (cache des formules). Formule sans résultat, erreur Excel ou message
  d'erreur Bloomberg : signalés, jamais transformés en zéro ni en valeur inventée.
"""
from __future__ import annotations

import errno
import hashlib
import io
import json
import math
import os
import posixpath
import re
import stat
import time
import zipfile
import zlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path, PureWindowsPath

from lxml import etree

from config import ID_RACINE_EXCEL, Settings

from . import conversion, poc2, projets

EXTENSIONS = (".xlsx", ".xlsm")
PARTIES_MAX = 20000
LIGNES_MAX, COLONNES_MAX = 500, 60          # par objet importé (tableau)
POINTS_MAX = 5000                           # par série de graphique
FICHIERS_MAX, PROFONDEUR_MAX = 2000, 6      # liste des classeurs proposés
_NS = {"s": "http://schemas.openxmlformats.org/spreadsheetml/2006/main",
       "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
       "pr": "http://schemas.openxmlformats.org/package/2006/relationships",
       "xdr": "http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing",
       "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
       "c": "http://schemas.openxmlformats.org/drawingml/2006/chart"}
_S = "{%s}" % _NS["s"]
_R_ID = "{%s}id" % _NS["r"]
_RESERVES = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(10)), *(f"LPT{i}" for i in range(10))}
_ERREURS = ("#NULL!", "#DIV/0!", "#VALUE!", "#REF!", "#NAME?", "#NUM!", "#N/A", "#GETTING_DATA", "#SPILL!", "#CALC!",
            "#BUSY!", "#FIELD!", "#BLOCKED!", "#CONNECT!", "#UNKNOWN!",
            "#NUL!", "#VALEUR!", "#NOM?", "#NOMBRE!")   # P12-28 : écritures françaises (texte rendu par une formule)
# P12-28 : texte d'une erreur Excel conservée dans une cellule TRAME. Miroir EXACT de excel-automation.js (errorText) : les quatre
# codes dont l'écriture française diffère sont traduits ; #N/A, #DIV/0!, #REF!, les autres codes et les messages Bloomberg restent tels quels.
_ERREUR_FR = {"#NULL!": "#NUL!", "#VALUE!": "#VALEUR!", "#NAME?": "#NOM?", "#NUM!": "#NOMBRE!"}


def texte_erreur(code) -> str:
    brut = ("" if code is None else str(code)).strip()
    if re.match(r"^Requesting Data", brut, re.I):
        brut = "#N/A " + brut   # P12-28 C2 : message Bloomberg sans « # » conservé préfixé, donc distinct d'un texte ordinaire
    return _ERREUR_FR.get(brut.upper(), brut) or "#ERREUR"


# textes d'attente ou d'erreur de Bloomberg (« #N/A Requesting Data... », « #N/A Invalid Security »...)
_TEXTE_ERREUR = re.compile(r"^\s*(#N/A\b|#N/A$|Requesting Data|#NAME\?)", re.I)
_PARSEUR = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, dtd_validation=False,
                           huge_tree=False, remove_comments=True, remove_pis=True)
_COULEURS_INDEXEES = {0: "000000", 1: "FFFFFF", 2: "FF0000", 3: "00FF00", 4: "0000FF", 5: "FFFF00", 6: "FF00FF",
                      7: "00FFFF", 8: "000000", 9: "FFFFFF", 10: "FF0000", 11: "00FF00", 12: "0000FF", 13: "FFFF00",
                      14: "FF00FF", 15: "00FFFF", 16: "800000", 17: "008000", 18: "000080", 19: "808000", 20: "800080",
                      21: "008080", 22: "C0C0C0", 23: "808080"}
_THEME_EXCEL = ("lt1", "dk1", "lt2", "dk2", "accent1", "accent2", "accent3", "accent4", "accent5", "accent6",
                "hlink", "folHlink")
_ALIGN = {"left": "left", "center": "center", "right": "right", "centerContinuous": "center", "justify": "left",
          "distributed": "center", "fill": "left"}


class ErreurExcel(Exception):
    """Refus explicite : le message est destiné à l'utilisateur ; `statut` = code HTTP."""

    def __init__(self, message: str, statut: int = 422):
        super().__init__(message)
        self.statut = statut


class ErreurObjet(Exception):
    """Objet Excel inutilisable (le classeur, lui, est lisible) : message et éventuelles cellules en cause."""

    def __init__(self, message: str, cellules: list | None = None):
        super().__init__(message)
        self.cellules = cellules or []


# -- emplacements autorisés -----------------------------------------------------------------------------------

def actif(reglages: Settings) -> bool:
    return bool(reglages.excel_racines)


def _exiger_actif(reglages: Settings) -> None:
    if not actif(reglages):
        raise ErreurExcel("Automatisation Excel inactive : aucun emplacement Excel autorisé n'est configuré sur ce serveur "
                          "(TRAME_EXCEL_RACINES).", 403)


def _point_d_analyse(st: os.stat_result) -> bool:
    attributs = getattr(st, "st_file_attributes", 0)
    return stat.S_ISLNK(st.st_mode) or bool(attributs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))


def _parties_relatives(relatif: str) -> list[str]:
    """Chemin relatif contrôlé (séparateurs / ou \\) : liste de composants, ou ErreurExcel."""
    if not isinstance(relatif, str) or not relatif.strip() or len(relatif) > 400:
        raise ErreurExcel("Chemin du fichier Excel manquant ou trop long.")
    if any(ord(ch) < 32 for ch in relatif) or ":" in relatif or relatif.startswith(("\\", "/")):
        raise ErreurExcel("Emplacement non autorisé : chemin relatif à un emplacement autorisé attendu.", 403)
    parties = [p for p in re.split(r"[\\/]", relatif.strip())]
    for p in parties:
        if p in ("", ".", "..") or p != p.rstrip(" .") or p.split(".")[0].upper() in _RESERVES or any(c in p for c in '<>"|?*'):
            raise ErreurExcel("Emplacement non autorisé : chemin invalide (dossier parent, nom réservé ou caractère interdit).", 403)
    if not parties[-1].lower().endswith(EXTENSIONS):
        raise ErreurExcel("Format non pris en charge : classeur .xlsx ou .xlsm attendu (.xls et .xlsb ne sont pas lus).")
    if parties[-1].startswith("~$"):
        raise ErreurExcel("Fichier de verrouillage temporaire d'Excel : choisissez le classeur lui-même.")
    return parties


# P11-37 B : « Copier en tant que chemin d'accès » de Windows entoure le chemin de guillemets droits ; un copier-coller depuis un
# document peut donner des guillemets typographiques. Une seule paire enveloppante, correctement appariée, est retirée.
_GUILLEMETS_PAIRES = {'"': '"', "“": "”"}
_GUILLEMETS_TOUS = '"“”„‟«»'


def normaliser_chemin(texte: str) -> str:
    """Chemin saisi par l'utilisateur, prêt pour les contrôles de sécurité : espaces extérieurs retirés, puis UNE paire de
    guillemets enveloppants appariés (droits « " » ou typographiques « “ ” »), puis les espaces laissés à l'intérieur de la paire.
    Les espaces et caractères internes du chemin sont intacts. Guillemet isolé, dépareillé ou doublé : ErreurExcel. Aucune
    décision de sécurité ici : le résultat passe ensuite par tous les contrôles d'emplacement."""
    brut = texte.strip()
    if len(brut) >= 2 and brut[0] in _GUILLEMETS_PAIRES and brut[-1] == _GUILLEMETS_PAIRES[brut[0]]:
        brut = brut[1:-1].strip()
    if not brut or brut[0] in _GUILLEMETS_TOUS or brut[-1] in _GUILLEMETS_TOUS or '"' in brut:
        raise ErreurExcel("Chemin du fichier Excel invalide : guillemets mal appariés (utilisez le chemin tel que copié par Windows, "
                          "avec ou sans guillemets autour).")
    return brut


def localiser(reglages: Settings, saisie) -> tuple[str, str, Path]:
    """(racine, chemin relatif « a/b.xlsx », chemin absolu vérifié) d'une saisie {"chemin": texte} ou {"root", "path"}.
    Rien n'est touché sur le disque avant que le chemin soit lexicalement sous une racine autorisée."""
    return _localiser_complet(reglages, saisie)[:3]


def _localiser_complet(reglages: Settings, saisie) -> tuple[str, str, Path, str, list, list]:
    """Comme `localiser`, avec en plus ce qui permet de garantir l'OUVERTURE effective (D6) : base réelle, composants du chemin
    et identité (lstat) de chacun au moment du contrôle."""
    _exiger_actif(reglages)
    if not isinstance(saisie, dict):
        raise ErreurExcel("Fichier Excel attendu.")
    racines = reglages.excel_racines
    if isinstance(saisie.get("root"), str) and isinstance(saisie.get("path"), str):
        racine, relatif = saisie["root"], saisie["path"]
    else:
        texte = saisie.get("chemin")
        if not isinstance(texte, str) or not texte.strip():
            raise ErreurExcel("Chemin du fichier Excel manquant.")
        texte = normaliser_chemin(texte)
        if len(texte) > 600 or any(ord(ch) < 32 for ch in texte):
            raise ErreurExcel("Chemin du fichier Excel invalide.")
        racine = relatif = None
        absolu = PureWindowsPath(texte)
        lecteur = re.fullmatch(r"([A-Za-z]):[\\/](.*)", texte, re.S)
        if os.name != "nt" and lecteur and any(rid.lower() == lecteur.group(1).lower() for rid in racines):
            # serveur hors Windows : « X:\dossier\classeur.xlsx » copié depuis l'Explorateur = l'emplacement d'identifiant
            # « X » (le partage monté côté serveur) ; le reste passe par les mêmes contrôles qu'un chemin relatif.
            racine = next(rid for rid in racines if rid.lower() == lecteur.group(1).lower())
            relatif = lecteur.group(2)
        elif absolu.is_absolute() or texte.startswith(("\\\\", "//")) or (os.name != "nt" and texte.startswith("/")):
            cible = os.path.normcase(os.path.normpath(texte))
            for rid, base in racines.items():
                pref = os.path.normcase(os.path.normpath(base)).rstrip("\\/") + os.sep
                if cible.startswith(pref):
                    racine, relatif = rid, os.path.normpath(texte)[len(pref):]
                    break
            if racine is None:
                raise ErreurExcel("Emplacement non autorisé : ce fichier n'est pas dans un emplacement Excel autorisé pour TRAME.", 403)
        else:
            tete, _, reste = texte.replace("/", "\\").partition("\\")
            racine = next((rid for rid in racines if rid.lower() == tete.lower()), None)
            if racine is None:
                raise ErreurExcel("Emplacement non autorisé : le chemin doit commencer par un emplacement Excel autorisé "
                                  f"({', '.join(sorted(racines))}).", 403)
            relatif = reste
    if not isinstance(racine, str) or not re.fullmatch(ID_RACINE_EXCEL, racine) or racine not in racines:
        raise ErreurExcel("Emplacement non autorisé.", 403)
    parties = _parties_relatives(relatif)
    base = Path(racines[racine])
    try:
        reel_base = os.path.realpath(base, strict=True)
    except OSError as exc:
        raise ErreurExcel("Emplacement Excel autorisé indisponible sur le serveur.", 503) from exc
    courant = base
    vettes = []
    for i, p in enumerate(parties):
        courant = courant / p
        try:
            st = os.lstat(courant)
        except FileNotFoundError as exc:
            raise ErreurExcel("Fichier Excel introuvable.", 404) from exc
        except OSError as exc:
            raise ErreurExcel("Fichier Excel inaccessible (droits du serveur).", 403) from exc
        if _point_d_analyse(st):
            raise ErreurExcel("Emplacement non autorisé : lien symbolique ou jonction refusé.", 403)
        if i < len(parties) - 1 and not stat.S_ISDIR(st.st_mode):
            raise ErreurExcel("Fichier Excel introuvable.", 404)
        vettes.append(st)
    if not stat.S_ISREG(os.lstat(courant).st_mode):
        raise ErreurExcel("Fichier Excel introuvable.", 404)
    reel = os.path.realpath(courant, strict=True)
    if os.path.commonpath([os.path.normcase(reel), os.path.normcase(reel_base)]) != os.path.normcase(reel_base):
        raise ErreurExcel("Emplacement non autorisé.", 403)
    return racine, "/".join(parties), courant, reel_base, parties, vettes


def affichage(racine: str, relatif: str) -> str:
    """Chemin montré à l'utilisateur : jamais le chemin absolu du serveur."""
    return racine + "\\" + relatif.replace("/", "\\")


def lister(reglages: Settings) -> dict:
    """Classeurs .xlsx / .xlsm proposés (racines autorisées, sans suivre liens ni jonctions, profondeur et nombre bornés)."""
    if not actif(reglages):
        return {"actif": False, "fichiers": [], "tronque": False}
    fichiers, tronque = [], False
    for rid, base in sorted(reglages.excel_racines.items()):
        if not os.path.isdir(base):
            continue
        pile = [(Path(base), [])]
        while pile and not tronque:
            dossier, chemin = pile.pop()
            try:
                entrees = sorted(os.scandir(dossier), key=lambda e: e.name.lower())
            except OSError:
                continue
            for e in entrees:
                try:
                    st = e.stat(follow_symlinks=False)
                except OSError:
                    continue
                if _point_d_analyse(st) or e.name.startswith(("~$", ".")):
                    continue
                if stat.S_ISDIR(st.st_mode):
                    if len(chemin) + 1 < PROFONDEUR_MAX:
                        pile.append((Path(e.path), chemin + [e.name]))
                elif stat.S_ISREG(st.st_mode) and e.name.lower().endswith(EXTENSIONS):
                    relatif = "/".join(chemin + [e.name])
                    fichiers.append({"root": rid, "path": relatif, "display": affichage(rid, relatif),
                                     "taille": st.st_size, "modifie": _iso(st.st_mtime)})
                    if len(fichiers) >= FICHIERS_MAX:
                        tronque = True
                        break
    fichiers.sort(key=lambda f: f["display"].lower())
    return {"actif": True, "fichiers": fichiers, "tronque": tronque}


def _iso(horodatage: float) -> str:
    return datetime.fromtimestamp(horodatage, tz=timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


_OUVERTURE_REFUSEE = "Emplacement non autorisé : le fichier ouvert n'est pas celui qui a été contrôlé (lien, jonction ou remplacement)."
_LIEN_PHYSIQUE_REFUSE = "Emplacement non autorisé : classeur à plusieurs liens physiques (il peut désigner un fichier hors de l'emplacement)."


def _chemin_final_windows(cible, dossier: bool = False) -> str:
    """Chemin FINAL (liens et jonctions résolus) d'un descripteur de fichier ou d'un dossier, par l'API Windows elle-même
    (GetFinalPathNameByHandleW) : la même fonction pour la base et pour le fichier ouvert, donc comparables."""
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID, wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    k32.GetFinalPathNameByHandleW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    propre = False
    if dossier:   # 0 = aucun droit d'accès, partage total, FILE_FLAG_BACKUP_SEMANTICS (ouverture d'un dossier)
        h = k32.CreateFileW(str(cible), 0, 7, None, 3, 0x02000000, None)
        if h in (None, wintypes.HANDLE(-1).value):
            raise OSError(ctypes.get_last_error(), "dossier inaccessible")
        propre = True
    else:
        import msvcrt
        h = msvcrt.get_osfhandle(cible)
    try:
        tampon = ctypes.create_unicode_buffer(4096)
        n = k32.GetFinalPathNameByHandleW(h, tampon, 4096, 0)
        if n == 0 or n >= 4096:
            raise OSError(ctypes.get_last_error(), "chemin final illisible")
        texte = tampon.value
    finally:
        if propre:
            k32.CloseHandle(h)
    if texte.startswith("\\\\?\\UNC\\"):
        return "\\\\" + texte[8:]
    return texte[4:] if texte.startswith("\\\\?\\") else texte


def _meme_identite(a: os.stat_result, b: os.stat_result) -> bool:
    return a.st_dev == b.st_dev and a.st_ino == b.st_ino and stat.S_ISREG(a.st_mode) and stat.S_ISREG(b.st_mode)


def _ouvrir_lecture(chemin: Path):
    """Lecture seule qui tolère un classeur encore ouvert dans Excel.

    Excel enregistre en remplaçant le fichier (partage lecture, parfois suppression). Un partage
    FILE_SHARE_DELETE permet de lire la dernière version déjà écrite sans prendre de verrou exclusif
    et sans écrire. POSIX : ouverture ordinaire, les contrôles de liens restent dans `_ouvrir_autorise`.
    """
    if os.name != "nt":
        return open(chemin, "rb")
    import msvcrt
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    invalide = wintypes.HANDLE(-1).value
    # GENERIC_READ, partage lecture + écriture + suppression, OPEN_EXISTING
    h = k32.CreateFileW(str(chemin), 0x80000000, 7, None, 3, 0x80, None)
    if h in (None, invalide):
        err = ctypes.get_last_error()
        if err in (32, 33):
            exc = PermissionError(13, "Fichier utilisé par un autre processus", str(chemin))
            exc.winerror = err
            raise exc
        if err == 2:
            raise FileNotFoundError(err, os.strerror(err), str(chemin))
        raise OSError(err, os.strerror(err) or "ouverture impossible", str(chemin))
    try:
        fd = msvcrt.open_osfhandle(h, os.O_RDONLY | getattr(os, "O_BINARY", 0))
    except Exception:
        k32.CloseHandle(h)
        raise
    return os.fdopen(fd, "rb")


def _controler_ouvert(f, attendu: os.stat_result) -> None:
    """Descripteur ouvert = fichier contrôlé, et à un seul lien physique : un lien physique créé dans l'emplacement vers un
    classeur extérieur passe tous les contrôles de chemin (fichier ordinaire, même identité au contrôle et à l'ouverture).
    Ce refus n'est jamais rejoué par la relecture d'un enregistrement Excel (`_lecture_transitoire`)."""
    st = os.fstat(f.fileno())
    if not _meme_identite(st, attendu):
        raise ErreurExcel(_OUVERTURE_REFUSEE, 403)
    if st.st_nlink > 1:
        raise ErreurExcel(_LIEN_PHYSIQUE_REFUSE, 403)


def _ouvrir_autorise(chemin: Path, garde):
    """Ouvre en lecture seule LE fichier contrôlé, sans jamais suivre un lien ou une jonction apparu entre le contrôle et
    l'ouverture (D6). POSIX : descente depuis la base réelle par descripteurs de dossier avec O_NOFOLLOW à chaque niveau.
    Windows : ouverture, puis — AVANT toute lecture — vérification que le descripteur ouvert désigne le même fichier (volume +
    index) que celui contrôlé et que son chemin final est sous la base réelle. Dans tous les cas, refus sans lire un octet."""
    if garde is None:
        return _ouvrir_lecture(chemin)
    reel_base, parties, vettes = garde
    if os.name == "posix" and os.open in os.supports_dir_fd and hasattr(os, "O_NOFOLLOW"):
        drapeaux = os.O_RDONLY | os.O_NOFOLLOW | getattr(os, "O_CLOEXEC", 0)
        niveau = os.open(reel_base, drapeaux | os.O_DIRECTORY)
        try:
            for p in parties[:-1]:
                suivant = os.open(p, drapeaux | os.O_DIRECTORY, dir_fd=niveau)
                os.close(niveau)
                niveau = suivant
            fd = os.open(parties[-1], drapeaux, dir_fd=niveau)
        except OSError as exc:
            if exc.errno in (errno.ELOOP, errno.ENOTDIR, errno.EMLINK):
                raise ErreurExcel("Emplacement non autorisé : lien symbolique ou jonction refusé.", 403) from exc
            raise
        finally:
            os.close(niveau)
        f = os.fdopen(fd, "rb")
        try:
            _controler_ouvert(f, vettes[-1])
        except BaseException:
            f.close()
            raise
        return f
    f = _ouvrir_lecture(chemin)
    try:
        _controler_ouvert(f, vettes[-1])
        if os.name == "nt":
            base = os.path.normcase(_chemin_final_windows(reel_base, dossier=True)).rstrip("\\") + "\\"
            final = os.path.normcase(_chemin_final_windows(f.fileno()))
            if not final.startswith(base):
                raise ErreurExcel(_OUVERTURE_REFUSEE, 403)
    except BaseException:
        f.close()
        raise
    return f


def _lire_octets(chemin: Path, maxi: int, garde=None) -> tuple[bytes, os.stat_result]:
    """Contenu lu une fois, en lecture seule ; refusé si le fichier change pendant la lecture. `garde` = (base réelle,
    composants, identités contrôlées) : l'ouverture elle-même vérifie qu'elle ouvre bien le fichier autorisé."""
    try:
        f = _ouvrir_autorise(chemin, garde)
    except FileNotFoundError as exc:
        raise ErreurExcel("Fichier Excel introuvable.", 404) from exc
    except PermissionError as exc:
        if getattr(exc, "winerror", None) in (32, 33):
            raise ErreurExcel("Fichier Excel verrouillé par un autre programme : réessayez plus tard.", 423) from exc
        raise ErreurExcel("Fichier Excel inaccessible (droits du serveur).", 403) from exc
    except OSError as exc:
        raise ErreurExcel("Fichier Excel inaccessible.", 503) from exc
    with f:
        avant = os.fstat(f.fileno())
        if avant.st_size > maxi:
            raise ErreurExcel(f"Classeur trop lourd (plus de {maxi // 1024 // 1024} Mo).", 413)
        try:
            octets = f.read(maxi + 1)
        except OSError as exc:
            raise ErreurExcel("Lecture du fichier Excel interrompue (fichier verrouillé ou réseau indisponible).", 423) from exc
        apres = os.fstat(f.fileno())
    if len(octets) > maxi:
        raise ErreurExcel(f"Classeur trop lourd (plus de {maxi // 1024 // 1024} Mo).", 413)
    try:
        ensuite = os.stat(chemin)
    except OSError as exc:
        raise ErreurExcel("Fichier Excel déplacé pendant la lecture : réessayez.", 409) from exc
    signature = lambda s: (s.st_size, s.st_mtime_ns)  # noqa: E731
    if len(octets) != avant.st_size or signature(avant) != signature(apres) or signature(avant) != signature(ensuite):
        raise ErreurExcel("Fichier Excel modifié pendant la lecture : réessayez quand il est enregistré.", 409)
    return octets, avant


# -- archive OOXML bornée ---------------------------------------------------------------------------------------

def _sans_dtd(debut: bytes) -> None:
    if b"<!DOCTYPE" in debut or b"<!ENTITY" in debut or b"<\x00!\x00D\x00O\x00C" in debut:
        raise ErreurExcel("Classeur refusé : déclaration DTD ou entité XML interdite.")


class _Flux(io.RawIOBase):
    """Flux décompressé dont chaque octet réellement lu est compté (partie et total de l'archive)."""

    def __init__(self, archive: "_Archive", brut, nom: str):
        self.archive, self.brut, self.nom, self.n, self.debut = archive, brut, nom, 0, True

    def readable(self):
        return True

    def readinto(self, tampon):
        try:
            bloc = self.brut.read(len(tampon))
        except (zipfile.BadZipFile, zlib.error, EOFError) as exc:
            raise ErreurExcel("Classeur corrompu (archive illisible).") from exc
        if self.debut:
            _sans_dtd(bloc[:4096])
            self.debut = False
        self.n += len(bloc)
        self.archive.compter(len(bloc), self.n)
        tampon[:len(bloc)] = bloc
        return len(bloc)


class _Archive:
    def __init__(self, octets: bytes, reglages: Settings):
        self.reglages, self.total = reglages, 0
        if octets[:4] == b"\xd0\xcf\x11\xe0":
            raise ErreurExcel("Classeur chiffré par mot de passe ou au format .xls ancien : non lu.")
        try:
            self.zip = zipfile.ZipFile(io.BytesIO(octets))
            infos = self.zip.infolist()
        except (zipfile.BadZipFile, zlib.error, EOFError, ValueError) as exc:
            raise ErreurExcel("Classeur illisible : fichier .xlsx / .xlsm invalide ou corrompu.") from exc
        if len(infos) > PARTIES_MAX:
            raise ErreurExcel("Classeur refusé : trop de parties dans l'archive.")
        noms = [i.filename for i in infos]
        if len(set(noms)) != len(noms):
            raise ErreurExcel("Classeur refusé : parties en double dans l'archive.")
        self.infos = {i.filename: i for i in infos}

    def compter(self, n: int, partie: int) -> None:
        self.total += n
        if partie > self.reglages.excel_partie_max or self.total > self.reglages.excel_total_max:
            raise ErreurExcel("Classeur refusé : contenu trop volumineux une fois décompressé.", 413)

    def existe(self, nom: str) -> bool:
        return nom in self.infos

    def ouvrir(self, nom: str):
        info = self.infos.get(nom)
        if info is None:
            raise ErreurExcel(f"Classeur incomplet : partie {nom} absente.")
        if info.flag_bits & 0x1:
            raise ErreurExcel("Classeur chiffré : non lu.")
        try:
            return io.BufferedReader(_Flux(self, self.zip.open(info), nom), 1 << 16)
        except (zipfile.BadZipFile, NotImplementedError, zlib.error, RuntimeError) as exc:
            raise ErreurExcel("Classeur corrompu ou compression non prise en charge.") from exc

    def octets(self, nom: str) -> bytes:
        with self.ouvrir(nom) as f:
            try:
                return f.read()
            except (zipfile.BadZipFile, zlib.error, EOFError) as exc:
                raise ErreurExcel("Classeur corrompu (archive illisible).") from exc

    def xml(self, nom: str):
        brut = self.octets(nom)
        _sans_dtd(brut[:4096])
        try:
            return etree.fromstring(brut, _PARSEUR)
        except etree.XMLSyntaxError as exc:
            raise ErreurExcel(f"Classeur corrompu : XML illisible ({posixpath.basename(nom)}).") from exc

    def relations(self, partie: str) -> dict:
        """{Id: (type court, cible interne | None si externe ou hors du paquet)}."""
        dossier, base = posixpath.split(partie)
        rels = posixpath.join(dossier, "_rels", base + ".rels")
        if not self.existe(rels):
            return {}
        sortie = {}
        for r in self.xml(rels).iterfind("pr:Relationship", _NS):
            genre = (r.get("Type") or "").rsplit("/", 1)[-1]
            cible = r.get("Target") or ""
            if r.get("TargetMode") == "External":
                sortie[r.get("Id")] = (genre, None)   # liaison externe : jamais suivie
                continue
            chemin = cible.lstrip("/") if cible.startswith("/") else posixpath.normpath(posixpath.join(dossier, cible))
            sortie[r.get("Id")] = (genre, chemin if not chemin.startswith("..") and self.existe(chemin) else None)
        return sortie


# -- classeur : feuilles, styles, chaînes, noms ------------------------------------------------------------------

def _col(lettres: str) -> int:
    n = 0
    for ch in lettres:
        n = n * 26 + ord(ch) - 64
    return n


def _lettres(n: int) -> str:
    s = ""
    while n:
        n, r = divmod(n - 1, 26)
        s = chr(65 + r) + s
    return s


_CELLULE = re.compile(r"\$?([A-Z]{1,3})\$?(\d{1,7})")


def _ref(texte: str) -> tuple[int, int]:
    m = _CELLULE.fullmatch(texte)
    if not m:
        raise ValueError(texte)
    return int(m.group(2)), _col(m.group(1))


def _plage(texte: str) -> tuple[int, int, int, int]:
    debut, _, fin = texte.partition(":")
    r1, c1 = _ref(debut)
    r2, c2 = _ref(fin) if fin else (r1, c1)
    return min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2)


def nom_plage(p) -> str:
    r1, c1, r2, c2 = p
    return f"{_lettres(c1)}{r1}" + ("" if (r1, c1) == (r2, c2) else f":{_lettres(c2)}{r2}")


def _classer_format(code: str) -> tuple[str, int]:
    """(genre, décimales) d'un format numérique Excel : general, number, percent, date, time, text."""
    if not code or code.lower() == "general":
        return "general", 0
    section = code.split(";")[0]
    nettoye = re.sub(r'"[^"]*"|\\.|_.|\*.', "", section)
    nettoye = re.sub(r"\[[^\]]*\]", "", nettoye)
    if "@" in nettoye and not re.search(r"[0#?]", nettoye):
        return "text", 0
    trouve = re.search(r"\.([0#?]+)", nettoye)
    decimales = min(6, len(trouve.group(1))) if trouve else 0
    if "%" in nettoye:
        return "percent", decimales
    if re.search(r"[dy]", nettoye, re.I) or re.search(r"m{3,}", nettoye, re.I) or \
            (re.search(r"m", nettoye, re.I) and not re.search(r"[hs]", nettoye, re.I) and not re.search(r"[0#?]", nettoye)):
        return "date", 0
    if re.search(r"[hs]", nettoye, re.I) and not re.search(r"[0#?]", nettoye):
        return "time", 0
    if re.search(r"E[+-]", nettoye, re.I):
        return "number", decimales
    return "number", decimales


_FORMATS_INTEGRES = {0: "General", 1: "0", 2: "0.00", 3: "#,##0", 4: "#,##0.00", 9: "0%", 10: "0.00%", 11: "0.00E+00",
                     12: "# ?/?", 13: "# ??/??", 14: "dd/mm/yyyy", 15: "d-mmm-yy", 16: "d-mmm", 17: "mmm-yy",
                     18: "h:mm AM/PM", 19: "h:mm:ss AM/PM", 20: "h:mm", 21: "h:mm:ss", 22: "dd/mm/yyyy h:mm",
                     37: "#,##0 ;(#,##0)", 38: "#,##0 ;[Red](#,##0)", 39: "#,##0.00;(#,##0.00)",
                     40: "#,##0.00;[Red](#,##0.00)", 45: "mm:ss", 46: "[h]:mm:ss", 47: "mmss.0", 48: "##0.0E+0", 49: "@"}
_FORMATS_INTEGRES.update({i: "dd/mm/yyyy" for i in (27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 50, 51, 52, 53, 54, 55, 56, 57, 58)})


class Classeur:
    """Classeur ouvert en lecture : feuilles, noms définis, styles, chaînes et thème (lus à la demande)."""

    # relations du paquet (racine) : /_rels/.rels
    @staticmethod
    def ouvrir(archive: _Archive) -> "Classeur":
        if not archive.existe("_rels/.rels"):
            raise ErreurExcel("Classeur illisible : relations du paquet absentes.")
        principal = None
        for r in archive.xml("_rels/.rels").iterfind("pr:Relationship", _NS):
            if (r.get("Type") or "").endswith("/officeDocument") and r.get("TargetMode") != "External":
                principal = (r.get("Target") or "").lstrip("/")
        if not principal or not archive.existe(principal):
            raise ErreurExcel("Classeur illisible : classeur principal absent (fichier .xlsx / .xlsm attendu).")
        c = Classeur.__new__(Classeur)
        c.a = archive
        c._initialiser(principal)
        return c

    def _initialiser(self, principal: str) -> None:
        a = self.a
        self.partie = principal
        wb = a.xml(principal)
        if etree.QName(wb).localname != "workbook":
            raise ErreurExcel("Classeur illisible : ce n'est pas un classeur Excel.")
        pr = wb.find("s:workbookPr", _NS)
        self.date1904 = pr is not None and pr.get("date1904") in ("1", "true")
        calc = wb.find("s:calcPr", _NS)
        self.avertissements = []
        if calc is not None and calc.get("fullCalcOnLoad") in ("1", "true"):
            self.avertissements.append("Le classeur demande un recalcul complet à l'ouverture : les valeurs enregistrées "
                                       "dans le fichier peuvent ne pas être à jour (TRAME ne recalcule jamais).")
        if calc is not None and calc.get("calcMode") == "manual":
            self.avertissements.append("Le classeur est en calcul manuel : les valeurs enregistrées peuvent ne pas être "
                                       "à jour (TRAME ne recalcule jamais).")
        rels = a.relations(principal)
        self.rels = rels
        if any(g == "externalLink" for g, _ in rels.values()) or wb.find("s:externalReferences", _NS) is not None:
            self.avertissements.append("Le classeur contient des liaisons vers d'autres classeurs : TRAME ne les suit ni ne "
                                       "les actualise (valeurs enregistrées seulement).")
        self.feuilles = []
        for f in wb.iterfind("s:sheets/s:sheet", _NS):
            genre, chemin = rels.get(f.get(_R_ID), (None, None))
            if chemin is None or genre not in ("worksheet", "chartsheet"):
                continue
            self.feuilles.append({"name": f.get("name") or "", "path": chemin, "kind": genre,
                                  "hidden": f.get("state") in ("hidden", "veryHidden")})
        toutes = [f.get("name") for f in wb.iterfind("s:sheets/s:sheet", _NS)]
        self.noms = []
        for n in wb.iterfind("s:definedNames/s:definedName", _NS):
            local = n.get("localSheetId")
            portee = toutes[int(local)] if local is not None and local.isdigit() and int(local) < len(toutes) else None
            self.noms.append({"name": n.get("name") or "", "scope": portee, "hidden": n.get("hidden") in ("1", "true"),
                              "text": (n.text or "").strip()})
        self._chaines = self._styles = self._theme = None

    def feuille(self, nom: str) -> dict | None:
        return next((f for f in self.feuilles if f["name"] == nom), None)

    # chaînes partagées
    @property
    def chaines(self) -> list[str]:
        if self._chaines is None:
            self._chaines = []
            cible = next((c for g, c in self.rels.values() if g == "sharedStrings" and c), None)
            if cible:
                for si in self.a.xml(cible).iterfind("s:si", _NS):
                    self._chaines.append("".join(si.xpath("./s:t/text()|./s:r/s:t/text()", namespaces=_NS)))
        return self._chaines

    # thème : couleurs (dk1, lt1, accent1...) et polices
    @property
    def theme(self):
        if self._theme is None:
            th = conversion.Theme.__new__(conversion.Theme)   # P9-12 : même résolveur de couleurs DrawingML que l'import PowerPoint
            th.couleurs, th.styles, th.titre, th.corps = {}, {}, "Calibri", "Calibri"
            th.correspondance = {"bg1": "lt1", "tx1": "dk1", "bg2": "lt2", "tx2": "dk2"}
            cible = next((c for g, c in self.rels.values() if g == "theme" and c), None)
            if cible:
                xml = self.a.xml(cible)
                schema = xml.find(".//a:clrScheme", _NS)
                for noeud in schema if schema is not None else []:
                    couleur = noeud.find("a:srgbClr", _NS)
                    valeur = couleur.get("val") if couleur is not None else None
                    if valeur is None and noeud.find("a:sysClr", _NS) is not None:
                        valeur = noeud.find("a:sysClr", _NS).get("lastClr")
                    if valeur and re.fullmatch(r"[0-9A-Fa-f]{6}", valeur):
                        th.couleurs[etree.QName(noeud).localname] = "#" + valeur.upper()
                majeure, mineure = xml.find(".//a:majorFont/a:latin", _NS), xml.find(".//a:minorFont/a:latin", _NS)
                th.titre = (majeure.get("typeface") if majeure is not None else None) or th.titre
                th.corps = (mineure.get("typeface") if mineure is not None else None) or th.corps
            self._theme = th
        return self._theme

    def couleur_cellule(self, noeud) -> str | None:
        """#RRGGBB d'une couleur SpreadsheetML (rgb, theme + tint, indexed) ; automatique : None."""
        if noeud is None or noeud.get("auto") in ("1", "true"):
            return None
        base = None
        if noeud.get("rgb") and re.fullmatch(r"[0-9A-Fa-f]{8}|[0-9A-Fa-f]{6}", noeud.get("rgb")):
            base = noeud.get("rgb")[-6:].upper()
        elif noeud.get("theme") and noeud.get("theme").isdigit() and int(noeud.get("theme")) < len(_THEME_EXCEL):
            base = (self.theme.couleurs.get(_THEME_EXCEL[int(noeud.get("theme"))]) or "")[1:] or None
        elif noeud.get("indexed") and noeud.get("indexed").isdigit():
            base = _COULEURS_INDEXEES.get(int(noeud.get("indexed")))
        if not base:
            return None
        try:
            teinte = float(noeud.get("tint") or 0)
        except ValueError:
            teinte = 0
        if teinte:
            import colorsys
            r, g, b = (int(base[i:i + 2], 16) / 255 for i in (0, 2, 4))
            h, l, s = colorsys.rgb_to_hls(r, g, b)
            l = l * (1 + teinte) if teinte < 0 else l * (1 - teinte) + teinte
            r, g, b = colorsys.hls_to_rgb(h, max(0.0, min(1.0, l)), s)
            base = "".join(f"{round(c * 255):02X}" for c in (r, g, b))
        return "#" + base

    # styles : formats numériques, polices, remplissages, alignements
    @property
    def styles(self) -> dict:
        if self._styles is None:
            st = {"formats": dict(_FORMATS_INTEGRES), "xfs": [], "polices": [], "fonds": []}
            cible = next((c for g, c in self.rels.values() if g == "styles" and c), None)
            if cible:
                xml = self.a.xml(cible)
                for nf in xml.iterfind("s:numFmts/s:numFmt", _NS):
                    if (nf.get("numFmtId") or "").isdigit():
                        st["formats"][int(nf.get("numFmtId"))] = nf.get("formatCode") or ""
                for f in xml.iterfind("s:fonts/s:font", _NS):
                    taille = f.find("s:sz", _NS)
                    nom = f.find("s:name", _NS)
                    souligne = f.find("s:u", _NS)
                    st["polices"].append({
                        "fontFamily": nom.get("val") if nom is not None else None,
                        "fontSizePt": _flottant(taille.get("val")) if taille is not None else None,
                        "bold": _drapeau(f.find("s:b", _NS)), "italic": _drapeau(f.find("s:i", _NS)),
                        "underline": souligne is not None and souligne.get("val", "single") != "none",
                        "color": self.couleur_cellule(f.find("s:color", _NS))})
                for f in xml.iterfind("s:fills/s:fill", _NS):
                    motif = f.find("s:patternFill", _NS)
                    fond = None
                    if motif is not None and motif.get("patternType") == "solid":
                        fond = self.couleur_cellule(motif.find("s:fgColor", _NS))
                    st["fonds"].append(fond)
                for x in xml.iterfind("s:cellXfs/s:xf", _NS):
                    al = x.find("s:alignment", _NS)
                    st["xfs"].append({"numFmtId": int(x.get("numFmtId") or 0), "fontId": int(x.get("fontId") or 0),
                                      "fillId": int(x.get("fillId") or 0),
                                      "align": _ALIGN.get(al.get("horizontal")) if al is not None and al.get("horizontal") else None})
            self._styles = st
        return self._styles

    def xf(self, index: int) -> dict:
        xfs = self.styles["xfs"]
        return xfs[index] if 0 <= index < len(xfs) else {"numFmtId": 0, "fontId": 0, "fillId": 0, "align": None}

    def date_iso(self, serie: float) -> str | None:
        if not math.isfinite(serie) or serie < 0 or serie > 2958465:
            return None
        base = date(1904, 1, 1) if self.date1904 else date(1899, 12, 30)
        return (base + timedelta(days=int(math.floor(serie)))).isoformat()


def _flottant(v) -> float | None:
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) else None


def _decimales_reelles(nombre: float) -> int:
    """Format « Standard » : décimales réellement présentes dans la valeur, au plus 6 (comme P7-20 D3)."""
    texte = repr(float(nombre))
    if "e" in texte or "E" in texte:
        return 6 if abs(nombre) < 1 else 0
    return min(6, len(texte.split(".")[1].rstrip("0"))) if "." in texte else 0


def _drapeau(noeud) -> bool:
    return noeud is not None and noeud.get("val", "1") not in ("0", "false")


# -- cellules ---------------------------------------------------------------------------------------------------

def _canon(v) -> str:
    """Texte canonique d'une valeur (libellés et identités) : 2024.0 -> « 2024 »."""
    if isinstance(v, float):
        return str(int(v)) if v.is_integer() and abs(v) < 1e15 else repr(v)
    if isinstance(v, bool):
        return "VRAI" if v else "FAUX"
    return "" if v is None else str(v).strip()


def _cellule(classeur: Classeur, c, avec_style: bool) -> dict:
    """Cellule typée : k = n (nombre), s (texte), d (date), b (booléen), vide, e (erreur), nr (formule sans résultat)."""
    t = c.get("t") or "n"
    f = c.find(_S + "f")
    v = c.find(_S + "v")
    formule = f is not None
    xf = classeur.xf(int(c.get("s") or 0))
    sortie: dict = {}
    if formule:
        sortie["f"] = 1
    if t == "inlineStr":
        texte = "".join(c.xpath("./s:is/s:t/text()|./s:is/s:r/s:t/text()", namespaces=_NS))
        sortie.update(k="s", v=texte)
    elif v is None:
        sortie.update(k="nr" if formule else "vide")
    else:
        brut = v.text or ""
        if t == "e":
            sortie.update(k="e", v=brut or "#ERREUR")
            # P12-28 : format numérique DÉCLARÉ par Excel pour cette cellule (pourcentage / nombre) : il sert seulement à choisir le
            # format d'une colonne dont toutes les cellules sont en erreur. Aucune valeur n'en est tirée.
            genre, dec = _classer_format(classeur.styles["formats"].get(xf["numFmtId"], "General"))
            if genre in ("percent", "number"):
                sortie["fmt"] = {"kind": genre, "decimals": dec}
        elif t == "s":
            try:
                sortie.update(k="s", v=classeur.chaines[int(brut)])
            except (ValueError, IndexError):
                raise ErreurExcel("Classeur corrompu : chaîne partagée introuvable.")
        elif t in ("str",):
            sortie.update(k="s", v=brut)
        elif t == "b":
            sortie.update(k="b", v=brut in ("1", "true"))
        elif t == "d":
            sortie.update(k="d", v=brut[:10])
        else:
            nombre = _flottant(brut)
            if nombre is None:
                sortie.update(k="e", v="#VALEUR ILLISIBLE", ill=1)   # P12-28 : donnée illisible, PAS une erreur Excel : reste bloquante
            else:
                code = classeur.styles["formats"].get(xf["numFmtId"], "General")
                genre, dec = _classer_format(code)
                if genre == "date":
                    iso = classeur.date_iso(nombre)
                    sortie.update(k="d", v=iso) if iso else sortie.update(k="e", v="#DATE ILLISIBLE", ill=1)
                elif genre == "time":
                    secondes = round((nombre % 1) * 86400)
                    sortie.update(k="s", v=f"{secondes // 3600:02d}:{secondes % 3600 // 60:02d}")
                elif genre == "percent":
                    sortie.update(k="n", v=conversion._fois_cent(nombre), fmt={"kind": "percent", "decimals": dec})
                else:
                    sortie.update(k="n", v=nombre, fmt={"kind": "number", "decimals": dec if genre == "number" else _decimales_reelles(nombre)})
    if formule and sortie["k"] == "s" and (sortie["v"].strip().upper() in _ERREURS or _TEXTE_ERREUR.match(sortie["v"])):
        # Résultat TEXTE d'une formule qui reproduit une erreur (Bloomberg : « #N/A Requesting Data... ») : jamais une donnée.
        # P12-28 : une constante saisie « #N/A » (aucune formule) reste un TEXTE ordinaire ; seule une vraie erreur typée (t="e")
        # ou ce résultat de formule est une erreur.
        sortie.update(k="e", txt=1)
    if avec_style:
        police = classeur.styles["polices"][xf["fontId"]] if xf["fontId"] < len(classeur.styles["polices"]) else {}
        fond = classeur.styles["fonds"][xf["fillId"]] if xf["fillId"] < len(classeur.styles["fonds"]) else None
        st = {k: v for k, v in police.items() if v not in (None, False)}
        if fond:
            st["background"] = fond
        if xf["align"]:
            st["align"] = xf["align"]
        if st:
            sortie["st"] = st
    return sortie


def _lire_cellules(classeur: Classeur, chemin: str, plages: list, avec_style: bool) -> dict:
    """Cellules des plages demandées d'une feuille, lues en flux : {(ligne, colonne): cellule}, plus hauteurs de
    lignes, largeurs de colonnes et dimensions par défaut (clés spéciales)."""
    lmax = max(p[2] for p in plages)
    cellules, hauteurs, largeurs = {}, {}, []
    defaut = {"ligne": 15.0, "colonne": 8.43}
    dedans = lambda r, k: any(p[0] <= r <= p[2] and p[1] <= k <= p[3] for p in plages)  # noqa: E731
    tags = [_S + "row", _S + "col", _S + "sheetFormatPr"]
    flux = classeur.a.ouvrir(chemin)
    try:
        contexte = etree.iterparse(flux, events=("end",), tag=tags, resolve_entities=False, no_network=True,
                                   load_dtd=False, huge_tree=False, remove_comments=True)
        rang = 0
        for _, el in contexte:
            nom = etree.QName(el).localname
            if nom == "sheetFormatPr":
                defaut["ligne"] = _flottant(el.get("defaultRowHeight")) or defaut["ligne"]
                defaut["colonne"] = _flottant(el.get("defaultColWidth")) or _flottant(el.get("baseColWidth")) and \
                    (_flottant(el.get("baseColWidth")) + 0.71) or defaut["colonne"]
                continue
            if nom == "col":
                largeurs.append((int(el.get("min") or 0), int(el.get("max") or 0), _flottant(el.get("width")),
                                 el.get("hidden") in ("1", "true")))
                continue
            rang = int(el.get("r")) if (el.get("r") or "").isdigit() else rang + 1
            if rang > lmax:
                break
            if any(p[0] <= rang <= p[2] for p in plages):
                if el.get("customHeight") in ("1", "true") or el.get("ht"):
                    hauteurs[rang] = _flottant(el.get("ht"))
                colonne = 0
                for c in el.iterfind(_S + "c"):
                    m = _CELLULE.fullmatch(c.get("r") or "")
                    colonne = _col(m.group(1)) if m else colonne + 1
                    if dedans(rang, colonne):
                        cellules[(rang, colonne)] = _cellule(classeur, c, avec_style)
            el.clear()
            while el.getprevious() is not None:
                del el.getparent()[0]
    except etree.XMLSyntaxError as exc:
        raise ErreurExcel("Classeur corrompu : feuille illisible.") from exc
    finally:
        flux.close()
    return {"cellules": cellules, "hauteurs": hauteurs, "largeurs": largeurs, "defaut": defaut}


def _largeur_pt(lu: dict, colonne: int) -> float:
    for mini, maxi, largeur, masquee in lu["largeurs"]:
        if mini <= colonne <= maxi and largeur:
            return round(max(4.0, (largeur * 7 + 5) * 0.75), 2)
    return round((lu["defaut"]["colonne"] * 7 + 5) * 0.75, 2)


# -- objets du classeur : tableaux, noms, graphiques --------------------------------------------------------------

_NOM_DEFINI = re.compile(r"^(?:'((?:[^']|'')+)'|([^'!\[\](),;\s:]+))!(\$?[A-Z]{1,3}\$?\d{1,7}(?::\$?[A-Z]{1,3}\$?\d{1,7})?)$")


def _analyser_nom(texte: str) -> tuple[str | None, tuple | None, str | None]:
    """(feuille, plage, motif de refus) d'un nom défini. Seules les plages rectangulaires d'une feuille sont acceptées."""
    t = texte.strip().lstrip("=")
    if "[" in t:
        return None, None, "référence vers un autre classeur (externe)"
    if "#REF!" in t.upper():
        return None, None, "référence invalide (#REF!)"
    m = _NOM_DEFINI.fullmatch(t)
    if m:
        feuille = (m.group(1) or "").replace("''", "'") or m.group(2)
        try:
            return feuille, _plage(m.group(3)), None
        except ValueError:
            return None, None, "plage illisible"
    if "(" in t:
        return None, None, "nom dynamique ou calculé (formule) : nécessite un calcul"
    if "," in t or ";" in t or " " in t.strip():
        return None, None, "plage discontinue"
    if re.search(r"!\$?[A-Z]{1,3}:\$?[A-Z]{1,3}$|!\$?\d+:\$?\d+$", t):
        return None, None, "colonne ou ligne entière non prise en charge"
    return None, None, "constante ou formule, pas une plage de cellules"


def _tableaux(classeur: Classeur, feuille: dict) -> list[dict]:
    sortie = []
    for genre, cible in classeur.a.relations(feuille["path"]).values():
        if genre != "table" or not cible:
            continue
        t = classeur.a.xml(cible)
        try:
            plage = _plage(t.get("ref") or "")
        except ValueError:
            continue
        colonnes = [{"id": c.get("id") or "", "name": c.get("name") or ""} for c in t.iterfind("s:tableColumns/s:tableColumn", _NS)]
        # Excel montre le nom du tableau (Création › Nom du tableau). Tant que le classeur reste ouvert, l'attribut
        # OOXML `name` et `displayName` peuvent diverger : les deux restent des clés de reconnaissance, un seul objet.
        affiche = (t.get("displayName") or "").strip()
        interne = (t.get("name") or "").strip()
        visible = affiche or interne
        alias = []
        for nom in (visible, interne, affiche):
            if nom and nom not in alias:
                alias.append(nom)
        sortie.append({"name": visible, "alias": alias, "plage": plage,
                       "entete": int(t.get("headerRowCount") or 1), "totaux": int(t.get("totalsRowCount") or 0),
                       "colonnes": colonnes})
    return sortie


def _graphiques(classeur: Classeur, feuille: dict) -> list[dict]:
    """Graphiques ancrés dans la feuille : nom (xdr:cNvPr/@name, renommable dans Excel), partie du graphique."""
    sortie = []
    for genre, cible in classeur.a.relations(feuille["path"]).values():
        if genre != "drawing" or not cible:
            continue
        rels = classeur.a.relations(cible)
        dessin = classeur.a.xml(cible)
        for cadre in dessin.iter("{%s}graphicFrame" % _NS["xdr"]):
            pr = cadre.find("xdr:nvGraphicFramePr/xdr:cNvPr", _NS)
            donnees = cadre.find("a:graphic/a:graphicData", _NS)
            if pr is None or donnees is None:
                continue
            ref = donnees.find("c:chart", _NS)
            nom = pr.get("name") or ""
            if ref is None:
                if "chartex" in (donnees.get("uri") or "") or any("chartex" in (etree.QName(e).namespace or "") for e in donnees):
                    sortie.append({"name": nom, "partie": None, "motif": "graphique Excel 2016 (cascade, histogramme, "
                                                                          "carte…) non pris en charge"})
                continue
            partie = rels.get(ref.get(_R_ID), (None, None))[1]
            sortie.append({"name": nom, "partie": partie, "motif": None if partie else "graphique illisible"})
    noms = [g["name"] for g in sortie]
    for g in sortie:
        if not g["name"].strip():
            g["motif"] = g["motif"] or "graphique sans nom : nommez-le dans Excel"
        elif noms.count(g["name"]) > 1:
            g["motif"] = g["motif"] or "nom en double sur la feuille : renommez le graphique dans Excel"
    return sortie


def _empreinte(octets: bytes, st: os.stat_result) -> dict:
    return {"sha256": hashlib.sha256(octets).hexdigest(), "taille": st.st_size, "modifie": _iso(st.st_mtime)}


def _lecture_transitoire(exc: ErreurExcel) -> bool:
    """Enregistrement Excel en cours : verrou bref, remplacement du fichier, ou archive encore incomplète.
    Les refus de chemin, de lien et de taille ne sont jamais rejoués."""
    if exc.statut in (409, 423) or str(exc) == _OUVERTURE_REFUSEE:
        return True
    texte = str(exc)
    return exc.statut == 422 and any(mot in texte for mot in ("illisible", "corrompu", "interrompu", "incomplet"))


def _ouvrir_une_fois(reglages: Settings, saisie) -> tuple[dict, Classeur, dict]:
    racine, relatif, chemin, reel_base, parties, vettes = _localiser_complet(reglages, saisie)
    octets, st = _lire_octets(chemin, reglages.excel_taille_max, (reel_base, parties, vettes))
    classeur = Classeur.ouvrir(_Archive(octets, reglages))
    source = {"root": racine, "path": relatif, "display": affichage(racine, relatif)}
    return source, classeur, _empreinte(octets, st)


def _ouvrir(reglages: Settings, saisie) -> tuple[dict, Classeur, dict]:
    """Relit le classeur si Excel est en train de l'enregistrer. Jamais une lecture précédente à la place de l'échec."""
    dernier = None
    for essai in range(5):
        try:
            return _ouvrir_une_fois(reglages, saisie)
        except ErreurExcel as exc:
            dernier = exc
            if essai == 4 or not _lecture_transitoire(exc):
                if essai and str(exc) == _OUVERTURE_REFUSEE:
                    raise ErreurExcel("Fichier Excel en cours d'enregistrement : réessayez dans un instant.", 409) from exc
                raise
            time.sleep(0.04 * (2 ** essai))
    raise dernier


def inspecter(reglages: Settings, saisie) -> dict:
    """Feuilles et objets détectés (tableaux nommés, noms définis, graphiques), utilisables ou non (motif)."""
    source, classeur, empreinte = _ouvrir(reglages, saisie)
    objets, miroirs = [], set()
    for f in classeur.feuilles:
        if f["kind"] == "worksheet":
            for t in _tableaux(classeur, f):
                for alias in t["alias"]:
                    miroirs.add((f["name"], alias.casefold(), t["plage"]))
                objets.append({"type": "table", "name": t["name"], "alias": t["alias"], "sheet": f["name"], "scope": None,
                               "detail": nom_plage(t["plage"]), "utilisable": True, "motif": None})
        for g in _graphiques(classeur, f):
            objets.append({"type": "chart", "name": g["name"], "sheet": f["name"], "scope": None, "detail": None,
                           "utilisable": g["motif"] is None, "motif": g["motif"]})
    for n in classeur.noms:
        if n["hidden"] or n["name"].startswith("_xlnm.") or n["name"].startswith("_"):
            continue
        feuille, plage, motif = _analyser_nom(n["text"])
        if plage is not None and (feuille, n["name"].casefold(), plage) in miroirs:
            continue   # le tableau homonyme couvre déjà cette plage : une seule entrée dans le catalogue
        if feuille is not None and classeur.feuille(feuille) is None:
            motif = "feuille référencée introuvable"
        objets.append({"type": "name", "name": n["name"], "sheet": feuille or n["scope"] or "", "scope": n["scope"],
                       "detail": nom_plage(plage) if plage else None, "utilisable": motif is None, "motif": motif})
    return {"source": source, "empreinte": empreinte, "avertissements": classeur.avertissements,
            "feuilles": [{"name": f["name"], "hidden": f["hidden"]} for f in classeur.feuilles], "objets": objets}


def lire(reglages: Settings, saisie, demandes) -> dict:
    """Données des objets demandés, classeur lu UNE fois : [{ok, objet | erreur, cellules}] dans l'ordre des demandes."""
    if not isinstance(demandes, list) or not 1 <= len(demandes) <= 50:
        raise ErreurExcel("De 1 à 50 objets attendus.")
    source, classeur, empreinte = _ouvrir(reglages, saisie)
    resultats = []
    for d in demandes:
        try:
            if not isinstance(d, dict) or d.get("type") not in ("table", "name", "chart") \
                    or not isinstance(d.get("name"), str) or not isinstance(d.get("sheet"), str):
                raise ErreurObjet("Objet Excel attendu : type, feuille et nom.")
            objet = _lire_objet(classeur, d)
            objet["signature"] = hashlib.sha256(json.dumps(_donnees_seules(objet), sort_keys=True, ensure_ascii=False)
                                                .encode("utf-8")).hexdigest()
            resultats.append({"ok": True, "objet": objet})
        except ErreurObjet as exc:
            resultats.append({"ok": False, "erreur": str(exc), "cellules": exc.cellules[:50]})
    return {"source": source, "empreinte": empreinte, "avertissements": classeur.avertissements, "resultats": resultats}


def _donnees_seules(objet: dict) -> dict:
    """Ce qui compte pour savoir si l'objet source a changé : structure et valeurs, sans mise en forme."""
    if objet["type"] == "chart":
        return {"t": objet["chartType"], "x": objet["xKind"],
                "s": [[s["name"], s["points"]] for s in objet["series"]], "p": [[p["label"], p["value"]] for p in objet["slices"]]}
    sans = lambda c: {k: c.get(k) for k in ("k", "v")}  # noqa: E731
    return {"c": [[c["id"], c["header"]] for c in objet["columns"]],
            "h": [sans(c) for c in objet["headerCells"] or []],
            "r": [[r["label"], [sans(c) for c in r["cells"]]] for r in objet["rows"]]}


def _un_par_nom(items: list, nom: str, noms_de):
    """L'objet dont un nom est exactement `nom`, ou l'unique objet égal sans tenir compte de la casse.
    Une liste si plusieurs correspondent (ambigu), None si aucun."""
    exact = [x for x in items if nom in noms_de(x)]
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        return exact
    bas = nom.casefold()
    souple = [x for x in items if any((n or "").casefold() == bas for n in noms_de(x))]
    if len(souple) == 1:
        return souple[0]
    return souple or None


def _lire_objet(classeur: Classeur, d: dict) -> dict:
    if d["type"] == "chart":
        return _lire_graphique(classeur, d)
    feuille = classeur.feuille(d["sheet"])
    if (feuille is None or feuille["kind"] != "worksheet") and d["type"] == "table":
        raise ErreurObjet(f"Feuille « {d['sheet']} » introuvable dans le classeur.")
    if d["type"] == "table":
        locaux = [t for f in classeur.feuilles if f["kind"] == "worksheet" and f["name"] == d["sheet"] for t in _tableaux(classeur, f)]
        trouve = _un_par_nom(locaux, d["name"], lambda t: t["alias"])
        if isinstance(trouve, list):
            raise ErreurObjet(f"Plusieurs tableaux portent le nom « {d['name']} » sur la feuille « {d['sheet']} » : "
                              "renommez-les dans Excel pour n'en garder qu'un.")
        t = trouve if isinstance(trouve, dict) else None
        if t is None:
            ailleurs = any(isinstance(_un_par_nom(_tableaux(classeur, f), d["name"], lambda t: t["alias"]), dict)
                           for f in classeur.feuilles if f["kind"] == "worksheet" and f["name"] != d["sheet"])
            raise ErreurObjet(f"Tableau Excel « {d['name']} » introuvable sur la feuille « {d['sheet']} »"
                              + (" (il existe sur une autre feuille)." if ailleurs else " (supprimé ou renommé ?)."))
        r1, c1, r2, c2 = t["plage"]
        entete = r1 if t["entete"] > 0 else None
        debut = r1 + t["entete"]
        colonnes = [{"id": col["id"], "header": col["name"]} for col in t["colonnes"]]
        if len(colonnes) != c2 - c1 + 1 or len({c["id"] for c in colonnes}) != len(colonnes):
            raise ErreurObjet("Tableau Excel illisible : colonnes incohérentes avec sa plage.")
        return _lire_grille(classeur, feuille, d, (r1, c1, r2, c2), entete, debut, colonnes)
    candidats = [n for n in classeur.noms if n["name"] == d["name"] and not n["hidden"]
                 and (n["scope"] == d.get("scope") if "scope" in d else True)]
    lus = [(n, *_analyser_nom(n["text"])) for n in candidats]
    refuses = [x for x in lus if x[3]]
    lus = [x for x in lus if x[1] == d["sheet"]]
    if not lus and refuses:
        raise ErreurObjet(f"Nom défini « {d['name']} » refusé : {refuses[0][3]}.")
    if feuille is None or feuille["kind"] != "worksheet":
        raise ErreurObjet(f"Feuille « {d['sheet']} » introuvable dans le classeur.")
    if not lus:
        raise ErreurObjet(f"Nom défini « {d['name']} » introuvable sur la feuille « {d['sheet']} » (supprimé ou renommé ?).")
    if len(lus) > 1:
        plages = {x[2] for x in lus}
        locaux = [x for x in lus if x[0]["scope"] == d["sheet"]]
        if len(plages) == 1 and None not in plages and len(locaux) == 1:
            lus = locaux   # même plage : la portée locale ne désigne pas une autre source
        else:
            raise ErreurObjet(f"Nom défini « {d['name']} » ambigu (plusieurs portées ou plages distinctes).")
    _, nom_feuille, plage, motif = lus[0]
    if motif:
        raise ErreurObjet(f"Nom défini « {d['name']} » refusé : {motif}.")
    r1, c1, r2, c2 = plage
    if r2 - r1 < 1:
        raise ErreurObjet(f"Nom défini « {d['name']} » : au moins deux lignes attendues (1re ligne = en-têtes de colonnes).")
    if r2 - r1 + 1 > LIGNES_MAX + 1 or c2 - c1 + 1 > COLONNES_MAX:   # D5 : dimensions contrôlées avant toute lecture ou allocation
        raise ErreurObjet(f"Nom défini « {d['name']} » trop grand pour un tableau TRAME ({r2 - r1 + 1} lignes × {c2 - c1 + 1} colonnes ; "
                          f"au plus {LIGNES_MAX} × {COLONNES_MAX}).")
    # convention des plages nommées : la 1re ligne contient les en-têtes, uniques et non vides ; ils identifient les colonnes
    lu = _lire_cellules(classeur, feuille["path"], [(r1, c1, r1, c2)], False)["cellules"]
    entetes = []
    for c in range(c1, c2 + 1):
        cel = lu.get((r1, c), {"k": "vide"})
        if cel["k"] in ("e", "nr"):
            raise ErreurObjet(f"En-tête {nom_plage((r1, c, r1, c))} en erreur ou sans résultat enregistré.",
                              [{"ref": nom_plage((r1, c, r1, c)), "probleme": cel.get("v") or "formule sans résultat"}])
        entetes.append(_canon(cel.get("v")))
    if any(not e for e in entetes) or len({e.casefold() for e in entetes}) != len(entetes):
        raise ErreurObjet(f"Nom défini « {d['name']} » : la 1re ligne doit contenir des en-têtes de colonnes uniques et non "
                          "vides (ils identifient les colonnes lors des actualisations).")
    colonnes = [{"id": e, "header": e} for e in entetes]
    return _lire_grille(classeur, feuille, d, plage, r1, r1 + 1, colonnes)


def _echelle(cellules) -> str:
    """Convention numérique des valeurs importées (D2) : « percent » (valeurs × 100 par la lecture), « plain » (valeurs brutes),
    « none » (aucun nombre) ou « mixed:<empreinte> » (cellules des deux conventions : la répartition exacte est comparée)."""
    nums = [c for c in cellules if c and c.get("k") == "n"]
    if not nums:
        return "none"
    flags = ["p" if (c.get("fmt") or {}).get("kind") == "percent" else "n" for c in nums]
    if all(f == "p" for f in flags):
        return "percent"
    if all(f == "n" for f in flags):
        return "plain"
    return "mixed:" + hashlib.sha256("".join(flags).encode()).hexdigest()[:8]


def _lire_grille(classeur, feuille, d, plage, ligne_entete, debut, colonnes) -> dict:
    r1, c1, r2, c2 = plage
    if r2 - debut + 1 > LIGNES_MAX or c2 - c1 + 1 > COLONNES_MAX:
        raise ErreurObjet(f"Objet trop grand pour un tableau TRAME ({r2 - debut + 1} lignes × {c2 - c1 + 1} colonnes ; "
                          f"au plus {LIGNES_MAX} × {COLONNES_MAX}).")
    lu = _lire_cellules(classeur, feuille["path"], [plage], True)
    cel = lambda r, c: lu["cellules"].get((r, c), {"k": "vide"})  # noqa: E731
    problemes, erreurs = [], []
    for (r, c), x in sorted(lu["cellules"].items()):
        ref = nom_plage((r, c, r, c))
        if x["k"] == "e" and x.get("ill"):
            problemes.append({"ref": ref, "probleme": x.get("v")})            # valeur illisible : lecture refusée comme avant
        elif x["k"] == "e":
            erreurs.append({"ref": ref, "code": x.get("v"), "texte": bool(x.get("txt"))})   # P12-28 : erreur Excel = donnée conservée telle quelle
        elif x["k"] == "nr":
            problemes.append({"ref": ref, "probleme": "formule sans résultat enregistré"})
    if problemes:
        raise ErreurObjet(f"{len(problemes)} cellule(s) illisible(s) ou sans résultat enregistré dans le fichier "
                          f"(dernières données valides conservées) : "
                          + ", ".join(f"{p['ref']} ({p['probleme']})" for p in problemes[:8])
                          + (" …" if len(problemes) > 8 else "") + ".", problemes)
    hauteur = lambda r: lu["hauteurs"].get(r) or lu["defaut"]["ligne"]  # noqa: E731
    lignes = []
    for r in range(debut, r2 + 1):
        cellules = [cel(r, c) for c in range(c1, c2 + 1)]
        lignes.append({"label": _canon(cellules[0].get("v")), "heightPt": hauteur(r), "cells": cellules})
    if not lignes:
        raise ErreurObjet("Objet Excel sans ligne de données.")
    entetes = [cel(ligne_entete, c) for c in range(c1, c2 + 1)] if ligne_entete else None
    for i, col in enumerate(colonnes):
        col["widthPt"] = _largeur_pt(lu, c1 + i)
        col["scale"] = _echelle(([entetes[i]] if entetes else []) + [ligne["cells"][i] for ligne in lignes])
    objet = {"type": "table", "objectType": d["type"], "name": d["name"], "sheet": d["sheet"], "scope": d.get("scope"),
             "ref": nom_plage(plage), "columns": colonnes, "headerCells": entetes,
             "headerHeightPt": hauteur(ligne_entete) if ligne_entete else None, "rows": lignes,
             "font": {"fontFamily": classeur.theme.corps}}
    if erreurs:
        # P12-28 : avertissement INFORMATIF (jamais bloquant). Les cellules en erreur gardent le type « e » et leur code dans
        # `rows[].cells[]` ; aucune valeur n'est inventée, aucune ligne ni colonne retirée.
        objet["cellErrors"] = erreurs[:200]
        objet["cellErrorCount"] = len(erreurs)
        objet["warnings"] = [f"{len(erreurs)} cellule(s) en erreur Excel, conservée(s) telle(s) quelle(s) dans le tableau (jamais remplacée(s) "
                             "par zéro) : " + ", ".join(f"{e['ref']} ({e['code']})" for e in erreurs[:8]) + (" …" if len(erreurs) > 8 else "")
                             + ". Les calculs qui en dépendent restent en erreur. Corrigez-les dans Excel : la prochaine actualisation reprendra les valeurs."]
    return objet


# -- graphiques ------------------------------------------------------------------------------------------------

_TRACES = {"lineChart": "line", "barChart": "bar", "areaChart": "area", "pieChart": "pie", "doughnutChart": "doughnut",
           "scatterChart": "scatter"}
_NON_PRIS = {"line3DChart": "courbes 3D", "bar3DChart": "histogramme 3D", "area3DChart": "aires 3D", "pie3DChart": "secteurs 3D",
             "ofPieChart": "secteurs de secteurs", "radarChart": "radar", "stockChart": "boursier", "bubbleChart": "bulles",
             "surfaceChart": "surface", "surface3DChart": "surface 3D"}
_LEGENDE = {"b": "bottom", "t": "top", "l": "left", "r": "right", "tr": "right"}


def _texte_riche(noeud) -> str | None:
    if noeud is None:
        return None
    t = " ".join("".join(p.xpath(".//a:t/text()", namespaces=_NS)) for p in noeud.iterfind(".//a:p", _NS)).strip()
    return " ".join(t.split()) or None


def _reference(texte: str) -> tuple[str, tuple]:
    """(feuille, plage) d'une référence de série ; tout le reste est refusé explicitement."""
    feuille, plage, motif = _analyser_nom(texte.strip().strip("()") if texte.count("(") == 1 and "," not in texte else texte)
    if motif:
        raise ErreurObjet(f"Référence de série « {texte[:80]} » non prise en charge : {motif}.")
    r1, c1, r2, c2 = plage
    if r1 != r2 and c1 != c2:
        raise ErreurObjet(f"Référence de série « {texte[:80]} » : une seule ligne ou une seule colonne attendue.")
    return feuille, plage


def _cellules_reference(classeur: Classeur, cache: dict, texte: str) -> tuple[list, list]:
    """Cellules (dans l'ordre) d'une référence, et leurs adresses lisibles."""
    feuille, plage = _reference(texte)
    f = classeur.feuille(feuille)
    if f is None or f["kind"] != "worksheet":
        raise ErreurObjet(f"Feuille « {feuille} » de la série introuvable.")
    r1, c1, r2, c2 = plage
    if (r2 - r1 + 1) * (c2 - c1 + 1) > POINTS_MAX:
        raise ErreurObjet(f"Série trop longue (plus de {POINTS_MAX} points).")
    cle = (f["path"], plage)
    if cle not in cache:
        cache[cle] = _lire_cellules(classeur, f["path"], [plage], False)["cellules"]
    adresses = [(r, c) for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)]
    return [cache[cle].get(a, {"k": "vide"}) for a in adresses], [f"{feuille}!{nom_plage((r, c, r, c))}" for r, c in adresses]


_ENTIER_XML = re.compile(r"[0-9]{1,9}")


def _valeurs_litterales(noeud) -> list:
    """Valeurs saisies directement dans un graphique (c:numLit / c:strLit). Toute donnée du XML qui dimensionne une allocation
    est contrôlée AVANT d'allouer (D5) : nombre déclaré, indices (négatifs, trop grands, en double) et cohérence entre eux."""
    n = noeud.find(".//c:ptCount", _NS)
    declare = None
    if n is not None:
        brut = (n.get("val") or "").strip()
        if not _ENTIER_XML.fullmatch(brut):
            raise ErreurObjet("Valeurs saisies d'un graphique : nombre de points déclaré invalide.")
        declare = int(brut)
        if declare > POINTS_MAX:
            raise ErreurObjet(f"Série trop longue (plus de {POINTS_MAX} points).")
    pts = {}
    for p in noeud.iterfind(".//c:pt", _NS):
        idx = (p.get("idx") or "").strip()
        if not _ENTIER_XML.fullmatch(idx):
            raise ErreurObjet("Valeurs saisies d'un graphique : indice de point invalide (négatif ou illisible).")
        i = int(idx)
        if i >= POINTS_MAX or (declare is not None and i >= declare):
            raise ErreurObjet("Valeurs saisies d'un graphique : indice de point hors limites ou incohérent avec le nombre déclaré.")
        if i in pts or len(pts) >= POINTS_MAX:
            raise ErreurObjet("Valeurs saisies d'un graphique : points en double ou trop nombreux.")
        pts[i] = p.findtext("c:v", namespaces=_NS)
    total = declare if declare is not None else (max(pts) + 1 if pts else 0)
    return [pts.get(i) for i in range(total)]


def _lire_graphique(classeur: Classeur, d: dict) -> dict:
    feuille = classeur.feuille(d["sheet"])
    if feuille is None:
        raise ErreurObjet(f"Feuille « {d['sheet']} » introuvable dans le classeur.")
    tous = _graphiques(classeur, feuille)
    trouve = _un_par_nom(tous, d["name"], lambda g: [g["name"]])
    trouves = trouve if isinstance(trouve, list) else ([] if trouve is None else [trouve])
    if not trouves:
        raise ErreurObjet(f"Graphique « {d['name']} » introuvable sur la feuille « {d['sheet']} » (supprimé ou renommé ?).")
    if len(trouves) > 1:
        raise ErreurObjet(f"Graphique « {d['name']} » en double sur la feuille : renommez-le dans Excel.")
    if trouves[0]["motif"]:
        raise ErreurObjet(f"Graphique « {d['name']} » : {trouves[0]['motif']}.")
    espace = classeur.a.xml(trouves[0]["partie"])
    graphe = espace.find("c:chart", _NS)
    zone = graphe.find("c:plotArea", _NS) if graphe is not None else None
    if zone is None:
        raise ErreurObjet("Graphique illisible (zone de traçage absente).")
    traces = [t for t in zone if etree.QName(t).localname.endswith("Chart")]
    for t in traces:
        nom = etree.QName(t).localname
        if nom in _NON_PRIS:
            raise ErreurObjet(f"Type de graphique non pris en charge : {_NON_PRIS[nom]}.")
        if nom not in _TRACES:
            raise ErreurObjet(f"Type de graphique non pris en charge ({nom}).")
    if not traces:
        raise ErreurObjet("Graphique sans tracé.")
    genres = []
    for t in traces:
        g = _TRACES[etree.QName(t).localname]
        if g == "bar":
            g = "bar" if (t.find("c:barDir", _NS) is not None and t.find("c:barDir", _NS).get("val") == "bar") else "column"
        genres.append(g)
    principal = genres[0]
    if len(traces) > 1 and not all(g in ("line", "column", "area") for g in genres):
        raise ErreurObjet("Graphique combiné non pris en charge : seuls histogrammes, courbes et aires se combinent dans TRAME.")
    axes_val = [a.get("val") for a in zone.iterfind("c:valAx/c:axId", _NS)]
    axe_principal = None
    cache: dict = {}
    th = classeur.theme
    series, problemes, rang = [], [], 0
    for t, genre in zip(traces, genres):
        ids = [a.get("val") for a in t.iterfind("c:axId", _NS)]
        axe_val = next((i for i in ids if i in axes_val), None)
        if axe_principal is None:
            axe_principal = axe_val
        for ser in t.iterfind("c:ser", _NS):
            rang += 1
            idx = int(ser.find("c:idx", _NS).get("val")) if ser.find("c:idx", _NS) is not None else rang - 1
            nom = None
            tx = ser.find("c:tx", _NS)
            if tx is not None and tx.find("c:strRef/c:f", _NS) is not None:
                cels, adr = _cellules_reference(classeur, cache, tx.findtext("c:strRef/c:f", namespaces=_NS))
                if cels and cels[0]["k"] in ("e", "nr"):
                    problemes.append({"ref": adr[0], "probleme": cels[0].get("v") or "formule sans résultat enregistré"})
                nom = " ".join(_canon(c.get("v")) for c in cels if c["k"] not in ("e", "nr", "vide")).strip()
            elif tx is not None:
                nom = (tx.findtext("c:v", namespaces=_NS) or "").strip()
            nom = (nom or f"Série {rang}")[:120]
            # valeurs : lues dans les CELLULES référencées (types, erreurs, formules sans résultat), jamais devinées
            def valeurs(balise):
                noeud = ser.find(balise, _NS)
                if noeud is None:
                    return None, None
                f = noeud.find(".//c:f", _NS)
                if f is not None and (f.text or "").strip():
                    return _cellules_reference(classeur, cache, f.text)
                lit = [{"k": "n", "v": _flottant(v)} if _flottant(v) is not None else {"k": "vide"} if v is None
                       else {"k": "s", "v": v} for v in _valeurs_litterales(noeud)]
                return lit, [f"{nom} (valeur saisie {i + 1})" for i in range(len(lit))]
            ys, adr_y = valeurs("c:yVal" if genre == "scatter" else "c:val")
            xs, adr_x = valeurs("c:xVal" if genre == "scatter" else "c:cat")
            if ys is None:
                raise ErreurObjet(f"Série « {nom} » sans valeurs.")
            for cels, adr in ((ys, adr_y), (xs or [], adr_x or [])):
                for c, a in zip(cels, adr):
                    if c["k"] == "e":
                        problemes.append({"ref": a, "probleme": c.get("v")})
                    elif c["k"] == "nr":
                        problemes.append({"ref": a, "probleme": "formule sans résultat enregistré"})
            for c, a in zip(ys, adr_y):
                if c["k"] in ("s", "d", "b") and not (c["k"] == "s" and not c["v"].strip()):
                    problemes.append({"ref": a, "probleme": "texte dans une série de valeurs (Excel le traiterait comme 0)"})
            couleur = None
            sppr = ser.find("c:spPr", _NS)
            if sppr is not None:
                plein = sppr.find("a:ln/a:solidFill", _NS) if genre in ("line", "scatter") else sppr.find("a:solidFill", _NS)
                couleur = th.couleur_xml(plein) if plein is not None else None
            couleur = couleur or th.schema(f"accent{idx % 6 + 1}") or conversion.PALETTE[(rang - 1) % len(conversion.PALETTE)]
            marqueur = ser.find("c:marker/c:symbol", _NS)
            series.append({"name": nom, "idx": idx, "genre": genre, "secondaire": axe_val is not None and axe_val != axe_principal,
                           "ys": ys, "xs": xs, "color": couleur, "ser": ser,
                           "markers": not (marqueur is not None and marqueur.get("val") == "none") if genre in ("line", "scatter") else False})
    if problemes:
        raise ErreurObjet(f"{len(problemes)} valeur(s) en erreur ou inutilisable(s) dans les cellules du graphique "
                          "(dernières données valides conservées) : "
                          + ", ".join(f"{p['ref']} ({p['probleme']})" for p in problemes[:8]) + (" …" if len(problemes) > 8 else "") + ".",
                          problemes)
    if not series:
        raise ErreurObjet("Graphique sans série.")
    return _graphique_trame(classeur, d, espace, zone, traces[0], principal, series)


def _graphique_trame(classeur, d, espace, zone, trace, principal, series) -> dict:
    th = classeur.theme
    graphe = espace.find("c:chart", _NS)
    avertissements = []
    titre_noeud = graphe.find("c:title", _NS)
    titre = _texte_riche(titre_noeud.find("c:tx/c:rich", _NS)) if titre_noeud is not None and titre_noeud.find("c:tx/c:rich", _NS) is not None else None
    if titre is None and titre_noeud is not None and len(series) == 1:
        titre = series[0]["name"]   # titre automatique d'Excel : nom de la série unique
    legende = graphe.find("c:legend", _NS)
    position = legende.find("c:legendPos", _NS).get("val") if legende is not None and legende.find("c:legendPos", _NS) is not None else "r"
    taille = None
    defrpr = espace.find("c:txPr/a:p/a:pPr/a:defRPr", _NS)
    if defrpr is not None and (defrpr.get("sz") or "").isdigit():
        taille = int(defrpr.get("sz")) / 100
    base = {"title": titre, "showTitle": bool(titre), "showLegend": legende is not None,
            "legendPosition": _LEGENDE.get(position, "right") if legende is not None else "none",
            "fontFamily": th.corps, "fontSizePt": round(max(conversion.TAILLE_POLICE_MIN, min(conversion.TAILLE_POLICE_MAX, taille or 10)), 1),
            "background": None}
    fond = espace.find("c:spPr/a:solidFill", _NS)
    if fond is not None:
        base["background"] = th.couleur_xml(fond)
    if principal in ("pie", "doughnut"):
        return _camembert(classeur, d, trace, principal, series, base, avertissements)
    # x : dates (cellules au format date), nombres (nuage) ou catégories (texte)
    xs = series[0]["xs"]
    if principal == "scatter":
        x_genre = "number"
    elif xs and all(c["k"] == "d" for c in xs if c["k"] != "vide") and any(c["k"] == "d" for c in xs):
        x_genre = "date"
    else:
        x_genre = "category"
    if x_genre == "date" and any(c["k"] == "vide" for c in xs):
        raise ErreurObjet("Axe des dates incomplet : une date manque dans les catégories du graphique.")
    if len(series) > projets.MAX_SERIES:
        raise ErreurObjet(f"Graphique de {len(series)} séries : TRAME en accepte au plus {projets.MAX_SERIES}.")
    sortie_series, pourcents = [], []
    for s in series:
        n = len(s["ys"])
        if s["xs"] is not None and len(s["xs"]) != n and principal != "scatter":
            avertissements.append(f"Série « {s['name']} » : catégories et valeurs de longueurs différentes (Excel aligne sur les valeurs).")
        nums = [c for c in s["ys"] if c["k"] == "n"]
        pct = bool(nums) and all(c.get("fmt", {}).get("kind") == "percent" for c in nums)
        pourcents.append(pct)
        points = []
        for i, c in enumerate(s["ys"]):
            y = c["v"] if c["k"] == "n" else None     # cellule vide : point absent (trou), jamais zéro
            if principal == "scatter":
                xc = s["xs"][i] if s["xs"] and i < len(s["xs"]) else {"k": "n", "v": float(i + 1)}
                if xc["k"] != "n" or y is None:
                    continue
                points.append({"x": xc["v"], "y": y})
                continue
            if s["xs"] is not None and i < len(s["xs"]):
                xc = s["xs"][i]
                x = xc["v"] if xc["k"] == "d" else _canon(xc.get("v"))
            else:
                x = str(i + 1)
            points.append({"x": x, "y": y})
        sortie_series.append({"name": s["name"], "idx": s["idx"], "points": points, "color": s["color"], "scale": _echelle(s["ys"]), "xscale": _echelle(s["xs"] or []),
                              "chartType": s["genre"] if s["genre"] != principal else None,
                              "axis": "secondary" if s["secondaire"] else "primary", "showMarkers": s["markers"]})
    if any(pourcents) and not all(pourcents):
        avertissements.append("Séries en pourcentage et en nombre mélangées : seules les séries au format % sont multipliées par 100.")
    if not any(s["axis"] == "primary" for s in sortie_series):
        for s in sortie_series:
            s["axis"] = "primary"
    def axe(ax_noeud, en_pourcent, valeurs):
        mini = maxi = None
        fmt_code = None
        grille = False
        if ax_noeud is not None:
            mini = _flottant(ax_noeud.find("c:scaling/c:min", _NS).get("val")) if ax_noeud.find("c:scaling/c:min", _NS) is not None else None
            maxi = _flottant(ax_noeud.find("c:scaling/c:max", _NS).get("val")) if ax_noeud.find("c:scaling/c:max", _NS) is not None else None
            nf = ax_noeud.find("c:numFmt", _NS)
            fmt_code = nf.get("formatCode") if nf is not None and nf.get("sourceLinked") not in ("1", "true") else None
            grille = ax_noeud.find("c:majorGridlines", _NS) is not None
        if en_pourcent:
            mini = None if mini is None else conversion._fois_cent(mini)
            maxi = None if maxi is None else conversion._fois_cent(maxi)
        dec = _classer_format(fmt_code)[1] if fmt_code else conversion._decimales("General", valeurs)
        if mini is not None and maxi is not None and mini >= maxi:
            mini = maxi = None
        return {"show": ax_noeud is None or not _drapeau(ax_noeud.find("c:delete", _NS)), "title": None, "min": mini, "max": maxi,
                "format": {"kind": "percent" if en_pourcent else "number", "decimals": min(6, dec), "currency": None}}, grille
    val_axes = {a.find("c:axId", _NS).get("val"): a for a in zone.iterfind("c:valAx", _NS) if a.find("c:axId", _NS) is not None}
    ids = [a.get("val") for a in trace.iterfind("c:axId", _NS)]
    principal_ax = next((val_axes[i] for i in ids if i in val_axes), None)
    prim = [s for s, p in zip(sortie_series, pourcents) if s["axis"] == "primary"]
    pct_prim = all(p for s, p in zip(sortie_series, pourcents) if s["axis"] == "primary") and any(pourcents)
    val_prim = [pt["y"] for s in prim for pt in s["points"] if isinstance(pt["y"], (int, float))]
    axe_y, grille = axe(principal_ax, pct_prim, val_prim)
    style = dict(base, showGridlines=grille,
                 axisX={"show": True, "title": None, "format": {"kind": "date" if x_genre == "date" else "number" if x_genre == "number" else "text",
                                                                "decimals": 0, "currency": None}},
                 axisY=axe_y,
                 seriesStyles=[{"color": s["color"], "lineWidthPt": 2, "showMarkers": s["showMarkers"],
                                **({"chartType": s["chartType"]} if s["chartType"] else {}),
                                **({"axis": "secondary"} if s["axis"] == "secondary" else {})} for s in sortie_series])
    if any(s["axis"] == "secondary" for s in sortie_series):
        sec = [s for s in sortie_series if s["axis"] == "secondary"]
        autre = next((a for k, a in val_axes.items() if a is not principal_ax), None)
        pct_sec = all(p for s, p in zip(sortie_series, pourcents) if s["axis"] == "secondary")
        style["axisY2"] = axe(autre, pct_sec, [pt["y"] for s in sec for pt in s["points"] if isinstance(pt["y"], (int, float))])[0]
    grouping = trace.find("c:grouping", _NS)
    if grouping is not None and grouping.get("val") in ("stacked", "percentStacked") and principal in ("column", "bar", "area"):
        if len(set(s["chartType"] for s in sortie_series if s["chartType"])) or any(s["axis"] == "secondary" for s in sortie_series):
            avertissements.append("Empilement non repris (graphique combiné ou à deux axes).")
        else:
            style["stacking"] = "percent" if grouping.get("val") == "percentStacked" else "stacked"
    for s in sortie_series:   # valeurs au format % déjà × 100 par la lecture typée des cellules
        s.pop("showMarkers", None)
    return {"type": "chart", "objectType": "chart", "name": d["name"], "sheet": d["sheet"], "scope": None,
            "chartType": principal, "xKind": x_genre, "series": sortie_series, "slices": [], "style": style,
            "warnings": avertissements}


def _camembert(classeur, d, trace, principal, series, base, avertissements) -> dict:
    th = classeur.theme
    if principal == "doughnut" and len(series) > 1:
        raise ErreurObjet(f"Anneau à {len(series)} séries (anneaux concentriques) : non pris en charge.")
    if len(series) > 1:
        avertissements.append(f"{len(series) - 1} série(s) suivante(s) ignorée(s) : Excel ne dessine que la première.")
    s = series[0]
    n = len(s["ys"])
    if n > poc2.MAX_PARTS:
        raise ErreurObjet(f"Camembert de {n} parts : TRAME en accepte au plus {poc2.MAX_PARTS}.")
    nums = [c for c in s["ys"] if c["k"] == "n"]
    pct = bool(nums) and all(c.get("fmt", {}).get("kind") == "percent" for c in nums)
    varie = trace.find("c:varyColors", _NS) is None or _drapeau(trace.find("c:varyColors", _NS))
    points = {int(p.find("c:idx", _NS).get("val")): p for p in s["ser"].findall("c:dPt", _NS) if p.find("c:idx", _NS) is not None}
    parts, problemes = [], []
    for i, c in enumerate(s["ys"]):
        x = s["xs"][i] if s["xs"] and i < len(s["xs"]) else None
        label = (x["v"] if x and x["k"] == "d" else _canon(x.get("v")) if x else str(i + 1))[:120]
        valeur = c["v"] if c["k"] == "n" else None
        if valeur is not None and valeur < 0:
            problemes.append(f"part « {label} » négative ({valeur:g})")
        point = points.get(i)
        plein = point.find("c:spPr/a:solidFill", _NS) if point is not None else None
        couleur = th.couleur_xml(plein) if plein is not None else None
        if couleur is None and varie:
            couleur = th.schema(f"accent{i % 6 + 1}")
        parts.append({"label": label, "value": valeur, "color": couleur or conversion.PALETTE[i % len(conversion.PALETTE)]})
    if problemes:
        raise ErreurObjet("Valeurs négatives impossibles dans un camembert TRAME : " + ", ".join(problemes[:6]) + ".")
    trou = 0
    if principal == "doughnut":
        taille = trace.find("c:holeSize", _NS)
        chiffres = re.sub(r"\D", "", taille.get("val", "")) if taille is not None else ""
        trou = min(0.9, max(0.1, int(chiffres) / 100 if chiffres else 0.5))
    angle = trace.find("c:firstSliceAng", _NS)
    debut = int(angle.get("val")) % 360 if angle is not None and (angle.get("val") or "").isdigit() else 0
    etiq = s["ser"].find("c:dLbls", _NS)
    etiq = etiq if etiq is not None else trace.find("c:dLbls", _NS)
    visible = etiq is not None and not _drapeau(etiq.find("c:delete", _NS))
    val, cat, pc = ((_drapeau(etiq.find(f"c:{k}", _NS)) if visible else False) for k in ("showVal", "showCatName", "showPercent"))
    contenu = ("categoryPercent" if cat else "percent") if pc else "value" if val else "category" if cat else "percent"
    decimales = min(6, conversion._decimales("General", [p["value"] for p in parts if p["value"] is not None]))
    style = dict(base, showGridlines=False,
                 axisX={"show": True, "title": None, "format": {"kind": "text", "decimals": 0, "currency": None}},
                 axisY={"show": True, "title": None, "min": None, "max": None,
                        "format": {"kind": "percent" if pct else "number", "decimals": decimales, "currency": None}},
                 seriesStyles=[], pie={"startAngleDeg": debut, "holeRatio": trou, "sort": "none"},
                 dataLabels={"show": bool(val or cat or pc), "position": "auto", "content": contenu,
                             "format": {"kind": "percent" if pct else "number", "decimals": decimales, "currency": None}
                             if contenu == "value" else None, "fontSizePt": None, "color": None, "lastPointOnly": False})
    return {"type": "chart", "objectType": "chart", "name": d["name"], "sheet": d["sheet"], "scope": None,
            "chartType": principal, "xKind": "category", "series": [], "slices": parts, "style": style, "scale": _echelle(s["ys"]), "xscale": _echelle(s["xs"] or []),
            "warnings": avertissements}
