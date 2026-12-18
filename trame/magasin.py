"""Présentations déposées : un dossier chacune (source, rendu des diapositives, manifeste).

Un dépôt prêt a été reconstruit en projet de l'atelier (`projets`) : son manifeste en garde l'identifiant.
"""
from __future__ import annotations

import ctypes
import logging
import os
import re
import secrets
import sys
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

from config import Settings

from . import conversion, fichiers, lecture, projets

_ID = re.compile(r"[0-9a-f]{12}")   # contrôlé par fullmatch : « $ » accepterait un « \n » final
_journal = logging.getLogger("trame.magasin")
# TASK 18 : imports en cours dans CE processus ; un manifeste « en_cours » qui n'y figure pas (et dont le processus
# d'import n'existe plus) est un import interrompu : son état final est rétabli à la lecture (`_reprendre`)
_actifs: set[str] = set()
_actifs_verrou = threading.Lock()
FINALISATION_S = 30.0   # dernière écriture du manifeste : nouveaux essais jusqu'à 30 s avant de passer la main à la reprise


def _maintenant() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _ecrire(chemin: Path, contenu) -> None:
    fichiers.ecrire_json(chemin, contenu, indent=1)   # TASK 18 : atomique, temporaire unique, reprises


def _lire(chemin: Path, defaut):
    return fichiers.lire_json(chemin, defaut)


def _ecrire_manifeste(reglages: Settings, chemin: Path, manifeste: dict) -> None:
    with fichiers.verrou(reglages.data_dir):   # le suivi du navigateur lit ce fichier toutes les 1,5 s
        _ecrire(chemin, manifeste)


def _processus_vivant(pid) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return False   # manifeste d'avant TASK 18 : processus inconnu
    if pid == os.getpid():
        return True
    if sys.platform == "win32":
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.OpenProcess.restype = ctypes.c_void_p
        h = k32.OpenProcess(0x1000, False, pid)   # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return ctypes.get_last_error() == 5   # accès refusé : le processus existe ; sinon il n'existe plus
        try:
            code = ctypes.c_ulong()
            return bool(k32.GetExitCodeProcess(ctypes.c_void_p(h), ctypes.byref(code))) and code.value == 259   # STILL_ACTIVE
        finally:
            k32.CloseHandle(ctypes.c_void_p(h))
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


# -- présentations déposées -----------------------------------------------------------

def dossier_depot(reglages: Settings, depot_id: str) -> Path | None:
    if not _ID.fullmatch(depot_id or ""):
        return None
    dossier = reglages.depots / depot_id
    return dossier if (dossier / "manifeste.json").exists() else None


def creer_depot(reglages: Settings, nom_fichier: str, contenu: bytes, auteur: str = "") -> dict:
    depot_id = secrets.token_hex(6)
    dossier = reglages.depots / depot_id
    dossier.mkdir(parents=True)
    (dossier / "source.pptx").write_bytes(contenu)
    manifeste = {"id": depot_id, "fichier": Path(nom_fichier).name, "depose_le": _maintenant(),
                 "taille": len(contenu), "auteur": auteur, "etat": "en_cours", "etape": "Lecture du fichier",
                 "erreur": None, "avertissement": None, "projet_id": None, "diapositives": [],
                 "processus": os.getpid()}   # TASK 18 : processus chargé de l'import (reprise s'il a disparu)
    with _actifs_verrou:
        _actifs.add(depot_id)   # avant la première lecture du suivi : jamais pris pour un import interrompu
    try:
        _ecrire_manifeste(reglages, dossier / "manifeste.json", manifeste)
    except BaseException as exc:
        with _actifs_verrou:
            _actifs.discard(depot_id)
        try:
            fichiers.supprimer_dossier(dossier)   # dépôt sans manifeste : invisible, retiré
        except OSError:
            _journal.warning("Dépôt %s sans manifeste non retiré : %s", depot_id, dossier)
        if isinstance(exc, fichiers.FichierOccupe):
            raise fichiers.FichierOccupe(exc.errno, f"L'import n'a pas démarré, aucune présentation n'a été créée : "
                                         f"réessayez ({exc.strerror}).") from exc
        raise
    return manifeste


def _signaler(manifeste: dict, bilan: dict) -> None:
    """Avertissement d'import : objets sans aperçu, et (T05.28) diapositives masquées dont des objets n'ont pas pu être
    repris faute de rendu, sections PowerPoint vides non reprises. Jamais d'import annoncé complet à tort."""
    messages = [manifeste["avertissement"]] if manifeste.get("avertissement") else []
    sans_rendu = bilan.get("masquees_sans_rendu") or []
    if sans_rendu:
        messages.append(f"Diapositive(s) masquée(s) n° {', '.join(str(n) for n in sans_rendu)} : reprise(s), mais "
                        f"{sum(bilan['perdus_par_diapositive'].get(str(n), 0) for n in sans_rendu)} objet(s) non "
                        "modifiable(s) sans aperçu, repris comme emplacements vides.")
    elif bilan["perdus"] and not manifeste.get("avertissement"):
        messages.append(f"{bilan['perdus']} objet(s) sans aperçu : repris comme emplacements vides.")
    if bilan.get("sections_ignorees"):
        messages.append("Section(s) PowerPoint sans diapositive non reprise(s) : " +
                        ", ".join(f"« {n} »" for n in bilan["sections_ignorees"]) + ".")
    manifeste["avertissement"] = " ".join(messages) or None


def traiter_depot(reglages: Settings, depot_id: str) -> None:
    """Inventaire, rendu puis reconstruction en projet ; l'état du manifeste passe à « pret » ou « echec ».

    Sans rendu (LibreOffice absent ou en échec), le projet est tout de même reconstruit : seuls
    les objets que l'atelier ne sait pas dessiner restent alors vides, et le manifeste le signale.

    TASK 18 : une écriture d'ÉTAPE (simple progression) qui échoue n'interrompt pas l'import ; elle est journalisée et
    la suivante la remplace. L'écriture FINALE est réessayée jusqu'à `FINALISATION_S` ; si elle échoue encore, l'import
    sort des imports actifs et la prochaine lecture du manifeste rétablit l'état final (`_reprendre`). Jamais d'état
    « en_cours » sans import réel, jamais de succès annoncé sans présentation créée.
    """
    with _actifs_verrou:
        _actifs.add(depot_id)
    try:
        _traiter(reglages, depot_id)
    finally:
        with _actifs_verrou:
            _actifs.discard(depot_id)


def _traiter(reglages: Settings, depot_id: str) -> None:
    dossier = reglages.depots / depot_id
    chemin = dossier / "manifeste.json"
    with fichiers.verrou(reglages.data_dir):
        manifeste = _lire(chemin, {})
    manifeste["processus"] = os.getpid()
    projet_id = None

    def etape(texte):
        manifeste["etape"] = texte
        try:
            _ecrire_manifeste(reglages, chemin, manifeste)
        except fichiers.FichierOccupe as exc:   # progression seulement : l'état final sera écrit (ou rétabli)
            _journal.warning("Import %s : étape « %s » non écrite dans le manifeste (%s)", depot_id, texte, exc)

    try:
        manifeste.update(lecture.inventaire(dossier / "source.pptx"))
        etape("Rendu des diapositives")
        rendus = dossier / "diapositives"
        numerotation = "toutes"
        try:
            # T05.28 : une image par diapositive, masquées comprises (copie où elles sont affichées ; source intacte)
            with tempfile.TemporaryDirectory(prefix="trame-rendu-") as tmp:
                a_rendre = lecture.copie_rendable(dossier / "source.pptx", Path(tmp))
                rendues = lecture.rendre(a_rendre, rendus, reglages.resolution)
            if rendues != len(manifeste["diapositives"]):
                raise lecture.ErreurLecture(
                    f"{rendues} image(s) rendue(s) pour {len(manifeste['diapositives'])} diapositive(s) : rendu incomplet.")
            for diapo in manifeste["diapositives"]:
                diapo["image"] = diapo["numero"]
        except lecture.ErreurLecture as exc:
            rendus = None
            manifeste["avertissement"] = f"{exc} Les objets non modifiables ne sont pas repris en image."
        etape("Reconstruction des diapositives")
        projet, bilan = conversion.convertir(reglages, dossier / "source.pptx", rendus, manifeste["fichier"], numerotation)
        projet["trame"] = {"depot_id": depot_id}
        from . import commentaires
        projet_id = commentaires.creer_import(reglages, projet, manifeste.get("auteur"), bilan.pop('_commentaires',[]))["projectId"]
        _signaler(manifeste, bilan)
        manifeste.update(etat="pret", etape=None, projet_id=projet_id, bilan=bilan, masquees_conservees=True)
    except Exception as exc:
        if projet_id:   # la présentation existe : ce n'est pas un échec d'import, seul le bilan manque
            manifeste.update(etat="pret", etape=None, projet_id=projet_id, masquees_conservees=True,
                             avertissement=" ".join(filter(None, [manifeste.get("avertissement"),
                                                                 f"Bilan de l'import indisponible ({exc})."])))
        else:
            manifeste.update(etat="echec", etape=None, erreur=str(exc))
    _finaliser(reglages, depot_id, chemin, manifeste)


def _finaliser(reglages: Settings, depot_id: str, chemin: Path, manifeste: dict) -> None:
    """État final du manifeste : nouveaux essais bornés ; en dernier recours, journal ERROR et reprise à la lecture."""
    fin = time.monotonic() + FINALISATION_S
    while True:
        try:
            _ecrire_manifeste(reglages, chemin, manifeste)
            return
        except fichiers.FichierOccupe as exc:
            if time.monotonic() > fin:
                _journal.error("Import %s : état final « %s » (projet %s) non écrit (%s) ; il sera rétabli à la "
                               "prochaine lecture du manifeste.", depot_id, manifeste.get("etat"), manifeste.get("projet_id"), exc)
                return
            time.sleep(1.0)


def _reprendre(reglages: Settings, chemin: Path, manifeste: dict) -> dict:
    """TASK 18 : import interrompu (processus arrêté, ou état final non écrit) : état final rétabli et marqué.

    Présentation créée par cet import (trame.depot_id) : « pret » ; sinon « echec » avec la marche à suivre.
    L'état rétabli est renvoyé même si son écriture échoue encore (elle sera retentée à la lecture suivante).
    """
    projet_id = projets.trouver_par_depot(reglages, manifeste["id"])
    quand = datetime.now().strftime("%d/%m/%Y %H:%M")
    if projet_id:
        manifeste.update(etat="pret", etape=None, projet_id=projet_id, masquees_conservees=True, reprise=_maintenant(),
                         avertissement=" ".join(filter(None, [manifeste.get("avertissement"),
                             f"Suivi de l'import rétabli le {quand} : la présentation a bien été créée, mais le détail "
                             "de l'import (objets non repris) n'a pas pu être enregistré."])))
    else:
        manifeste.update(etat="echec", etape=None, reprise=_maintenant(),
                         erreur="Import interrompu avant la création de la présentation (Trame arrêtée ou fichier occupé) : "
                                "aucune présentation n'a été créée ; importez de nouveau le fichier.")
    try:
        _ecrire_manifeste(reglages, chemin, manifeste)
    except fichiers.FichierOccupe as exc:
        _journal.error("Import %s : état rétabli (%s) non écrit (%s) ; nouvel essai à la prochaine lecture.",
                       manifeste["id"], manifeste["etat"], exc)
    return manifeste


def _interrompu(manifeste: dict) -> bool:
    if manifeste.get("etat") != "en_cours":
        return False
    with _actifs_verrou:
        if manifeste.get("id") in _actifs:
            return False
    pid = manifeste.get("processus")
    return pid == os.getpid() or not _processus_vivant(pid)


def lire_depot(reglages: Settings, depot_id: str) -> dict | None:
    dossier = dossier_depot(reglages, depot_id)
    if dossier is None:
        return None
    chemin = dossier / "manifeste.json"
    try:
        with fichiers.verrou(reglages.data_dir):
            manifeste = _lire(chemin, None)
            if manifeste is not None and _interrompu(manifeste):
                manifeste = _reprendre(reglages, chemin, manifeste)
    except fichiers.FichierOccupe as exc:
        raise fichiers.FichierOccupe(exc.errno, f"Suivi de l'import momentanément illisible, l'import continue : "
                                     f"réessayez ({exc.strerror}).") from exc
    return manifeste


def recuperer_interrompus(reglages: Settings) -> list[str]:
    """Au démarrage : rétablit l'état final des imports interrompus (Trame arrêtée pendant un import)."""
    repris = []
    for chemin in sorted(reglages.depots.glob("*/manifeste.json")) if reglages.depots.exists() else []:
        m = lire_depot(reglages, chemin.parent.name)
        if m and m.get("reprise"):
            repris.append(m["id"])
    return repris


def lister_depots(reglages: Settings) -> list[dict]:
    sortie = []
    with fichiers.verrou(reglages.data_dir):
        for chemin in reglages.depots.glob("*/manifeste.json") if reglages.depots.exists() else []:
            m = _lire(chemin, {})
            sortie.append({**{k: m.get(k) for k in ("id", "fichier", "depose_le", "taille", "etat", "erreur", "projet_id")},
                           "n_diapositives": len(m.get("diapositives", [])),
                           "n_objets": sum(len(d["objets"]) for d in m.get("diapositives", []))})
    return sorted(sortie, key=lambda d: d["depose_le"] or "", reverse=True)


def supprimer_depot(reglages: Settings, depot_id: str) -> bool:
    dossier = dossier_depot(reglages, depot_id)
    if dossier is None:
        return False
    with fichiers.verrou(reglages.data_dir):
        fichiers.supprimer_dossier(dossier)
    return True


def reprendre_anciens(reglages: Settings) -> list[str]:
    """Reconstruit en projet les dépôts prêts d'avant l'atelier (sans `projet_id`), avec leurs rendus.

    Le mainteneur et le suppléant de l'ancien registre (`presentations.json`) sont repris ; ce
    fichier n'est ni modifié ni supprimé. Renvoie les identifiants des projets créés.
    """
    with fichiers.verrou(reglages.data_dir):
        ancien = {p["id"]: p for p in _lire(reglages.data_dir / "presentations.json", [])}
    crees = []
    for chemin in sorted(reglages.depots.glob("*/manifeste.json")) if reglages.depots.exists() else []:
        with fichiers.verrou(reglages.data_dir):
            manifeste = _lire(chemin, {})
        if manifeste.get("etat") != "pret" or manifeste.get("projet_id"):
            continue
        dossier = chemin.parent
        rendus = dossier / "diapositives"
        # rendus d'avant T05.28 : une image par diapositive VISIBLE ; après : une par diapositive (champ « image »)
        diapos = manifeste.get("diapositives", [])
        complet = bool(diapos) and all(d.get("image") == d.get("numero") for d in diapos)
        try:
            projet, bilan = conversion.convertir(reglages, dossier / "source.pptx", rendus if rendus.exists() else None,
                                                 manifeste["fichier"], "toutes" if complet else "visibles")
            registre = ancien.get(manifeste["id"], {})
            projet["trame"] = {"depot_id": manifeste["id"], "mainteneur": registre.get("mainteneur", ""),
                               "suppleant": registre.get("suppleant", "")}
            from . import commentaires
            projet = commentaires.creer_import(reglages, projet, manifeste.get("auteur"), bilan.pop('_commentaires',[]))
        except Exception as exc:
            manifeste["avertissement"] = f"Reprise dans l'atelier impossible : {exc}"
        else:
            _signaler(manifeste, bilan)
            manifeste.update(projet_id=projet["projectId"], bilan=bilan, masquees_conservees=True)
            crees.append(projet["projectId"])
        _ecrire_manifeste(reglages, chemin, manifeste)
    return crees
